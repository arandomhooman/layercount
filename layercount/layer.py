"""Takes one numbered layer out of a slab as a surface: its depth at every node.

Where the prediction shows the layer, its face is taken as it is. Across small gaps the surface is carried along the slope of
the layering in the CT, held at the faces on both sides. That surface is found as in the "pile" follower of the PHerc. 0358 First
Letters entry by The Greek Library Team (see THIRD_PARTY.md), written anew here.
"""

from __future__ import annotations

import numpy as np
from numba import njit, prange
from scipy import ndimage

from .slab import CELL, NODE, PLANE, Slab
from .surface import planes

MEASURED, CARRIED = 2, 4  # kinds of nodes: seen in the prediction, or carried across a gap


# -- a surface that follows the layering, held at some places -----------------------------------------------------------
@njit(cache=True, parallel=True)
def _read(V, h):
    """V (D / PLANE, H, W) at the depths h (H, W)"""
    D, H, W = V.shape
    out = np.zeros((H, W), np.float64)
    for i in prange(H):
        for j in range(W):
            x = h[i, j] / PLANE
            x = min(max(x if x == x else 0.0, 0.0), D - 1.001)
            k = int(x)
            out[i, j] = (1 - x + k) * V[k, i, j] + (x - k) * V[k + 1, i, j]
    return out


@njit(cache=True)
def _node(m, d, to, w, p):
    v = d[m] * p[m]
    for k in range(4):
        if to[m, k] >= 0:
            v -= w[m, k] * p[to[m, k]]
    return v


@njit(cache=True, parallel=True)
def _times(d, to, w, p, q):
    s = 0.0
    for m in prange(len(p)):
        q[m] = _node(m, d, to, w, p)
        s += q[m] * p[m]
    return s


@njit(cache=True, parallel=True)
def _step(length, d, p, q, x, r, z):
    s = 0.0
    for m in prange(len(p)):
        x[m] += length * p[m]
        r[m] -= length * q[m]
        z[m] = r[m] / d[m]
        s += r[m] * z[m]
    return s


@njit(cache=True, parallel=True)
def _turn(share, z, p):
    """p = z + share p; returns the largest of the old p"""
    n, k = len(p), 64
    top = np.zeros(k)
    for c in prange(k):
        t = 0.0
        for m in range(c * n // k, (c + 1) * n // k):
            t = max(t, abs(p[m]))
            p[m] = z[m] + share * p[m]
        top[c] = t
    return top.max()


@njit(cache=True)
def _descend(h, free, wy, wx, sy, sx, most, tol):
    """Weighted least squares for h[i + 1, j] - h[i, j] = sy and h[i, j + 1] - h[i, j] = sx over the free nodes, by conjugate
    gradients; h is changed in place"""
    H, W = h.shape
    number = np.full((H, W), -1, np.int32)
    n = 0
    for i in range(H):
        for j in range(W):
            if free[i, j]:
                number[i, j] = n
                n += 1
    x, r, d = np.zeros(n), np.zeros(n), np.full(n, 1e-9)
    to, w = np.full((n, 4), -1, np.int32), np.zeros((n, 4))
    for i in range(H):
        for j in range(W):
            m = number[i, j]
            if m < 0:
                continue
            x[m] = h[i, j]
            for q in range(4):
                a, b = i + (q == 0) - (q == 1), j + (q == 2) - (q == 3)
                if not (0 <= a < H and 0 <= b < W):
                    continue
                if q == 0:
                    v, s = wy[i, j], sy[i, j]
                elif q == 1:
                    v, s = wy[a, j], -sy[a, j]
                elif q == 2:
                    v, s = wx[i, j], sx[i, j]
                else:
                    v, s = wx[i, b], -sx[i, b]
                if v > 0:
                    r[m] += v * (h[a, b] - h[i, j] - s)
                    d[m] += v
                    if number[a, b] >= 0:
                        to[m, q] = number[a, b]
                        w[m, q] = v
    z = r / d
    p = z.copy()
    rz = (r * z).sum()
    q = np.zeros(n)
    it = 0
    while it < most and rz > 0:
        it += 1
        pq = _times(d, to, w, p, q)
        if not pq > 0:
            break
        length = rz / pq
        new = _step(length, d, p, q, x, r, z)
        big = abs(length) * _turn(new / rz, z, p)
        rz = new
        if big < tol:
            break
    for i in range(H):
        for j in range(W):
            if number[i, j] >= 0:
                h[i, j] = x[number[i, j]]


def follow(s: Slab, h0, held, where, below: float = 4.0, times: int = 8, clear: float = 0.0045, bend: float = 0.5):
    """Depths on the cells `where` that follow the layering `below` voxels under the face, held at h0 on the cells `held`.
    clear: a layering this clear has half its full say; bend: steps that disagree by more voxels than this lose influence."""
    h, free = h0.astype(np.float64), where & ~held
    if not free.any():
        return h
    for it in range(times):
        sy, sx, e = (_read(v, h + below) for v in (s.slope_y, s.slope_x, s.clear))
        w = np.where(where, e / (e + clear), 0)
        sides = []
        for slope, a, b in ((sy, np.s_[:-1], np.s_[1:]), (sx, np.s_[:, :-1], np.s_[:, 1:])):
            step = CELL * 0.5 * (slope[a] + slope[b])
            v = np.where(where[a] & where[b] & (free[a] | free[b]), np.minimum(w[a], w[b]) + 1e-4, 0)
            if it:
                off = np.abs(h[b] - h[a] - step)
                v *= np.where(off > bend, bend / np.maximum(off, 1e-9), 1)
            sides.append((v, step))
        x = h.copy()
        _descend(x, free, sides[0][0], sides[1][0], sides[0][1], sides[1][1], 3000, 1e-3)
        d = x - h
        h += 0.7 * d
        if it > 1 and np.sqrt((d[free] ** 2).mean()) < 0.03:
            break
    return h


# -- the faces next to an expected depth --------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _pick(X, C, h, where, reach, apart, thick):
    """The face within `reach` of the expected depth h, if no other one is less than `apart` further off; NaN otherwise.
    thick: whether faces that are too thick to be one count too"""
    H, W, K = X.shape
    out = np.full((H, W), np.nan, np.float32)
    for i in prange(H):
        for j in range(W):
            if not where[i, j]:
                continue
            best, second, v = 1e9, 1e9, np.nan
            for k in range(K):
                if C[i, j, k] == 0:
                    break
                if C[i, j, k] != 1 and not thick:
                    continue
                d = abs(X[i, j, k] - h[i, j])
                if d < best:
                    best, second, v = d, best, X[i, j, k]
                elif d < second:
                    second = d
            if best <= reach and second >= best + apart:
                out[i, j] = v
    return out


@njit(cache=True, parallel=True)
def _steady(x, h, tol):
    """Nodes that lie as far from the expected depth as nearly all their neighbours do"""
    H, W = x.shape
    out = np.zeros((H, W), np.bool_)
    for i in prange(H):
        for j in range(W):
            if not x[i, j] == x[i, j]:
                continue
            d, there, same = x[i, j] - h[i, j], 0, 0
            for q in range(4):
                a, b = i + (q == 0) - (q == 1), j + (q == 2) - (q == 3)
                if 0 <= a < H and 0 <= b < W and x[a, b] == x[a, b]:
                    there += 1
                    same += abs(x[a, b] - h[a, b] - d) <= tol
            out[i, j] = same >= 2 and same >= there - 1
    return out


def _sure(s: Slab, h, where, reach=5.0, apart=4.0, least=20) -> np.ndarray:
    """The faces next to the expected depths h where there is no doubt which one is meant; NaN elsewhere"""
    h = h.astype(np.float32)
    x = _pick(s.X, s.C, h, where, reach, apart, False)
    ok = _steady(x, h, 1.0)
    lab, n = ndimage.label(ok)
    if n:
        ok &= np.bincount(lab.ravel())[lab] >= least
    return np.where(ok, x, np.nan).astype(np.float32)


# -- between nodes and cells ---------------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _coarse(x, share=0.25):
    """The mean depth around every CELL-th node, where at least `share` of the nodes there have one"""
    H, W = x.shape
    out = np.full(((H + CELL - 1) // CELL, (W + CELL - 1) // CELL), np.nan)
    for i in prange(out.shape[0]):
        for j in range(out.shape[1]):
            n, t = 0, 0.0
            for a in range(max(i * CELL - CELL // 2, 0), min(i * CELL + CELL // 2, H)):
                for b in range(max(j * CELL - CELL // 2, 0), min(j * CELL + CELL // 2, W)):
                    if x[a, b] == x[a, b]:
                        n += 1
                        t += x[a, b]
            if n >= share * CELL * CELL:
                out[i, j] = t / n
    return out


@njit(cache=True, parallel=True)
def _fine(h, H, W):
    """From every CELL-th node to all of them"""
    out = np.zeros((H, W), np.float32)
    A, B = h.shape
    for i in prange(H):
        a = min(i // CELL, A - 1)
        c = min(a + 1, A - 1)
        v = i / CELL - a
        for j in range(W):
            b = min(j // CELL, B - 1)
            d = min(b + 1, B - 1)
            u = j / CELL - b
            out[i, j] = (h[a, b] * (1 - u) + h[a, d] * u) * (1 - v) + (h[c, b] * (1 - u) + h[c, d] * u) * v
    return out


def _all_nodes(m, shape):
    return m.repeat(CELL, 0).repeat(CELL, 1)[: shape[0], : shape[1]]


def _nearest(known):
    """For every cell the indices of the nearest one that is known"""
    return tuple(ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True))


def _settle(s: Slab, x, held, where, seen, passes: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """(depths, kinds) on the cells `where` from the faces x that are sure (NaN = none): carried along the layering between them,
    then every face near that course which leaves no doubt is taken too. held: a first depth for every cell."""
    H, W = s.valid.shape
    kind = np.where(np.isfinite(x), MEASURED, 0).astype(np.uint8)
    reached = _all_nodes(where, (H, W)) & s.valid
    for q in range(passes + 1):
        at = _coarse(x)
        fixed = np.isfinite(at) & where
        h = follow(s, np.where(fixed, at, held), fixed, where)
        fine = _fine(np.where(where, h, held[_nearest(where)]).astype(np.float32), H, W)
        f = np.isfinite(x)  # carry the small differences to the measured nodes along
        w = ndimage.gaussian_filter(f.astype(np.float32), 6.0)
        off = ndimage.gaussian_filter(np.where(f, x - fine, 0).astype(np.float32), 6.0) / np.maximum(w, 1e-3)
        fine = fine + np.where(w > 0.02, off, 0)
        if q == passes:
            break
        more = _sure(s, fine, reached & seen, reach=6.0)
        add = np.isfinite(more) & ~np.isfinite(x)
        x[add], kind[add] = more[add], MEASURED
    out = np.where(np.isfinite(x), x, fine)
    kind[(kind == 0) & reached & (out > 2) & (out < 2 * s.half - 2)] = CARRIED
    return np.where(kind > 0, out, np.nan).astype(np.float32), kind


def layer(s: Slab, U: np.ndarray, B: np.ndarray, n: float, gap_mm: float = 1.0, least: int = 60):
    """(depths, kinds) of the layer with number n at every node of a slab: MEASURED, or CARRIED across gaps up to gap_mm from what
    is measured, 0 beyond. None if there is next to nothing of it."""
    H, W = s.valid.shape
    X, C, cell_mm = s.X[::CELL, ::CELL], s.C[::CELL, ::CELL], CELL * NODE * s.voxel_um * 1e-3
    d = np.where((C > 0) & ~(B > 0.5), np.abs(U - n), np.inf)
    at = np.where(d.min(-1) < 0.5, np.take_along_axis(X, d.argmin(-1)[..., None], -1)[..., 0], np.nan)
    for sigma, most in ((4.0, 6.0), (2.0, 3.5)):  # single faces off the course of their surroundings are not this layer
        v = np.isfinite(at)
        if v.sum() < least:
            return None
        course = planes(np.where(v, at, 0)[None].astype(np.float64), v.astype(np.float64), sigma)[0]
        at = np.where(v & (np.abs(at - course) <= most), at, np.nan)
    inner = ndimage.minimum_filter(s.valid, 3)[::CELL, ::CELL]
    v = np.isfinite(at) & inner
    lab, _ = ndimage.label(v, np.ones((3, 3)))
    v &= np.bincount(lab.ravel())[lab] >= least
    if not v.any():
        return None
    far, i = ndimage.distance_transform_edt(~v, return_indices=True)
    held = at[tuple(i)]
    where = inner & (far * cell_mm <= gap_mm)  # across gaps, not out over the rim
    where &= ndimage.binary_closing(np.pad(v, 60), iterations=int(gap_mm / cell_mm))[60:-60, 60:-60] | v
    h = follow(s, held, v & where, where)
    seen = _all_nodes(v, (H, W)) & s.valid
    course = _fine(np.where(where, h, h[_nearest(where)]).astype(np.float32), H, W)
    return _settle(s, _pick(s.X, s.C, course, seen, 3.0, 3.0, True), held, where, seen)
