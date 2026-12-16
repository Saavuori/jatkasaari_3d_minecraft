"""Tests for landmark_naurunkatu1 on a small synthetic world, and the plan comparison image.

    .venv/Scripts/python features/naurunkatu1/test_naurunkatu1.py            # run the checks (~10 s)
    .venv/Scripts/python features/naurunkatu1/test_naurunkatu1.py --images   # also write compare_plans.png

The world is flat stone with its top at y 65 (the street level around the site), with a strip 2 blocks
higher along Tongankuja like the real world. The checks:
    all or nothing   a grid that does not hold the whole site is left untouched
    tiles            the same blocks come out wherever the tile grid starts
    storeys          roof heights of the eight sections (4-6 storeys, gate 4, stair to the gallery 3)
    gate             the passage is open through floors 1-2 and closed above
    stairs           each stairwell can be walked from the ground floor to its top floor
    flats            on every floor the stair halls reach most rooms through the carved doors
    furniture        beds, kitchens, bathrooms and saunas in about the numbers the plans have
    streets          the courtyard and yards meet the surrounding ground with steps of at most 1 block
compare_plans.png: the brochure plans of floors 1, 3 and 6 beside model slices at the same scale, and the
Naurunkatu elevation beside the model seen from Naurunkatu.
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import config as C                       # noqa: E402
import landmark_naurunkatu1 as L         # noqa: E402
from blocks import BLOCK_DTYPE, Palette, block_rgb   # noqa: E402

GX0, GZ0, W, D = 530, 1440, 180, 180     # world box of the synthetic grid (holds the whole site)


def world(gx0=GX0, gz0=GZ0, w=W, d=D):
    C.set_grid(gx0, gz0)
    P = Palette()
    G = np.zeros((w, d, 256), BLOCK_DTYPE)
    stone = P("stone")
    G[:, :, :66] = stone
    ytop = np.full((w, d), 65, np.int32)
    gx, gz = np.meshgrid(np.arange(w), np.arange(d), indexing="ij")
    A, B = L._local(gx, gz)
    high = A > 67.5                       # Tongankuja lies higher
    G[high, 66:68] = stone
    ytop[high] = 67
    import build
    build.P, build.W, build.D = P, w, d
    ctx = dict(G=G, P=P, ytop=ytop, label=np.zeros((w, d), np.int64), footprint=np.zeros((w, d), bool),
               place_tree=build.place_tree)
    return ctx


def run(gx0=GX0, gz0=GZ0, w=W, d=D):
    ctx = world(gx0, gz0, w, d)
    rep = L.build_naurunkatu1(ctx)
    return ctx, rep


def names(ctx):
    return np.array([s.split(":")[-1].split("[")[0] for s in ctx["P"].states])


def cell(a, b):
    x, z = L._grid(a, b)
    return x, z


def top_y(ctx, x, z):
    col = ctx["G"][x, z]
    nz = np.nonzero(col)[0]
    return int(nz.max())


# ------------------------------------------------------------------ checks
def check_all_or_nothing():
    ctx = world(GX0 + 60, GZ0, W, D)      # cuts off the south-west part of the site
    before = ctx["G"].copy()
    rep = L.build_naurunkatu1(ctx)
    assert rep.get("notes") == ["outside this tile grid"], rep
    assert (ctx["G"] == before).all()


def check_tiles(ctx0):
    ctx1, _ = run(GX0 - 13, GZ0 + 7, W + 13, D)
    s0, s1 = np.array(ctx0["P"].states), np.array(ctx1["P"].states)
    # grid 1 starts 13 blocks further west and 7 further south: the same world cells are
    # grid 0 [:, 7:] and grid 1 [13:13 + W, :D - 7]
    a = s0[ctx0["G"][:, 7:]]
    b = s1[ctx1["G"][13:13 + W, :D - 7]]
    diff = (a != b).sum()
    assert diff == 0, f"{diff} blocks differ between two grid origins"


def check_storeys(ctx):
    G = ctx["G"]
    nm = names(ctx)
    for name, a0, a1, b0, b1, n, _ in L.SECTIONS:
        # a roof cell in the middle of the section, away from roof boxes
        ys = []
        for fa in (0.3, 0.5, 0.7):
            for fb in (0.3, 0.5, 0.7):
                x, z = cell(a0 + (a1 - a0) * fa, b0 + (b1 - b0) * fb)
                ys.append(top_y(ctx, x, z))
        y = int(np.median(ys))
        want = L.GB + L.LV[n]
        assert want <= y <= want + 1, f"{name}: roof at {y}, want {want} ({n} storeys)"


def check_gate(ctx):
    G = ctx["G"]
    nm = names(ctx)
    for b in (2.0, 7.5, 13.0):
        x, z = cell(36.6, b)
        col = nm[G[x, z]]
        assert all(c == "air" for c in col[L.GB + 1:L.GB + L.LV[2]]), f"gate not open at b {b}"
        assert col[L.GB + L.LV[2]] != "air", "no slab over the gate passage"
        assert col[L.GB] != "air"


def standable(G, nm, x, z, y):
    solid_below = nm[G[x, z, y - 1]] not in ("air", "light", "ladder")
    free = nm[G[x, z, y]] in ("air", "light", "red_carpet") and nm[G[x, z, y + 1]] in ("air", "light")
    return solid_below and free


def walk(ctx, start, ylim, cells=None, maxn=400000):
    """BFS over standing positions (x, z, y): 4-neighbour moves up or down at most one block."""
    G = ctx["G"]
    nm = names(ctx)
    nm_ok = nm.copy()
    nm_ok[[i for i, s in enumerate(ctx["P"].states) if "stairs" in s or "slab[type=bottom" in s]] = "stone"
    seen = {start}
    dq = deque([start])
    while dq and len(seen) < maxn:
        x, z, y = dq.popleft()
        for dx, dz in L.NB4:
            for dy in (0, 1, -1):
                n = (x + dx, z + dz, y + dy)
                if n in seen or not (ylim[0] <= n[2] <= ylim[1]):
                    continue
                if cells is not None and (n[0], n[1]) not in cells:
                    continue
                if dy == 1 and nm[G[x, z, y + 2]] not in ("air", "light"):
                    continue                     # no headroom to step up
                if standable(G, nm_ok, *n):
                    seen.add(n)
                    dq.append(n)
    return seen


def check_stairs(ctx, rep):
    G = ctx["G"]
    for s in rep["stairs"]:
        a, b = s["lift"]
        top = s["floors"]
        # start: any standing cell on floor 1 next to the lift
        x0, z0 = cell(a + 0.6, b + 0.5)
        near = {(x0 + i, z0 + k) for i in range(-6, 7) for k in range(-6, 7)}
        y1 = L.GB + 1
        starts = [(x, z, y1) for x, z in near if standable(G, names(ctx), x, z, y1)]
        assert starts, f"no floor around lift {s}"
        seen = set()
        for st in starts:
            if st not in seen:
                seen |= walk(ctx, st, (L.GB + 1, L.GB + L.LV[top] + 1), near)
        ytop = L.GB + L.LV[top - 1] + 1
        assert any(p[2] == ytop for p in seen), f"stair at lift {a, b}: top floor {top} not reached " \
                                                f"(highest {max(p[2] for p in seen)}, want {ytop})"


def check_flats(ctx, rep):
    """On every floor most of the floor is reached through the doors from the stair halls, the gallery,
    the entrances of the ground floor and the inner stairs of the maisonettes."""
    G = ctx["G"]
    nm = names(ctx)
    gx, gz = np.meshgrid(np.arange(G.shape[0]), np.arange(G.shape[1]), indexing="ij")
    A, B = L._local(gx, gz)
    foot = L._in_poly(A, B, L.FOOT)
    a0, a1, b0, b1 = L.BAND
    band = (A >= a0) & (A < a1 + 0.3) & (B >= b0) & (B < b1) & ~foot
    for f in range(1, 7):
        y = L.GB + L.LV[f - 1] + 1
        # floor cells under a ceiling (not the roofs of the lower parts)
        cells = {(x, z) for x, z in zip(*np.nonzero(foot | band))
                 if standable(G, nm, x, z, y) and (G[x, z, y + 2:y + 4] != 0).any()}
        if not cells:
            continue
        starts = []
        for s in rep["stairs"]:                      # the stair halls
            if f <= s["floors"]:
                x0, z0 = cell(s["lift"][0] + 0.6, s["lift"][1] + 0.5)
                starts += [(x0 + i, z0 + k) for i in range(-4, 5) for k in range(-4, 5)]
        for x, z in zip(*np.nonzero(foot)):
            ladder = nm[G[x, z, y - 1]] == "ladder"   # top of an inner stair
            outside = (f == 1 and (x, z) in cells and                                   # an entrance
                       any(not foot[x + dx, z + dz] for dx, dz in L.NB4))
            if ladder or outside:
                starts += [(x + dx, z + dz) for dx, dz in L.NB4 + ((0, 0),)]
        seen = set()
        for c in starts:
            if c in cells and (c[0], c[1], y) not in seen:
                seen |= walk(ctx, (c[0], c[1], y), (y, y), cells)
        share = len({(p[0], p[1]) for p in seen}) / len(cells)
        print(f"  floor {f}: {share:.0%} of {len(cells)} floor cells reached")
        assert share >= 0.85, f"floor {f}: only {share:.0%} of the floor reached"


def check_furniture(ctx, rep):
    """Beds in the bedrooms, a WC bowl (cauldron) in the bathrooms, counters in the kitchens."""
    nm = names(ctx)
    G = ctx["G"]
    rooms = {}
    for f, r in rep["rooms"].items():
        for k, v in r.items():
            rooms[k] = rooms.get(k, 0) + v
    n = {k: int((nm[G] == k).sum()) for k in ("white_bed", "cauldron", "smooth_quartz", "spruce_slab")}
    print("  furniture", n, "beds", rep["beds"], "bedrooms", rooms.get("AH"),
          "bathrooms", sum(rooms.get(k, 0) for k in ("KPH", "WC", "WC/", "KHH")))
    nb, withbed = rep["bedrooms"]
    assert withbed >= 0.85 * nb, f"only {withbed} of {nb} bedrooms have a bed"
    nw, withc = rep["bathrooms"]
    assert withc >= 0.85 * nw, f"only {withc} of {nw} bathrooms have a WC"
    assert n["smooth_quartz"] >= 2 * sum(rooms.get(k, 0) for k in ("KT", "K"))
    assert rep.get("flat_stairs", 0) == 10, rep.get("flat_stairs")    # 10 maisonettes


def check_streets(ctx):
    """The courtyard and the yards meet the ground around them with steps of at most 1 block."""
    G = ctx["G"]
    yt = ctx["ytop"]
    gx, gz = np.meshgrid(np.arange(G.shape[0]), np.arange(G.shape[1]), indexing="ij")
    A, B = L._local(gx, gz)
    foot = L._in_poly(A, B, L.FOOT)
    court = L._in_poly(A, B, [tuple(p) for p in L.PLANS["court"]["poly"]]) & ~foot
    ya0, ya1, yb0, yb1 = L.YARDS
    yard = (A >= ya0) & (A < ya1) & (B >= yb0) & (B < yb1) & ~foot
    a0, a1, b0, b1 = L.BAND
    band = (A >= a0) & (A < a1 + 0.3) & (B >= b0) & (B < b1) & ~foot
    m = court | yard
    bad = 0
    for x, z in zip(*np.nonzero(m)):
        for dx, dz in L.NB4:
            n = (x + dx, z + dz)
            if foot[n] or m[n] or band[n]:
                continue
            if abs(int(yt[x, z]) - int(yt[n])) > 1:
                bad += 1
    assert bad == 0, f"{bad} steps over 1 block where the yards meet the ground around"


# ------------------------------------------------------------------ compare image
def _sample(px=10, amin=-4.0, amax=70.0, bmin=-4.0, bmax=56.0):
    aa = amax - (np.arange(int((amax - amin) * px)) + 0.5) / px
    bb = bmin + (np.arange(int((bmax - bmin) * px)) + 0.5) / px
    Am, Bm = np.meshgrid(aa, bb, indexing="ij")
    e = L._O[0] + Am * L._U[0] + Bm * L._V[0]
    n = L._O[1] + Am * L._U[1] + Bm * L._V[1]
    return np.floor(e - C.E0).astype(int), np.floor(C.N0 - n).astype(int)


def colours(ctx):
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.float32)
    over = {"white_concrete": (60, 60, 60), "glass": (70, 160, 230), "white_bed": (220, 40, 40),
            "light": None, "deepslate_bricks": (20, 20, 20), "diorite": (20, 20, 20), "stone_bricks": (20, 20, 20),
            "smooth_quartz": (150, 110, 200), "iron_block": (120, 120, 140), "cauldron": (40, 90, 200),
            "spruce_slab": (150, 90, 40), "red_carpet": (230, 150, 150), "iron_bars": (40, 40, 40),
            "smooth_stone_slab": (150, 150, 150), "stone_brick_stairs": (200, 120, 0), "ladder": (200, 120, 0)}
    for i, s in enumerate(ctx["P"].states):
        nm = s.split(":")[-1].split("[")[0]
        if nm in over and over[nm] is not None:
            cols[i] = over[nm]
    return cols


def plan_slice(ctx, f, px=10):
    X, Z = _sample(px)
    G = ctx["G"]
    cols = colours(ctx)
    ys = L.GB + L.LV[f - 1]
    up, fl = G[X, Z, ys + 1], G[X, Z, ys]
    lightid = [i for i, s in enumerate(ctx["P"].states) if s.startswith("minecraft:light[")]
    up = np.where(np.isin(up, lightid), 0, up)
    img = np.where((up == 0)[..., None], 0.5 * cols[fl] + 0.5 * 255, cols[up])
    img[(up == 0) & (fl == 0)] = 255
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


def elevation(ctx, px=10):
    """Model seen from Naurunkatu (looking along +b), a falling to the right like the brochure."""
    G = ctx["G"]
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.float32)
    for i, s in enumerate(ctx["P"].states):
        if "glass" in s:
            cols[i] = (110, 150, 170)
        if s.startswith("minecraft:light["):
            cols[i] = 0
    aa = 70 - (np.arange(73 * px) + 0.5) / px
    yy = L.GB + 26 - (np.arange(27 * px) + 0.5) / px
    img = np.full((len(yy), len(aa), 3), 255, np.float32)
    done = np.zeros((len(yy), len(aa)), bool)
    lightid = np.array([s.startswith("minecraft:light[") for s in ctx["P"].states])
    for b in np.arange(-3.0, 30.0, 0.25):
        e = L._O[0] + aa * L._U[0] + b * L._V[0]
        n = L._O[1] + aa * L._U[1] + b * L._V[1]
        X = np.floor(e - C.E0).astype(int)
        Z = np.floor(C.N0 - n).astype(int)
        Y = np.floor(yy).astype(int)
        ids = G[X[None, :], Z[None, :], Y[:, None]]
        hit = (ids != 0) & ~lightid[ids] & ~done
        shade = 1.0 - 0.35 * min(max(b, 0) / 20, 1)
        img[hit] = cols[ids[hit]] * shade
        done |= hit
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


def compare_image(ctx, path):
    src = HERE / "sources"
    tiles = []
    for f in (1, 3, 6):
        pl = Image.open(src / f"plan_f{f}.png").convert("RGB")
        mo = plan_slice(ctx, f).resize(pl.size, Image.NEAREST)
        tiles.append((f"floor {f}: brochure plan (page {14 + f}, 1:400)", pl, f"floor {f}: model, y {L.GB + L.LV[f - 1] + 1}", mo))
    el = Image.open(src / "elev_naurunkatu.png").convert("RGB")
    me = elevation(ctx).resize(el.size, Image.NEAREST)
    pad, head = 10, 18
    w = max(t[1].width + t[3].width for t in tiles) + 3 * pad
    h = sum(max(t[1].height, t[3].height) + head + pad for t in tiles) + 2 * (el.height + head + pad) + pad
    out = Image.new("RGB", (w, h), "white")
    dr = ImageDraw.Draw(out)
    y = pad
    for t1, a, t2, b in tiles:
        dr.text((pad, y), t1, fill=(0, 0, 0))
        dr.text((2 * pad + a.width, y), t2, fill=(0, 0, 0))
        out.paste(a, (pad, y + head))
        out.paste(b, (2 * pad + a.width, y + head))
        y += max(a.height, b.height) + head + pad
    dr.text((pad, y), "Naurunkatu elevation: brochure (page 9, 1:600)", fill=(0, 0, 0))
    out.paste(el, (pad, y + head))
    y += el.height + head + pad
    dr.text((pad, y), "Naurunkatu elevation: model (same scale, 1 block = 1 m)", fill=(0, 0, 0))
    out.paste(me, (pad, y + head))
    out.save(path)


def main():
    ctx, rep = run()
    print("report:", {k: v for k, v in rep.items() if k not in ("palette_new", "rooms")})
    if "--images" in sys.argv:
        compare_image(ctx, HERE / "compare_plans.png")
        print("wrote", HERE / "compare_plans.png")
    failed = []
    for name, fn in [("all or nothing", check_all_or_nothing), ("tiles", lambda: check_tiles(ctx)),
                     ("storeys", lambda: check_storeys(ctx)), ("gate", lambda: check_gate(ctx)),
                     ("stairs", lambda: check_stairs(ctx, rep)), ("flats", lambda: check_flats(ctx, rep)),
                     ("furniture", lambda: check_furniture(ctx, rep)), ("streets", lambda: check_streets(ctx))]:
        try:
            fn()
            print("ok", name)
        except AssertionError as e:
            failed.append(name)
            print("FAIL", name, e)
        C.set_grid(GX0, GZ0)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
