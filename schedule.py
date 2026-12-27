"""Run the whole pipeline with Dagster when the city publishes a new month.

Usage: dagster dev -f schedule.py   (keeps checking every morning)
       python schedule.py           (checks once)
"""
import csv
import subprocess
import sys

import dagster as dg

import export
import pipeline

START = export.START


def is_published(month):
    """True if all three files for a month can be downloaded."""
    # Each address needs its own -o, or curl prints the headers too.
    targets = [arg for kind in pipeline.FILES for arg in ("-o", "/dev/null", pipeline.URL.format(kind, month))]
    codes = subprocess.run(["curl", "-sSI", "--retry", "3", "-w", "%{http_code} ", *targets],
                           check=True, capture_output=True, text=True).stdout.split()
    # The server answers 403 for files that do not exist yet. Anything else is a real problem.
    assert set(codes) <= {"200", "403", "404"}, f"unexpected answer from the data server: {codes}"
    return codes == ["200"] * len(pipeline.FILES)


def run(*command):
    """Each step gets its own process, so a retry after a Spark crash starts clean."""
    subprocess.run([sys.executable, *command], check=True)


def last_refresh():
    """The newest month that made it through every step, not just Spark."""
    marker = pipeline.OUT / "last_refresh"
    return marker.read_text() if marker.exists() else ""


def finished_months():
    return sorted(f.parent.name.removeprefix("month=") for f in (pipeline.OUT / "quality").glob("month=*/_SUCCESS"))


def latest_published():
    """The newest month available, looking forward from the last finished one."""
    month = (finished_months() or [START])[-1]
    while is_published(following := pipeline.month_range(month, "9999-12", limit=2)[-1]):
        month = following
    return month


@dg.asset(retry_policy=dg.RetryPolicy(max_retries=2, delay=300))
def monthly_summaries():
    """Spark: download and summarize every month that is not finished yet."""
    run("pipeline.py", START, latest_published())
    return dg.MaterializeResult(metadata={"months": len(finished_months()), "latest": finished_months()[-1]})


@dg.asset(deps=[monthly_summaries])
def checked_csvs():
    """Check the summaries and write the CSV files."""
    run("export.py")


@dg.asset(deps=[checked_csvs])
def warehouse():
    """dbt: build and test the SQL models in DuckDB."""
    run("-m", "dbt.cli.main", "build", "--project-dir", "warehouse", "--profiles-dir", "warehouse")


@dg.asset(deps=[warehouse])
def fee_effect():
    """Estimate the effect of the fee, then record that the whole refresh worked."""
    run("effect.py")
    # Use the newest exported month, in case this step was run on its own.
    with open(export.DEST / "data_quality.csv") as f:
        (pipeline.OUT / "last_refresh").write_text(max(row["month"] for row in csv.DictReader(f)))


# One step at a time, because Spark needs most of a laptop's memory.
refresh = dg.define_asset_job("refresh", selection=dg.AssetSelection.all(), executor_def=dg.in_process_executor)


@dg.schedule(job=refresh, cron_schedule="0 6 * * *", execution_timezone="America/New_York")
def daily_check():
    latest = latest_published()
    if latest == last_refresh():
        return dg.SkipReason(f"nothing newer than {latest}")
    return dg.RunRequest()


defs = dg.Definitions(assets=[monthly_summaries, checked_csvs, warehouse, fee_effect], jobs=[refresh], schedules=[daily_check])


if __name__ == "__main__":
    decision = daily_check()
    if isinstance(decision, dg.SkipReason):
        print(decision.skip_message)
    else:
        run("-m", "dagster", "job", "execute", "-f", __file__, "-j", "refresh")
