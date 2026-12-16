"""The city's 2024 reality mesh (3D Tiles, kartta.hel.fi/3d/mesh/Helsinki_2024) -> 1 m coloured voxels.

    python scripts/mesh2024.py                        # the whole data box (~2 GB of tiles the first time)
    python scripts/mesh2024.py X0 Z0 X1 Z1 [--gerr 1.5] [--out FILE]   # a world box only

Writes data/work/mesh2024_vox.npz, which build.py uses for building shapes, wall colours and tree canopies
(config.MESH_VOX).

Same output format as mesh_voxels.py (the 2017 mesh): x, z, h, rgb, n, h_off.
Tiles are cached in data/raw/mesh2024/. The mesh is Draco-compressed glTF in b3dm, y-up, around RTC_CENTER
in ECEF (EPSG:4978). Heights come out ellipsoidal; the offset to N2000 is measured against the 2021 DEM.
"""
import io
import json
import math
import struct
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import trimesh
from pyproj import Transformer

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

BASE = "https://kartta.hel.fi/3d/mesh/Helsinki_2024/"
UA = {"User-Agent": "helsinki-mc-builder/0.2"}
CACHE = C.RAW / "mesh2024"
DENSITY, H_OFF, H_BINS = 20.0, 16, 256
E0, N0 = C.E_MIN, C.N_MAX                       # data-box origin of mesh_vox (x = E - E0, z = N0 - N)
WX, WZ = 25494400, 6672500                       # world origin (x = E - WX, z = WZ - N)
rng = np.random.default_rng(1)


def get(path):
    f = CACHE / path
    if f.exists():
        return f.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=UA), timeout=120) as r:
        b = r.read()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b)
    return b


def select(box_rad, gerr):
    """Content paths of the coarsest tiles with geometric error <= gerr that touch the box."""
    L0, B0, L1, B1 = box_rad
    hit = lambda r: not (r[2] < L0 or r[0] > L1 or r[3] < B0 or r[1] > B1)
    out = []

    def visit(path):
        d = json.loads(get(path))
        folder = path.rsplit("/", 1)[0] + "/" if "/" in path else ""
        st = [d["root"]]
        while st:
            n = st.pop()
            if not hit(n["boundingVolume"]["region"]):
                continue
            c = (n.get("content") or {}).get("uri")
            if c and c.endswith(".json"):
                visit(folder + c)
                continue
            if c and n["geometricError"] <= gerr:
                out.append(folder + c)
                continue
            st += n.get("children", [])
    visit("2/tileset.json")
    return out


def decode(path, ecef_to_grid):
    """(points [n, 3] as E, N, h_ellipsoidal per triangle corner, uv, faces, texture) of one tile."""
    b = get(path)
    ftj, ftb, btj, btb = struct.unpack("<4I", b[12:28])
    ft = json.loads(b[28:28 + ftj])
    rtc = np.array(ft.get("RTC_CENTER", [0, 0, 0]), np.float64)
    glb = b[28 + ftj + ftb + btj + btb:]
    scene = trimesh.load(io.BytesIO(glb), file_type="glb", process=False)
    parts = []
    for name, g in scene.geometry.items():
        # apply node transforms
        for node in scene.graph.geometry_nodes.get(name, []):
            M, _ = scene.graph[node]
            V = trimesh.transform_points(g.vertices, M)
            V = np.column_stack([V[:, 0], -V[:, 2], V[:, 1]]) + rtc          # glTF y-up -> z-up, ECEF
            E, N, h = ecef_to_grid.transform(V[:, 0], V[:, 1], V[:, 2])
            uv = getattr(g.visual, "uv", None)
            mat = getattr(g.visual, "material", None)
            tex = getattr(mat, "baseColorTexture", None) or getattr(mat, "image", None)
            if uv is None or tex is None:
                continue
            parts.append((np.column_stack([E, N, h]), np.asarray(uv), np.asarray(g.faces), np.asarray(tex.convert("RGB"))))
    return parts


def voxelize(parts, h_shift):
    keys, cols = [], []
    if not parts:
        return np.zeros(0, np.int64), np.zeros((0, 4), np.uint64)
    for P, T, F, tex in parts:
        Q = np.stack([P[:, 0] - E0, N0 - P[:, 1], P[:, 2] - h_shift], axis=1)
        a, b, c = Q[F[:, 0]], Q[F[:, 1]], Q[F[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        cnt = np.maximum(1, np.ceil(area * DENSITY)).astype(np.int64)
        idx = np.repeat(np.arange(len(F)), cnt)
        r1, r2 = rng.random(len(idx)), rng.random(len(idx))
        flip = r1 + r2 > 1
        r1[flip], r2[flip] = 1 - r1[flip], 1 - r2[flip]
        w0 = 1 - r1 - r2
        pts = a[idx] * w0[:, None] + b[idx] * r1[:, None] + c[idx] * r2[:, None]
        uv = T[F[idx, 0]] * w0[:, None] + T[F[idx, 1]] * r1[:, None] + T[F[idx, 2]] * r2[:, None]
        H, W = tex.shape[:2]
        px = np.clip((uv[:, 0] % 1 * W).astype(int), 0, W - 1)
        py = np.clip(((1 - uv[:, 1] % 1) * H).astype(int), 0, H - 1)   # trimesh keeps glTF v flipped like OBJ
        col = tex[py, px].astype(np.uint32)
        ix, iz = np.floor(pts[:, 0]).astype(np.int64), np.floor(pts[:, 1]).astype(np.int64)
        ih = np.floor(pts[:, 2]).astype(np.int64) + H_OFF
        ok = (ix >= 0) & (ix < C.SIZE_X) & (iz >= 0) & (iz < C.SIZE_Z) & (ih >= 0) & (ih < H_BINS)
        key = (ix[ok] * C.SIZE_Z + iz[ok]) * H_BINS + ih[ok]
        u, inv = np.unique(key, return_inverse=True)
        s = np.zeros((len(u), 4), np.uint32)
        np.add.at(s, inv, np.column_stack([col[ok], np.ones(ok.sum(), np.uint32)]))
        keys.append(u)
        cols.append(s)
    k, c = np.concatenate(keys), np.concatenate(cols)
    u, inv = np.unique(k, return_inverse=True)
    s = np.zeros((len(u), 4), np.uint64)
    np.add.at(s, inv, c)
    return u, s


H_SHIFT = 0.40    # ellipsoidal - N2000 at the mesh: ground columns of the whole box against the 2021 DEM


def batch(args):
    """Worker: decode and voxelize some tiles; also measure this batch's height offset against the DEM."""
    paths, = args
    ecef_to_grid = Transformer.from_pipeline(
        "+proj=pipeline +step +inv +proj=cart +ellps=GRS80 "
        "+step +proj=tmerc +lat_0=0 +lon_0=25 +k=1 +x_0=25500000 +y_0=0 +ellps=GRS80")
    parts = []
    for p in paths:
        try:
            parts += decode(p, ecef_to_grid)
        except Exception as e:                     # a broken tile must not stop the whole map
            print("  skipped", p, e, flush=True)
    if not parts:
        return np.zeros(0, np.int64), np.zeros((0, 4), np.uint64), None
    import rasterio
    P = np.concatenate([q[0] for q in parts])
    P = P[rng.choice(len(P), min(len(P), 20000), replace=False)]
    with rasterio.open(C.RAW / "dem_2021_1m.tif") as dem:
        inb = (P[:, 0] > E0) & (P[:, 0] < E0 + C.SIZE_X) & (P[:, 1] < N0) & (P[:, 1] > N0 - C.SIZE_Z)
        P = P[inb]
        d = np.array([v[0] for v in dem.sample(zip(P[:, 0], P[:, 1]))], np.float64) if len(P) else np.zeros(0)
    good = (d > -5) & (d < 60)
    off = float(np.percentile(P[good, 2] - d[good], 30)) if good.sum() > 500 else None
    u, s = voxelize(parts, H_SHIFT)
    return u, s, off


def whole(gerr, out):
    to_ll = Transformer.from_crs(3879, 4326, always_xy=True)
    lons, lats = to_ll.transform([E0, E0 + C.SIZE_X, E0, E0 + C.SIZE_X], [N0, N0, N0 - C.SIZE_Z, N0 - C.SIZE_Z])
    box = (math.radians(min(lons)), math.radians(min(lats)), math.radians(max(lons)), math.radians(max(lats)))
    paths = select(box, gerr)
    print(f"{len(paths)} tiles with error <= {gerr} m touch the data box", flush=True)
    done = [0]

    def fetch(p):
        n = len(get(p))
        done[0] += 1
        if done[0] % 500 == 0:
            print(f"  {done[0]}/{len(paths)} tiles fetched", flush=True)
        return n
    with ThreadPoolExecutor(12) as ex:
        total = sum(ex.map(fetch, paths))
    print(f"tiles: {total / 1e9:.2f} GB", flush=True)
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(paths[i:i + 40],) for i in range(0, len(paths), 40)]
    keys, sums, offs = [], [], []
    with ProcessPoolExecutor(max_workers=8) as ex:
        for i, (u, s, off) in enumerate(ex.map(batch, jobs)):
            keys.append(u)
            sums.append(s)
            if off is not None:
                offs.append(off)
            if i % 10 == 0:
                print(f"  {i + 1}/{len(jobs)} batches voxelized", flush=True)
    k, c = np.concatenate(keys), np.concatenate(sums)
    u, inv = np.unique(k, return_inverse=True)
    s = np.zeros((len(u), 4), np.uint64)
    np.add.at(s, inv, c)
    offs = np.array(offs)
    print(f"height offset per batch: median {np.median(offs):.2f} m, 10-90 % {np.percentile(offs, 10):.2f}"
          f"..{np.percentile(offs, 90):.2f} (used {H_SHIFT})", flush=True)
    save(u, s, out)


def save(u, s, out):
    rgb = (s[:, :3] / s[:, 3:4]).astype(np.uint8)
    col = u // H_BINS
    np.savez_compressed(out, x=(col // C.SIZE_Z).astype(np.int16), z=(col % C.SIZE_Z).astype(np.int16),
                        h=(u % H_BINS).astype(np.int16), rgb=rgb,
                        n=np.minimum(s[:, 3], 65535).astype(np.uint16), h_off=H_OFF)
    print(f"wrote {out}: {len(u):,} voxels")


def main(argv):
    opt = dict(zip([a for a in argv if a.startswith("--")], [argv[i + 1] for i, a in enumerate(argv) if a.startswith("--")]))
    nums = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or not argv[i - 1].startswith("--"))]
    out = Path(opt.get("--out", C.WORK / "mesh2024_vox.npz"))
    if not nums:
        return whole(float(opt.get("--gerr", 1.5)), out)
    x0, z0, x1, z1 = map(int, nums[:4])
    gerr = float(opt.get("--gerr", 1.5))
    to_ll = Transformer.from_crs(3879, 4326, always_xy=True)
    lons, lats = to_ll.transform([WX + x0, WX + x1, WX + x0, WX + x1], [WZ - z0, WZ - z0, WZ - z1, WZ - z1])
    box = (math.radians(min(lons)), math.radians(min(lats)), math.radians(max(lons)), math.radians(max(lats)))
    paths = select(box, gerr)
    print(f"{len(paths)} tiles with error <= {gerr} m touch the box", flush=True)
    with ThreadPoolExecutor(8) as ex:
        sizes = list(ex.map(lambda p: len(get(p)), paths))
    print(f"downloaded/cached {sum(sizes) / 1e6:.0f} MB", flush=True)
    # ECEF -> ETRS89 geographic 3D -> GK25 (heights stay ellipsoidal; shifted to N2000 below)
    ecef_to_grid = Transformer.from_pipeline(
        "+proj=pipeline +step +inv +proj=cart +ellps=GRS80 "
        "+step +proj=tmerc +lat_0=0 +lon_0=25 +k=1 +x_0=25500000 +y_0=0 +ellps=GRS80")
    parts = []
    with ThreadPoolExecutor(6) as ex:
        for p in ex.map(lambda p: decode(p, ecef_to_grid), paths):
            parts += p
    print(f"{len(parts)} textured meshes, {sum(len(p[2]) for p in parts):,} triangles", flush=True)
    # ellipsoid -> N2000: median difference to the DEM over the lowest mesh points (ground)
    import rasterio
    with rasterio.open(C.RAW / "dem_2021_1m.tif") as dem:
        P = np.concatenate([p[0] for p in parts])
        P = P[rng.choice(len(P), min(len(P), 200000), replace=False)]
        d = np.array([v[0] for v in dem.sample(zip(P[:, 0], P[:, 1]))], np.float64)
    good = (d > -5) & (d < 60)
    diff = P[good, 2] - d[good]
    h_shift = float(np.percentile(diff, 30))     # most samples are ground or near it
    print(f"ellipsoidal - N2000 offset {h_shift:.2f} m (median of all {np.median(diff):.2f})", flush=True)
    u, s = voxelize(parts, h_shift)
    save(u, s, out)


if __name__ == "__main__":
    main(sys.argv[1:])
