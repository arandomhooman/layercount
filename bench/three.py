"""The three sheets of a run at places of the test, against the known surface.

    python three.py BENCH_DIR OUT.jpg PLACE=RUN [PLACE=RUN ...] [--cache DIR]

RUN is the folder of the clicked sheet as the command line writes it (its neighbours RUN_layer-1 and RUN_layer+1 lie beside it).
For every place: above, the scan's XY slice at the height of the click, with the lines of the three sheets and, in white, the known
surface; below, the page of the known surface once for each of them, green where that sheet lies on the known one, orange where it lies on
another, black where it has nothing and dark where the known surface is too unclear to judge (as in gallery.py).
The colours are for the eye, the percentages come from the scorer. Dashes: the slice.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import score
from gallery import GAP, INK, OTHER, RIGHT, SOFT, WIDE, cross, dashes, heights, lines, slice_view, window
from PIL import Image, ImageDraw

from layercount import pictures, volumes
from layercount.surface import read_tifxyz

SHEETS = -1, 0, 1


def case(bench: Path, p: dict, run: Path, offset: float, cache) -> Image.Image:
    k = score.known(bench, p)
    truth = np.load(bench / f"truth/{p['name']}.npz")["truth"]
    ct = volumes.open_volume(volumes.scroll_sources(p["scroll"])[0], cache, 8)
    z = p["seed"][0]
    found, shares = {}, {}
    for n in SHEETS:
        folder = run if n == 0 else run.with_name(f"{run.name}_layer{n:+d}")
        if (folder / "x.tif").exists():
            mesh, step = read_tifxyz(folder)
            found[n] = mesh, float(step)
        c = score.lookup(k, *found[n], p["seed"]) if n in found else score.NOTHING
        shares[n] = score.measure(k, c, offset)
        print(p["name"], n, {q: shares[n][q] for q in ("right", "other", "missing", "starts")}, flush=True)

    # the slice: the known surface's line runs from left to right and fills the width
    known = pictures.crossing(np.where(k.window, truth, np.nan), z + 0.5)
    points = known.reshape(-1, 2)
    direction = np.linalg.svd(points - points.mean(0), full_matrices=False)[2][0]
    direction = direction if direction[1] >= 0 else -direction
    down = np.array([direction[1], -direction[0]])
    along, across = points @ direction, points @ down
    middle = direction * (along.min() + along.max()) / 2 + down * (across.min() + across.max()) / 2
    scale = WIDE / ((p["window_mm"] + 0.5) * 1000 / p["um"])
    high = int(min(np.ptp(across) * scale + 150, 560))
    lo = np.maximum(points.min(0).astype(int) - 40, 0)
    grey = pictures.plane(ct, z, lo, points.max(0).astype(int) + 40)
    view, M = slice_view(
        ct, z, middle, float(np.arctan2(direction[0], direction[1])), scale, high, np.percentile(grey[grey > 0], [1, 99])
    )
    d = ImageDraw.Draw(view)
    lines(d, M, known, (255, 255, 255), 2)
    for n in sorted(found, key=abs, reverse=True):
        lines(d, M, pictures.crossing(found[n][0], z + 0.5, found[n][1]), pictures.LINES[n], 3)
    x, y = M @ (p["seed"][2] + 0.5, p["seed"][1] + 0.5, 1.0)
    d.ellipse((x - 14, y - 14, x + 14, y + 14), outline=(255, 255, 255), width=3)

    # the maps
    r, c = np.nonzero(k.window)
    box = (r.min(), r.max() + 1), (c.min(), c.max() + 1)
    judged, inside = np.zeros(k.shape, bool), np.zeros(k.shape, bool)
    judged[tuple(k.at[k.inner & k.clear].T)] = True
    inside[tuple(k.at[k.inner].T)] = True
    w = (WIDE - 2 * GAP) // 3
    wide = box[1][1] - box[1][0]
    tall = round(w * (box[0][1] - box[0][0]) / wide)
    corner = np.array([box[1][0], box[0][0]])
    title, head = 50, 44
    page = Image.new("RGB", (WIDE, title + high + head + tall), "white")
    d = ImageDraw.Draw(page)
    big, small = pictures.font(32), pictures.font(25)
    best = max(SHEETS, key=lambda n: shares[n]["right"])
    share = shares[best]["right"]
    says = f"{best:+d} has most of the right sheet" if share > 0.7 else f"{best:+d} has more of the right sheet, but far from all" if share > 0.4 else "none of the three is the right sheet"
    d.text((0, 4), f"PHerc. {p['scroll']}: {says}", fill=INK, font=big)
    page.paste(view, (0, title))
    for i, n in enumerate(SHEETS):
        at = i * (w + GAP)
        d.rectangle((at, title + high + 12, at + 26, title + high + 34), fill=pictures.LINES[n])
        words = f"{n:+d}" if n else "0 (the click)"
        d.text((at + 36, title + high + 8), f"{words}: {shares[n]['right']:.0%} right, {shares[n]['other']:.0%} on another", fill=INK, font=small)
        colour = np.zeros((*k.shape, 3), np.uint8) + 12
        if n in found:
            h = heights(k, {"p": found[n][0], "step": found[n][1]}, p["seed"])
            there, off = ~np.isnan(h) & inside, np.abs(h - offset) > score.TOL
            colour[there & ~off], colour[there & off] = RIGHT, OTHER
            colour[there & ~judged] //= 3
        flat = Image.fromarray(window(colour, box)).resize((w, tall), Image.NEAREST)
        dashes(ImageDraw.Draw(flat), truth, z + 0.5, corner, w / wide)
        cross(ImageDraw.Draw(flat), (k.at[k.middle][::-1] + 0.5 - corner) * w / wide)
        page.paste(flat, (at, title + high + head))
    return page


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("runs", nargs="+", metavar="PLACE=RUN")
    ap.add_argument("--cache", type=Path, default=None)
    a = ap.parse_args()
    places = {p["name"]: p for p in json.loads((a.bench / "places.json").read_text())}
    offsets = json.loads(Path(__file__).with_name("scores.json").read_text())["offsets"]  # layercount's usual ones in the test
    pages = []
    for name, run in (v.split("=", 1) for v in a.runs):
        pages.append(case(a.bench, places[name], Path(run), offsets[f"ours {places[name]['scroll']}"], a.cache))
    foot = 44
    page = Image.new("RGB", (WIDE, sum(v.height + 30 for v in pages) + foot), "white")
    y = 0
    for v in pages:
        page.paste(v, (0, y))
        y += v.height + 30
    d, small, x = ImageDraw.Draw(page), pictures.font(23), 0
    for colour, words in (
        (RIGHT, "on the right sheet"),
        (OTHER, "on another sheet"),
        (tuple(v // 3 for v in OTHER), "dark: unclear"),
        ((12, 12, 12), "nothing"),
        (None, "white line: the right sheet; ring, cross: the click; dashes: the slice"),
    ):
        if colour:
            d.rectangle((x, y + 8, x + 34, y + 26), fill=colour)
            x += 44
        d.text((x, y + 4), words, fill=SOFT, font=small)
        x += d.textlength(words, font=small) + 36
    page.save(a.out, quality=88)
    print(a.out, page.size)


if __name__ == "__main__":
    main()
