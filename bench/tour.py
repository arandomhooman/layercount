"""One click in every public scan that the test doesn't use, and everything that comes out, good or bad.

    python tour.py spots TOUR_DIR                      where to click, by a rule: TOUR_DIR/spots.json
    python tour.py run TOUR_DIR [--jobs 2]             layercount at every spot, with its default settings
    python tour.py page TOUR_DIR OUT.jpg               all of it on one page

The rule does what a person would do who looks for a spot where the sheets can be told apart, so these are rather easy spots. The slice at
half the height of the scan is cut into squares of 640 voxels (6 mm). A square counts if it lies in the scan (around the scroll that is blacked
out; at least 99 % of it has to be there) and shows some predicted faces (more than 1 % of it). Of these the better half by the amount of
faces stays, and of that half the square is taken in which the faces run most nearly parallel (coherence of the structure tensor). The click
is on the face nearest to its middle. Where no such square fits into a scan (some are thin pieces), the side is halved until one does. No
scroll gets a second try; only a run that broke off with an error is started again.

Nothing is checked against a known surface here. Whether a sheet is right has to be judged by eye: fibres that run through without a break in the
flat picture, and the line of the surface that stays on one sheet in the slice of the scan. The page shows the middle 8 mm of that slice, all
of it is in cross_section.png of every run.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import gallery
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from layercount import pictures, volumes
from layercount.cli import LOST
from layercount.surface import read_tifxyz

TESTED = {"0139", "0211", "0306B", "0358", "1447"}
SIDE = 10 * volumes.BLOCK  # voxels, a square
COLUMNS, TILE, GAP = 8, 480, 18  # of the page, in pixels
WIDTH = 23.0  # mm, what a tile holds: all pieces are drawn at the same scale
STRIP, LONG = 130, 8.0  # the slice under every flat picture: pixels high, mm long


def coarser(url: str, levels: int) -> str:
    """The same scan some levels further up its pyramid"""
    base, _, level = url.rpartition("/")
    return f"{base}/{int(level) + levels}" if level.isdigit() else f"{url}/{levels}"


def squares(faces, scanned: np.ndarray, z: int, side: int) -> list[tuple]:
    """(share of predicted faces, how parallel they run, y, x of the face nearest to the middle) of every square that counts"""
    lo = z // volumes.BLOCK * volumes.BLOCK
    wide = -(-faces.shape[2] // SIDE) * SIDE
    found = []
    for y in range(0, faces.shape[1], side):
        top, end = y // volumes.BLOCK * volumes.BLOCK, -(-(y + side) // volumes.BLOCK) * volumes.BLOCK
        row = faces.read((lo, top, 0), (lo + volumes.BLOCK, end, wide))[z - lo, y - top : y - top + side] >= 128
        for x in range(0, wide, side):
            m = row[:, x : x + side]
            here = scanned[y // 8 : (y + side) // 8, x // 8 : (x + side) // 8]
            if m.mean() > 0.01 and here.sum() > 0.99 * (side // 8) ** 2:
                gy, gx = np.gradient(ndimage.gaussian_filter(m.astype(np.float32), 2))
                a, b, c = (float((u * v).sum()) for u, v in ((gx, gx), (gy, gy), (gx, gy)))
                d = np.argwhere(m) - side / 2
                nearest = d[(d**2).sum(1).argmin()] + side / 2
                found.append((float(m.mean()), float(np.hypot(a - b, 2 * c) / (a + b)), y + int(nearest[0]), x + int(nearest[1])))
    return found


def spot(name: str, cache: Path) -> dict:
    """Where to click in a scan"""
    ct, faces, _ = volumes.scroll_sources(name)
    faces, small = volumes.open_volume(faces, cache, 8), volumes.open_volume(coarser(ct, 3), cache, 8)
    z = faces.shape[0] // 2
    low = z // 8 // volumes.BLOCK * volumes.BLOCK
    size = [-(-n // volumes.BLOCK) * volumes.BLOCK for n in small.shape[1:]]
    scanned = small.read((low, 0, 0), (low + volumes.BLOCK, *size))[z // 8 - low] > 0
    found, side = [], 2 * SIDE
    while not found and side > 80:  # a thin piece has no room for the whole size
        side //= 2
        found = squares(faces, scanned, z, side)
    enough = np.median([f[0] for f in found])
    share, parallel, *yx = max((f for f in found if f[0] >= enough), key=lambda f: f[1])
    seed = [v * volumes.shrunk(name) for v in (*yx[::-1], z)]  # voxels of the full-size scan, like all that is typed or written
    spot = {"scroll": name, "seed": seed, "faces": round(share, 3), "parallel": round(parallel, 3), "squares": len(found)}
    return spot | ({} if side == SIDE else {"side": side})


def ended(folder: Path, name: str) -> int | None:
    """The exit code of a run, None if there was none"""
    f = folder / f"{name}.json"
    return json.loads(f.read_text())["exit"] if f.exists() else None


def run(spots: list[dict], folder: Path, a) -> None:
    def one(s):
        t = time.time()
        command = [
            "layercount",
            "--scroll",
            s["scroll"],
            "--seed",
            *map(str, s["seed"]),
            "--out",
            str(folder),
            "--name",
            s["scroll"],
        ]
        command += ["--threads", str(a.threads), "--cache", str(a.cache)]
        r = subprocess.run(command, capture_output=True, text=True)
        (folder / f"{s['scroll']}.log").write_text(r.stdout + r.stderr, encoding="utf-8")
        said = (r.stdout + r.stderr).strip().splitlines()[-1:]
        (folder / f"{s['scroll']}.json").write_text(
            json.dumps(s | {"exit": r.returncode, "minutes": round((time.time() - t) / 60, 1)})
        )
        print(s["scroll"], "exit code", r.returncode, f"{(time.time() - t) / 60:.1f} min", *said, flush=True)

    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(one, [s for s in spots if ended(folder, s["scroll"]) not in (0, LOST)]))


def strip(s: dict, mesh: np.ndarray, step: float, um: float, cache: Path) -> Image.Image:
    """The scan's XY slice at the seed, turned so that the sheet runs from left to right, with the surface's line in it. The surface is
    given in voxels of the level that is read, the seed in those of the full-size scan"""
    ct = volumes.open_volume(volumes.scroll_sources(s["scroll"])[0], cache, 8)
    x, y, z = (v // volumes.shrunk(s["scroll"]) for v in s["seed"])
    line = pictures.crossing(mesh, z + 0.5, step)
    d = np.linalg.norm(line.mean(1) - (y, x), axis=1)
    near = line[d < 1500 / um].reshape(-1, 2)  # 1.5 mm to either side say how the sheet lies
    direction = np.linalg.svd(near - near.mean(0), full_matrices=False)[2][0] if len(near) > 2 else np.array([0.0, 1.0])
    direction = direction if direction[1] >= 0 else -direction
    scale = gallery.WIDE / (LONG * 1000 / um)
    tall = round(STRIP * gallery.WIDE / TILE)
    lo, hi = np.array([y, x]) - 400, np.array([y, x]) + 400
    grey = pictures.plane(ct, z, np.maximum(lo, 0), np.minimum(hi, ct.shape[1:]))
    grey_range = np.percentile(grey[grey > 0], [1, 99.5])
    page, M = gallery.slice_view(ct, z, (y, x), float(np.arctan2(direction[0], direction[1])), scale, tall, grey_range)
    gallery.lines(ImageDraw.Draw(page), M, line, (255, 90, 70), 7)
    return page.resize((TILE, STRIP), Image.Resampling.LANCZOS)


def page(spots: list[dict], folder: Path, out: Path, cache: Path) -> None:
    high = 40 + TILE + 6 + STRIP + GAP + 14
    rows = -(-len(spots) // COLUMNS)
    sheet = Image.new("RGB", (COLUMNS * TILE + (COLUMNS - 1) * GAP, rows * high), "white")
    draw, bold, small = ImageDraw.Draw(sheet), pictures.font(23), pictures.font(17)
    for n, s in enumerate(spots):
        left, top = n % COLUMNS * (TILE + GAP), n // COLUMNS * high
        name = f"PHerc. {s['scroll']}".replace("Paris4", "Paris 4")
        draw.text((left, top + 4), name, fill=gallery.INK, font=bold)
        here = left + draw.textlength(name, font=bold) + 14
        if not (folder / s["scroll"] / "x.tif").exists():
            words = {LOST: "nothing: no sheet to follow here", None: "not run"}.get(
                ended(folder, s["scroll"]), "broke off with an error"
            )
            draw.text((here, top + 9), words, fill=gallery.SOFT, font=small)
            continue
        mesh, step = read_tifxyz(folder / s["scroll"])
        meta = json.loads((folder / s["scroll"] / "meta.json").read_text(encoding="utf-8"))
        words = f"{meta['area_cm2']:.1f} sq cm, seed {s['seed'][0]} {s['seed'][1]} {s['seed'][2]}"
        draw.text((here, top + 9), words, fill=gallery.SOFT, font=small)
        flat = Image.open(folder / s["scroll"] / "flat.png").convert("L")
        shrunk = volumes.shrunk(s["scroll"])
        um = meta["voxelsize"] * shrunk  # of the level that is read; a pixel of flat.png is one voxel of it
        scale = TILE / (WIDTH * 1000 / um)
        flat = flat.resize([round(v * scale) for v in flat.size], Image.Resampling.LANCZOS)
        tile = Image.new("L", (TILE, TILE))
        tile.paste(flat, ((TILE - flat.width) // 2, (TILE - flat.height) // 2))
        sheet.paste(tile, (left, top + 40))
        sheet.paste(strip(s, mesh / shrunk, step / shrunk, um, cache), (left, top + 40 + TILE + 6))
        print(name, words, flush=True)
    sheet.save(out, quality=88)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("do", choices=["spots", "run", "page"])
    ap.add_argument("folder", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--cache", type=Path, default=volumes.default_cache())
    a = ap.parse_args()
    a.folder.mkdir(parents=True, exist_ok=True)
    file = a.folder / "spots.json"
    if a.do == "spots":
        there = {s["scroll"]: s for s in json.loads(file.read_text())} if file.exists() else {}
        for name in volumes.SCROLLS:
            if name not in TESTED and name not in there:
                there[name] = spot(name, a.cache)
                print(there[name], flush=True)
                file.write_text(json.dumps([there[n] for n in volumes.SCROLLS if n in there], indent=1))
    elif a.do == "run":
        run(json.loads(file.read_text()), a.folder / "out", a)
    elif a.out is None:
        ap.error("page needs the name of the picture")
    else:
        page(json.loads(file.read_text()), a.folder / "out", a.out, a.cache)


if __name__ == "__main__":
    main()
