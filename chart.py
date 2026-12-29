"""Draw the README charts: fee-zone Uber and Lyft trips relative to other areas, by year and by quarter."""
from datetime import date

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from effect import CONTROLS, quarterly_change, weekly_gap

BLUE, INK, GRAY, LINE = "#257de0", "#191919", "#666666", "#c2c2c2"


def clean_axes(ax):
    ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, colors=GRAY)
    ax.spines[:].set_visible(False)


def yearly_chart(trips):
    fig, panels = plt.subplots(1, 2, figsize=(11, 4.8), sharey=True)
    for ax, control in zip(panels, CONTROLS):
        gap = weekly_gap(trips, ["Uber", "Lyft"], control)
        gap["week_start"] = [date.fromisocalendar(y, w, 1) for y, w in zip(gap.year, gap.week)]
        average = gap.groupby("year").gap.mean()
        gap["index"] = 100 * np.exp(gap.gap - average[2023])
        ax.plot(gap.week_start, gap["index"], color=LINE, linewidth=1.2)
        for year, value in average.items():
            weeks, level = gap[gap.year == year].week_start, 100 * np.exp(value - average[2023])
            ax.plot([weeks.min(), weeks.max()], [level, level], color=BLUE, linewidth=3, solid_capstyle="round")
            label = "2023 average" if year == 2023 else f"{100 * np.expm1(value - average[year - 1]):+.1f}% vs {year - 1}"
            ax.annotate(label, (weeks.iloc[len(weeks) // 2], 117), ha="center", weight="bold")
        ax.axvline(date(2025, 1, 5), color=INK, linewidth=1, linestyle=(0, (4, 3)))
        ax.annotate("fee begins", (date(2025, 1, 5), 52), xytext=(6, 0), textcoords="offset points", color=GRAY)
        ax.set_title(f"compared with {control[0].lower() + control[1:]}", loc="left", fontsize=12, color=GRAY)
        ax.set_xticks([date(y, 7, 1) for y in average.index], average.index)
        clean_axes(ax)
    panels[0].set_ylim(50, 121)
    low = min(line.get_ydata().min() for ax in panels for line in ax.lines[:1])
    assert low > 50, "the axis would cut off part of the line"
    fig.suptitle("The fee zone was already falling behind before the fee", x=0.012, ha="left", fontsize=16, weight="bold")
    fig.text(0.012, 0.885, "Uber and Lyft trips in the zone relative to each area (2023 average = 100). "
             "Gray is weekly, blue is the yearly average. The sharp dips are holiday weeks.", color=GRAY)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig("tableau/gap.png", dpi=160, facecolor="white")


def quarterly_chart(trips):
    fig, panels = plt.subplots(1, 3, figsize=(11, 4.8), sharey=True)
    views = [("fee zone vs rest of Manhattan", CONTROLS[0], "Fee zone"), ("fee zone vs outside Manhattan", CONTROLS[1], "Fee zone"),
             ("rest of Manhattan vs outside (no fee zone)", CONTROLS[1], CONTROLS[0])]
    for ax, (title, control, zone) in zip(panels, views):
        q = quarterly_change(trips, control, zone)
        x = range(len(q))
        ax.axhline(0, color=GRAY, linewidth=1)
        ax.vlines(x, q.low, q.high, color=BLUE, linewidth=2, alpha=0.45)
        ax.plot(x, q.change, "o", color=BLUE, markersize=7)
        ax.axvline(3.5, color=INK, linewidth=1, linestyle=(0, (4, 3)))
        ax.annotate("fee begins", (3.5, -21.5), xytext=(6, 0), textcoords="offset points", color=GRAY)
        if control == CONTROLS[1]:
            ax.annotate("Jan to Mar\n2026", (8, q.change[2026, 1]), xytext=(-9, 0), textcoords="offset points", ha="right", va="center", color=GRAY)
        ax.set_title(title, loc="left", fontsize=12, color=GRAY)
        ax.set_xticks([1.5, 5.5, 9.5], [2024, 2025, 2026])
        ax.set_ylim(-23, 3)
        assert q.low.min() > -23 and q.high.max() < 3, "the axis would cut off a range"
        clean_axes(ax)
    panels[0].yaxis.set_major_formatter(lambda value, _: f"{value:+.0f}%" if value else "0%")
    fig.suptitle("The zone lost ground at a similar pace in most quarters, before and after the fee", x=0.012, ha="left", fontsize=16, weight="bold")
    fig.text(0.012, 0.835, "Change in Uber and Lyft trips relative to the other area, from the same quarter a year earlier. Lines are 95% ranges.\n"
             "The last dot stops at October 25, 2026. The right panel leaves out the fee zone, to show how much this moves without it.", color=GRAY, linespacing=1.4)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig("tableau/gap_by_quarter.png", dpi=160, facecolor="white")


def main():
    trips = pd.read_csv("tableau/trips_by_region.csv", parse_dates=["trip_date"])
    plt.rcParams.update({"font.family": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 11, "text.color": INK})
    yearly_chart(trips)
    quarterly_chart(trips)


if __name__ == "__main__":
    main()
