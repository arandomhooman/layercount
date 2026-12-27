"""From one point on a papyrus sheet to a flat piece of that sheet: number all layers, take the seed's own, look further, repeat."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage

from .flatten import STEP, flat
from .layer import MEASURED, layer
from .numbering import number
from .slab import CELL, GUIDE, NODE, Slab, guide_through
from .surface import Lost, good_quads, normals
from .volumes import BLOCK, Volume

CORE = 40.0  # voxels around the seed within which the first disc says, in every pass, which layer is meant
UNCLEAR = 0.3  # above this the predicted faces around the seed have no common direction, see disc()


@dataclass
class Unrolled:
    """What unroll() gives back"""

    mesh: np.ndarray  # the seed's layer, flat: (3, H, W) positions z, y, x, nodes 4 voxels apart, NaN = none
    slab: Slab  # the slab of the last pass
    numbers: np.ndarray  # the layer of every predicted face in it, counted from the seed's own (0) into the papyrus
    broken: np.ndarray  # the share of broken rules at each
    depths: np.ndarray  # the seed's layer in the slab
    kinds: np.ndarray
    unclear: float  # how far the predicted faces around the seed are from lying side by side, 0 to 1, see disc()
    passes: list[dict] = field(default_factory=list)

    def neighbour(self, n: int) -> np.ndarray | None:
        """The n-th layer from the seed's own as a flat surface, n > 0 further into the papyrus; None if hardly any of it is here"""
        got = layer(self.slab, self.numbers, self.broken, n)
        try:
            return None if got is None else flat(on_grid(self.slab, *got))[0]
        except Lost:  # only scattered bits
            return None


def even(h: np.ndarray, kind: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    """Depths smoothed over three voxels or so"""
    f = kind > 0
    w = ndimage.gaussian_filter(f.astype(np.float32), sigma)
    return np.where(f, ndimage.gaussian_filter(np.where(f, h, 0), sigma) / np.maximum(w, 1e-6), np.nan)


def on_grid(s: Slab, h: np.ndarray, kind: np.ndarray) -> np.ndarray:
    """A layer of a slab as positions, nodes 4 voxels apart"""
    k = int(STEP) // NODE
    return s.surface(even(h, kind))[:, ::k, ::k]


def disc(faces: Volume, seed, centre=None, radius: int = 44, wide: int = 60, step: int = 4) -> tuple[np.ndarray, float]:
    """A flat piece of 2 x `wide` voxels on the predicted face at the seed (z, y, x), its rows along the scroll's height, seen from
    the scroll's centre (y, x). It is tilted like the layering: the main direction of the steps in the prediction all around, not
    the shape of the one face, which may be grown together with its neighbour.

    Also how unclear that direction is: the strength of the second direction of the steps over that of the first. Layers that lie
    side by side give next to 0, a jumble of faces up to 1."""
    q, r = np.asarray(seed, float), radius + 8
    lo = np.floor(q - r).astype(int) // BLOCK * BLOCK
    hi = np.ceil(q + r).astype(int) // BLOCK * BLOCK + BLOCK
    a = np.floor(q).astype(int) - r - lo
    box = faces.read(lo, hi)[tuple(slice(i, i + 2 * r + 1) for i in a)]
    if not box.any():
        raise Lost("no predicted surface around the seed: does it lie in the scroll, and are x, y and z in this order?")
    v = (box >= max(box.max() / 2, 1)).astype(np.float32)
    g = np.gradient(ndimage.gaussian_filter(v, 2.0))
    w = np.exp(-sum((x - float(r)) ** 2 for x in np.ogrid[tuple(slice(n) for n in v.shape)]) / (2 * (radius / 2.5) ** 2))
    strength, directions = np.linalg.eigh(np.array([[(w * x * y).sum() for y in g] for x in g]))
    n, unclear = directions[:, -1], float(strength[1] / strength[2]) if strength[2] > 0 else 1.0
    at = np.argwhere(v > 0) - float(r)
    up = at @ n
    near = (np.linalg.norm(at - up[:, None] * n, axis=1) < 10) & (np.abs(up) < 6)
    middle = q + (up[near].mean() if near.any() else 0.0) * n  # on the face
    inward = np.array([0, *(centre if centre is not None else (faces.shape[1] / 2, faces.shape[2] / 2))]) - q
    inward[0] = 0
    n = n if n @ inward > 0 else -n
    down = np.array([1.0, 0, 0]) - n[0] * n
    down = down / np.linalg.norm(down) if np.linalg.norm(down) > 0.2 else np.linalg.svd(n[None])[2][1]
    right = np.cross(n, down)
    o = np.arange(-wide, wide + 1, step)
    y, x = np.meshgrid(o, o, indexing="ij")
    P = middle[:, None, None] + down[:, None, None] * y + right[:, None, None] * x
    P = np.ascontiguousarray(P.astype(np.float32))
    side = normals(P, good_quads(P, float(step), 2.0))[:, len(o) // 2, len(o) // 2]
    return (P if side @ n > 0 else np.ascontiguousarray(P[:, :, ::-1])), unclear


def _next_to(mesh: np.ndarray, point, step: float) -> tuple[np.ndarray, np.ndarray]:
    """(the way from a surface's nearest node to a point (z, y, x), the surface's normal at that node, 0 0 0 at a rim)"""
    r = np.asarray(point, float)[:, None, None] - mesh
    d = np.where(np.isnan(r[0]), np.inf, (r * r).sum(0))
    at = (slice(None), *np.unravel_index(d.argmin(), d.shape))
    return r[at], normals(np.ascontiguousarray(mesh.astype(np.float32)), good_quads(mesh, step, 2.0))[at]


def distance(mesh: np.ndarray, point, step: float = STEP) -> float:
    """How many voxels a surface, nodes `step` voxels apart, passes above or below a point (z, y, x); where it has a hole, how far away its
    rim is"""
    if np.isnan(mesh[0]).all():
        return np.inf
    r, n = _next_to(mesh, point, step)
    up, all_ = abs(float(r @ n)), float(np.linalg.norm(r))
    return up if all_**2 - up**2 < step**2 and np.abs(n).sum() > 0 else all_


def facing(mesh: np.ndarray, seed, centre) -> float:
    """The cosine between a sheet's front at the seed (z, y, x) and the way to the scroll's axis (y, x): 1 = the front looks straight at it,
    near 0 = the sheet stands on edge there, and which side is the front hangs on a small error of the axis"""
    _, n = _next_to(mesh, seed, STEP)
    way = np.asarray(centre, float) - np.asarray(seed, float)[1:]
    return float(n[1:] @ way / max(np.linalg.norm(way), 1e-9))


def _under(s: Slab, U: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, int]:
    """(the numbers of the faces next to a piece of surface, given as points (n, 3), at every cell it passes; how many it passes)"""
    at = s.depths(points)[::CELL, ::CELL]
    d = np.where(s.C[::CELL, ::CELL] > 0, np.abs(s.X[::CELL, ::CELL] - at[..., None]), np.inf)
    k = d.argmin(-1)[..., None]
    r = np.where(np.take_along_axis(d, k, -1)[..., 0] < 4, np.take_along_axis(U, k, -1)[..., 0], np.nan)
    return r[np.isfinite(r)], int(np.isfinite(at).sum())


def _place_of(source: np.ndarray, at: np.ndarray) -> np.ndarray:
    """Where a place (row, column) of a grid went when it was laid flat"""
    i = np.unravel_index(np.nanargmin((source[0] - at[0]) ** 2 + (source[1] - at[1]) ** 2), source.shape[1:])
    return np.array(i, float) + (at - source[:, i[0], i[1]])


def _points(mesh: np.ndarray) -> np.ndarray:
    q = mesh.reshape(3, -1).T
    return q[~np.isnan(q[:, 0])].astype(np.float64)


def unroll(ct: Volume, faces: Volume, seed, voxel_um: float, size_mm=(22.0, 22.0), half: int = 48, reach_mm: float = 2.0,
           passes: int = 9, centre=None, log=print) -> Unrolled:  # fmt: skip
    """Follows the papyrus sheet under a point.

    ct, faces   the scan and the prediction of its papyrus surfaces, voxel for voxel the same size (volumes.open_volume)
    seed        z, y, x of a point on the wanted sheet, in voxels; best within 3 voxels of a predicted surface
    size_mm     height and width of the window around the seed that is filled as far as the sheet can be followed
    half        voxels the slab reaches to either side of the surface: with 48 it holds about six layers at 9 um
    reach_mm    how much further every pass looks
    passes      at most; it stops earlier when two passes in a row bring nothing new
    centre      y, x of the scroll's axis at the seed's height (volumes.axis_at). It says which side of the sheet is the front and which
                way the layers count. Without it the middle of the scan stands in, and both may be the wrong way round.

    Every pass cuts a slab along what is known so far and reach_mm further, numbers all layers in it, and takes the layer on
    which the first disc around the seed lies. What an earlier pass got wrong further out therefore doesn't stick.
    """
    if tuple(ct.shape) != tuple(faces.shape):
        raise ValueError(f"the scan {tuple(ct.shape)} and the predicted surfaces {tuple(faces.shape)} differ in size")
    start, seed = time.time(), np.asarray(seed, float)
    if centre is None:
        log(
            "no centre given: the middle of the scan stands in for the scroll's axis, so front and back and the layers' signs may be swapped"
        )
    mesh, unclear = disc(faces, seed, centre)
    if unclear > UNCLEAR:
        log(
            f"WARNING: there are no clear layers around the seed: the predicted surfaces run in different directions ({unclear:.2f}, "
            "clear layers stay below 0.2). Don't trust what comes out without a check, or try a seed elsewhere."
        )
    core = _points(mesh)
    core = core[np.linalg.norm(core - seed, axis=1) < CORE]
    k = int(GUIDE // STEP)
    size = [int(np.ceil(v * 1000 / voxel_um / GUIDE / 2)) * 2 + 1 for v in size_mm]
    reach = int(round(reach_mm * 1000 / voxel_um / GUIDE))
    y, x = np.nonzero(~np.isnan(mesh[0]))
    middle = np.array([(y.min() + y.max()) / 2, (x.min() + x.max()) / 2])  # of the window, on the mesh
    area, still, facts = 0.0, 0, []
    for turn in range(1, passes + 1):
        # what there is, as a coarse guide through the window
        P = np.full((3, *size), np.nan)
        y, x = (int(round(middle[i])) + k * (np.arange(size[i]) - size[i] // 2) for i in (0, 1))
        iy, ix = np.flatnonzero((y >= 0) & (y < mesh.shape[1])), np.flatnonzero((x >= 0) & (x < mesh.shape[2]))
        P[:, iy[:, None], ix[None]] = mesh[:, y[iy][:, None], x[ix][None]]
        on = ~np.isnan(P[0])
        lab, _ = ndimage.label(on)
        on &= np.bincount(lab.ravel())[lab] >= 25
        if not on.any():
            raise Lost("nothing of the surface in the window")
        log(f"pass {turn} of at most {passes}")
        s = Slab(ct, faces, *guide_through(P, on, 3 * reach // 2, reach), half, voxel_um, log)
        U, B = number(s, log)
        # the numbers are counted from the seed's layer
        own, passed = _under(s, U, _points(mesh))
        there, _ = _under(s, U, core)
        if len(there) < 5:
            raise Lost(
                "the seed lies on no predicted surface: move it onto one (or, if it does lie on one, give a better --centre)"
            )
        votes = np.bincount(np.round(there - there.min()).astype(int))
        zero = float(np.median(there[np.abs(there - there.min() - votes.argmax()) < 0.5]))
        U = U - zero
        got = layer(s, U, B, 0)
        if got is None:
            raise Lost("the seed's layer is lost: move the seed to a place where the layers lie further apart")
        h, kind = got
        cm2 = float((kind > 0).sum()) * (NODE * voxel_um * 1e-4) ** 2
        near = np.where(np.abs(U) < 0.5, B, np.nan)
        facts.append(
            {
                "cm2": round(cm2, 2),
                "measured": round(float((kind == MEASURED).sum() / (kind > 0).sum()), 3),
                "kept_from_last_pass": round(float((np.abs(own - zero) < 0.5).mean()), 3) if len(own) else 0.0,
                "broken_rules": round(float(np.nanmean(near)), 4),
                "minutes": round((time.time() - start) / 60, 2),
            }
        )
        log(
            f"  the seed's layer: {cm2:.2f} cm2, {facts[-1]['measured']:.0%} of it seen in the prediction, the rest carried across gaps"
        )
        still = still + 1 if cm2 < area * 1.005 + 0.01 else 0
        area = cm2
        grid = on_grid(s, h, kind)
        mesh, source = flat(grid)
        if turn == passes or still == 2:
            return Unrolled(mesh, s, U, B, h, kind, unclear, facts)
        middle = _place_of(source, np.array([v // 2 * k for v in size], float))
        del s, U, B
