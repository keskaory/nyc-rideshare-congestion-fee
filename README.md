# did nyc's congestion fee change uber and lyft trips?

[![tests](https://github.com/keskaory/nyc-rideshare-congestion-fee/actions/workflows/tests.yml/badge.svg)](https://github.com/keskaory/nyc-rideshare-congestion-fee/actions/workflows/tests.yml)

On January 5, 2025, New York started adding $1.50 to Uber and Lyft trips that touch Manhattan's congestion zone (local streets south of 60th). I wanted to see what happened to those trips afterward, so I ran 714 million of them from 2023 to 2025 through Spark, plus 128 million taxi trips (about 843 million in total), and put the main results in Tableau.

Not in a way I can show. Daily Uber and Lyft trips in the fee zone fell 3.6% in 2025 while the rest of the city grew 4.9%, which looks like the fee at first. But the gap was almost as big the year before, when there was no fee: zone trips fell 1.8% while the rest of the city grew 5.9%. I still can't rule out a small effect.

![Weekly Uber and Lyft trips in the fee zone relative to other areas, 2023 to 2025. The zone falls behind by about the same amount before and after the fee.](tableau/gap.png)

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

Three more things from the data:

- Riders paid $4.24 more per fee-zone trip (before rounding), but the fee is only $1.50 of that. Most of the rest is higher base fares, and nearly all of it is Uber. Its trips cost $5.57 more, while Lyft's cost $1.37 more.
- Uber's daily fee-zone trips fell 7.9% while Lyft's went up 9.2%. Lyft was growing everywhere, though, and it grew more slowly in the zone than outside it (9.2% vs 14.4%). Uber was up 1.6% outside the zone.
- The drop is biggest late at night. Fee-zone trips fell 8.1% between 11pm and 5am, and only 1.8% between 5am and 7pm. Late-night growth was weaker outside the zone too, 2.3% vs 5.9%.

## was it the fee?

A before and after comparison can't answer that, so I did two more things: added 2023 as a test year with no fee, and split "elsewhere" into the rest of Manhattan and everywhere outside it.

The table shows how fee-zone trips changed compared with each area, matching the same weeks each year. The 95% range is in parentheses. If the gap only opened because of the fee, the first column should be near zero. The last column is the estimate of the fee's effect, and it assumes the zone would have kept falling behind at its 2023 to 2024 pace.

| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | difference |
|---|---|---|---|---|
| Uber + Lyft | rest of Manhattan | -5.2% (-6.1 to -4.4) | -4.9% (-5.8 to -4.0) | +0.4% (-1.2 to +2.0) |
| Uber + Lyft | outside Manhattan | -7.6% (-8.6 to -6.5) | -8.7% (-10.2 to -7.3) | -1.3% (-3.6 to +1.1) |
| with taxis | rest of Manhattan | -3.7% (-4.4 to -2.9) | -2.5% (-3.2 to -1.7) | +1.3% (-0.1 to +2.7) |
| with taxis | outside Manhattan | -5.5% (-6.9 to -4.0) | -4.8% (-6.1 to -3.4) | +0.7% (-1.6 to +3.1) |

The first column isn't near zero. The zone was already losing ground at about the same rate, and none of the differences in this table can be told apart from no change. There wasn't a sudden drop in January 2025 either. The gap moved about as much that winter as it did the winter before.

That isn't the same as showing the fee did nothing. At best, this comparison could reliably pick up a change of about 2.3% against the rest of Manhattan, or 3.4% against everywhere else. A $1.50 fee on a $41 trip could easily have a smaller effect than that.

It gets messier when I split it up. Uber was losing ground in the zone before the fee, while Lyft was gaining and then reversed. That could be riders moving between the two, which is why I trust the combined rows more, but I can't prove it. The big taxi number in there is because taxi trips outside Manhattan grew 61%, mostly from trips booked in an app.

<details>
<summary>Uber, Lyft and taxis separately</summary>

| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | difference |
|---|---|---|---|---|
| Uber | rest of Manhattan | -8.3% (-9.7 to -6.9) | -5.6% (-7.4 to -3.8) | +2.9% (+0.1 to +5.8) |
| Uber | outside Manhattan | -13.5% (-15.5 to -11.4) | -10.2% (-13.0 to -7.4) | +3.7% (-0.7 to +8.4) |
| Lyft | rest of Manhattan | +3.8% (+1.0 to +6.7) | -2.8% (-6.3 to +0.9) | -6.4% (-11.1 to -1.4) |
| Lyft | outside Manhattan | +10.7% (+5.5 to +16.1) | -4.9% (-10.1 to +0.7) | -14.0% (-20.4 to -7.1) |
| taxis | rest of Manhattan | +0.8% (-0.3 to +1.9) | +2.3% (+1.1 to +3.4) | +1.4% (-0.3 to +3.2) |
| taxis | outside Manhattan | +6.1% (+0.4 to +12.1) | -27.3% (-31.8 to -22.6) | -31.5% (-38.3 to -24.0) |

</details>

Taxi trips in the zone went from 81,341 to 94,420 a day, up 16%. Add them to Uber and Lyft and total trips in the zone rose 1.6%. All of the taxi growth came from trips with a fare set by an app, which went from 8,384 to 22,279 a day. That fits what the [city's own report](https://www.nyc.gov/assets/tlc/downloads/pdf/license-pause-report-2026-02.pdf) says about Uber passing requests to taxis. If the fee helped push requests to taxis, that would still be an effect on Uber and Lyft, just not fewer people riding.

What I can't rule out:

- A real drop. The combined ranges for Uber and Lyft run from a 3.6% drop to a 2% gain.
- Something else changing in 2025 that hid an effect. The biggest candidate is the toll on private cars, which started the same day and may have pushed some drivers into Ubers and taxis. I'm measuring the whole program, not just the $1.50.
- Uber's own prices. Its average base fare in the zone went up 11%, compared with 1.6% elsewhere, so riders were reacting to more than the fee.
- Normal ups and downs between years. I only have two year-to-year changes, and the ranges only cover week-to-week noise. When I pretended the rest of Manhattan was the fee zone, I got a difference of -1.6% (-2.9 to -0.4), and it isn't in the zone at all.
- The fee affecting the areas I'm comparing with. About 3% of those trips paid it in 2025, and probably more than that in the rest of Manhattan.

## what about 2026?

The fee's second year isn't over, so this only covers January 5 to October 25, 2026, compared with the same weeks in earlier years. That's why the older columns don't quite match the tables above. The last column compares the 2026 change with the one from before the fee.

| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | 2025 to 2026 (fee) | 2026 vs before the fee |
|---|---|---|---|---|---|
| Uber + Lyft | rest of Manhattan | -5.5% (-6.4 to -4.5) | -4.8% (-5.5 to -4.2) | -5.9% (-6.9 to -4.9) | -0.5% (-2.0 to +1.0) |
| Uber + Lyft | outside Manhattan | -7.8% (-9.3 to -6.2) | -8.6% (-10.4 to -6.7) | -10.3% (-13.2 to -7.2) | -2.7% (-6.2 to +1.0) |
| with taxis | rest of Manhattan | -3.8% (-4.8 to -2.9) | -2.3% (-2.8 to -1.7) | -6.1% (-7.1 to -5.0) | -2.3% (-3.8 to -0.8) |
| with taxis | outside Manhattan | -5.7% (-7.7 to -3.7) | -4.4% (-5.8 to -3.1) | -10.7% (-13.4 to -7.8) | -5.3% (-8.8 to -1.6) |

For Uber and Lyft, the answer is the same as before. Their trips in the zone fell 1.5% from 2025 to 2026, but the zone lost ground at a rate I can't tell apart from the one before the fee.

With taxis it looks different. Total trips in the zone fell 2.6%, and the zone lost ground faster than it did before the fee. I still wouldn't put that on the fee:

- It showed up in the fee's second year, not its first. A delayed effect is possible, but this can't separate one from anything else that changed in 2026.
- Pretending the rest of Manhattan is the fee zone, with taxis in 2026 included, gives -3.0% (-5.4 to -0.5). So a similar drop shows up where there's no zone at all.
- It isn't just the [February blizzard](https://www.claimsjournal.com/news/national/2026/02/23/335841.htm). Without the weeks from January 19 to March 1, the last column with taxis is -2.1% (-3.4 to -0.8) and -4.2% (-6.7 to -1.7).

The same thing by quarter, for Uber and Lyft:

![Change in the Uber and Lyft gap by quarter from a year earlier, 2024 to October 2026, in three panels. The fee zone loses ground at a similar pace in most quarters. January to March 2026 drops much further against outside Manhattan, both for the fee zone and for the rest of Manhattan.](tableau/gap_by_quarter.png)

Against the rest of Manhattan, the zone lost between 4.3% and 7.2% every quarter, with or without the fee. The biggest move is January to March 2026, the quarter with the blizzard, when the zone lost 15.0% against everywhere outside Manhattan. The rest of Manhattan lost 8.4% against those same areas that quarter, so much of that drop wasn't specific to the zone. The ranges are rough, since each quarter has 13 weeks at most.

## how it works

1. `pipeline.py` downloads a month of Uber, Lyft and taxi trips, cleans and summarizes them in Spark, then deletes the raw files before they can pile up. All 36 months are 19.8 GB, which I didn't want sitting on my laptop. If it stops partway, it picks up at the month it was on.
2. `export.py` checks for missing hours, missing companies, odd totals or prices, and tables that don't match, then writes the CSVs in `tableau/`.
3. `effect.py` makes the model tables above, and `chart.py` draws the charts. It's a difference-in-differences regression on weekly trips.
4. `warehouse/` has the SQL models. dbt builds them in DuckDB and tests them, including whether the 2025 trip changes in this README still match the data. They also run in BigQuery, so they aren't tied to my laptop. That copy only holds the summary tables, not the raw trips.
5. `schedule.py` runs all of that in order with Dagster. It looks for a new month and stops there if there isn't one. If any step fails, the next check tries again.
6. GitHub runs `schedule.py` every day, so new months get processed without my laptop. When there is one, it opens a pull request with the updated CSVs.

The first real refresh through Dagster was on December 27, 2026. It picked up all ten months from January to October 2026, about 250 million rows, and finished in 3 minutes and 18 seconds on my laptop. Every check passed and the 2024 and 2025 dashboard files came out unchanged. The first GitHub run rebuilt all 46 months from scratch in about 20 minutes, and its CSVs were identical to the ones from my laptop.

The dashboard and the main results stop at December 2025 on purpose, so they compare full years. The 2026 section stops at October 25, and newer months go into the `monthly_trips` table. The tests run on GitHub with every push.

## data decisions

- **Fee zone:** the data doesn't say which 2024 trips were in the zone, since the fee didn't exist yet. I used the 38 pickup zones where at least 95% of trips paid it from February to December 2025, and applied that list to every year.
- **$0 fares:** about 184,000 trips in August 2025 have no fare. Almost all are Lyft rides from August 16 to 18, with normal distances and driver pay, so they look like real trips with a missing number. I kept them in the trip counts and left them out of the fare averages.
- **Negative taxi fares:** at first I threw out every taxi trip with a negative fare as a refund. My export check stopped on August 2025 because too many were gone. About 184,000 of them were real rides from apps, with normal lengths and totals and no matching original trip, so I kept those.
- **Dropped trips:** anything with no driver pay, time or distance is out. That's 0.04% of Uber and Lyft trips in 2024 and 2025. January to March 2023 lose about 1.6% because many Lyft trips have $0 driver pay, but leaving those months out doesn't change the answer.
- **Wait times:** some pickups are logged before the ride was requested. I kept those trips but ignored their waits.

## run it

Needs Python 3.13 and Java 17.

To check my results without downloading any trip data, you only need the CSVs in this repo:

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python effect.py
.venv/bin/dbt build --project-dir warehouse --profiles-dir warehouse
```

To run the whole thing, install the requirements the same way, then:

```bash
.venv/bin/python -m pytest
.venv/bin/python pipeline.py 2023-01 2025-12
.venv/bin/python export.py
.venv/bin/python effect.py
.venv/bin/dbt build --project-dir warehouse --profiles-dir warehouse
```

Or let Dagster do it. `.venv/bin/python schedule.py` checks once. To keep it checking every morning, run this and turn on `daily_check` at localhost:3000. The first run downloads every month since 2023 that you don't have yet.

```bash
mkdir -p data/dagster
export DAGSTER_HOME="$PWD/data/dagster"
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

If you change the fee zones or cleaning rules, delete `data/summary` before running it again. Finished months get skipped otherwise.

The data comes from the [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
