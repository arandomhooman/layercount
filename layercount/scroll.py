"""The command line layercount-windings: relative windings for a whole scroll, without anybody placing a point. layercount-windings --help"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from scipy import ndimage

from . import __version__, cli, volumes, windings
from .surface import Lost

SIDE = 10 * volumes.BLOCK  # voxels, the squares that the places are drawn from
FACES, PARALLEL = 0.05, 0.5  # a square has to show at least this share of predicted faces, running at least this parallel
WINDOW, REACH, PASSES, HALF = 8.0, 2.0, 2, 48  # what unroll() does at every place: as in the test that counts windings


def arguments(argv=None):
    ap = argparse.ArgumentParser(
        prog="layercount-windings",
        description="Numbers the layers in many small windows all over a scroll and writes pairs of points on neighbouring sheets with relative "
        "winding numbers, in the form of the relative_windings.json that the spiral fit takes. The places are drawn by a rule: at even heights, "
        "from squares of 640 voxels that lie in the scan and in which the predicted surfaces run side by side, the predicted face "
        "nearest to the middle. A run that was stopped goes on where it was. All positions are in voxels of the full-size scan.",
        epilog="example: layercount-windings --scroll 0332 --out 0332.json",
    )
    cli.scan_options(ap)
    ap.add_argument(
        "--out",
        type=Path,
        required=True,
        help="the file to write; beside it a .jsonl with every window by itself, its chains still whole",
    )
    ap.add_argument("--windows", type=int, default=120, help="how many places (120)")
    ap.add_argument("--heights", type=int, default=12, help="at how many heights (12)")
    ap.add_argument("--between", type=int, nargs=2, metavar="Z", help="only between these two heights, in voxels")
    ap.add_argument("--away", type=float, default=3.0, help="mm that a place is away from the scroll's axis at least (3)")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="windows at a time")
    ap.add_argument("--threads", type=int, default=2, help="for each of them (2)")
    a = ap.parse_args(argv)
    cli.check_scan(ap, a)
    return a


def parallel(faces: np.ndarray) -> float:
    """How nearly parallel the faces in a slice run, from 0 (every which way) to 1: the coherence of the structure tensor"""
    gy, gx = np.gradient(ndimage.gaussian_filter(faces.astype(np.float32), 2))
    a, b, c = (float((u * v).sum()) for u, v in ((gx, gx), (gy, gy), (gx, gy)))
    return float(np.hypot(a - b, 2 * c) / max(a + b, 1e-9))


def begin(ct: str, faces: str, cache: Path, threads: int) -> None:
    """In every process of the pool: opens the two volumes"""
    import numba

    numba.set_num_threads(threads)
    begin.volumes = [volumes.open_volume(v, cache, 4) for v in (ct, faces)]


def places(job) -> list[list[int]]:
    """Up to `many` points (z, y, x) in the slice at one height, from squares in random order"""
    z, centre, many, away, side = job
    ct, faces = begin.volumes
    lo = z // volumes.BLOCK * volumes.BLOCK
    corners = [
        (y, x)
        for y in range(0, faces.shape[1] - side + 1, side)
        for x in range(0, faces.shape[2] - side + 1, side)
        if np.hypot(y + side / 2 - centre[0], x + side / 2 - centre[1]) >= away
    ]
    out = []
    for i in np.random.default_rng(z).permutation(len(corners)):
        if len(out) == many:
            break
        y, x = corners[i]
        box = (lo, y, x), (lo + volumes.BLOCK, y + side, x + side)
        m = faces.read(*box)[z - lo] >= 128
        if m.mean() >= FACES and parallel(m) >= PARALLEL and (ct.read(*box)[z - lo] > 0).mean() > 0.99:
            at = np.argwhere(m)
            at = at[((at - side / 2) ** 2).sum(1).argmin()]
            out.append([z, y + int(at[0]), x + int(at[1])])
    return out


def window(job) -> dict:
    """The chains around one place"""
    from .grow import facing, unroll

    seed, centre, um = job
    start = time.time()
    out = {"seed_zyx": seed, "centre_yx": centre, "chains": [], "note": ""}
    for wait in (20, 60, 180, 0):
        try:
            r = unroll(*begin.volumes, seed, um, (WINDOW, WINDOW), HALF, REACH, PASSES, centre, log=lambda *_: None)
            front = facing(r.mesh, seed, centre)
            if front < cli.ON_EDGE:
                out["note"] = "the sheets stand on edge as seen from the axis: which way is outwards isn't sure"
            else:
                out["chains"] = [c.round(2).tolist() for c in windings.chains(r, um)]
            break
        except Lost as e:
            out["note"] = str(e)
            break
        except (OSError, sqlite3.Error):  # the web or the disk: again, and in the end the run stops
            if not wait:
                raise
            time.sleep(wait)
    return out | {"seconds": round(time.time() - start, 1)}


def in_full_size(w: dict, shrunk: int) -> dict:
    """What window() gives, with its positions in voxels of the full-size scan"""
    return w | {
        "seed_zyx": [v * shrunk for v in w["seed_zyx"]],
        "centre_yx": [v * shrunk for v in w["centre_yx"]],
        "chains": [[[round(v * shrunk, 2) for v in q[:3]] + q[3:] for q in c] for c in w["chains"]],
    }


def done_before(lines: Path, head: dict) -> list[dict]:
    """The windows of a run that was stopped. They have to come from the same scan, axis and program"""
    if not lines.exists():
        lines.write_text(json.dumps(head) + "\n", encoding="utf-8")
        return []
    kept = []
    for text in lines.read_text(encoding="utf-8").splitlines():
        try:
            kept.append(json.loads(text))
        except json.JSONDecodeError:  # a line that wasn't finished when the run was stopped
            break
    if not kept or kept[0] != head:
        raise OSError(f"{lines} was made from another scan or axis, or with another version: take another --out, or delete it")
    lines.write_text("".join(json.dumps(w) + "\n" for w in kept), encoding="utf-8")
    return kept[1:]


def main(argv=None) -> None:
    a = arguments(argv)
    try:
        run(a)
    except OSError as e:
        sys.exit(f"layercount-windings: {e}")


def run(a) -> None:
    for k in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[k] = str(a.threads)  # for the processes of the pool
    ct, faces, um, shrunk = cli.sources(a)
    cache = a.cache or volumes.default_cache()
    shape = volumes.open_volume(ct, cache, 1).shape
    axis, source = cli.whole_axis(a, cache, um, shape, shrunk)
    if source == cli.GUESS:
        raise OSError(
            "the scroll's axis isn't known, and without it the windings could count the wrong way round. Give it as --umbilicus FILE, the "
            "umbilicus.json that the spiral fit needs as well, or as --centre X Y"
        )
    print(f"scan {' x '.join(map(str, shape))} voxels of {um} um, the scroll's axis: {source}", flush=True)
    if a.centre:
        print(
            "--centre stands for the axis at every height. Where the scroll's middle wanders, windows near it could count the wrong way round: "
            "--umbilicus is safer, or a few heights at a time (--between)",
            flush=True,
        )
    low, high = axis[0, 0], axis[-1, 0]
    first, last = sorted(v / shrunk for v in a.between) if a.between else (max(low, 0), min(high, shape[0] - 1))
    if first < low or last > high:
        ends = f"z {math.ceil(low * shrunk)} to {math.floor(high * shrunk)}"
        raise OSError(f"the scroll's axis is only known from {ends}: --between has to lie in there")
    heights = np.linspace(first, last, a.heights + 2)[1:-1].round().astype(int).tolist()
    many = [len(v) for v in np.array_split(np.arange(a.windows), a.heights)]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    lines = a.out.with_suffix(".jsonl")
    head = {"made_by": f"layercount {__version__}", "scan": str(ct), "faces": str(faces), "window": [WINDOW, HALF, REACH, PASSES]}
    done = done_before(lines, head | {"axis": hashlib.sha256(np.round(axis, 1).tobytes()).hexdigest()[:16]})
    with ProcessPoolExecutor(a.jobs, get_context("spawn"), begin, (ct, faces, cache, a.threads)) as pool:
        at = {z: volumes.axis_at(axis, z) for z in heights}
        found = pool.map(places, [(z, at[z], n, a.away * 1000 / um, SIDE) for z, n in zip(heights, many)])
        level = [s for some in found for s in some]
        seeds = [[v * shrunk for v in s] for s in level]
        left = [s for s, full in zip(level, seeds) if full not in [w["seed_zyx"] for w in done]]
        print(f"{len(seeds)} places at {len(heights)} heights, {len(seeds) - len(left)} of them done before", flush=True)
        runs = [pool.submit(window, (s, at[s[0]], um)) for s in left]
        for n, r in enumerate(as_completed(runs), 1):
            try:
                w = in_full_size(r.result(), shrunk)
            except BaseException:
                pool.shutdown(cancel_futures=True)  # not all the windows that still wait
                raise
            done.append(w)
            with lines.open("a", encoding="utf-8") as f:
                f.write(json.dumps(w) + "\n")
            z, y, x = w["seed_zyx"]
            print(f"{n} of {len(left)}: x {x}, y {y}, z {z}: {w['note'] or len(w['chains'])}", flush=True)
    done = sorted((w for w in done if w["seed_zyx"] in seeds), key=lambda w: seeds.index(w["seed_zyx"]))
    pairs = windings.steps([np.array(c) for w in done for c in w["chains"]])
    name = volumes.scroll_name(a.scroll) if a.scroll else a.out.stem
    a.out.write_text(json.dumps(windings.point_collections(pairs, name), indent=1), encoding="utf-8")
    print(f"{a.out}: {len(pairs)} pairs of points on neighbouring sheets, from {sum(bool(w['chains']) for w in done)} windows")


if __name__ == "__main__":
    main()
