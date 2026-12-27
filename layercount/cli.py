"""The command line: layercount --help"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from importlib.util import find_spec
from pathlib import Path

SLIPPED = 6.0  # voxels: a surface that passes the seed further away than this is on another sheet
ON_EDGE = 0.4  # cosine: a sheet that looks less than this towards the axis might as well look away from it
GUESS = "middle of the scan"  # what stands in for an axis that nobody has given or published: it may lie on the wrong side of the sheet
LOST = 3  # exit code when there is no sheet to follow at the seed; 1 is an error such as a missing file


def number(text: str) -> float:
    """A number, also with the comma that comes along when VC3D's position is pasted: 3436, 4509, 5373"""
    return float(text.rstrip(","))


def scan_options(ap: argparse.ArgumentParser) -> None:
    """Which scan, where the scroll's axis is, and where things are kept: the same for both commands"""
    where = ap.add_argument_group("which scan")
    where.add_argument(
        "--scroll", help="a public scroll, such as 0139 or PHerc0139; its scan and predicted surfaces are read from the web"
    )
    where.add_argument("--ct", help="or: URL or folder of an OME-Zarr with the scan")
    where.add_argument(
        "--faces", help="URL or folder of an OME-Zarr with its predicted papyrus surfaces, voxel for voxel the same size"
    )
    where.add_argument(
        "--voxel-um",
        type=float,
        help="voxel size in micrometres of what --ct names, so about 9.6 for level 2 of a scan of 2.4; made for about 9",
    )
    where.add_argument(
        "--level",
        type=int,
        default=0,
        help="with --ct: which level of the scan's pyramid it is, such as 2 for my_scan.zarr/2 (0, the full size). All positions, typed and "
        "written, are in voxels of the full size",
    )
    where.add_argument(
        "--centre",
        type=float,
        nargs=2,
        metavar=("X", "Y"),
        help="the scroll's middle at the height of the seed. It says which side of a sheet is the front and which way the layers are "
        "counted. Without it the published axis of the scroll is taken. Where there is none, the middle of the scan stands in for it, and "
        "no winding numbers are written, because they could all be the wrong way round",
    )
    where.add_argument(
        "--umbilicus", type=Path, help="or: a file with the whole axis (umbilicus.json, as the Vesuvius Challenge publishes them)"
    )
    ap.add_argument("--cache", type=Path, help="folder for what is fetched from the web (~/.cache/layercount)")


def check_scan(ap: argparse.ArgumentParser, a) -> None:
    if bool(a.scroll) == bool(a.ct) or (a.ct and not (a.faces and a.voxel_um)):
        ap.error("give either --scroll, or --ct with --faces and --voxel-um")
    if a.scroll and a.level:
        ap.error("--level goes with --ct")
    if a.ct and not 5 < a.voxel_um < 15:
        print(f"WARNING: layercount is made for voxels of about 9 um, not {a.voxel_um:g}: see --level", file=sys.stderr)
    if a.centre and a.umbilicus:
        ap.error("give either --centre or --umbilicus")


def arguments(argv=None):
    ap = argparse.ArgumentParser(
        prog="layercount",
        description="Follows the papyrus sheet under one point of a scroll: numbers all layers around it at once, takes the one under the "
        "point and lays it flat. Writes a tifxyz surface for VC3D and pictures to check it by eye.",
        epilog="example: layercount --scroll 0139 --seed 3436 4509 5373 --out out",
    )
    scan_options(ap)
    ap.add_argument(
        "--seed",
        type=number,
        nargs=3,
        metavar=("X", "Y", "Z"),
        required=True,
        help="a point on the wanted sheet, in voxels of the full-size scan: what VC3D copies from its Focus field, commas and all",
    )
    ap.add_argument("--out", type=Path, default=Path("."), help="folder for the results")
    ap.add_argument("--name", help="name of the surface; without it scroll and seed")
    ap.add_argument(
        "--size", type=float, nargs=2, default=(22, 22), metavar=("HEIGHT", "WIDTH"), help="window around the seed in mm (22 22)"
    )
    ap.add_argument(
        "--layers",
        type=int,
        nargs=2,
        default=(-1, 1),
        metavar=("FROM", "TO"),
        help="the layers to write: by default the seed's own (0) and one to either side, as NAME_layer-1 and NAME_layer+1; + is further "
        "into the papyrus; 0 0: only the seed's own",
    )
    ap.add_argument(
        "--passes",
        type=int,
        default=9,
        help="most passes; each looks 2 mm further (9). For more than 22 mm: about half the window's longer side in mm",
    )
    ap.add_argument("--reach", type=float, default=2.0, help="mm that every pass looks further (2)")
    ap.add_argument("--half", type=int, default=48, help="voxels the slab reaches to either side of the sheet (48)")
    ap.add_argument(
        "--step",
        type=int,
        default=4,
        help="voxels, of the level that is read, between the nodes of the written surface: 4, 8, ... (4; VC3D itself uses 20)",
    )
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--no-pictures", action="store_true")
    a = ap.parse_args(argv)
    check_scan(ap, a)
    if a.step % 4 or a.layers[0] > a.layers[1]:
        ap.error("--step is a multiple of 4, and --layers goes from the smaller number to the larger one")
    return a


def sources(a) -> tuple:
    """(scan, its predicted surfaces, their voxel size in um, how many voxels of the full-size scan make one of theirs along every axis)"""
    from . import volumes

    if a.scroll:
        return *volumes.scroll_sources(a.scroll), volumes.shrunk(a.scroll)
    return a.ct, a.faces, a.voxel_um, 2**a.level


def read_own_axis(file: Path, scan: str, um: float, shrunk: int):
    """The axis in a file that the user gives, in voxels of the level that is read. It has to be clear in which voxels of which scan it was
    drawn: a wrong axis turns the layers round, and nothing in the result would tell"""
    from . import volumes

    try:
        text = file.read_text(encoding="utf-8-sig")  # some editors put an invisible mark in front
        about, axis = json.loads(text).get("metadata") or {}, volumes.read_axis(text, um)
    except (ValueError, TypeError, LookupError, AttributeError) as e:
        raise OSError(
            f'{file} can\'t be read as an axis ({e!r}). It has to look like this: {{"control_points": [{{"x": 1, "y": 2, "z": 3}}, ...], '
            '"metadata": {"voxelsize_um": 2.4}}'
        ) from e
    built_in = "The published axes of 12 scrolls are built in: there --umbilicus isn't needed"
    if shrunk > 1 and not about.get("voxelsize_um"):
        raise OSError(
            f"{file} doesn't say how large the voxels are in which it was drawn, and this scan is read at 1/{shrunk} of its size. Add that "
            f'to the file, in micrometres: "metadata": {{"voxelsize_um": ...}}. {built_in}'
        )
    drawn, here = (re.search(r"\d{14}", str(v)) for v in (about.get("volume", ""), scan))
    if drawn and here and drawn[0] != here[0]:
        raise OSError(
            f"{file} names the scan {drawn[0]}, and {here[0]} is read here. Move its points first (the open data has transforms for some "
            f'pairs of scans), or give --centre X Y; if they do fit, take "volume" out of the file. {built_in}'
        )
    return axis


def whole_axis(a, cache: Path, um: float, shape, shrunk: int = 1):
    """(the scroll's axis as points z, y, x from the lowest to the highest, in voxels of the level that is read; where it is known from)"""
    import numpy as np

    from . import volumes

    y, x = (v / shrunk for v in a.centre[::-1]) if a.centre else (shape[1] / 2, shape[2] / 2)
    straight = np.array([[0, y, x], [shape[0] - 1, y, x]], float)
    if a.centre:
        return straight, "given"
    if a.umbilicus:
        return read_own_axis(a.umbilicus, sources(a)[0], um, shrunk), str(a.umbilicus)
    axis = volumes.scroll_axis(a.scroll, cache) if a.scroll else None
    return (straight, GUESS) if axis is None else (axis, "published axis")


def main(argv=None) -> None:
    a = arguments(argv)
    try:
        run(a)
    except OSError as e:  # no web, no such file, no room
        sys.exit(f"layercount: {e}")
    except ValueError as e:
        if type(e).__name__ != "Lost":
            raise
        print(f"layercount: {e}", file=sys.stderr)
        sys.exit(LOST)


def run(a) -> None:
    os.environ["NUMBA_NUM_THREADS"] = str(a.threads)  # before numba is loaded
    for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(k, str(a.threads))
    import numpy as np
    from PIL import Image

    from . import __version__, pictures, volumes, windings
    from .grow import distance, facing, unroll
    from .surface import write_tifxyz

    log = lambda m: print(m, flush=True)
    if not list(Path(__file__).parent.glob("__pycache__/*.nbi")):
        log("first run here: compiling takes about a minute")
    if find_spec("maxflow") is None:
        log("PyMaxflow isn't installed (the extra `fast`): numbering the layers takes many times longer without it")
    a.scroll = a.scroll and volumes.scroll_name(a.scroll)
    ct_source, faces_source, um, shrunk = sources(a)
    cache = a.cache or volumes.default_cache()
    ct, faces = (volumes.open_volume(v, cache, a.threads) for v in (ct_source, faces_source))
    x, y, z = (
        v / shrunk for v in a.seed
    )  # in here everything is in voxels of the level that is read, what is typed and written isn't
    name = a.name or "%s_%d_%d_%d" % (a.scroll or "sheet", *a.seed)
    if old := sorted(p.name for p in a.out.glob(f"{glob.escape(name)}*") if p.name == name or p.name.startswith(f"{name}_layer")):
        log(
            f"WARNING: {a.out} has {', '.join(old)} from an earlier run. What this run writes too is replaced, the rest stays and may not belong to "
            "it: better give a new --out"
        )
    axis, source = whole_axis(a, cache, um, ct.shape, shrunk)
    centre = volumes.axis_at(axis, z)
    log(
        f"{name}: scan {volumes.SCROLLS[a.scroll][0] + ', ' if a.scroll else ''}{' x '.join(map(str, ct.shape))} voxels of {um} um, "
        + (f"1/{shrunk} of the full size, in whose voxels all positions are; " if shrunk > 1 else "")
        + "seed at x %.0f, y %.0f, z %.0f" % tuple(a.seed)
    )
    log(
        f"the scroll's axis at x {centre[1] * shrunk:.0f}, y {centre[0] * shrunk:.0f} ({source}): the front of a sheet looks there, "
        "layers count away from it"
    )
    doubt = ""
    if source == GUESS:
        doubt = "the scroll's axis isn't known, so the middle of the scan stands in for it"
    elif not axis[0, 0] <= z <= axis[-1, 0]:
        doubt = "the scroll's axis is only known from z %.0f to %.0f, so its nearer end stands in for it" % tuple(
            axis[[0, -1], 0] * shrunk
        )
    if doubt:
        log(
            f"WARNING: {doubt}. If the real one lies on the other side of the sheet, flat.png shows the back, with the writing mirrored, and "
            "all layer numbers have the wrong sign. So no windings.json is written: give the scroll's middle at the seed's height as "
            "--centre X Y, or a file with the whole axis as --umbilicus"
        )
    r = unroll(ct, faces, (z, y, x), um, a.size, a.half, a.reach, a.passes, centre, log)
    off = distance(r.mesh, (z, y, x))
    if off > SLIPPED:
        log(
            f"WARNING: the surface passes {off * shrunk:.0f} voxels from the seed. It has probably slipped to another sheet: try a seed nearby."
        )
    front = facing(r.mesh, (z, y, x), centre)
    if front < ON_EDGE:
        log(
            "WARNING: the sheet stands nearly on edge as seen from the axis, so front and back, and with them the signs of all layer numbers, "
            "may be the wrong way round. No windings.json is written: look at flat.png, and give a better --centre"
        )

    more = {
        "made_by": f"layercount {__version__}",
        "seed_xyz": list(a.seed),
        "volume": re.sub(
            rf"[/\\]{shrunk.bit_length() - 1}[/\\]?$", "", str(ct_source)
        ),  # the scan itself: positions are in its full-size voxels
        "surfaces": str(faces_source),
    }
    sheets = {}
    for n in sorted(range(a.layers[0], a.layers[1] + 1), key=abs):
        mesh = r.neighbour(n) if n else r.mesh
        folder = a.out / (name if n == 0 else f"{name}_layer{n:+d}")
        if mesh is None:
            log(f"layer {n:+d}: next to nothing of it in the slab, so it isn't written")
            continue
        sheets[n] = mesh
        k = a.step // 4
        meta = write_tifxyz(folder, mesh[:, ::k, ::k] * shrunk, a.step * shrunk, um / shrunk, layer=n, **more)
        log(f"{folder}: {meta['area_cm2']:.2f} cm2" + (f", layer {n:+d}" if n else ""))
        if not a.no_pictures:
            Image.fromarray(pictures.stretched(pictures.flat_ct(ct, mesh))).save(folder / "flat.png")
        if n == 0:
            (folder / "report.json").write_text(
                json.dumps(
                    {
                        "name": name,
                        "seed_xyz": list(a.seed),
                        "voxels_from_seed": round(off * shrunk, 1),
                        "axis_xy": [round(v * shrunk, 1) for v in centre[::-1]],
                        "axis_from": source,
                        "front_looks_at_axis": round(front, 2),
                        "passes": r.passes,
                    },
                    indent=1,
                )
            )
            if not a.no_pictures:
                pictures.layers_cut(ct, r.slab, r.numbers).save(folder / "layers.png")
            faces_there = windings.points(r)
            np.savez_compressed(folder / "layers.npz", **faces_there | {"xyz": faces_there["xyz"] * shrunk})
            if front >= ON_EDGE and not doubt:  # else which way is outwards isn't sure
                pairs = windings.steps([c * (shrunk, shrunk, shrunk, 1) for c in windings.chains(r, um)])
                (folder / "windings.json").write_text(json.dumps(windings.point_collections(pairs, name), indent=1))
    if 0 in sheets and not a.no_pictures:  # all of them on one slice, to see which is the wanted one
        pictures.slice_with(ct, int(round(z)), sheets, (y, x)).save(a.out / name / "cross_section.png")


if __name__ == "__main__":
    main()
