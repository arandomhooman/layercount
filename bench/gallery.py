"""Side-by-side pictures of a benchmark place.

    python gallery.py BENCH_DIR PLACE OUT.jpg [--methods grow ours] [--cache DIR]

Top row: the scan along the known surface and along the surface of every method. All are drawn on the page of the known surface: the same spot
of a picture is the same spot of the scroll, only taken from the sheet that the method's surface runs on there.
Middle row: green where a method is on the known sheet, orange where it is on another one, black where it has nothing, dark where the known
surface itself doesn't lie clearly on one predicted face (not judged).
Below: an XY slice of the scan itself, once for every method, with the line in which its surface passes it, in the same colours. It is taken
at the height at which the first and the last method differ most, whichever of them is better there (dashed line in the middle row).
White line: the known surface. White cross: the seed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import score
from PIL import Image, ImageDraw
from scipy import ndimage

from layercount import pictures, volumes

RIGHT, OTHER, UNCLEAR = (0, 184, 148), (244, 114, 48), (37, 125, 224)
NAMES = {
    "grow": "GrowPatch (VC3D)",
    "growanchor": "GrowPatch, seed held",
    "growlock": "GrowPatch, merger lock",
    "growlockanchor": "GrowPatch, lock and seed held",
    "ours": "layercount",
    "published_best": "best published surface",
}
INK, SOFT, WIDE, GAP = (25, 25, 25), (102, 102, 102), 1700, 10


def heights(k: score.Known, z, seed) -> np.ndarray:
    """How far a method's surface lies over the known one, on the known surface's page (NaN: nothing there)"""
    c = score.lookup(k, z["p"], float(z["step"]), seed)
    h = np.full(k.shape, np.nan)
    ok = (c.distance < score.FAR) & ~c.away & (np.abs(c.height) < 100)
    h[tuple(k.at[c.node[ok]].T)] = c.height[ok]
    got = ~np.isnan(h)  # single misses of the look-up are closed
    near = ndimage.distance_transform_edt(~got, return_distances=False, return_indices=True)
    return np.where(score.closed(got) & ~got, h[tuple(near)], h)


def facing(bench: Path, scroll: str, shape) -> int:
    """1 if the normals of the known surfaces look towards the middle of the scroll, else -1. The pages of a scroll run the same way,
    so all its places that prepare.py has made vote together: seen from a single one the middle of the scan can lie off to the side"""
    votes = 0.0
    for p in json.loads((bench / "places.json").read_text()):
        known = bench / f"truth/{p['name']}.npz"
        if p["scroll"] == scroll and known.exists():
            k = score.Known(np.load(known)["truth"], p["window_mm"], p["um"])
            inward = np.array([shape[1] / 2, shape[2] / 2]) - k.P[:, 1:]
            votes += np.nanmean((k.N[:, 1:] * inward).sum(1) / np.linalg.norm(inward, axis=1))
    return 1 if votes > 0 else -1


def window(a: np.ndarray, box, scale: int = 1) -> np.ndarray:
    (r0, r1), (c0, c1) = box
    return a[r0 * scale : r1 * scale, c0 * scale : c1 * scale]


def slice_view(ct, z: int, middle, angle: float, scale: float, tall: int, grey_range) -> tuple[Image.Image, np.ndarray]:
    """The XY slice turned so that the sheet runs from left to right, and the 2 x 3 map from (x, y, 1) to its pixels"""
    c, s = np.cos(angle), np.sin(angle)
    turn = np.array([[c, s], [-s, c]]) * scale
    M = np.column_stack([turn, np.array([WIDE / 2, tall / 2]) - turn @ np.array(middle)[::-1]])
    corners = np.linalg.solve(turn, np.array([[0, WIDE, 0, WIDE], [0, 0, tall, tall]]) - M[:, 2:])  # x, y in the slice
    lo = np.maximum(np.floor(corners.min(1)).astype(int)[::-1] - 2, 0)
    hi = np.minimum(np.ceil(corners.max(1)).astype(int)[::-1] + 2, ct.shape[1:])
    grey = Image.fromarray(pictures.plane(ct, z, lo, hi).astype(np.float32))
    back = np.linalg.inv(
        np.vstack([M, [0, 0, 1]])
    )  # from the picture's pixels to x, y in the slice; drawn twice as fine, then shrunk
    back = np.column_stack([back[:2, :2] / 2, back[:2, 2] - lo[::-1]])
    fine = grey.transform((2 * WIDE, 2 * tall), Image.Transform.AFFINE, back.ravel(), Image.Resampling.BICUBIC)
    flat = np.asarray(fine.resize((WIDE, tall), Image.Resampling.BOX))
    a, b = grey_range
    v = ((flat - a) / (b - a)).clip(0, 1) * 0.72
    return Image.fromarray((v * 255).astype(np.uint8)).convert("RGB"), M


def lines(draw, M: np.ndarray, q: np.ndarray, colour, width: int):
    """Pieces of a line, given in the slice as (n, 2, 2) from y, x to y, x"""
    for (ya, xa), (yb, xb) in q:
        draw.line([tuple(M @ (xa, ya, 1.0)), tuple(M @ (xb, yb, 1.0))], fill=colour, width=width)


def most_different(right: list[np.ndarray], judged: np.ndarray, heights: np.ndarray, seed: float, wide: int = 25) -> int:
    """The slice in which the first and the last method differ most in how much of the known surface they follow rightly (either way)"""
    z = np.where(judged, heights, np.nan)
    lo = int(np.nanmin(z))
    at = np.nan_to_num(z - lo, nan=-1).astype(int)
    lead = right[-1].astype(float) - right[0]
    sums = np.bincount(at[judged], lead[judged])
    smooth = np.abs(ndimage.uniform_filter1d(sums, wide, mode="constant"))
    return lo + int(smooth.argmax()) if smooth.max() > 0 else int(seed)


def dashes(draw, truth: np.ndarray, z: float, corner, scale: float, on: int = 9, off: int = 9):
    """Where the slice cuts the page of the known surface"""
    rows = np.arange(truth.shape[1])
    points = []
    for c in range(truth.shape[2]):
        up = truth[0, :, c] - z
        cut = np.flatnonzero(np.isfinite(up[:-1] * up[1:]) & (up[:-1] * up[1:] <= 0) & (up[:-1] != up[1:]))
        if len(cut):
            r = cut[0]
            points.append(((c + 0.5 - corner[0]) * scale, (rows[r] + up[r] / (up[r] - up[r + 1]) + 0.5 - corner[1]) * scale))
    points = np.array(points)
    if len(points) < 2:
        return
    x = np.arange(points[:, 0].min(), points[:, 0].max(), on + off)
    for a, b in zip(x, x + on):
        ya, yb = np.interp((a, b), points[:, 0], points[:, 1])
        for colour, width in (((0, 0, 0), 5), ((255, 255, 255), 2)):
            draw.line((a, ya, b, yb), fill=colour, width=width)


def cross(draw, at, size: int = 11):
    """The starting point"""
    x, y = at
    for colour, width in (((0, 0, 0), 7), ((255, 255, 255), 3)):
        draw.line((x - size, y, x + size, y), fill=colour, width=width)
        draw.line((x, y - size, x, y + size), fill=colour, width=width)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "bench", type=Path, help="folder with places.json, scores.json, truth/, faces/ and one folder for every method"
    )
    ap.add_argument("place")
    ap.add_argument("out", type=Path)
    ap.add_argument("--methods", nargs="+", default=["grow", "ours"])
    ap.add_argument("--cache", type=Path, default=None)
    a = ap.parse_args()
    p = next(q for q in json.loads((a.bench / "places.json").read_text()) if q["name"] == a.place)
    scores = json.loads((a.bench / "scores.json").read_text())
    rows = {r["method"]: r for r in scores["rows"] if r["place"] == a.place}
    truth = np.load(a.bench / f"truth/{a.place}.npz")["truth"]
    f = np.load(a.bench / f"faces/{a.place}.npz")
    k = score.Known(truth, p["window_mm"], p["um"], (f["near"], f["other"]))
    ct = volumes.open_volume(volumes.scroll_sources(p["scroll"])[0], a.cache, 8)
    N = np.full(truth.shape, np.nan)
    N[:, k.at[:, 0], k.at[:, 1]] = k.N.T
    r, c = np.nonzero(k.window)
    box = (r.min(), r.max() + 1), (c.min(), c.max() + 1)
    judged = np.zeros(k.shape, bool)
    judged[tuple(k.at[k.inner & k.clear].T)] = True
    inside = np.zeros(k.shape, bool)
    inside[tuple(k.at[k.inner].T)] = True
    front = facing(a.bench, p["scroll"], ct.shape)

    def scan(h):  # the scan along the known surface moved by h, seen from its front
        q = np.ascontiguousarray((truth + h * N).astype(np.float32)[:, :, ::front])
        return pictures.flat_ct(ct, q, np.arange(7.0))[:, ::front]

    n = 1 + len(a.methods)
    w = (WIDE - GAP * (n - 1)) // n
    shown = {"known": np.where(np.isnan(truth[0]), np.nan, 0.0)}
    offset = {"known": 0.0}
    for m in a.methods:
        shown[m] = heights(k, np.load(a.bench / m / f"{a.place}.npz"), p["seed"])
        offset[m] = scores["offsets"][f"{m} {p['scroll']}"]
    scans = {m: window(scan(h), box, 4) for m, h in shown.items()}
    v = scans["known"][scans["known"] > 0]
    grey_range = np.percentile(v, [1, 99])
    tall = round(w * scans["known"].shape[0] / scans["known"].shape[1])
    seed, corner, wide = k.at[k.middle][::-1] + 0.5, np.array([box[1][0], box[0][0]]), box[1][1] - box[1][0]

    # the slice: where it is, how it lies
    right = [~np.isnan(shown[m]) & (np.abs(shown[m] - offset[m]) <= score.TOL) for m in a.methods]
    z = most_different(right, judged, truth[0], p["seed"][0])
    known = pictures.crossing(np.where(k.window, truth, np.nan), z + 0.5)
    points = known.reshape(-1, 2)
    direction = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][0]
    direction = direction if direction[1] >= 0 else -direction
    down = np.array([direction[1], -direction[0]])
    angle = float(np.arctan2(direction[0], direction[1]))
    along, across = points @ direction, points @ down
    middle = direction * (along.min() + along.max()) / 2 + down * (across.min() + across.max()) / 2
    scale = WIDE / ((p["window_mm"] + 0.5) * 1000 / p["um"])  # the window fills the width
    high = int(min(np.ptp(across) * scale + 170, 900))

    title, head, foot = 64, 62, 44
    total = title + head + 2 * (tall + GAP) + len(a.methods) * (high + 40) + foot
    page = Image.new("RGB", (WIDE, total), "white")
    d = ImageDraw.Draw(page)
    big, mid, small = (pictures.font(v) for v in (34, 27, 23))
    x, y, zz = p["seed"][::-1]
    d.text((0, 6), f"PHerc. {p['scroll']}, place {a.place}", fill=INK, font=big)
    left = d.textlength(f"PHerc. {p['scroll']}, place {a.place}", font=big) + 24
    d.text(
        (left, 14),
        f"{p['window_mm']:g} x {p['window_mm']:g} mm around x {x}, y {y}, z {zz}; every method had this one point to start from",
        fill=SOFT,
        font=small,
    )
    for i, (m, h) in enumerate(shown.items()):
        at = i * (w + GAP)
        d.text((at, title), "known surface" if m == "known" else NAMES.get(m, m), fill=INK, font=mid)
        if m != "known":
            q = rows[m]
            words = f"{q['right']:.0%} right, {q['other']:.0%} on other sheets, {q['missing']:.0%} empty"
        else:
            words = f"judged where it is clear: {k.clear[k.inner].mean():.0%} of it"
        d.text((at, title + 32), words, fill=SOFT, font=small)
        g = scans[m]
        lo, hi = grey_range
        g = np.where(g > 0, ((g - lo) / (hi - lo) * 254 + 1).clip(1, 255), 0).astype(np.uint8)
        flat = Image.fromarray(g).resize((w, tall), Image.LANCZOS).convert("RGB")
        cross(ImageDraw.Draw(flat), (seed - corner) * w / wide)
        page.paste(flat, (at, title + head))
        colour = np.zeros((*k.shape, 3), np.uint8) + 12
        there = ~np.isnan(h) & inside
        if m == "known":
            colour[there] = 70
            colour[there & judged] = 225
        else:
            off = np.abs(h - offset[m]) > score.TOL
            colour[there & ~off] = RIGHT
            colour[there & off] = OTHER
            colour[there & ~judged] //= 3
        flat = Image.fromarray(window(colour, box)).resize((w, tall), Image.NEAREST)
        dashes(ImageDraw.Draw(flat), truth, z + 0.5, corner, w / wide)
        cross(ImageDraw.Draw(flat), (seed - corner) * w / wide)
        page.paste(flat, (at, title + head + tall + GAP))

    y0 = title + head + 2 * (tall + GAP)
    for m in a.methods:
        view, M = slice_view(ct, z, middle, angle, scale, high, grey_range)
        e = ImageDraw.Draw(view)
        s = np.load(a.bench / m / f"{a.place}.npz")
        q = pictures.crossing(s["p"], z + 0.5, float(s["step"]))
        mids = np.column_stack([np.full(len(q), z + 0.5), q.mean(1)])
        h, i, on, dist = k.look(mids)
        off = np.abs(h - offset[m]) > score.TOL
        near = np.isfinite(dist) & (dist < 150)
        clear = on & k.clear[i]
        lines(e, M, known, (255, 255, 255), 2)
        lines(e, M, q[near & ~clear], UNCLEAR, 3)
        lines(e, M, q[near & clear & off], OTHER, 4)
        lines(e, M, q[near & clear & ~off], RIGHT, 4)
        words = f"{NAMES.get(m, m)} in the scan's XY slice at z = {z}"
        d.text((0, y0 + 4), words, fill=INK, font=small)
        if m == a.methods[0] and len(a.methods) > 1:
            d.text(
                (d.textlength(words, font=small) + 16, y0 + 4), "the height at which the two differ most", fill=SOFT, font=small
            )
        page.paste(view, (0, y0 + 36))
        y0 += high + 40
    x = 0
    for colour, words in (
        (RIGHT, "on the known sheet"),
        (OTHER, "on another sheet"),
        (UNCLEAR, "too unclear to judge"),
        (None, "known surface; cross: the starting point; dashes: the slice"),
    ):
        d.rectangle((x, y0 + 14, x + 34, y0 + 22), fill=colour or "white", outline=None if colour else SOFT)
        d.text((x + 44, y0 + 4), words, fill=SOFT, font=small)
        x += 44 + d.textlength(words, font=small) + 40
    page.save(a.out, quality=88)
    print(a.out, page.size, f"slice {scale:.2f} pixels a voxel, turned by {np.degrees(angle):.0f} degrees")


if __name__ == "__main__":
    main()
