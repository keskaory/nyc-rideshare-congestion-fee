"""Compare 2024 and 2025 for trips that touch the fee zone and trips that do not."""
from pyspark.sql import functions as F

from pipeline import get_spark

METRICS = {
    "avg_wait_min": "sum(wait_minutes) / sum(trips_with_wait)",
    "avg_rider_total": "sum(rider_total) / sum(trips_with_fare)",
    "avg_base_fare": "sum(base_passenger_fare) / sum(trips_with_fare)",
    "avg_driver_pay": "sum(driver_pay) / sum(trips)",
    "driver_pay_per_hour": "sum(driver_pay) / sum(trip_minutes) * 60",
    "avg_miles": "sum(trip_miles) / sum(trips)",
    "avg_mph": "sum(trip_miles) / sum(trip_minutes) * 60",
}


def compare(hourly, *keys):
    # The fee began on January 5, 2025. Leaving out January 1-4 in both years
    # compares the same calendar dates; February 29 goes too, so both years have 361 days.
    same_dates = hourly.where("date_format(trip_date, 'MMdd') >= '0105' and date_format(trip_date, 'MMdd') != '0229'")
    return same_dates.groupBy(F.year("trip_date").alias("year"), *keys).agg(
        (F.sum("trips") / F.countDistinct("trip_date")).alias("trips_per_day"),
        *[F.expr(sql).alias(name) for name, sql in METRICS.items()],
    )


def report(hourly, *keys):
    rows = {(r.year, *[r[k] for k in keys]): r for r in compare(hourly, *keys).collect()}
    print(f"\n| {' | '.join(keys)} | metric | 2024 | 2025 | change |\n|{'---|' * (len(keys) + 4)}")
    for group in sorted({k[1:] for k in rows}):
        for m in ["trips_per_day", *METRICS]:
            a, b = rows[(2024, *group)][m], rows[(2025, *group)][m]
            print(f"| {' | '.join(group)} | {m} | {a:,.2f} | {b:,.2f} | {b / a - 1:+.1%} |")


if __name__ == "__main__":
    spark = get_spark()
    hourly = spark.read.csv("tableau/trips_hourly.csv", header=True, inferSchema=True).cache()
    print(f"trips analyzed: {hourly.agg(F.sum('trips')).first()[0]:,}")
    report(hourly, "area")
    report(hourly, "area", "company")
