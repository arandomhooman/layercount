"""Reads the CT scan and the predicted papyrus surfaces in blocks of 64^3 voxels, from the web or from a folder.

Two kinds of OME-Zarr are understood:

* the "-fast-" volumes of the Vesuvius Challenge (zarr 3: shards of 1024^3 with 64^3 chunks inside, codec vc-delta3d).
  Only the small chunks that are needed are fetched.
* ordinary zarr 2 arrays of 8 or 16 bits, with any compressor that numcodecs knows.

What came from the web is kept in a cache folder, so a second run at the same place starts at once and works offline.
Positions are always z, y, x in voxels of the level that is opened. Only the command lines turn them into voxels of the full-size scan.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import numcodecs
import numpy as np
import requests
import vc_delta3d

BLOCK = 64
EMPTY = np.uint64(0xFFFFFFFFFFFFFFFF)
BUCKET = "https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
FACES = "surface-20260413222639-surface-m7-L0-th0.2"  # the organisers' prediction of papyrus surfaces
FAST = "-fast-q1-c64-v0.3.2.vcd3d.zarr"

# Every public scroll that this prediction exists for, one scan of each: volume, voxel size in um, m to the detector, energy in keV. For the
# scans finer than 5 um it was made on level 2 of the pyramid, four times coarser, and that is the size they are read at
SCROLLS = {
    "0009B": ("20260319104112", 2.401, 0.3, 77),
    "0125": ("20250821151825", 9.362, 1.2, 113),
    "0139": ("20250728140407", 9.362, 1.2, 113),
    "0175A": ("20250521115057", 8.640, 1.2, 116),
    "0175B": ("20250521125822", 8.640, 1.2, 116),
    "0191": ("20250821151635", 9.362, 1.2, 113),
    "0211": ("20250821151803", 9.362, 1.2, 113),
    "0257": ("20250821151750", 9.362, 1.2, 113),
    "0268": ("20251110183117", 8.640, 1.2, 116),
    "0306B": ("20250521133212", 8.640, 1.2, 116),
    "0332": ("20251211183505", 2.399, 0.2, 78),
    "0343": ("20250521140437", 8.640, 1.2, 116),
    "0343P": ("20260304131111", 2.215, 0.4, 111),
    "0358": ("20250821151737", 9.362, 1.2, 113),
    "0483A": ("20250521140913", 8.640, 1.2, 116),
    "0483B": ("20251124083638", 8.640, 1.2, 116),
    "0490A": ("20250521151210", 8.640, 1.2, 116),
    "0490B": ("20250521151215", 8.640, 1.2, 116),
    "0500P2": ("20250820143440", 9.362, 1.2, 113),
    "0800": ("20250521135224", 8.640, 1.2, 116),
    "0813": ("20250821151723", 9.362, 1.2, 113),
    "0814": ("20250804134230", 9.362, 1.2, 113),
    "0826": ("20250821151701", 9.362, 1.2, 113),
    "0841": ("20250821151531", 9.366, 1.2, 113),
    "0846A": ("20250728152254", 9.362, 1.2, 113),
    "0846B": ("20250804142305", 9.362, 1.2, 113),
    "1203": ("20250820131727", 9.362, 1.2, 113),
    "1218": ("20250521120456", 8.640, 1.2, 116),
    "1299": ("20260309130042", 2.399, 0.2, 78),
    "1447": ("20250521151220", 8.640, 1.2, 116),
    "1451": ("20260319101107", 2.399, 0.2, 78),
    "1545": ("20250821151648", 9.362, 1.2, 113),
    "MAN5": ("20260311104824", 2.399, 0.2, 78),
    "MANB": ("20260323091048", 2.399, 0.2, 78),
    "MANBp": ("20251216152116", 2.399, 0.2, 78),
    "Paris4": ("20260411134726", 2.400, 0.2, 78),
}


# The lines down the middle of these scrolls (umbilicus) that the organisers have published. That of 0139 was drawn in another scan of
# the scroll, so it comes with the published transform to this one
AXES = {
    "0125": "20250821151825-umbilicus-20260808111524",
    "0139": "20260102150214-umbilicus-20260826112529",
    "0211": "20250821151803-umbilicus-20260808112626",
    "0332": "20251211183505-umbilicus-20260828110920",
    "0358": "20250821151737-umbilicus-20260922235631",
    "0800": "20250521135224-umbilicus-20260924033751",
    "0813": "20250821151723-umbilicus-20260924033203",
    "0826": "20250821151701-umbilicus-20260808113303",
    "1203": "20250820131727-umbilicus-20260924035533",
    "1451": "20260319101107-umbilicus-20260903183046",
    "MANB": "20260323091048-umbilicus-20261125111649",
    "Paris4": "20260411134726-umbilicus-20260524235033",
}
MOVED = {"0139": "20260102150214-to-20250728140407-r1"}


def scroll_name(name: str) -> str:
    """0139 for PHerc0139, PHerc. 0139 or 0139"""
    known = {k.lower(): k for k in SCROLLS}
    short = re.sub(r"^(PHerc\.?\s*)", "", name.strip(), flags=re.I).lower()
    if short not in known:
        raise SystemExit(f"unknown scroll {name}; known are {', '.join(known.values())}. Others: --ct and --faces")
    return known[short]


def scroll_sources(name: str) -> tuple[str, str, float]:
    """(CT, predicted surfaces, voxel size in um) of a public scroll, given as 0139 or PHerc0139"""
    name = scroll_name(name)
    volume, um, metres, kev = SCROLLS[name]
    fine = um < 5
    ct = f"{BUCKET}/PHerc{name}/volumes/{volume}-{um:.3f}um-{metres}m-{kev}keV-masked{FAST}" + ("/2" if fine else "")
    faces = FACES.replace("-L0-", "-L2-") if fine else FACES
    faces = f"{BUCKET}/PHerc{name}/representations/predictions/surfaces/{volume}-{faces}{FAST}"
    return ct, faces, round(4 * um, 3) if fine else um


def shrunk(name: str) -> int:
    """How many voxels of the full-size scan, along every axis, make one of the level that scroll_sources() names"""
    return 4 if SCROLLS[scroll_name(name)][1] < 5 else 1


def scroll_axis(name: str, cache: Path) -> np.ndarray | None:
    """The published line down the middle of a public scroll, as read_axis() gives it; None if there is none"""
    name = scroll_name(name)
    if name not in AXES:
        return None
    root = f"{BUCKET}/PHerc{name}"
    line = kept(f"{root}/representations/umbilicus/{AXES[name]}.json", cache)
    if name not in MOVED:
        return read_axis(line, scroll_sources(name)[2])
    return read_axis(
        line, move=json.loads(kept(f"{root}/transforms/{MOVED[name]}/fit/transform.json", cache))["transformation_matrix"]
    )


def read_axis(text: str | bytes, um: float | None = None, move=None) -> np.ndarray:
    """The points of an umbilicus.json as (n, 3) z, y, x, from the lowest z to the highest. If the file names the voxel size it was drawn
    at, they are turned into voxels of `um`; if not, they stay as they are. move: a 3 x 4 matrix for x, y, z, 1 into another scan"""
    q = json.loads(text)
    p = np.array([(c["x"], c["y"], c["z"]) for c in q.get("control_points") or q["points"]], float)
    if move is not None:
        p = p @ np.array(move)[:, :3].T + np.array(move)[:, 3]
    elif um and (drawn := float((q.get("metadata") or {}).get("voxelsize_um") or 0)):
        p *= drawn / um
    return p[np.argsort(p[:, 2]), ::-1]


def axis_at(axis: np.ndarray, z: float) -> list[float]:
    """Where a scroll's axis is at a height: y, x"""
    return [float(np.interp(z, axis[:, 0], axis[:, k])) for k in (1, 2)]


# -- fetching -------------------------------------------------------------------------------------------------------
_local = threading.local()


def get(url: str, span: str | None = None, length: int | None = None, tries: int = 7) -> bytes | None:
    """The bytes of a file (or of a range of it, `length` of them), None if there is no such file. Tried again until complete.

    The open-data bucket has been seen to answer "404, NoSuchBucket" for files that are there (ScrollPrize/villa issue 2058). So a 404 of
    S3 is believed only with the code NoSuchKey; everything else is asked again on a new connection, and in the end an error."""
    problem = None
    for i in range(tries):
        try:
            if not hasattr(_local, "session"):
                _local.session = requests.Session()
            r = _local.session.get(url, headers={"Range": f"bytes={span}"} if span else {}, timeout=60)
            if r.status_code == 404 and (b"<Error>" not in r.content or b"<Code>NoSuchKey</Code>" in r.content):
                return None
            if r.status_code == (206 if span else 200) and length in (None, len(r.content)):
                return r.content
            problem = f"HTTP {r.status_code}, {len(r.content)} bytes"
        except requests.RequestException as e:
            problem = repr(e)
        _local.__dict__.pop("session", None)  # start again on a fresh connection
        time.sleep(0.4 * 2**i)
    raise OSError(f"{url} [{span}]: {problem}")


def kept(url: str, cache: Path) -> bytes:
    """A small file of the web, fetched once and then taken from the cache folder"""
    f = Path(cache) / "files" / re.sub(r"[^\w.-]+", "_", url.split("//")[1])[-160:]
    if not f.exists():
        data = get(url)
        if data is None:
            raise OSError(f"{url} is gone")
        f.parent.mkdir(parents=True, exist_ok=True)
        new = f.with_name(f"{f.name}.{os.getpid()}")
        new.write_bytes(data)
        new.replace(f)
    return f.read_bytes()


class Cache:
    """What was fetched of one volume, in one SQLite file. Several processes may share it."""

    def __init__(self, file: Path):
        self.file = file
        file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(file, timeout=120)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS pieces (name TEXT PRIMARY KEY, data BLOB)")

    def load(self, names: list[str]) -> dict[str, bytes]:
        out = {}
        with closing(sqlite3.connect(self.file, timeout=120)) as db:
            for i in range(0, len(names), 500):
                part = names[i : i + 500]
                marks = ",".join("?" * len(part))
                out.update(db.execute(f"SELECT name, data FROM pieces WHERE name IN ({marks})", part))
        return out

    def store(self, pieces: dict[str, bytes]) -> None:
        with closing(sqlite3.connect(self.file, timeout=120)) as db, db:
            db.executemany("INSERT OR REPLACE INTO pieces VALUES (?, ?)", pieces.items())


# -- the volumes ----------------------------------------------------------------------------------------------------
class Volume:
    """What all kinds have in common: `shape`, and boxes put together from the pieces that `_pieces` delivers"""

    shape: tuple[int, int, int]

    def _pieces(self, blocks: np.ndarray, put) -> None:
        """Calls put(i, (z, y, x), voxels) for everything there is of the blocks (n, 3) (counted in blocks of 64 voxels):
        voxels that begin at (z, y, x) inside block i"""
        raise NotImplementedError

    def read(self, lo, hi) -> np.ndarray:
        """The voxels of a box as uint8. lo and hi are multiples of 64; outside the scan everything is 0."""
        lo, hi = np.asarray(lo), np.asarray(hi)
        assert not (lo % BLOCK).any() and not (hi % BLOCK).any()
        sides = [np.arange(a // BLOCK, b // BLOCK) for a, b in zip(lo, hi)]
        blocks = np.stack(np.meshgrid(*sides, indexing="ij"), -1).reshape(-1, 3)
        out = np.zeros(tuple(hi - lo), np.uint8)

        def put(i, at, voxels):
            z, y, x = blocks[i] * BLOCK - lo + at
            out[z : z + voxels.shape[0], y : y + voxels.shape[1], x : x + voxels.shape[2]] = voxels

        self._pieces(blocks, put)
        return out

    def sparse(self, lo, need: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The needed blocks of a box that is too large to hold whole: (table, data). The table says for every block of the
        box which entry of data (n + 1, 64, 64, 64) it is; entry 0 is empty."""
        at = np.argwhere(need)
        table, data = np.zeros(need.shape, np.int32), np.zeros((len(at) + 1, BLOCK, BLOCK, BLOCK), np.uint8)

        def put(i, start, voxels):
            z, y, x = start
            data[i + 1, z : z + voxels.shape[0], y : y + voxels.shape[1], x : x + voxels.shape[2]] = voxels
            table[tuple(at[i])] = i + 1

        self._pieces(at + np.asarray(lo) // BLOCK, put)
        return table, data


class ArrayVolume(Volume):
    """A numpy array as a volume, for tests and for small scans that fit into memory"""

    def __init__(self, voxels: np.ndarray):
        self.voxels, self.shape = voxels, voxels.shape

    def _pieces(self, blocks, put):
        for i, b in enumerate(blocks):
            if (b >= 0).all():
                z, y, x = b * BLOCK
                v = self.voxels[z : z + BLOCK, y : y + BLOCK, x : x + BLOCK]
                if v.size:
                    put(i, (0, 0, 0), v)


class FastVolume(Volume):
    """A "-fast-" volume: shards that hold 64^3 chunks coded with vc-delta3d, and at their end where each one lies"""

    def __init__(self, url: str, meta: dict, cache: Cache | None, threads: int):
        self.url, self.cache, self.shape = url, cache, tuple(meta["shape"])
        self.side = meta["chunk_grid"]["configuration"]["chunk_shape"][0] // BLOCK  # chunks along a shard
        self.web, self.cpu = ThreadPoolExecutor(48), ThreadPoolExecutor(threads)
        self.index: dict[tuple, np.ndarray | None] = {}

    def _load_index(self, shard: tuple) -> None:
        """(chunks of a shard, 2): offset and size of each"""
        name = "index/%d/%d/%d" % shard
        raw = self.cache.load([name]).get(name) if self.cache else None
        if raw is None:
            size = self.side**3 * 16 + 4
            raw = get("%s/c/%d/%d/%d" % (self.url, *shard), f"-{size}", size) or b""
            if self.cache:
                self.cache.store({name: raw})
        self.index[shard] = np.frombuffer(raw[:-4], "<u8").reshape(-1, 2) if raw else None

    def _requests(self, shard: tuple, chunks: list[int]) -> list[tuple]:
        """The chunks of a shard in as few requests as possible: neighbours in the file come together"""
        index, runs = self.index[shard], []
        for c in sorted(chunks, key=lambda c: index[c, 0]):
            start, end = int(index[c, 0]), int(index[c, 0] + index[c, 1])
            if runs and start - runs[-1][2] <= 65536 and runs[-1][2] - runs[-1][1] < 4 << 20:
                runs[-1][3].append(c)
                runs[-1][2] = end
            else:
                runs.append([shard, start, end, [c]])
        return runs

    def _fetch(self, run) -> dict[tuple, bytes]:
        shard, start, end, chunks = run
        raw = get("%s/c/%d/%d/%d" % (self.url, *shard), f"{start}-{end - 1}", end - start)
        if raw is None:
            raise OSError(f"{self.url}: shard {shard} has gone")
        index = self.index[shard]
        return {(shard, c): raw[int(index[c, 0]) - start : int(index[c, 0] + index[c, 1]) - start] for c in chunks}

    def _pieces(self, blocks, put):
        inside = np.flatnonzero(((blocks >= 0) & (blocks * BLOCK < np.array(self.shape))).all(1))
        shards, own = np.divmod(blocks[inside], self.side)
        numbers = (own[:, 0] * self.side + own[:, 1]) * self.side + own[:, 2]
        keys = [(tuple(map(int, s)), int(n)) for s, n in zip(shards, numbers)]
        list(self.web.map(self._load_index, {s for s, _ in keys} - self.index.keys()))
        there = [(i, k) for i, k in zip(inside, keys) if self.index[k[0]] is not None and self.index[k[0]][k[1], 0] != EMPTY]
        name = {k: "%d/%d/%d/%d" % (*k[0], k[1]) for _, k in there}
        old = self.cache.load(list(name.values())) if self.cache else {}
        raw = {k: old[n] for k, n in name.items() if n in old}
        missing: dict[tuple, list[int]] = {}
        for k in name.keys() - raw.keys():
            missing.setdefault(k[0], []).append(k[1])
        runs = [r for shard, chunks in missing.items() for r in self._requests(shard, chunks)]
        for part in self.web.map(self._fetch, runs):
            raw.update(part)
            if self.cache:
                self.cache.store({name[k]: v for k, v in part.items()})

        def decode(job):
            i, k = job
            voxels = np.frombuffer(vc_delta3d.decompress(raw[k], BLOCK**3), np.uint8)
            put(i, (0, 0, 0), voxels.reshape(BLOCK, BLOCK, BLOCK))

        list(self.cpu.map(decode, there))


class PlainVolume(Volume):
    """An ordinary zarr 2 array, on the web or in a folder"""

    def __init__(self, url: str, meta: dict, cache: Cache | None, threads: int):
        self.url, self.cache, self.shape = url, cache, tuple(meta["shape"])
        self.chunk, self.between = np.array(meta["chunks"]), meta.get("dimension_separator", ".")
        self.kind, self.order = np.dtype(meta["dtype"]), meta.get("order", "C")
        if self.kind.kind != "u" or self.kind.itemsize > 2 or len(self.shape) != 3 or meta.get("filters"):
            raise SystemExit(f"{url}: only 3-D arrays of unsigned 8 or 16 bits without filters are supported")
        self.codec = numcodecs.get_codec(meta["compressor"]) if meta.get("compressor") else None
        self.pool = ThreadPoolExecutor(max(threads, 16))

    def _load(self, chunk: tuple) -> np.ndarray | None:
        name = self.between.join(map(str, chunk))
        if not self.url.startswith("http"):
            file = Path(self.url) / name
            raw = file.read_bytes() if file.exists() else None
        else:
            raw = self.cache.load([name]).get(name) if self.cache else None
            if raw is None:
                raw = get(f"{self.url}/{name}") or b""
                if self.cache:
                    self.cache.store({name: raw})
        if not raw:
            return None
        voxels = np.frombuffer(self.codec.decode(raw) if self.codec else raw, self.kind)
        voxels = voxels.reshape(tuple(self.chunk), order=self.order)
        return voxels if self.kind.itemsize == 1 else (voxels >> 8).astype(np.uint8)

    def _pieces(self, blocks, put):
        wanted: dict[tuple, list[int]] = {}  # every stored chunk, and the blocks it has a part of
        for i, b in enumerate(blocks):
            if (b < 0).any() or (b * BLOCK >= self.shape).any():
                continue
            first, last = b * BLOCK // self.chunk, np.minimum((b + 1) * BLOCK, self.shape) - 1
            for c in np.ndindex(*(last // self.chunk - first + 1)):
                wanted.setdefault(tuple(map(int, first + c)), []).append(i)

        def job(chunk):
            voxels = self._load(chunk)
            if voxels is None:
                return
            start = np.array(chunk) * self.chunk
            for i in wanted[chunk]:
                lo, hi = blocks[i] * BLOCK, (blocks[i] + 1) * BLOCK
                a, b = np.maximum(lo, start), np.minimum(np.minimum(hi, start + self.chunk), self.shape)
                put(i, tuple(a - lo), voxels[tuple(slice(s, e) for s, e in zip(a - start, b - start))])

        list(self.pool.map(job, wanted))


def open_volume(source, cache: Path | None = None, threads: int = 4) -> Volume:
    """A volume from the URL or folder of an OME-Zarr (its full-size level 0 is used) or of one zarr array, or from a numpy array"""
    if isinstance(source, Volume):
        return source
    if isinstance(source, np.ndarray):
        return ArrayVolume(source)
    base = str(source).rstrip("/").replace("s3://vesuvius-challenge-open-data", BUCKET)
    web = base.startswith("http")
    for url in (base + "/0", base):
        for name, kind in (("zarr.json", FastVolume), (".zarray", PlainVolume)):
            file = Path(url) / name
            store = None
            if web and cache:
                store = Cache(Path(cache) / (re.sub(r"[^\w.-]+", "_", url.split("//")[1])[-160:] + ".sqlite"))
            raw = store.load([name]).get(name) if store else None
            if raw is None:
                raw = get(f"{url}/{name}") if web else file.read_bytes() if file.exists() else None
                if store:  # that there is nothing is kept too, so that a second run needs no web
                    store.store({name: raw or b""})
            if not raw:
                continue
            meta = json.loads(raw)
            if kind is FastVolume:
                if meta.get("node_type") != "array":
                    continue
                if not web or "vc-delta3d" not in raw.decode():
                    raise SystemExit(f"{url}: of zarr 3 only the Vesuvius Challenge's '-fast-' volumes on the web are supported")
            return kind(url, meta, store, threads)
    raise SystemExit(f"no zarr array found at {source}")


def default_cache() -> Path:
    return Path(os.environ.get("LAYERCOUNT_CACHE") or Path.home() / ".cache" / "layercount")
