"""Side view of the last built tile (data/work/grid_tile.npy) for review.

    python scripts/section.py x0 z0 x1 z1 [depth] [out.png]

World block coordinates of a straight line; looks at the line from its left side and shows the
nearest non-air block within `depth` blocks behind it (default 12). y 55..175, 3 px per block.
"""
import json
import sys

import numpy as np
from PIL import Image

import config as C
from blocks import block_rgb

x0, z0, x1, z1 = map(float, sys.argv[1:5])
depth = int(sys.argv[5]) if len(sys.argv) > 5 else 12
out = sys.argv[6] if len(sys.argv) > 6 else str(C.WORK / "section.png")
meta = json.load(open(C.WORK / "grid_tile.json"))
G = np.load(C.WORK / "grid_tile.npy", mmap_mode="r")
rgb = np.array([block_rgb(s) for s in meta["states"]], np.uint8)
air = np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in meta["states"]])
L = int(np.hypot(x1 - x0, z1 - z0))
ux, uz = (x1 - x0) / L, (z1 - z0) / L
nx, nz = uz, -ux                      # look direction (into the screen)
ylo, yhi = 55, 175
img = np.full((yhi - ylo, L, 3), (200, 225, 255), np.uint8)
for i in range(L):
    done = np.zeros(yhi - ylo, bool)
    for d in range(depth):
        x = int(x0 + ux * i + nx * d) - meta["gx0"]
        z = int(z0 + uz * i + nz * d) - meta["gz0"]
        if not (0 <= x < G.shape[0] and 0 <= z < G.shape[1]):
            continue
        col = np.asarray(G[x, z, ylo:yhi])
        vis = ~air[col] & ~done
        shade = 1 - 0.035 * d
        img[vis, i] = (rgb[col[vis]] * shade).astype(np.uint8)
        done |= ~air[col]
Image.fromarray(img[::-1]).resize((L * 3, (yhi - ylo) * 3), Image.NEAREST).save(out)
print(out)
