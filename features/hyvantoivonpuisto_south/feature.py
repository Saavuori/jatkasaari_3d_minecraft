"""Hyväntoivonpuisto, south part (park register parcel 9622, Länsisatamankatu - Melkinlaituri) as the city plans it.

Source: park plan "Hyväntoivonpuisto välillä Länsisatamankatu - Melkinlaituri, puistosuunnitelma" VIO 5806/1
(1:500, City of Helsinki), data/raw/future/hyvantoivonpuisto_south/puistosuunnitelma.pdf. trace_plan.py turned it
into plan.json: a 1 m class grid of the plan's surfaces (lawns, beds, paths, paving, safety surfaces, wetland, art)
and its tree crowns. The objects the raster cannot give (stage, planters, seat terraces, seating platforms, play
equipment, fitness bars, the north part's lamps and benches) are read off the drawing by hand below (world x, z).
See research.md.

Runs after the register park (hyvantoivonpuisto, pre_trees order 10), which leaves this parcel almost empty: OSM
paths, three register areas and the register's lamps, benches and bins (which match the plan's symbols, and stay).
This feature repaints the ground of the parcel, plants it and adds the plan's objects. Levels are the terrain
feature's (hyvantoivonpuisto_terrain: the plan's spot heights on the 2021 elevation model); nothing is dug or
raised except the wetland pools (one block of water) and the objects.

Built only when the whole parcel (and a margin for tree crowns) fits the tile grid; random choices are hashed from
the world cell. Register and feature buildings (label) and bridge decks (deck) are never touched.
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy import ndimage
from shapely.geometry import Point, Polygon, LineString, shape
import shapely

import config as C
from config import RAW, to_mc

HERE = Path(__file__).resolve().parent
NAME = "Hyväntoivonpuisto south part (park plan VIO 5806/1)"
PARCEL = 9622
PAD = 8

GRASS = "grass_block[snowy=false]"
AZALEA = "azalea_leaves[distance=1,persistent=true,waterlogged=false]"
AZALEA_F = "flowering_azalea_leaves[distance=1,persistent=true,waterlogged=false]"
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
BENCH = "spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
SLAB_STONE = "smooth_stone_slab[type=bottom,waterlogged=false]"
SLAB_TOP = "spruce_slab[type=top,waterlogged=false]"
SCAFF = "scaffolding[bottom=false,distance=0,waterlogged=false]"
BARS = "iron_bars[east={e},north=false,south=false,waterlogged=false,west={w}]"
FENCE = "dark_oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
ROOF = "dark_oak_slab[type=bottom,waterlogged=false]"
WATER = "water[level=0]"
FLOWERS = ["allium", "cornflower", "oxeye_daisy", "azure_bluet", "pink_tulip", "poppy", "dandelion"]

# surface class -> top block (or a list: mixed, chosen per cell)
SURF = {
    "L": GRASS, "S": GRASS, "P": GRASS, "H": GRASS, "M": GRASS, "V": "moss_block",
    "C": "brown_terracotta",                             # Sirotepinta, ruskea: brown chip-sealed asphalt (as park.py)
    "K": "light_gray_concrete_powder",                   # Kivituhka, harmaa
    "N": ["andesite", "stone", "tuff", "andesite", "polished_granite", "cobblestone"],   # Luonnonkiveys, sekavärinen
    "X": "polished_blackstone",                          # Noppakivi, musta
    "B": "light_blue_concrete",                          # the blue cycle route (as in the north part)
    "W": "black_concrete",                               # Betoninen tukimuuri, musta
    "T": "brown_concrete",                               # Turvakate, ruskea
    "D": "sand",                                         # Leikkihiekka
    "U": "light_blue_concrete",                          # blue safety surface of the water-play channel
    "E": "moss_block",                                   # wetland: water is added on top
    "A": GRASS,                                          # art pieces stand on the lawn
}

# ---------------------------------------------------------------- objects read off the drawing (world x, z)
# Esiintymislava (stage, +4.45, 0.2 m over the plaza) at the south plaza by Melkinlaituri
STAGE = [(766.5, 1405.5), (775.0, 1404.5), (779.5, 1411.0), (773.0, 1417.0), (767.5, 1413.0)]
# Istutusallas ja luonnonkivitaso: raised planters with a black stone rim, and their stone tops
PLANTERS = [[(750.5, 1405.0), (756.0, 1406.0), (757.0, 1412.5), (752.0, 1413.5), (750.0, 1410.0)],
            [(761.0, 1411.5), (767.0, 1412.0), (768.0, 1418.0), (762.0, 1420.0), (760.5, 1415.0)],
            [(761.5, 1418.5), (768.0, 1419.0), (768.0, 1425.0), (763.0, 1426.0), (761.0, 1422.0)]]
STONE_TOPS = [[(755.5, 1405.0), (760.0, 1405.0), (760.5, 1409.0), (757.5, 1410.0)],
              [(767.5, 1412.0), (771.0, 1413.0), (770.5, 1417.0), (767.5, 1417.5)]]
# Luonnonkiviset istuintasot: three natural-stone seat terraces on the south slope, and the 0.45 m stone wall
# at the plaza edge (Luonnonkivinen istuskeluportaikko / muuri)
TERRACES = [[(765.0, 1387.0), (769.5, 1389.0), (786.0, 1389.0), (795.0, 1379.5)],
            [(761.0, 1388.5), (766.5, 1392.0), (791.5, 1392.0), (804.0, 1380.0)],
            [(757.0, 1389.5), (764.5, 1395.0), (793.0, 1395.0), (806.0, 1382.0)]]
PLAZA_WALL = [(742.0, 1391.0), (762.5, 1398.0), (794.5, 1398.0), (808.0, 1384.0)]
SEAT_STONES = [(780.5, 1405.0), (783.5, 1405.5), (781.5, 1408.5)]          # Istuinkivet
# Betoniset istuskelutasot (black concrete seating platforms, triangles): centre, side (m), by Länsisatamankatu
TRIANGLES = [(786.0, 1043.0, 4.0), (785.0, 1048.0, 2.0), (791.0, 1047.0, 2.0), (796.0, 1049.5, 4.0),
             (792.0, 1071.5, 4.0), (796.5, 1074.5, 2.0), (800.5, 1071.5, 3.0)]
# play equipment (centre, size x, size z, height): the west playground (TH), the sand play (LH), the water play
PLAY = [(644.5, 1150.0, 5, 3, 3), (655.0, 1147.5, 2, 2, 2), (650.0, 1157.5, 3, 2, 2),
        (680.0, 1180.5, 3, 2, 2), (624.0, 1157.0, 2, 2, 2)]
# Leikki monitoimiteline: a long multi-activity frame on a stadium-shaped loop (centre, half length, half width,
# rotation degrees)
LOOP = (717.5, 1167.0, 11.5, 3.5, -8.0)
# Puinen taso (timber deck) at the water play
DECK = [(650.0, 1176.0), (656.5, 1175.0), (658.0, 1184.0), (651.5, 1185.0)]
# Betonilankut: concrete footbridges over the water-play channel (from, to)
PLANKS = [((628.5, 1150.0), (632.0, 1150.5)), ((636.0, 1166.5), (639.5, 1169.5)), ((651.0, 1171.0), (656.0, 1174.5))]
# Ruokailuterassi ja katos: dining terrace with a canopy and tables
CANOPY = (688.0, 1157.0, 6, 4)
TABLES = [(686.0, 1162.0), (691.0, 1164.0), (694.0, 1159.0), (689.0, 1153.0)]
# Kuntoilu: fitness bars
FITNESS = [(721.0, 1135.0), (752.5, 1163.5), (708.5, 1159.0)]
# pole lamps and benches of the north part (the register has them only south of z 1175), approximate
LAMPS = [(780.5, 1039.0), (753.0, 1058.0), (776.0, 1063.5), (738.0, 1079.5), (776.0, 1089.0), (739.5, 1101.0),
         (766.0, 1105.5), (725.0, 1102.5), (738.5, 1131.0), (778.5, 1140.0), (723.0, 1143.5), (751.0, 1159.0),
         (728.5, 1160.5), (702.0, 1176.0), (718.5, 1181.5), (635.5, 1152.0), (662.5, 1150.0), (637.0, 1176.0),
         (670.0, 1175.0), (698.5, 1183.5)]
BENCHES = [(735.0, 1101.0, 0), (738.5, 1101.5, 0), (786.5, 1101.0, 0), (790.0, 1101.5, 0), (727.0, 1145.0, 0),
           (754.0, 1171.5, 0), (757.5, 1171.0, 0), (714.0, 1178.0, 0), (718.0, 1178.0, 0)]
VILJELY = (743.0, 1117.0, 770.0, 1166.0)          # allotment and lounging area: its green strips are beds

_PLAN = None


def _plan():
    global _PLAN
    if _PLAN is None:
        _PLAN = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    return _PLAN


def _parcel():
    feats = json.load(open(RAW / "park" / "YLRE_Viheralue_alue.json", encoding="utf-8"))["features"]
    g = next(shape(f["geometry"]) for f in feats if f["properties"].get("puistonumero") == PARCEL)
    import config
    return shapely.transform(g, lambda c: np.column_stack((c[:, 0] - config.WORLD_E0, config.WORLD_N0 - c[:, 1])))


def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell (the same in every tile)."""
    v = (int(wx) * 73856093) ^ (int(wz) * 19349663) ^ (int(salt) * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def _line_cells(pts, step=0.3):
    g = LineString(pts)
    out = []
    for t in np.arange(0, g.length + 1e-6, step):
        q = g.interpolate(t)
        c = (int(math.floor(q.x)), int(math.floor(q.y)))
        if not out or out[-1] != c:
            out.append(c)
    return list(dict.fromkeys(out))


def _poly_cells(pts):
    p = Polygon(pts)
    x0, z0, x1, z1 = p.bounds
    return [(x, z) for x in range(int(math.floor(x0)), int(math.ceil(x1)))
            for z in range(int(math.floor(z0)), int(math.ceil(z1))) if p.contains(Point(x + 0.5, z + 0.5))]


def build(ctx):
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    W, D, H = G.shape
    parcel = _parcel()
    bx0, bz0, bx1, bz1 = parcel.bounds
    x0, z0 = int(math.floor(bx0)) - PAD - C.GX0, int(math.floor(bz0)) - PAD - C.GZ0
    x1, z1 = int(math.ceil(bx1)) + PAD - C.GX0, int(math.ceil(bz1)) + PAD - C.GZ0
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return {"name": NAME, "notes": ["park not whole in this grid"], "blocks": 0}
    OX, OZ = x0 + C.GX0, z0 + C.GZ0
    w, d = x1 - x0, z1 - z0
    sl = (slice(x0, x1), slice(z0, z1))
    Gw, yw = G[sl], ytop[sl]
    label = ctx["label"][sl]
    deck = ctx["deck"][sl] if ctx.get("deck") is not None else np.zeros((w, d), bool)
    loc = shapely.transform(parcel, lambda c: c - np.array([OX, OZ]))
    park = ctx["rasterize"]([loc], w, d)
    mine = park & (label == 0) & ~deck

    # ---------------------------------------------------------------- classes from the plan grid
    plan = _plan()
    px0, pz0, px1, pz1 = plan["box"]
    grid = np.array([list(r) for r in plan["grid"]])          # [x - px0, z - pz0]
    cls = np.full((w, d), ".", "<U1")
    ax0, az0 = max(OX, px0), max(OZ, pz0)
    ax1, az1 = min(OX + w, px1), min(OZ + d, pz1)
    cls[ax0 - OX:ax1 - OX, az0 - OZ:az1 - OZ] = grid[ax0 - px0:ax1 - px0, az0 - pz0:az1 - pz0]
    # unclassified cells inside the parcel (labels, contour lines, symbols, the street edge) take the nearest class
    known = (cls != ".") & park
    if known.any():
        _, (ix, iz) = ndimage.distance_transform_edt(~known, return_indices=True)
        cls = np.where(park & ~known, cls[ix, iz], cls)
    cls[~mine] = "."

    def wxz(x, z):
        return x + OX, z + OZ

    def put(x, z, yy, blk, only_air=True):
        if 0 <= x < w and 0 <= z < d and 0 <= yy < H and (not only_air or Gw[x, z, yy] == 0):
            Gw[x, z, yy] = P(blk)
            return 1
        return 0

    def cell(wx_, wz_):
        """World cell -> window cell if it is ours, else None."""
        x, z = int(math.floor(wx_)) - OX, int(math.floor(wz_)) - OZ
        return (x, z) if 0 <= x < w and 0 <= z < d and mine[x, z] else None

    plants = {P(s) for s in ["short_grass", "fern", AZALEA, AZALEA_F] + FLOWERS}
    counts = {}

    # ---------------------------------------------------------------- ground and planting
    xs, zs = np.nonzero(mine)
    vx0, vz0, vx1, vz1 = VILJELY
    for x, z in zip(xs, zs):
        c = cls[x, z]
        wx_, wz_ = wxz(x, z)
        y = int(yw[x, z])
        if Gw[x, z, y + 1] in plants:                       # plants from the register park or the plain map
            Gw[x, z, y + 1] = 0
        s = SURF.get(c, GRASS)
        if isinstance(s, list):
            s = s[int(_h01(wx_, wz_, 3) * len(s)) % len(s)]
        viljely = c == "S" and vx0 <= wx_ < vx1 and vz0 <= wz_ < vz1
        if viljely:
            s = "coarse_dirt"
        Gw[x, z, y] = P(s)
        counts[c] = counts.get(c, 0) + 1
        r = _h01(wx_, wz_, 7)
        r2 = _h01(wx_, wz_, 8)
        if viljely:
            if r < 0.5:
                put(x, z, y + 1, "fern" if r < 0.3 else FLOWERS[int(r2 * 7) % 7])
        elif c == "S":                                      # Pensas: shrub beds
            put(x, z, y + 1, AZALEA_F if r < 0.2 else AZALEA)
            if r2 < 0.3:
                put(x, z, y + 2, AZALEA)
        elif c == "P":                                      # Perenna / maanpeitekasvi
            if r < 0.75:
                put(x, z, y + 1, "fern" if r < 0.3 else FLOWERS[int(r2 * 7) % 7])
        elif c == "H":                                      # Koristeheinä
            if r < 0.8:
                put(x, z, y + 1, "short_grass" if r < 0.55 else "fern")
        elif c == "M":                                      # Niittynurmi ja matalat sipulikasvit
            if r < 0.45:
                put(x, z, y + 1, "short_grass" if r < 0.25 else FLOWERS[int(r2 * 7) % 7])
        elif c == "V":                                      # Siirretty varvikko: low heath on moss
            if r < 0.25:
                put(x, z, y + 1, "fern" if r < 0.15 else "allium")
            elif r < 0.33:
                put(x, z, y + 1, AZALEA)
        elif c == "L":
            if r < 0.04:
                put(x, z, y + 1, "short_grass")
        elif c == "E":                                      # Kosteikko / hulevedet: shallow pools with reeds
            Gw[x, z, y] = P(WATER)
            Gw[x, z, y - 1] = P("moss_block")
        elif c == "A":                                      # Taideteos: blue glass pieces in the lawn
            put(x, z, y + 1, "light_blue_stained_glass")
            if r < 0.3:
                put(x, z, y + 2, "light_blue_stained_glass")
    # the black retaining wall by Länsisatamankatu: up to the higher ground next to it
    wall = cls == "W"
    if wall.any():
        lab, n = ndimage.label(wall)
        for i in range(1, n + 1):
            m = lab == i
            ring = ndimage.binary_dilation(m, iterations=2) & ~m & (label == 0) & ~deck & (cls != "W")
            top = int(yw[ring].max()) if ring.any() else int(yw[m].max()) + 1
            for x, z in zip(*np.nonzero(m)):
                wx_, wz_ = wxz(x, z)
                b = "black_concrete" if (wx_ // 2 + wz_ // 2) % 3 else "polished_blackstone"
                for yy in range(int(yw[x, z]), max(top, int(yw[x, z]) + 1) + 1):
                    Gw[x, z, yy] = P(b)
                yw[x, z] = max(top, int(yw[x, z]) + 1)
        counts["wall_top"] = int(top)

    n_obj = 0

    def ground(c):
        return int(yw[c[0], c[1]])

    # ---------------------------------------------------------------- stage, planters, terraces, stones
    for wx_, wz_ in _poly_cells(STAGE):
        c = cell(wx_, wz_)
        if c:
            Gw[c[0], c[1], ground(c)] = P("polished_andesite")
            n_obj += put(c[0], c[1], ground(c) + 1, SLAB_STONE)
    for pts in PLANTERS:
        inner = _poly_cells(pts)
        for wx_, wz_ in inner:
            c = cell(wx_, wz_)
            if c:
                Gw[c[0], c[1], ground(c)] = P(GRASS)
                if _h01(wx_, wz_, 11) < 0.35 and Gw[c[0], c[1], ground(c) + 1] == 0:
                    n_obj += put(c[0], c[1], ground(c) + 1, "fern")
        for wx_, wz_ in _line_cells(pts + [pts[0]]):
            c = cell(wx_, wz_)
            if c:
                Gw[c[0], c[1], ground(c) + 1] = P("polished_blackstone")
                n_obj += 1
    for pts in STONE_TOPS:
        for wx_, wz_ in _poly_cells(pts):
            c = cell(wx_, wz_)
            if c:
                n_obj += put(c[0], c[1], ground(c) + 1, SLAB_STONE)
    for k, pts in enumerate(TERRACES + [PLAZA_WALL]):
        for wx_, wz_ in _line_cells(pts):
            c = cell(wx_, wz_)
            if c:
                b = ["stone_bricks", "andesite", "polished_andesite", "tuff"][int(_h01(wx_, wz_, 12 + k) * 4) % 4]
                n_obj += put(c[0], c[1], ground(c) + 1, b)
    for wx_, wz_ in SEAT_STONES:
        c = cell(wx_, wz_)
        if c:
            n_obj += put(c[0], c[1], ground(c) + 1, "andesite")
    for cx, cz, side in TRIANGLES:                     # downward-pointing triangles, as drawn
        hgt = side * math.sqrt(3) / 2
        tri = [(cx - side / 2, cz - hgt / 3), (cx + side / 2, cz - hgt / 3), (cx, cz + 2 * hgt / 3)]
        for wx_, wz_ in _poly_cells(tri) or [(int(cx), int(cz))]:
            c = cell(wx_, wz_)
            if c:
                n_obj += put(c[0], c[1], ground(c) + 1, "black_concrete")

    # ---------------------------------------------------------------- play
    for cx, cz, sx, sz, hh in PLAY:
        for i in range(sx):
            for j in range(sz):
                c = cell(cx - sx / 2 + i + 0.5, cz - sz / 2 + j + 0.5)
                if not c:
                    continue
                for dy in range(hh):
                    if dy == hh - 1 or (i in (0, sx - 1) and j in (0, sz - 1)):
                        n_obj += put(c[0], c[1], ground(c) + 1 + dy, SCAFF)
    lx, lz, a, b, rot = LOOP
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    loop = []
    for t in np.linspace(0, 2 * math.pi, 240):
        u = (a - b) * math.copysign(1, math.cos(t)) + b * math.cos(t)
        v = b * math.sin(t)
        loop.append((lx + u * ca - v * sa, lz + u * sa + v * ca))
    for k, (wx_, wz_) in enumerate(_line_cells(loop)):
        c = cell(wx_, wz_)
        if c:
            n_obj += put(c[0], c[1], ground(c) + 1, SCAFF)
            if k % 5 == 0:
                n_obj += put(c[0], c[1], ground(c) + 2, SCAFF)
    for wx_, wz_ in _poly_cells(DECK):
        c = cell(wx_, wz_)
        if c:
            Gw[c[0], c[1], ground(c)] = P("spruce_planks")
            n_obj += 1
    for a_, b_ in PLANKS:
        for wx_, wz_ in _line_cells([a_, b_]):
            c = cell(wx_, wz_)
            if c:
                n_obj += put(c[0], c[1], ground(c) + 1, SLAB_STONE)
    # dining terrace: canopy on four posts, tables
    cx, cz, sx, sz = CANOPY
    for i in range(sx):
        for j in range(sz):
            c = cell(cx - sx / 2 + i + 0.5, cz - sz / 2 + j + 0.5)
            if not c:
                continue
            g = ground(c)
            if i in (0, sx - 1) and j in (0, sz - 1):
                for dy in range(1, 4):
                    n_obj += put(c[0], c[1], g + dy, FENCE)
            n_obj += put(c[0], c[1], g + 4, ROOF)
    for wx_, wz_ in TABLES:
        c = cell(wx_, wz_)
        if c:
            n_obj += put(c[0], c[1], ground(c) + 1, SLAB_TOP)
    for wx_, wz_ in FITNESS:
        cs = [cell(wx_ - 1, wz_), cell(wx_ + 1, wz_), cell(wx_, wz_)]
        if all(cs):
            g = max(ground(q) for q in cs)
            for dy in range(1, 3):
                n_obj += put(cs[0][0], cs[0][1], g + dy, BARS.format(e="true", w="false"))
                n_obj += put(cs[1][0], cs[1][1], g + dy, BARS.format(e="false", w="true"))
            n_obj += put(cs[2][0], cs[2][1], g + 2, BARS.format(e="true", w="true"))

    # ---------------------------------------------------------------- lamps and benches of the north part
    for wx_, wz_ in LAMPS:
        c = cell(wx_, wz_)
        if c and Gw[c[0], c[1], ground(c) + 1] == 0:
            for dy in range(1, 5):
                n_obj += put(c[0], c[1], ground(c) + dy, POST)
            n_obj += put(c[0], c[1], ground(c) + 5, LANTERN)
    for wx_, wz_, facing in BENCHES:
        c = cell(wx_, wz_)
        if c:
            n_obj += put(c[0], c[1], ground(c) + 1, BENCH.format(f=["south", "north", "east", "west"][facing]))

    # ---------------------------------------------------------------- trees of the plan
    n_tree = 0
    taken = set()
    for t in plan["trees"]:
        c = cell(t["x"], t["z"])
        if not c or cls[c] in ("B", "W", "E", "A") or c in taken:
            continue
        wx_, wz_ = wxz(*c)
        rng = np.random.default_rng((wx_ * 100003 + wz_ * 7 + 56) % (1 << 62))
        if t["kind"] == "conifer":
            kind, hgt = "spruce", 7.0 + 1.2 * t["r"] + rng.uniform(-1, 1)
        else:
            kind = "birch" if _h01(wx_, wz_, 21) < 0.3 else "oak"
            hgt = 5.5 + 1.3 * t["r"] + rng.uniform(-1, 1)
        yy = ground(c) + 1
        if Gw[c[0], c[1], yy] not in (0,) and Gw[c[0], c[1], yy] not in plants:
            continue                                        # a bench, lamp or object stands here
        Gw[c[0], c[1], yy:yy + 2] = 0
        ctx["place_tree"](G, c[0] + x0, c[1] + z0, yy, kind, hgt, rng)
        taken.add(c)
        n_tree += 1

    ctx["tree_skip"][sl] |= park
    counts.pop(".", None)
    return {"name": NAME, "cells": int(mine.sum()), "classes": counts, "objects": n_obj, "trees": n_tree}
