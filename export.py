"""Check the monthly summaries and write the CSV files that Tableau reads."""
import calendar
import csv
from pathlib import Path
from statistics import median

from pyspark.sql import functions as F

from pipeline import FEE_ZONES, OUT, get_spark

DEST = Path("tableau")
MONTHS = 24


def check(hourly, zones, quality):
    """Stop before exporting if a month looks wrong or the tables disagree."""
    q = {r.month: r for r in quality.collect()}
    h = {r.month: r for r in hourly.groupBy("month").agg(
        F.sum("trips").alias("trips"), F.sum("trips_paying_fee").alias("fee"),
        F.countDistinct("trip_date", "trip_hour").alias("hours")).collect()}
    z = {r.month: r.trips for r in zones.groupBy("month").agg(F.sum("trips").alias("trips")).collect()}
    assert len(q) == MONTHS, f"expected {MONTHS} months, found {len(q)}"
    typical = median(r.kept_trips for r in q.values())
    for month, row in q.items():
        year, m = map(int, month.split("-"))
        assert row.kept_trips == h[month].trips == z[month], f"{month}: totals differ"
        assert row.kept_trips > 0.99 * row.raw_trips, f"{month}: more than 1% of trips dropped"
        assert row.kept_without_fare < 0.02 * row.kept_trips, f"{month}: too many trips without a fare"
        assert 0.75 < row.kept_trips / typical < 1.25, f"{month}: unusual number of trips"
        assert h[month].hours == 24 * calendar.monthrange(year, m)[1], f"{month}: missing hours"
        assert (h[month].fee > 0) == (year >= 2025), f"{month}: unexpected fee data"
    # January is skipped because the fee began on the 5th. Zones with under 1,000 trips are too small to judge.
    paid = zones.where("month between '2025-02' and '2025-12'").groupBy("pickup_zone_id").agg(
        F.sum("trips").alias("trips"), F.sum("trips_paying_fee").alias("fee"))
    found = {r.pickup_zone_id for r in paid.where("trips >= 1000 and fee >= 0.95 * trips").collect()}
    assert found == set(FEE_ZONES), f"fee zone list disagrees with the data: {found ^ set(FEE_ZONES)}"
    # The area labels are saved with each month, so check them separately from the zone list.
    share = {r.area: r.share for r in hourly.where("month between '2025-02' and '2025-12'").groupBy("area").agg(
        (F.sum("trips_paying_fee") / F.sum("trips")).alias("share")).collect()}
    assert share["Fee zone"] > 0.95 and share["Elsewhere"] < 0.1, f"area labels look wrong: {share}"


def write_csv(df, name):
    with open(DEST / name, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(df.columns)
        out.writerows(df.collect())
    print(f"{name}: {df.count():,} rows")


def main():
    DEST.mkdir(exist_ok=True)
    spark = get_spark()
    # Without this, Spark reads "2024-01" folder names as dates.
    spark.conf.set("spark.sql.sources.partitionColumnTypeInference.enabled", "false")
    hourly, zones, quality = (spark.read.parquet(str(OUT / t)) for t in ["hourly", "zones", "quality"])
    check(hourly, zones, quality)

    names = spark.read.csv("data/taxi_zone_lookup.csv", header=True).select(
        F.col("LocationID").cast("int").alias("pickup_zone_id"), F.col("Borough").alias("borough"), F.col("Zone").alias("zone"))
    zones = (zones.join(names, "pickup_zone_id", "left")
             .withColumn("in_fee_zone", F.col("pickup_zone_id").isin(FEE_ZONES))
             .withColumn("month_start", F.to_date(F.concat("month", F.lit("-01")))).drop("month"))
    write_csv(hourly.drop("month").orderBy("trip_date", "trip_hour", "company", "area"), "trips_hourly.csv")
    write_csv(zones.orderBy("month_start", "pickup_zone_id", "company"), "trips_by_pickup_zone.csv")
    write_csv(quality.orderBy("month"), "data_quality.csv")


if __name__ == "__main__":
    main()
