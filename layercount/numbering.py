"""Gives every predicted face in a slab the number of the papyrus layer it lies on, all at once.

A tracer that walks from a seed is lost after one wrong step: where two layers touch it climbs onto the neighbour, and all that
comes after lies there too. Here no single step decides. Between the faces of the slab there are two kinds of rules:

    "the same layer"     two faces of neighbouring columns, where walking along the layering leads from one to the other and back
    "one layer further"  two faces that follow each other in one column (or two or three layers further, where the gap is that wide)

Where the prediction has grown two layers together, or has a hole, some rules are wrong and contradict the rest. The numbers
that break the fewest rules, each weighted by how clean its surroundings are, put the seam where the prediction is wrong and
nowhere else. This is phase unwrapping: a first guess along the surest rules (a spanning tree), then least absolute differences
by reweighted least squares, then whole numbers by graph cuts (Bioucas-Dias & Valadao 2007), which stop only when no set of
faces can be moved up a layer at a gain.
"""

from __future__ import annotations

import time

import numpy as np
from numba import njit, prange
from scipy import ndimage

from .slab import CELL, PLANE, Slab
from .surface import Lost

SIDE, DOWN = 1.0, 0.35  # the say of "the same layer" and of "one layer further"
WALK, NEAR, LOST = 4, 2.5, 10  # a walk: cells it may take, voxels a face may lie off its course, nodes without a face in a row


# -- the rules -------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _count(C):
    """(running number of every face, -1 where there is none; how many)"""
    out = np.full(C.shape, -1, np.int32)
    n = 0
    for i in range(C.shape[0]):
        for j in range(C.shape[1]):
            for k in range(C.shape[2]):
                if C[i, j, k] == 0:
                    break
                out[i, j, k] = n
                n += 1
    return out, n


@njit(cache=True)
def _walk(X, C, ty, tx, i, j, k, di, dj):
    """Follows face k of node (i, j) from node to node along (di, dj): (cells gone, which face it is there or -1, how far it
    strayed from its course per node). It ends at the first cell that shows the face again. Over nodes without it, it goes on
    along the layering."""
    x, stray, miss, m = float(X[i, j, k]), 0.0, 0, 0
    D, A, B = ty.shape
    for s in range(1, WALK * CELL + 1):
        a, b = i + s * di, j + s * dj
        if a < 0 or b < 0 or a >= X.shape[0] or b >= X.shape[1]:
            return 0, -1, 9.0
        p, u, v = min(max(int(x / PLANE + 0.5), 0), D - 1), min(a // CELL, A - 1), min(b // CELL, B - 1)
        want = x + ty[p, u, v] * di + tx[p, u, v] * dj
        best, at = NEAR, -1
        for q in range(C.shape[2]):
            if C[a, b, q] == 0:
                break
            d = abs(X[a, b, q] - want)
            if d < best:
                best, at = d, q
        if at >= 0:
            x = float(X[a, b, at])
            stray += best
            miss = 0
            m += 1
        else:
            x = want
            miss += 1
            if miss > LOST:
                return 0, -1, 9.0
        if s % CELL == 0 and at >= 0:
            return s // CELL, at, stray / m
    return 0, -1, 9.0


@njit(cache=True, parallel=True)
def _walks(X, C, ty, tx, H, W):
    """For every face of every cell the one it leads to on the right (0) and further down (1), if the way back leads to it again:
    (2, H, W, K) cells gone, face there, how far it strayed"""
    K = C.shape[2]
    far, to = np.zeros((2, H, W, K), np.int8), np.full((2, H, W, K), -1, np.int8)
    off = np.zeros((2, H, W, K), np.float32)
    for i in prange(H):
        for j in range(W):
            for k in range(K):
                if C[i * CELL, j * CELL, k] == 0:
                    break
                for d in range(2):
                    n, q, o = _walk(X, C, ty, tx, i * CELL, j * CELL, k, d, 1 - d)
                    if q < 0:
                        continue
                    n2, q2, o2 = _walk(X, C, ty, tx, (i + n * d) * CELL, (j + n * (1 - d)) * CELL, q, -d, d - 1)
                    if n2 == n and q2 == k:
                        far[d, i, j, k], to[d, i, j, k], off[d, i, j, k] = n, q, max(o, o2)
    return far, to, off


@njit(cache=True)
def _rules(X, C, count, usual, far, to, off, tidy):
    """(from, to, wanted difference, weight, 0 the same layer or 1 further down the column) of every rule"""
    H, W, K = C.shape
    most = 3 * H * W * K
    a, b, kind = np.empty(most, np.int32), np.empty(most, np.int32), np.empty(most, np.uint8)
    n, w = np.empty(most, np.float32), np.empty(most, np.float32)
    m = 0
    for i in range(H):
        for j in range(W):
            for k in range(K):
                if C[i, j, k] == 0:
                    break
                for d in range(2):
                    q = to[d, i, j, k]
                    if q < 0:
                        continue
                    g = far[d, i, j, k]
                    p, r = i + g * d, j + g * (1 - d)
                    say = SIDE / (1 + (off[d, i, j, k] / 0.8) ** 2) * (0.02 + (tidy[i, j] * tidy[p, r]) ** 2) / g**1.5
                    if C[i, j, k] != 1 or C[p, r, q] != 1:
                        say *= 0.4
                    a[m], b[m], n[m], w[m], kind[m] = count[i, j, k], count[p, r, q], 0, say, 0
                    m += 1
                if k + 1 < K and C[i, j, k + 1] != 0:
                    g = (X[i, j, k + 1] - X[i, j, k]) / usual[i, j]
                    say = DOWN * (1.0 if 0.6 < g < 1.5 else 0.3) * (0.02 + tidy[i, j] ** 4)
                    a[m], b[m], n[m], w[m], kind[m] = count[i, j, k], count[i, j, k + 1], max(1.0, np.round(g)), say, 1
                    m += 1
    return a[:m], b[:m], n[:m], w[:m], kind[:m]


def usual_gap(X: np.ndarray, C: np.ndarray, reach: int = 24) -> np.ndarray:
    """The usual distance of two layers around every cell, in voxels: the median of the gaps, as a hole doubles a few of them"""
    gap = np.where(C[..., 1:] > 0, X[..., 1:] - X[..., :-1], np.nan)
    H, W = X.shape[:2]
    s = reach

    def middle(i, j):
        g = gap[max(i - s, 0) : i + 2 * s, max(j - s, 0) : j + 2 * s]
        return np.nanmedian(g) if np.isfinite(g).sum() > 50 else np.nan

    a = np.array([[middle(i, j) for j in range(0, W, s)] for i in range(0, H, s)], np.float64)
    if not np.isfinite(a).any():
        raise Lost("hardly any layers are predicted here")
    a = np.where(np.isfinite(a), a, np.nanmedian(a))
    y, x = np.meshgrid(np.arange(H) / s - 0.5, np.arange(W) / s - 0.5, indexing="ij")
    return ndimage.map_coordinates(a, [y, x], order=1, mode="nearest").astype(np.float32)


def rules(X, C, slope_y, slope_x, count, log=print):
    """All rules between the faces of every CELL-th node of a slab, each found by walking from node to node: with a layer every
    16 voxels a jump over a whole cell would land on the neighbour where a fold is steep"""
    x, c = X[::CELL, ::CELL].astype(np.float32), C[::CELL, ::CELL]
    H, W, K = count.shape
    far, to, off = _walks(X.astype(np.float32), C, slope_y, slope_x, H, W)
    there = count >= 0
    # how tidy the surroundings of a cell are: the share of its faces' four sides that lead on cleanly
    clean, sides, ok = np.zeros((H, W, K), np.float32), np.zeros((H, W, K), np.float32), (far == 1) & (off < 1.0)
    for d in range(2):
        clean += ok[d]
        sides += there
        k = np.argwhere(ok[d])
        np.add.at(clean, (k[:, 0] + d, k[:, 1] + 1 - d, to[d][ok[d]].astype(int)), 1)
        beyond = (slice(d, None), slice(1 - d, None))
        sides[beyond] += there[beyond]
    box = lambda v: ndimage.uniform_filter(v.sum(-1).astype(np.float64), 5, mode="constant")
    tidy = (box(clean) / np.maximum(box(sides), 1e-3)).clip(0, 1).astype(np.float32)
    return _rules(x, c, count, usual_gap(x, c), far, to, off, tidy)


# -- a first guess ---------------------------------------------------------------------------------------------------
@njit(cache=True)
def _along(order, before, a, b, n, by):
    """Numbers along a tree: `order` visits every face after the one before it; `by` is the rule that joins the two"""
    u = np.zeros(len(before))
    for q in order:
        p = before[q]
        if p >= 0:
            e = by[q]
            u[q] = u[p] + (n[e] if a[e] == p else -n[e])
    return u


def first_guess(N: int, a, b, n, w) -> np.ndarray:
    """The numbers along the tree of the surest rules"""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import (
        breadth_first_order,
        connected_components,
        minimum_spanning_tree,
    )

    graph = coo_matrix((1.5 - w / w.max(), (a, b)), (N, N)).tocsr()
    tree = minimum_spanning_tree(graph).tocoo()
    key = lambda p, q: np.minimum(p, q).astype(np.int64) * N + np.maximum(p, q)
    k = key(a, b)
    o = np.argsort(k)
    tree_key = key(tree.row, tree.col)
    rule = o[np.searchsorted(k[o], tree_key)]
    _, part_of = connected_components(graph, directed=False)
    u, both = np.zeros(N), coo_matrix((np.ones(len(rule)), (tree.row, tree.col)), (N, N)).tocsr()
    by, by_key = np.full(N, -1, np.int64), np.argsort(tree_key)
    sorted_key = tree_key[by_key]
    for part in np.bincount(part_of).argsort()[::-1][:20]:  # the rest are specks
        root = int(np.flatnonzero(part_of == part)[0])
        order, before = breadth_first_order(both, root, directed=False)
        q = order[1:]
        by[q] = rule[by_key[np.searchsorted(sorted_key, key(q, before[q]))]]
        u += np.where(part_of == part, _along(order, before, a, b, n, by), 0)
    return u


# -- least absolute differences ----------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _times(start, other, weight, diag, p, q):
    s = 0.0
    for m in prange(len(p)):
        v = diag[m] * p[m]
        for e in range(start[m], start[m + 1]):
            v -= weight[e] * p[other[e]]
        q[m] = v
        s += v * p[m]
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
    for m in prange(len(p)):
        p[m] = z[m] + share * p[m]


def relaxed(N, a, b, n, w, u, times: int = 5, most: int = 400, soft: float = 0.05) -> np.ndarray:
    """Numbers, not yet whole, that make the sum of w |u[b] - u[a] - n| small: least squares (conjugate gradients) again and
    again, each time with the weights w / |what was left over last time|"""
    ends = np.concatenate([a, b])
    o = np.argsort(ends, kind="stable")
    start = np.concatenate([[0], np.cumsum(np.bincount(ends, minlength=N))])
    other = np.concatenate([b, a])[o]
    which = np.concatenate([np.arange(len(a)), np.arange(len(a))])[o]
    for _ in range(times):
        e = u[b] - u[a] - n
        v = w / np.maximum(np.abs(e), soft)
        weight = v[which].astype(np.float64)
        d = np.add.reduceat(np.append(weight, 0), np.minimum(start[:-1], len(weight))) * (np.diff(start) > 0)
        d = np.maximum(d, 1e-9)
        r = np.zeros(N)
        np.add.at(r, a, v * e)
        np.add.at(r, b, -v * e)  # what pulls at every number
        x, z, q = np.zeros(N), r / d, np.zeros(N)
        p = z.copy()
        rz = float((r * z).sum())
        first = rz
        for _ in range(most):
            pq = _times(start, other, weight, d, p, q)
            if not pq > 0 or rz < 1e-8 * first:
                break
            new = _step(rz / pq, d, p, q, x, r, z)
            _turn(new / rz, z, p)
            rz = new
        u = u + x
        if np.abs(x).max() < 0.02:
            break
    return u


# -- whole numbers -----------------------------------------------------------------------------------------------------
def _cut(N: int, up: np.ndarray, a, b, cap) -> np.ndarray:
    """The set of faces (1 = in it) with the least sum of up[i] over the set and cap over the links a -> b that leave it"""
    try:
        import maxflow  # PyMaxflow (Boykov & Kolmogorov), many times faster than scipy
    except ImportError:
        maxflow = None
    if maxflow:
        g = maxflow.Graph[float](N, len(a))
        at = g.add_grid_nodes(N)
        g.add_grid_tedges(at, np.maximum(up, 0), np.maximum(-up, 0))
        g.add_edges(a.astype(np.int64), b.astype(np.int64), cap.astype(np.float64), np.zeros(len(a)))
        g.maxflow()
        return g.get_grid_segments(at).astype(np.int8)
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import breadth_first_order, maximum_flow

    every = np.arange(N)
    v = np.concatenate([np.maximum(up, 0), np.maximum(-up, 0), cap])
    ends = np.concatenate([np.full(N, N), every, a]), np.concatenate([every, np.full(N, N + 1), b])
    g = coo_matrix((np.round(v * 1000).astype(np.int32), ends), (N + 2, N + 2)).tocsr()
    g.eliminate_zeros()
    left = g - maximum_flow(g, N, N + 1).flow
    left.data = np.maximum(left.data, 0)
    left.eliminate_zeros()
    out = np.ones(N + 2, np.int8)
    out[breadth_first_order(left, N, return_predecessors=False)] = 0
    return out[:N]


def whole(N: int, a, b, n, w, u, most: int = 40) -> np.ndarray:
    """From nearly good numbers to the whole numbers that break the rules least. First rounded at the best level. Then the set of
    faces that should all go up by one is found exactly, as a cut of a flow network, again and again until there is none."""
    broken = lambda d: w * np.abs(d - n)
    cost = lambda v: float(broken(v[b] - v[a]).sum())
    levels = np.arange(0, 1, 0.1)
    u = np.floor(u + levels[int(np.argmin([cost(np.floor(u + q)) for q in levels]))])
    now = cost(u)
    for _ in range(most):
        d = u[b] - u[a]
        here = broken(d)
        e = broken(d - 1) - here
        bend = broken(d + 1) - here + e
        on = bend > 1e-9
        new = u + _cut(N, np.bincount(a, e, N) - np.bincount(b, e, N), a[on], b[on], bend[on])
        c = cost(new)
        if c >= now:
            break
        gain, u, now = now - c, new, c
        if gain < 1e-3 * now:  # further cuts move next to nothing
            break
    return u


def number(s: Slab, log=print) -> tuple[np.ndarray, np.ndarray]:
    """(the layer's number of every predicted face at every CELL-th node of a slab (H, W, RUNS), NaN where there is none; the
    weighted share of broken rules at each). The numbers grow with the depth; where they begin is arbitrary."""
    t = time.time()
    C = s.C[::CELL, ::CELL]
    count, N = _count(C)
    a, b, n, w, kind = rules(s.X, s.C, s.slope_y, s.slope_x, count, log)
    u = whole(N, a, b, n, w, relaxed(N, a, b, n, w, first_guess(N, a, b, n, w)))
    off = np.abs(u[b] - u[a] - np.where(kind == 1, np.maximum(np.round(n), 1), n)) > 0.5
    U, B = np.full(C.shape, np.nan, np.float32), np.full(C.shape, np.nan, np.float32)
    U[count >= 0] = u
    bad = np.bincount(a, off * w, N) + np.bincount(b, off * w, N)
    B[count >= 0] = bad / np.maximum(np.bincount(a, w, N) + np.bincount(b, w, N), 1e-6)
    log(
        f"  {N} faces numbered, {int(np.nanmax(U) - np.nanmin(U)) + 1} layers; broken: {off[kind == 0].mean():.2%} of the rules along "
        f"the layers, {off[kind == 1].mean():.2%} down the columns ({time.time() - t:.0f} s)"
    )
    return U, B
