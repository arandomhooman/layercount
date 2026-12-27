"""Runs a method at the places of the test.

    python run.py BENCH_DIR ours [PLACE ...]                              layercount
    python run.py BENCH_DIR grow --vc3d PATH/AppRun [PLACE ...]           GrowPatch, the tracer of VC3D (vc_grow_seg_from_seed)
    python run.py BENCH_DIR growanchor --vc3d PATH/AppRun [PLACE ...]     the same with one node held at the seed (seed_anchor_xyz)
    python run.py BENCH_DIR growlock --vc3d PATH/AppRun [PLACE ...]       with its merger lock (merger_lock_enable)
    python run.py BENCH_DIR growlockanchor --vc3d PATH/AppRun [PLACE ...] with both

BENCH_DIR/places.json lists the places. BENCH_DIR/METHOD/PLACE.npz gets the surface: p (3, H, W) positions z, y, x with NaN gaps, step
(voxels between its nodes), minutes, made_with (the settings). Places that are there already are left alone, so a broken run can be started
again; if they were made with other settings, the run refuses.

What runs out of time or finds no sheet to follow counts as empty, and so does a crash of layercount. When GrowPatch ends with an error or
leaves no surface, the place gets no file and the run ends with exit code 1: that is a mistake in the set-up, not a bad result.

Every method gets the same seed and the same surface prediction. Beyond that layercount reads the scan itself, and GrowPatch the normal
grids that the organisers publish with the prediction. GrowPatch gets no limits in x, y or z: a patch that touches one stops growing on
every side (ScrollPrize/villa issue 2104). The settings are those of the test with its windows of 20 mm; a place with another window_mm
gets as many more passes or generations as it is wider, and time for the larger area.

PATH is an unpacked VC3D for Linux (./VC3D-....AppImage --appimage-extract); a path to vc_grow_seg_from_seed itself works too.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from layercount import __version__, volumes
from layercount.cli import LOST
from layercount.surface import read_tifxyz

WINDOW = 20.0  # mm, that of the test
OUR_MINUTES = 45
GROW = {
    "mode": "seed",
    "step_size": 20,
    "generations": 75,
    "min_area_cm": 0.0,
    "cache_size": 4e9,
    "rng_seed": 1,
}
METHODS = ["ours", "grow", "growanchor", "growlock", "growlockanchor"]
NOTHING = np.full((3, 2, 2), np.nan, np.float32), 4.0


class Broken(RuntimeError):
    """A program ended with an error, which says nothing about how well it follows a sheet"""


def on_face(faces: volumes.Volume, p, reach: int = 12) -> np.ndarray:
    """The voxel of a predicted face nearest to a point (z, y, x)"""
    p = np.asarray(p, float)
    lo = (p - reach).astype(int) // volumes.BLOCK * volumes.BLOCK
    hi = (p + reach).astype(int) // volumes.BLOCK * volumes.BLOCK + volumes.BLOCK
    q = np.argwhere(faces.read(lo, hi) >= 128) + lo
    d = np.linalg.norm(q - p, axis=1)
    if not len(d) or d.min() > reach:
        raise SystemExit(f"no predicted face within {reach} voxels of {p.tolist()}")
    return q[d.argmin()]


def settings_of(place: dict, a) -> dict:
    """What a surface is made with, apart from seed and folders"""
    wider = place["window_mm"] / WINDOW
    if a.method == "ours":
        window = {} if wider == 1 else {"size": place["window_mm"] + 2, "passes": round(9 * wider)}
        return {"layercount": __version__, "minutes": OUR_MINUTES * wider**2} | window
    out = GROW | {
        "generations": round(GROW["generations"] * wider),
        "rng_seed": a.rng_seed,
        "time_limit_s": a.minutes * 60 * wider**2,
    }
    if "lock" in a.method:
        out["merger_lock_enable"] = True
    if "anchor" in a.method:
        out["seed_anchor_xyz"] = "the seed"
    return out


def grow(place: dict, a, settings: dict) -> tuple[np.ndarray, float]:
    """GrowPatch from the seed, moved onto the nearest voxel of a predicted face"""
    url = volumes.scroll_sources(place["scroll"])[1].removesuffix(volumes.FAST)
    seed = [int(v) for v in on_face(volumes.open_volume(url + volumes.FAST, a.cache), place["seed"])[::-1]]
    work = a.bench / "work" / a.method / place["name"]
    # VC3D fetches what it needs of the normal grids itself, but only into a folder named like this
    host, path = url.removeprefix("https://").split("/", 1)
    grids = (a.bench / "work" / "s3" / host.split(".")[0] / f"{path}.normal-grids").resolve()
    for d in (work, grids):
        d.mkdir(parents=True, exist_ok=True)
    pointer = grids / "normal-grids-remote.json"
    if not pointer.exists():
        new = pointer.with_name(f"{place['name']}.new")
        new.write_text(json.dumps({"url": url + ".normal-grids"}))
        new.replace(pointer)
    more = {"normal_grid_path": str(grids), "thread_limit": a.threads, "voxelsize": place["um"]}
    if "seed_anchor_xyz" in settings:
        more["seed_anchor_xyz"] = seed
    (work / "settings.json").write_text(json.dumps(settings | more, indent=1))
    command = [str(a.vc3d)] + ([] if a.vc3d.name.startswith("vc_grow") else ["vc_grow_seg_from_seed"])
    command += ["-v", url + ".zarr", "-p", str(work / "settings.json"), "-t", str(work), "--segment-name", place["name"]]
    command += ["--rng-seed", str(settings["rng_seed"]), "--seed", *map(str, seed)]
    env = os.environ | {"VC_GRID_CACHE_BYTES": str(4 << 30), "VC_NORMAL_GRID_RANGE_READS": "1", "QT_QPA_PLATFORM": "offscreen"}
    (work / "x.tif").unlink(missing_ok=True)
    with open(work / "log.txt", "w") as log:
        try:
            limit = settings["time_limit_s"] + 900
            code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, env=env, timeout=limit).returncode
        except subprocess.TimeoutExpired:
            return NOTHING
    if code or not (work / "x.tif").exists():
        said = (work / "log.txt").read_text(errors="replace").strip().splitlines()
        raise Broken(f"exit code {code}, {next((s for s in said[::-1] if 'ERROR' in s), said[-1] if said else 'no message')}")
    return read_tifxyz(work)


def ours(place: dict, a, settings: dict) -> tuple[np.ndarray, float]:
    """The command line as it comes, without the neighbouring sheets"""
    out = a.bench / "work" / "ours" / place["name"]
    command = [
        "layercount",
        "--scroll",
        place["scroll"],
        "--seed",
        *(str(v) for v in place["seed"][::-1]),
        "--out",
        str(out.parent),
    ]
    command += ["--name", place["name"], "--threads", str(a.threads), "--cache", str(a.cache)]
    command += ["--layers", "0", "0"]  # the test counts the clicked sheet alone, and its minutes
    if "size" in settings:
        command += ["--size", *[str(settings["size"])] * 2, "--passes", str(settings["passes"])]
    try:
        code = subprocess.run(command, timeout=settings["minutes"] * 60).returncode
    except subprocess.TimeoutExpired:
        return NOTHING
    if code not in (0, LOST):
        print(
            f"{place['name']}: layercount broke off (exit code {code}, see above). COUNTS AS EMPTY; delete the file to try again",
            flush=True,
        )
    return NOTHING if code else read_tifxyz(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("bench", type=Path)
    ap.add_argument("method", choices=METHODS)
    ap.add_argument("only", nargs="*", metavar="PLACE")
    ap.add_argument("--vc3d", type=Path)
    ap.add_argument("--minutes", type=float, default=60, help="time limit for one GrowPatch surface")
    ap.add_argument("--rng-seed", type=int, default=GROW["rng_seed"], help="GrowPatch adds a little chance; the test uses 1")
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=2, help="places at a time")
    ap.add_argument("--cache", type=Path, default=volumes.default_cache())
    a = ap.parse_args()
    if a.method != "ours" and not a.vc3d:
        ap.error("--vc3d is needed for GrowPatch")
    places = {p["name"]: p for p in json.loads((a.bench / "places.json").read_text())}
    if unknown := set(a.only) - set(places):
        ap.error(f"not in places.json: {' '.join(sorted(unknown))}")
    folder = a.bench / a.method
    folder.mkdir(parents=True, exist_ok=True)
    todo, there, broken = [], 0, []
    for name in a.only or places:
        settings = settings_of(places[name], a)
        if (folder / f"{name}.npz").exists():
            made = json.loads(str(np.load(folder / f"{name}.npz")["made_with"]))
            if made != settings:
                ap.error(f"{folder / name}.npz was made with other settings ({made}); move the folder away first")
            there += 1
        else:
            todo.append((places[name], settings))
    print(f"{a.method}: {there} places are there already and left alone, {len(todo)} to do", flush=True)

    def one(job):
        place, settings = job
        t = time.time()
        try:
            p, step = (ours if a.method == "ours" else grow)(place, a, settings)
        except Broken as e:
            print(f"{place['name']}: BROKEN OFF, no result: {e}", flush=True)
            broken.append(place["name"])
            return
        minutes = (time.time() - t) / 60
        file = folder / f"{place['name']}.npz"
        np.savez_compressed(file, p=np.asarray(p, np.float32), step=step, minutes=minutes, made_with=json.dumps(settings))
        print(f"{place['name']}: {np.isfinite(p[0]).sum()} nodes, {minutes:.1f} min", flush=True)

    with ThreadPoolExecutor(a.jobs) as pool:
        list(pool.map(one, todo))
    if broken:
        raise SystemExit(f"no result, because the program broke off: {' '.join(sorted(broken))}")


if __name__ == "__main__":
    main()
