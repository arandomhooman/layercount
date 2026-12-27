"""Quick tests of the parts, on small made-up arrays; no web needed"""

import itertools
import sys
import time
from types import SimpleNamespace
from uuid import UUID

import made_up
import numpy as np
import pytest
import requests
from scipy import ndimage

from layercount import cli, flatten, grow, kernels, numbering, surface, volumes

R = np.random.default_rng(0)


def test_smoothing_is_scipys():
    a, w = R.random((40, 37, 31), np.float32), kernels.bell(1.0)
    got = kernels._deep(kernels._cols(kernels._rows(a, w, 0, 40, 1), w, 1), w, 1)
    assert np.abs(got - ndimage.gaussian_filter(a, 1.0)).max() < 1e-5
    w = kernels.bell(4.0, 3.0)
    want = ndimage.gaussian_filter(a, 4.0, truncate=3.0)[4:, ::4, ::2][::4]
    got = kernels._rows(kernels._cols(kernels._deep(a, w, 2), w, 4), w, 4, 9, 4)
    assert got.shape == want.shape and np.abs(got - want).max() < 1e-5


def test_predicted_faces_of_a_column():
    depth = np.arange(97)
    column = np.zeros(97)
    for at in (20.0, 40.0, 70.0):
        column = np.maximum(column, 255 * np.clip(3.0 - np.abs(depth - at), 0, 1))
    X, C, thick = kernels.predicted(np.tile(column.astype(np.uint8), (40, 40, 1)), 10, rows=16)
    assert (C.astype(bool).sum(-1) == 3).all() and np.abs(X[..., :3] - [20, 40, 70]).max() < 0.05 and 4 <= thick <= 6


@pytest.mark.parametrize("cut", ["maxflow", "scipy"])
@pytest.mark.parametrize("trial", range(4))
def test_whole_numbers_are_the_best_there_are(trial, cut, monkeypatch):
    """Against trying every numbering of a few faces, with PyMaxflow and without it"""
    if cut == "scipy":
        monkeypatch.setitem(sys.modules, "maxflow", None)
    else:
        pytest.importorskip("maxflow")
    rng = np.random.default_rng(trial)
    a, b = np.array([0, 1, 2, 3, 4, 0, 1, 2]), np.array([1, 2, 3, 4, 5, 3, 4, 5])
    n, w = rng.choice([0.0, 1.0, 2.0], len(a)), rng.random(len(a)) + 0.1
    cost = lambda u: float((w * np.abs(u[b] - u[a] - n)).sum())
    best = min(cost(np.array((0, *v), float)) for v in itertools.product(range(-1, 6), repeat=5))
    u = numbering.whole(6, a, b, n, w, np.zeros(6))
    assert abs(cost(u) - best) < 1e-6 and (u == np.round(u)).all()


def test_a_rolled_up_sheet_is_laid_flat_true_to_size():
    s, y = np.meshgrid(np.arange(0, 400, 4.0), np.arange(0, 240, 4.0))
    rolled = np.stack([y, 100 * np.sin(s / 100), 100 * np.cos(s / 100)])  # a quarter turn and more of a cylinder
    mesh, source = flatten.flat(rolled)
    along_rows = np.linalg.norm(np.diff(mesh, axis=2), axis=0)
    assert np.nanmax(np.abs(along_rows - 4)) < 0.05 and abs(np.isfinite(mesh[0]).sum() / s.size - 1) < 0.05
    assert np.nanmax(source[0]) > 55 and np.nanmax(source[1]) > 95


def test_tifxyz_there_and_back(tmp_path):
    z, y = np.meshgrid(np.arange(5) * 4.0 + 100, np.arange(6) * 4.0 + 200, indexing="ij")
    p = np.stack([z, y, np.full(z.shape, 300.0)])
    p[:, 0, 0] = np.nan
    meta = surface.write_tifxyz(tmp_path / "s", p, 4, 9.362)
    q, step = surface.read_tifxyz(tmp_path / "s")
    assert step == 4 and np.array_equal(np.isnan(p), np.isnan(q)) and np.nanmax(np.abs(p - q)) == 0
    assert meta["bbox"][0] == [300.0, 200.0, 100.0] and meta["name"] == "s"
    same, other = (surface.write_tifxyz(tmp_path / n, v, step, 9.362)["uuid"] for n, v in (("t", q), ("u", p + 1)))
    assert str(UUID(meta["uuid"])) == same != other


@pytest.mark.parametrize("kind", ["raw", "blosc", "16 bit"])
def test_an_ordinary_zarr_in_a_folder(tmp_path, kind):
    import numcodecs

    v = R.integers(0, 255, (150, 170, 130), np.uint8)
    stored = v.astype("<u2") * 257 if kind == "16 bit" else v
    made_up.store(tmp_path, stored, (50, 64, 128), numcodecs.Blosc() if kind == "blosc" else None)
    volume = volumes.open_volume(tmp_path)
    got = volume.read((0, 64, 0), (192, 192, 192))
    want = np.pad(v, ((0, 42), (0, 22), (0, 62)))[:, 64:192]
    assert np.array_equal(got, want)
    need = np.zeros((3, 2, 3), bool)
    need[1, 1, 0] = True
    table, data = volume.sparse((0, 64, 0), need)
    assert table[1, 1, 0] == 1 and np.array_equal(data[1], want[64:128, 64:128, :64])


def test_an_axis_in_voxels_of_another_size_and_moved():
    text = '{"control_points": [{"x": 40, "y": 80, "z": 800}, {"x": 20, "y": 40, "z": 400}], "metadata": {"voxelsize_um": 2.4}}'
    assert np.allclose(volumes.read_axis(text), [[400, 40, 20], [800, 80, 40]])
    axis = volumes.read_axis(text, 9.6)
    assert np.allclose(axis, [[100, 10, 5], [200, 20, 10]])
    assert np.allclose(volumes.axis_at(axis, 150), [15, 7.5])
    assert np.allclose(volumes.read_axis(text.replace("voxelsize_um", "other"), 9.6), volumes.read_axis(text))
    move = [[0, 1, 0, 7], [1, 0, 0, 0], [0, 0, 0.5, 1]]  # x and y change places
    assert np.allclose(volumes.read_axis(text, move=move), [[201, 20, 47], [401, 40, 87]])


def test_an_own_axis_has_to_fit_the_scan_that_is_read(tmp_path):
    file = tmp_path / "umbilicus.json"
    points = '{"control_points": [{"x": 40, "y": 80, "z": 800}, {"x": 20, "y": 40, "z": 400}], "metadata": {%s}}'
    file.write_text(points % "")
    assert np.allclose(cli.read_own_axis(file, "my_scan.zarr", 9.6, 1), [[400, 40, 20], [800, 80, 40]])
    # of the full size or of the level that is read? the file doesn't say
    with pytest.raises(OSError, match="how large the voxels are"):
        cli.read_own_axis(file, "my_scan.zarr/2", 9.6, 4)
    file.write_text(points % '"voxelsize_um": 2.4, "volume": "20260102150214-2.399um-masked.zarr"')
    assert np.allclose(cli.read_own_axis(file, "my_scan.zarr/2", 9.6, 4), [[100, 10, 5], [200, 20, 10]])
    with pytest.raises(OSError, match="names the scan 20260102150214, and 20250728140407 is read"):
        cli.read_own_axis(file, "https://web/PHerc0139/volumes/20250728140407-9.362um-masked.zarr", 9.362, 1)


def test_an_axis_file_that_somebody_has_edited(tmp_path):
    file = tmp_path / "umbilicus.json"
    points = '{"control_points": [{"x": 40, "y": 80, "z": 800}, {"x": 20, "y": 40, "z": 400}], "metadata": %s}'
    # with the invisible mark that some editors put in front
    for about, lowest in ("null", 400), ('{"voxelsize_um": "2.4"}', 100):
        file.write_text("\ufeff" + points % about, encoding="utf-8")
        assert cli.read_own_axis(file, "my_scan.zarr", 9.6, 1)[0, 0] == lowest
    no_z, no_number = points.replace('"z"', '"Z"') % "{}", points % '{"voxelsize_um": "2.4 um"}'
    for broken in "", "x", "[]", "{}", '{"control_points": []}', no_z, no_number:
        file.write_text(broken)
        with pytest.raises(OSError, match="can't be read as an axis"):
            cli.read_own_axis(file, "my_scan.zarr", 9.6, 1)


def test_names_of_scrolls():
    assert [volumes.scroll_name(n) for n in ("0139", "PHerc0139", "pherc. 0306b", "paris4")] == [
        "0139",
        "0139",
        "0306B",
        "Paris4",
    ]
    with pytest.raises(SystemExit, match="unknown scroll 9999"):
        volumes.scroll_name("9999")


def test_where_the_scans_of_scrolls_are():
    ct, faces, um = volumes.scroll_sources("0139")
    assert "/PHerc0139/volumes/20250728140407-9.362um-1.2m-113keV-masked-fast-" in ct and ct.endswith(".zarr")
    assert "-surface-m7-L0-" in faces and um == 9.362
    ct, faces, um = volumes.scroll_sources("MANBp")  # a finer scan: its level 2, for which the prediction was made
    assert "/PHercMANBp/volumes/20251216152116-2.399um-0.2m-78keV-masked-fast-" in ct and ct.endswith(".zarr/2")
    assert "-surface-m7-L2-" in faces and um == 9.596
    assert [volumes.shrunk(n) for n in ("0139", "PHercMANBp")] == [1, 4]
    assert set(volumes.AXES) <= set(volumes.SCROLLS) and all(len(v) == 4 for v in volumes.SCROLLS.values())


@pytest.mark.parametrize("step", [4, 20])
def test_distance_from_a_seed_and_the_side_it_looks_to(step):
    y, x = np.mgrid[0:200:step, 0:200:step].astype(float)
    flat = np.stack([y, np.full_like(y, 50.0), x])  # a sheet at y = 50, z down, x to the right
    assert abs(grow.distance(flat, (103, 57, 95), step) - 7) < 1e-6
    hole = flat.copy()
    hole[:, 3:7, 2:7] = np.nan
    assert grow.distance(hole, (5 * step, 50, 4.4 * step), step) > step
    assert grow.distance(np.full((3, 5, 5), np.nan), (0, 0, 0), step) == np.inf
    if step == 4:
        ahead, behind = (grow.facing(flat, (103, 50, 95), centre) for centre in ((-900, 95), (900, 95)))
        assert abs(ahead) > 0.99 and np.isclose(ahead, -behind)
        assert abs(grow.facing(flat, (103, 50, 95), (50, 900))) < 0.01


def test_mistakes_are_told_without_a_traceback(monkeypatch, tmp_path, capsys):
    nothing = np.zeros((128, 128, 128), np.uint8)
    monkeypatch.setattr(volumes, "open_volume", lambda *_: volumes.ArrayVolume(nothing))
    with pytest.raises(SystemExit) as end:
        cli.main("--ct a --faces b --voxel-um 9 --seed 60, 61, 62 --out".split() + [str(tmp_path)])
    assert end.value.code == cli.LOST
    assert "no predicted surface around the seed" in capsys.readouterr().err


def test_only_a_missing_file_is_missing(monkeypatch):
    """S3 has been seen to say 404 for files that are there; only its code NoSuchKey means that there is none"""
    error = "<?xml version='1.0'?><Error><Code>%s</Code></Error>"
    answers = []
    monkeypatch.setattr(requests.Session, "get", lambda *_, **__: answers.pop(0))
    monkeypatch.setattr(time, "sleep", lambda _: None)
    say = lambda code, content: SimpleNamespace(status_code=code, content=content.encode())
    answers[:] = [say(404, error % "NoSuchBucket"), say(503, ""), say(200, "here")]
    assert volumes.get("https://a/b") == b"here" and not answers
    for gone in (error % "NoSuchKey", "404: Not Found"):
        answers[:] = [say(404, gone)]
        assert volumes.get("https://a/b") is None
    answers[:] = [say(403, error % "AccessDenied")] * 7
    with pytest.raises(OSError, match="403"):
        volumes.get("https://a/b")


def faces_around(*directions, apart=12.0):
    """Predicted faces 3 voxels thick, `apart` voxels from one another, square to each of the directions"""
    at = np.stack(np.mgrid[:192, :192, :192], -1) - 96.0
    on = [np.abs((at @ (np.array(d) / np.linalg.norm(d)) + apart / 2) % apart - apart / 2) < 1.6 for d in directions]
    return volumes.ArrayVolume((np.any(on, axis=0) * 255).astype(np.uint8))


def test_a_seed_without_clear_layers_is_told_from_a_good_one():
    for d in ((0, 1, 0), (0.2, 1, 0.6)):
        assert grow.disc(faces_around(d), (96, 96, 96), (96, 180))[1] < 0.05
    assert grow.disc(faces_around((0, 1, 0), (0.3, 0, 1)), (96, 96, 96), (96, 180))[1] > 0.6
    noise = ndimage.gaussian_filter(np.random.default_rng(0).normal(size=(192,) * 3), 3.0)
    assert grow.disc(volumes.ArrayVolume((np.abs(noise) < 0.004).astype(np.uint8) * 255), (96, 96, 96), (96, 180))[1] > grow.UNCLEAR
    assert grow.disc(volumes.ArrayVolume(np.full(noise.shape, 255, np.uint8)), (96, 96, 96), (96, 180))[1] == 1  # no direction at all


@pytest.mark.parametrize("directions, warned", [([(0, 1, 0)], False), ([(0, 1, 0), (0, 0, 1)], True)])
def test_the_warning_comes_before_the_first_pass(directions, warned):
    faces, said = faces_around(*directions), []
    try:
        grow.unroll(faces, faces, (96, 96, 96), 9.4, (0.6, 0.6), reach_mm=0.3, passes=1, centre=(96, 180), log=said.append)
    except surface.Lost:
        pass
    first = next(i for i, m in enumerate(said) if m.startswith("pass 1"))
    assert any(m.startswith("WARNING: there are no clear layers") for m in said[:first]) == warned
