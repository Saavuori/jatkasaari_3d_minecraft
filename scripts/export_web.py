"""Export part of the built world for the 3D viewer on the project page (docs/index.html).

    python scripts/export_web.py [X0 Z0 X1 Z1] [--out docs/site/world.bin.gz]

Only the outside shell is exported: for every column, the blocks from just above the lowest neighbouring column top
up to its own top. That is everything you can see from outside and above. Interiors and the ground below the
surface are left out. The browser turns the shell into a mesh (docs/site/viewer.js).

File layout (little-endian):
  magic "HMC1", u16 W, u16 D, i16 X0, i16 Z0, u16 Y0, u16 palette size P
  P × (r, g, b, flags) bytes; flags bit 0 = water (surface drawn, sides not), index 0 = air
  W*D bytes: top    (y of the column's highest block - Y0 + 1; 0 = empty column)
  W*D bytes: start  (y of the first exported block - Y0)
  then, column after column (z-major: z, then x), (top - start) palette indices, bottom up
"""
import gzip
import struct
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from blocks import block_rgb  # noqa: E402
from render_view import AIR, load  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def export(x0, z0, x1, z1, out, y0=40, y1=200):
    A, names = load(x0, z0, x1, z1, y0, y1)              # [x, z, y]
    W, D, H = A.shape
    air = np.array([n in AIR for n in names])
    water = np.array([n.startswith("minecraft:water") or n.endswith("seagrass") or n.endswith("kelp")
                      or n.endswith("kelp_plant") for n in names])
    solid = ~air[A]
    # column top: highest solid (water counts: it is the surface)
    any_ = solid.any(2)
    top = np.where(any_, H - 1 - np.argmax(solid[:, :, ::-1], axis=2), -1)
    # the lowest neighbour top; outside the box counts as the bottom, so the box edges show a cut
    pad = np.pad(top, 1, constant_values=-1)
    nmin = np.minimum.reduce([pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
    start = np.clip(np.minimum(nmin + 1, top), 0, None)
    start = np.where(top < 0, 0, start)
    # remap block ids to a compact palette (index 0 = air)
    used = np.unique(A[solid])
    remap = np.zeros(len(names), np.uint8)
    pal = [(0, 0, 0, 0)]
    for i in used:
        if air[i]:
            continue
        remap[i] = len(pal)
        r, g, b = block_rgb(names[i])
        pal.append((r, g, b, 1 if water[i] else 0))
    if len(pal) > 256:
        sys.exit(f"{len(pal)} colours, more than 256")
    P = remap[A]
    P[~solid] = 0
    # shell bytes, column by column, z-major
    topb = (top + 1).astype(np.uint8)
    startb = start.astype(np.uint8)
    yy = np.arange(H)[None, None, :]
    mask = (yy >= start[:, :, None]) & (yy <= top[:, :, None])
    shell = P.transpose(1, 0, 2)[mask.transpose(1, 0, 2)]   # z-major, then x, then y ascending
    head = b"HMC1" + struct.pack("<HHhhHH", W, D, x0, z0, y0, len(pal))
    body = head + bytes(np.array(pal, np.uint8).ravel()) + topb.T.tobytes() + startb.T.tobytes() + shell.tobytes()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    gz_body = gzip.compress(body, 9)
    out.write_bytes(gz_body if out.suffix == ".gz" else body)
    gz = len(gz_body)
    print(f"wrote {out}: {W}x{D} columns, {len(pal)} colours, {len(shell):,} shell blocks, "
          f"{len(body) / 1e6:.1f} MB ({gz / 1e6:.1f} MB gzipped)")


def main(argv):
    args = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or not argv[i - 1].startswith("--"))]
    opt = dict(zip(argv, argv[1:]))
    box = list(map(int, args[:4])) if len(args) >= 4 else [0, 560, 1400, 1900]
    export(*box, opt.get("--out", ROOT / "docs" / "site" / "world.bin.gz"))


if __name__ == "__main__":
    main(sys.argv[1:])
