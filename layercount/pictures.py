"""Pictures to check a surface by eye: laid flat with its fibres, cut across in the plane of the scan, and all numbered layers."""

from __future__ import annotations

import colorsys

import numpy as np
from numba import njit
from PIL import Image, ImageDraw, ImageFont

from .flatten import STEP
from .slab import CELL, GUIDE, NODE, Slab, along
from .surface import good_quads, normals
from .volumes import BLOCK, Volume


def font(size: int):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default(size)


def stretched(a: np.ndarray, low: float = 1, high: float = 99) -> np.ndarray:
    """Grey values between two percentiles of what is not 0, as uint8"""
    v = a[a > 0]
    if not len(v):
        return np.zeros(a.shape, np.uint8)
    lo, hi = np.percentile(v, [low, high])
    return np.where(a > 0, ((a - lo) / max(hi - lo, 1e-6) * 254 + 1).clip(1, 255), 0).astype(np.uint8)


def flat_ct(ct: Volume, mesh: np.ndarray, depths=range(1, 7), step: int = int(STEP)) -> np.ndarray:
    """(H, W) the scan along a flat surface, one pixel a voxel: the mean of the given depths in voxels under the face"""
    p = np.ascontiguousarray(mesh.astype(np.float32))
    ok = good_quads(p, float(step), 2.0)
    n = normals(p, ok)
    p = np.where(np.abs(n).sum(0) > 0, p, np.nan)
    return along(ct, p, n, ok, step, -np.asarray(list(depths), np.float32)).astype(np.float32).mean(-1)


@njit(cache=True)
def _crossings(p, ok, z, out):
    m = 0
    for i in range(ok.shape[0]):
        for j in range(ok.shape[1]):
            if not ok[i, j]:
                continue
            for half in range(2):
                corners = ((i, j), (i, j + 1), (i + 1, j)) if half == 0 else ((i + 1, j + 1), (i, j + 1), (i + 1, j))
                k = 0
                for e in range(3):
                    a, b = corners[e], corners[(e + 1) % 3]
                    u, v = p[0, a[0], a[1]] - z, p[0, b[0], b[1]] - z
                    if (u > 0) != (v > 0) and k < 2 and m < len(out):
                        t = u / (u - v)
                        out[m, k, 0] = p[1, a[0], a[1]] * (1 - t) + p[1, b[0], b[1]] * t
                        out[m, k, 1] = p[2, a[0], a[1]] * (1 - t) + p[2, b[0], b[1]] * t
                        k += 1
                m += k == 2
    return m


def crossing(mesh: np.ndarray, z: float, step: float = STEP) -> np.ndarray:
    """The line in which a surface passes the plane of height z: pieces (n, 2, 2) from y, x to y, x"""
    p = np.ascontiguousarray(mesh.astype(np.float32))
    ok = good_quads(p, float(step), 2.0)
    out = np.empty((2 * ok.size, 2, 2), np.float64)
    return out[: _crossings(p, ok, float(z), out)]


def plane(ct: Volume, z: int, lo, hi) -> np.ndarray:
    """The scan's slice at height z between lo and hi (y, x)"""
    a, b = np.array([z, *lo]) // BLOCK * BLOCK, (np.array([z, *hi]) // BLOCK + 1) * BLOCK
    v = ct.read(a, b)[z - a[0]]
    return v[lo[0] - a[1] : hi[0] - a[1], lo[1] - a[2] : hi[1] - a[2]]


def cross_section(ct: Volume, z: int, surfaces, zoom: float = 1.0, margin: int = 60, box=None, width: int = 2) -> Image.Image:
    """The scan's own XY slice at height z with the lines in which surfaces pass it. surfaces: (mesh, colour, voxels between nodes)"""
    lines = [(crossing(m, z, s), colour) for m, colour, s in surfaces]
    points = np.concatenate([q.reshape(-1, 2) for q, _ in lines] or [np.zeros((0, 2))])
    if box is None:
        if not len(points):
            raise ValueError(f"no surface passes z = {z}")
        box = points.min(0) - margin, points.max(0) + margin
    lo = np.maximum(np.floor(box[0]).astype(int), 0)
    hi = np.minimum(np.ceil(box[1]).astype(int), np.array(ct.shape[1:]))
    grey = Image.fromarray(stretched(plane(ct, z, lo, hi), 1, 99.5)).convert("RGB")
    page = grey.resize((round(grey.width * zoom), round(grey.height * zoom)), Image.LANCZOS)
    draw = ImageDraw.Draw(page)
    for q, colour in lines:
        for (y0, x0), (y1, x1) in (q - lo) * zoom:
            draw.line((x0, y0, x1, y1), fill=colour, width=width)
    return page


LINES = {0: (255, 60, 60), -1: (90, 170, 255), 1: (255, 205, 60), -2: (200, 130, 255), 2: (90, 220, 110)}  # in slice_with()


def slice_with(ct: Volume, z: int, sheets: dict[int, np.ndarray], click, zoom: int = 2) -> Image.Image:
    """The scan's own XY slice at height z twice, plain and with the lines of the seed's own sheet (0) and of its neighbours {number:
    mesh}; a ring marks the click (y, x) in both"""
    cuts = {n: crossing(mesh, z).reshape(-1, 2) for n, mesh in sheets.items()}
    points = np.concatenate([np.asarray(click, float)[None], *cuts.values()])
    box = points.min(0) - 60, points.max(0) + 60
    order = sorted(sheets, key=abs, reverse=True)  # the seed's own comes last, on top
    drawn = cross_section(ct, z, [(sheets[n], LINES.get(n) or colours(n), STEP) for n in order], zoom, box=box, width=3)
    plain = cross_section(ct, z, [], zoom, box=box)
    y, x = (np.asarray(click, float) - np.maximum(np.floor(box[0]), 0) + 0.5) * zoom
    r = 9 * zoom
    for page in (plain, drawn):
        ImageDraw.Draw(page).ellipse((x - r, y - r, x + r, y + r), outline=(255, 255, 255), width=3)
    beside = drawn.height > drawn.width
    gap, w, h = 12, *drawn.size
    page = Image.new("RGB", (2 * w + gap, h) if beside else (w, 2 * h + gap), "white")
    page.paste(plain, (0, 0))
    at = (w + gap, 0) if beside else (0, h + gap)
    page.paste(drawn, at)
    size = max(12 * zoom, page.width // 70)  # so that it can still be read when a wide picture is made to fit the screen
    draw, label = ImageDraw.Draw(page), font(size)
    for i, n in enumerate(sorted(sheets)):
        draw.text((at[0] + size // 2, at[1] + size // 3 + i * size * 7 // 6), (f"{n:+d}" if n else "0 (the click)") + ("" if len(cuts[n]) else ": not at this height"), fill=LINES.get(n) or colours(n),
                  font=label, stroke_width=3, stroke_fill="black")  # fmt: skip
    return page


def colours(n) -> tuple[int, int, int]:
    """A colour for a layer: neighbours always differ clearly; the seed's own layer (0) is white"""
    if n == 0:
        return 255, 255, 255
    h = (0.03, 0.55, 0.13, 0.75, 0.33, 0.90)[int(n) % 6]
    return tuple(int(255 * v) for v in colorsys.hsv_to_rgb(h, 0.75, 1.0))


def layers_cut(ct: Volume, s: Slab, U: np.ndarray, row: int | None = None, zoom: int = 3, only=None) -> Image.Image:
    """A cut down through a slab along one row: the scan straightened along the guide, every predicted face in the colour of its
    layer (white: the seed's own). The front of the papyrus is up."""
    cell = CELL * NODE
    rows = np.isfinite(s.p[0]).sum(1)
    if row is None:
        good = np.flatnonzero(rows > 0.8 * rows.max())
        row = int(good[len(good) // 2])
    row = min(max(row, 0), s.p.shape[1] - 2)
    offsets = np.arange(s.half, -s.half - 1, -1, dtype=np.float32)
    cut = along(ct, s.p[:, row : row + 2], s.n[:, row : row + 2], np.ascontiguousarray(s.ok[row : row + 1]), s.fine, offsets)[0]
    grey = (
        Image.fromarray(stretched(cut.T))
        .convert("RGB")
        .resize((cut.shape[0] * NODE * zoom // 2, cut.shape[1] * zoom), Image.LANCZOS)
    )
    draw = ImageDraw.Draw(grey)
    i = row * GUIDE // cell
    x, wide = s.X[::CELL, ::CELL][i], cell * zoom / 2
    for j, k in np.argwhere(np.isfinite(U[i])):
        n = int(round(float(U[i, j, k])))
        if only is None or only[0] <= n <= only[1]:
            y = (float(x[j, k]) + 0.5) * zoom
            draw.rectangle((j * wide, y - zoom * 0.6, (j + 1) * wide - 1, y + zoom * 0.6), fill=colours(n))
    label, last = font(5 * zoom), -99.0
    first = [
        (float(np.nanmedian(np.where(np.abs(U[i] - n) < 0.5, x, np.nan)[:40])), int(n))
        for n in np.unique(U[i][np.isfinite(U[i])])
        if (np.abs(U[i][:40] - n) < 0.5).any()
    ]
    for y, n in sorted(first):
        if (only is None or only[0] <= n <= only[1]) and y * zoom - last > 6 * zoom:
            draw.text(
                (4, y * zoom - 3 * zoom),
                f"{n:+d}" if n else "0",
                fill=colours(n),
                font=label,
                stroke_width=2,
                stroke_fill="black",
            )
            last = y * zoom
    return grey
