from datetime import datetime

import pytest

import pipeline as p

T = datetime(2025, 1, 6, 9, 10)
GOOD = dict(hvfhs_license_num="HV0003", request_datetime=datetime(2025, 1, 6, 9, 5), pickup_datetime=T,
            PULocationID=161, DOLocationID=7, trip_miles=2.0, trip_time=600, base_passenger_fare=20.0,
            tolls=0.0, bcf=0.5, sales_tax=1.0, congestion_surcharge=2.75, airport_fee=0.0,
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
    assert t.rider_total == pytest.approx(25.75)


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
    assert (total.trips, total.trips_with_fare, total.rider_total) == (2, 1, pytest.approx(25.75))


def test_negative_wait_keeps_trip_without_wait(spark):
    _, [t] = run(spark, dict(request_datetime=datetime(2025, 1, 6, 9, 30)))
    assert t.wait_minutes is None


def test_files_without_fee_column(spark):
    _, [t] = run(spark, {}, drop=["cbd_congestion_fee"])
    assert t.paid_fee is False and t.rider_total == pytest.approx(24.25)


def test_month_range():
    assert p.month_range("2024-11", "2025-02") == ["2024-11", "2024-12", "2025-01", "2025-02"]
