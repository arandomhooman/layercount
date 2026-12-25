"""The runner of the test, with a stand-in for VC3D; no web needed"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import run

from layercount.surface import write_tifxyz

FLAT = np.stack(np.meshgrid(np.arange(9.0), np.arange(8.0), [50.0], indexing="ij")).squeeze(-1) * 20 + 100


@pytest.fixture
def bench(monkeypatch, tmp_path):
    """Runs GrowPatch at one place, with a tracer that ends with `code` and leaves a surface or none; gives the settings that it got"""
    place = dict(name="here", scroll="0139", seed=[110, 120, 1100], um=9.4, window_mm=20.0)
    (tmp_path / "places.json").write_text(json.dumps([place]))
    monkeypatch.setattr(run, "on_face", lambda _, p: np.array(p))
    monkeypatch.setattr(run.volumes, "open_volume", lambda *_: None)

    def go(method, code, surface, *more):
        got = {}

        def tracer(command, stdout, **_):
            work = Path(command[command.index("-t") + 1])
            got.update(json.loads(Path(command[command.index("-p") + 1]).read_text()), command=command)
            stdout.write("ERROR: no such volume" if code else "fine")
            if surface:
                write_tifxyz(work, FLAT, 20.0, 9.4)
            return SimpleNamespace(returncode=code)

        monkeypatch.setattr(run.subprocess, "run", tracer)
        monkeypatch.setattr(sys, "argv", ["run.py", str(tmp_path), method, "--vc3d", "AppRun", *more])
        run.main()
        return got

    return go


def test_a_surface_is_kept_with_its_settings(bench, tmp_path, capsys):
    got = bench("growanchor", 0, True)
    seed = got["command"][got["command"].index("--seed") + 1 :][:3]
    assert seed == ["1100", "120", "110"] and got["seed_anchor_xyz"] == [1100, 120, 110]
    assert not {"z_min", "z_max", "merger_lock_enable"} & set(got) and got["time_limit_s"] == 3600
    z = np.load(tmp_path / "growanchor" / "here.npz")
    assert np.allclose(z["p"], FLAT) and z["step"] == 20
    assert bench("growanchor", 0, True) == {} and "1 places are there already" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        bench("growanchor", 0, True, "--minutes", "5")
    assert "made with other settings" in capsys.readouterr().err


@pytest.mark.parametrize("code, surface", [(1, False), (1, True), (0, False)])
def test_a_tracer_that_breaks_off_is_no_result(bench, tmp_path, capsys, code, surface):
    with pytest.raises(SystemExit, match="here"):
        bench("grow", code, surface)
    assert "BROKEN OFF" in capsys.readouterr().out and not (tmp_path / "grow" / "here.npz").exists()


def test_a_wrong_name_is_told(bench, capsys):
    with pytest.raises(SystemExit):
        bench("grow", 0, True, "there")
    assert "not in places.json: there" in capsys.readouterr().err
