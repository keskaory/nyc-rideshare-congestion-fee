"""Summarize NYC Uber and Lyft trips with Spark, one month at a time.

Usage: python pipeline.py 2024-01 2025-12
"""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/fhvhv_tripdata_{}.parquet"
RAW = Path("data/raw")
OUT = Path("data/summary")

# Pickup zones where at least 95% of trips paid the congestion fee. export.py checks this list against the data.
# The next busy zone (Lincoln Square East) is near 70% because the 60th Street boundary cuts through it.
FEE_ZONES = [
    4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125, 137, 144, 148,
    158, 161, 162, 163, 164, 170, 186, 209, 211, 224, 229, 230, 231, 232, 233, 234, 246, 249, 261,
]
HOURLY = ["trip_date", "trip_hour", "company", "area"]
TOTALS = ["wait_minutes", "trip_minutes", "trip_miles", "base_passenger_fare", "rider_total", "driver_pay", "tips"]
RULES = {
    "bad_pay": "coalesce(driver_pay, 0) <= 0",
    "bad_time": "coalesce(trip_time, 0) <= 0",
    "bad_miles": "coalesce(trip_miles, 0) <= 0",
    "unknown_company": "coalesce(hvfhs_license_num, '') not in ('HV0003', 'HV0005')",
}


# Some real trips have a $0 fare in the source, mostly Lyft on August 16-18, 2025.
# They count as trips but are left out of fare averages.
HAS_FARE = "coalesce(base_passenger_fare, 0) > 0"


def month_range(start, end):
    y, m = map(int, start.split("-"))
    months = []
    while f"{y}-{m:02}" <= end:
        months.append(f"{y}-{m:02}")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return months


def download(month):
    path = RAW / f"{month}.parquet"
    if not path.exists():
        part = path.with_suffix(".part")
        subprocess.run(["curl", "-fsS", "--retry", "3", "-o", part, URL.format(month)], check=True)
        part.rename(path)
    return path


def flag(raw, month):
    """Add one true/false column per quality rule."""
    # The fee column does not exist in files from before 2025.
    if "cbd_congestion_fee" not in raw.columns:
        raw = raw.withColumn("cbd_congestion_fee", F.lit(0.0))
    rules = {**RULES, "wrong_month": f"coalesce(date_format(pickup_datetime, 'yyyy-MM'), '') != '{month}'"}
    return raw.withColumns({name: F.expr(rule) for name, rule in rules.items()}), list(rules)


def quality(flagged, names):
    return flagged.agg(
        F.count("*").alias("raw_trips"),
        F.count_if(~F.expr(" or ".join(names))).alias("kept_trips"),
        *[F.count_if(name).alias(name) for name in names],
        F.count_if(~F.expr(" or ".join(names)) & ~F.expr(HAS_FARE)).alias("kept_without_fare"),
    )


def clean(flagged, names):
    wait = (F.unix_timestamp("pickup_datetime") - F.unix_timestamp("request_datetime")) / 60
    extras = ["tolls", "bcf", "sales_tax", "congestion_surcharge", "airport_fee", "cbd_congestion_fee"]
    return flagged.where(~F.expr(" or ".join(names))).select(
        F.to_date("pickup_datetime").alias("trip_date"),
        F.hour("pickup_datetime").alias("trip_hour"),
        F.when(F.col("hvfhs_license_num") == "HV0003", "Uber").otherwise("Lyft").alias("company"),
        F.when(F.col("PULocationID").isin(FEE_ZONES) | F.col("DOLocationID").isin(FEE_ZONES), "Fee zone")
        .otherwise("Elsewhere").alias("area"),
        F.col("PULocationID").alias("pickup_zone_id"),
        "trip_miles", "driver_pay",
        F.when(F.expr(HAS_FARE), F.col("base_passenger_fare")).alias("base_passenger_fare"),
        (F.col("trip_time") / 60).alias("trip_minutes"),
        F.coalesce("tips", F.lit(0)).alias("tips"),
        # What the rider paid before tip.
        F.when(F.expr(HAS_FARE), F.col("base_passenger_fare") + sum(F.coalesce(c, F.lit(0)) for c in extras)).alias("rider_total"),
        F.coalesce(F.col("cbd_congestion_fee") > 0, F.lit(False)).alias("paid_fee"),
        # Some pickups are logged before the request. Those waits are left out, but the trips stay.
        F.when(wait.between(0, 120), wait).alias("wait_minutes"),
    )


def summarize(trips):
    return trips.groupBy(*HOURLY, "pickup_zone_id").agg(
        F.count("*").alias("trips"),
        F.count_if("paid_fee").alias("trips_paying_fee"),
        F.count("wait_minutes").alias("trips_with_wait"),
        F.count("rider_total").alias("trips_with_fare"),
        *[F.sum(c).alias(c) for c in TOTALS],
    )


def roll_up(summary, *keys):
    counts = ["trips", "trips_paying_fee", "trips_with_wait", "trips_with_fare"]
    return summary.groupBy(*keys).agg(
        *[F.sum(c).alias(c) for c in counts],
        *[F.round(F.sum(c), 2).alias(c) for c in TOTALS],
    )


def process(spark, path, month):
    flagged, names = flag(spark.read.parquet(str(path)), month)
    # Cached so both tables below come from one pass over the trips.
    summary = summarize(clean(flagged, names)).persist()
    roll_up(summary, *HOURLY).coalesce(1).write.mode("overwrite").parquet(str(OUT / "hourly" / f"month={month}"))
    roll_up(summary, "pickup_zone_id", "company").coalesce(1).write.mode("overwrite").parquet(str(OUT / "zones" / f"month={month}"))
    summary.unpersist()
    # Written last, so its _SUCCESS file means the whole month is done.
    quality(flagged, names).write.mode("overwrite").parquet(str(OUT / "quality" / f"month={month}"))


def get_spark():
    # Otherwise Spark workers use whichever python3 is first on PATH, which may be too old.
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    spark = (SparkSession.builder.master("local[6]").appName("nyc-rideshare")
             .config("spark.driver.memory", "3g")
             .config("spark.sql.shuffle.partitions", 12)
             .config("spark.ui.enabled", "false")
             .getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def main(start, end):
    RAW.mkdir(parents=True, exist_ok=True)
    todo = [m for m in month_range(start, end) if not (OUT / "quality" / f"month={m}" / "_SUCCESS").exists()]
    # A run that stops right after finishing a month can leave its raw file behind.
    for month in set(month_range(start, end)) - set(todo):
        (RAW / f"{month}.parquet").unlink(missing_ok=True)
    spark = get_spark()
    # Download the next month while Spark works on this one. At most two raw files are on disk.
    with ThreadPoolExecutor(1) as pool:
        following = pool.submit(download, todo[0]) if todo else None
        for i, month in enumerate(todo):
            path = following.result()
            if i + 1 < len(todo):
                following = pool.submit(download, todo[i + 1])
            process(spark, path, month)
            path.unlink()
            print(f"{month} done", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
