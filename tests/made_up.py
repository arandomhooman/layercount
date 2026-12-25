"""A made-up scroll whose layers are known: a wobbly spiral of papyrus, and a prediction of its inner faces with faults"""

import json

import numpy as np
from scipy import ndimage

PITCH, SIZE, CENTRE, OUTER = 18.0, (192, 400, 400), (196.0, 204.0), 186.0


def store(folder, v, chunk=(64, 64, 64), codec=None):
    """A volume as an ordinary zarr in a folder"""
    (folder / "0").mkdir(parents=True)
    for c in np.ndindex(*(-(-n // m) for n, m in zip(v.shape, chunk))):
        part = np.zeros(chunk, v.dtype)
        piece = v[tuple(slice(i * m, (i + 1) * m) for i, m in zip(c, chunk))]
        part[tuple(slice(n) for n in piece.shape)] = piece
        (folder / "0" / ".".join(map(str, c))).write_bytes(codec.encode(part) if codec else part.tobytes())
    meta = {"shape": v.shape, "chunks": chunk, "dtype": v.dtype.str, "compressor": codec and codec.get_config()}
    (folder / "0" / ".zarray").write_text(json.dumps(meta | {"order": "C", "filters": None}))


def turns(z, y, x):
    """How many layers lie between the scroll's middle and a point: whole numbers on the papyrus' inner faces"""
    dy, dx = np.asarray(y) - CENTRE[0], np.asarray(x) - CENTRE[1]
    angle = np.arctan2(dy, dx)
    radius = np.hypot(dy, dx) - 5 * np.sin(3 * angle) - 3 * np.sin(np.asarray(z) / 40.0 + 2 * angle)
    return radius / PITCH - angle / (2 * np.pi)


def scroll(faults: bool = True, seed: int = 0):
    """(CT, prediction), both uint8 (z, y, x). Faults: holes in the prediction, and bridges that lead from one face to the next"""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[: SIZE[1], : SIZE[2]].astype(np.float32)
    inside = np.hypot(y - CENTRE[0], x - CENTRE[1]) < OUTER
    angle = np.arctan2(y - CENTRE[0], x - CENTRE[1])
    ct, faces = np.zeros(SIZE, np.uint8), np.zeros(SIZE, np.uint8)
    spots = ndimage.gaussian_filter(rng.normal(0, 1, [n // 4 + 2 for n in SIZE]), 2.2)
    spots /= spots.std()
    for z in range(SIZE[0]):
        t = turns(z, y, x)
        deep = (t - np.floor(t)) * PITCH  # voxels under the inner face
        papyrus = inside & (t > 2)
        grey = ndimage.gaussian_filter(np.where(papyrus & (deep < 10), 150.0, 60.0), 0.7) + rng.normal(0, 8, t.shape)
        ct[z] = np.where(inside, grey.clip(1, 255), 0)
        face = papyrus & (np.minimum(deep, PITCH - deep) < 1.6)
        if faults:
            a, f = divmod(z / 4, 1)
            hole = spots[int(a)] * (1 - f) + spots[int(a) + 1] * f
            face &= ndimage.zoom(hole, 4, order=1)[: SIZE[1], : SIZE[2]] < 1.8
            for at in (0.5, -1.4):  # a ramp from every second face up to the next one
                ramp = (angle - at) / 0.12 * PITCH
                face |= (
                    papyrus
                    & (abs(z - 96) < 12)
                    & (ramp > 0)
                    & (ramp < PITCH)
                    & (np.abs(deep - ramp) < 2)
                    & (np.floor(t) % 2 == 0)
                )
        faces[z][face] = 255
    return ct, faces
