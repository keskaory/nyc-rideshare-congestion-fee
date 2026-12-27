# did nyc's congestion fee change uber and lyft trips?

On January 5, 2025, New York started adding $1.50 to Uber and Lyft trips that touch Manhattan's congestion zone (local streets south of 60th). I wanted to see what happened to those trips afterward, so I ran 482.9 million of them from 2024 and 2025 through Spark and put the results in Tableau.

The short version: daily trips in the fee zone fell 3.6% while the rest of the city grew 4.9%. The zone lagged behind in all 12 months. I can't say the fee is what caused it, and there's more on that below.

**Dashboard:** [see it on Tableau Public](https://public.tableau.com/app/profile/kaory.gatmaitan/viz/NYCridesharetripsaftercongestionfee/Dashboard1)

[![Tableau dashboard comparing Uber and Lyft trips in the fee zone and elsewhere, 2024 and 2025](tableau/dashboard.png)](https://public.tableau.com/app/profile/kaory.gatmaitan/viz/NYCridesharetripsaftercongestionfee/Dashboard1)

## the results

| | fee zone 2024 | fee zone 2025 | change | elsewhere 2024 | elsewhere 2025 | change |
|---|---|---|---|---|---|---|
| trips per day | 226,823 | 218,647 | -3.6% | 428,235 | 449,027 | +4.9% |
| avg rider cost before tip | $41.37 | $45.60 | +10.2% | $26.45 | $26.51 | +0.2% |
| avg driver pay per trip | $23.85 | $25.19 | +5.6% | $18.29 | $18.70 | +2.3% |
| avg wait for pickup (min) | 4.55 | 4.51 | -1.0% | 4.73 | 4.96 | +4.8% |

A trip counts as fee zone if it starts or ends there. Both years cover January 5 to December 31, and I left out February 29 so they have the same 361 days.

Three things I didn't want to bury in the table:

- Riders paid $4.24 more per fee-zone trip (before rounding), but the fee is only $1.50 of that. Most of the rest is higher base fares.
- Uber's daily fee-zone trips fell 7.9% while Lyft's went up 9.2%. Lyft was growing everywhere, though, and it grew more slowly in the zone than outside it (9.2% vs 14.4%). Uber was up 1.6% outside the zone.
- The drop is biggest late at night. Fee-zone trips fell 8.1% between 11pm and 5am, and only 1.8% between 5am and 7pm.

## what this doesn't prove

The biggest thing missing here is taxis. Uber now passes some ride requests to them, and I only have Uber and Lyft trips. The [city's own report](https://www.nyc.gov/assets/tlc/downloads/pdf/license-pause-report-2026-02.pdf) says that may be a larger factor in Manhattan than the fee. It also cites MTA numbers for January to September 2025: app trips in the zone fell 4.5%, taxi trips rose 17%, and the two together were up 1.4%. So some of these riders may have just ended up in a taxi.

This is a before and after comparison, so other things could be behind the change, like pricing, Uber and Lyft competing with each other, or more people taking the subway. I also only have one year from before the fee, which isn't enough to rule out a trend that was already happening.

"Elsewhere" isn't perfectly clean either. About 3% of those trips still paid the fee in 2025, probably because they drove through the zone.

## how it works

1. `pipeline.py` downloads a month of trips, cleans and summarizes it in Spark, then deletes the raw file before it can pile up. All 24 months are 11.7 GB, which I didn't want sitting on my laptop. If it stops partway, it picks up at the month it was on.
2. `export.py` checks for missing hours, missing fares, odd monthly totals and tables that don't match, then writes the CSVs that Tableau reads.
3. `analysis.py` prints the 2024 vs 2025 numbers, including Uber and Lyft separately.

## data decisions

- **Fee zone:** the data doesn't say which 2024 trips were in the zone, since the fee didn't exist yet. I used the 38 pickup zones where at least 95% of trips paid it from February to December 2025, and applied that list to both years.
- **$0 fares:** about 184,000 trips in August 2025 have no fare. Almost all are Lyft rides from August 16 to 18, with normal distances and driver pay, so they look like real trips with a missing number. I kept them in the trip counts and left them out of the fare averages.
- **Dropped trips:** anything with no driver pay, time or distance is out. That's 0.04% of trips.
- **Wait times:** some pickups are logged before the ride was requested. I kept those trips but ignored their waits.

## run it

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

If you change the fee zones or cleaning rules, delete `data/summary` before running it again. Finished months get skipped otherwise.

The data comes from the [NYC Taxi and Limousine Commission](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
