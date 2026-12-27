import shutil
from datetime import datetime

import pytest
from pyspark.sql import functions as F

import export
import pipeline as p

T = datetime(2025, 1, 6, 9, 10)
GOOD = dict(hvfhs_license_num="HV0003", request_datetime=datetime(2025, 1, 6, 9, 5), pickup_datetime=T,
            PULocationID=161, DOLocationID=7, trip_miles=2.0, trip_time=600, base_passenger_fare=20.0,
            tolls=6.0, bcf=0.5, sales_tax=1.0, congestion_surcharge=2.75, airport_fee=2.5,
            tips=3.0, driver_pay=15.0, cbd_congestion_fee=1.5)


@pytest.fixture(scope="module")
def spark():
    return p.get_spark()


def run(spark, *changes, drop=()):
    raw = spark.createDataFrame([{**GOOD, **c} for c in changes]).drop(*drop)
    flagged, names = p.flag(raw, "2025-01")
    return p.quality(flagged, names).first(), p.clean(flagged, names).collect()


def test_good_trip(spark):
    q, [t] = run(spark, {})
    assert q.raw_trips == q.kept_trips == 1
    assert (t.company, t.area, t.trip_hour, t.paid_fee) == ("Uber", "Fee zone", 9, True)
    assert t.wait_minutes == 5 and t.trip_minutes == 10
    assert t.rider_total == pytest.approx(34.25)


def test_area_uses_either_end(spark):
    _, trips = run(spark, dict(PULocationID=7, DOLocationID=161), dict(PULocationID=7, DOLocationID=7))
    assert [t.area for t in trips] == ["Fee zone", "Elsewhere"]


def test_bad_rows_are_counted_and_dropped(spark):
    q, trips = run(spark, {}, dict(driver_pay=None), dict(trip_time=0),
                   dict(trip_miles=0.0), dict(hvfhs_license_num="HV0002"), dict(pickup_datetime=datetime(2025, 2, 1)))
    assert (q.raw_trips, q.kept_trips, len(trips)) == (6, 1, 1)
    assert q.bad_pay == q.bad_time == q.bad_miles == q.unknown_company == q.wrong_month == 1


def test_trip_without_fare_is_kept_out_of_fare_totals(spark):
    q, trips = run(spark, {}, dict(base_passenger_fare=0.0))
    assert (q.kept_trips, q.kept_without_fare) == (2, 1)
    assert trips[1].driver_pay == 15 and trips[1].base_passenger_fare is None and trips[1].rider_total is None
    [total] = p.summarize(p.clean(*p.flag(spark.createDataFrame([GOOD, {**GOOD, "base_passenger_fare": 0.0}]), "2025-01"))).collect()
    assert (total.trips, total.trips_with_fare, total.rider_total) == (2, 1, pytest.approx(34.25))


def test_impossible_wait_keeps_trip_without_wait(spark):
    _, trips = run(spark, dict(request_datetime=datetime(2025, 1, 6, 9, 30)), dict(request_datetime=datetime(2025, 1, 6, 7, 0)))
    assert [t.wait_minutes for t in trips] == [None, None]


def test_missing_charges_count_as_zero(spark):
    _, trips = run(spark, {}, dict(tolls=None, airport_fee=None))
    assert trips[1].rider_total == pytest.approx(25.75)


def test_files_without_fee_column(spark):
    _, [t] = run(spark, {}, drop=["cbd_congestion_fee"])
    assert t.paid_fee is False and t.rider_total == pytest.approx(32.75)


def test_month_range():
    assert p.month_range("2024-11", "2025-02") == ["2024-11", "2024-12", "2025-01", "2025-02"]


def test_main_saves_totals_and_resumes(spark, tmp_path, monkeypatch):
    monkeypatch.setattr(p, "RAW", tmp_path / "raw")
    monkeypatch.setattr(p, "OUT", tmp_path / "summary")
    downloads = []

    def fake_download(month):
        downloads.append(month)
        path = p.RAW / f"{month}.parquet"
        trips = [GOOD, {**GOOD, "PULocationID": 162}, {**GOOD, "driver_pay": 0.0}]
        spark.createDataFrame(trips).coalesce(1).write.parquet(str(tmp_path / f"trips{len(downloads)}"))
        next((tmp_path / f"trips{len(downloads)}").glob("part-*.parquet")).rename(path)
        return path

    monkeypatch.setattr(p, "download", fake_download)
    p.main("2025-01", "2025-01")
    [row] = spark.read.parquet(str(p.OUT / "hourly")).collect()
    assert (row.trips, row.driver_pay, row.rider_total) == (2, 30, pytest.approx(68.5))
    assert spark.read.parquet(str(p.OUT / "zones")).count() == 2
    assert not list(p.RAW.iterdir())

    # A finished month is skipped, and its leftover raw file is removed.
    (p.RAW / "2025-01.parquet").touch()
    p.main("2025-01", "2025-01")
    assert len(downloads) == 1 and not list(p.RAW.iterdir())

    # Without the quality table the month is not finished, so it runs again.
    shutil.rmtree(p.OUT / "quality")
    p.main("2025-01", "2025-01")
    assert len(downloads) == 2


@pytest.fixture(scope="module")
def exported(spark):
    """The three published CSV files, in the shape check() expects."""
    hourly, zones, quality = (spark.read.csv(f"tableau/{name}.csv", header=True)
                              for name in ["trips_hourly", "trips_by_pickup_zone", "data_quality"])
    numbers = [F.col(c).cast("long").alias(c) for c in ["raw_trips", "kept_trips", "kept_without_fare"]]
    return (hourly.withColumn("month", F.substring("trip_date", 1, 7)).cache(),
            zones.withColumn("month", F.substring("month_start", 1, 7))
            .withColumn("pickup_zone_id", F.col("pickup_zone_id").cast("int")).cache(),
            quality.select("month", *numbers).cache())


def test_check_accepts_published_data(exported):
    export.check(*exported)


AUGUST = "month = '2025-08'"


def double_august(df, *columns):
    return df.withColumns({c: F.when(F.expr(AUGUST), F.col(c) * 2).otherwise(F.col(c)) for c in columns})


@pytest.mark.parametrize("message, change", [
    ("without a fare", lambda h, z, q: (h, z, q.withColumn("kept_without_fare", F.when(F.expr(AUGUST), F.col("kept_trips")).otherwise(0)))),
    ("unusual number", lambda h, z, q: (double_august(h, "trips"), double_august(z, "trips"), double_august(q, "raw_trips", "kept_trips"))),
    # Relabel an hour instead of removing it, so the totals still agree.
    ("missing hours", lambda h, z, q: (h.withColumn("trip_hour", F.when(F.col("trip_date") == "2025-08-15", "0").otherwise(F.col("trip_hour"))), z, q)),
    ("area labels", lambda h, z, q: (h.withColumn("area", F.when(F.col("area") == "Fee zone", "Elsewhere").otherwise("Fee zone")), z, q)),
])
def test_check_rejects_bad_data(exported, message, change):
    with pytest.raises(AssertionError, match=message):
        export.check(*change(*exported))
