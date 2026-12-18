"""Per-tile cache of the plain map, so a change to one feature rebuilds only the tiles it touches.

Stage "base" = everything build.build_tile does before the features run: terrain, sea, roads, bridges,
rails and the generic buildings (plus the dem-phase features, which shape the terrain). It depends only
on the input data, the core code and the dem features, so it is cached per tile under
data/work/cache/<tile>/base_<key>.* with a key made of all of those. Several checkouts (git worktrees
of parallel agents, see scripts/worktree.py) share one cache folder: files are named by key and written
atomically, so a reader never sees a half-written or mismatched base.

A tile's *output* key adds the digests of every feature that touches the tile grid. The manifest
out/build_manifest.json (per checkout, like out/region) remembers, per tile, the output key its regions
were last written with: build.py --changed rebuilds a tile only when its output key differs.
Per-tile previews and reports go to data/work/tiles/<tile>/ (per checkout).
"""
import os
import hashlib
import json
import pickle
import time
import zlib
from pathlib import Path

import numpy as np

import config as C

CACHE = C.WORK / "cache"
MANIFEST = C.OUT / "build_manifest.json"
TILES = C.WORK / "tiles"
# code that shapes the plain map (a change rebuilds every tile)
CORE_FILES = ["scripts/build.py", "scripts/blocks.py", "scripts/config.py", "scripts/bridges.py",
              "scripts/tilecache.py"]
# writer and feature-runner code: a change rewrites the regions but keeps the base cache
WRITE_FILES = ["scripts/mca.py", "scripts/features.py", "scripts/extras.py"]
# input data (hashed by size + modification time, they are large)
INPUT_GLOBS = [("raw", "dem_2021_1m.tif"), ("raw", "osm.json"), ("raw", "Rakennukset_alue_rekisteritiedot.json"),
               ("raw", "merialue.json"), ("raw", "muut_vesialueet.json"), ("raw", "bridge_photos/*"),
               ("work", "ortho_1m.png"), ("work", "mesh2024_vox.npz")]   # = config.MESH_VOX


def tile_name(core):
    return f"t{core[0]}_{core[1]}"


def _files_digest(paths):
    h = hashlib.sha256()
    for rel in paths:
        p = C.ROOT / rel
        h.update(rel.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else b"<missing>")   # CRLF/LF alike
    return h.hexdigest()[:16]


def _inputs_digest():
    h = hashlib.sha256()
    for base, pattern in INPUT_GLOBS:
        root = C.RAW if base == "raw" else C.WORK
        for p in sorted(root.glob(pattern)):
            if p.is_file():
                st = p.stat()
                h.update(f"{base}/{p.relative_to(root).as_posix()}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def base_key(core, dem_features):
    parts = [str(core), str(C.MARGIN), _files_digest(CORE_FILES), _inputs_digest()]
    parts += [f"{f.id}:{f.digest()}" for f in dem_features]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:20]


def output_key(bkey, features):
    parts = [bkey, _files_digest(WRITE_FILES)] + [f"{f.id}:{f.digest()}" for f in features]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:20]


# ---------------------------------------------------------------- base snapshot
def _paths(core, key):
    d = CACHE / tile_name(core)
    return d, d / f"base_{key}.bin", d / f"base_{key}.pkl"


def _atomic_write(path, data):
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def load_base(core, key):
    """The cached base stage of a tile, or None. Returns dict with G (palette ids remapped by caller)."""
    d, gpath, mpath = _paths(core, key)
    if not (gpath.exists() and mpath.exists()):
        return None
    try:
        meta = pickle.loads(mpath.read_bytes())
    except Exception:
        return None
    if meta.get("key") != key:
        return None
    t0 = time.time()
    raw = zlib.decompress(gpath.read_bytes())
    G = np.frombuffer(raw, dtype=meta["dtype"]).reshape(meta["shape"]).copy()
    meta["G"] = G
    print(f"  base from cache ({time.time() - t0:.0f}s)", flush=True)
    return meta


def save_base(core, key, G, states, **arrays):
    d, gpath, mpath = _paths(core, key)
    d.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    _atomic_write(gpath, zlib.compress(np.ascontiguousarray(G).tobytes(), 1))
    meta = dict(key=key, dtype=str(G.dtype), shape=G.shape, states=list(states), saved=time.time(), **arrays)
    _atomic_write(mpath, pickle.dumps(meta, protocol=pickle.HIGHEST_PROTOCOL))   # written last: marks it whole
    # keep the 3 newest keys per tile (parallel checkouts may use different code for a while)
    old = sorted(d.glob("base_*.pkl"), key=lambda p: p.stat().st_mtime, reverse=True)[3:]
    for p in old + list(d.glob("base_grid.bin")) + list(d.glob("base_meta.pkl")):
        for q in (p, p.with_suffix(".bin")):
            try:
                q.unlink()
            except OSError:
                pass
    print(f"  base cached ({gpath.stat().st_size / 1e6:.0f} MB, {time.time() - t0:.0f}s)", flush=True)


def remap(G, cached_states, P):
    """Cached grids hold ids of the palette of the run that saved them: map to this run's ids."""
    cached_states = list(cached_states)
    if P.states == cached_states[:len(P.states)]:
        for st in cached_states:          # this run's palette is a prefix: extend it, ids stay
            P(st)
        return G
    if cached_states == P.states[:len(cached_states)]:
        return G
    lut = np.array([P(s) for s in cached_states], G.dtype)
    return lut[G]


# ---------------------------------------------------------------- manifest
def manifest():
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {"tiles": {}, "regions": {}}


def save_manifest(m):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:20]
