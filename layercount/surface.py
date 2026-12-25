"""Surfaces as grids of positions (3, H, W): z, y, x in voxels at every node, NaN where there is none."""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from uuid import NAMESPACE_OID, uuid5

import numpy as np
import tifffile
from numba import njit, prange
from scipy import ndimage


class Lost(ValueError):
    """The sheet can't be followed from here; the message says why, for the person who clicked"""


@njit(cache=True, inline="always")
def _short(p, a, b, d, e, most):
    s = 0.0
    for k in range(3):
        v = p[k, a, b] - p[k, d, e]
        s += v * v
    return s <= most * most  # NaN fails too


@njit(parallel=True, cache=True)
def good_quads(p, gap, slack):
    """Quads (H - 1, W - 1) whose four corners exist and whose sides are no longer than slack times the usual gap between two
    nodes: a stretched side is a jump"""
    h, w = p.shape[1], p.shape[2]
    most = gap * slack
    ok = np.zeros((h - 1, w - 1), np.uint8)
    for r in prange(h - 1):
        for c in range(w - 1):
            if (
                _short(p, r, c, r, c + 1, most)
                and _short(p, r + 1, c, r + 1, c + 1, most)
                and _short(p, r, c, r + 1, c, most)
                and _short(p, r, c + 1, r + 1, c + 1, most)
            ):
                ok[r, c] = 1
    return ok


@njit(parallel=True, cache=True)
def refined(p, ok, f):
    """f x f positions inside every good quad, (3, (H - 1) f, (W - 1) f); NaN elsewhere"""
    _, h, w = p.shape
    out = np.full((3, (h - 1) * f, (w - 1) * f), np.nan, np.float32)
    for r in prange(h - 1):
        for c in range(w - 1):
            if not ok[r, c]:
                continue
            for i in range(f):
                v = (i + 0.5) / f
                for j in range(f):
                    u = (j + 0.5) / f
                    for k in range(3):
                        out[k, r * f + i, c * f + j] = (1 - v) * ((1 - u) * p[k, r, c] + u * p[k, r, c + 1]) + v * (
                            (1 - u) * p[k, r + 1, c] + u * p[k, r + 1, c + 1]
                        )
    return out


@njit(parallel=True, cache=True)
def normals(p, ok):
    """Unit normals (columns x rows), averaged over the good quads around every node; 0 where there are none"""
    _, h, w = p.shape
    q = np.zeros((3, h - 1, w - 1), np.float32)
    for r in prange(h - 1):
        for c in range(w - 1):
            if not ok[r, c]:
                continue
            a, b = np.empty(3), np.empty(3)
            for k in range(3):
                a[k] = p[k, r, c + 1] + p[k, r + 1, c + 1] - p[k, r, c] - p[k, r + 1, c]
                b[k] = p[k, r + 1, c] + p[k, r + 1, c + 1] - p[k, r, c] - p[k, r, c + 1]
            n0, n1, n2 = a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
            s = np.sqrt(n0 * n0 + n1 * n1 + n2 * n2)
            if s > 1e-6:
                q[0, r, c], q[1, r, c], q[2, r, c] = n0 / s, n1 / s, n2 / s
    n = np.zeros((3, h, w), np.float32)
    for r in prange(h):
        for c in range(w):
            s0 = s1 = s2 = 0.0
            for i in range(max(0, r - 2), min(h - 1, r + 2)):
                for j in range(max(0, c - 3), min(w - 1, c + 3)):
                    s0 += q[0, i, j]
                    s1 += q[1, i, j]
                    s2 += q[2, i, j]
            s = np.sqrt(s0 * s0 + s1 * s1 + s2 * s2)
            if s > 1e-6:
                n[0, r, c], n[1, r, c], n[2, r, c] = s0 / s, s1 / s, s2 / s
    return n


def full_normals(p: np.ndarray) -> np.ndarray:
    """Unit normals of a grid without gaps, on the same side as normals()"""
    n = np.cross(np.gradient(p, axis=2), np.gradient(p, axis=1), axis=0)
    return n / np.maximum(np.linalg.norm(n, axis=0), 1e-9)


def planes(values: np.ndarray, weight: np.ndarray, sigma: float) -> np.ndarray:
    """A plane fitted around every node of values (K, H, W) under a bell of `sigma` nodes. Unlike plain smoothing this neither
    shrinks the rim nor bends over gaps."""
    G = lambda v: ndimage.gaussian_filter(v, sigma, mode="constant", truncate=3.5)
    w = weight
    y, x = np.mgrid[: values.shape[1], : values.shape[2]].astype(np.float64)
    d = np.maximum(G(w), 1e-9)
    ey, ex = G(w * y) / d, G(w * x) / d
    calm = (0.05 * sigma) ** 2
    cyy, cxx = G(w * y * y) / d - ey * ey + calm, G(w * x * x) / d - ex * ex + calm
    cxy = G(w * x * y) / d - ex * ey
    det = cyy * cxx - cxy * cxy
    out = np.empty(values.shape)
    for k, a in enumerate(values):
        ea = G(w * a) / d
        cya, cxa = G(w * a * y) / d - ey * ea, G(w * a * x) / d - ex * ea
        out[k] = ea + (cxx * cya - cxy * cxa) / det * (y - ey) + (cyy * cxa - cxy * cya) / det * (x - ex)
    return out


def write_tifxyz(folder, p: np.ndarray, step: float, voxel_um: float, **more) -> dict:
    """A surface with nodes `step` voxels apart as VC3D wants it: x.tif, y.tif, z.tif (-1 = no surface) and meta.json. Its identity is made
    from the positions, so VC3D's stores take it as it is, and the same surface can't get in twice."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    there = ~np.isnan(p).any(0)
    if not there.any():
        raise Lost("an empty surface")
    written = np.where(there, p, -1).astype(np.float32)
    for c, a in zip("zyx", written):
        tifffile.imwrite(folder / f"{c}.tif", a, photometric="minisblack")
    v = p[::-1][:, there]
    quads = there[:-1, :-1] & there[1:, :-1] & there[:-1, 1:] & there[1:, 1:]
    meta = {
        "format": "tifxyz",
        "type": "seg",
        "uuid": str(uuid5(NAMESPACE_OID, sha256(written.tobytes()).hexdigest())),
        "name": folder.name,
        "scale": [1 / step, 1 / step],
        "bbox": [v.min(1).tolist(), v.max(1).tolist()],
        "area_vx2": float(quads.sum() * step**2),
        "area_cm2": round(float(quads.sum() * (step * voxel_um * 1e-4) ** 2), 3),
        "voxelsize": voxel_um,
        **more,
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def read_tifxyz(folder) -> tuple[np.ndarray, float]:
    """(surface, voxels between its nodes)"""
    folder = Path(folder)
    p = np.stack([tifffile.imread(folder / f"{c}.tif") for c in "zyx"]).astype(np.float32)
    p[:, ~(np.isfinite(p) & (p > 0)).all(0)] = np.nan
    return p, 1 / json.loads((folder / "meta.json").read_text(encoding="utf-8"))["scale"][0]
