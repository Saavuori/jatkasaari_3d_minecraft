"""Isometric 3D picture of part of the built world, read straight from out/region.

    python scripts/render_view.py X0 Z0 X1 Z1 OUT.png [--scale 2] [--from sw|se|nw|ne] [--y0 50] [--y1 200]

The camera looks down at about 30 degrees from the chosen corner (default south-west). Every block face that
touches air is painted with the block's map colour (blocks.block_rgb), top faces full brightness and the two
visible side faces darker, nearest faces last. Water is drawn as its surface only. Used for the README images.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402
import region_tool as R  # noqa: E402
from blocks import block_rgb  # noqa: E402

AIR = ("minecraft:air", "minecraft:cave_air", "minecraft:void_air", "minecraft:light")


def load(x0, z0, x1, z1, y0, y1):
    """Blocks of the box as (ids[x, z, y] uint16, names) from the region files."""
    names, index = ["minecraft:air"], {"minecraft:air": 0}
    W, D, H = x1 - x0, z1 - z0, y1 - y0
    A = np.zeros((W, D, H), np.uint16)
    for rx in range(x0 // 512, (x1 - 1) // 512 + 1):
        for rz in range(z0 // 512, (z1 - 1) // 512 + 1):
            p = C.OUT / "region" / f"r.{rx}.{rz}.mca"
            if not p.exists():
                continue
            want = lambda cx, cz: not (cx * 16 + 16 <= x0 or cx * 16 >= x1 or cz * 16 + 16 <= z0 or cz * 16 >= z1)
            for cx, cz, secs in R.read_chunks(p, want):
                bx, bz = cx * 16, cz * 16
                if bx + 16 <= x0 or bx >= x1 or bz + 16 <= z0 or bz >= z1:
                    continue
                for sy, (nm, ids) in secs.items():
                    by = sy * 16
                    if by + 16 <= y0 or by >= y1:
                        continue
                    lut = np.array([index.setdefault(n, len(index)) for n in nm], np.uint16)
                    for n in nm:
                        if index[n] == len(names):
                            names.append(n)
                    blk = lut[ids].reshape(16, 16, 16)            # [y, z, x]
                    blk = blk.transpose(2, 1, 0)                  # [x, z, y]
                    xa, za, ya = max(x0, bx), max(z0, bz), max(y0, by)
                    xb, zb, yb = min(x1, bx + 16), min(z1, bz + 16), min(y1, by + 16)
                    A[xa - x0:xb - x0, za - z0:zb - z0, ya - y0:yb - y0] = \
                        blk[xa - bx:xb - bx, za - bz:zb - bz, ya - by:yb - by]
    return A, names


def render(A, names, scale=2, view="sw", bg=(206, 224, 240)):
    # turn the box so the camera always sits at the south-west corner (small x, large z)
    k = {"sw": 0, "se": 1, "ne": 2, "nw": 3}[view]
    A = np.rot90(A, k=k, axes=(0, 1))
    W, D, H = A.shape
    air = np.zeros(len(names), bool)
    air[[i for i, n in enumerate(names) if n in AIR]] = True
    water = np.zeros(len(names), bool)
    water[[i for i, n in enumerate(names) if n.startswith("minecraft:water")]] = True
    rgb = np.array([block_rgb(n) for n in names], np.float32)

    solid = ~air[A]
    wat = water[A]
    above = np.ones_like(solid)
    above[:, :, :-1] = ~solid[:, :, 1:] | (wat[:, :, 1:] & ~wat[:, :, :-1])
    west = np.ones_like(solid)
    west[1:] = ~solid[:-1] | wat[:-1]
    south = np.ones_like(solid)
    south[:, :-1] = ~solid[:, 1:] | wat[:, 1:]
    top_f = solid & above
    west_f = solid & ~wat & west
    south_f = solid & ~wat & south

    s = scale
    # screen: u = (x + z) * s, v = (z - x) * s / 2 - y * s   (camera at small x, large z, looking north-east)
    umax = (W + D) * s + 2 * s
    vmin = -W * s // 2 - H * s - 2 * s
    vmax = D * s // 2 + 2 * s
    img = np.empty((vmax - vmin, umax, 3), np.uint8)
    img[:] = bg
    # face stencils (pixel offsets from the anchor (u, v) of the block's top-west-north corner)
    def diamond():
        pts = []
        for du in range(2 * s):
            half = min(du, 2 * s - 1 - du) // 2 + 1
            for dv in range(-half + 1, half):
                pts.append((du, dv + s // 2))
        return pts
    st_top = diamond()
    st_west = [(du, dv + s // 2 - du // 2 + (s // 2)) for du in range(s) for dv in range(s)]
    st_south = [(du + s, dv + s // 2 + du // 2 + (s // 2) - s // 2) for du in range(s) for dv in range(s)]
    faces = [(top_f, st_top, 1.0), (west_f, st_west, 0.78), (south_f, st_south, 0.6)]
    # draw far to near: depth = (z - x) then y; all faces of all blocks in one sorted pass
    us, vs, cols, keys = [], [], [], []
    for mask, st, shade in faces:
        x, z, y = np.nonzero(mask)
        if not len(x):
            continue
        col = np.clip(rgb[A[x, z, y]] * shade, 0, 255).astype(np.uint8)
        u0 = (x + z) * s
        v0 = (z - x) * s // 2 - y * s - vmin
        key = (z - x) * 4096 + y * 4 + (1 if shade < 1 else 2)
        st = np.array(st)
        us.append((u0[:, None] + st[None, :, 0]).ravel())
        vs.append((v0[:, None] + st[None, :, 1]).ravel())
        cols.append(np.repeat(col, len(st), axis=0))
        keys.append(np.repeat(key, len(st)))
    if not us:
        return Image.fromarray(img)
    u, v, c, key = (np.concatenate(a) for a in (us, vs, cols, keys))
    o = np.argsort(key, kind="stable")
    u, v, c = u[o], v[o], c[o]
    ok = (u >= 0) & (u < img.shape[1]) & (v >= 0) & (v < img.shape[0])
    img[v[ok], u[ok]] = c[ok]
    im = Image.fromarray(img)
    bbox = Image.fromarray((np.abs(img.astype(int) - bg).sum(2) > 0).astype(np.uint8) * 255).getbbox()
    return im.crop(bbox) if bbox else im


def main(argv):
    if len(argv) < 5:
        sys.exit(__doc__)
    x0, z0, x1, z1 = map(int, argv[:4])
    out = argv[4]
    opt = dict(zip(argv[5::2], argv[6::2]))
    y0, y1 = int(opt.get("--y0", 50)), int(opt.get("--y1", 200))
    A, names = load(x0, z0, x1, z1, y0, y1)
    im = render(A, names, int(opt.get("--scale", 2)), opt.get("--from", "sw"))
    im.save(out)
    print("wrote", out, im.size)


if __name__ == "__main__":
    main(sys.argv[1:])
