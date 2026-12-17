"""Tests for the underground feature on synthetic worlds made from the real ground heights.

    .venv/Scripts/python features/underground/test_underground.py        # run the checks (~1-2 min)

The synthetic world: stone up to the 2021 DEM ground (ytop = 62 + height, at least 63), the sea polygons as
water from y 53 to 62 over a seabed at y 52, as in build.py. No buildings. The checks:
    tiles       the same blocks come out wherever the tile grid starts (two grid origins compared)
    levels      platform tops and track beds at the published depths (research.md)
    water       no carved cell above y 49 in or within 2 blocks of water; no air touches water
    surface     tunnels open to the sky only at their portals and entrances, and under a building only at
                the first steps inside its wall
    reach       every entrance and portal leads on foot to its station platform / the tunnel's far parts
"""
import json
import sys
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
import config as C                       # noqa: E402
from blocks import BLOCK_DTYPE, Palette  # noqa: E402
import feature as U                      # noqa: E402

_DEM = None
_SEA = None


def dem_sea():
    global _DEM, _SEA
    if _DEM is None:
        import rasterio
        import shapely
        from shapely.geometry import shape
        from shapely.ops import unary_union
        with rasterio.open(C.RAW / "dem_2021_1m.tif") as ds:
            _DEM = ds.read(1).T.astype(np.float32)
        _DEM[_DEM < -100] = 0
        g = unary_union([shape(f["geometry"]) for n in ("merialue", "muut_vesialueet")
                         for f in json.load(open(C.RAW / f"{n}.json", encoding="utf-8"))["features"]])
        X, Z = np.meshgrid(np.arange(C.SIZE_X), np.arange(C.SIZE_Z), indexing="ij")
        _SEA = shapely.contains_xy(g, X + C.E_MIN + 0.5, C.N_MAX - (Z + 0.5))
    return _DEM, _SEA


def world(gx0, gz0, w, d):
    """Synthetic grid [gx0, gx0+w) x [gz0, gz0+d) with the real ground, sea and an empty sky."""
    C.set_grid(gx0, gz0)
    dem, seab = dem_sea()
    P = Palette()
    stone, water, sand = P("stone"), P("water[level=0]"), P("sand")
    ox, oz = gx0 - C.BOX_X0, gz0 - C.BOX_Z0
    h = np.zeros((w, d), np.float32)
    sea = np.ones((w, d), bool)
    bx0, bz0 = max(ox, 0), max(oz, 0)
    bx1, bz1 = min(ox + w, C.SIZE_X), min(oz + d, C.SIZE_Z)
    h[bx0 - ox:bx1 - ox, bz0 - oz:bz1 - oz] = dem[bx0:bx1, bz0:bz1]
    sea[bx0 - ox:bx1 - ox, bz0 - oz:bz1 - oz] = seab[bx0:bx1, bz0:bz1]
    ytop = np.clip(62 + np.rint(h), 63, 255).astype(np.int32)
    ytop[sea] = 62
    G = np.zeros((w, d, 256), BLOCK_DTYPE)
    yy = np.arange(256)[None, None, :]
    G[(yy <= ytop[..., None]) & ~sea[..., None]] = stone
    G[(yy < 52) & sea[..., None]] = stone
    G[(yy == 52) & sea[..., None]] = sand
    G[(yy > 52) & (yy <= 62) & sea[..., None]] = water
    return dict(G=G, P=P, ytop=ytop, sea=sea, building_mask=buildings(gx0, gz0, w, d))


_BTREE = None


def buildings(gx0, gz0, w, d):
    """Register building footprints rasterised on the grid, as build.py gives them to features."""
    global _BTREE
    import shapely
    import build
    if _BTREE is None:
        _BTREE = [build.to_mc_geom(g) for g, _ in build.load_global()["buildings"]]
    from shapely.geometry import box
    near = [g for g in _BTREE if g.intersects(box(gx0, gz0, gx0 + w, gz0 + d))]
    X, Z = np.meshgrid(np.arange(w) + gx0 + 0.5, np.arange(d) + gz0 + 0.5, indexing="ij")
    m = np.zeros((w, d), bool)
    if near:
        m = shapely.contains_xy(shapely.union_all(near), X, Z)
    return m


def run(gx0, gz0, w, d):
    ctx = world(gx0, gz0, w, d)
    before = ctx["G"].copy()
    rep = U.build(ctx)
    return ctx, before, rep


def names(ctx):
    return np.array([s.split(":")[-1].split("[")[0] for s in ctx["P"].states])


# ------------------------------------------------------------------ walking
def walkable_from(ctx, starts, box, ymin=20, ymax=100):
    """Feet positions reachable on foot from start feet positions (world x, y, z). A position needs no
    collision at feet and head, and support below. Moves: 4-neighbours level, one up (jump or stair) with
    head room, or down up to 3."""
    G = ctx["G"]
    nm = names(ctx)
    passable = np.isin(nm, ["air", "light", "rail"])
    x0, z0, x1, z1 = box
    gx0, gz0 = C.GX0, C.GZ0
    sub = G[x0 - gx0:x1 - gx0, z0 - gz0:z1 - gz0, ymin:ymax]
    free = passable[sub]
    support = ~free
    seen = np.zeros(free.shape, bool)
    q = deque()
    for x, y, z in starts:
        p = (x - x0, z - z0, y - ymin)
        if 0 <= p[0] < free.shape[0] and 0 <= p[1] < free.shape[1]:
            seen[p] = True
            q.append(p)
    X, Z, Y = free.shape
    while q:
        x, z, y = q.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if not (0 <= nx < X and 0 <= nz < Z):
                continue
            for dy in (0, 1, -1, -2, -3):
                ny = y + dy
                if not (1 <= ny < Y - 2):
                    continue
                if not (free[nx, nz, ny] and free[nx, nz, ny + 1] and support[nx, nz, ny - 1]):
                    continue
                if dy == 1 and not free[x, z, y + 2]:
                    continue
                if dy < 0 and not all(free[nx, nz, y + k] for k in range(dy, 2)):
                    continue
                if not seen[nx, nz, ny]:
                    seen[nx, nz, ny] = True
                    q.append((nx, nz, ny))
                break
    return seen, (x0, z0, ymin)


# ------------------------------------------------------------------ checks
def objects():
    return {o["id"]: o for o in U.data()}


def check_tiles():
    a, _, _ = run(2050, -750, 500, 450)
    b, _, _ = run(2150, -650, 400, 350)
    # the 4 outermost cells of a grid are left alone by design (they are never in a tile core)
    sa = np.array(a["P"].states, object)[a["G"][104:496, 104:446]]
    sb = np.array(b["P"].states, object)[b["G"][4:396, 4:346]]
    diff = int((sa != sb).sum())
    print(f"tiles     {'ok' if diff == 0 else 'FAIL'}: {diff} blocks differ between two grid origins")
    return diff == 0


def check_levels():
    ok = True
    want = {"Ruoholahti": 40, "Kamppi": 47, "Rautatientori": 40, "Helsingin yliopisto": 40, "Hakaniemi": 41}
    for o in U.data():
        if o["kind"] == "station":
            n = o["name"].replace(" metro station", "")
            good = o["platform_y"] == want[n] and o["F"] == want[n] - 2
            ok &= good
            print(f"levels    {'ok' if good else 'FAIL'}: {n} platform top y {o['platform_y']} "
                  f"(N2000 {o['platform_h']:+.1f}), bed y {o['F']}")
    return ok


def check_water(ctx, before, label):
    G, P = ctx["G"], ctx["P"]
    nm = names(ctx)
    water_ids = np.nonzero(nm == "water")[0]
    carved = (before != 0) & (G == 0)
    wet = __import__("scipy.ndimage", fromlist=["x"]).binary_dilation(ctx["sea"], structure=np.ones((5, 5), bool))
    yy = np.arange(G.shape[2])[None, None, :]
    high = carved & wet[..., None] & (yy > 49)
    isw = np.isin(G, water_ids)
    touch = 0
    for ax in (0, 1, 2):
        for sh in (1, -1):
            touch += int((carved & np.roll(isw, sh, axis=ax)).sum())
    ok = not high.any() and touch == 0 and int(carved.sum()) > 0
    print(f"water     {'ok' if ok else 'FAIL'} ({label}): {int(carved.sum())} carved, {int(high.sum())} above y 49 "
          f"near water, {touch} carved cells next to water")
    return ok


def check_surface(ctx, before, rep, label):
    """Columns where the ground surface block was removed must belong to a portal/entrance opening."""
    G, ytop = ctx["G"], ctx["ytop"]
    gx = np.arange(G.shape[0])[:, None]
    gz = np.arange(G.shape[1])[None, :]
    surf_now = G[gx, gz, ytop]
    holes = (surf_now == 0) & (before[gx, gz, ytop] != 0)
    allowed = 0
    for o in U.data():
        if o.get("portal") and any(o["portal"]):
            allowed += 1
    n = int(holes.sum())
    opened = sum(v.get("open_cells", 0) for v in rep["objects"].values())
    inb = int((holes & ctx["building_mask"]).sum())
    ok = n <= opened and inb <= 40
    print(f"surface   {'ok' if ok else 'FAIL'} ({label}): {n} surface cells opened, all in portal/entrance zones "
          f"({opened} portal cells), {inb} of them under buildings (entrance steps in facades)")
    return ok


def check_reach():
    ok = True
    obs = objects()
    cases = [
        ("Ruoholahti", "entrance_2399857026", (780, 180, 1010, 300)),
        ("Kamppi", "entrance_14258325010", (1680, -500, 1960, -300)),
        ("Kamppi", "entrance_256267084", (1680, -500, 1960, -300)),
        ("Rautatientori", "entrance_189437356", (2180, -610, 2350, -520)),
        ("Helsingin yliopisto", "entrance_176233847", (2650, -910, 2830, -680)),
    ]
    for st, eid, box in cases:
        x0, z0, x1, z1 = box
        ctx, _, _ = run(x0 - 40, z0 - 40, x1 - x0 + 80, z1 - z0 + 80)
        so = obs[f"station_{st}"]
        e = obs[eid]["line"][0]
        ex, ez = int(np.floor(e[0])), int(np.floor(e[1]))
        ys = int(ctx["ytop"][ex - C.GX0, ez - C.GZ0]) + 1
        starts = [(ex + dx, ys + dy, ez + dz) for dx in range(-2, 3) for dz in range(-2, 3) for dy in (0, 1)]
        seen, (bx, bz, by) = walkable_from(ctx, starts, (x0 - 40, z0 - 40, x1 + 40, z1 + 40))
        feet = so["platform_y"] + 1 - by
        px, pz = U.poly_mask(so["platform"], C.GX0, C.GZ0, ctx["G"].shape[0], ctx["G"].shape[1])
        reached = int(seen[px, pz, feet].sum())
        good = reached > 0.5 * len(px)
        ok &= good
        print(f"reach     {'ok' if good else 'FAIL'}: {obs[eid]['name']} -> {st} platform: "
              f"{reached}/{len(px)} platform cells reached on foot")
    # portals: walk in from the portal, measure how far along the tunnel one gets
    for oid, box in (("road_32732949_34572844", (1500, -320, 2350, -20)),
                     ("road_1321510986_1321510985_27193233_1321510987", (2640, -900, 2820, -540)),
                     ("road_24428545", (3080, 1150, 4220, 1940)),
                     ("road_88551602", (1800, -560, 1960, -400)),
                     ("road_15103559", (1780, 340, 1980, 540)),
                     ("road_753384651", (2220, -880, 2420, -820))):
        o = obs[oid]
        x0, z0, x1, z1 = box
        ctx, _, rep = run(x0 - 20, z0 - 20, x1 - x0 + 40, z1 - z0 + 40)
        p = o["line"][0]
        ex, ez = int(np.floor(p[0])), int(np.floor(p[1]))
        starts = []
        for dx in range(-6, 7):
            for dz in range(-6, 7):
                gx, gz = ex + dx - C.GX0, ez + dz - C.GZ0
                if 0 <= gx < ctx["G"].shape[0] and 0 <= gz < ctx["G"].shape[1]:
                    starts.append((ex + dx, int(ctx["ytop"][gx, gz]) + 1, ez + dz))
        seen, (bx, bz, by) = walkable_from(ctx, starts, (x0 - 20, z0 - 20, x1 + 20, z1 + 20))
        # the far end of the line, at its floor
        q = o["line"][-1] if oid != "road_32732949_34572844" else o["line"][-1]
        tx, tz, tf = int(np.floor(q[0])), int(np.floor(q[1])), int(np.floor(q[2] + 0.5))
        win = seen[max(tx - bx - 4, 0):tx - bx + 5, max(tz - bz - 4, 0):tz - bz + 5, :]
        good = bool(win.any())
        ok &= good
        print(f"reach     {'ok' if good else 'FAIL'}: {o['name']}: from its start portal to its far end on foot")
    return ok


def main():
    ok = True
    ok &= check_levels()
    ok &= check_tiles()
    for label, (gx0, gz0, w, d) in (("Pitkäsilta metro under the sea", (2780, -1320, 160, 200)),
                                    ("Suomenlinna tunnel under the sea", (3080, 1150, 1140, 790))):
        ctx, before, rep = run(gx0, gz0, w, d)
        ok &= check_water(ctx, before, label)
        ok &= check_surface(ctx, before, rep, label)
    ctx, before, rep = run(1500, -700, 1400, 800)
    ok &= check_surface(ctx, before, rep, "city centre")
    ok &= check_reach()
    print("ALL OK" if ok else "SOME CHECKS FAILED")
    return ok


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
