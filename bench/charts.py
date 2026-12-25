"""The two charts of the README: python charts.py SCORES.json OUT_DIR

They show GrowPatch as it comes and its best variant, the one with the most on the right sheet.
"""

import json
import sys
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from tables import NAMES, SLIPPED, best_of, complete  # noqa: E402

RIGHT, OTHER, EMPTY, DOT = "#00b894", "#f47230", "#e4e4e4", "#257de0"
INK, SOFT = "#191919", "#666666"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 11, "text.color": INK, "axes.edgecolor": "#cccccc"})


def shares(rows: dict, places: list, best: str, out: Path):
    """For every scroll and method: how much of the windows is on the right sheet, on another one, empty"""
    groups = [(f"All {len(places)} places", places)]
    for scroll in dict.fromkeys(p.split("_")[0] for p in places):
        here = [p for p in places if p.startswith(scroll + "_")]
        groups.append((f"PHerc. {scroll}, {len(here)} places", here))
    fig, ax = plt.subplots(figsize=(9.2, 6.9), dpi=170)
    y, ticks = 0.0, []
    for title, here in groups:
        ax.text(0, y - 0.72, title, fontsize=11, fontweight="bold", va="center")
        for m in dict.fromkeys(("grow", best, "ours")):
            right, other = (100 * np.mean([rows[p, m][k] for p in here]) for k in ("right", "other"))
            left = 0.0
            for value, colour in ((right, RIGHT), (other, OTHER), (100 - right - other, EMPTY)):
                ax.barh(y, value - 0.35, left=left, height=0.72, color=colour)
                if colour != EMPTY:
                    beside = value < 5  # too narrow for its number
                    ax.text(left + 1 + beside * value, y, f"{value:.0f} %", va="center", fontsize=9.5, color=INK)
                left += value
            ticks.append((y, NAMES[m]))
            y += 0.9
        y += 1.15
    ax.set_yticks([t for t, _ in ticks], [n for _, n in ticks], fontsize=10)
    ax.set_xlim(0, 100)
    ax.set_ylim(y - 1.2, -1.3)
    ax.set_xticks([])
    ax.tick_params(length=0)
    ax.spines[:].set_visible(False)
    keys = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (RIGHT, OTHER, EMPTY)]
    names = ["on the right sheet", "on another sheet", "empty"]
    fig.legend(
        keys, names, ncols=3, frameon=False, loc="upper left", bbox_to_anchor=(0.005, 0.945), handlelength=1, fontsize=10.5
    )
    fig.suptitle(
        "What one click gives: mean share of the judged part of a 20 x 20 mm window", x=0.012, y=0.985, ha="left", fontsize=13.5
    )
    fig.tight_layout(rect=(0, 0, 1, 0.925))
    fig.savefig(out)


def every_place(rows: dict, places: list, best: str, out: Path):
    """Every place as a dot: the best GrowPatch variant to the right, layercount upwards"""
    x, y = (np.array([100 * rows[p, m]["right"] for p in places]) for m in (best, "ours"))
    fig, ax = plt.subplots(figsize=(6.4, 6.6), dpi=170)
    ax.plot([0, 100], [0, 100], color="#bbbbbb", lw=1, zorder=1)
    lost = np.array([(rows[p, best].get("seed_off") or 0) > SLIPPED for p in places])
    ax.scatter(x[~lost], y[~lost], s=62, color=DOT, edgecolor="white", linewidth=1.4, zorder=2)
    ax.scatter(x[lost], y[lost], s=62, color="white", edgecolor=DOT, linewidth=2, zorder=2)
    if lost.any():
        ax.scatter([], [], s=62, color="white", edgecolor=DOT, linewidth=2, label="GrowPatch has left its own starting point")
        ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(-0.025, 1.0), fontsize=9.5, handletextpad=0.2, borderpad=0.2)
    for i in (np.argmax(y - x), np.argmin(y - x)):  # the best and the worst for layercount
        ax.text(x[i] + 2.6, y[i], places[i], va="center", color=SOFT, fontsize=9.5)
    ax.text(3, 72, "layercount better", color=SOFT, fontsize=10.5)
    ax.text(97, 22, "GrowPatch better", color=SOFT, fontsize=10.5, ha="right")
    ticks = range(0, 101, 25)
    ax.set_xticks(ticks, [f"{t} %" for t in ticks], color=SOFT)
    ax.set_yticks(ticks, [f"{t} %" for t in ticks], color=SOFT)
    ax.set(xlim=(-3, 103), ylim=(-3, 103), aspect="equal")
    ax.set_xlabel(f"{NAMES[best]}: share of the judged part on the right sheet", color=INK)
    ax.set_ylabel("layercount: the same", color=INK)
    ax.grid(color="#eeeeee", lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(f"Each of the {len(places)} places", loc="left", fontsize=13.5, pad=26)
    fig.tight_layout()
    fig.savefig(out)


def main():
    scores, out = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    rows, _, places = complete(scores)
    best = best_of(rows, places)
    shares(rows, places, best, out / "shares.png")
    every_place(rows, places, best, out / "places.png")


if __name__ == "__main__":
    main()
