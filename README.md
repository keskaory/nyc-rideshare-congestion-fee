# NYC rideshare trips after the congestion fee

On January 5, 2025, New York began charging a $1.50 fee on Uber and Lyft trips to, from, within or through Manhattan's congestion zone, which covers local streets south of 60th Street. This project uses Spark to summarize 482.9 million trips from 2024 and 2025 and compares trips that touch the zone with trips that don't.

**[View the dashboard on Tableau Public](https://public.tableau.com/app/profile/kaory.gatmaitan/viz/NYCridesharetripsaftercongestionfee/Dashboard1)**

## What changed

Trips that start or end in the fee zone fell 3.6% per day in 2025, while trips elsewhere grew 4.9%. The fee zone did worse than the rest of the city in all 12 months.

| | Fee zone 2024 | Fee zone 2025 | Change | Elsewhere 2024 | Elsewhere 2025 | Change |
|---|---|---|---|---|---|---|
| Trips per day | 226,823 | 218,647 | -3.6% | 428,235 | 449,027 | +4.9% |
| Average rider cost before tip | $41.37 | $45.60 | +10.2% | $26.45 | $26.51 | +0.2% |
| Average driver pay per trip | $23.85 | $25.19 | +5.6% | $18.29 | $18.70 | +2.3% |
| Average wait, request to pickup (minutes) | 4.55 | 4.51 | -1.0% | 4.73 | 4.96 | +4.8% |

- Riders paid $4.23 more per fee-zone trip. The fee is $1.50 of that. Most of the rest is a higher base fare.
- Uber and Lyft moved in opposite directions. Uber's fee-zone trips fell 7.9% per day and Lyft's rose 9.2%.

These numbers cover January 5 to December 31 in both years, without February 29, so each year has the same 361 calendar dates.

## What this can't show

- The comparison shows what changed after the fee. It doesn't prove the fee caused it. Price changes, competition between Uber and Lyft, and transit use could all play a part.
- There is only one year of data from before the fee, so an earlier trend could explain some of the gap.
- "Elsewhere" isn't untouched by the fee. About 3% of those trips paid it in 2025, probably because they passed through the zone.

## How it works

1. `pipeline.py` downloads one month at a time, checks and summarizes it with Spark, then deletes the raw file. The full 11.7 GB never has to fit on disk, and a stopped run picks up where it left off.
2. `export.py` checks that no days are missing, the tables agree and the fee-zone list matches the data, then writes the CSV files in `tableau/`.
3. `analysis.py` prints the 2024 and 2025 comparison, including the split by company.

[docs/tableau_guide.md](docs/tableau_guide.md) explains how the dashboard is built.

### Choices worth knowing about

- The data has no fee-zone label for 2024. I marked the 38 pickup zones where at least 95% of trips paid the fee from February to December 2025, and used the same list for both years. The export stops if the list and the data disagree.
- Trips with no driver pay, time or distance are dropped. That is 0.04% of trips overall and about 0.1% in the worst month.
- About 184,000 August 2025 trips have a $0 fare in the source. Nearly all are Lyft trips from August 16 to 18 with normal distances and driver pay. They stay in the trip counts but are left out of fare averages.
- Some pickups are logged before the request. Those trips count, but their wait times don't.

## Run it

You need Java 17 or later, Python 3.11 or later, and `curl`.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p data
curl -o data/taxi_zone_lookup.csv https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv
.venv/bin/python -m pytest
.venv/bin/python pipeline.py 2024-01 2025-12
.venv/bin/python export.py
.venv/bin/python analysis.py
```

On a Mac that syncs the Desktop to iCloud, keep the project somewhere else. iCloud can offload Spark's files and make it hang.

Data: [NYC Taxi and Limousine Commission trip records](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
