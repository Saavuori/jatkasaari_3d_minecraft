"""Voxelise the 2017 reality mesh (level 19 tiles) into 1 m coloured voxels.

Output data/work/mesh_vox.npz with arrays x, z, h (column x/z in data-box coordinates: x = E - E_MIN,
z = N_MAX - N; height bin), rgb, n.
Height bin hb = floor(height_m) + H_OFF, so height_m in [hb - H_OFF, hb - H_OFF + 1).
"""
import io
import re
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image

from config import RAW, WORK, E_MIN as E0, N_MAX as N0, SIZE_X, SIZE_Z   # box coordinates

ORIGIN_E, ORIGIN_N = 25490000.0, 6668000.0   # from metadata.xml
LEVEL = "L19"
DENSITY = 20.0    # samples per m^2
H_OFF = 16        # height bin offset (allows down to -16 m)
H_BINS = 256
rng = np.random.default_rng(1)


def parse_obj(text):
    v, vt, faces, fvt = [], [], [], []
    textured = True
    for line in text.splitlines():
        if line.startswith("v "):
            v.append(line[2:])
        elif line.startswith("vt "):
            vt.append(line[3:])
        elif line.startswith("usemtl"):
            textured = not line.endswith("_untextured")
        elif line.startswith("f ") and textured:
            parts = line[2:].split()
            if len(parts) != 3 or "/" not in parts[0]:
                continue
            a = [p.split("/") for p in parts]
            faces.append([int(x[0]) - 1 for x in a])
            fvt.append([int(x[1]) - 1 for x in a])
    if not faces:
        return None
    V = np.array(" ".join(v).split(), dtype=np.float64).reshape(-1, 3)
    T = np.array(" ".join(vt).split(), dtype=np.float64).reshape(-1, 2)
    return V, T, np.array(faces), np.array(fvt)


def process(args):
    zpath, names = args
    zf = zipfile.ZipFile(zpath)
    keys_all, col_all = [], []
    for name in names:
        res = parse_obj(zf.read(name).decode())
        if res is None:
            continue
        V, T, F, FT = res
        E = V[:, 0] + ORIGIN_E
        N = V[:, 1] + ORIGIN_N
        if E.max() < E0 or E.min() > E0 + SIZE_X or N.min() > N0 or N.max() < N0 - SIZE_Z:
            continue
        jpg = name[:-4] + "_0.jpg"
        try:
            tex = np.asarray(Image.open(io.BytesIO(zf.read(jpg))).convert("RGB"))
        except KeyError:
            continue
        P = np.stack([E - E0, N0 - N, V[:, 2]], axis=1)  # x, z, h
        a, b, c = P[F[:, 0]], P[F[:, 1]], P[F[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        cnt = np.maximum(1, np.ceil(area * DENSITY)).astype(np.int64)
        idx = np.repeat(np.arange(len(F)), cnt)
        r1, r2 = rng.random(len(idx)), rng.random(len(idx))
        flip = r1 + r2 > 1
        r1[flip], r2[flip] = 1 - r1[flip], 1 - r2[flip]
        w0 = 1 - r1 - r2
        pts = a[idx] * w0[:, None] + b[idx] * r1[:, None] + c[idx] * r2[:, None]
        ta, tb, tc = T[FT[idx, 0]], T[FT[idx, 1]], T[FT[idx, 2]]
        uv = ta * w0[:, None] + tb * r1[:, None] + tc * r2[:, None]
        H, W = tex.shape[:2]
        px = np.clip((uv[:, 0] * W).astype(int), 0, W - 1)
        py = np.clip(((1 - uv[:, 1]) * H).astype(int), 0, H - 1)
        col = tex[py, px].astype(np.uint32)
        ix = np.floor(pts[:, 0]).astype(np.int64)
        iz = np.floor(pts[:, 1]).astype(np.int64)
        ih = np.floor(pts[:, 2]).astype(np.int64) + H_OFF
        ok = (ix >= 0) & (ix < SIZE_X) & (iz >= 0) & (iz < SIZE_Z) & (ih >= 0) & (ih < H_BINS)
        key = (ix[ok] * SIZE_Z + iz[ok]) * H_BINS + ih[ok]
        u, inv = np.unique(key, return_inverse=True)
        sums = np.zeros((len(u), 4), np.uint32)
        np.add.at(sums, inv, np.column_stack([col[ok], np.ones(ok.sum(), np.uint32)]))
        keys_all.append(u)
        col_all.append(sums)
    if not keys_all:
        return np.zeros(0, np.int64), np.zeros((0, 4), np.uint32)
    return np.concatenate(keys_all), np.concatenate(col_all)


def main():
    jobs = []
    for z in sorted((RAW / "mesh").glob("*.zip")):
        names = [n for n in zipfile.ZipFile(z).namelist() if f"_{LEVEL}_" in n and n.endswith(".obj")]
        for i in range(0, len(names), 200):
            jobs.append((str(z), names[i:i + 200]))
    print(len(jobs), "jobs", flush=True)
    keys, cols = [], []
    with ProcessPoolExecutor(max_workers=10) as ex:
        for i, (k, c) in enumerate(ex.map(process, jobs)):
            keys.append(k)
            cols.append(c)
            if i % 10 == 0:
                print(f"{i}/{len(jobs)}", flush=True)
    k = np.concatenate(keys)
    c = np.concatenate(cols)
    u, inv = np.unique(k, return_inverse=True)
    sums = np.zeros((len(u), 4), np.uint64)
    np.add.at(sums, inv, c)
    rgb = (sums[:, :3] / sums[:, 3:4]).astype(np.uint8)
    hb = (u % H_BINS).astype(np.int16)
    col = u // H_BINS
    x = (col // SIZE_Z).astype(np.int16)
    zz = (col % SIZE_Z).astype(np.int16)
    WORK.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(WORK / "mesh_vox.npz", x=x, z=zz, h=hb, rgb=rgb,
                        n=np.minimum(sums[:, 3], 65535).astype(np.uint16), h_off=H_OFF)
    print("voxels:", len(u))


if __name__ == "__main__":
    sys.exit(main())
