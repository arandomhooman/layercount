"""The inner loops that cut a slab out of a scan and find the papyrus faces in it (numba, no graphics card).

Arrays of a slab are ordered rows, columns, depth, so that one column through the layers is one run of memory.
"""

from __future__ import annotations

import numpy as np
from numba import njit, prange


# -- sampling -------------------------------------------------------------------------------------------------------
@njit(cache=True, nogil=True, inline="always")
def _at(data, table, z, y, x):
    return np.float32(data[table[z >> 6, y >> 6, x >> 6], z & 63, y & 63, x & 63])


@njit(cache=True, parallel=True)
def _sample(data, table, p, n, ok, f, off):
    R, C, K = ok.shape[0], ok.shape[1], len(off)
    Z, Y, X = 64 * table.shape[0], 64 * table.shape[1], 64 * table.shape[2]
    out, one = np.zeros((R * f, C * f, K), np.uint8), np.float32(1)
    for y in prange(R * f):
        r = y // f
        v = np.float32((y % f + 0.5) / f)
        q, m = np.empty(3, np.float32), np.empty(3, np.float32)
        for x in range(C * f):
            c = x // f
            if not ok[r, c]:
                continue
            u = np.float32((x % f + 0.5) / f)
            w0, w1, w2, w3 = (one - v) * (one - u), (one - v) * u, v * (one - u), v * u
            s = np.float32(0)
            for k in range(3):
                q[k] = w0 * p[k, r, c] + w1 * p[k, r, c + 1] + w2 * p[k, r + 1, c] + w3 * p[k, r + 1, c + 1]
                m[k] = w0 * n[k, r, c] + w1 * n[k, r, c + 1] + w2 * n[k, r + 1, c] + w3 * n[k, r + 1, c + 1]
                s += m[k] * m[k]
            s = np.sqrt(s)
            if not s > 1e-6:
                continue
            for k in range(3):
                m[k] /= s
            for k in range(K):
                z_, y_, x_ = q[0] + off[k] * m[0], q[1] + off[k] * m[1], q[2] + off[k] * m[2]
                iz, iy, ix = int(np.floor(z_)), int(np.floor(y_)), int(np.floor(x_))
                if iz < 0 or iy < 0 or ix < 0 or iz + 1 >= Z or iy + 1 >= Y or ix + 1 >= X:
                    continue
                tz, ty, tx = np.float32(z_ - iz), np.float32(y_ - iy), np.float32(x_ - ix)
                a = _at(data, table, iz, iy, ix) * (one - tx) + _at(data, table, iz, iy, ix + 1) * tx
                b = _at(data, table, iz, iy + 1, ix) * (one - tx) + _at(data, table, iz, iy + 1, ix + 1) * tx
                d = _at(data, table, iz + 1, iy, ix) * (one - tx) + _at(data, table, iz + 1, iy, ix + 1) * tx
                e = _at(data, table, iz + 1, iy + 1, ix) * (one - tx) + _at(data, table, iz + 1, iy + 1, ix + 1) * tx
                out[y, x, k] = np.uint8((a * (one - ty) + b * ty) * (one - tz) + (d * (one - ty) + e * ty) * tz + np.float32(0.5))
    return out


def sample(table, data, corner, p, n, ok, fine: int, offsets) -> np.ndarray:
    """uint8 (H, W, len(offsets)): a scan along the normals n of a surface p (3, R, C), `fine` samples along every side of its
    quads. table, data: Volume.sparse of a box that begins at `corner`. 0 where there is no surface or no scan."""
    p = np.nan_to_num(p.astype(np.float64) - np.asarray(corner, np.float64)[:, None, None], nan=0.0)
    solid = np.ascontiguousarray
    return _sample(
        data, table, solid(p, np.float32), solid(n, np.float32), solid(ok, np.uint8), fine, np.asarray(offsets, np.float32)
    )


# -- smoothing, exactly as scipy.ndimage.gaussian_filter does it (edges mirrored) -------------------------------------
def bell(sigma: float, truncate: float = 4.0) -> np.ndarray:
    r = int(truncate * sigma + 0.5)
    w = np.exp(-0.5 * np.arange(-r, r + 1) ** 2 / sigma**2)
    return (w / w.sum()).astype(np.float32)


@njit(cache=True, inline="always")
def _mirror(i, n):
    while i < 0 or i >= n:
        i = -i - 1 if i < 0 else 2 * n - i - 1
    return i


@njit(cache=True, parallel=True, fastmath=True)
def _rows(a, w, first, count, every):
    """Smoothed along the rows, `count` of them from `first` on, only every so many"""
    r = len(w) // 2
    out = np.zeros((count, a.shape[1], a.shape[2]), np.float32)
    for i in prange(count):
        for j in range(a.shape[1]):
            for q in range(-r, r + 1):
                s, v = _mirror(first + i * every + q, a.shape[0]), w[q + r]
                for d in range(a.shape[2]):
                    out[i, j, d] += v * a[s, j, d]
    return out


@njit(cache=True, parallel=True, fastmath=True)
def _cols(a, w, every):
    r = len(w) // 2
    B = (a.shape[1] + every - 1) // every
    out = np.zeros((a.shape[0], B, a.shape[2]), np.float32)
    for i in prange(a.shape[0]):
        for j in range(B):
            for q in range(-r, r + 1):
                s, v = _mirror(j * every + q, a.shape[1]), w[q + r]
                for d in range(a.shape[2]):
                    out[i, j, d] += v * a[i, s, d]
    return out


@njit(cache=True, parallel=True, fastmath=True)
def _deep(a, w, every):
    r = len(w) // 2
    D = a.shape[2]
    K = (D + every - 1) // every
    out = np.zeros((a.shape[0], a.shape[1], K), np.float32)
    for i in prange(a.shape[0]):
        pad = np.empty(D + 2 * r, np.float32)
        for j in range(a.shape[1]):
            for d in range(D):
                pad[d + r] = a[i, j, d]
            for q in range(1, r + 1):
                pad[r - q] = a[i, j, _mirror(-q, D)]
                pad[D + r + q - 1] = a[i, j, _mirror(D + q - 1, D)]
            for k in range(K):
                s = np.float32(0)
                for q in range(2 * r + 1):
                    s += w[q] * pad[k * every + q]
                out[i, j, k] = s
    return out


@njit(cache=True, parallel=True, fastmath=True)
def _slope(a, axis, by):
    """np.gradient along an axis, divided by `by`"""
    A, B, D = a.shape
    out = np.empty(a.shape, np.float32)
    half, one = np.float32(0.5 / by), np.float32(1.0 / by)
    for i in prange(A):
        for j in range(B):
            if axis == 2:
                out[i, j, 0] = (a[i, j, 1] - a[i, j, 0]) * one
                out[i, j, D - 1] = (a[i, j, D - 1] - a[i, j, D - 2]) * one
                for d in range(1, D - 1):
                    out[i, j, d] = (a[i, j, d + 1] - a[i, j, d - 1]) * half
            else:
                n = A if axis == 0 else B
                at = np.int64(i) if axis == 0 else np.int64(j)
                lo, hi = np.int64(max(at - 1, 0)), np.int64(min(at + 1, n - 1))
                f = half if hi - lo == 2 else one
                if axis == 0:
                    for d in range(D):
                        out[i, j, d] = (a[hi, j, d] - a[lo, j, d]) * f
                else:
                    for d in range(D):
                        out[i, j, d] = (a[i, hi, d] - a[i, lo, d]) * f
    return out


# -- the steps from air to papyrus in the CT, and how the layers run ---------------------------------------------------
@njit(cache=True, parallel=True)
def _steps(g, first, rows, T, A, deep, low, K):
    """Depths of the steps from air to papyrus in every column: 1 = after open air, 2 = at a joint, a mere dent between two
    layers that touch. T: grey value between air and papyrus; A: what counts as air."""
    W, D = g.shape[1:]
    X, C = np.zeros((rows, W, K), np.float32), np.zeros((rows, W, K), np.uint8)
    for i in prange(rows):
        x, t = np.empty(K + 8, np.float32), np.empty(K + 8, np.uint8)
        for j in range(W):
            v = g[first + i, j]
            m = 0
            if v[D // 2] <= 0:
                continue
            for k in range(3, D):
                if m >= K:
                    break
                if v[k - 1] < T and v[k] >= T and v[k - 2] < A and v[k - 3] < A:
                    x[m] = k - 1 + min(1.0, (T - v[k - 1]) / max(v[k] - v[k - 1], 1e-3))
                    t[m] = 1
                    m += 1
            opened = m
            for k in range(4, D - 5):
                if m >= K:
                    break
                o = v[k]
                pos = -1.0
                if not (o < v[k - 1] and o <= v[k + 1] and o > low):
                    continue
                l = max(0.0, v[k - 1], v[k - 2], v[k - 3], v[k - 4])
                r = max(0.0, v[k + 1], v[k + 2], v[k + 3], v[k + 4])
                if min(l, r) - o < deep:
                    continue
                level = min(0.5 * (o + r), max(T, o + 1))
                for q in range(1, 5):
                    if v[k + q] >= level and v[k + q - 1] < level:
                        pos = k + q - 1 + (level - v[k + q - 1]) / max(v[k + q] - v[k + q - 1], 1e-3)
                        break
                if pos < 0:
                    continue
                twice = False
                for q in range(opened):
                    twice |= abs(x[q] - pos) < 1.5
                if not twice:
                    x[m] = pos
                    t[m] = 2
                    m += 1
            for a in range(1, m):  # in the order of their depth
                b, c = x[a], t[a]
                q = a - 1
                while q >= 0 and x[q] > b:
                    x[q + 1] = x[q]
                    t[q + 1] = t[q]
                    q -= 1
                x[q + 1] = b
                t[q + 1] = c
            for k in range(m):
                X[i, j, k] = x[k]
                C[i, j, k] = t[k]
    return X, C


@njit(cache=True, parallel=True)
def _main_direction(J, times):
    """(main direction, how clear it is) at every cell of (6, A, B, K) averaged products of the gradient (depth, rows,
    columns), by power iteration from the depth axis"""
    A, B, K = J.shape[1:]
    V, top, half = np.zeros((3, A, B, K), np.float32), np.zeros((A, B, K), np.float32), np.float32(0.5)
    for i in prange(A):
        for j in range(B):
            for k in range(K):
                kk, ky, kx, yy, yx, xx = J[0, i, j, k], J[1, i, j, k], J[2, i, j, k], J[3, i, j, k], J[4, i, j, k], J[5, i, j, k]
                a, b, c = np.float32(1), np.float32(0), np.float32(0)
                for _ in range(times):
                    p, q, r = kk * a + ky * b + kx * c, ky * a + yy * b + yx * c, kx * a + yx * b + xx * c
                    s = np.sqrt(p * p + q * q + r * r) + np.float32(1e-12)
                    a, b, c = p / s, q / s, r / s
                V[0, i, j, k], V[1, i, j, k], V[2, i, j, k] = a, b, c
                t = kk * a * a + yy * b * b + xx * c * c + 2 * (ky * a * b + kx * a * c + yx * b * c)
                top[i, j, k] = max(t - half * (kk + yy + xx - t), np.float32(0))
    return V, top


def layering(
    slab: np.ndarray, level: float, contrast: float, node: int, cell: int, plane: int, most: int, rows: int = 192, lap: int = 16
):
    """What the CT itself says, from a slab (H, W, D) uint8: (steps from air to papyrus (H, W, most), their kinds, slopes of
    the layering along rows and columns in voxels per node, how clear the layering is), the last three (depth / plane,
    H / cell, W / cell). Worked through in strips of `rows` rows to save memory."""
    H, W, D = slab.shape
    f = np.float32
    X, C = np.zeros((H, W, most), f), np.zeros((H, W, most), np.uint8)
    J = np.zeros((6, (H + cell - 1) // cell, (W + cell - 1) // cell, (D + plane - 1) // plane), f)
    s08, s1, s4 = bell(0.8), bell(1.0), bell(4.0, 3.0)
    for a in range(0, H, rows):
        b = min(a + rows, H)
        a0, b0 = max(a - lap, 0), min(b + lap, H)
        g = _cols(_rows(slab[a0:b0].astype(f), s08, 0, b0 - a0, 1), s08, 1)
        X[a:b], C[a:b] = _steps(
            g, a - a0, b - a, f(level), f(level - 0.12 * contrast), f(0.09 * contrast), f(level - 0.6 * contrast), most
        )
        g = _deep(g, s1, 1)
        d = [_slope(g, 2, 1.0), _slope(g, 0, float(node)), _slope(g, 1, float(node))]
        del g
        for q, (i, j) in enumerate(((0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2))):
            v = _cols(_deep(d[i] * d[j], s4, plane), s4, cell)
            J[q, a // cell : (b + cell - 1) // cell] = _rows(v, s4, a - a0, (b - a + cell - 1) // cell, cell)
    V, clear = _main_direction(J, 24)
    down = np.where(np.abs(V[0]) > 0.2, V[0], np.where(V[0] < 0, f(-0.2), f(0.2)))
    front = lambda v: np.ascontiguousarray(np.moveaxis(v, -1, 0).astype(f))
    return X, C, front(-V[1] / down * node), front(-V[2] / down * node), front(clear) / contrast**2


# -- the predicted faces ---------------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _runs(g, first, rows, T, K):
    """Every run of values above T down a column: its middle, 1 if it is as thin as one face (2 if thicker), its thickness"""
    W, D = g.shape[1:]
    X, C, Q = np.zeros((rows, W, K), np.float32), np.zeros((rows, W, K), np.uint8), np.zeros((rows, W, K), np.float32)
    for i in prange(rows):
        for j in range(W):
            v = g[first + i, j]
            u = v[0]
            start = -1.0
            m = 0
            inside = u >= T
            for k in range(1, D):
                if m >= K:
                    break
                w = v[k]
                if not inside and w >= T:
                    start = k - (w - T) / max(w - u, 1e-3)
                    inside = True
                elif inside and w < T:
                    to = k - 1 + (u - T) / max(u - w, 1e-3)
                    q = to - start
                    if start >= 0 and q >= 1:
                        X[i, j, m] = 0.5 * (start + to)
                        C[i, j, m] = 1 if q <= 8 else 2
                        Q[i, j, m] = q
                        m += 1
                    inside = False
                u = w
    return X, C, Q


def predicted(slab: np.ndarray, most: int, rows: int = 192, lap: int = 8):
    """(middles, kinds, how thick they usually are) of the predicted faces in every column of a slab of the prediction"""
    H, W, D = slab.shape
    top = float(slab.max())
    X, C = np.zeros((H, W, most), np.float32), np.zeros((H, W, most), np.uint8)
    thick, w = np.zeros(64), bell(1.0)
    for a in range(0, H, rows):
        b = min(a + rows, H)
        a0, b0 = max(a - lap, 0), min(b + lap, H)
        g = _cols(_rows(slab[a0:b0].astype(np.float32), w, 0, b0 - a0, 1), w, 1)
        X[a:b], C[a:b], q = _runs(g, a - a0, b - a, np.float32(top / 2), most)
        q = q[C[a:b] > 0]
        thick += np.bincount((np.clip(q, 0, 31.5) * 2).astype(int), minlength=64)
    return X, C, float(np.searchsorted(np.cumsum(thick) / max(thick.sum(), 1), 0.5) / 2)
