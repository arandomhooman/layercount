"""Lays a surface flat with as little stretching as possible (as-rigid-as-possible maps: Sorkine & Alexa 2007, Liu et al. 2008)."""

from __future__ import annotations

import numpy as np
from numba import njit
from scipy import ndimage, sparse
from scipy.sparse.linalg import splu

from .surface import Lost, good_quads

STEP = 4.0  # voxels between the nodes of a flat surface, and of the grids it is made from
COARSE = 4  # solved on every fourth node, which is enough and takes a second


@njit(cache=True)
def _rest(P, T):
    """For every triangle the gradient operator (2 x 3) in its own plane, and its area (0 if it is degenerate)"""
    G, A = np.zeros((len(T), 2, 3)), np.zeros(len(T))
    for t in range(len(T)):
        e, d = P[T[t, 1]] - P[T[t, 0]], P[T[t, 2]] - P[T[t, 0]]
        l = np.sqrt((e * e).sum())
        if not l > 1e-6:
            continue
        a = (d * e).sum() / l
        b = np.sqrt(max((d * d).sum() - a * a, 0.0))
        if not b > 1e-3 * l:
            continue
        G[t] = np.array([[-1 / l, 1 / l, 0.0], [(a / l - 1) / b, -a / (l * b), 1 / b]])
        A[t] = l * b / 2
    return G, A


@njit(cache=True)
def _turned(U, T, G, W, n):
    """The local step: the rotation nearest to every triangle's map. (right-hand side of the global step, energy)"""
    b, energy = np.zeros((n, 2)), 0.0
    for t in range(len(T)):
        if W[t] == 0:
            continue
        J = np.zeros((2, 2))
        for i in range(3):
            for d in range(2):
                for k in range(2):
                    J[d, k] += U[T[t, i], d] * G[t, k, i]
        c, s = J[0, 0] + J[1, 1], J[1, 0] - J[0, 1]
        r = np.sqrt(c * c + s * s)
        c, s = (c / r, s / r) if r > 1e-12 else (1.0, 0.0)
        R = np.array([[c, -s], [s, c]])
        energy += W[t] * ((J - R) ** 2).sum()
        for i in range(3):
            for d in range(2):
                b[T[t, i], d] += W[t] * (R[d, 0] * G[t, 0, i] + R[d, 1] * G[t, 1, i])
    return b, energy


def rigid_map(P: np.ndarray, T: np.ndarray, U: np.ndarray, most: int = 60, tol: float = 0.05, memory: int = 8) -> np.ndarray:
    """Places (n, 2) in the plane for the positions P (n, 3) of the triangles T that keep every triangle as nearly rigid as
    possible, from the start U. Local and global steps in turn, sped up by mixing the last few (Anderson), which is dropped
    whenever it would raise the energy. Stops when a plain step moves no node by more than tol voxels."""
    G, w = _rest(P, T)
    n = len(P)
    K = np.einsum("t,tki,tkj->tij", w, G, G)
    L = sparse.coo_matrix((K.ravel(), (np.repeat(T, 3, 1).ravel(), np.tile(T, (1, 3)).ravel())), (n, n)).tocsc()
    eps = 1e-9 * L.diagonal().mean()  # a very weak tie to the last state fixes the free shift
    lu = splu(
        L + eps * sparse.identity(n, format="csc"),
        permc_spec="MMD_AT_PLUS_A",
        diag_pivot_thresh=0.0,
        options={"SymmetricMode": True},
    )
    U = U.astype(np.float64)
    b, energy = _turned(U, T, G, w, n)
    V0 = F0 = None
    dV, dF = [], []
    for _ in range(most):
        V = lu.solve(b + eps * U)
        V += (U - V).mean(0)
        F = V - U
        if float(np.abs(F).max()) < tol:
            return V
        if F0 is not None:
            dV.append((V - V0).ravel())
            dF.append((F - F0).ravel())
            del dV[:-memory], dF[:-memory]
        V0, F0, N = V, F, V
        if dF:
            D = np.stack(dF)
            M = D @ D.T
            t = np.linalg.solve(M + 1e-10 * np.trace(M) * np.eye(len(M)), D @ F.ravel())
            N = V - (t @ np.stack(dV)).reshape(-1, 2)
        b, e = _turned(N, T, G, w, n)
        if N is not V and not e <= energy:
            N, V0, F0, dV, dF = V, None, None, [], []
            b, e = _turned(N, T, G, w, n)
        U, energy = N, e
    return U


@njit(cache=True)
def _raster(U, P, T, H, W):
    """(the values P at the points (i, j) STEP of the plane, by linear interpolation in the flat triangles; which points two
    different places of the surface claim, more than a voxel apart)"""
    out, twice = np.full((P.shape[1], H, W), np.nan), np.zeros((H, W), np.bool_)
    for t in range(len(T)):
        a, b, c = U[T[t, 0]], U[T[t, 1]], U[T[t, 2]]
        det = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(det) < 1e-9:
            continue
        x0, x1 = min(a[0], b[0], c[0]) / STEP, max(a[0], b[0], c[0]) / STEP
        y0, y1 = min(a[1], b[1], c[1]) / STEP, max(a[1], b[1], c[1]) / STEP
        for i in range(max(int(np.ceil(y0 - 1e-6)), 0), min(int(np.floor(y1 + 1e-6)), H - 1) + 1):
            for j in range(max(int(np.ceil(x0 - 1e-6)), 0), min(int(np.floor(x1 + 1e-6)), W - 1) + 1):
                px, py = j * STEP - a[0], i * STEP - a[1]
                u = (px * (c[1] - a[1]) - py * (c[0] - a[0])) / det
                v = (py * (b[0] - a[0]) - px * (b[1] - a[1])) / det
                if u < -1e-6 or v < -1e-6 or u + v > 1 + 1e-6:
                    continue
                q = P[T[t, 0]] * (1 - u - v) + P[T[t, 1]] * u + P[T[t, 2]] * v
                if not np.isnan(out[0, i, j]) and ((out[:3, i, j] - q[:3]) ** 2).sum() > 1:
                    twice[i, j] = True
                out[:, i, j] = q
    return out, twice


def _triangles(quads, ids):
    a, b, c, d = ids[:-1, :-1][quads], ids[:-1, 1:][quads], ids[1:, 1:][quads], ids[1:, :-1][quads]
    return np.concatenate([np.stack([a, b, d], 1), np.stack([b, c, d], 1)])


def flat(P: np.ndarray, slack: float = 2.5) -> tuple[np.ndarray, np.ndarray]:
    """(the surface P (3, H, W), nodes STEP voxels apart, laid flat: a new grid with the same distance between its nodes; the row
    and column in P that every new node came from). Where two places of P land on the same spot both are left out."""
    P = P.astype(np.float64)
    solid = lambda v: np.ascontiguousarray(v, np.float32)
    ok = good_quads(solid(P), STEP, slack) > 0
    H, W = P.shape[1:]
    y, x = np.arange(0, H, COARSE), np.arange(0, W, COARSE)
    C = P[:, y][:, :, x]
    good = good_quads(solid(C), STEP * COARSE, slack) > 0
    lab, _ = ndimage.label(good)
    good &= (np.bincount(lab.ravel()) >= 12)[lab]
    if not good.any():
        raise Lost("no surface to lay flat")
    ids = np.arange(C[0].size).reshape(C[0].shape)
    nodes, T = np.unique(_triangles(good, ids), return_inverse=True)
    T = T.reshape(-1, 3)
    grid = np.stack(np.meshgrid(x, y), -1).reshape(-1, 2) * STEP  # x, y in voxels
    U = rigid_map(np.ascontiguousarray(C.reshape(3, -1).T[nodes]), T, grid[nodes])
    # how far every coarse node moved, carried to all nodes
    move = np.full((2, ids.size), np.nan)
    move[:, nodes] = (U - grid[nodes]).T
    move = move.reshape(2, *ids.shape)
    near = tuple(ndimage.distance_transform_edt(np.isnan(move[0]), return_distances=False, return_indices=True))
    at = np.stack(np.meshgrid(np.arange(H) / COARSE, np.arange(W) / COARSE, indexing="ij"))
    fine = np.stack([ndimage.map_coordinates(m[near], at, order=1, mode="nearest") for m in move], -1)
    V = np.stack(np.meshgrid(np.arange(W) * STEP, np.arange(H) * STEP), -1) + fine
    V -= V[ndimage.binary_dilation(np.pad(ok, ((0, 1), (0, 1))))].mean(0)
    T = _triangles(ok, np.arange(H * W).reshape(H, W))
    used, V = np.unique(T), V.reshape(-1, 2)
    V -= np.floor(V[used].min(0))
    h, w = (int(np.ceil(V[used, k].max() / STEP)) + 1 for k in (1, 0))
    source = np.stack(np.meshgrid(np.arange(H), np.arange(W), indexing="ij"), -1).reshape(-1, 2)
    out, twice = _raster(V, np.concatenate([np.nan_to_num(P.reshape(3, -1).T), source], 1), T, h, w)
    out[:3, twice] = np.nan
    return out[:3].astype(np.float32), np.where(np.isnan(out[0]), np.nan, out[3:]).astype(np.float32)
