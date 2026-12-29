"""Estimate how much fee-zone trips changed beyond what other areas and the year before would suggest.

Each week, take log(fee-zone trips) - log(trips in a comparison area), then see how far that gap moved
from 2024 to 2025 (the fee) and from 2023 to 2024 (a placebo, since there was no fee yet).
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

GROUPS = {"Uber + Lyft": ["Uber", "Lyft"], "with taxis": ["Uber", "Lyft", "Taxi"],
          "Uber": ["Uber"], "Lyft": ["Lyft"], "taxis": ["Taxi"]}
CONTROLS = ["Rest of Manhattan", "Outside Manhattan"]
# Full weeks from January 5 to October 25, 2026, and the same weeks in earlier years. Fixed, so new months don't change the results.
WEEKS_2026 = (2, 43)
BLIZZARD_WEEKS = range(4, 10)  # January 19 to March 1 in 2026, around the February blizzard


def weekly_gap(trips, services, control, zone="Fee zone", last_year=2025, weeks=(2, 52)):
    """One row per week, for ISO weeks 2 to 52 by default. Week 1 of 2025 is mostly before the fee."""
    t = trips[trips.service.isin(services)]
    iso = t.trip_date.dt.isocalendar()
    t = t.assign(year=iso.year.astype(int), week=iso.week.astype(int))
    t = t[t.week.between(*weeks) & t.year.between(2023, last_year)]
    w = t.pivot_table(index=["year", "week"], columns="region", values="trips", aggfunc="sum")
    return np.log(w[zone] / w[control]).rename("gap").reset_index()


def estimate(gap):
    """Percent change in the gap: 2023 to 2024, 2024 to 2025, and the difference between the two."""
    gap = gap.assign(y2023=(gap.year == 2023).astype(int), y2025=(gap.year == 2025).astype(int))
    # Week effects compare the same week each year. HAC errors allow for nearby weeks being alike.
    fit = smf.ols("gap ~ y2023 + y2025 + C(week)", gap).fit(cov_type="HAC", cov_kwds={"maxlags": 8, "use_correction": True}, use_t=True)
    rows = {}
    for name, test in {"placebo": "-y2023 = 0", "fee year": "y2025 = 0", "difference": "y2025 + y2023 = 0"}.items():
        r = fit.t_test(test)
        low, high = r.conf_int()[0]
        rows[name] = [100 * np.expm1(x) for x in (r.effect[0], low, high)]
    return rows


def estimate_2026(gap):
    """Percent change in the gap each year, and how 2026 differs from the change before the fee."""
    fit = smf.ols("gap ~ C(year) + C(week)", gap).fit(cov_type="HAC", cov_kwds={"maxlags": 8, "use_correction": True}, use_t=True)
    y2024, y2025, y2026 = (f"C(year)[T.{y}]" for y in (2024, 2025, 2026))
    rows = {}
    for name, test in {"placebo": f"{y2024} = 0", "first year": f"{y2025} - {y2024} = 0", "second year": f"{y2026} - {y2025} = 0",
                       "difference": f"{y2026} - {y2025} - {y2024} = 0"}.items():
        r = fit.t_test(test)
        rows[name] = [100 * np.expm1(x) for x in (r.effect[0], *r.conf_int()[0])]
    return rows


def describe(gap, model=estimate):
    return " | ".join(f"{b:+.1f}% ({lo:+.1f} to {hi:+.1f})" for b, lo, hi in model(gap).values())


def winter_change(gap):
    """How far the gap moved over each winter: weeks 40 to 50, then weeks 3 to 13 of the next year."""
    g = gap.set_index(["year", "week"]).gap
    return [100 * np.expm1(g.loc[y, 3:13].mean() - g.loc[y - 1, 40:50].mean()) for y in (2024, 2025)]


def smallest_detectable(gap):
    """Smallest change this comparison would detect 80% of the time. 1.96 + 0.84 = 2.8 standard errors."""
    _, low, high = estimate(gap)["difference"]
    return 100 * 2.8 * (np.log1p(high / 100) - np.log1p(low / 100)) / (2 * 1.98)


def table_rows(trips):
    """The rows of the two README tables."""
    return [f"| {group} | {control[0].lower() + control[1:]} | {describe(weekly_gap(trips, services, control))} |"
            for group, services in GROUPS.items() for control in CONTROLS]


def gap_2026(trips, group, control, zone="Fee zone"):
    return weekly_gap(trips, GROUPS[group], control, zone, last_year=2026, weeks=WEEKS_2026)


def table_rows_2026(trips):
    return [f"| {group} | {control[0].lower() + control[1:]} | {describe(gap_2026(trips, group, control), estimate_2026)} |"
            for group in ("Uber + Lyft", "with taxis") for control in CONTROLS]


def zone_change_2026(trips, group):
    """Percent change in fee-zone trips from 2025 to 2026, over the same weeks."""
    iso = trips.trip_date.dt.isocalendar()
    t = trips[trips.service.isin(GROUPS[group]) & (trips.region == "Fee zone") & iso.week.between(*WEEKS_2026)]
    total = t.groupby(iso.year).trips.sum()
    return 100 * (total[2026] / total[2025] - 1)


def quarterly_change(trips, control, zone="Fee zone"):
    """Percent change in the Uber and Lyft gap from the same weeks a year earlier, by 13-week quarter, with 95% ranges.

    The last quarter only has the first four weeks of October 2026. Weekly changes are close to independent here,
    so each range is a plain t interval. HAC errors come out too small with this few weeks.
    """
    gap = weekly_gap(trips, GROUPS["Uber + Lyft"], control, zone, last_year=2026)
    gap = gap[(gap.year < 2026) | (gap.week <= WEEKS_2026[1])]
    change = gap.pivot(index="week", columns="year", values="gap").diff(axis=1).unstack().dropna().rename("change").reset_index()
    change["quarter"] = (change.week - 1) // 13 + 1
    q = change.groupby(["year", "quarter"]).change.agg(["mean", "sem", "count"])
    margin = q["sem"] * stats.t.ppf(0.975, q["count"] - 1)
    return pd.DataFrame({"change": q["mean"], "low": q["mean"] - margin, "high": q["mean"] + margin}).apply(np.expm1) * 100


def checks_2026(trips):
    """The 2026 difference with taxis: without the blizzard weeks for each area, then for the pretend fee zone."""
    gaps = [gap_2026(trips, "with taxis", control) for control in CONTROLS]
    gaps = [g[~g.week.isin(BLIZZARD_WEEKS)] for g in gaps] + [gap_2026(trips, "with taxis", "Outside Manhattan", "Rest of Manhattan")]
    return [describe(g, estimate_2026).split(" | ")[-1] for g in gaps]


def main():
    trips = pd.read_csv("tableau/trips_by_region.csv", parse_dates=["trip_date"])
    print("| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | difference |\n|---|---|---|---|---|")
    print(*table_rows(trips), sep="\n")
    for control in CONTROLS:
        gap = weekly_gap(trips, ["Uber", "Lyft"], control)
        before, fee = winter_change(gap)
        print(f"\nUber + Lyft vs {control[0].lower() + control[1:]}: the gap moved {before:+.1f}% in winter 2023-24 and {fee:+.1f}% "
              f"in winter 2024-25. Smallest detectable change: about {smallest_detectable(gap):.1f}%")
    # Neither area is in the fee zone, so a large difference here means the method moves on its own.
    print("\nPretend the rest of Manhattan is the fee zone, compared with outside Manhattan (Uber + Lyft):")
    print(describe(weekly_gap(trips, ["Uber", "Lyft"], "Outside Manhattan", zone="Rest of Manhattan")))

    print("\nJanuary 5 to October 25, 2026, and the same weeks in earlier years:")
    print("| trips | compared with | 2023 to 2024 (no fee) | 2024 to 2025 (fee) | 2025 to 2026 (fee) | 2026 vs before the fee |\n|---|---|---|---|---|---|")
    print(*table_rows_2026(trips), sep="\n")
    for group in ("Uber + Lyft", "with taxis"):
        print(f"{group}: fee-zone trips changed {zone_change_2026(trips, group):+.1f}% from 2025 to 2026")
    near, far, pretend = checks_2026(trips)
    print(f"With taxis, without the blizzard weeks: {near} and {far}. Pretend fee zone: {pretend}")


if __name__ == "__main__":
    main()
