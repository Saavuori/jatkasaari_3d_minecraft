"""Ahdinranta: beach, shore promenade, Valtamerilaituri and the outdoor exercise area round the Ahdinallas basin.

Source: City of Helsinki street and park plan "AHDINRANTA" (drawing 32037/2, Ramboll Finland Oy, 28.1.2025, 1:500,
ETRS-GK25 / N2000), data/raw/future/ahdinallas_park/puistosuunnitelma.pdf. trace_plan.py turned its vectors into
plan.json (world coordinates): the filled areas in painting order with their legend class, trees, shrubs, benches,
bins, fitness equipment, stones, handrails, bollard lights and pole lamps. Levels are the plan's spot heights
(read by eye, listed in SPOTS) interpolated over the walks, then over the soft areas between the walks, the water
and the ground round the plan. See research.md.

Runs after future_jatkasaari (pre_trees, order 35). It rebuilds only the cells the plan colours (its public areas)
and the basin water inside the plan; the plots 20835/20836, their buildings, bridges and every register building
are left alone. Built only when the whole plan fits the tile grid; every random choice is hashed from the world cell.
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from shapely.geometry import LineString, Polygon

import config as C

HERE = Path(__file__).resolve().parent
NAME = "Ahdinranta: beach, shore, Valtamerilaituri and outdoor exercise area"
PAD = 8                      # window margin round the plan (neighbour levels, tree crowns)
SEA = 62                     # water surface block (N2000 0 m)
BED = 52                     # basin bed (the existing Ahdinallas bed is sand at y 52)

# classes (paint order from the plan); 0 = not ours
NONE, WATER, CONCRETE, ASPHALT, SETTS, STONE, WARN, TIMBER, SAND, LAWN, PLANT, REVET, PAVERS = range(13)
CLS = {"water": WATER, "concrete": CONCRETE, "asphalt": ASPHALT, "setts": SETTS, "stone_paving": STONE,
       "warning_strip": WARN, "timber": TIMBER, "sand": SAND, "lawn": LAWN, "planting": PLANT,
       "pavers": PAVERS}
# "building" areas (the floating spa and the plots' building areas, the service-building reservations) paint nothing;
# the beach service building (Uimarannan huoltorakennus) is built as a small pavilion, see SERVICE
WALK = (CONCRETE, ASPHALT, SETTS, STONE, WARN, PAVERS)
SOFT = (TIMBER, SAND, LAWN, PLANT, REVET)

# spot heights of the plan (N2000 m), positions read from the drawing and moved to world x, z with the transform
SPOTS = [
    (847.7, 1388.3, 4.0), (853.9, 1391.7, 4.0),                         # NE corner at Ahdinranta street
    (820.1, 1396.0, 2.8), (844.1, 1397.7, 2.9), (849.0, 1404.9, 2.9),   # north tip, east walk
    (839.2, 1408.3, 2.8),                                               # lawn by the changing-booth deck
    (836.3, 1417.9, 1.8), (813.8, 1420.6, 1.5), (793.0, 1439.0, 1.0),   # beach walk
    (827.9, 1423.7, 0.9),                                               # top of the sand at the seating step
    (860.5, 1423.9, 2.1), (876.7, 1426.9, 4.0),                         # promenade N end, upper walk
    (860.5, 1443.9, 2.0), (872.0, 1445.0, 2.1), (857.6, 1456.0, 2.0), (853.0, 1468.0, 2.0),
    (871.0, 1475.5, 4.1), (878.0, 1479.6, 4.2), (861.2, 1480.8, 2.1), (869.8, 1495.1, 4.2),
    (846.8, 1507.8, 2.1), (861.7, 1509.3, 4.2), (835.9, 1529.2, 2.1), (848.3, 1533.2, 4.2),
    (790.5, 1532.1, 2.0), (824.0, 1541.1, 2.0), (795.2, 1539.1, 2.1), (826.9, 1545.7, 2.1),
    (798.4, 1555.1, 2.1), (836.0, 1557.2, 4.2), (774.9, 1560.2, 2.0), (781.8, 1565.0, 2.1),
    (793.0, 1571.6, 2.4), (809.5, 1580.3, 2.7), (824.0, 1580.3, 3.0),  # Valtamerilaituri along Atlantinkatu
    (863.6, 1608.7, 4.0), (854.8, 1614.6, 4.1),                         # its SE end at the street
]
# changing booths (pukeutumiskoppi, 3) on the timber deck north of the beach: the plan's "PK" symbols
BOOTHS = [(846.1, 1410.6), (848.3, 1414.5), (852.0, 1417.8)]
# beach service building (Uimarannan huoltorakennus, a space reservation): centre of its footprint and the point
# its door faces (the beach side of the plaza)
SERVICE = (853.0, 1376.5, 845.0, 1392.0)

GRASS = "grass_block[snowy=false]"
AZALEA = "azalea_leaves[distance=1,persistent=true,waterlogged=false]"
AZALEA_F = "flowering_azalea_leaves[distance=1,persistent=true,waterlogged=false]"
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
BARS = "iron_bars[east={e},north={n},south={s},waterlogged=false,west={w}]"
BENCH = "spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
TABLE = "spruce_slab[type=top,waterlogged=false]"
SLAB = "spruce_slab[type=bottom,waterlogged=false]"
FLOWERS = ["allium", "cornflower", "oxeye_daisy", "azure_bluet", "pink_tulip", "poppy"]
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}

_PLAN = None


def _plan():
    global _PLAN
    if _PLAN is None:
        _PLAN = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    return _PLAN


def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell (the same in every tile)."""
    v = (int(wx) * 73856093) ^ (int(wz) * 19349663) ^ (int(salt) * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def plan_box():
    """World box [x0, z0, x1, z1] of everything the plan paints (the build gate)."""
    pts = np.array([q for a in _plan()["areas"] for q in a[1]])
    return (int(math.floor(pts[:, 0].min())), int(math.floor(pts[:, 1].min())),
            int(math.ceil(pts[:, 0].max())) + 1, int(math.ceil(pts[:, 1].max())) + 1)


def _laplace(fixed, val, free):
    """Harmonic interpolation on the 4-neighbour grid: cells in `free` get the average of their free or fixed
    neighbours (other cells are walls: no flux). Components of `free` with no fixed neighbour stay NaN."""
    out = np.where(fixed, val, np.nan)
    lab, n = ndimage.label(free)
    touch = ndimage.binary_dilation(fixed) & free
    ok_comp = np.zeros(n + 1, bool)
    ok_comp[np.unique(lab[touch])] = True
    ok_comp[0] = False
    solve = free & ok_comp[lab]
    idx = -np.ones(free.shape, np.int64)
    xs, zs = np.nonzero(solve)
    idx[xs, zs] = np.arange(len(xs))
    if not len(xs):
        return out
    W, D = free.shape
    rows, cols, data = [], [], []
    rhs = np.zeros(len(xs))
    diag = np.zeros(len(xs))
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, nz = xs + dx, zs + dz
        inb = (nx >= 0) & (nx < W) & (nz >= 0) & (nz < D)
        nxc, nzc = np.clip(nx, 0, W - 1), np.clip(nz, 0, D - 1)
        nfree = inb & solve[nxc, nzc]
        nfix = inb & fixed[nxc, nzc] & ~solve[nxc, nzc]
        diag += nfree | nfix
        rows.append(np.nonzero(nfree)[0])
        cols.append(idx[nxc[nfree], nzc[nfree]])
        data.append(-np.ones(int(nfree.sum())))
        rhs[nfix] += val[nxc[nfix], nzc[nfix]]
    i = np.arange(len(xs))
    A = coo_matrix((np.concatenate(data + [diag]), (np.concatenate(rows + [i]), np.concatenate(cols + [i]))),
                   shape=(len(xs), len(xs))).tocsr()
    out[xs, zs] = spsolve(A, rhs)
    return out


def build(ctx):
    G, P, ytop, sea = ctx["G"], ctx["P"], ctx["ytop"], ctx["sea"]
    W, D, H = G.shape
    bx0, bz0, bx1, bz1 = plan_box()
    x0, z0, x1, z1 = bx0 - PAD - C.GX0, bz0 - PAD - C.GZ0, bx1 + PAD - C.GX0, bz1 + PAD - C.GZ0
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return {"name": NAME, "notes": ["plan area not whole in this grid"], "blocks": 0}
    OX, OZ = x0 + C.GX0, z0 + C.GZ0                     # world position of window cell (0, 0)
    sl = (slice(x0, x1), slice(z0, z1))
    w, d = x1 - x0, z1 - z0
    Gw, yw, sw = G[sl], ytop[sl], sea[sl]
    label = ctx["label"][sl]
    deck = ctx["deck"][sl] if ctx.get("deck") is not None else np.zeros((w, d), bool)
    rast = lambda geoms: ctx["rasterize"](list(geoms), w, d)     # noqa: E731
    loc = lambda x, z: (x - OX, z - OZ)                            # noqa: E731
    plan = _plan()

    # ---------------------------------------------------------------- classes, in the plan's painting order
    cls = np.zeros((w, d), np.int8)
    for name, ext, holes in plan["areas"]:
        c = CLS.get(name)
        if c is None:
            continue
        g = Polygon([loc(*q) for q in ext], [[loc(*q) for q in h] for h in holes])
        cls[rast([g])] = c
    # gaps between the plan's areas (edge lines, kerbs, the stone revetment at the beach's west end):
    # cells enclosed by the plan's areas take the nearest class; next to the beach and the water, revetment
    painted = cls != NONE
    hull = ndimage.binary_closing(painted, iterations=2) | painted
    hull = ndimage.binary_fill_holes(hull)
    gap = hull & ~painted
    if gap.any():
        _, (ix, iz) = ndimage.distance_transform_edt(~painted, return_indices=True)
        near = cls[ix, iz]
        near_land = cls.copy()
        near_land[cls == WATER] = NONE
        _, (lx, lz) = ndimage.distance_transform_edt(near_land == NONE, return_indices=True)
        fill = np.where(near == WATER, near_land[lx, lz], near)
        # the unpainted stone revetment (kiviverhous) and water-channel play area at the beach's west end: the only
        # wide gap that touches the sand and the water; thin gaps (edge lines, kerbs) take the nearest class
        glab, ng = ndimage.label(gap, structure=np.ones((3, 3)))
        wide = np.zeros(ng + 1, bool)
        if ng:
            size = ndimage.sum(gap, glab, index=np.arange(ng + 1))
            touch_s = ndimage.maximum(ndimage.binary_dilation(cls == SAND), glab, index=np.arange(ng + 1))
            touch_w = ndimage.maximum(ndimage.binary_dilation(cls == WATER), glab, index=np.arange(ng + 1))
            wide = (size >= 12) & (touch_s > 0) & (touch_w > 0)
            wide[0] = False
        fill = np.where(wide[glab], REVET, fill)
        cls[gap] = fill[gap]
    # never ours: register and future buildings, bridge decks
    keep_out = (label > 0) | deck
    cls[keep_out] = NONE
    # the world's Melkinlaituri and Atlantinsilta quays stand up to 2 m into the plan's water (raster of older data;
    # the plan's quay line matches the 2026 orthophoto within 0.4 m): those strips are the streets', not dug
    street_land = (cls == NONE) & ~sw
    near_street = ndimage.distance_transform_edt(~street_land) <= 3
    cls[(cls == WATER) & ~sw & near_street] = NONE
    water = cls == WATER
    land = (cls != NONE) & ~water
    mine = water | land

    # ---------------------------------------------------------------- levels
    hm = np.full((w, d), np.nan)
    spot_fix = np.zeros((w, d), bool)
    spot_val = np.zeros((w, d))
    for sx, sz, h in SPOTS:
        lx, lz = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= lx < w and 0 <= lz < d and land[lx, lz]:
            spot_fix[lx, lz] = True
            spot_val[lx, lz] = h
    walk = land & np.isin(cls, WALK)
    quay = land & ndimage.binary_dilation(water | (sw & ~mine), structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]]) \
        & ~np.isin(cls, (SAND, REVET))
    # walks: harmonic between the spot heights on them and the quay edges (at the nearest spot height on a quay)
    sp = np.array([(sx - OX, sz - OZ, h) for sx, sz, h in SPOTS if h <= 2.15])
    qx, qz = np.nonzero(quay & walk)
    qval = np.zeros((w, d))
    if len(qx):
        dd = (qx[:, None] + 0.5 - sp[None, :, 0]) ** 2 + (qz[:, None] + 0.5 - sp[None, :, 1]) ** 2
        qval[qx, qz] = sp[np.argmin(dd, axis=1), 2]
    fix_w = (spot_fix & walk) | (quay & walk)
    val_w = np.where(spot_fix & walk, spot_val, qval)
    hw = _laplace(fix_w, val_w, walk & ~fix_w)
    hm[walk] = hw[walk]
    # walk pieces without a spot height of their own: from the soft solve below
    # soft areas: harmonic between the walks, the water (+0.2 at the beach), spot heights and the ground round
    outside = ~mine & ~sw & ~keep_out
    world_h = yw.astype(float) - SEA
    water_edge = ndimage.binary_dilation(water | (sw & ~mine)) & np.isin(cls, (SAND, REVET))
    fix_s = (walk & ~np.isnan(hm)) | (spot_fix & ~walk) | water_edge | outside
    val_s = np.where(walk & ~np.isnan(hm), np.nan_to_num(hm), 0.0)
    val_s = np.where(spot_fix & ~walk, spot_val, val_s)
    val_s = np.where(water_edge, 0.2, val_s)
    val_s = np.where(outside, world_h, val_s)
    free_s = land & ~fix_s
    hs = _laplace(fix_s, val_s, free_s)
    todo = land & np.isnan(hm)
    hm[todo] = hs[todo]
    hm[land & np.isnan(hm)] = 2.0
    y = np.where(land, SEA + np.floor(hm + 0.5), 0).astype(np.int32)
    y[land] = np.clip(y[land], SEA, SEA + 6)
    # edges meet the ground round the plan within one block
    ring_lo = np.full((w, d), -999)
    ring_hi = np.full((w, d), 999)
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        o = np.roll(np.roll(outside, dx, 0), dz, 1)
        yo = np.roll(np.roll(yw, dx, 0), dz, 1)
        ring_lo = np.where(o, np.maximum(ring_lo, yo - 1), ring_lo)
        ring_hi = np.where(o, np.minimum(ring_hi, yo + 1), ring_hi)
    edge = land & (ring_lo > -999)
    y[edge] = np.clip(y[edge], np.minimum(ring_lo[edge], ring_hi[edge]), ring_hi[edge])

    # ---------------------------------------------------------------- water: dig what is still land, shallow beach
    stone, dirt, sand_id, water_id = P("stone"), P("dirt"), P("sand"), P("water[level=0]")
    n_dug = int((water & ~sw).sum())
    d_sand = ndimage.distance_transform_edt(~np.isin(cls, (SAND, REVET)))
    for x, z in zip(*np.nonzero(water)):
        bed = BED
        if d_sand[x, z] <= 9:
            bed = max(BED, SEA - 1 - int(d_sand[x, z] / 1.4))
        if not sw[x, z] or bed > BED:
            Gw[x, z, bed + 1:] = 0
            Gw[x, z, :BED] = np.where(Gw[x, z, :BED] == 0, stone, Gw[x, z, :BED])
            Gw[x, z, BED:bed + 1] = sand_id
            Gw[x, z, bed + 1:SEA + 1] = water_id
            yw[x, z] = SEA
            sw[x, z] = True

    # ---------------------------------------------------------------- land: columns and surfaces
    surf = {CONCRETE: [P("light_gray_concrete")], ASPHALT: [P("gray_concrete")],
            SETTS: [P("andesite"), P("tuff"), P("granite"), P("andesite"), P("polished_andesite")],
            STONE: [P("polished_andesite"), P("polished_diorite"), P("polished_andesite")],
            WARN: [P("polished_diorite")], PAVERS: [P("polished_granite"), P("granite"), P("polished_granite")],
            TIMBER: [P("spruce_planks")], SAND: [sand_id], LAWN: [P(GRASS)], PLANT: [P(GRASS)],
            REVET: [P("cobblestone"), P("andesite"), P("tuff"), P("stone")]}
    wall = P("light_gray_concrete")
    xs, zs = np.nonzero(land)
    n_fill = int((land & sw).sum())
    for x, z in zip(xs, zs):
        wx, wz = x + OX, z + OZ
        c = int(cls[x, z])
        top = int(y[x, z])
        col = Gw[x, z]
        old = int(yw[x, z])
        col[top + 1:] = 0
        lo = BED if sw[x, z] else max(old - 3, 0)
        if top > old or sw[x, z]:
            col[min(lo, top):top] = stone
            col[max(top - 3, lo):top] = dirt if c in (LAWN, PLANT, SAND) else stone
        if c == SAND:
            col[max(top - 2, 0):top] = sand_id
        if quay[x, z]:
            col[BED:top] = wall
        if c == REVET:
            col[max(top - 3, BED):top] = surf[REVET][0]
        opts = surf[c]
        col[top] = opts[int(_h01(wx, wz, 11) * len(opts)) % len(opts)]
        if quay[x, z] and c in WALK:
            col[top] = P("smooth_stone")                 # the quay cap with its steel edge
        yw[x, z] = top
        sw[x, z] = False

    # revetment stones running down under the water next to it
    rv = ndimage.binary_dilation(cls == REVET, iterations=2) & water
    for x, z in zip(*np.nonzero(rv)):
        b = int(np.nonzero(Gw[x, z] == sand_id)[0].max()) if (Gw[x, z] == sand_id).any() else BED
        for yy in range(b, SEA - 1):
            if _h01(x + OX, z + OZ, 12 + yy) < 0.7:
                Gw[x, z, yy] = surf[REVET][int(_h01(x + OX, z + OZ, 13) * 4) % 4]

    # ---------------------------------------------------------------- plants on the soft areas
    def put(x, z, yy, blk, only_air=True):
        if 0 <= x < w and 0 <= z < d and 0 <= yy < H and (not only_air or Gw[x, z, yy] == 0):
            Gw[x, z, yy] = P(blk)
            return True
        return False

    for x, z in zip(xs, zs):
        c = int(cls[x, z])
        wx, wz = x + OX, z + OZ
        r = _h01(wx, wz, 21)
        yy = int(y[x, z]) + 1
        if c == PLANT:
            if r < 0.22:
                put(x, z, yy, AZALEA_F if _h01(wx, wz, 22) < 0.3 else AZALEA)
            elif r < 0.36:
                put(x, z, yy, "fern")
            elif r < 0.55:
                put(x, z, yy, "short_grass")
            elif r < 0.68:
                put(x, z, yy, FLOWERS[int(_h01(wx, wz, 23) * len(FLOWERS)) % len(FLOWERS)])
        elif c == LAWN:
            if r < 0.10:
                put(x, z, yy, "short_grass")
            elif r < 0.12:
                put(x, z, yy, FLOWERS[int(_h01(wx, wz, 23) * len(FLOWERS)) % len(FLOWERS)])

    soft_ok = land & np.isin(cls, (PLANT, LAWN, SAND, REVET))
    n_shrub = 0
    for sx, sz in plan["shrubs"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z] and cls[x, z] == PLANT:
            Gw[x, z, int(y[x, z]) + 1] = P(AZALEA_F if _h01(x + OX, z + OZ, 24) < 0.3 else AZALEA)
            n_shrub += 1
    n_stone = 0
    for sx, sz, _ in plan["stones"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and soft_ok[x, z]:
            Gw[x, z, int(y[x, z]) + 1] = P("andesite" if _h01(x + OX, z + OZ, 25) < 0.6 else "tuff")
            n_stone += 1

    # ---------------------------------------------------------------- furniture
    n = dict(benches=0, tables=0, bins=0, fitness=0, bollards=0, lamps=0, rails=0, booths=0)
    hard = land & np.isin(cls, WALK)
    for b in plan["benches"]:
        cx, cz = b["x"] - OX, b["z"] - OZ
        if not (0 <= cx < w and 0 <= cz < d) or not land[int(cx), int(cz)]:
            continue
        if b["len"] < 1.3:                                  # chairs and tables
            x, z = int(cx), int(cz)
            if put(x, z, int(y[x, z]) + 1, TABLE):
                n["tables"] += 1
            continue
        a = math.radians(b["angle"])
        ux, uz = math.cos(a), math.sin(a)
        # the seat faces the walk: the back of the stair faces away from it
        sgn = 1
        for s_ in (1, -1):
            px, pz = int(cx - s_ * uz * 1.5), int(cz + s_ * ux * 1.5)
            if 0 <= px < w and 0 <= pz < d and hard[px, pz]:
                sgn = s_
                break
        nx_, nz_ = -sgn * uz, sgn * ux                                  # toward the walk
        back = (-1, 0) if abs(nx_) >= abs(nz_) and nx_ > 0 else (1, 0) if abs(nx_) >= abs(nz_) \
            else (0, -1) if nz_ > 0 else (0, 1)
        k = max(1, int(round(b["len"])))
        for i in range(k):
            t = i - (k - 1) / 2
            x, z = int(math.floor(cx + ux * t)), int(math.floor(cz + uz * t))
            if 0 <= x < w and 0 <= z < d and land[x, z]:
                put(x, z, int(y[x, z]) + 1, BENCH.format(f=FACING[back]))
        n["benches"] += 1
    for sx, sz in plan["bins"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z] and put(x, z, int(y[x, z]) + 1, "cauldron"):
            n["bins"] += 1
    for sx, sz, _ in plan["fitness"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z]:
            yy = int(y[x, z]) + 1
            if _h01(x + OX, z + OZ, 31) < 0.35:
                put(x, z, yy, SLAB)
            else:
                put(x, z, yy, BARS.format(e="false", n="false", s="false", w="false"))
                put(x, z, yy + 1, BARS.format(e="false", n="false", s="false", w="false"))
            n["fitness"] += 1
    for sx, sz in plan["bollards"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z]:
            yy = int(y[x, z]) + 1
            if put(x, z, yy, POST):
                put(x, z, yy + 1, LANTERN)
                n["bollards"] += 1
    for sx, sz in plan["lamps"]:
        x, z = int(math.floor(sx - OX)), int(math.floor(sz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z]:
            yy = int(y[x, z]) + 1
            if all(Gw[x, z, yy + k] == 0 for k in range(5)):
                for k in range(4):
                    Gw[x, z, yy + k] = P(POST)
                Gw[x, z, yy + 4] = P(LANTERN)
                n["lamps"] += 1
    for bx, bz in BOOTHS:
        x, z = int(math.floor(bx - OX)), int(math.floor(bz - OZ))
        if 0 <= x < w and 0 <= z < d and land[x, z]:
            yy = int(y[x, z]) + 1
            Gw[x, z, yy:yy + 2] = P("dark_oak_planks")
            Gw[x, z, yy + 2] = P("spruce_slab[type=bottom,waterlogged=false]")
            n["booths"] += 1
    rail = {}
    for line in plan["rails"]:
        g = LineString([loc(*q) for q in line])
        for t in np.arange(0, g.length + 0.01, 0.4):
            q = g.interpolate(t)
            x, z = int(math.floor(q.x)), int(math.floor(q.y))
            if 0 <= x < w and 0 <= z < d and land[x, z]:
                rail[(x, z)] = int(y[x, z]) + 1
    for (x, z), yy in rail.items():
        con = {k: "true" if (x + dx, z + dz) in rail else "false"
               for k, (dx, dz) in (("e", (1, 0)), ("w", (-1, 0)), ("s", (0, 1)), ("n", (0, -1)))}
        if put(x, z, yy, BARS.format(**con)):
            n["rails"] += 1

    # ---------------------------------------------------------------- beach service building (space reservation)
    # one storey, timber, flat roof, on the plan's footprint at the top of the plaza; the door faces the beach
    n_bld = 0
    for name, ext, holes in plan["areas"]:
        if name != "building":
            continue
        g = Polygon([loc(*q) for q in ext])
        c = g.centroid
        if not (SERVICE[0] - OX - 6 < c.x < SERVICE[0] - OX + 6 and SERVICE[1] - OZ - 6 < c.y < SERVICE[1] - OZ + 6):
            continue
        fp = rast([g]) & land
        if not fp.any():
            continue
        gy = int(np.median(y[fp]))
        pb = np.pad(fp, 1)
        door = None
        for x, z in zip(*np.nonzero(fp)):
            out = [(dx, dz) for dx, dz in FACING if not pb[x + 1 + dx, z + 1 + dz]]
            Gw[x, z, gy + 1:] = 0
            Gw[x, z, :gy] = np.where(Gw[x, z, :gy] == 0, stone, Gw[x, z, :gy])
            Gw[x, z, gy] = P("smooth_stone")
            yw[x, z] = gy
            if out:
                for yy in range(gy + 1, gy + 4):
                    glass = yy == gy + 2 and _h01(x + OX, z + OZ, 51) < 0.45
                    Gw[x, z, yy] = P("glass" if glass else "spruce_planks")
                if len(out) == 1:
                    dist = (x + OX - SERVICE[2]) ** 2 + (z + OZ - SERVICE[3]) ** 2
                    if door is None or dist < door[0]:
                        door = (dist, x, z, out[0])
            Gw[x, z, gy + 4] = P("smooth_stone_slab[type=bottom,waterlogged=false]")
        if door:
            _, x, z, o = door
            f = FACING[o]
            Gw[x, z, gy + 1] = P(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
            Gw[x, z, gy + 2] = P(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")
        ctx["footprint"][sl] |= fp
        n_bld += 1

    # ---------------------------------------------------------------- trees of the plan
    n_tree = 0
    for t in plan["trees"]:
        x, z = int(math.floor(t["x"] - OX)), int(math.floor(t["z"] - OZ))
        if not (2 <= x < w - 2 and 2 <= z < d - 2) or not land[x, z]:
            continue
        wx, wz = x + OX, z + OZ
        rng = np.random.default_rng((wx * 100003 + wz * 7 + 35) % (1 << 62))
        if t["kind"] == "conifer":
            kind = "spruce"
        else:
            r = _h01(wx, wz, 41)
            kind = "oak" if r < 0.6 else "birch" if r < 0.92 else "cherry"
        hgt = float(np.clip(4.5 + 1.1 * t["d"] + 2 * _h01(wx, wz, 42), 7, 12))
        yy = int(y[x, z]) + 1
        Gw[x, z, yy:yy + 2] = 0                            # a shrub or a plant on the tree's spot
        ctx["place_tree"](G, x + x0, z + z0, yy, kind, hgt, rng)
        n_tree += 1

    ctx["tree_skip"][sl] |= ndimage.binary_dilation(mine, iterations=1)
    steps = 0
    for ax in (0, 1):
        a = np.diff(np.where(land, y, -100), axis=ax)
        both = (land[1:, :] & land[:-1, :]) if ax == 0 else (land[:, 1:] & land[:, :-1])
        steps += int(((np.abs(a) > 1) & both).sum())
    edge_steps = 0
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        o = np.roll(np.roll(outside, dx, 0), dz, 1)
        yo = np.roll(np.roll(yw, dx, 0), dz, 1)
        edge_steps += int((land & o & (np.abs(y - yo) > 1)).sum())
    names = {v: k for k, v in CLS.items()}
    names[REVET] = "revetment"
    return {"name": NAME, "classes": {names[c]: int((cls == c).sum()) for c in range(1, 13) if (cls == c).any()},
            "edge_steps_over_1": edge_steps, "land_cells": int(land.sum()), "water_cells": int(water.sum()),
            "dug": n_dug, "filled": n_fill, "trees": n_tree, "shrubs": n_shrub, "stones": n_stone,
            "service_building": n_bld, "inner_steps_over_1": steps,
            "y_range": [int(y[land].min()), int(y[land].max())], **n}
