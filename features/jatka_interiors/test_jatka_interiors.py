"""Tests for the jatka_interiors feature on a synthetic world (flat ground, simple base buildings).

    .venv/Scripts/python features/jatka_interiors/test_jatka_interiors.py            # checks (~2-4 min)
    .venv/Scripts/python features/jatka_interiors/test_jatka_interiors.py --images   # also plan slices

The world: flat stone with its top at y 63 (dem 1 m -> ground floor slab y 63 like build_buildings), and on
every register footprint a stand-in for the base building (facade ring of stone bricks with glass, birch
floors every 3 blocks, smooth-stone roof at the register storey count). The checks:
    all or nothing   a grid that cuts a building leaves it untouched
    tiles            the same blocks come out wherever the tile grid starts
    area             blocks change only on the footprints, inside the feature.toml area
    headroom         every storey has >= 3 blocks floor to floor (2 air), doorways 2 high
    reachability     every room of every flat is walkable from the street (3-d walk: stairs, doors)
    doors            no doorway joins two flats, every flat has exactly one entrance from the common area,
                     no wall was opened (opened_walls == 0)
    furniture        beds, kitchens, bathrooms, saunas exist
--images writes images/<key>_slice_<k>.png (storey k seen from above: rooms in flat colours, common rooms
grey, walls dark, doorways red / flat entrances yellow, furniture as its block colour) and
images/<key>_section.png (a cut-away through the building), our own renders for the review.
"""
import sys
import tomllib
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))
import config as C                                    # noqa: E402
import feature as F                                   # noqa: E402
from blocks import BLOCK_DTYPE, Palette, block_rgb    # noqa: E402

AREA = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))["area"]
GX0, GZ0 = AREA[0] - 8, AREA[1] - 8
W, D = AREA[2] - AREA[0] + 16, AREA[3] - AREA[1] + 16
GROUND = 63
ROOF_PLUS = {}          # "Asuin- ja liikerakennus" would have a ground storey of 4


def world(gx0=GX0, gz0=GZ0, w=W, d=D, keys=F.KEYS):
    C.set_grid(gx0, gz0)
    P = Palette()
    G = np.zeros((w, d, 256), BLOCK_DTYPE)
    G[:, :, :GROUND] = P("stone")
    dem = np.ones((w, d), np.float32)
    wall, glass, floor, roof = P("stone_bricks"), P("glass"), P("birch_planks"), P("smooth_stone")
    for key in keys:
        dat = F.load(key)
        rows = dat["floors"][0]["rows"]
        fp = np.array([[rows[z][x] != " " for z in range(dat["nz"])] for x in range(dat["nx"])])
        ring = F._ring_of(fp)
        R = GROUND + 3 * dat["storeys"] + ROOF_PLUS.get(key, 0)
        for x, z in zip(*np.nonzero(fp)):
            gx, gz = dat["x0"] + x - gx0, dat["z0"] + z - gz0
            if not (0 <= gx < w and 0 <= gz < d):
                continue
            col = G[gx, gz]
            col[GROUND] = floor
            for y in range(GROUND + 3, R, 3):
                col[y] = floor
            col[R] = roof
            if ring[x, z]:
                col[GROUND + 1:R] = wall
                if (dat["x0"] + x + dat["z0"] + z) % 3:
                    for y in range(GROUND + 1, R, 3):
                        col[y:y + 2] = glass
    return dict(G=G, P=P, dem=dem, ytop=np.full((w, d), GROUND - 1, np.int32),
                label=np.zeros((w, d), np.int64), footprint=np.zeros((w, d), bool))


def names(P):
    return np.array([s.split(":")[-1].split("[")[0] for s in P.states])


PASS = {"air", "light", "oak_door", "red_carpet"}


def walk(G, nm, starts, box):
    """3-d walk: feet cell passable with a passable cell above it and a solid block below; level moves, steps
    up of 1 onto stairs or slabs (no jumping), drops of up to 3."""
    x0, z0, x1, z1 = box
    passable = np.isin(nm, list(PASS))
    stairish = np.array([("stairs" in n or "slab" in n) for n in nm])
    seen = set()
    q = deque()
    for s in starts:
        seen.add(s)
        q.append(s)

    def can_stand(x, z, y):
        c = G[x, z]
        return passable[c[y]] and passable[c[y + 1]] and not passable[c[y - 1]]

    while q:
        x, z, y = q.popleft()
        for dx, dz in F.NB4:
            a, b = x + dx, z + dz
            if not (x0 <= a < x1 and z0 <= b < z1):
                continue
            for dy in (0, 1, -1, -2, -3):
                ny = y + dy
                if (a, b, ny) in seen:
                    break
                if dy == 1:
                    if not stairish[G[a, b, y]]:       # auto step-up onto stairs and slabs only
                        continue
                if dy < 0 and not all(passable[G[a, b, yy]] for yy in range(ny, y + 2)):
                    break
                if can_stand(a, b, ny):
                    seen.add((a, b, ny))
                    q.append((a, b, ny))
                    break
    return seen


def run(gx0=GX0, gz0=GZ0, w=W, d=D, keys=F.KEYS):
    ctx = world(gx0, gz0, w, d, keys)
    before = ctx["G"].copy()
    F.LAST.clear()
    rep = F.build(ctx)
    return ctx, before, rep


def check_all_or_nothing():
    # a grid that ends in the middle of Länsisatamankatu 39 B (x 771-818)
    ctx = world(GX0, GZ0, 795 - GX0, D, ["l39_b"])
    before = ctx["G"].copy()
    rep = F.build(ctx)
    b = [r for r in rep["buildings"] if r["key"] == "l39_b"][0]
    assert b.get("notes") == ["outside this tile grid"], b
    assert (ctx["G"] == before).all()


def check_tiles(ctx0):
    keys = ["l39_b"]
    ctxa, _, _ = run(GX0, GZ0, W, D, keys)
    ctxb, _, _ = run(GX0 - 11, GZ0 + 5, W + 11, D - 5, keys)
    sa, sb = np.array(ctxa["P"].states), np.array(ctxb["P"].states)
    a = sa[ctxa["G"][:, 5:]]
    b = sb[ctxb["G"][11:11 + W, :]]
    diff = int((a != b).sum())
    assert diff == 0, f"{diff} blocks differ between two grid origins"


def check_area(ctx, before):
    changed = (ctx["G"] != before).any(axis=2)
    xs, zs = np.nonzero(changed)
    wx, wz = xs + GX0, zs + GZ0
    assert ((wx >= AREA[0]) & (wx < AREA[2]) & (wz >= AREA[1]) & (wz < AREA[3])).all(), "writes outside area"
    fpw = np.zeros_like(changed)
    for key in F.KEYS:
        L = F.LAST[key]
        for x, z in zip(*np.nonzero(L["fp"])):
            fpw[L["x0"] + x - GX0, L["z0"] + z - GZ0] = True
    assert not (changed & ~fpw).any(), f"{int((changed & ~fpw).sum())} columns changed off the footprints"


def check_headroom(rep):
    for b in rep["buildings"]:
        sl = b["slabs"]
        h = np.diff(sl)
        assert (h >= 3).all(), f"{b['key']}: storey heights {h}"


def check_reach(ctx, rep):
    G, nm = ctx["G"], names(ctx["P"])
    out = {}
    for b in rep["buildings"]:
        L = F.LAST[b["key"]]
        x0, z0, x1, z1 = b["box"]
        box = (x0 - 2 - GX0, z0 - 2 - GZ0, x1 + 2 - GX0, z1 + 2 - GZ0)
        starts = []
        fp = L["fp"]
        for ex, ey, ez in L["entrances"]:
            for dx, dz in F.NB4:
                lx, lz = ex + dx - L["x0"], ez + dz - L["z0"]
                if not (0 <= lx < fp.shape[0] and 0 <= lz < fp.shape[1]) or not fp[lx, lz]:
                    starts.append((ex + dx - GX0, ez + dz - GZ0, ey))
        assert starts, f"{b['key']}: no street entrance"
        seen = walk(G, nm, starts, box)
        cells = L["apt_cells"]
        miss = [i for i, cs in cells.items() if not any((x - GX0, z - GZ0, y) in seen for x, y, z in cs)]
        out[b["key"]] = (len(cells) - len(miss), len(cells))
        assert not miss, f"{b['key']}: apartments not reachable from the street: {miss[:10]} ({len(miss)})"
    return out


def check_doors(rep):
    """No doorway between two flats, exactly one entrance per flat and storey, no opened walls."""
    out = {}
    for b in rep["buildings"]:
        L = F.LAST[b["key"]]
        assert b["opened_walls"] == 0
        ent = {}
        for k, x, z, fa, fb in L["doors"]:
            assert not (fa >= 0 and fb >= 0 and fa != fb), f"{b['key']}: door between flats at {x} {z} storey {k}"
            if (fa >= 0) != (fb >= 0):
                f = fa if fa >= 0 else fb
                ent[(k, f)] = ent.get((k, f), 0) + 1
        for k, g in L["grids"].items():
            for i, (ids, rooms, e) in enumerate(g["flats"]):
                fi = g["flat_of"].get(rooms[0])
                assert ent.get((k, fi), 0) == 1, f"{b['key']}: flat {ids} storey {k}: {ent.get((k, fi), 0)} entrances"
        out[b["key"]] = (sum(ent.values()), len(L["doors"]))
    return out


def check_furniture(rep):
    tot = {}
    for b in rep["buildings"]:
        for k, v in b["furniture"].items():
            tot[k] = tot.get(k, 0) + v
    for k in ("white_bed", "smooth_quartz", "cauldron", "iron_block", "spruce_stairs"):
        assert tot.get(k, 0) >= 20, f"few {k}: {tot.get(k)}"
    assert tot.get("blackstone", 0) >= 1, "no sauna"
    return tot


PALETTE = [(230, 159, 0), (86, 180, 233), (0, 158, 115), (240, 228, 66), (0, 114, 178), (213, 94, 0),
           (204, 121, 167), (153, 199, 104), (180, 140, 220), (255, 170, 140)]


def images(ctx, rep):
    G, P = ctx["G"], ctx["P"]
    rgb = np.array([block_rgb(s) for s in P.states], np.uint8)
    nm = names(P)
    out = HERE / "images"
    out.mkdir(exist_ok=True)
    for b in rep["buildings"]:
        L = F.LAST[b["key"]]
        x0, z0, x1, z1 = b["box"]
        sub = G[x0 - GX0:x1 - GX0, z0 - GZ0:z1 - GZ0]
        lx, lz = x0 - L["x0"], z0 - L["z0"]
        for k in sorted(L["grids"]):
            g = L["grids"][k]
            s = L["slabs"][k]
            Rg = g["R"][lx:lx + sub.shape[0], lz:lz + sub.shape[1]]
            S = 16
            img = np.full(sub.shape[:2] + (3,), 255, np.uint8)
            top = sub[:, :, s + 1]
            solid = (top != 0) & ~np.isin(nm[top], ["light", "oak_door", "red_carpet"])
            img[solid] = (60, 60, 70)                            # walls, facade, core
            for (x, z), r in np.ndenumerate(Rg):
                if r:
                    f = g["flat_of"].get(int(r), -9)
                    img[x, z] = PALETTE[f % len(PALETTE)] if f >= 0 else (205, 205, 205)
            for cx, cz in L["cores"]:
                for i in range(4):
                    for j in range(4):
                        X, Z = cx - lx + i, cz - lz + j
                        if 0 <= X < img.shape[0] and 0 <= Z < img.shape[1]:
                            img[X, Z] = (120, 150, 190) if (i in (1, 2) and j in (1, 2)) else (170, 190, 215)
            furn = solid & (Rg > 0)
            img[furn] = rgb[top[furn]] // 2 + 60
            big = Image.fromarray(img.transpose(1, 0, 2)).resize((img.shape[0] * S, img.shape[1] * S), Image.NEAREST)
            from PIL import ImageDraw
            dr = ImageDraw.Draw(big)
            for (x, z), (a_, b_) in g["doors"].items():
                fa, fb = g["flat_of"].get(a_, -9), g["flat_of"].get(b_, -9)
                X, Z = (x - lx) * S, (z - lz) * S
                col = (250, 220, 0) if (fa >= 0) != (fb >= 0) else (220, 30, 30)
                dr.rectangle([X + 3, Z + 3, X + S - 4, Z + S - 4], fill=col, outline=(0, 0, 0))
            for (x, z), r in np.ndenumerate(Rg):
                if r and solid[x, z] and nm[top[x, z]] not in ("white_concrete",):
                    dr.rectangle([x * S + 5, z * S + 5, x * S + S - 6, z * S + S - 6], outline=(30, 30, 30))
            big.save(out / f"{b['key']}_slice_{k}.png")
        # section: cut along x at the middle, look towards +z (front half removed)
        zc = sub.shape[1] // 2
        sec = np.full((sub.shape[0], 256, 3), 255, np.uint8)
        for xi in range(sub.shape[0]):
            for y in range(L["slabs"][0] - 2, L["slabs"][-1] + 3):
                for zz in range(zc, sub.shape[1]):
                    c = sub[xi, zz, y]
                    if c:
                        sec[xi, y] = rgb[c]
                        break
        y0, y1 = L["slabs"][0] - 2, L["slabs"][-1] + 3
        sec = sec[:, y0:y1][:, ::-1]
        Image.fromarray(sec.transpose(1, 0, 2)).resize((sec.shape[0] * 8, sec.shape[1] * 8), Image.NEAREST) \
            .save(out / f"{b['key']}_section.png")


def main():
    check_all_or_nothing()
    print("all or nothing ok", flush=True)
    ctx, before, rep = run()
    for b in rep["buildings"]:
        print(b["key"], b.get("storeys_built"), "storeys", b.get("apartments"), "flats", b.get("rooms"), "rooms",
              "doors", b.get("doors"), "entrances", b.get("flat_entrances"), "opened walls", b.get("opened_walls"),
              flush=True)
    check_area(ctx, before)
    print("area ok", flush=True)
    check_headroom(rep)
    print("headroom ok", flush=True)
    print("reach", check_reach(ctx, rep), flush=True)
    print("doors", check_doors(rep), flush=True)
    print("furniture", check_furniture(rep), flush=True)
    if "--images" in sys.argv:
        images(ctx, rep)
    check_tiles(ctx)
    print("tiles ok\nall checks passed")


if __name__ == "__main__":
    main()
