"""The scorer on made-up surfaces whose answer is known"""

import numpy as np
import pytest
import score

UM = 10.0  # voxels of 10 um, so that a page of 701 nodes is 28 mm wide
MIDDLE = 350


def bent(n=701, r=600.0, step=4.0, out=0.0):
    """A piece of a cylinder with nodes `step` voxels apart; out: how much further out it lies"""
    o = (np.arange(n) - n // 2) * step
    y, x = np.meshgrid(o, o, indexing="ij")
    a = x / r
    return np.stack([3000 + y, 3000 + (r + out) * np.cos(a), 3000 + (r + out) * np.sin(a)])


@pytest.fixture(scope="module")
def known():
    return score.Known(bent(), 20.0, UM)


def measure(k, p, step=4.0, offset=0.0, seed=None):
    return score.measure(k, score.lookup(k, p, step, seed), offset)


def test_the_known_surface_itself(known):
    m = measure(known, bent())
    assert m["right"] > 0.99 and m["other"] == 0 and m["jumps"] == 0 and m["true_share"] == 1
    assert m["piece_cm2"] == pytest.approx(4.0, abs=0.1)


def test_a_coarser_mesh_scores_the_same(known):
    m = measure(known, bent(141, step=20.0), 20.0)
    assert m["right"] > 0.98 and m["jumps"] == 0 and m["piece_cm2"] > 3.9


def test_a_mesh_turned_and_mirrored_scores_the_same(known):
    m = measure(known, bent()[:, ::-1].transpose(0, 2, 1))
    assert m["right"] > 0.99 and m["jumps"] == 0


def test_the_next_layer_is_wrong(known):
    m = measure(known, bent(out=15))
    assert m["right"] == 0 and m["other"] > 0.98 and m["true_share"] == 0 and m["jumps"] == 1 and m["piece_cm2"] == 0


def test_a_jump_without_a_tear(known):
    p = bent(141, step=20.0)
    p[:, :, 71:] = bent(141, step=20.0, out=15)[:, :, 71:]
    m = measure(known, p, 20.0)
    assert 0.47 < m["right"] < 0.55 and 0.45 < m["other"] < 0.53 and m["jumps"] == 1


def test_a_jump_with_a_tear(known):
    p = bent()
    p[:, :, 351:] = bent(out=15)[:, :, 351:]
    m = measure(known, p)
    assert m["jumps"] == 1 and 1.9 < m["piece_cm2"] < 2.1


def test_a_crack_cuts_the_piece_but_is_no_jump(known):
    p = bent()
    p[:, :, 350:353] = np.nan
    m = measure(known, p)
    assert m["jumps"] == 0 and m["right"] > 0.97 and 1.9 < m["piece_cm2"] < 2.1


def test_a_hole_is_missing(known):
    p = bent()
    p[:, 300:400, 300:400] = np.nan
    m = measure(known, p)
    assert 0.03 < m["missing"] < 0.045 and m["other"] == 0


def test_beyond_the_window_nothing_counts(known):
    p = bent()
    far = np.abs(np.arange(701) - MIDDLE) > 262
    p[:, far] = bent(out=15)[:, far]
    m = measure(known, p)
    assert m["other"] == 0 and m["true_share"] == 1


def test_the_usual_offset_is_taken_off(known):
    p = bent(out=8)
    side = np.sign(score.lookup(known, p, 4.0).height[MIDDLE, MIDDLE])
    assert measure(known, p)["right"] == 0
    assert measure(known, p, offset=4 * side)["right"] > 0.98


def test_where_a_method_starts(known):
    seed = known.P[known.middle]
    hole = bent()
    hole[:, 330:372, 330:372] = np.nan
    assert measure(known, bent(), seed=seed)["starts"] is True
    assert measure(known, bent(out=15), seed=seed)["starts"] is False
    assert measure(known, hole, seed=seed)["starts"] is None
    assert measure(known, bent())["starts"] is None


def wound(n=701, turns=1.6, r=350.0, gap=15.0, step=4.0):
    """A sheet wound up tightly: one turn is 22 mm long, and each lies `gap` voxels further out than the last"""
    y, x = np.meshgrid((np.arange(n) - n // 2) * step, np.arange(int(turns * 2 * np.pi * r / step)) * step, indexing="ij")
    a = x / r
    q = r + gap * a / (2 * np.pi)
    return np.stack([3000 + y, 3000 + q * np.cos(a), 3000 + q * np.sin(a)])


def test_once_around_the_scroll_is_no_jump():
    p = wound()
    at, w = 400, 260
    k = score.Known(p[:, MIDDLE - w : MIDDLE + w + 1, at - w : at + w + 1], 20.0, UM)
    m = measure(k, p)
    assert m["right"] > 0.99 and m["true_share"] > 0.99 and m["jumps"] == 0
    column = np.arange(p.shape[2])  # a real jump next to the seed still counts
    out = 15.0 * (column > at + 60)
    q = p + np.stack([0 * out, out * np.cos(column * 4 / 350), out * np.sin(column * 4 / 350)])[:, None]
    m = measure(k, q)
    assert 0.55 < m["right"] < 0.65 and m["jumps"] == 1 and m["other"] > 0.35


def test_only_the_clear_part_is_judged():
    """The known surface runs between two faces in a strip: 9 voxels off there is not held against a method, a whole layer elsewhere is"""
    near, second = np.zeros((701, 701)), np.full((701, 701), 15.0)
    near[:, 420:480], second[:, 420:480] = 6, -8
    k = score.Known(bent(), 20.0, UM, (near, second))
    p = bent()
    p[:, :, 425:475] = bent(out=9)[:, :, 425:475]
    m = measure(k, p)
    assert 0.85 < m["judged"] < 0.9 and m["right"] > 0.99 and m["other"] == 0 and m["jumps"] == 0
    assert m["true_share"] == 1 and m["piece_cm2"] < 1.02 * m["judged_cm2"]
    p[:, :, :200] = bent(out=15)[:, :, :200]
    m = measure(k, p)
    assert m["other"] > 0.1 and m["jumps"] == 1


def test_an_unclear_stretch_does_not_make_two_jumps_of_one():
    near, second = np.zeros((701, 701)), np.full((701, 701), 15.0)
    near[:, 420:480], second[:, 420:480] = 6, -8
    k = score.Known(bent(), 20.0, UM, (near, second))
    p = bent()
    p[:, :, 380:520] = bent(out=15)[:, :, 380:520]
    m = measure(k, p)
    assert m["jumps"] == 1 and 0.15 < m["other"] < 0.2
    p[:, :, 425:475] = bent()[:, :, 425:475]  # back on the sheet in between
    assert measure(k, p)["jumps"] == 2


def test_without_a_predicted_face_nothing_is_judged():
    near, second = np.zeros((701, 701)), np.full((701, 701), np.nan)
    near[:, :MIDDLE] = np.nan
    m = measure(score.Known(bent(), 20.0, UM, (near, second)), bent())
    assert 0.48 < m["judged"] < 0.52 and m["right"] > 0.99


def test_a_line_around_the_scroll_makes_chains(tmp_path):
    """A line on a spiral, 40 full-size voxels further out with every turn, clockwise like some scrolls; at one place it folds back"""
    import json

    import pairs

    axis = np.array([[0.0, 100.0, 200.0], [1000.0, 200.0, 200.0]])  # y, x move with z, in voxels a quarter of the size
    angle = -np.arange(0.1, 3.0, 0.001) * 2 * np.pi
    fold = np.arange(1.58, 1.55, -0.001) * -2 * np.pi
    i = np.searchsorted(-angle, 1.58 * 2 * np.pi)
    angle = np.concatenate([angle[:i], fold, angle[i:]])
    radius = 400 + 40 * -angle / (2 * np.pi)
    z = 1200 + 0.01 * np.arange(len(angle))
    line = np.stack([800 + radius * np.cos(angle), 400 + z / 10 + radius * np.sin(angle), z], 1)
    (tmp_path / "one.json").write_text(json.dumps({"line_points": line.tolist()}))
    made = pairs.lines(tmp_path, axis, 4, 8)["collections"]
    assert len(made) == 7  # the fold crosses the ray at 1.5625 turns three times
    assert all(name.split()[0][:3] == "s1r" and name.split()[1] == "one" for name in made)
    for c in made.values():
        p = np.array([q["p"] for q in c["points"].values()])
        assert [q["wind_a"] for q in c["points"].values()] == list(range(len(p))) and len(p) in (2, 3)
        middle = np.stack([np.full(len(p), 200.0), 100 + p[:, 2] / 10], 1)
        assert np.allclose(np.diff(np.hypot(*(p[:, :2] - middle).T)), 10, atol=0.1)
