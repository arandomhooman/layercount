"""Do the numbers count right? Pairs of points whose difference in windings is known.

    python pairs.py make WRAPS_DIR OUT.json [--each 8]            pairs from published windings: a point of one, the nearest of the next
    python pairs.py lines LINES_DIR OUT.json --scroll 0332        chains from lines that somebody traced several times around a scroll
    python pairs.py run PAIRS.json OUT.csv --scroll Paris4        number the layers around every pair and read both points
    python pairs.py run PAIRS.json OUT.csv --scroll Paris4 --whole     every hand-placed chain once, from its middle point: all its pairs
    python pairs.py table OUT.csv [--others FILE.csv]             the shares, with 95 % ranges from drawing whole groups of pairs

--scroll knows where the scan is and, unless --umbilicus names a file, the published axis of the scroll. Positions in PAIRS.json are in
voxels of the level that is read, as in the organisers' spiral datasets: for scans finer than 5 um a quarter of the full size.

For a pair A, B the tool gets A as its seed, unrolls a small window there and numbers all layers in the slab. The level of a point is read
between the two numbered faces around it, in the nearest column of the slab that has faces on both sides of the point (at most 24 voxels
away). The pair is right if the difference of the two levels rounds to the known difference of windings, and not covered if a level is missing.
With --whole the points of a chain within 48 voxels of its middle one are read from one numbering, as far as a slab reaches.
How sure the numbering is there: `broken` is the largest share of broken rules at the four faces used, `agree` the smallest number of
columns around (of eight) that show the same layer at the same depth.
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

NEAR = 24.0  # voxels
APART = 0, 12, 20, 32, 45, np.inf  # voxels, for the shares by distance
COLUMNS = "group windings az ay ax bz by bx level_a level_b difference off broken agree seconds note".split()


def level(s, U: np.ndarray, broken: np.ndarray, agree: np.ndarray, q: np.ndarray) -> tuple[float, float, float, float]:
    """(where a point (z, y, x) lies among the numbered layers of a slab, how far off the column it was read in is; of the two faces around
    it the larger share of broken rules and the smaller agreement)"""
    from layercount.slab import CELL

    P, N = (v[:, ::CELL, ::CELL] for v in s.frame())
    X = s.X[::CELL, ::CELL]
    r = q[:, None, None] - P
    up = (r * N).sum(0)
    side = np.sqrt(np.maximum((r * r).sum(0) - up**2, 0))
    side = np.where(np.isfinite(side) & (np.abs(up) < s.half), side, np.inf)
    for f in np.argsort(side, axis=None)[:200]:
        i, j = np.unravel_index(f, side.shape)
        if side[i, j] > NEAR:
            break
        k = s.half - up[i, j]
        ok = np.isfinite(U[i, j])
        if ok.sum() > 1 and X[i, j][ok].min() <= k <= X[i, j][ok].max():
            o = np.argsort(X[i, j][ok])
            x, u, b, g = (v[i, j][ok][o] for v in (X, U, broken, agree))
            m = int(np.clip(np.searchsorted(x, k), 1, len(x) - 1))
            return float(np.interp(k, x, u)), float(side[i, j]), float(b[m - 1 : m + 1].max()), float(g[m - 1 : m + 1].min())
    return (np.nan,) * 4


def work(job):
    """One start, the points that are read from its numbering, and the rows of all their pairs"""
    import numba

    from layercount import volumes, windings
    from layercount.grow import unroll

    group, sources, um, cache, a = job
    numba.set_num_threads(a["threads"])
    if "volumes" not in work.__dict__:
        work.volumes = [volumes.open_volume(v, cache, 4) for v in sources]
    ct, faces = work.volumes
    seed, points = np.array(group["seed"], float), np.array(group["points"], float)
    start, note, read = time.time(), "", [(np.nan,) * 4] * len(points)
    half = max(48, int(np.ceil(np.linalg.norm(points - seed, axis=1).max())) + 16) if not a["whole"] else 48
    for wait in (20, 60, 180, 0):
        try:
            r = unroll(
                ct, faces, seed, um, (a["window"],) * 2, half, a["reach"], a["passes"], group.get("centre"), log=lambda *_: None
            )
            g = windings.agreeing(r)
            read = [level(r.slab, r.numbers, r.broken, g, q) for q in points]
        except (
            OSError,
            sqlite3.Error,
            MemoryError,
        ):  # the network or the machine, not the pair: again, and in the end the run stops
            if not wait:
                raise
            time.sleep(wait)
            continue
        except (
            Exception
        ) as e:  # not covered. "Lost" is the tool giving up; anything else is a fault of the program, and `table` says so
            note = f"{type(e).__name__}: {e}"[:100]
        break
    seconds, rows = round(time.time() - start, 1), []
    for i in range(len(points)):
        for j in range(i + 1, len(points)):
            (la, oa, ba, ga), (lb, ob, bb, gb) = read[i], read[j]
            row = dict(
                group=group["group"], windings=group["winds"][j] - group["winds"][i], a=points[i].tolist(), b=points[j].tolist()
            )
            row |= dict(
                la=la, lb=lb, d=lb - la, off=max(oa, ob), broken=max(ba, bb), agree=min(ga, gb), seconds=seconds, note=note
            )
            rows.append(row)
    return rows


def make(wraps: Path, each: int, least: float = 8.0, most: float = 80.0) -> list[dict]:
    """Pairs from published windings: folders of tifxyz named SCROLL_wNNN..., numbered from the scroll's centre outwards"""
    import re

    import tifffile
    from scipy.spatial import cKDTree

    found = {}
    for d in sorted(wraps.iterdir()):
        m = re.match(r"(\w+?)_w(\d+)", d.name)
        if not m or not (d / "x.tif").exists():
            continue
        p = np.stack([tifffile.imread(d / f"{c}.tif") for c in "zyx"]).astype(np.float64)
        p[:, ~(p > 0).all(0)] = np.nan
        found.setdefault((m[1], int(m[2])), []).append(p)
    rng, out = np.random.default_rng(0), []
    for (scroll, w), surfaces in sorted(found.items()):
        further = next((v for v in (w + 1, w + 2) if (scroll, v) in found), None)
        if further is None:
            continue
        p = surfaces[0]
        inside = ~np.isnan(p[0])
        inside[1:-1, 1:-1] &= ~np.isnan(p[0, 2:, 1:-1] + p[0, :-2, 1:-1] + p[0, 1:-1, 2:] + p[0, 1:-1, :-2])
        nodes = p[:, inside].T
        q = np.concatenate([v.reshape(3, -1).T for v in found[scroll, further]])
        tree = cKDTree(q := q[~np.isnan(q[:, 0])])
        got = 0
        for i in rng.permutation(len(nodes))[: 40 * each]:
            dist, j = tree.query(nodes[i])
            if least <= dist < most and got < each:
                out.append(
                    dict(group=f"{scroll}_w{w:03d}", windings=further - w, a=nodes[i].round(2).tolist(), b=q[j].round(2).tolist())
                )
                got += 1
    return out


def human(path: Path) -> list[dict]:
    """The Vesuvius Challenge's relative_windings.json: chains of points, with the winding of each; neighbours in a chain make a pair"""
    out = []
    for name, c in json.loads(path.read_text())["collections"].items():
        points = [q for _, q in sorted(c["points"].items(), key=lambda v: int(v[0]))]
        for a, b in zip(points[:-1], points[1:]):
            if abs(b["wind_a"] - a["wind_a"]) == 1:
                out.append(dict(group=name, windings=b["wind_a"] - a["wind_a"], a=a["p"][::-1], b=b["p"][::-1]))
    return out


def chains(path: Path, reach: float = 48.0) -> list[dict]:
    """The same chains whole: the middle point of each as the start, and its points within reach of it"""
    out = []
    for name, c in json.loads(path.read_text())["collections"].items():
        points = [q for _, q in sorted(c["points"].items(), key=lambda v: int(v[0]))]
        if len(points) > 1:
            seed = np.array(points[len(points) // 2]["p"][::-1])
            near = [q for q in points if np.linalg.norm(np.array(q["p"][::-1]) - seed) <= reach]
            if len(near) > 1:
                out.append(
                    dict(group=name, seed=seed.tolist(), points=[q["p"][::-1] for q in near], winds=[q["wind_a"] for q in near])
                )
    return out


def lines(folder: Path, axis: np.ndarray, shrunk: int, rays: int) -> dict:
    """Chains, in the form of relative_windings.json, from lines traced along one sheet several times around the scroll (VC3D's fibre files,
    x, y, z in voxels of the full-size scan). A sheet that comes round again is one winding further. So the points in which a line crosses a
    ray from the axis, one for every turn, are a chain, numbered from the inside. Of `rays` rays, evenly spread, those are left out that a
    line crosses more than once in the same turn, because it folds back there.
    Lines with the same number of points are cuts through one surface at other heights (so it is in PHerc. 0332: 51 lines, two surfaces) and
    not independent of each other. A chain's name begins with its surface and ray, and `table` draws all chains with the same beginning together"""
    out, folded, surfaces = {}, 0, {}
    for file in sorted(folder.glob("*.json")):
        p = np.array(json.loads(file.read_text())["line_points"], float)[:, ::-1] / shrunk
        y, x = (p[:, k] - np.interp(p[:, 0], axis[:, 0], axis[:, k]) for k in (1, 2))
        angle, radius = np.unwrap(np.arctan2(y, x)) / (2 * np.pi), np.hypot(y, x)
        surface = surfaces.setdefault(len(p), len(surfaces) + 1)
        for ray in range(rays):
            u = angle - (ray + 0.5) / rays
            i = np.flatnonzero(np.diff(np.floor(u)))
            turn = np.maximum(np.floor(u[i]), np.floor(u[i + 1]))
            at = ((turn - u[i]) / (u[i + 1] - u[i]))[:, None]
            points, r = p[i] * (1 - at) + p[i + 1] * at, radius[i]
            if len(set(turn)) < len(turn):
                folded += 1
                continue
            order = np.argsort(r)
            if len(i) < 2 or not np.isin(np.diff(turn[order]), (-1, 1)).all() or len(set(np.diff(turn[order]))) > 1:
                continue  # a single turn; or the radius doesn't grow from turn to turn, so the line isn't what it should be
            out[f"s{surface}r{ray} {file.stem}"] = {
                "points": {str(n): {"p": points[k][::-1].round(2).tolist(), "wind_a": n} for n, k in enumerate(order)}
            }
    print(f"{len(out)} chains on {len(surfaces)} surfaces; left out: {folded} rays where a line folds back")
    return {"vc_pointcollections_json_version": "1", "collections": out}


def with_centres(starts: list[dict], axis: np.ndarray) -> list[dict]:
    """Adds the scroll's axis (y, x) at the height of every start: it says which side of a sheet is the front"""
    from layercount import volumes

    return [dict(p, centre=volumes.axis_at(axis, p["seed"][0])) for p in starts]


def place(row: dict) -> tuple:
    """Where a pair is, to find it in another file"""
    return tuple(round(float(row[k]), 2) for k in ("az", "ay", "ax", "bz", "by", "bx"))


def share(rows: list[dict], right: np.ndarray, which: np.ndarray) -> str:
    """Right ones among some of the pairs, with the 95 % range when whole groups are drawn at random (chains whose names have the
    same first word)"""
    _, g = np.unique([r["group"].split()[0] for r in rows], return_inverse=True)
    good, all_ = (np.bincount(g, v, g.max() + 1) for v in (right & which, which))
    draw = np.random.default_rng(0).integers(0, len(good), (4000, len(good)))
    lo, hi = np.percentile(good[draw].sum(1) / np.maximum(all_[draw].sum(1), 1), [2.5, 97.5])
    return f"{good.sum():.0f} of {all_.sum():.0f} = {good.sum() / max(all_.sum(), 1):.1%} (95 % range {lo:.1%} to {hi:.1%})"


def lead(rows: list[dict], right: np.ndarray, other: np.ndarray, which: np.ndarray) -> str:
    """How many points more one reading gets right than another one of the same pairs, drawn like the share"""
    _, g = np.unique([r["group"].split()[0] for r in rows], return_inverse=True)
    more, all_ = (np.bincount(g, v, g.max() + 1) for v in (which * (right.astype(int) - other), which))
    draw = np.random.default_rng(0).integers(0, len(all_), (4000, len(all_)))
    lo, hi = np.percentile(100 * more[draw].sum(1) / np.maximum(all_[draw].sum(1), 1), [2.5, 97.5])
    return f"{100 * more.sum() / max(all_.sum(), 1):+.1f} points (95 % range {lo:+.1f} to {hi:+.1f})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    q = sub.add_parser("make")
    q.add_argument("wraps", type=Path)
    q.add_argument("out", type=Path)
    q.add_argument("--each", type=int, default=8)
    q = sub.add_parser("lines")
    q.add_argument("folder", type=Path)
    q.add_argument("out", type=Path)
    q.add_argument("--scroll", required=True)
    q.add_argument("--rays", type=int, default=8)
    q.add_argument("--cache", type=Path)
    q = sub.add_parser("run")
    q.add_argument("pairs", type=Path)
    q.add_argument("out", type=Path)
    q.add_argument("--scroll", required=True)
    q.add_argument("--umbilicus", type=Path)
    q.add_argument("--window", type=float, default=5.0, help="mm")
    q.add_argument("--reach", type=float, default=2.0, help="mm")
    q.add_argument("--passes", type=int, default=2)
    q.add_argument("--first", type=int, default=0, help="only so many pairs, evenly spread")
    q.add_argument("--whole", action="store_true", help="every chain of relative_windings.json once, from its middle point")
    q.add_argument("--jobs", type=int, default=2)
    q.add_argument("--threads", type=int, default=2)
    q.add_argument("--cache", type=Path)
    q = sub.add_parser("table")
    q.add_argument("results", type=Path)
    q.add_argument(
        "--others", type=Path, help="readings of the same pairs by others: az ... bx and columns NAME_d with the difference"
    )
    q.add_argument("--apart", type=float, nargs="+", default=APART, help="voxels, the limits for the shares by distance")
    a = ap.parse_args()
    if a.do == "make":
        pairs = make(a.wraps, a.each)
        a.out.write_text(json.dumps(pairs, indent=0))
        print(len(pairs), "pairs")
    elif a.do == "lines":
        from layercount import volumes

        axis = volumes.scroll_axis(a.scroll, a.cache or volumes.default_cache())
        a.out.write_text(json.dumps(lines(a.folder, axis, volumes.shrunk(a.scroll), a.rays), indent=1))
    elif a.do == "run":
        from layercount import volumes

        raw = json.loads(a.pairs.read_text())
        *sources, um = volumes.scroll_sources(a.scroll)
        if a.umbilicus:
            axis = volumes.read_axis(a.umbilicus.read_text(encoding="utf-8"), um)
        else:
            axis = volumes.scroll_axis(a.scroll, a.cache or volumes.default_cache()) if isinstance(raw, dict) else None
        if isinstance(raw, dict) and axis is None:
            ap.error("give the scroll's axis too (--umbilicus FILE): it says which way is outwards")
        if a.whole:
            starts = chains(a.pairs)
        else:
            pairs = human(a.pairs) if isinstance(raw, dict) else [p for p in raw if p["group"].startswith(a.scroll)]
            starts = [dict(group=p["group"], seed=p["a"], points=[p["a"], p["b"]], winds=[0, p["windings"]]) for p in pairs]
        if axis is not None:
            starts = with_centres(starts, axis)
        if a.first:
            starts = [starts[i] for i in np.linspace(0, len(starts) - 1, min(a.first, len(starts))).astype(int)]
        options = dict(window=a.window, reach=a.reach, passes=a.passes, threads=a.threads, whole=a.whole)
        jobs = [(p, sources, um, a.cache or volumes.default_cache(), options) for p in starts]
        there = (
            max(0, len(a.out.read_text().splitlines()) - 1) if a.out.exists() else 0
        )  # a run that broke off goes on from there
        ends = np.cumsum([len(p["points"]) * (len(p["points"]) - 1) // 2 for p in starts])
        done = int(np.searchsorted(ends, there, side="right"))
        if there != (ends[done - 1] if done else 0):
            ap.error(f"{a.out} ends in the middle of a start: delete its last {there - (ends[done - 1] if done else 0)} lines")
        start, rows, jobs = time.time(), [], jobs[done:]
        with open(a.out, "a", newline="") as f, ProcessPoolExecutor(a.jobs) as pool:
            w = csv.writer(f)
            if not there:
                w.writerow(COLUMNS)
            for i, found in enumerate(pool.map(work, jobs), 1):
                for r in found:
                    numbers = [
                        round(r[k], n) for k, n in (("la", 3), ("lb", 3), ("d", 3), ("off", 1), ("broken", 3), ("agree", 0))
                    ]
                    w.writerow([r["group"], r["windings"], *r["a"], *r["b"], *numbers, r["seconds"], r["note"]])
                f.flush()
                rows += found
                if i % 20 == 0 or i == len(jobs):
                    d = np.array([v["d"] for v in rows])
                    ok = np.round(d) == [v["windings"] for v in rows]
                    print(
                        f"{i} of {len(jobs)}, {np.isfinite(d).mean():.0%} covered, {ok[np.isfinite(d)].mean():.1%} of them right, {(time.time() - start) / 60:.1f} min",
                        flush=True,
                    )
    else:
        rows = list(csv.DictReader(open(a.results)))
        d, want = (np.array([float(r[k]) for r in rows]) for k in ("difference", "windings"))
        right, covered = np.round(d) == want, np.isfinite(d)
        notes = [(r.get("note") or "").split(":")[0] for r in rows]
        faults = {n: notes.count(n) for n in sorted(set(notes)) if n not in ("", "Lost")}
        print(
            f"{len(rows)} pairs, {(~covered).sum()} not covered: at {notes.count('Lost')} the tool found no sheet to follow",
            end="",
        )
        print(f"; FAULTS OF THE PROGRAM, not results: {faults}" if faults else "; no faults of the program")
        print("covered pairs right:", share(rows, right, covered))
        print("all pairs, not covered = wrong:", share(rows, right, np.ones(len(rows), bool)))
        if "agree" in rows[0]:
            from layercount.windings import AGREE, SURE

            broken, agree = (np.array([float(r[k]) for r in rows]) for k in ("broken", "agree"))
            sure = covered & (broken <= SURE) & (agree >= AGREE)
            rule = f"at most {SURE:.0%} of the rules broken at both points, {AGREE} columns around them agree"
            print(f"{rule} ({sure.mean():.0%} of all pairs):", share(rows, right, sure))
            print("the other covered ones:", share(rows, right, covered & ~sure))
        for k in range(1, 6) if np.abs(want).max() > 2 else ():
            some = np.abs(want) == k if k < 5 else np.abs(want) >= 5
            print(
                f"{k}{'' if k < 5 else ' or more'} windings apart, {(some & covered).sum()} of {some.sum()} covered:",
                share(rows, right, some & covered),
            )
        apart = np.linalg.norm([[float(r["b" + c]) - float(r["a" + c]) for c in "zyx"] for r in rows], axis=1)
        for least, most in zip(a.apart[:-1], a.apart[1:]):
            some = (apart >= least) & (apart < most) & (np.abs(want) == 1)
            if some.any():
                name = f"{least:g} to {most:g}" if np.isfinite(most) else f"{least:g} or more"
                print(
                    f"neighbours {name} voxels apart, {(some & covered).sum()} of {some.sum()} covered:",
                    share(rows, right, some & covered),
                )
        print(
            "differences read:",
            dict(zip(*(v.tolist() for v in np.unique(np.round(d[covered] - want[covered]), return_counts=True)))),
        )
        if a.others:
            others = {place(r): r for r in csv.DictReader(open(a.others))}
            same = [others.get(place(r), {}) for r in rows]
            for name in [k for k in next(iter(others.values())) if k.endswith("_d")]:
                e = np.array([float(r.get(name) or "nan") for r in same])
                there = np.isfinite(e)
                print(f"\n{name[:-2]}: covered pairs right:", share(rows, np.round(e) == want, there))
                print(f"  covered by both: {name[:-2]}", share(rows, np.round(e) == want, there & covered))
                print("  covered by both: layercount", share(rows, right, there & covered))
                print("  layercount's lead there:", lead(rows, right, np.round(e) == want, there & covered))
                same_number = there & covered & (np.round(e) == np.round(d))
                print("  where the two give the same number:", share(rows, right, same_number))


if __name__ == "__main__":
    main()
