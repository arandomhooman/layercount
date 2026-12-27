"""From a point to a flat sheet, on a made-up scroll with holes and false bridges in the prediction; no web needed"""

import json
import subprocess
import sys

import made_up
import numpy as np
import pytest

from layercount import grow, pictures, scroll, volumes, windings
from layercount.surface import read_tifxyz


def a_seed():
    """(the number of a layer, a point z, y, x on its inner face)"""
    across = np.arange(330, 370)
    off = made_up.turns(96, 204.0, across)
    x = int(across[np.argmin(np.abs(off - np.round(off)))])
    return round(float(made_up.turns(96, 204, x))), (96, 204, x)


@pytest.fixture(scope="module")
def result():
    ct, faces = (volumes.ArrayVolume(v) for v in made_up.scroll())
    first, seed = a_seed()
    return first, grow.unroll(ct, faces, seed, 9.362, (2.4, 6.0), reach_mm=1.0, passes=6)


def turn_of(mesh, first):
    """Which layer every node lies on, counted from the seed's"""
    t = made_up.turns(*mesh.reshape(3, -1))
    return t[np.isfinite(t)] - first


def test_the_sheet_stays_on_its_layer(result):
    first, r = result
    off = turn_of(r.mesh, first)
    assert len(off) > 4000 and np.mean(np.abs(off) < 0.25) > 0.98


def test_the_neighbours_are_one_layer_away(result):
    first, r = result
    for n in (-1, 1):
        off = turn_of(r.neighbour(n), first)
        assert len(off) > 2000 and np.mean(np.abs(off - n) < 0.25) > 0.95


def test_the_chains_count_windings(result):
    first, r = result
    chains = windings.chains(r, 9.362, apart_mm=0.5)
    off = np.concatenate([made_up.turns(*c[:, :3].T) - first - c[:, 3] for c in chains])
    assert len(chains) > 20 and np.mean([len(c) for c in chains]) > 3 and np.mean(np.abs(off) < 0.25) > 0.98
    assert all((np.diff(c[:, 3]) == 1).all() for c in chains)  # no number is left out in a chain
    pairs = windings.steps(chains)  # the files hold every step by itself
    assert len(pairs) == len(off) - len(chains) and all(p.shape == (2, 4) and p[1, 3] - p[0, 3] == 1 for p in pairs)
    file = windings.point_collections(chains, "made_up")
    numbers = [n for c in file["collections"].values() for n in c["points"]]
    assert len(numbers) == len(set(numbers)) == len(off)
    names = [
        [c["uuid"] for c in windings.point_collections(chains, n)["collections"].values()] for n in ("made_up", "made_up", "b")
    ]
    assert names[0] == names[1] and len({*names[0], *names[2]}) == 2 * len(chains)
    x, y, z = next(iter(file["collections"]["1"]["points"].values()))["p"]
    assert np.allclose([z, y, x], chains[0][0, :3], atol=0.01)


def test_a_chain_ends_where_the_numbers_do_not_go_up_by_one():
    assert [run.tolist() for run in windings.runs(np.array([3.0, 2, 2, 3, 4, 6, 7, 9]))] == [[1, 3, 4], [5, 6]]
    assert windings.runs(np.array([])) == windings.runs(np.array([5.0, 4, 3])) == []


def test_the_command_line_speaks_in_voxels_of_the_full_size(tmp_path):
    """The made-up scroll as if it were level 2 of a scan four times as fine"""
    for name, v in zip(("scan/2", "faces"), made_up.scroll()):
        made_up.store(tmp_path / name, v)
    first, seed = a_seed()
    command = (
        f"--level 2 --voxel-um 9.362 --centre {4 * made_up.CENTRE[1]} {4 * made_up.CENTRE[0]} --size 2.4 6 --reach 1 --passes 6"
    )
    command += " --name a --seed %d, %d, %d" % tuple(4 * v for v in seed[::-1])
    where = [str(v) for w in ("faces", "cache", "out") for v in (f"--{w}", tmp_path / w)] + ["--ct", str(tmp_path / "scan" / "2")]
    r = subprocess.run([sys.executable, "-m", "layercount", *command.split(), *where], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    mesh, step = read_tifxyz(tmp_path / "out" / "a")
    off = turn_of(mesh / 4, first)
    assert step == 16 and len(off) > 4000 and np.mean(np.abs(off) < 0.25) > 0.98
    for n in (-1, 1):  # the sheets on either side come without being asked for
        beside, _ = read_tifxyz(tmp_path / "out" / f"a_layer{n:+d}")
        off = turn_of(beside / 4, first)
        assert len(off) > 2000 and np.mean(np.abs(off - n) < 0.25) > 0.95
        assert json.loads((tmp_path / "out" / f"a_layer{n:+d}" / "meta.json").read_text())["layer"] == n
    assert "earlier run" not in r.stdout and (tmp_path / "out" / "a" / "cross_section.png").exists()
    meta, report = (json.loads((tmp_path / "out" / "a" / f"{n}.json").read_text()) for n in ("meta", "report"))
    assert (
        np.isclose(meta["voxelsize"], 9.362 / 4)
        and meta["volume"] == str(tmp_path / "scan")
        and meta["seed_xyz"] == [4 * v for v in seed[::-1]]
        and 0.05 < meta["area_cm2"] < 0.2
    )
    assert report["axis_xy"] == [4 * v for v in made_up.CENTRE[::-1]] and report["voxels_from_seed"] < 8
    for c in json.loads((tmp_path / "out" / "a" / "windings.json").read_text())["collections"].values():
        x, y, z, n = np.array([(*q["p"], q["wind_a"]) for q in c["points"].values()]).T
        assert len(n) == 2 and n[1] - n[0] == 1 and np.allclose(made_up.turns(z / 4, y / 4, x / 4) - n, first, atol=0.3)

    # seen from a point nearly along the sheet, without a known axis or above its end nobody can say which way is outwards: only the
    # surface comes
    low = [{"x": 4 * made_up.CENTRE[1], "y": 4 * made_up.CENTRE[0], "z": z} for z in (0, 4 * seed[0] - 8)]
    (tmp_path / "low.json").write_text(json.dumps({"control_points": low, "metadata": {"voxelsize_um": 9.362 / 4}}))
    y, x = np.subtract(seed[1:], made_up.CENTRE)
    beside = np.array(seed[1:]) + 800 * (np.array([-x, y]) - 0.25 * np.array([y, x])) / np.hypot(y, x)
    for name, centre, why in (
        ("b", f"--centre {4 * beside[1]} {4 * beside[0]}", "on edge"),
        ("c", "", "isn't known"),
        ("d", f"--umbilicus {(tmp_path / 'low.json').as_posix()}", "only known from z 0 to 376"),
    ):
        command = f"--level 2 --voxel-um 9.362 {centre} --size 2.4 2.4 --passes 1 --name {name} --no-pictures --layers 0 0"
        command += " --seed %d %d %d" % tuple(4 * v for v in seed[::-1])
        r = subprocess.run([sys.executable, "-m", "layercount", *command.split(), *where], capture_output=True, text=True)
        assert r.returncode == 0 and "no windings.json is written" in r.stdout.lower() and why in r.stdout, r.stdout + r.stderr
        assert (tmp_path / "out" / name / "x.tif").exists() and not (tmp_path / "out" / name / "windings.json").exists()
        assert not list((tmp_path / "out").glob(f"{name}_layer*"))  # asked for the clicked sheet alone
    again = subprocess.run([sys.executable, "-m", "layercount", *command.split(), *where], capture_output=True, text=True)
    assert again.returncode == 0 and "has d from an earlier run" in again.stdout


def test_the_slice_shows_every_sheet_where_it_runs():
    """Three upright sheets side by side, a fourth one that ends below the slice; what is checked are the lines, not the legend"""

    class Grey:
        shape = (64, 700, 700)

        def read(self, lo, hi):
            return np.full(np.subtract(hi, lo), 90, np.uint8)

    z, x = np.mgrid[0:61:4, 100:501:4].astype(np.float32)
    sheets = {n: np.stack([z, 300 + 20 * n + 0.1 * x, x]) for n in (-1, 0, 1)}
    sheets[2] = np.stack([z / 4, 345 + 0.1 * x, x])  # up to z = 15
    click = 330, 300
    page = np.asarray(pictures.slice_with(Grey(), 30, sheets, click)).astype(int)
    tall = (page.shape[0] - 12) // 2  # the plain slice above, the one with the lines below
    lo = np.array([280 + 10 - 60, 100 - 60])  # the picture begins 60 voxels before the first line
    for n in (-1, 0, 1):
        colour = pictures.LINES[n]
        for at in range(150, 451, 50):
            i, j = np.round((np.array([300 + 20 * n + 0.1 * at, at]) - lo) * 2).astype(int)
            assert abs(page[tall + 12 + i, j] - colour).max() < 2 or (n == 0 and at == 300), (n, at)
            assert np.ptp(page[i, j]) == 0
    for top in (0, tall + 12):  # the ring, 9 voxels round the click
        i, j = np.round((np.array(click) + 0.5 - lo) * 2).astype(int)
        assert (page[top + i, j + 15 : j + 22] == 255).all(1).any() and (page[top + i, j - 21 : j - 14] == 255).all(1).any()
    missing = (page == pictures.LINES[2]).all(2)
    assert missing.any() and not missing[tall + 12 + 125 :].any()  # only its name in the legend


def test_a_stopped_run_goes_on_only_with_the_same_scan_and_axis(tmp_path):
    lines, head = tmp_path / "a.jsonl", {"scan": "a", "axis": "b"}
    assert scroll.done_before(lines, head) == []
    here = scroll.in_full_size({"seed_zyx": [1, 2, 3], "centre_yx": [4.5, 5], "chains": [[[1.25, 2, 3, 0.0], [1, 3, 3, 1.0]]]}, 4)
    assert here == {"seed_zyx": [4, 8, 12], "centre_yx": [18, 20], "chains": [[[5, 8, 12, 0.0], [4, 12, 12, 1.0]]]}
    with lines.open("a") as f:
        f.write(json.dumps(here) + "\n" + json.dumps(here)[:30])  # the second one was cut off
    assert scroll.done_before(lines, head) == [here] and len(lines.read_text().splitlines()) == 2
    with pytest.raises(OSError, match="another scan or axis"):
        scroll.done_before(lines, head | {"axis": "c"})


def test_windings_from_all_over_a_scroll(tmp_path, monkeypatch, capsys):
    for name, v in zip(("ct", "faces"), made_up.scroll()):
        made_up.store(tmp_path / name, v)
    monkeypatch.setattr(scroll, "SIDE", 64)
    command = (
        f"--voxel-um 9.362 --centre {made_up.CENTRE[1]} {made_up.CENTRE[0]} --away 0.5 --windows 3 --heights 1 --jobs 1".split()
    )
    command += [str(v) for w in ("ct", "faces", "cache") for v in (f"--{w}", tmp_path / w)] + [
        "--out",
        str(tmp_path / "all.json"),
    ]
    scroll.main(command)
    steps = []
    for c in json.loads((tmp_path / "all.json").read_text())["collections"].values():
        x, y, z, n = np.array([(*q["p"], q["wind_a"]) for q in c["points"].values()]).T
        steps += list(np.diff(made_up.turns(z, y, x)) - np.diff(n))
    assert len(steps) > 20 and np.mean(np.abs(steps) < 0.25) > 0.98
    first = (tmp_path / "all.json").read_text()
    scroll.main(command)
    out = capsys.readouterr().out
    assert "3 places at 1 heights, 3 of them done before" in out and "--centre stands for the axis at every height" in out
    assert len((tmp_path / "all.json").read_text()) == len(first)
    at = command.index("--centre")
    with pytest.raises(SystemExit, match="axis isn't known"):
        scroll.main(command[:at] + command[at + 3 :])
    (tmp_path / "axis.json").write_text('{"control_points": [{"x": 204, "y": 196, "z": 150.4}, {"x": 204, "y": 196, "z": 49.6}]}')
    own = command[:at] + command[at + 3 :] + ["--umbilicus", str(tmp_path / "axis.json"), "--between"]
    for heights in (
        ["20", "100"],
        ["900", "100"],
    ):  # beyond an end, in either order; the heights that the message names can be typed
        with pytest.raises(SystemExit, match="only known from z 50 to 150"):
            scroll.main(own + heights)
