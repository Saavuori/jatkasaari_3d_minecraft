"""Dev tool (not part of the build): comparison images of the station from data/work/rautatieasema_grid.npz
(made by dev_build.py).

    .venv/Scripts/python features/rautatieasema/render_compare.py [photos]

Writes into features/rautatieasema/:
  compare_top.png      model top view | 2026 orthophoto | model roof height minus 2024 mesh height
  compare_elev.png     south, east, west and north elevations
  compare_plans.png    plan slices at the hall floor (+1), +9 and +14, and a section through the main hall
  view_sw.png, view_se.png  oblique views
With the argument "photos", also composes model views next to the local photos into sources/ (gitignored).
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from blocks import block_rgb  # noqa: E402

COPPER = (82, 160, 130)


def rgb_of(state):
    n = state.split(":")[-1].split("[")[0]
    if "copper" in n:
        return COPPER
    if n.startswith("granite") or n.startswith("polished_granite"):
        return (160, 112, 96) if n.startswith("polished") else (149, 103, 85)
    if n in ("smooth_quartz_stairs", "stone_brick_stairs"):
        return block_rgb(n.replace("_stairs", "") if n != "stone_brick_stairs" else "stone_bricks")
    if n in ("red_carpet", "black_stained_glass", "sea_lantern", "chain", "lantern", "iron_bars", "oak_door"):
        return block_rgb(n)
    c = block_rgb(state)
    return c


def load():
    d = np.load(ROOT / "data" / "work" / "rautatieasema_grid.npz")
    states = list(d["states"])
    cols = np.array([rgb_of(s) for s in states], np.uint8)
    airs = np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in states])
    return d["G"], d["before"], d["ytop"], cols, airs, tuple(d["area"]), states


def top_view(G, cols, airs):
    nonair = ~airs[G]
    H = G.shape[2]
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].astype(float)
    shade = (0.7 + 0.3 * (topy - 60) / 60).clip(0.55, 1.25)[..., None]
    return (img * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2), topy


def elevation(G, cols, airs, axis, rev, y0=55, y1=120):
    """Orthographic view along a grid axis. axis 1: look along z (rev: from the south)."""
    A = G[:, :, y0:y1]
    if axis == 0:
        A = A.transpose(1, 0, 2)            # [z, x, y]
    else:
        A = A                               # [x, z, y]
    if rev:
        A = A[:, ::-1]
    nonair = ~airs[A]
    first = np.argmax(nonair, axis=1)       # nearest along the view axis
    has = nonair.any(axis=1)
    ids = np.take_along_axis(A, first[:, None, :], axis=1)[:, 0, :]
    img = cols[ids].astype(float) * (1 - 0.004 * first[..., None]).clip(0.5, 1)
    img[~has] = (200, 225, 255)
    return img.clip(0, 255).astype(np.uint8).transpose(1, 0, 2)[::-1]


def oblique(G, cols, airs, frm="sw", scale=2, y0=60, y1=120):
    """Cabinet projection seen from the south (frm "sw": depth to the upper right, "se": to the upper left)."""
    W, D, _ = G.shape
    A = G[:, :, y0:y1]
    nonair = ~airs[A]
    xs, zs, ys = np.nonzero(nonair)
    depth = D - 1 - zs
    xx = xs if frm == "sw" else W - 1 - xs
    px = ((xx + 0.5 * depth) * scale).astype(int)
    py = (((y1 - y0) - ys + 0.5 * (D - depth)) * scale).astype(int)
    order = np.lexsort((ys, -depth))
    img = np.full((int(((y1 - y0) + 0.5 * D + 4) * scale), int((W + 0.5 * D + 4) * scale), 3), (205, 228, 255), np.uint8)
    cc = cols[A[xs, zs, ys]].astype(float)
    for k in order:
        c = cc[k]
        img[py[k]:py[k] + scale, px[k]:px[k] + scale] = c.astype(np.uint8)
        img[py[k]:py[k] + scale, px[k] + scale - 1:px[k] + scale] = (c * 0.75).astype(np.uint8)
    if frm == "se":
        img = img[:, ::-1]
    return img


def label(img, text):
    im = Image.fromarray(img) if isinstance(img, np.ndarray) else img
    out = Image.new("RGB", (im.width, im.height + 16), "white")
    out.paste(im, (0, 16))
    ImageDraw.Draw(out).text((3, 2), text, fill=(0, 0, 0))
    return out


def hstack(ims, pad=6):
    w = sum(i.width for i in ims) + pad * (len(ims) - 1)
    h = max(i.height for i in ims)
    out = Image.new("RGB", (w, h), "white")
    x = 0
    for i in ims:
        out.paste(i, (x, 0))
        x += i.width + pad
    return out


def vstack(ims, pad=6):
    w = max(i.width for i in ims)
    h = sum(i.height for i in ims) + pad * (len(ims) - 1)
    out = Image.new("RGB", (w, h), "white")
    y = 0
    for i in ims:
        out.paste(i, (0, y))
        y += i.height + pad
    return out


def main():
    G, before, ytop, cols, airs, area, states = load()
    x0, z0, x1, z1 = area
    top, topy = top_view(G, cols, airs)
    Image.MAX_IMAGE_PIXELS = None
    orth = Image.open(ROOT / "data" / "work" / "ortho_1m.png").convert("RGB").crop((x0, z0 + 1500, x1, z1 + 1500))
    m = np.load(ROOT / "data" / "work" / "mesh2024_vox.npz")
    mx, mz, mh = m["x"], m["z"].astype(np.int64) - 1500, m["h"].astype(int) - int(m["h_off"])
    sel = (mx >= x0) & (mx < x1) & (mz >= z0) & (mz < z1)
    mtop = np.full((x1 - x0, z1 - z0), -999)
    o = np.argsort(mh[sel])
    mtop[mx[sel][o] - x0, mz[sel][o] - z0] = mh[sel][o]
    mesh_y = 63 + mtop
    changed = (G != before).any(axis=2)
    diff = np.where(changed & (mtop > -100), topy - mesh_y, 0).T
    dimg = np.zeros(diff.shape + (3,), np.uint8) + 235
    dimg[diff > 1] = (220, 60, 40)
    dimg[diff > 3] = (150, 20, 10)
    dimg[diff < -1] = (60, 90, 220)
    dimg[diff < -3] = (10, 30, 140)
    dimg[(np.abs(diff) <= 1) & changed.T] = (120, 190, 110)
    up = lambda a: Image.fromarray(a).resize((a.shape[1] * 2, a.shape[0] * 2), Image.NEAREST)
    hstack([label(up(top), "model top view"), label(orth.resize((orth.width * 2, orth.height * 2)), "orthophoto 2026"),
            label(up(dimg), "model roof - mesh 2024: green +-1, red higher, blue lower")]).save(HERE / "compare_top.png")
    stats = diff[changed.T & (mtop.T > -100)]
    print("roof vs mesh: n", stats.size, "median", np.median(stats), "|d|<=1:", np.mean(np.abs(stats) <= 1).round(3),
          "|d|<=3:", np.mean(np.abs(stats) <= 3).round(3))

    el = [("south face (from Kaivokatu)", elevation(G, cols, airs, 1, True)),
          ("east face (from Rautatientori)", elevation(G, cols, airs, 0, True)[:, ::-1]),
          ("west face (from Asema-aukio)", elevation(G, cols, airs, 0, False)),
          ("north face", elevation(G, cols, airs, 1, False)[:, ::-1])]
    vstack([label(up(a), t) for t, a in el]).save(HERE / "compare_elev.png")

    # plan slices (block y = yg + h); yg from the grid: the most common station floor
    yg = int(np.median(ytop[ytop > 0]))
    st = np.array(states)
    hall_floor = 66
    sl = []
    for h in (1, 9, 14):
        y = hall_floor + h - 55
        a = cols[G[:, :, hall_floor + h]].copy()
        a[airs[G[:, :, hall_floor + h]]] = (250, 250, 250)
        sl.append(label(up(a.transpose(1, 0, 2)), f"plan at y {hall_floor + h} (floor +{h})"))
    # section across the main hall (x through the vault, looking north) at z of the hall centre
    zc = -606 - 12 - z0
    sec = cols[G[:, zc, 55:120]].copy()
    sec[airs[G[:, zc, 55:120]]] = (250, 250, 250)
    sl.append(label(up(sec.transpose(1, 0, 2)[::-1]), "section x-y through the main hall (z -618)"))
    vstack([hstack(sl[:3]), sl[3]]).save(HERE / "compare_plans.png")

    up2 = lambda a: Image.fromarray(a)
    up2(oblique(G, cols, airs, "sw")).save(HERE / "view_sw.png")
    up2(oblique(G, cols, airs, "se")).save(HERE / "view_se.png")
    print("written compare_top.png compare_elev.png compare_plans.png view_sw.png")

    if len(sys.argv) > 1 and sys.argv[1] == "photos":
        src = HERE / "sources"
        src.mkdir(exist_ok=True)
        ph = ROOT / "data" / "raw" / "rautatieasema" / "photos"
        def sub(xa, xb, za, zb):
            return G[xa - x0:xb - x0, za - z0:zb - z0]
        pairs = [("Zebra_crossing_over_Kaivokatu_with_Helsinki_Central_railway_.jpg",
                  elevation(sub(2288, 2420, -700, -585), cols, airs, 1, True, 60, 118)),
                 ("Helsinki_Central_railway_station_on_Asema-aukio_in_June_2023.jpg",
                  elevation(sub(2283, 2330, -662, -606), cols, airs, 0, False, 60, 100)),
                 ("Rautatientori_on_Christmas_Day_2024.jpg",
                  elevation(sub(2375, 2420, -700, -600), cols, airs, 0, True, 60, 118)[:, ::-1])]
        rows = []
        for fn, a in pairs:
            p = Image.open(ph / fn).convert("RGB")
            p.thumbnail((640, 420))
            mimg = Image.fromarray(a)
            k = max(1, min(640 // mimg.width, 420 // mimg.height))
            mimg = mimg.resize((mimg.width * k, mimg.height * k), Image.NEAREST)
            rows.append(hstack([p, mimg]))
        vstack(rows).save(src / "photo_vs_model.jpg")
        print("written sources/photo_vs_model.jpg (local only)")


if __name__ == "__main__":
    main()
