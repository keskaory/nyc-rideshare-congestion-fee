"""Estimate how much fee-zone trips changed beyond what other areas and the year before would suggest.

Each week, take log(fee-zone trips) - log(trips in a comparison area), then see how far that gap moved
from 2024 to 2025 (the fee) and from 2023 to 2024 (a placebo, since there was no fee yet).
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

GROUPS = {"Uber + Lyft": ["Uber", "Lyft"], "All three": ["Uber", "Lyft", "Taxi"],
          "Uber": ["Uber"], "Lyft": ["Lyft"], "Taxi": ["Taxi"]}
CONTROLS = ["Rest of Manhattan", "Outside Manhattan"]


def weekly_gap(trips, services, control, zone="Fee zone"):
    """One row per week, for ISO weeks 2 to 52. Week 1 of 2025 is mostly before the fee."""
    t = trips[trips.service.isin(services)]
    iso = t.trip_date.dt.isocalendar()
    t = t.assign(year=iso.year.astype(int), week=iso.week.astype(int))
    t = t[t.week.between(2, 52) & t.year.between(2023, 2025)]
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


def describe(gap):
    return " | ".join(f"{b:+.1f}% ({lo:+.1f} to {hi:+.1f})" for b, lo, hi in estimate(gap).values())


def main():
    trips = pd.read_csv("tableau/trips_by_region.csv", parse_dates=["trip_date"])
    print("| trips | compared with | 2023 to 2024 (placebo) | 2024 to 2025 (fee) | difference |\n|---|---|---|---|---|")
    for group, services in GROUPS.items():
        for control in CONTROLS:
            print(f"| {group} | {control[0].lower() + control[1:]} | {describe(weekly_gap(trips, services, control))} |")
    # Neither area is in the fee zone, so a large difference here means the method moves on its own.
    print("\nPretend the rest of Manhattan is the fee zone, compared with outside Manhattan (Uber + Lyft):")
    print(describe(weekly_gap(trips, ["Uber", "Lyft"], "Outside Manhattan", zone="Rest of Manhattan")))


if __name__ == "__main__":
    main()
