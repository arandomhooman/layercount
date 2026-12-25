"""The numbered faces of a slab as points: all of them, or chains across the layers with relative winding numbers.

The files have the form that the Vesuvius Challenge's spiral fit takes as relative_windings.json (VC3D's point collections): some
points of one spot, each with the number of its winding, of which only the differences count. People place them by hand.
"""

from __future__ import annotations

import time
from uuid import NAMESPACE_OID, uuid5

import numpy as np

from .slab import CELL, NODE

SURE = 0.1  # share of broken rules up to which a face's number is trusted
AGREE, LEVEL = 6, 3.0  # so many of the eight columns around have to show the same layer within so many voxels of its depth


def _columns(r) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Position and normal of the guide at every numbered column of the slab, and the depths of its faces"""
    P, N = (v[:, ::CELL, ::CELL] for v in r.slab.frame())
    return P, N, r.slab.X[::CELL, ::CELL]


def points(r) -> dict[str, np.ndarray]:
    """Every numbered face of the last slab as a point of the scroll: xyz (n, 3), its layer, the share of broken rules there, and how
    many of the eight columns around agree"""
    P, N, x = _columns(r)
    i, j, k = np.nonzero(np.isfinite(r.numbers) & np.isfinite(P[0])[..., None])
    zyx = P[:, i, j] + (r.slab.half - x[i, j, k]) * N[:, i, j]
    return {
        "xyz": zyx[::-1].T.astype(np.float32),
        "layer": np.round(r.numbers[i, j, k]).astype(np.int16),
        "broken": r.broken[i, j, k].astype(np.float16),
        "agree": agreeing(r)[i, j, k],
    }


def agreeing(r) -> np.ndarray:
    """For every numbered face: how many of the eight columns around have one of the same layer at about the same depth. A false face, on
    a bridge from one sheet to the next, climbs too steeply for that."""
    x = r.slab.X[::CELL, ::CELL]
    H, W, K = x.shape
    u, d = (np.pad(v, ((1, 1), (1, 1), (0, 0)), constant_values=np.nan) for v in (np.round(r.numbers), x))
    count = np.zeros(x.shape, np.uint8)
    for i, j in ((i, j) for i in (0, 1, 2) for j in (0, 1, 2) if (i, j) != (1, 1)):
        there = np.zeros(x.shape, bool)
        for k in range(K):
            there |= (u[i : i + H, j : j + W, k, None] == u[1:-1, 1:-1]) & (np.abs(d[i : i + H, j : j + W, k, None] - x) <= LEVEL)
        count += there
    return count


def chains(r, voxel_um: float, apart_mm: float = 2.0, sure: float = SURE) -> list[np.ndarray]:
    """From every square of apart_mm the column with the most faces whose numbers can be trusted, because hardly any rule contradicts
    them and the columns around agree: a list of (n, 4), z, y, x and the layer, from the scroll's centre outwards. Where a number is left
    out, or one goes back, the chain ends and a new one begins: over a wide gap the numbering goes by the distance alone, and that is
    often wrong. Chains of fewer than two faces are left out."""
    P, N, x = _columns(r)
    good = np.isfinite(r.numbers) & (r.broken <= sure) & (r.slab.C[::CELL, ::CELL] == 1) & np.isfinite(P[0])[..., None]
    good &= agreeing(r) >= AGREE
    side = max(1, round(apart_mm * 1000 / voxel_um / (CELL * NODE)))
    out = []
    for top in range(0, good.shape[0], side):
        for left in range(0, good.shape[1], side):
            count = good[top : top + side, left : left + side].sum(-1)
            i, j = np.nonzero(count == count.max())
            m = np.argmin(
                (i - count.shape[0] / 2) ** 2 + (j - count.shape[1] / 2) ** 2
            )  # of equal ones that nearest to the middle
            i, j = top + i[m], left + j[m]
            k = np.nonzero(good[i, j])[0]
            k = k[np.argsort(x[i, j, k])]
            layer = np.round(r.numbers[i, j, k])
            chain = np.column_stack([P[:, i, j] + (r.slab.half - x[i, j, k])[:, None] * N[:, i, j], layer])
            out += [chain[run] for run in runs(layer)]
    return out


def runs(layer: np.ndarray) -> list[np.ndarray]:
    """Where the numbers along a column go up by one from face to face: the positions of every such run of at least two faces. A second
    face of the same layer is passed over. Where a number is left out, or one goes back, a new run begins."""
    k = np.flatnonzero(np.diff(layer, prepend=np.nan) != 0)
    return [run for run in np.split(k, np.flatnonzero(np.diff(layer[k]) != 1) + 1) if len(run) > 1]


def steps(chains: list[np.ndarray]) -> list[np.ndarray]:
    """Every step of a chain from one sheet to the next as a pair of its own, the way the files hold them. The spiral fit takes a chain as a
    whole as soon as one of its points lies on no patch, and behind a wrong step all of its numbers are off. A wrong pair does harm only
    at its own place."""
    return [c[i : i + 2] for c in chains for i in range(len(c) - 1)]


def point_collections(chains: list[np.ndarray], name: str) -> dict:
    """Chains as VC3D's point collections, ready for json.dump. Each has an identity made from its points, so the files of several places go
    into one dataset, and the same chain can't get in twice."""
    now, n, out = int(time.time() * 1000), 0, {}
    for i, chain in enumerate(chains, 1):
        placed = {}
        for z, y, x, layer in chain.tolist():
            n += 1  # every point of the file has a number of its own
            placed[str(n)] = {"creation_time": now, "p": [round(x, 2), round(y, 2), round(z, 2)], "wind_a": layer}
        out[str(i)] = {
            "uuid": str(uuid5(NAMESPACE_OID, f"{name} {[(*q['p'], q['wind_a']) for q in placed.values()]}")),
            "name": f"{name}_{i}",
            "metadata": {"winding_is_absolute": False},
            "color": [0.2, 0.8, 1.0],
            "points": placed,
        }
    return {"vc_pointcollections_json_version": "1", "collections": out}
