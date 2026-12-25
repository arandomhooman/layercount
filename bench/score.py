"""Measures surfaces against a known one.

    python score.py BENCH_DIR OUT.json METHOD [METHOD ...] [--everything]

    BENCH_DIR/places.json        the places: name, scroll, seed (z, y, x), um (size of a voxel), window_mm
    BENCH_DIR/truth/PLACE.npz    truth: the known surface around the seed, (3, H, W) positions z, y, x, nodes 4 voxels apart, NaN = none
    BENCH_DIR/faces/PLACE.npz    near, other: how high above each of its nodes the nearest predicted surface lies, and the second nearest
    BENCH_DIR/METHOD/PLACE.npz   p: a surface (3, H, W) in the same form, step: voxels between its nodes, minutes

A surface is cut into cells of about 4 voxels. A quad of its mesh with a side longer than 1.5 steps (or a diagonal longer than that times
the root of 2) is a tear, for every method alike. Every cell looks up the nearest node of the known surface and its height above it.

What is judged: the window around the seed (window_mm, 20 x 20 mm in the test), away from the known surface's rim, and only where that
surface itself clearly lies on one predicted face (one within 3 voxels, no second one within 9). Elsewhere it runs between two faces, by
up to 10 voxels, and nobody can say which of them is meant. Every method follows the same prediction, so this favours none. On what is
left the heights fall into separate heaps, 0 and a whole layer or more: within 6 voxels a cell is on the right layer, otherwise on
another one, unless the surface has gone once around the scroll and passes the window again as the next layer. Methods draw a sheet at
slightly different depths, so the usual offset of each in a scroll (the median of all heights within 7 voxels) is taken off first; it is
reported too.

    judged       share of the window that is clear enough to be judged; the other shares are of this part
    right        covered on the right layer
    other        covered on other layers only
    missing      left empty
    true_share   the right part of the area that the method itself draws there
    piece_cm2    the largest piece on the right layer that hangs together without a tear, in judged area
    jumps        how often it slips: patches on another layer, at least 1 mm2 of each judged; an unclear stretch in the middle of one doesn't
                 make two of it
    starts       whether most of what the method draws within 0.5 mm of the seed is on the right layer (null: it draws nothing there)
    seed_off     how many voxels from its own seed the finished surface passes; for this nobody has to know the right sheet

--everything judges the unclear parts too, to see whether leaving them out changes the order of the methods.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

from layercount.grow import distance

NODE = 4  # voxels between the nodes of a known surface
TOL = 6.0  # voxels: a cell within this height of the known surface is on its layer
NEAR = 7.0  # voxels: heights that count for a method's usual offset
CLEAR = 3.0  # voxels: how near a predicted face the known surface has to lie to be clear
ROUND = 8.0  # mm: a cell that far off along the sheet has gone once around the scroll
FAR = 300.0  # voxels (some 20 layers): beyond this a surface has left the window
BLOB = np.ones((3, 3))


def closed(a: np.ndarray, times: int = 1) -> np.ndarray:
    return ndimage.binary_closing(np.pad(a, 3), BLOB, iterations=times)[3:-3, 3:-3]


def cells(p: np.ndarray, step: float) -> tuple[np.ndarray, np.ndarray]:
    """The quads of a surface cut into cells of about NODE voxels: (their middles (h, w, 3), which of them aren't tears)"""
    p = np.asarray(p, np.float64)
    cut = max(1, round(step / NODE))
    a, b, c, d = p[:, :-1, :-1], p[:, :-1, 1:], p[:, 1:, :-1], p[:, 1:, 1:]

    def length(u, v):
        return np.linalg.norm(u - v, axis=0)

    with np.errstate(invalid="ignore"):
        side = np.maximum.reduce([length(a, b), length(c, d), length(a, c), length(b, d)])
        diagonal = np.maximum(length(a, d), length(b, c))
        whole = (side <= 1.5 * step) & (diagonal <= 1.5 * 2**0.5 * step)

    def spread(v):
        return v.repeat(cut, -2).repeat(cut, -1)

    t = (np.arange(cut) + 0.5) / cut
    down, right = np.tile(t, whole.shape[0])[:, None], np.tile(t, whole.shape[1])[None]
    top = spread(a) * (1 - right) + spread(b) * right
    bottom = spread(c) * (1 - right) + spread(d) * right
    return np.moveaxis(top * (1 - down) + bottom * down, 0, -1), spread(whole)


class Known:
    """The known surface around one seed"""

    def __init__(self, truth, window_mm: float, um: float, faces=None):
        """faces: the heights of the nearest and the second nearest predicted face at every node; None: all of the surface is clear"""
        P = np.asarray(truth, np.float64)
        there = ~np.isnan(P[0])
        u, w = np.full_like(P, np.nan), np.full_like(P, np.nan)
        u[:, 1:-1], w[:, :, 1:-1] = P[:, 2:] - P[:, :-2], P[:, :, 2:] - P[:, :, :-2]
        N = np.cross(w, u, axis=0)
        N /= np.linalg.norm(N, axis=0)
        n = P.shape[1]
        inside = np.abs(np.arange(n) - n // 2) * NODE * um / 1000 <= window_mm / 2
        rim = ~ndimage.binary_erosion(there, iterations=3) | np.isnan(N[0])
        self.um, self.shape = um, there.shape
        self.window = inside[:, None] & inside[None] & there
        self.at = np.argwhere(there)  # row and column of every node; all else is a list over these nodes
        self.P, self.N = P[:, there].T, N[:, there].T
        self.middle = int(np.linalg.norm(self.at - n // 2, axis=1).argmin())
        self.inner = (self.window & ~rim)[there]
        self.clear = np.ones(len(self.P), bool)
        self.tree = cKDTree(self.P)
        self.cell_cm2 = (NODE * um * 1e-4) ** 2
        if faces is not None:
            one, two = (np.asarray(q, np.float64)[there] for q in faces)
            usual = np.nanmedian(one[np.abs(one) < NEAR])
            self.clear = (np.abs(one - usual) <= CLEAR) & ~(np.abs(two - usual) < 3 * CLEAR)

    def look(self, q: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """(height above the known surface, its nearest node, whether that lies in the window, the distance) of points (n, 3)"""
        d, i = self.tree.query(q, distance_upper_bound=FAR)
        near = np.isfinite(d)
        i = np.where(near, i, self.middle)
        h = np.einsum("ij,ij->i", q - self.P[i], np.nan_to_num(self.N[i]))
        return np.where(near, h, FAR), i, self.inner[i] & near, np.where(near, d, FAR)


@dataclass
class Cells:
    """What is known of every cell (h, w) of a method's surface"""

    height: np.ndarray  # above the known surface
    node: np.ndarray  # its nearest node there
    on: np.ndarray  # in the window, and no tear
    distance: np.ndarray
    away: np.ndarray  # once around the scroll
    start: np.ndarray  # the heights of all within 0.5 mm of the seed


def lookup(k: Known, p: np.ndarray, step: float, seed=None) -> Cells:
    q, ok = cells(p, step)
    height, distance = np.zeros(ok.shape, np.float32), np.zeros(ok.shape, np.float32)
    node, on = np.zeros(ok.shape, np.int64), np.zeros(ok.shape, bool)
    height[ok], node[ok], on[ok], distance[ok] = k.look(q[ok])
    start = height[:0].ravel()
    if seed is not None:
        start = height[ok][np.linalg.norm(q[ok] - np.asarray(seed, float), axis=1) * k.um < 500]
    away = gone_round(k, q, ok, node, step / max(1, round(step / NODE)))
    return Cells(height, node, on & ok, distance, away, start)


def gone_round(k: Known, q: np.ndarray, ok: np.ndarray, node: np.ndarray, size: float) -> np.ndarray:
    """Cells that lie under the window only because the surface has gone once around the scroll and passes it again as the next layer, which
    is no mistake: along the mesh they are more than ROUND mm from the place in the known surface next to them. For that the rows and columns
    of the mesh are laid on those of the known surface, by what lies within 3 mm of the seed."""
    out = np.zeros(ok.shape, bool)
    y, x = np.nonzero(ok)
    mm = k.um / 1000
    if not len(y):
        return out
    m = np.linalg.norm(q[y, x] - k.P[k.middle], axis=1).argmin()
    a = np.stack([y - y[m], x - x[m]], 1) * size * mm
    b = (k.at[node[y, x]] - k.at[k.middle]) * NODE * mm
    near = np.linalg.norm(a, axis=1) < 3
    if near.sum() < 50:
        return out
    from_, to = a[near].mean(0), b[near].mean(0)
    u, _, v = np.linalg.svd((a[near] - from_).T @ (b[near] - to))
    out[y, x] = np.linalg.norm((a - from_) @ u @ v + to - b, axis=1) > ROUND
    return out


def measure(k: Known, c: Cells, offset: float = 0.0) -> dict:
    h, clear = c.height - offset, k.clear[c.node]
    same = c.on & (np.abs(h) <= TOL) & (c.distance <= 12)
    right = same & clear
    other = c.on & clear & ~same & ~c.away
    calm = c.on & ~clear & (np.abs(h) <= 3 * TOL)  # unclear: holds a piece together but doesn't count
    judged = np.zeros(k.shape, bool)
    judged[tuple(k.at[k.inner & k.clear].T)] = True
    area = judged.sum()

    def covers(m):  # the judged nodes of the known surface under these cells; single misses of the look-up are closed
        g = np.zeros(k.shape, bool)
        g[tuple(k.at[c.node[m]].T)] = True
        return closed(g) & judged

    on_right, on_other = covers(right), covers(other)
    pieces, _ = ndimage.label(right | calm)
    size = np.bincount(pieces[right], minlength=1)
    best = max((covers(right & (pieces == j)).sum() for j in np.argsort(-size)[:3] if size[j]), default=0)
    jumps = 0
    if other.any():
        patches, _ = ndimage.label(closed(c.on & ~same & ~c.away, 2), BLOB)  # joined through the unclear cells too
        jumps = int((np.bincount(patches[other], minlength=1) * k.cell_cm2 * 100 >= 1.0).sum())
    drawn, full = right.sum() + other.sum(), k.inner.sum()
    return {
        "starts": bool(np.mean(np.abs(c.start - offset) <= TOL) > 0.5) if len(c.start) else None,
        "window_cm2": round(float(full * k.cell_cm2), 2),
        "judged": round(float(area / full), 3),
        "judged_cm2": round(float(area * k.cell_cm2), 2),
        "right": round(float(on_right.sum() / area), 4),
        "other": round(float((on_other & ~on_right).sum() / area), 4),
        "missing": round(float((judged & ~on_right & ~on_other).sum() / area), 4),
        "true_share": round(float(right.sum() / drawn), 4) if drawn else None,
        "piece_cm2": round(float(best * k.cell_cm2), 2),
        "jumps": jumps,
    }


def known(bench: Path, place: dict, everything: bool = False) -> Known:
    f = np.load(bench / "faces" / f"{place['name']}.npz")
    truth = np.load(bench / "truth" / f"{place['name']}.npz")["truth"]
    return Known(truth, place["window_mm"], place["um"], None if everything else (f["near"], f["other"]))


NOTHING = Cells(*(np.zeros((1, 1), t) for t in (float, int, bool, float, bool)), np.zeros(0))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("methods", nargs="+")
    ap.add_argument("--everything", action="store_true")
    a = ap.parse_args()
    places = json.loads((a.bench / "places.json").read_text())
    rows, offsets = [], {}
    for scroll in dict.fromkeys(p["scroll"] for p in places):
        here = [p for p in places if p["scroll"] == scroll]
        K = {p["name"]: known(a.bench, p, a.everything) for p in here}
        for method in a.methods:
            found, minutes, off = {}, {}, {}
            for p in here:
                f = a.bench / method / f"{p['name']}.npz"
                if not f.exists():  # not run there; a run that failed leaves an empty surface
                    print(f"{method} has no surface at {p['name']}: left out", flush=True)
                    continue
                z = np.load(f)
                minutes[p["name"]] = float(z["minutes"])
                some = np.isfinite(z["p"][0]).sum() > 3
                off[p["name"]] = round(distance(z["p"].astype(np.float64), p["seed"], float(z["step"])), 1) if some else None
                found[p["name"]] = lookup(K[p["name"]], z["p"], float(z["step"]), p["seed"]) if some else NOTHING
            near = [
                c.height[c.on & K[n].clear[c.node] & (np.abs(c.height) <= NEAR)] for n, c in found.items() if c is not NOTHING
            ]
            near = np.concatenate(near or [np.zeros(0)])
            offset = float(np.median(near)) if len(near) else 0.0
            if found:
                offsets[f"{method} {scroll}"] = round(offset, 2)
            for n, c in found.items():
                row = {"place": n, "scroll": scroll, "method": method, "minutes": round(minutes[n], 2), "seed_off": off[n]}
                rows.append(row | measure(K[n], c, offset))
            print(scroll, method, len(found), "places", flush=True)
    a.out.write_text(json.dumps({"offsets": offsets, "rows": rows}, indent=0))


if __name__ == "__main__":
    main()
