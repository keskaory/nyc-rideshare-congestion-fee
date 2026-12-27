# Building the dashboard in Tableau Public

You need `trips_hourly.csv` and `trips_by_pickup_zone.csv` from the `tableau` folder. Menu names may differ slightly between Tableau versions.

## 1. Connect the data

1. Open Tableau Public and choose **Text file**, then `trips_hourly.csv`.
2. Check that Trip Date is a date and Trip Hour is a number.
3. Open a sheet, then choose **Data > New Data Source** and add `trips_by_pickup_zone.csv`. Keep the two sources separate. They are already summarized differently, so joining them would double count trips.

## 2. Add calculated fields

Each row is already a total for many trips. Averages must divide one sum by another. Dragging in a column and choosing Average gives a wrong answer.

In `trips_hourly`, choose **Analysis > Create Calculated Field** for each of these:

| Name | Formula |
|---|---|
| Trips per day | `SUM([Trips]) / COUNTD([Trip Date])` |
| Average wait (min) | `SUM([Wait Minutes]) / SUM([Trips With Wait])` |
| Average rider cost | `SUM([Rider Total]) / SUM([Trips With Fare])` |
| Average driver pay | `SUM([Driver Pay]) / SUM([Trips])` |
| Same dates | `(MONTH([Trip Date]) > 1 OR DAY([Trip Date]) >= 5) AND NOT (MONTH([Trip Date]) = 2 AND DAY([Trip Date]) = 29)` |

"Same dates" leaves out January 1 to 4 and February 29. The fee began on January 5, 2025, so this gives both years the same 361 calendar dates.

In `trips_by_pickup_zone`, create:

| Name | Formula |
|---|---|
| Trips 2024 | `SUM(IF YEAR([Month Start]) = 2024 THEN [Trips] END)` |
| Trips 2025 | `SUM(IF YEAR([Month Start]) = 2025 THEN [Trips] END)` |
| Change in trips | `[Trips 2025] / [Trips 2024] - 1` |

## 3. Build four sheets

**Trips over time** (`trips_hourly`)
1. Put Trip Date on Columns and set it to the continuous Month option (the one shown as "May 2015").
2. Put Trips per day on Rows and Area on Color.
3. Right-click the date axis, choose **Add Reference Line**, and set a constant of January 5, 2025, labeled "Fee begins".

**Before and after** (`trips_hourly`)
1. Put Same dates on Filters and keep True.
2. Put Area, then Trip Date (as Year), on Rows. Right-click the Year pill and choose **Discrete** so it turns blue.
3. Double-click Trips per day, Average wait, Average rider cost and Average driver pay. If Tableau draws a chart, open **Show Me** and pick the text table.

**By hour of day** (`trips_hourly`)
1. Put Same dates on Filters and keep True. Put Area on Filters and keep Fee zone.
2. Put Trip Hour on Columns as a dimension and Trips per day on Rows.
3. Put Trip Date (as Year) on Color. Right-click it and choose **Discrete** so each year gets its own color.

**Pickup zones** (`trips_by_pickup_zone`)
1. Put Zone on Rows and Change in trips on Columns. Format the axis as a percentage.
2. Put In Fee Zone on Color.
3. Drag Trips 2024 to Filters and set a minimum of 500,000, so tiny zones don't dominate.
4. Sort by Change in trips. This sheet compares full calendar years, so its figures differ slightly from the other sheets.

## 4. Put it together

1. Create a dashboard and set its size to **Fixed size**, 1200 by 1000. Put Trips over time across the top, Before and after below it, and the other two sheets side by side at the bottom.
2. On the Trips over time sheet, right-click Company in the Data pane and choose **Show Filter**. Right-click the Company pill on Filters and choose **Apply to Worksheets > All Using Related Data Sources**, so it changes all four charts. On the dashboard, select Trips over time, open its menu, and choose **Filters > Company**.
3. Use the main finding as the title. Add a source line: "NYC Taxi and Limousine Commission trip records, 2024 and 2025".
4. Choose **File > Save to Tableau Public As** and sign in. The published dashboard and its data are public.

## 5. Check it

Compare the Before and after sheet with the table in the README. If the numbers differ, check the Same dates filter first.
