"""How much of the known surfaces themselves is stretched or torn, and what the test says without the places where that is most.

    python reference.py BENCH_DIR [--most 0.05]

Counted are the quads of a known surface inside the window with a side longer than 1.5 times the usual 4 voxels: what the scorer calls a
tear in the surface of a method. BENCH_DIR/truth comes from prepare.py, the scores are those next to this script.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import score


def jumps(truth: np.ndarray, window_mm: float, um: float) -> float:
    """The share of torn quads in the window"""
    p = truth.astype(float)
    n = p.shape[1]
    inside = (np.abs(np.arange(n) - n // 2) * score.NODE * um / 1000 <= window_mm / 2)[:-1]
    a, b, c, d = p[:, :-1, :-1], p[:, :-1, 1:], p[:, 1:, :-1], p[:, 1:, 1:]
    side = np.maximum.reduce([np.linalg.norm(u - v, axis=0) for u, v in ((a, b), (c, d), (a, c), (b, d))])
    there = inside[:, None] & inside[None] & np.isfinite(side)
    return float((side[there] > 1.5 * score.NODE).mean())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", type=Path)
    ap.add_argument("--most", type=float, default=0.05, help="places with a larger share are left out of the second table")
    a = ap.parse_args()
    here = Path(__file__).parent
    share = {}
    for p in json.loads((here / "places.json").read_text()):
        share[p["name"]] = jumps(np.load(a.bench / "truth" / f"{p['name']}.npz")["truth"], p["window_mm"], p["um"])
    rows = json.loads((here / "scores.json").read_text())["rows"]
    out = [n for n, v in share.items() if v > a.most]
    for n in sorted(share, key=share.get, reverse=True)[:10]:
        best = max(r["right"] for r in rows if r["place"] == n and not r["method"].startswith("published"))
        print(f"{n}: {share[n]:.1%} of the known surface is stretched or torn; the best method has {best:.0%} right")
    print(f"{len(share)} places, {len(out)} left out: {' '.join(out)}")
    for m in dict.fromkeys(r["method"] for r in rows):
        all_ = [r for r in rows if r["method"] == m]
        kept = [r for r in all_ if r["place"] not in out]
        print(m, *(f"{k} {np.mean([r[k] for r in all_]):.1%} -> {np.mean([r[k] for r in kept]):.1%}" for k in ("right", "other", "missing")))


if __name__ == "__main__":
    main()
