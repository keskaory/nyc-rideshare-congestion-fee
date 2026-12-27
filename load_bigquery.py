"""Copy the CSV files to BigQuery so dbt can build the same models there.

Usage: GCP_PROJECT=your-project-id python load_bigquery.py
"""
import os

from google.cloud import bigquery

from export import DEST

TABLES = ["trips_hourly", "trips_by_pickup_zone", "trips_by_region"]


def main():
    client = bigquery.Client(project=os.environ["GCP_PROJECT"], location="US")
    client.create_dataset("rideshare_raw", exists_ok=True)
    config = bigquery.LoadJobConfig(source_format="CSV", autodetect=True, skip_leading_rows=1, write_disposition="WRITE_TRUNCATE")
    for name in TABLES:
        path = DEST / f"{name}.csv"
        with path.open("rb") as file:
            job = client.load_table_from_file(file, f"rideshare_raw.{name}", job_config=config).result()
        with path.open() as file:
            expected = sum(1 for _ in file) - 1
        assert job.output_rows == expected, f"{name}: loaded {job.output_rows} of {expected} rows"
        print(f"{name}: {job.output_rows:,} rows")


if __name__ == "__main__":
    main()
