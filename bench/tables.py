"""The test's results as Markdown tables: python tables.py SCORES.json"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

GROW = {
    "grow": "GrowPatch",
    "growanchor": "GrowPatch, seed held",
    "growlock": "GrowPatch, merger lock",
    "growlockanchor": "GrowPatch, both",
}
NAMES = GROW | {
    "ours": "layercount",
    "published": "HerculeX sheet, nearest winding",
    "published_best": "HerculeX sheet, best winding",
}
SAME = 0.02  # a difference in `right` up to this counts as the same
SLIPPED = 6.0  # voxels: a surface that passes its own seed further away than this has left the sheet that was clicked
CLEAN = 0.9  # a piece is clean if at least this share of what the method draws in the window is on the right sheet


def complete(data: dict) -> tuple[dict, list[str], list[str]]:
    """(rows by place and method, the methods there are, the places that all of them have been run at)"""
    rows = {(r["place"], r["method"]): r for r in data["rows"]}
    methods = [m for m in (*GROW, "ours") if any(q == m for _, q in rows)]
    places = list(dict.fromkeys(p for p, _ in rows))
    whole = [p for p in places if all((p, m) in rows for m in methods)]
    if len(whole) < len(places):
        names = "; ".join(NAMES[m] for m in methods)
        print(f"Only {len(whole)} of {len(places)} places have been run with all of these: {names}. The others are left out.\n")
    return rows, methods, whole


def best_of(rows: dict, places: list[str]) -> str:
    """The GrowPatch variant with the most on the right sheet, the one that layercount is compared with"""
    here = [m for m in GROW if all((p, m) in rows for p in places)]
    return max(here, key=lambda m: np.mean([rows[p, m]["right"] for p in places]))


def clean(rows: dict, places: list[str], method: str, share: float = CLEAN) -> int:
    """At how many places nearly all that a method draws in the window is on the right sheet"""
    return sum((rows[p, method]["true_share"] or 0) >= share for p in places)


def table(rows: dict, places: list[str], methods: list[str]) -> None:
    """One line for every method: the mean over the places, and at how many of them its piece is clean"""
    print(
        "| Method | Right sheet | Other sheet | Empty | Right share of its own area | Clean pieces | Largest right piece | Slips |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for m in methods:
        r = [rows[p, m] for p in places]

        def mean(key, r=r):
            return np.mean([q[key] for q in r if q[key] is not None])

        shares = " | ".join(f"{mean(k):.0%}" for k in ("right", "other", "missing", "true_share"))
        print(
            f"| {NAMES[m]} | {shares} | {clean(rows, places, m)} of {len(places)} "
            f"| {mean('piece_cm2'):.2f} of {mean('judged_cm2'):.2f} cm² | {mean('jumps'):.1f} |"
        )
    print()


def against(rows: dict, places: list[str], other: str) -> None:
    """How ours compares with another method, place by place"""
    d = np.array([rows[p, "ours"]["right"] - rows[p, other]["right"] for p in places])
    means = np.random.default_rng(0).choice(d, (100_000, len(d))).mean(1)
    low, high = np.percentile(means, [2.5, 97.5]) * 100
    better, worse = (d > SAME).sum(), (d < -SAME).sum()
    print(
        f"- Against {NAMES[other]}: better at {better}, the same (within {SAME * 100:.0f} points) at {len(d) - better - worse}, worse "
        f"at {worse} of {len(d)} places; mean difference {d.mean() * 100:+.1f} points (95 % range {low:+.1f} to {high:+.1f})."
    )


def for_pictures(rows: dict, places: list[str], other: str) -> dict[str, tuple[str, str]]:
    """In every scroll the place where ours is furthest ahead of another method, and the one where it is furthest behind"""
    by = sorted(places, key=lambda p: rows[p, "ours"]["right"] - rows[p, other]["right"])
    here = {
        s: [p for p in by if rows[p, "ours"]["scroll"] == s] for s in dict.fromkeys(rows[p, "ours"]["scroll"] for p in places)
    }
    return {s: (q[-1], q[0]) for s, q in here.items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scores", type=Path)
    data = json.loads(ap.parse_args().scores.read_text())
    rows, methods, places = complete(data)
    best = best_of(rows, places)

    print("### All places\n")
    table(rows, places, methods)
    print(f"The best GrowPatch variant is **{NAMES[best]}**.\n")
    counts = "; ".join(f"{NAMES[m]} {clean(rows, places, m)} and {clean(rows, places, m, 0.95)}" for m in methods)
    print(f"- Clean pieces, at least 90 and 95 % of what is drawn on the right sheet: {counts}.")
    middle = "; ".join(
        f"{NAMES[m]} " + " / ".join(f"{np.median([rows[p, m][k] for p in places]) * 100:.0f}" for k in ("right", "other"))
        for m in methods
    )
    print(f"- Medians instead of means, right and other sheet in %: {middle}.")
    for m in methods[:-1]:
        against(rows, places, m)
    if all("seed_off" in rows[p, m] for p in places for m in methods):
        lost = {m: {p for p in places if rows[p, m]["seed_off"] is None or rows[p, m]["seed_off"] > SLIPPED} for m in methods}
        print(
            "- Places where the finished surface has left its own seed: "
            + "; ".join(f"{NAMES[m]} at {len(v)}" for m, v in lost.items())
            + "."
        )
        for m in dict.fromkeys((best, "grow") if "grow" in methods else (best,)):
            both = [p for p in places if p not in lost[m] | lost["ours"]]
            if both and len(both) < len(places):
                means = " against ".join(f"{np.mean([rows[p, q]['right'] for p in both]):.0%}" for q in ("ours", m))
                print(f"- Only the {len(both)} places where neither layercount nor {NAMES[m]} has: {means} on the right sheet.")
                against(rows, both, m)

    print(
        "- In every scroll the place where layercount is furthest ahead of it and the one where it is furthest behind: ", end=""
    )
    lead = {p: f"{p} ({(rows[p, 'ours']['right'] - rows[p, best]['right']) * 100:+.0f} points)" for p in places}
    print("; ".join(f"{lead[a]} and {lead[b]}" for a, b in for_pictures(rows, places, best).values()) + ".")
    print("\n### Scroll by scroll\n")
    print("| Scroll | Places | Judged | " + " | ".join(NAMES[m] for m in methods) + " |\n|---|---|---|" + "---|" * len(methods))
    for s in dict.fromkeys(rows[p, "ours"]["scroll"] for p in places):
        here = [p for p in places if rows[p, "ours"]["scroll"] == s]
        cells = [
            " / ".join(f"{np.mean([rows[p, m][k] for p in here]) * 100:.0f}" for k in ("right", "other", "missing"))
            for m in methods
        ]
        judged = np.mean([rows[p, "ours"]["judged"] for p in here])
        print(f"| {s} | {len(here)} | {judged:.0%} | " + " | ".join(cells) + " |")
    print("\nRight / other / empty in % of the judged part of the window.")

    sheets = [p for p in places if (p, "published") in rows]
    if sheets:
        print(f"\n### The {len(sheets)} places that a HerculeX sheet passes\n")
        table(rows, sheets, ["published", "published_best", *methods])

    print("### Every place\n")
    columns = [*methods, "published_best"]
    print("| Place | Judged | " + " | ".join(NAMES[m] for m in columns) + " |\n|---|---|" + "---|" * len(columns))
    for p in places:
        cells = [
            " / ".join(f"{rows[p, m][k] * 100:.0f}" for k in ("right", "other", "missing")) if (p, m) in rows else ""
            for m in columns
        ]
        print(f"| {p} | {rows[p, 'ours']['judged_cm2']:.1f} cm² | " + " | ".join(cells) + " |")

    print("\n### Usual offset from the known surface, in voxels\n")
    scrolls = list(dict.fromkeys(rows[p, "ours"]["scroll"] for p in places))
    print("| Method | " + " | ".join(scrolls) + " |\n|---|" + "---|" * len(scrolls))
    for m in (m for m in NAMES if any(k.startswith(f"{m} ") for k in data["offsets"])):
        print(
            f"| {NAMES[m]} | "
            + " | ".join(f"{data['offsets'][f'{m} {s}']:+.1f}" if f"{m} {s}" in data["offsets"] else "" for s in scrolls)
            + " |"
        )


if __name__ == "__main__":
    main()
