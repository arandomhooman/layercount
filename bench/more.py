"""layercount against GrowPatch with the seed held at the 46 further clicks, from more.json: python more.py

Clicks closer than 5 mm to one another in the same scroll (linked in chains) are one group. The differences are averaged within the groups first; the
ranges come from drawing the groups at random with replacement, 100,000 times.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

TOOLS = ("layercount", "growpatch_seed_held")


def difference(places: list[dict], share: str) -> tuple[float, float, float]:
    """layercount minus GrowPatch in points, with the 95 % range"""
    groups = dict.fromkeys(p["group"] for p in places)
    d = np.array([np.mean([100 * (p[TOOLS[0]][share] - p[TOOLS[1]][share]) for p in places if p["group"] == g]) for g in groups])
    drawn = np.random.default_rng(0).integers(0, len(d), (100_000, len(d)))
    return float(d.mean()), *(float(v) for v in np.percentile(d[drawn].mean(1), [2.5, 97.5]))


def main():
    places = json.loads(Path(__file__).with_name("more.json").read_text())["places"]
    scrolls = list(dict.fromkeys(p["scroll"] for p in places))
    for name, some in [("all", places)] + [(s, [p for p in places if p["scroll"] == s]) for s in scrolls]:
        shares = (" / ".join(f"{100 * np.mean([p[t][k] for p in some]):.1f}" for k in ("right", "other", "missing")) for t in TOOLS)
        print(f"{name}, {len(some)} clicks, right / other / empty:", *(f"{t} {v}" for t, v in zip(TOOLS, shares)))
    for t in TOOLS:
        drawn = [p[t]["true_share"] for p in places if p[t]["true_share"] is not None]
        print(f"{t}: {sum(v >= 0.9 for v in drawn)} clean pieces, {sum(bool(p[t]['starts']) for p in places)} start on the right sheet")
    for name, some in [("all", places)] + [(f"without {s}", [p for p in places if p["scroll"] != s]) for s in scrolls]:
        for k in ("right", "other"):
            print(f"{name}, {len({p['group'] for p in some})} groups, {k}: {{:+.2f}} ({{:+.2f}} to {{:+.2f}})".format(*difference(some, k)))


if __name__ == "__main__":
    main()
