"""Draw the README chart: fee-zone Uber and Lyft trips relative to other areas, 2023 to 2025."""
from datetime import date

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from effect import CONTROLS, weekly_gap

BLUE, INK, GRAY, LINE = "#257de0", "#191919", "#666666", "#c2c2c2"


def main():
    trips = pd.read_csv("tableau/trips_by_region.csv", parse_dates=["trip_date"])
    plt.rcParams.update({"font.family": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 11, "text.color": INK})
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
        ax.grid(axis="y", color="#e7e7e7", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, colors=GRAY)
        ax.spines[:].set_visible(False)
    panels[0].set_ylim(50, 121)
    low = min(line.get_ydata().min() for ax in panels for line in ax.lines[:1])
    assert low > 50, "the axis would cut off part of the line"
    fig.suptitle("The fee zone was already falling behind before the fee", x=0.012, ha="left", fontsize=16, weight="bold")
    fig.text(0.012, 0.885, "Uber and Lyft trips in the zone relative to each area (2023 average = 100). "
             "Gray is weekly, blue is the yearly average. The sharp dips are holiday weeks.", color=GRAY)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig("tableau/gap.png", dpi=160, facecolor="white")


if __name__ == "__main__":
    main()
