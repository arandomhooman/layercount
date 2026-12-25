"""Do the chains of windings.json count right? Against the published windings of PHerc. 0139.

    python chains.py [--cache DIR] WINDINGS.json ...            files of layercount or layercount-windings
    python chains.py [--cache DIR] ALL.jsonl                    what layercount-windings has written, every window by itself

The open data has the scroll's windings w023 to w059 as pieces of a little more than one turn. The number in a piece's name can't be taken as
it is: each piece goes on where the next one has begun, on the same sheet, and w035 and w050 are only parts of a turn. So every node gets
a number that runs on along the sheet, from its piece's number and the angle around the scroll's axis: a full turn is 1. w046 is left out,
because it lies on the sheet of w045 nearly everywhere; between that and w047 is a sheet that nobody has published.

The points of a chain lie on a straight line across the sheets. Where that line crosses a published surface there is a known winding. Two
crossings within 5 voxels are the same sheet if their numbers agree; if they don't, the spot is unclear. A point has a known winding if it
lies within 4 voxels of a clear crossing. A pair of points has a certain difference if every step from one crossing to the next between them
is one winding. It is right if layercount's difference is the known one, sign included; two points on the same sheet are always wrong.

Pairs without a certain difference tend to lie at difficult spots. So another line counts all pairs whose two points have a known winding,
whatever lies between them, and one says how many could not be judged at all. The one on points that follow each other in a chain is the
number for the files as they are now: they hold every step from one sheet to the next as a pair of its own, because the spiral fit takes a
chain as a whole as soon as one of its points lies on no patch. The .jsonl still has the chains whole. The 95 % ranges come from drawing whole
places.
"""

from __future__ import annotations

import argparse
import json
import re
from itertools import combinations
from pathlib import Path

import numpy as np
from prepare import known_surface
from scipy.spatial import cKDTree

from layercount import volumes

NEAR = 4.0  # voxels from a point to its crossing
SAME = 5.0  # voxels: two crossings closer than this are at the same sheet
AGREE = 0.25  # of a turn
FINE = 3.0  # voxels between the points that a published surface is turned into
FROM, TO, NOT = 23, 59, 46
TURN = 2 * np.pi


def names() -> list[tuple[int, str]]:
    """(number, name for prepare.known_surface) of every published piece of PHerc. 0139 that is used"""
    listing = volumes.get(f"{volumes.BUCKET}/?list-type=2&delimiter=/&prefix=PHerc0139/segments/").decode()
    found = re.findall(r"segments/(\d{14})-w(\d{3})_", listing)
    return sorted({(int(w), f"0139_w{w}_{date}") for date, w in found if FROM <= int(w) <= TO and int(w) != NOT})


def wrapped(a):
    return (a + np.pi) % TURN - np.pi


def numbered(surfaces: list[np.ndarray], numbers: list[int], axis: np.ndarray) -> list[np.ndarray]:
    """For every node of every piece its winding, running on along the sheet. The columns of a piece go around the scroll; the angle grows
    towards the scroll's inside (checked where one piece goes on as the next)."""
    out, last = [], 0.0
    for p, w in zip(surfaces, numbers):
        a = np.arctan2(p[1] - np.interp(p[0], axis[:, 0], axis[:, 1]), p[2] - np.interp(p[0], axis[:, 0], axis[:, 2]))
        there = np.flatnonzero(np.isfinite(a).any(0))
        usual = np.unwrap(np.angle(np.nansum(np.exp(1j * a[:, there]), 0)))  # the angle of every column
        usual = np.interp(np.arange(a.shape[1]), there, usual)
        m = a.shape[1] // 2
        last += wrapped(usual[m] - last)  # the pieces' middles move slowly from one piece to the next
        usual += last - usual[m]
        out.append(w - (usual + wrapped(a - usual)) / TURN)
    return out


def dense(p: np.ndarray, number: np.ndarray, step: float, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """A surface as points about FINE voxels apart, only its quads in a box: (n, 4), position and number"""
    p = np.concatenate([p, number[None]])
    a = np.stack([p[:, :-1, :-1], p[:, :-1, 1:], p[:, 1:, :-1], p[:, 1:, 1:]])
    inside = (a[:, :3].min(0) <= hi[:, None, None]).all(0) & (a[:, :3].max(0) >= lo[:, None, None]).all(0)  # NaN is in no box
    a = a[:, :, inside]
    f = (np.arange(int(np.ceil(step / FINE))) + 0.5) / np.ceil(step / FINE)
    u, v = (g.ravel()[:, None, None] for g in np.meshgrid(f, f, indexing="ij"))
    q = (a[0] * (1 - v) + a[1] * v) * (1 - u) + (a[2] * (1 - v) + a[3] * v) * u
    return q.transpose(0, 2, 1).reshape(-1, 4)


class Known:
    """The published windings around some points"""

    def __init__(self, pieces: list[tuple], points: np.ndarray):
        lo, hi = points.min(0) - 20, points.max(0) + 20
        near = [dense(p, number, step, lo, hi) for p, number, step in pieces]
        self.near = [(cKDTree(d[:, :3]), d[:, 3]) for d in near if len(d)]

    def crossings(self, a: np.ndarray, b: np.ndarray, over: float = 8.0) -> list[tuple[float, float]]:
        """(voxels from a, number) of every published sheet on the line from a to b and a little beyond, NaN for unclear ones"""
        length = np.linalg.norm(b - a)
        t = np.arange(-over, length + over + 0.5, 0.5)
        q = a + (b - a) / length * t[:, None]
        found = []
        for tree, number in self.near:
            d, k = tree.query(q, distance_upper_bound=FINE)
            for run in np.split(np.arange(len(t)), np.flatnonzero(np.diff(np.isfinite(d).astype(int))) + 1):
                if np.isfinite(d[run[0]]):
                    m = run[d[run].argmin()]
                    found.append((float(t[m]), float(number[k[m]])))
        out = []
        for at, n in sorted(found):
            if out and at - out[-1][0] < SAME:
                if not abs(n - out[-1][1]) < AGREE:
                    out[-1] = (out[-1][0], np.nan)
            else:
                out.append((at, n))
        return out


def differences(known: Known, line: np.ndarray) -> list[tuple[int, int, int, bool]]:
    """(i, j, known difference of windings, is it certain) of the pairs of points on a line (n, 3) that both have a known winding"""
    c = known.crossings(line[0], line[-1])
    if not c:
        return []
    at, number = np.array(c).T
    steps = np.diff(number)
    certain = np.abs(np.abs(steps) - 1) < AGREE  # False for NaN
    t = np.linalg.norm(line - line[0], axis=1)
    own = np.abs(t[:, None] - at).argmin(1)
    good = (np.abs(t - at[own]) <= NEAR) & np.isfinite(number[own])
    out = []
    for i, j in combinations(np.flatnonzero(good), 2):
        between = slice(own[i], own[j])
        sure = bool(certain[between].all())
        out.append((i, j, int(np.round(steps[between]).sum() if sure else np.round(number[own[j]] - number[own[i]])), sure))
    return out


def published(cache: Path) -> list[tuple]:
    """(surface, number of every node, voxels between its nodes) of all pieces"""
    p, w = [], []
    for number, name in names():
        try:
            p.append(known_surface(name, cache))
            w.append(number)
        except SystemExit:  # one of the two of w030 has no mesh in this scan
            print(f"{name} has no surface in this scan: left out")
    return [
        (s, n, step)
        for (s, step), n in zip(p, numbered([s.astype(np.float64) for s, _ in p], w, volumes.scroll_axis("0139", cache)))
    ]


def read(file: Path) -> list[tuple[str, list[np.ndarray]]]:
    """(name, chains) of a windings.json, or of every window in a .jsonl; a chain is (n, 4): z, y, x and the number"""
    if file.suffix == ".jsonl":
        windows = [json.loads(v) for v in file.read_text().splitlines()]
        return [
            ("x {2}, y {1}, z {0}".format(*w["seed_zyx"]), [np.array(c) for c in w["chains"]]) for w in windows if w.get("chains")
        ]
    collections = json.loads(file.read_text())["collections"].values()
    return [(str(file), [np.array([(*q["p"][::-1], q["wind_a"]) for q in c["points"].values()]) for c in collections])]


def share(right: np.ndarray, which: np.ndarray, place: np.ndarray) -> str:
    good, every = (np.bincount(place, v, place.max() + 1) for v in (right & which, which))
    draw = np.random.default_rng(0).integers(0, len(good), (10_000, len(good)))
    lo, hi = np.percentile(good[draw].sum(1) / np.maximum(every[draw].sum(1), 1), [2.5, 97.5])
    return f"{good.sum():.0f} of {every.sum():.0f} = {good.sum() / max(every.sum(), 1):.1%} (95 % range {lo:.1%} to {hi:.1%})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--cache", type=Path, default=volumes.default_cache())
    a = ap.parse_args()
    pieces, pairs, whole, every = published(a.cache), [], [], 0
    for n, (name, chains) in enumerate(v for file in a.files for v in read(file)):
        known, here = Known(pieces, np.concatenate(chains)[:, :3]), []
        for c in chains:
            every += len(c) * (len(c) - 1) // 2
            d = [(n, k, c[j, 3] - c[i, 3], sure, j == i + 1) for i, j, k, sure in differences(known, c[:, :3])]
            here += d
            if any(sure for *_, sure, _ in d):
                whole.append((n, all(k == u for _, k, u, sure, _ in d if sure)))
        good = [k == u for _, k, u, sure, _ in here if sure]
        said = f", {np.mean(good):.1%} right" if good else ""
        print(f"{name}: {len(chains)} chains, {len(good)} certain pairs{said}", flush=True)
        pairs += here
    p, whole = np.array(pairs, float), np.array(whole)
    place, apart, right, sure = p[:, 0].astype(int), np.abs(p[:, 1]), p[:, 1] == p[:, 2], p[:, 3] > 0
    print("\npairs with a certain difference:", share(right, sure, place))
    for k in range(6):
        some = sure & (apart == k if k < 5 else apart >= 5)
        if some.any():
            print(f"  {k}{'' if k < 5 else ' or more'} windings apart:", share(right, some, place))
    print("  wrong by:", dict(zip(*(v.tolist() for v in np.unique((p[:, 2] - p[:, 1])[~right & sure], return_counts=True)))))
    print("chains without a mistake in them:", share(whole[:, 1] > 0, np.ones(len(whole), bool), whole[:, 0].astype(int)))
    print("all pairs of points with a known winding:", share(right, np.ones(len(p), bool), place))
    print("only points that follow each other in a chain:", share(right, p[:, 4] > 0, place))
    print(
        f"not judged: {every - len(p)} of {every} pairs = {1 - len(p) / every:.0%}, a point of them is at no published sheet or an unclear one"
    )


if __name__ == "__main__":
    main()
