"""A slab of the scroll, cut along a guide surface and straightened, with everything that may be a papyrus face in it.

In the slab the layers lie nearly flat, one above the other. Rows and columns are nodes NODE voxels apart on the guide; the
depth runs from the side of the scroll's centre (where the writing is) into the papyrus, one voxel a step, and the guide itself
lies at depth `half`.

    X, C          depths and kinds (0 none, 1 clean, 2 too thick to be one face) of the predicted faces, (H, W, RUNS)
    slope_y, _x   how much deeper the layering goes per node, along rows and columns, on a coarser grid (D / PLANE, H / CELL, W / CELL)
    clear         how clearly the CT shows a layering there

Straightening a slab along a guide and reading the slope of the layering from the CT follow the "pile" follower of the PHerc. 0358
First Letters entry by The Greek Library Team (see THIRD_PARTY.md), written anew here.
"""

from __future__ import annotations

import time

import numpy as np
from numba import njit
from scipy import ndimage

from . import kernels, surface
from .volumes import BLOCK, Volume

NODE = 2  # voxels between the nodes of a slab
CELL = 4  # nodes along a cell of the coarser grid that slopes and numbers live on
PLANE = 2  # voxels of depth between the planes of the slopes
GUIDE = 16  # voxels between the nodes of a guide
STEPS, RUNS = 24, 10  # most steps from air to papyrus, and most predicted faces, kept in one column


@njit(cache=True)
def _mark(p, n, lo, need, reach):
    """Flags every block of 64^3 voxels that a sampling within `reach` voxels of these nodes can touch"""
    steps = int(np.ceil(reach / 16))
    for r in range(p.shape[1]):
        for c in range(p.shape[2]):
            if np.isnan(p[0, r, c]) or (n[0, r, c] == 0 and n[1, r, c] == 0 and n[2, r, c] == 0):
                continue
            for o in range(-steps, steps + 1):
                a, b = np.empty(3, np.int64), np.empty(3, np.int64)
                for k in range(3):
                    v = p[k, r, c] + o * reach / steps * n[k, r, c] - lo[k]
                    a[k] = max(0, int(np.floor((v - 9) / BLOCK)))
                    b[k] = min(need.shape[k] - 1, int(np.floor((v + 9) / BLOCK)))
                for i in range(a[0], b[0] + 1):
                    for j in range(a[1], b[1] + 1):
                        for k in range(a[2], b[2] + 1):
                            need[i, j, k] = True


def along(volume: Volume, p: np.ndarray, n: np.ndarray, ok: np.ndarray, fine: int, offsets) -> np.ndarray:
    """uint8 (H, W, len(offsets)): the volume along the normals n of a surface p, `fine` samples along every side of its quads"""
    reach = int(np.abs(offsets).max()) + 14
    m = ~np.isnan(p[0]) & (np.abs(n).sum(0) > 0)
    q, w = p[:, m], np.abs(n[:, m]) * reach + 12
    lo = np.floor((q - w).min(1) / BLOCK).astype(int) * BLOCK
    hi = (np.floor((q + w).max(1) / BLOCK).astype(int) + 1) * BLOCK
    need = np.zeros((hi - lo) // BLOCK, bool)
    _mark(np.ascontiguousarray(p), np.ascontiguousarray(n), lo.astype(np.float64), need, float(reach))
    table, data = volume.sparse(lo, need)
    return kernels.sample(table, data, lo, p, n, ok, fine, offsets)


def otsu(counts: np.ndarray) -> tuple[float, float]:
    """(the grey level that parts air from papyrus best, how much brighter papyrus is) from a histogram; 0 is outside the scan"""
    h = counts.copy()
    h[0] = 0
    n, s = np.cumsum(h), np.cumsum(h * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        a, b = s / n, (s[-1] - s) / (n[-1] - n)
        v = np.nan_to_num(n * (n[-1] - n) * (a - b) ** 2)
    t = int(v.argmax())
    return t + 0.5, float(b[t] - a[t])


@njit(cache=True)
def _between(X, C, Y, D, most=8.0):
    """How much deeper than a clean predicted face the CT's step from air to papyrus lies, wherever exactly one is near"""
    H, W, K = X.shape
    out = np.empty(H * W * K // 4, np.float32)
    n = 0
    for i in range(0, H, 2):
        for j in range(0, W, 2):
            for k in range(K):
                if C[i, j, k] == 0:
                    break
                if C[i, j, k] != 1:
                    continue
                m, v = 0, 0.0
                for q in range(Y.shape[2]):
                    if D[i, j, q] == 0:
                        break
                    if D[i, j, q] == 1 and abs(Y[i, j, q] - X[i, j, k]) <= most:
                        m += 1
                        v = Y[i, j, q] - X[i, j, k]
                if m == 1:
                    out[n] = v
                    n += 1
    return out[:n]


class Slab:
    def __init__(self, ct: Volume, faces: Volume, guide: np.ndarray, quads: np.ndarray, half: int, voxel_um: float, log=print):
        """guide: (3, h, w), nodes GUIDE voxels apart, its normals towards the scroll's centre; quads: which of its quads count"""
        t = time.time()
        self.half, self.voxel_um, self.fine = half, voxel_um, GUIDE // NODE
        self.n = surface.normals(np.ascontiguousarray(guide), np.ascontiguousarray(quads)).astype(np.float32)
        self.p = np.where(np.abs(self.n).sum(0) > 0, guide, np.nan).astype(np.float32)
        self.ok = quads
        offsets = np.arange(half, -half - 1, -1, dtype=np.float32)
        slab = along(ct, self.p, self.n, quads, self.fine, offsets)
        self.valid = slab[..., half] > 0
        level, contrast = otsu(np.bincount(slab.ravel(), minlength=256).astype(np.float64))
        steps, kinds, self.slope_y, self.slope_x, self.clear = kernels.layering(slab, level, contrast, NODE, CELL, PLANE, STEPS)
        del slab
        X, C, thick = kernels.predicted(along(faces, self.p, self.n, quads, self.fine, offsets), RUNS)
        C[~self.valid] = 0
        lead = _between(X, C, steps, kinds)  # the prediction marks the face a little too high or too low, all over alike
        self.lead = float(np.median(lead)) if len(lead) > 500 else 0.0
        self.X, self.C = X + np.float32(self.lead), C
        nodes = max(self.valid.sum(), 1)
        log(
            f"  slab {' x '.join(map(str, slab_shape(self)))}: {(C > 0).sum() / nodes:.1f} predicted faces a column, {thick:.1f} voxels thick; "
            f"{(C[..., 0] == 0)[self.valid].mean():.0%} of the columns without any; the papyrus begins {self.lead:+.1f} voxels from them ({time.time() - t:.0f} s)"
        )

    def frame(self) -> tuple[np.ndarray, np.ndarray]:
        """Position and unit normal of the guide at every node of the slab"""
        P, N = surface.refined(self.p, self.ok, self.fine), surface.refined(self.n, self.ok, self.fine)
        return P, N / np.maximum(np.linalg.norm(N, axis=0), 1e-6)

    def surface(self, h: np.ndarray) -> np.ndarray:
        """(3, H, W) positions in the scroll of the depths h (H, W)"""
        P, N = self.frame()
        return (P + (self.half - h) * N).astype(np.float32)

    def depths(self, points: np.ndarray, near: float = 3.0) -> np.ndarray:
        """The depth at which a cloud of points (n, 3) passes every node, where it does so within `near` voxels; NaN elsewhere"""
        from scipy.spatial import cKDTree

        P, N = self.frame()
        out = np.full(self.valid.shape, np.nan, np.float32)
        tree = cKDTree(points)
        todo = self.valid & ~np.isnan(P[0])
        k = np.full(todo.sum(), float(self.half))
        p, n = P[:, todo].T.astype(np.float64), N[:, todo].T.astype(np.float64)
        side = np.full(len(k), np.inf)
        for _ in range(4):  # to the point on this node's normal that the cloud passes through
            d, i = tree.query(p + (self.half - k)[:, None] * n, distance_upper_bound=2.0 * self.half, workers=-1)
            hit = np.isfinite(d)
            r = points[np.where(hit, i, 0)] - p
            up = (r * n).sum(1)
            side = np.where(hit, np.linalg.norm(r - up[:, None] * n, axis=1), np.inf)
            k = np.where(hit, self.half - up, k)
        out[todo] = np.where((side <= near) & (np.abs(k - self.half) < self.half), k, np.nan)
        return out


def slab_shape(s: Slab) -> tuple[int, int, int]:
    return (*s.valid.shape, 2 * s.half + 1)


# -- the guide -------------------------------------------------------------------------------------------------------
def _plate(X: np.ndarray, w: np.ndarray, where: np.ndarray, stiff: float = 1.0, calm: float = 0.25) -> np.ndarray:
    """The surface over the nodes `where` that bends least and keeps to the nodes X (3, H, W) with the weights w. Away from them
    it swings back to the broad course (planes over ten nodes), the sooner the larger `calm`: a fold does not go on for ever."""
    from scipy import sparse
    from scipy.sparse.linalg import splu

    H, W = where.shape
    N = int(where.sum())
    number = np.full((H, W), -1)
    number[where] = np.arange(N)

    def rule(parts, c):
        my, mx = max(p[0] for p in parts), max(p[1] for p in parts)
        at = [number[y : H - my + y, x : W - mx + x].ravel() for y, x, _ in parts]
        ok = np.all([v >= 0 for v in at], 0)
        k = int(ok.sum())
        values = np.concatenate([np.full(k, c * v) for *_, v in parts])
        rows, columns = np.tile(np.arange(k), len(parts)), np.concatenate([v[ok] for v in at])
        return sparse.csr_matrix((values, (rows, columns)), (k, N))

    D = sparse.vstack(
        [
            rule(((0, 0, 1), (0, 1, -2), (0, 2, 1)), 1),
            rule(((0, 0, 1), (1, 0, -2), (2, 0, 1)), 1),
            rule(((0, 0, 1), (0, 1, -1), (1, 0, -1), (1, 1, 1)), 2**0.5),
            rule(((0, 0, -1), (0, 1, 1)), calm),
            rule(((0, 0, -1), (1, 0, 1)), calm),
        ]
    )
    v = w[where] + 1e-9
    lu = splu((stiff * (D.T @ D) + sparse.diags(v)).tocsc())
    out = np.full(X.shape, np.nan)
    mid = np.array([v[w > 0].mean() for v in X])
    A = np.where(w > 0, np.nan_to_num(X) - mid[:, None, None], 0)
    G = surface.planes(A, w.astype(np.float64), 10.0)
    for k in range(3):
        out[k][where] = lu.solve(v * np.where(w[where] > 0, A[k][where] - G[k][where], 0)) + G[k][where] + mid[k]
    return out


def guide_through(X: np.ndarray, on: np.ndarray, across: int, beyond: int, slack: float = 5.0) -> tuple[np.ndarray, np.ndarray]:
    """(guide, its quads that count) through the nodes `on` of a surface X (3, h, w), GUIDE voxels apart, like a stiff plate. It
    follows their folds, closes holes up to 2 x `across` nodes wide and reaches `beyond` nodes past the rim. Nodes that lie more
    than `slack` voxels off the course of their surroundings lose their say."""
    r = across + 1
    disc = np.hypot(*np.ogrid[-across:r, -across:r]) <= across
    pad = np.pad(on, 2 * across)
    closed = ndimage.binary_erosion(ndimage.binary_dilation(pad, disc), disc)[2 * across : -2 * across, 2 * across : -2 * across]
    where = closed | (ndimage.distance_transform_edt(~on) <= beyond)
    w = on.astype(np.float64)
    for last in (False, False, True):
        S = _plate(X, w, where)
        if not last:
            off = ((np.nan_to_num(X) - np.nan_to_num(S)) * surface.full_normals(np.where(where, S, 0))).sum(0)
            w = on / (1 + (off / slack) ** 2)
    S = np.ascontiguousarray(S.astype(np.float32))
    return S, surface.good_quads(S, float(GUIDE), 2.0)
