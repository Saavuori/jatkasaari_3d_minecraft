"""Export the built world for the 3D viewer on the project page (docs/index.html, docs/site/viewer.js).

    python scripts/export_web.py            # whole world -> docs/site/world/ (~1-2 min)

Writes, all gzipped:
  world/tiles.json            box, tile size, list of tiles
  world/lod.bin.gz            the whole map at 4 m: per cell the highest block and the mean top colour
  world/t_<tx>_<tz>.bin.gz    one 256 × 256 tile at full detail

Only the outside shell of a tile is exported: for every column, the blocks from just above the lowest
neighbouring column top up to its own top. That is everything you can see from outside and above;
interiors and the ground below the surface are left out. The browser meshes it.

Tile layout (little-endian):
  magic "HMC2", u16 W, u16 D, i16 X0, i16 Z0, u16 Y0, u16 palette size P
  P × (r, g, b, flags) bytes; flags bit 0 = water (surface drawn, sides only at the map edge); index 0 = air
  (W+2)*(D+2) bytes: top, with a one-column apron from the neighbouring tiles (y of the highest block - Y0 + 1;
                     0 = empty or outside the map), z-major
  W*D bytes: start   (y of the first exported block - Y0), z-major
  then, column after column (z-major), (top - start) palette indices, bottom up
LOD layout: magic "HML1", u16 CW, u16 CD, i16 X0, i16 Z0, u16 Y0, u16 cell; CW*CD heights (as top); CW*CD*3 rgb
"""
import gzip
import json
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
from blocks import block_rgb  # noqa: E402
from render_view import AIR, load  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
TILE, CELL, Y0, Y1 = 256, 4, 40, 200
X0, X1, Z0, Z1 = -3200, 4600, -1500, 2700          # data box (deploy.sh X0 X1 Z0 Z1)


def is_water(n):
    return n.startswith("minecraft:water") or n.endswith(("seagrass", "kelp", "kelp_plant"))


def tile(tx, tz):
    """(tile bytes, top[W, D] of the core, top colours [W, D, 3]) of one tile."""
    x0, z0 = X0 + tx * TILE, Z0 + tz * TILE
    x1, z1 = min(x0 + TILE, X1), min(z0 + TILE, Z1)
    ax0, az0, ax1, az1 = max(x0 - 1, X0), max(z0 - 1, Z0), min(x1 + 1, X1), min(z1 + 1, Z1)
    A, names = load(ax0, az0, ax1, az1, Y0, Y1)                      # [x, z, y] with apron where there is map
    air = np.array([n in AIR for n in names])
    water = np.array([is_water(n) for n in names])
    solid = ~air[A]
    H = A.shape[2]
    top_a = np.where(solid.any(2), H - 1 - np.argmax(solid[:, :, ::-1], axis=2), -1)
    # top with a full one-column apron (outside the map = -1)
    T = np.full((x1 - x0 + 2, z1 - z0 + 2), -1)
    T[ax0 - x0 + 1:ax1 - x0 + 1, az0 - z0 + 1:az1 - z0 + 1] = top_a
    cx, cz = x0 - ax0, z0 - az0                                       # core offset inside A
    W, D = x1 - x0, z1 - z0
    core = A[cx:cx + W, cz:cz + D]
    top = T[1:-1, 1:-1]
    nmin = np.minimum.reduce([T[:-2, 1:-1], T[2:, 1:-1], T[1:-1, :-2], T[1:-1, 2:]])
    start = np.where(top < 0, 0, np.clip(np.minimum(nmin + 1, top), 0, None))
    csolid = solid[cx:cx + W, cz:cz + D]
    used = np.unique(core[csolid])
    remap = np.zeros(len(names), np.uint8)
    pal = [(0, 0, 0, 0)]
    for i in used:
        remap[i] = len(pal)
        pal.append((*block_rgb(names[i]), 1 if water[i] else 0))
    if len(pal) > 256:
        sys.exit(f"tile {tx},{tz}: {len(pal)} colours, more than 256")
    P = remap[core]
    P[~csolid] = 0
    yy = np.arange(H)[None, None, :]
    mask = (yy >= start[:, :, None]) & (yy <= top[:, :, None])
    shell = P.transpose(1, 0, 2)[mask.transpose(1, 0, 2)]
    body = (b"HMC2" + struct.pack("<HHhhHH", W, D, x0, z0, Y0, len(pal)) + bytes(np.array(pal, np.uint8).ravel())
            + (T + 1).astype(np.uint8).T.tobytes() + start.astype(np.uint8).T.tobytes() + shell.tobytes())
    # top colours for the overview
    rgbtab = np.array([p[:3] for p in pal], np.float32)
    tc = np.zeros((W, D, 3), np.float32)
    has = top >= 0
    xs, zs = np.nonzero(has)
    tc[xs, zs] = rgbtab[P[xs, zs, top[xs, zs]]]
    if top.max() >= H - 1:
        print(f"  tile {tx},{tz}: something reaches y {Y1 - 1}, the top of the export")
    return body, top, tc


def main():
    out = ROOT / "docs" / "site" / "world"
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("t_*.bin.gz"):
        f.unlink()
    NX, NZ = -(-(X1 - X0) // TILE), -(-(Z1 - Z0) // TILE)
    CW, CD = (X1 - X0) // CELL, (Z1 - Z0) // CELL
    lod_h = np.zeros((CW, CD), np.uint8)
    lod_c = np.zeros((CW, CD, 3), np.uint8)
    tiles, total = [], 0
    for tz in range(NZ):
        for tx in range(NX):
            body, top, tc = tile(tx, tz)
            gz = gzip.compress(body, 9)
            (out / f"t_{tx}_{tz}.bin.gz").write_bytes(gz)
            tiles.append([tx, tz, len(gz)])
            total += len(gz)
            # 4 m overview cells of this tile: highest block, mean top colour of the columns with something
            W, D = top.shape
            cw, cd = W // CELL, D // CELL
            t4 = top[:cw * CELL, :cd * CELL].reshape(cw, CELL, cd, CELL)
            c4 = tc[:cw * CELL, :cd * CELL].reshape(cw, CELL, cd, CELL, 3)
            n = (t4 >= 0).sum((1, 3))
            ox, oz = tx * TILE // CELL, tz * TILE // CELL
            lod_h[ox:ox + cw, oz:oz + cd] = (t4.max((1, 3)) + 1).astype(np.uint8)
            lod_c[ox:ox + cw, oz:oz + cd] = (c4.sum((1, 3)) / np.maximum(n, 1)[..., None]).astype(np.uint8)
        print(f"row {tz + 1}/{NZ}  ({total / 1e6:.1f} MB so far)", flush=True)
    lod = (b"HML1" + struct.pack("<HHhhHH", CW, CD, X0, Z0, Y0, CELL)
           + lod_h.T.tobytes() + lod_c.transpose(1, 0, 2).tobytes())
    lgz = gzip.compress(lod, 9)
    (out / "lod.bin.gz").write_bytes(lgz)
    (out / "tiles.json").write_text(json.dumps({
        "box": [X0, Z0, X1, Z1], "tile": TILE, "cell": CELL, "y0": Y0, "spawn": [829, 72, 979],
        "tiles": tiles}), encoding="utf-8")
    old = ROOT / "docs" / "site" / "world.bin.gz"
    if old.exists():
        old.unlink()
    print(f"wrote {len(tiles)} tiles ({total / 1e6:.1f} MB) and the overview ({len(lgz) / 1e6:.1f} MB) to {out}")


if __name__ == "__main__":
    main()
