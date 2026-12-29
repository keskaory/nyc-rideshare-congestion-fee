import shutil
import subprocess
from datetime import date, datetime

import dagster as dg
import pytest
from pyspark.sql import functions as F

import numpy as np
import pandas as pd

import effect
import export
import pipeline as p
import schedule

T = datetime(2025, 1, 6, 9, 3)
GOOD = dict(hvfhs_license_num="HV0003", request_datetime=datetime(2025, 1, 6, 8, 58), pickup_datetime=T,
            PULocationID=161, DOLocationID=7, trip_miles=2.0, trip_time=600, base_passenger_fare=20.0,
            tolls=6.0, bcf=0.5, sales_tax=1.0, congestion_surcharge=2.75, airport_fee=2.5,
            tips=3.0, driver_pay=15.0, cbd_congestion_fee=1.5)


@pytest.fixture(autouse=True)
def zone_names_already_downloaded(tmp_path_factory, monkeypatch):
    lookup = tmp_path_factory.mktemp("lookup") / "zones.csv"
    lookup.touch()
    monkeypatch.setattr(p, "LOOKUP", lookup)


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


def test_regions(spark):
    # 161 is in the fee zone, 236 is the Upper East Side, 7 is in Queens and 265 is outside the city.
    pairs = [(236, 161), (236, 7), (7, 265), (None, 236)]
    _, trips = run(spark, *[dict(PULocationID=a, DOLocationID=b) for a, b in pairs])
    assert [t.region for t in trips] == ["Fee zone", "Rest of Manhattan", "Outside Manhattan", "Rest of Manhattan"]


def test_summary_adds_up_trips(spark):
    raw = spark.createDataFrame([GOOD, GOOD, {**GOOD, "request_datetime": datetime(2025, 1, 6, 9, 30)}])
    [total] = p.summarize(p.clean(*p.flag(raw, "2025-01"))).collect()
    assert (total.trips, total.trips_with_wait, total.wait_minutes) == (3, 2, 10)
    assert total.driver_pay == 45 and total.rider_total == pytest.approx(3 * 34.25)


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


TAXI = dict(PULocationID=161, DOLocationID=7, payment_type=1, fare_amount=12.0, trip_distance=1.0)


def write_month(spark, tmp_path, month):
    """Three small raw files. Spark writes folders, so take the single file out of each."""
    year, m = map(int, month.split("-"))
    pickup = datetime(year, m, 6, 9, 3)
    app = {**GOOD, "request_datetime": datetime(year, m, 6, 8, 58), "pickup_datetime": pickup}
    files = {
        "fhvhv": [app, {**app, "PULocationID": 162}, {**app, "driver_pay": 0.0}],
        # A normal trip, an app-fare trip with a negative fare and no distance, a refund and a trip from another month.
        "yellow": [{**TAXI, "tpep_pickup_datetime": pickup, **c} for c in (
            {}, dict(payment_type=0, trip_distance=0.0, fare_amount=-4.75), dict(fare_amount=-12.0), dict(tpep_pickup_datetime=datetime(2009, 1, 1)))],
        "green": [{**TAXI, "lpep_pickup_datetime": pickup, "PULocationID": 7}],
    }
    folder = p.RAW / month
    folder.mkdir()
    for kind, rows in files.items():
        out = tmp_path / f"{month}-{kind}"
        spark.createDataFrame(rows).coalesce(1).write.mode("overwrite").parquet(str(out))
        next(out.glob("part-*.parquet")).rename(folder / f"{kind}.parquet")
    return folder


def test_main_saves_totals_and_resumes(spark, tmp_path, monkeypatch):
    monkeypatch.setattr(p, "RAW", tmp_path / "raw")
    monkeypatch.setattr(p, "OUT", tmp_path / "summary")
    downloads = []

    def fake_download(month):
        downloads.append(month)
        return write_month(spark, tmp_path, month)

    monkeypatch.setattr(p, "download", fake_download)
    p.main("2025-01", "2025-02")
    assert downloads == ["2025-01", "2025-02"] and [f.name for f in p.RAW.iterdir()] == [".lock"]
    rows = spark.read.parquet(str(p.OUT / "hourly")).collect()
    assert [(r.trips, r.driver_pay, r.rider_total) for r in rows] == [(2, 30, pytest.approx(68.5))] * 2
    assert spark.read.parquet(str(p.OUT / "zones")).count() == 4
    regions = spark.read.parquet(str(p.OUT / "regions" / "month=2025-01")).collect()
    assert {(r.service, r.region, r.trips, r.app_fare_trips) for r in regions} == {
        ("Uber", "Fee zone", 2, 0), ("Taxi", "Fee zone", 2, 1), ("Taxi", "Outside Manhattan", 1, 0)}
    q = spark.read.parquet(str(p.OUT / "quality" / "month=2025-01")).first()
    assert (q.raw_trips, q.kept_trips, q.raw_taxi_trips, q.kept_taxi_trips) == (3, 2, 5, 3)

    # Finished months are skipped, and leftover raw files are removed.
    (p.RAW / "2025-01").mkdir()
    p.main("2025-01", "2025-02")
    assert len(downloads) == 2 and [f.name for f in p.RAW.iterdir()] == [".lock"]

    # Without its quality table a month is not finished, so it runs again.
    shutil.rmtree(p.OUT / "quality" / "month=2025-01")
    p.main("2025-01", "2025-02")
    assert downloads[2:] == ["2025-01"]


def test_download_only_keeps_complete_files(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "RAW", tmp_path)

    def fake_curl(command, check):
        assert check and "-fsS" in command
        path = command[command.index("-o") + 1]
        assert path.suffix == ".part"
        if "green" in command[-1]:
            raise OSError("connection lost")
        path.write_text(command[-1])

    monkeypatch.setattr(p.subprocess, "run", fake_curl)
    with pytest.raises(OSError):
        p.download("2025-01")
    assert sorted(f.name for f in (tmp_path / "2025-01").iterdir()) == ["fhvhv.parquet", "yellow.parquet"]
    assert (tmp_path / "2025-01" / "yellow.parquet").read_text().endswith("yellow_tripdata_2025-01.parquet")


def test_zone_names_are_downloaded_once(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "RAW", tmp_path / "raw")
    monkeypatch.setattr(p, "LOOKUP", tmp_path / "zones.csv")
    monkeypatch.setattr(p, "run_months", lambda *_: None)
    calls = []
    monkeypatch.setattr(p.subprocess, "run", lambda command, **_: calls.append((tmp_path / "zones.part").write_text("ok")))
    p.main("2025-01", "2025-01")
    p.main("2025-01", "2025-01")
    assert len(calls) == 1 and (tmp_path / "zones.csv").read_text() == "ok"


def test_months_must_be_written_in_full():
    with pytest.raises(AssertionError, match="2025-01"):
        p.main("2024-01", "2025-1")


@pytest.fixture(scope="module")
def exported(spark):
    """The published CSV files for 2024 and 2025, in the shape check() expects."""
    def read(name, month):
        return spark.read.csv(f"tableau/{name}.csv", header=True).withColumn("month", F.expr(month)).where("month between '2024-01' and '2025-12'")

    quality = read("data_quality", "month")
    return {
        "hourly": read("trips_hourly", "substring(trip_date, 1, 7)").cache(),
        "zones": read("trips_by_pickup_zone", "substring(month_start, 1, 7)")
        .withColumn("pickup_zone_id", F.col("pickup_zone_id").cast("int")).cache(),
        "quality": quality.select("month", *[F.col(c).cast("long").alias(c) for c in quality.columns if c != "month"]).cache(),
        "regions": read("trips_by_region", "substring(trip_date, 1, 7)").cache(),
    }


def test_check_accepts_published_data(exported):
    export.check(**exported, start="2024-01")


def test_check_rejects_a_missing_month(exported):
    with pytest.raises(AssertionError, match="2023-12"):
        export.check(**exported, start="2023-12")


def when(condition, column, value):
    """Change one column on the rows that match."""
    return lambda df: df.withColumn(column, F.when(F.expr(condition), F.expr(value)).otherwise(F.col(column)))


AUGUST = "month = '2025-08'"


@pytest.mark.parametrize("message, changes", [
    ("a company is missing", dict(hourly=lambda df: df.where(f"not ({AUGUST} and company = 'Lyft')"))),
    ("totals differ", dict(hourly=when(AUGUST, "trips", "trips + 1"))),
    # Swapped labels keep the monthly total the same.
    ("company totals differ", dict(hourly=when(AUGUST, "company", "if(company = 'Uber', 'Lyft', 'Uber')"))),
    ("1% of trips dropped", dict(quality=when(AUGUST, "raw_trips", "raw_trips * 2"))),
    ("5% of taxi trips dropped", dict(quality=when(AUGUST, "raw_taxi_trips", "raw_taxi_trips * 2"))),
    ("without a fare", dict(quality=when(AUGUST, "kept_without_fare", "kept_trips"))),
    ("unusual number", {t: when(AUGUST, "trips", "trips * 2") for t in ("hourly", "zones")}
     | dict(quality=lambda df: when(AUGUST, "raw_trips", "raw_trips * 2")(when(AUGUST, "kept_trips", "kept_trips * 2")(df)))),
    ("unexpected fee data", dict(hourly=when(AUGUST, "trips_paying_fee", "0"))),
    # Relabel hours instead of removing them, so the totals still agree.
    ("missing hours", dict(hourly=when("trip_date = '2025-08-15' and company = 'Lyft'", "trip_hour", "0"))),
    ("missing waits", dict(hourly=when(AUGUST, "trips_with_wait", "0"))),
    ("unusual rider cost", dict(hourly=when(AUGUST, "rider_total", "cast(rider_total as double) * 100"))),
    ("unusual driver pay", dict(hourly=when(AUGUST, "driver_pay", "0D"))),
    ("region totals differ", dict(regions=when(f"{AUGUST} and service = 'Uber'", "region", "'Fee zone'"))),
    ("taxi totals differ", dict(regions=when(f"{AUGUST} and service = 'Taxi'", "trips", "trips + 1"))),
    ("missing taxi days", dict(regions=when("trip_date = '2025-08-15' and service = 'Taxi'", "trip_date", "'2025-08-14'"))),
    ("zone list disagrees", dict(zones=when("pickup_zone_id = 161", "trips_paying_fee", "0"))),
    ("area labels", dict(hourly=when("area = 'Elsewhere'", "trips_paying_fee", "trips_paying_fee * 2"))),
])
def test_check_rejects_bad_data(exported, message, changes):
    changed = {name: changes[name](df) if name in changes else df for name, df in exported.items()}
    with pytest.raises(AssertionError, match=message):
        export.check(**changed, start="2024-01")


@pytest.mark.parametrize("codes, expected", [("200 200 200 ", True), ("200 200 403 ", False), ("500 200 200 ", None)])
def test_month_needs_all_three_files(monkeypatch, codes, expected):
    def fake_curl(command, **_):
        assert command.count("-o") == 3
        return subprocess.CompletedProcess(command, 0, stdout=codes)

    monkeypatch.setattr(schedule.subprocess, "run", fake_curl)
    if expected is None:
        with pytest.raises(AssertionError, match="unexpected answer"):
            schedule.is_published("2026-01")
    else:
        assert schedule.is_published("2026-01") is expected


def test_schedule_retries_until_every_step_works(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "OUT", tmp_path)
    monkeypatch.setattr(schedule, "is_published", lambda month: month <= "2026-01")
    monkeypatch.setattr(export, "DEST", tmp_path)
    (tmp_path / "data_quality.csv").write_text("month\n2025-12\n")
    broken = {"export.py"}

    def fake_run(step, *_):
        if step in broken:
            raise subprocess.CalledProcessError(1, step)
        if step == "pipeline.py":
            done = tmp_path / "quality" / "month=2026-01"
            done.mkdir(parents=True, exist_ok=True)
            (done / "_SUCCESS").touch()
        if step == "export.py":
            (tmp_path / "data_quality.csv").write_text("month\n2025-12\n2026-01\n")

    monkeypatch.setattr(schedule, "run", fake_run)
    job = schedule.defs.resolve_job_def("refresh")
    assert isinstance(schedule.daily_check(), dg.RunRequest)
    assert not job.execute_in_process(raise_on_error=False).success
    # Spark finished the month, but the export failed, so tomorrow has to try again.
    assert isinstance(schedule.daily_check(), dg.RunRequest)
    # Running only the last step by hand must not hide the failed export.
    schedule.fee_effect()
    assert isinstance(schedule.daily_check(), dg.RunRequest)
    broken.clear()
    assert job.execute_in_process().success
    assert "2026-01" in schedule.daily_check().skip_message


def test_only_one_run_at_a_time(tmp_path, monkeypatch):
    monkeypatch.setattr(p, "RAW", tmp_path)
    monkeypatch.setattr(p, "run_months", lambda *_: p.main("2025-01", "2025-01"))
    with pytest.raises(SystemExit, match="already in progress"):
        p.main("2025-01", "2025-01")


def test_export_skips_unfinished_months_and_keeps_old_files(exported, tmp_path, monkeypatch):
    for name, table in exported.items():
        rows = table if name != "quality" else table.where("month < '2025-12'")
        rows.write.partitionBy("month").parquet(str(tmp_path / name))
    monkeypatch.setattr(export, "OUT", tmp_path)
    monkeypatch.setattr(export, "DEST", tmp_path / "csv")
    seen = {}
    monkeypatch.setattr(export, "check", lambda h, z, q, r: seen.update(
        {n: t.agg(F.max("month")).first()[0] for n, t in zip(["hourly", "zones", "regions"], [h, z, r])}) or 1 / 0)
    (tmp_path / "csv").mkdir()
    (tmp_path / "csv" / "trips_hourly.csv").write_text("old")
    with pytest.raises(ZeroDivisionError):
        export.main()
    assert seen == dict.fromkeys(["hourly", "zones", "regions"], "2025-11")

    def fail_on_regions(df, name):
        assert name != "trips_by_region.csv", "disk full"
        (export.DEST / f"{name}.tmp").write_text("new")

    lookup = tmp_path / "lookup.csv"
    lookup.write_text("LocationID,Borough,Zone\n" + "".join(f"{z},Manhattan,x\n" for z in p.FEE_ZONES + p.OTHER_MANHATTAN))
    monkeypatch.setattr(export, "LOOKUP", lookup)
    monkeypatch.setattr(export, "check", lambda *_: None)
    monkeypatch.setattr(export, "write_csv", fail_on_regions)
    with pytest.raises(AssertionError, match="disk full"):
        export.main()
    assert (tmp_path / "csv" / "trips_hourly.csv").read_text() == "old"


def test_effect_recovers_a_known_drop():
    days = pd.date_range("2023-01-01", "2025-12-31")
    noise = np.random.default_rng(0).normal(0, 0.02, len(days))
    season = 1 + 0.1 * np.sin(days.day_of_year / 58)
    # The zone was already slipping 2% a year, then lost another 8% when the fee began.
    zone = 1000 * season * np.exp(noise) * 0.98 ** (days.year - 2023) * np.where(days >= "2025-01-05", 0.92, 1)
    trips = pd.concat([pd.DataFrame(dict(trip_date=days, service="Uber", region=name, trips=n))
                       for name, n in [("Fee zone", zone), ("Rest of Manhattan", 500 * season)]])
    found = effect.estimate(effect.weekly_gap(trips, ["Uber"], "Rest of Manhattan"))
    assert found["placebo"][0] == pytest.approx(-2, abs=0.5)
    assert found["fee year"][0] == pytest.approx(-9.8, abs=0.5)
    low, high = found["difference"][1:]
    assert low < -8 < high and high - low < 2


def test_readme_matches_the_model():
    readme = open("README.md").read()
    trips = pd.read_csv("tableau/trips_by_region.csv", parse_dates=["trip_date"])
    in_readme = [line for line in readme.splitlines() if line.startswith("|") and " to " in line and "%" in line]
    assert in_readme == effect.table_rows(trips) + effect.table_rows_2026(trips)
    near, far = (effect.smallest_detectable(effect.weekly_gap(trips, ["Uber", "Lyft"], c)) for c in effect.CONTROLS)
    assert f"about {near:.1f}% against the rest of Manhattan, or {far:.1f}% against everywhere else" in readme
    pretend = effect.weekly_gap(trips, ["Uber", "Lyft"], "Outside Manhattan", zone="Rest of Manhattan")
    assert f"I got a difference of {effect.describe(pretend).split(' | ')[-1]}" in readme
    assert f"Their trips in the zone fell {-effect.zone_change_2026(trips, 'Uber + Lyft'):.1f}%" in readme
    assert f"Total trips in the zone fell {-effect.zone_change_2026(trips, 'with taxis'):.1f}%" in readme
    near, far, pretend = effect.checks_2026(trips)
    assert f"the last column with taxis is {near} and {far}" in readme
    assert f"with taxis in 2026 included, gives {pretend}" in readme
    near = -effect.quarterly_change(trips, "Rest of Manhattan").change
    assert f"between {near.min():.1f}% and {near.max():.1f}% every quarter" in readme
    far = -effect.quarterly_change(trips, "Outside Manhattan").change
    assert far.idxmax() == (2026, 1) and f"the zone lost {far.max():.1f}% against" in readme
    pretend = -effect.quarterly_change(trips, "Outside Manhattan", "Rest of Manhattan").change
    assert f"The rest of Manhattan lost {pretend[2026, 1]:.1f}% against" in readme
