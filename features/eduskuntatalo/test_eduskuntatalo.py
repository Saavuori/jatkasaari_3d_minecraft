"""Tests for the Parliament House feature on a small synthetic world.

    .venv/Scripts/python features/eduskuntatalo/test_eduskuntatalo.py
    .venv/Scripts/python features/eduskuntatalo/test_eduskuntatalo.py --images   # also the comparison images

The world is stone with its top at y 81 (the terrace at N2000 +18 m) behind the building and y 74 (the forecourt,
+11 m) in front of it, as in the real world. The checks:
    all or nothing   a grid that does not hold the whole site is left untouched
    tiles            the same blocks come out wherever the tile grid starts
    area             nothing is written outside the area in feature.toml
    heights          roof y 107 (+44 m), lantern y 110 (+47 m), forecourt y 74 (+11 m), as in the 2024 mesh
    columns          14 free-standing columns in front of the facade
    chamber          about 200 members' seats, the speaker's podium, galleries, the dome and lantern glass
    walk             from the forecourt up the steps, through the main door, to the hall floor, the gallery
                     and the 6th floor, and down to the wings, walking (steps of at most 1 block, 2 high)
"""
import sys
import tomllib
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import config as C          # noqa: E402
from blocks import Palette  # noqa: E402

sys.path.insert(0, str(HERE))
import feature as F         # noqa: E402

AREA = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))["area"]
YG = 81


def make_world(gx0, gz0, w=200, d=240):
    C.set_grid(gx0, gz0)
    P = Palette()
    G = np.zeros((w, d, 256), np.uint16)
    stone = P("stone")
    X, Z = np.meshgrid(np.arange(w) + gx0, np.arange(d) + gz0, indexing="ij")
    O = np.array(F.O_W)
    U = np.array(F.DIR) / np.hypot(*F.DIR)
    V = np.array([U[1], -U[0]])
    v = (X + 0.5 - O[0]) * V[0] + (Z + 0.5 - O[1]) * V[1]
    ytop = np.where(v < 64, YG, YG - 7).astype(np.int32)
    for y in range(256):
        G[:, :, y][y <= ytop] = stone
    ctx = dict(G=G, P=P, ytop=ytop, label=np.zeros((w, d), np.int64),
               footprint=np.zeros((w, d), bool), tree_skip=np.zeros((w, d), bool))
    return ctx


def world_blocks(ctx):
    """Non-stone blocks as {(world x, z, y): state}."""
    G, P = ctx["G"], ctx["P"]
    stone = P("stone")
    out = {}
    for x, z, y in zip(*np.nonzero((G != stone) & (G != 0))):
        out[(int(x) + C.GX0, int(z) + C.GZ0, int(y))] = P.states[G[x, z, y]]
    return out


def solid_names(states):
    return np.array([not (s.split("[")[0] in ("minecraft:air", "minecraft:light") or "iron_bars" in s
                          or "lantern" in s or "chain" in s or "carpet" in s) for s in states])


def walk(ctx, start, goals):
    """BFS over standing places (x, z, y: feet). Moves to the 4 neighbours, up at most 1, down any (max 3)."""
    G = ctx["G"]
    solid = solid_names(ctx["P"].states)[G]
    free = ~solid
    W, D, H = G.shape

    def stand(x, z, y):
        return 0 <= x < W and 0 <= z < D and 1 <= y < H - 2 and solid[x, z, y - 1] and free[x, z, y] and free[x, z, y + 1]

    seen = {start}
    q = deque([start])
    while q:
        x, z, y = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dy in (0, 1, -1, -2, -3):
                n = (x + dx, z + dz, y + dy)
                if n in seen or not stand(*n):
                    continue
                if dy == 1 and not free[x, z, y + 2]:
                    continue
                if dy < 0 and not all(free[n[0], n[1], y + k] for k in range(dy, 2)):
                    continue
                seen.add(n)
                q.append(n)
                break
    return {g: g in seen for g in goals}, seen


def cell(u, v):
    O = np.array(F.O_W)
    U = np.array(F.DIR) / np.hypot(*F.DIR)
    V = np.array([U[1], -U[0]])
    p = O + U * u + V * v
    return int(np.floor(p[0])), int(np.floor(p[1]))


def main():
    fails = []

    def check(name, ok, info=""):
        print(("ok   " if ok else "FAIL ") + name + (f"  {info}" if info else ""))
        if not ok:
            fails.append(name)

    # all or nothing
    ctx = make_world(1900, -900, 100, 100)
    before = ctx["G"].copy()
    r = F.build(ctx)
    check("all or nothing", (ctx["G"] == before).all() and "outside this tile grid" in r["notes"])

    # tiles
    ctxa = make_world(1800, -900)
    ra = F.build(ctxa)
    ba = world_blocks(ctxa)
    ctxb = make_world(1797, -905)
    F.build(ctxb)
    bb = world_blocks(ctxb)
    C.set_grid(1800, -900)                      # back to grid a for the checks below
    check("tiles", ba == bb, f"{len(ba)} blocks")
    xs = [k[0] for k in ba]
    zs = [k[1] for k in ba]
    check("area", min(xs) >= AREA[0] and max(xs) < AREA[2] and min(zs) >= AREA[1] and max(zs) < AREA[3],
          f"written x {min(xs)}..{max(xs)} z {min(zs)}..{max(zs)}, area {AREA}")

    # heights
    check("heights", ra["ground_y"] == YG and ra["roof_y"] == 107 and ra["lantern_top_y"] == 110
          and ra["forecourt_y"] == 74, f"{ra['ground_y']} {ra['roof_y']} {ra['lantern_top_y']} {ra['forecourt_y']}")

    # columns: connected shaft cells at the 6th block above the podium in front of the wall
    from scipy import ndimage
    G, P = ctxa["G"], ctxa["P"]
    Xg, Zg = np.meshgrid(np.arange(G.shape[0]) + C.GX0, np.arange(G.shape[1]) + C.GZ0, indexing="ij")
    O = np.array(F.O_W)
    U = np.array(F.DIR) / np.hypot(*F.DIR)
    V = np.array([U[1], -U[0]])
    uu = (Xg + 0.5 - O[0]) * U[0] + (Zg + 0.5 - O[1]) * U[1]
    vv = (Xg + 0.5 - O[0]) * V[0] + (Zg + 0.5 - O[1]) * V[1]
    shaft = (G[:, :, YG + 6] == P("white_terracotta")) & (vv > 56.3) & (vv < 59) & (uu > F.LOG_U[0]) & (uu < F.LOG_U[1])
    lab, n = ndimage.label(shaft)
    check("columns", n == 14, f"{n} column shafts")

    # chamber
    st = P.states
    names = np.array([s.split("[")[0] for s in st])
    hallbox = (np.hypot(uu - F.HALL[0], vv - F.HALL[1]) < F.R_HALL)
    seats = sum(int(((names[G[:, :, y]] == "minecraft:dark_oak_stairs") & hallbox).sum()) for y in range(YG, YG + 12))
    gold = int((names[G] == "minecraft:gold_block").sum())
    check("chamber seats", 170 <= seats <= 260, f"{seats} seats (200 members + ministers)")
    check("chamber statues and capitals", gold >= 10, f"{gold} gilded blocks")
    lantern_glass = sum(int(((names[G[:, :, y]] == "minecraft:glass") & (np.hypot(uu - F.HALL[0], vv - F.HALL[1]) < 6)).sum())
                        for y in range(YG + 22, YG + 29))
    check("lantern", lantern_glass > 50, f"{lantern_glass} glass blocks in the drum and ceiling")

    # walk
    sx, sz = cell(70.5, 82.0)
    start = (sx - C.GX0, sz - C.GZ0, YG - 7 + 1)
    goals = {}
    for nm_, (u_, v_, h_) in {"podium": (70.5, 59.5, 0), "lobby": (70.5, 50.0, 0), "hall floor": (70.5, 26.0, 6),
                              "gallery": (70.5, 43.2, 10), "hall of state": (70.5, 50.0, 6),
                              "6th floor": (36.0, 20.0, 22), "north wing": (25.0, 50.0, -7),
                              "south wing": (116.0, 50.0, -7), "office 4th floor": (60.0, 8.7, 14)}.items():
        x, z = cell(u_, v_)
        goals[nm_] = (x - C.GX0, z - C.GZ0, YG + h_ + 1)
    res, seen = walk(ctxa, start, list(goals.values()))
    for nm_, g in goals.items():
        near = any((g[0] + a, g[1] + b, g[2]) in seen for a in (-1, 0, 1) for b in (-1, 0, 1))
        check(f"walk to {nm_}", near)
    print(f"{len(fails)} failed" if fails else "all passed")
    return 1 if fails else 0


# ---------------------------------------------------------------- comparison images
EXTRA_RGB = {"gold_block": (246, 208, 61), "dark_oak_stairs": (66, 43, 20), "blue_wool": (53, 57, 157),
             "lightning_rod": (200, 120, 90), "white_wool": (234, 236, 237)}


def _rgb_table(states):
    from blocks import block_rgb
    out = []
    for st in states:
        n = st.split(":")[-1].split("[")[0]
        out.append(EXTRA_RGB.get(n) or block_rgb(st))
    return np.array(out, np.float32)


def elevation(ctx, face, cut=None, a_rng=None, step=0.25):
    """Orthographic view in the building frame. face E/W looks along v, N/S along u; cut drops what is
    nearer than that coordinate (a section). Returns an RGB array, 1 block = 1/step px wide and high."""
    G, P = ctx["G"], ctx["P"]
    rgb = _rgb_table(P.states)
    see = ~np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in P.states])
    O = np.array(F.O_W)
    U = np.array(F.DIR) / np.hypot(*F.DIR)
    V = np.array([U[1], -U[0]])
    if face in "EW":
        a_rng = np.arange(-5, 146, step) if a_rng is None else a_rng
        depth = np.arange(95, -10, -step) if face == "E" else np.arange(-10, 95, step)
        pt = lambda a, dd: O + U * a + V * dd            # noqa: E731
    else:
        a_rng = np.arange(-10, 95, step) if a_rng is None else a_rng
        depth = np.arange(-8, 150, step) if face == "N" else np.arange(150, -8, -step)
        pt = lambda a, dd: O + U * dd + V * a            # noqa: E731
        if face == "S":
            a_rng = a_rng[::-1]
    if face == "W":
        a_rng = a_rng[::-1]
    if cut is not None:
        keep = {"E": depth <= cut, "W": depth >= cut, "N": depth >= cut, "S": depth <= cut}[face]
        depth = depth[keep]
    y0, y1 = YG - 12, YG + 34
    img = np.zeros((y1 - y0, len(a_rng), 3), np.float32)
    img[:] = (200, 225, 255)
    done = np.zeros((y1 - y0, len(a_rng)), bool)
    dep = np.zeros((y1 - y0, len(a_rng)), np.float32)
    for k, dd in enumerate(depth):
        p = np.array([pt(a, dd) for a in a_rng])
        xi = np.floor(p[:, 0]).astype(int) - C.GX0
        zi = np.floor(p[:, 1]).astype(int) - C.GZ0
        ok = (xi >= 0) & (xi < G.shape[0]) & (zi >= 0) & (zi < G.shape[1])
        for c in np.nonzero(ok)[0]:
            colm = G[xi[c], zi[c], y0:y1]
            sol = see[colm] & ~done[:, c]
            if sol.any():
                img[sol, c] = rgb[colm[sol]]
                dep[sol, c] = k * step
                done[sol, c] = True
    # shade by depth behind the nearest wall of the view (the facade itself stays at full colour)
    near = np.percentile(dep[done], 5) if done.any() else 0
    img *= (1.0 - np.clip(dep - near, 0, 40) / 80)[:, :, None]
    img = np.clip(img[::-1], 0, 255).astype(np.uint8)
    return np.repeat(img, int(round(1 / step)), axis=0)


def plan_slice(ctx, h, scale=4):
    """Top view of one layer (h above the podium) in the building frame, 1 m = scale px; air shows the floor."""
    G, P = ctx["G"], ctx["P"]
    rgb = _rgb_table(P.states)
    see = ~np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in P.states])
    O = np.array(F.O_W)
    U = np.array(F.DIR) / np.hypot(*F.DIR)
    V = np.array([U[1], -U[0]])
    us = np.arange(F.MU1 + 0.5, F.MU0 - 0.5, -1 / scale)          # plan drawn with the south end on the left
    vs = np.arange(-0.5, 60, 1 / scale)
    A, Vv = np.meshgrid(us, vs)
    p = O[None, None, :] + U * A[..., None] + V * Vv[..., None]
    xi = np.floor(p[..., 0]).astype(int) - C.GX0
    zi = np.floor(p[..., 1]).astype(int) - C.GZ0
    b = G[xi, zi, YG + h]
    img = rgb[b].copy()
    air = ~see[b]
    floor = np.full(b.shape, -1)
    for k in range(1, 8):                                          # the floor under the air, up to 7 down
        bk = G[xi, zi, YG + h - k]
        hit = air & (floor < 0) & see[bk]
        img[hit] = rgb[bk][hit] * 0.55 + 255 * 0.45
        floor[hit] = k
    img[air & (floor < 0)] = (235, 240, 250)
    return img.astype(np.uint8)


def images():
    from PIL import Image, ImageDraw
    ctx = make_world(1800, -900)
    F.build(ctx)
    raw = HERE.parents[1] / "data" / "raw" / "eduskuntatalo"
    srcdir = HERE / "sources"
    srcdir.mkdir(exist_ok=True)

    def lab(im, text):
        im = im.convert("RGB")
        out = Image.new("RGB", (im.width, im.height + 18), "white")
        out.paste(im, (0, 18))
        ImageDraw.Draw(out).text((4, 3), text, fill=(0, 0, 0))
        return out

    def row(ims, gap=8):
        W = sum(i.width for i in ims) + gap * (len(ims) - 1)
        Hh = max(i.height for i in ims)
        out = Image.new("RGB", (W, Hh), "white")
        x = 0
        for i in ims:
            out.paste(i, (x, 0))
            x += i.width + gap
        return out

    def col(ims, gap=8):
        W = max(i.width for i in ims)
        Hh = sum(i.height for i in ims) + gap * (len(ims) - 1)
        out = Image.new("RGB", (W, Hh), "white")
        y = 0
        for i in ims:
            out.paste(i, (0, y))
            y += i.height + gap
        return out

    elE = Image.fromarray(elevation(ctx, "E"))
    elN = Image.fromarray(elevation(ctx, "N"))
    secS = Image.fromarray(elevation(ctx, "S", cut=F.HALL[0]))
    secE = Image.fromarray(elevation(ctx, "E", cut=F.HALL[1]))
    slices = [lab(Image.fromarray(plan_slice(ctx, h)), t) for h, t in
              ((1, "1st floor (y 82): main lobby, corner stairs"), (7, "2nd floor (y 88): Hall of State, session hall"),
               (12, "3rd floor (y 93): galleries, offices"), (16, "4th floor (y 97): offices round the courts"))]
    views = col([row([lab(elE, "front (east) elevation, model"), lab(elN, "north elevation, model")]),
                 row([lab(secS, "section through the session hall, looking north"),
                      lab(secE, "section through the session hall, looking west (speaker's wall)")]),
                 row(slices[:2]), row(slices[2:])])
    views.save(HERE / "model_views.png")
    print("wrote", HERE / "model_views.png")

    # heights: model roof vs the 2024 mesh, and the top view vs the orthophoto (world top view, north up)
    import config as CC
    m = np.load(CC.MESH_VOX)
    x0, z0, x1, z1 = AREA
    sel = (m["x"] >= x0) & (m["x"] < x1) & (m["z"] >= z0 + 1500) & (m["z"] < z1 + 1500)
    mh = np.full((x1 - x0, z1 - z0), -99, np.int32)
    np.maximum.at(mh, (m["x"][sel] - x0, m["z"][sel] - (z0 + 1500)), m["h"][sel].astype(int) - int(m["h_off"]))
    G, P = ctx["G"], ctx["P"]
    see = ~np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") or s.startswith("minecraft:stone")
                     for s in P.states])
    sub = G[x0 - C.GX0:x1 - C.GX0, z0 - C.GZ0:z1 - C.GZ0]
    built = see[sub]
    top = np.where(built.any(axis=2), sub.shape[2] - 1 - np.argmax(built[:, :, ::-1], axis=2), -1)
    model_m = np.where(top >= 0, top - 63, -99)                         # block y -> N2000 m (y 81 = +18 m)
    fp = top >= 0
    diff = np.where(fp & (mh > -99), model_m - mh, 0)

    def hm(a, lo=8, hi=48):
        g = np.clip((a.T - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
        return Image.fromarray(g).resize((g.shape[1] * 3, g.shape[0] * 3), Image.NEAREST)

    d = np.clip(diff.T, -6, 6)
    dimg = np.zeros(d.shape + (3,), np.uint8) + 255
    dimg[..., 0] = np.where(d > 0, 255 - d * 30, 255).astype(np.uint8)       # higher: blue
    dimg[..., 2] = np.where(d < 0, 255 + d * 30, 255).astype(np.uint8)       # lower: red
    dimg[..., 1] = (255 - np.abs(d) * 30).astype(np.uint8)
    dimg[~fp.T] = (235, 235, 235)
    dimg = Image.fromarray(dimg).resize((d.shape[1] * 3, d.shape[0] * 3), Image.NEAREST)
    rgbt = _rgb_table(P.states)
    topc = np.zeros(sub.shape[:2] + (3,), np.uint8) + 200
    ii, jj = np.nonzero(fp)
    topc[ii, jj] = rgbt[sub[ii, jj, top[ii, jj]]]
    topimg = Image.fromarray(topc.transpose(1, 0, 2)).resize((sub.shape[0] * 3, sub.shape[1] * 3), Image.NEAREST)
    Image.MAX_IMAGE_PIXELS = None
    ortho = Image.open(CC.WORK / "ortho_1m.png").crop((x0, z0 + 1500, x1, z1 + 1500)).convert("RGB")
    ortho = ortho.resize((ortho.width * 3, ortho.height * 3), Image.NEAREST)
    inside = np.abs(diff[fp & (mh > -99)])
    stats = f"|model - mesh| on the footprint: median {np.median(inside):.1f} m, 90% {np.percentile(inside, 90):.1f} m"
    print(stats)
    comp = row([lab(topimg, "model top view"), lab(ortho, "orthophoto 2026"), lab(hm(np.where(fp, model_m, -99)), "model height (m)"),
                lab(hm(mh), "2024 mesh height (m)"), lab(dimg, "model - mesh (red lower, blue higher, +-6 m)")])
    comp = col([comp, lab(Image.new("RGB", (10, 2), "white"), stats)])
    comp.save(HERE / "compare_heights.png")
    print("wrote", HERE / "compare_heights.png")

    # third-party comparisons stay in sources/ (gitignored)
    plan = raw / "Eduskuntatalon_toinen_kerros.jpg"
    if plan.exists():
        pl = Image.open(plan).convert("RGB")
        sl = Image.fromarray(plan_slice(ctx, 8, scale=8))
        pl = pl.resize((sl.width, int(pl.height * sl.width / pl.width)))
        col([lab(pl, "2nd floor plan (Commons, Eduskuntatalon_toinen_kerros.jpg)"),
             lab(sl, "model, 2nd floor (y 89, seat level), same frame: south left, front (east) down")]).save(srcdir / "compare_plan.png")
    ph = [(raw / "Eduskuntatalo_2_2020-03-23.jpg", elE, "front"), (raw / "Parliament_house_from_tower_of_National_Museum.jpg", elN, "north")]
    rows = []
    for p, el, t in ph:
        if p.exists():
            im = Image.open(p).convert("RGB")
            im = im.resize((int(im.width * 520 / im.height), 520))
            e = el.resize((int(el.width * 520 / el.height), 520))
            rows.append(row([lab(im, f"photo ({p.name}, Wikimedia Commons)"), lab(e, f"model, {t} elevation")]))
    if rows:
        col(rows).save(srcdir / "compare_photos.png")
        print("wrote", srcdir / "compare_photos.png", srcdir / "compare_plan.png")


if __name__ == "__main__":
    rc = main()
    if "--images" in sys.argv:
        images()
    sys.exit(rc)
