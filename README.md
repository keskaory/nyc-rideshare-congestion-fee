# did nyc's congestion fee change uber and lyft trips?

[![tests](https://github.com/keskaory/nyc-rideshare-congestion-fee/actions/workflows/tests.yml/badge.svg)](https://github.com/keskaory/nyc-rideshare-congestion-fee/actions/workflows/tests.yml)

On January 5, 2025, New York started adding $1.50 to Uber and Lyft trips that touch Manhattan's congestion zone (local streets south of 60th). I wanted to see what happened to those trips afterward, so I ran 714 million of them from 2023 to 2025 through Spark, plus 128 million taxi trips, and put the main results in Tableau.

The short version: daily Uber and Lyft trips in the fee zone fell 3.6% in 2025 while the rest of the city grew 4.9%. That looks like the fee at first. But the zone fell behind by about the same amount the year before, when there was no fee, and taxis picked up more trips than Uber and Lyft lost. So I don't think the drop is good evidence that the fee kept people from riding.

**Dashboard:** [see it on Tableau Public](https://public.tableau.com/app/profile/kaory.gatmaitan/viz/NYCridesharetripsaftercongestionfee/Dashboard1)

[![Tableau dashboard comparing Uber and Lyft trips in the fee zone and elsewhere, 2024 and 2025](tableau/dashboard.png)](https://public.tableau.com/app/profile/kaory.gatmaitan/viz/NYCridesharetripsaftercongestionfee/Dashboard1)

## 2024 vs 2025

This is what the dashboard shows. It's Uber and Lyft only.

| | fee zone 2024 | fee zone 2025 | change | elsewhere 2024 | elsewhere 2025 | change |
|---|---|---|---|---|---|---|
| trips per day | 226,823 | 218,647 | -3.6% | 428,235 | 449,027 | +4.9% |
| avg rider cost before tip | $41.37 | $45.60 | +10.2% | $26.45 | $26.51 | +0.2% |
| avg driver pay per trip | $23.85 | $25.19 | +5.6% | $18.29 | $18.70 | +2.3% |
| avg wait for pickup (min) | 4.55 | 4.51 | -1.0% | 4.73 | 4.96 | +4.8% |

A trip counts as fee zone if it starts or ends there. Both years cover January 5 to December 31, and I left out February 29 so they have the same 361 days.

Three things I didn't want to bury in the table:

- Riders paid $4.24 more per fee-zone trip (before rounding), but the fee is only $1.50 of that. Most of the rest is higher base fares, and nearly all of it is Uber. Its trips cost $5.57 more, while Lyft's cost $1.37 more.
- Uber's daily fee-zone trips fell 7.9% while Lyft's went up 9.2%. Lyft was growing everywhere, though, and it grew more slowly in the zone than outside it (9.2% vs 14.4%). Uber was up 1.6% outside the zone.
- The drop is biggest late at night. Fee-zone trips fell 8.1% between 11pm and 5am, and only 1.8% between 5am and 7pm.

## was it the fee?

A before and after comparison can't answer that, so I did two more things: added 2023 as a test year with no fee, and split "elsewhere" into the rest of Manhattan and everywhere outside it.

The table shows how fee-zone trips changed compared with each area, matching the same weeks each year. The 95% range is in parentheses. If the fee caused the gap, the first column should be near zero.

| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | difference |
|---|---|---|---|---|
| Uber + Lyft | rest of Manhattan | -5.2% (-6.1 to -4.4) | -4.9% (-5.8 to -4.0) | +0.4% (-1.2 to +2.0) |
| Uber + Lyft | outside Manhattan | -7.6% (-8.6 to -6.5) | -8.7% (-10.2 to -7.3) | -1.3% (-3.6 to +1.1) |
| with taxis | rest of Manhattan | -3.7% (-4.4 to -2.9) | -2.5% (-3.2 to -1.7) | +1.3% (-0.1 to +2.7) |
| with taxis | outside Manhattan | -5.5% (-6.9 to -4.0) | -4.8% (-6.1 to -3.4) | +0.7% (-1.6 to +3.1) |

It isn't near zero. The zone was already losing ground at about the same rate, and none of the differences can be told apart from no change.

Taxis matter too. Taxi trips in the zone went from 81,341 to 94,420 a day, up 16%. Add them to Uber and Lyft and total trips in the zone rose 1.6%. Taxi trips with a fare set by an app went from 8,384 to 22,279 a day, which fits what the [city's own report](https://www.nyc.gov/assets/tlc/downloads/pdf/license-pause-report-2026-02.pdf) says about Uber passing requests to taxis.

What I still can't rule out:

- A small effect. The ranges leave room for a couple of percent either way.
- Something else changing in 2025 that hid an effect. Two year-to-year changes isn't a long history, and the ranges only cover week-to-week noise.
- The fee affecting the areas I'm comparing with. Some of those trips paid it too, about 3% of them in 2025.

## how it works

1. `pipeline.py` downloads a month of Uber, Lyft and taxi trips, cleans and summarizes them in Spark, then deletes the raw files before they can pile up. All 36 months are 19.8 GB, which I didn't want sitting on my laptop. If it stops partway, it picks up at the month it was on.
2. `export.py` checks for missing hours, missing companies, odd totals or prices, and tables that don't match, then writes the CSVs in `tableau/`.
3. `effect.py` makes the table above. It's a difference-in-differences regression on weekly trips.
4. `warehouse/` has the SQL models. dbt builds them in DuckDB and tests them, including whether the 2025 trip changes in this README still match the data. The same models run in BigQuery, and I checked that both give the same results.
5. `schedule.py` runs all of that in order with Dagster. When it's switched on, it checks every morning for a new month and skips the day if there isn't one.

The dashboard and the results here stop at December 2025, even when newer months come in. The tests run on GitHub with every push.

## data decisions

- **Fee zone:** the data doesn't say which 2024 trips were in the zone, since the fee didn't exist yet. I used the 38 pickup zones where at least 95% of trips paid it from February to December 2025, and applied that list to every year.
- **$0 fares:** about 184,000 trips in August 2025 have no fare. Almost all are Lyft rides from August 16 to 18, with normal distances and driver pay, so they look like real trips with a missing number. I kept them in the trip counts and left them out of the fare averages.
- **Negative taxi fares:** at first I threw out every taxi trip with a negative fare as a refund. My export check stopped on August 2025 because too many were gone. About 184,000 of them were real rides from apps, with normal lengths and totals and no matching original trip, so I kept those.
- **Dropped trips:** anything with no driver pay, time or distance is out. That's 0.04% of Uber and Lyft trips in 2024 and 2025. January to March 2023 lose about 1.6% because many Lyft trips have $0 driver pay, but leaving those months out doesn't change the answer.
- **Wait times:** some pickups are logged before the ride was requested. I kept those trips but ignored their waits.

## run it

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p data
curl -o data/taxi_zone_lookup.csv https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv
.venv/bin/python -m pytest
.venv/bin/python pipeline.py 2023-01 2025-12
.venv/bin/python export.py
.venv/bin/python effect.py
.venv/bin/dbt build --project-dir warehouse --profiles-dir warehouse
```

Or let Dagster do it, and turn on `daily_check` at localhost:3000 if you want the schedule. It runs on your machine, so it only checks while this is open. The first run downloads every month since 2023 that you don't have yet.

```bash
.venv/bin/dagster dev -f schedule.py
```

To build the SQL models in BigQuery, use your own Google Cloud project. The free sandbox is enough.

```bash
gcloud auth application-default login
export GCP_PROJECT=your-project-id
.venv/bin/pip install dbt-bigquery==1.12.5
.venv/bin/python load_bigquery.py
.venv/bin/dbt build --target cloud --project-dir warehouse --profiles-dir warehouse
```

To run the tests without setting up Python or Spark:

```bash
docker build -t rideshare .
docker run --rm rideshare
```

`effect.py` and dbt work from the CSVs in this repo, so you can skip the download.

If you change the fee zones or cleaning rules, delete `data/summary` before running it again. Finished months get skipped otherwise.

The data comes from the [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
