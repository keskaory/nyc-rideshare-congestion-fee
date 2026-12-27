"""Summarize NYC Uber, Lyft and taxi trips with Spark, one month at a time.

Usage: python pipeline.py 2023-01 2025-12
"""
import fcntl
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from pyspark.sql import SparkSession, functions as F

URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/{}_tripdata_{}.parquet"
FILES = ["fhvhv", "yellow", "green"]  # fhvhv is Uber and Lyft
LOOKUP_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
RAW = Path("data/raw")
OUT = Path("data/summary")
LOOKUP = Path("data/taxi_zone_lookup.csv")

# Pickup zones where at least 95% of trips paid the congestion fee. export.py checks this list against the data.
# The next busy zone (Lincoln Square East) is near 70% because the 60th Street boundary cuts through it.
FEE_ZONES = [
    4, 12, 13, 45, 48, 50, 68, 79, 87, 88, 90, 100, 107, 113, 114, 125, 137, 144, 148,
    158, 161, 162, 163, 164, 170, 186, 209, 211, 224, 229, 230, 231, 232, 233, 234, 246, 249, 261,
]
OTHER_MANHATTAN = [
    24, 41, 42, 43, 74, 75, 103, 104, 105, 116, 120, 127, 128, 140, 141, 142, 143, 151, 152, 153,
    166, 194, 202, 236, 237, 238, 239, 243, 244, 262, 263,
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


def month_range(start, end, limit=None):
    y, m = map(int, start.split("-"))
    months = []
    while f"{y}-{m:02}" <= end and len(months) != limit:
        months.append(f"{y}-{m:02}")
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    return months


def download(month):
    folder = RAW / month
    folder.mkdir(exist_ok=True)
    for kind in FILES:
        path = folder / f"{kind}.parquet"
        if not path.exists():
            part = path.with_suffix(".part")
            subprocess.run(["curl", "-fsS", "--retry", "3", "--speed-limit", "1000", "--speed-time", "60",
                            "-o", part, URL.format(kind, month)], check=True)
            part.rename(path)
    return folder


def region():
    """Where a trip starts or ends: the fee zone first, then the rest of Manhattan."""
    def touches(zones):
        return F.coalesce(F.col("PULocationID").isin(zones), F.lit(False)) | F.coalesce(F.col("DOLocationID").isin(zones), F.lit(False))
    return (F.when(touches(FEE_ZONES), "Fee zone").when(touches(OTHER_MANHATTAN), "Rest of Manhattan")
            .otherwise("Outside Manhattan"))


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
        F.when(region() == "Fee zone", "Fee zone").otherwise("Elsewhere").alias("area"),
        region().alias("region"),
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
    return trips.groupBy(*HOURLY, "region", "pickup_zone_id").agg(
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


def read_taxis(spark, folder, month):
    """Yellow and green taxi trips, with a flag for the ones to keep."""
    def one(kind, pickup):
        return spark.read.parquet(str(folder / f"{kind}.parquet")).select(
            F.to_date(pickup).alias("trip_date"), region().alias("region"),
            # 0 means the fare was set by an app such as Uber, Curb or Arro.
            F.coalesce(F.col("payment_type") == 0, F.lit(False)).alias("app_fare"),
            # A negative fare is a refund, except on app-fare trips. Many of those from 2025 are real rides
            # with a negative base fare but a normal length and total. About 10% have no distance.
            F.expr(f"(coalesce(fare_amount, 0) > 0 or coalesce(payment_type = 0, false)) and coalesce(date_format({pickup}, 'yyyy-MM'), '') = '{month}'").alias("keep"))
    return one("yellow", "tpep_pickup_datetime").unionByName(one("green", "lpep_pickup_datetime"))


def count_taxis(taxis):
    return taxis.where("keep").groupBy("trip_date", F.lit("Taxi").alias("service"), "region").agg(
        F.count("*").alias("trips"), F.count_if("app_fare").alias("app_fare_trips"))


def taxi_quality(taxis):
    return taxis.agg(F.count("*").alias("raw_taxi_trips"), F.count_if("keep").alias("kept_taxi_trips"))


def process(spark, folder, month):
    flagged, names = flag(spark.read.parquet(str(folder / "fhvhv.parquet")), month)
    taxis = read_taxis(spark, folder, month)
    # Cached so the app tables below come from one pass over the trips.
    summary = summarize(clean(flagged, names)).persist()
    roll_up(summary, *HOURLY).coalesce(1).write.mode("overwrite").parquet(str(OUT / "hourly" / f"month={month}"))
    roll_up(summary, "pickup_zone_id", "company").coalesce(1).write.mode("overwrite").parquet(str(OUT / "zones" / f"month={month}"))
    apps = summary.groupBy("trip_date", F.col("company").alias("service"), "region").agg(
        F.sum("trips").alias("trips"), F.lit(0).cast("long").alias("app_fare_trips"))
    apps.unionByName(count_taxis(taxis)).coalesce(1).write.mode("overwrite").parquet(str(OUT / "regions" / f"month={month}"))
    summary.unpersist()
    # Written last, so its _SUCCESS file means the whole month is done.
    quality(flagged, names).crossJoin(taxi_quality(taxis)).write.mode("overwrite").parquet(str(OUT / "quality" / f"month={month}"))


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
    assert all(re.fullmatch(r"\d{4}-\d{2}", m) for m in (start, end)), "months must look like 2025-01"
    assert start <= end, "the first month must come before the last"
    RAW.mkdir(parents=True, exist_ok=True)
    # Two runs would overwrite each other's files. The system releases this lock even after a crash.
    with open(RAW / ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("another run is already in progress")
        # export.py needs the zone names, so get them before spending time on trips.
        if not LOOKUP.exists():
            part = LOOKUP.with_suffix(".part")
            subprocess.run(["curl", "-fsS", "--retry", "3", "-o", str(part), LOOKUP_URL], check=True)
            part.rename(LOOKUP)
        run_months(start, end)


def run_months(start, end):
    todo = [m for m in month_range(start, end) if not (OUT / "quality" / f"month={m}" / "_SUCCESS").exists()]
    # A run that stops right after finishing a month can leave its raw files behind.
    for month in set(month_range(start, end)) - set(todo):
        shutil.rmtree(RAW / month, ignore_errors=True)
    spark = get_spark()
    # Download the next month while Spark works on this one. At most two months of raw files are on disk.
    with ThreadPoolExecutor(1) as pool:
        following = pool.submit(download, todo[0]) if todo else None
        for i, month in enumerate(todo):
            folder = following.result()
            if i + 1 < len(todo):
                following = pool.submit(download, todo[i + 1])
            process(spark, folder, month)
            shutil.rmtree(folder)
            print(f"{month} done", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
