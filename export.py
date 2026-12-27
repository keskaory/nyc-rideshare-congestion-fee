"""Check the monthly summaries and write the CSV files that Tableau, dbt and effect.py read."""
import calendar
import csv
from pathlib import Path
from statistics import median

from pyspark.sql import functions as F

from pipeline import FEE_ZONES, OTHER_MANHATTAN, OUT, get_spark, month_range

DEST = Path("tableau")
LOOKUP = "data/taxi_zone_lookup.csv"
START = "2023-01"
AVERAGES = {
    "rider cost": "sum(rider_total) / nullif(sum(trips_with_fare), 0)",
    "driver pay": "sum(driver_pay) / sum(trips)",
    "wait": "sum(wait_minutes) / nullif(sum(trips_with_wait), 0)",
}


def check(hourly, zones, quality, regions, start=START):
    """Stop before exporting if a month looks wrong or the tables disagree."""
    q = {r.month: r for r in quality.collect()}
    months = month_range(start, max(q))
    assert months[-1] >= "2025-12", "the comparison needs all of 2025"
    assert sorted(q) == months, f"missing months: {sorted(set(months) - set(q))}"
    h = {(r.month, r.company): r for r in hourly.groupBy("month", "company").agg(
        F.sum("trips").alias("trips"), F.sum("trips_paying_fee").alias("fee"),
        F.sum("trips_with_wait").alias("waits"), F.countDistinct("trip_date", "trip_hour").alias("hours"),
        *[F.expr(sql).alias(name) for name, sql in AVERAGES.items()]).collect()}
    z = {(r.month, r.company): r.trips for r in
         zones.groupBy("month", "company").agg(F.sum("trips").alias("trips")).collect()}
    typical = median(r.kept_trips for r in q.values())
    for month, row in q.items():
        year, m = map(int, month.split("-"))
        by_company = [h.get((month, c)) for c in ("Uber", "Lyft")]
        assert all(by_company), f"{month}: a company is missing"
        assert row.kept_trips == sum(c.trips for c in by_company), f"{month}: totals differ"
        assert all(c.trips == z.get((month, c.company)) for c in by_company), f"{month}: company totals differ"
        # January to March 2023 have many Lyft trips with $0 driver pay, so 2023 gets a looser limit.
        limit = 0.02 if year == 2023 else 0.01
        assert row.kept_trips > (1 - limit) * row.raw_trips, f"{month}: more than {limit:.0%} of trips dropped"
        assert row.kept_taxi_trips > 0.95 * row.raw_taxi_trips, f"{month}: more than 5% of taxi trips dropped"
        assert row.kept_without_fare < 0.02 * row.kept_trips, f"{month}: too many trips without a fare"
        assert 0.75 < row.kept_trips / typical < 1.25, f"{month}: unusual number of trips"
        assert (sum(c.fee for c in by_company) > 0) == (year >= 2025), f"{month}: unexpected fee data"
        # The clocks skip an hour in March.
        hours = 24 * calendar.monthrange(year, m)[1] - (m == 3)
        assert all(c.hours >= hours for c in by_company), f"{month}: missing hours"
        assert all(c.waits > 0.9 * c.trips for c in by_company), f"{month}: missing waits"
    for company in ("Uber", "Lyft"):
        for name in AVERAGES:
            values = {month: h[month, company][name] for month in months}
            usual = median(values.values())
            odd = [month for month, v in values.items() if not 0.6 < v / usual < 1.6]
            assert not odd, f"unusual {name} for {company}: {odd}"

    # The fee zone and company totals must match in the table that also has taxis.
    days = {(r.month, r.service, r.fee_zone): r for r in regions.groupBy(
        "month", "service", (F.col("region") == "Fee zone").alias("fee_zone")).agg(
        F.sum("trips").alias("trips"), F.countDistinct("trip_date").alias("days")).collect()}
    for r in hourly.groupBy("month", "company", "area").agg(F.sum("trips").alias("trips")).collect():
        match = days.get((r.month, r.company, r.area == "Fee zone"))
        assert match and r.trips == match.trips, f"{r.month}: region totals differ"
    for month in months:
        taxi = [days[month, "Taxi", touches] for touches in (True, False)]
        year, m = map(int, month.split("-"))
        assert sum(t.trips for t in taxi) == q[month].kept_taxi_trips, f"{month}: taxi totals differ"
        assert all(t.days == calendar.monthrange(year, m)[1] for t in taxi), f"{month}: missing taxi days"

    # January is skipped because the fee began on the 5th. Zones with under 1,000 trips are too small to judge.
    paid = zones.where("month between '2025-02' and '2025-12'").groupBy("pickup_zone_id").agg(
        F.sum("trips").alias("trips"), F.sum("trips_paying_fee").alias("fee"))
    found = {r.pickup_zone_id for r in paid.where("trips >= 1000 and fee >= 0.95 * trips").collect()}
    assert found == set(FEE_ZONES), f"fee zone list disagrees with the data: {found ^ set(FEE_ZONES)}"
    # The area labels are saved with each month, so check them separately from the zone list.
    share = {r.area: r.share for r in hourly.where("month between '2025-02' and '2025-12'").groupBy("area").agg(
        (F.sum("trips_paying_fee") / F.sum("trips")).alias("share")).collect()}
    assert share["Fee zone"] > 0.95 and share["Elsewhere"] < 0.032, f"area labels look wrong: {share}"


def write_csv(df, name):
    rows = df.collect()
    with open(DEST / f"{name}.tmp", "w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(df.columns)
        out.writerows(rows)
    print(f"{name}: {len(rows):,} rows")


def main():
    DEST.mkdir(exist_ok=True)
    spark = get_spark()
    # Without this, Spark reads "2024-01" folder names as dates.
    spark.conf.set("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
    hourly, zones, quality, regions = (
        spark.read.parquet(str(OUT / t)) for t in ["hourly", "zones", "quality", "regions"])
    # quality is written last, so a month without it was interrupted.
    finished = F.col("month").isin([r.month for r in quality.select("month").collect()])
    hourly, zones, regions = (t.where(finished) for t in (hourly, zones, regions))
    check(hourly, zones, quality, regions)

    names = spark.read.csv(LOOKUP, header=True).select(
        F.col("LocationID").cast("int").alias("pickup_zone_id"), F.col("Borough").alias("borough"), F.col("Zone").alias("zone"))
    manhattan = {r.pickup_zone_id for r in names.where("borough = 'Manhattan'").collect()}
    assert manhattan == set(FEE_ZONES + OTHER_MANHATTAN), "Manhattan zone lists disagree with the lookup file"
    zones = (zones.join(names, "pickup_zone_id", "left")
             .withColumn("in_fee_zone", F.col("pickup_zone_id").isin(FEE_ZONES))
             .withColumn("month_start", F.to_date(F.concat("month", F.lit("-01")))))
    # The dashboard compares 2024 with 2025.
    dashboard = "month between '2024-01' and '2025-12'"
    write_csv(hourly.where(dashboard).drop("month").orderBy("trip_date", "trip_hour", "company", "area"), "trips_hourly.csv")
    write_csv(zones.where(dashboard).drop("month").orderBy("month_start", "pickup_zone_id", "company"), "trips_by_pickup_zone.csv")
    write_csv(regions.drop("month").orderBy("trip_date", "service", "region"), "trips_by_region.csv")
    write_csv(quality.orderBy("month"), "data_quality.csv")
    # Replace the old files only once every new one is complete.
    for name in ["trips_hourly.csv", "trips_by_pickup_zone.csv", "trips_by_region.csv", "data_quality.csv"]:
        (DEST / f"{name}.tmp").replace(DEST / name)


if __name__ == "__main__":
    main()
