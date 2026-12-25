"""Rebuilds what the test needs from public files: the known surfaces around the 50 places.

    python prepare.py BENCH_DIR [PLACE ...] [--cache DIR]

For every place of BENCH_DIR/places.json (without one, the 50 places next to this script) it writes

    BENCH_DIR/truth/PLACE.npz    truth: the known surface around the seed, (3, H, W) positions z, y, x, nodes 4 voxels apart
    BENCH_DIR/faces/PLACE.npz    near, other: how high above each node the nearest predicted face lies, and the second nearest

The known surfaces are published segments and First Letters entries (see SURFACES). About 70 MB of them and some hundred MB of the
surface prediction are fetched and kept in the cache folder.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
from pathlib import Path

import numpy as np
import score
import tifffile

from layercount import kernels, slab, volumes
from layercount.surface import good_quads, normals

SURFACES = {  # the folders the known surfaces lie in
    "0211_lines123": f"{volumes.BUCKET}/PHerc0211/segments/20261028201525-crop1711-lines123-v9/mesh/20261028201525-on-20250821151803-9.362um.tifxyz",
    "0306B_w074": f"{volumes.BUCKET}/PHerc0306B/segments/20261028110559-w074own_touchup_V5Rc/mesh/20261028110559-on-20250521133212-8.64um.tifxyz",
    "0358_X5": "https://raw.githubusercontent.com/l-pommeret/PHerc0358-first-letters/main/submissions/03_2026-11-11_X5/PHerc0358_siteB_X5.tifxyz",
    "1447_w058": f"{volumes.BUCKET}/PHerc1447/segments/20260928183143-w058/mesh/20260928183143-on-20250521151220-8.64um.tifxyz",
    "1447_w060": f"{volumes.BUCKET}/PHerc1447/segments/20260928183144-w060/mesh/20260928183144-on-20250521151220-8.64um.tifxyz",
    "1447_w062": f"{volumes.BUCKET}/PHerc1447/segments/20260928183145-w062/mesh/20260928183145-on-20250521151220-8.64um.tifxyz",
}
MARGIN = 4.0  # mm of the known surface kept around the window
REACH = 20  # voxels to either side within which a predicted face is looked for


def folder(name: str) -> str:
    """The segments of PHerc. 0139 are named 0139_wNNN_DATE here and lie in DATE-..._wNNN_... there"""
    if name in SURFACES:
        return SURFACES[name]
    scroll, winding, date = name.split("_")
    listing = volumes.get(f"{volumes.BUCKET}/?list-type=2&delimiter=/&prefix=PHerc{scroll}/segments/{date}").decode()
    segment = next(p for p in listing.split("<Prefix>") if winding in p.split("<")[0]).split("<")[0].rstrip("/")
    return f"{volumes.BUCKET}/{segment}/mesh/{date}-on-{volumes.SCROLLS[scroll][0]}-{volumes.SCROLLS[scroll][1]}um.tifxyz"


def known_surface(name: str, cache: Path) -> tuple[np.ndarray, float]:
    """((3, H, W) z, y, x with NaN gaps, voxels between its nodes)"""
    here = cache / "known" / name
    if not (here / "done").exists():
        here.mkdir(parents=True, exist_ok=True)
        for f in ("x.tif", "y.tif", "z.tif", "meta.json"):
            data = volumes.get(f"{folder(name)}/{f}")
            if data is None:
                raise SystemExit(f"{folder(name)}/{f} is gone")
            with open(here / f, "wb") as out:
                shutil.copyfileobj(io.BytesIO(data), out)
        (here / "done").touch()
    p = np.stack([tifffile.imread(here / f"{c}.tif") for c in "zyx"]).astype(np.float32)
    p[:, ~(p > 0).all(0)] = np.nan
    return p, float(round(1 / json.loads((here / "meta.json").read_text(encoding="utf-8"))["scale"][0]))


def crop(p: np.ndarray, step: float, at, half: float) -> np.ndarray:
    """The surface within `half` voxels of one of its nodes, with nodes 4 voxels apart"""
    k = int(np.ceil(half / score.NODE))
    o = np.arange(-k, k + 1) * score.NODE / step
    y, x = np.meshgrid(at[0] + o, at[1] + o, indexing="ij")
    H, W = p.shape[1:]
    there = ~np.isnan(p[0])
    i, j = np.floor(y).astype(int), np.floor(x).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < H - 1) & (j < W - 1)
    a, b = i.clip(0, H - 2), j.clip(0, W - 2)
    ok &= there[a, b] & there[a + 1, b] & there[a, b + 1] & there[a + 1, b + 1]
    s, t = y - a, x - b
    q = (p[:, a, b] * (1 - t) + p[:, a, b + 1] * t) * (1 - s) + (p[:, a + 1, b] * (1 - t) + p[:, a + 1, b + 1] * t) * s
    q[:, ~ok] = np.nan
    return q.astype(np.float32)


def heights(faces: volumes.Volume, truth: np.ndarray, um: float, rows: int = 150) -> tuple[np.ndarray, np.ndarray]:
    """For every node of a known surface the heights of the nearest predicted face and of the second nearest, NaN = none in reach"""
    P = np.ascontiguousarray(truth.astype(np.float32))
    k = score.Known(truth, 20.0, um)
    N = np.zeros_like(P)
    N[:, k.at[:, 0], k.at[:, 1]] = np.nan_to_num(k.N.T)
    n = normals(P, good_quads(P, 4.0, 2.0))
    P = np.where((np.abs(n).sum(0) > 0) & (np.abs(N).sum(0) > 0), P, np.nan).astype(np.float32)
    H, W = P.shape[1:]
    one, two = np.full((H, W), np.nan, np.float32), np.full((H, W), np.nan, np.float32)
    offsets = np.arange(-REACH, REACH + 1, dtype=np.float32)
    for r in range(0, H, rows):  # a strip at a time, to stay small in memory
        r0, r1 = max(r - 4, 0), min(r + rows + 4, H)
        if np.isnan(P[0, r0:r1]).all():
            continue
        p, w = (np.pad(v[:, r0:r1], ((0, 0), (0, 1), (0, 1)), "edge") for v in (P, N))
        ok = ~np.isnan(p[0, :-1, :-1])
        X, C, _ = kernels.predicted(slab.along(faces, p, w, ok, 1, offsets), 8)
        h = np.where(C > 0, X - REACH, np.inf)[r - r0 : r - r0 + rows]
        order = np.argsort(np.abs(h), -1)
        for out, q in ((one, 0), (two, 1)):
            out[r : r + rows] = np.take_along_axis(h, order[..., q : q + 1], -1)[..., 0]
    for v in (one, two):
        v[~np.isfinite(v) | np.isnan(P[0])] = np.nan
    return one.astype(np.float16), two.astype(np.float16)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", type=Path)
    ap.add_argument("only", nargs="*", metavar="PLACE")
    ap.add_argument("--cache", type=Path, default=volumes.default_cache())
    a = ap.parse_args()
    for d in ("truth", "faces"):
        (a.bench / d).mkdir(parents=True, exist_ok=True)
    if not (a.bench / "places.json").exists():
        shutil.copy(Path(__file__).with_name("places.json"), a.bench)
    surfaces, faces = {}, {}
    places = json.loads((a.bench / "places.json").read_text())
    for p in places:
        if a.only and p["name"] not in a.only:
            continue
        if p["surface"] not in surfaces:
            surfaces = {p["surface"]: known_surface(p["surface"], a.cache)}
        if p["scroll"] not in faces:
            faces = {p["scroll"]: volumes.open_volume(volumes.scroll_sources(p["scroll"])[1], a.cache, 8)}
        truth = crop(*surfaces[p["surface"]], p["node"], (p["window_mm"] / 2 + MARGIN) * 1000 / p["um"])
        np.savez_compressed(a.bench / "truth" / f"{p['name']}.npz", truth=truth)
        near, other = heights(faces[p["scroll"]], truth, p["um"])
        np.savez_compressed(a.bench / "faces" / f"{p['name']}.npz", near=near, other=other)
        print(p["name"], f"{np.isfinite(truth[0]).mean():.0%} of the crop filled", flush=True)


if __name__ == "__main__":
    main()
