"""Saukonnokanallas small-boat basin, dog park and quays (public-areas plan VIO6485/1, Ramboll 28.10.2025).

Feature saukonnokanallas, phase pre_trees (after future_jatkasaari). Sources and measurements: research.md.
Geometry: plan_data.json, traced from the plan's CAD layers by extract_plan.py (world x = E - 25494400,
z = 6672500 - N). Inside the plan boundary this replaces future_jatkasaari's plain basin and paving.

How it stays the same in every tile: the whole model is computed on a fixed world window (WIN) from the plan
geometry, fixed heights and world-cell hashes, on a copy of the grid's window, and only then copied into the grid.
- The grid holds the whole window (tile 0,2): everything is written.
- The plan's south tip (z 1536..1541) lies in the next tile core (0,3), whose grid starts at z 1344 and so misses
  the window's north rows (z 1330..1344). That tile computes the same model and writes only rows z >= PART_Z,
  which depend on nothing near the missing rows (every neighbourhood used here is under 20 m).
"""
import json
from pathlib import Path

import numpy as np
import shapely
import shapely.affinity
from scipy import ndimage
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

import config as C

HERE = Path(__file__).resolve().parent
AIR = 0
WIN = (200, 1330, 392, 1550)        # world x0, z0, x1, z1 of the model window (the plan boundary + margin)
PART_Z = 1528                        # a grid without the whole window writes only rows z >= PART_Z
PART_MARGIN = 40                     # ... and only if it holds the window from PART_Z - PART_MARGIN on
Y_LO = 40                            # columns are rebuilt from this y up
SEA_TOP = 62                         # top water block (N2000 +0)
BED = 58                             # basin bottom block (HS -3.40 -> 62 - 3.4 = 58.6)
Y_TOP = 140                          # cleared up to here inside the plan

# ------------------------------------------------------------------ block states (all already in out/palette.json)
GRASS = "grass_block[snowy=false]"
BARS = "iron_bars[east={e},north={n},south={s},waterlogged=false,west={w}]"
STAIRS = "stone_brick_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"   # east / west only in palette
HALF_STEP = "stone_brick_slab[type=bottom,waterlogged=false]"                            # used for north / south
SEAT = "spruce_slab[type=bottom,waterlogged=false]"
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
LEAF_BED = "azalea_leaves[distance=1,persistent=true,waterlogged=false]"
DOOR = "oak_door[facing={f},half={h},hinge=left,open=false,powered=false]"
BARREL = "barrel[facing=up,open=false]"
FLOWERS = ["allium", "cornflower", "oxeye_daisy", "azure_bluet", "dandelion", "poppy"]
RIPRAP = ["cobblestone", "andesite", "stone", "tuff", "cobblestone", "andesite"]
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}

# surface classes (ids in the class raster)
CLS = ["none", "water", "riprap", "slab", "grass_setts", "setts", "timber", "dog_gravel", "stone_dust", "lawn",
       "meadow", "shrubs", "swim_steps", "building", "stone_slabs", "pier", "field_stone", "tall_shrubs", "steps"]
K = {n: i for i, n in enumerate(CLS)}
SURFACE = {"riprap": None, "slab": "smooth_stone", "grass_setts": None, "setts": "andesite", "timber": "spruce_planks",
           "dog_gravel": "sand", "stone_dust": "light_gray_concrete_powder", "lawn": GRASS, "meadow": GRASS,
           "shrubs": GRASS, "swim_steps": "smooth_stone", "building": "smooth_stone", "stone_slabs": "polished_andesite",
           "field_stone": "cobblestone", "tall_shrubs": GRASS, "steps": "stone_bricks"}
PLANTING = {K["lawn"], K["meadow"], K["shrubs"], K["tall_shrubs"]}
PAVED = {K["slab"], K["grass_setts"], K["setts"], K["stone_dust"], K["stone_slabs"], K["field_stone"]}

# Spot heights read from the plan (m N2000; world x, z of the label). The basin bottom is HS -3.40.
SPOTS = [
    (217.2, 1444.3, 3.2), (221.5, 1446.0, 2.4), (222.4, 1458.1, 2.2), (226.6, 1469.0, 2.4), (231.4, 1480.5, 2.2),
    (248.8, 1480.8, 3.2), (238.2, 1497.3, 3.2), (256.6, 1492.6, 3.3), (267.2, 1485.8, 1.2), (241.1, 1511.7, 3.0),
    (239.4, 1515.7, 3.2), (266.1, 1498.5, 3.3), (254.9, 1516.2, 3.8), (251.6, 1530.1, 3.2), (226.7, 1509.7, 3.2),
    (309.2, 1461.7, 1.2), (316.4, 1462.7, 2.3), (346.7, 1445.2, 2.3), (355.8, 1435.6, 1.2), (358.1, 1442.5, 2.3),
    (276.4, 1348.5, 4.0), (306.8, 1342.5, 4.2), (279.6, 1358.5, 3.7), (279.6, 1364.7, 2.6), (294.8, 1356.4, 3.8),
    (310.3, 1347.0, 4.1), (312.4, 1354.1, 3.6), (288.2, 1371.4, 1.5),
]
# future_jatkasaari's plain basin (its BASIN_W); its cells outside the plan boundary are given back to the street
FUT_BASIN_W = [(238.75, 1438.75), (352.5, 1386.25), (380.0, 1446.25), (265.0, 1495.0)]
# the strip east of the plan's east quay (boundary edge (328.9, 1351.1)-(381.1, 1442.6)), 9 m wide; it starts
# south of the canal mouth at z 1345
EAST_STRIP = [(327.0, 1345.0), (383.0, 1446.0), (391.0, 1441.5), (336.0, 1345.0)]
TAPER = 6.0                          # m over which an edge height correction fades out inwards

_DATA = None


def _data():
    global _DATA
    if _DATA is None:
        _DATA = json.loads((HERE / "plan_data.json").read_text(encoding="utf-8"))
    return _DATA


def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell."""
    v = (int(wx) * 73856093) ^ (int(wz) * 19349663) ^ (int(salt) * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def _poly(rings):
    """Even-odd union of a drawing's rings (holes come out as holes)."""
    g = None
    for r in rings:
        if len(r) < 3:
            continue
        p = shapely.make_valid(Polygon(r)).buffer(0)
        if p.is_empty:
            continue
        g = p if g is None else g.symmetric_difference(p)
    return g


class Model:
    """The plan on the world window: class raster, heights, and the blocks (built on a copy of the grid window)."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.P = ctx["P"]
        x0, z0, x1, z1 = WIN
        self.nx, self.nz = x1 - x0, z1 - z0
        wx, wz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
        self.wx, self.wz = wx, wz
        self.cx, self.cz = wx + 0.5, wz + 0.5

    # -------------------------------------------------------------- rasters
    def rast(self, geoms):
        x0, z0 = WIN[:2]
        gs = [shapely.affinity.translate(g, -x0, -z0) for g in geoms if g is not None and not g.is_empty]
        return self.ctx["rasterize"](gs, self.nx, self.nz) if gs else np.zeros((self.nx, self.nz), bool)

    def lines_mask(self, polylines, width):
        geoms = [LineString(pl).buffer(width / 2, cap_style=2) for pl in polylines if len(pl) >= 2]
        return self.rast([unary_union(geoms)]) if geoms else np.zeros((self.nx, self.nz), bool)

    def classes(self):
        d = _data()
        self.inb = self.rast([Polygon(d["boundary"]).buffer(0)])
        cls = np.zeros((self.nx, self.nz), np.uint8)
        piers = []
        for f in d["fills"]:
            g = _poly(f["rings"])
            if g is None or g.is_empty:
                continue
            if f["cls"] == "pier":
                piers.append(g)                 # drawn before the water fill in the PDF: put on top below
                continue
            cls[self.rast([g])] = K[f["cls"]]
        # steps (A06_portaat): each flight is the hull of its tread lines
        steps = [LineString(pl) for pl in d["lines"]["steps"] if len(pl) >= 2]
        groups = []
        for s in steps:
            for gr in groups:
                if any(s.distance(o) < 1.5 for o in gr):
                    gr.append(s)
                    break
            else:
                groups.append([s])
        self.flights = [unary_union(gr).convex_hull.buffer(0.3) for gr in groups if len(gr) >= 3]
        cls[self.rast(self.flights) & (cls != K["water"])] = K["steps"]
        # cells inside the boundary that no fill covers (hairlines between fills): nearest class
        hole = cls == 0
        if hole.any():
            _, (ix, iz) = ndimage.distance_transform_edt(hole, return_indices=True)
            cls = cls[ix, iz]
        cls[self.rast(piers) & self.inb] = K["pier"]     # three pontoon piers and their gangways
        self.cls = cls
        self.water = (cls == K["water"]) | (cls == K["pier"])
        self.pier = cls == K["pier"]
        self.land = self.inb & ~self.water

    # -------------------------------------------------------------- heights
    def heights(self, yt, sea):
        cls, land = self.cls, self.land
        y = np.zeros((self.nx, self.nz), np.int32)
        L1 = max((LineString(p) for p in _data()["lines"]["wall"]), key=lambda g: g.length)   # quay edge (BM)
        (ax, az), (bx, bz) = L1.coords[0], L1.coords[-1]
        if ax > bx:
            ax, az, bx, bz = bx, bz, ax, az
        u = np.array([bx - ax, bz - az]) / np.hypot(bx - ax, bz - az)
        n = np.array([-u[1], u[0]])
        if n[1] < 0:
            n = -n                                                      # n points south, away from the basin
        self.t = (self.cx - ax) * u[0] + (self.cz - az) * u[1]          # along the south quay, 0 at the west end
        self.s = (self.cx - ax) * n[0] + (self.cz - az) * n[1]          # across it, 0 on the quay edge, + south
        ne = (self.cx >= 266) & (self.cz < 1384)
        ntip = (self.cx < 242) & (self.cz < 1412)
        south = (self.t >= 30) & (self.s >= 3.4) & ~ne
        self.ne, self.ntip, self.south = ne, ntip, south
        dw = ndimage.distance_transform_edt(~self.water)                # distance to water (open + basin)
        self.dw = dw

        def is_(name):
            return land & (cls == K[name])
        plant = land & np.isin(cls, list(PLANTING))
        # defaults by class and zone
        y[land] = 65
        y[is_("dog_gravel")] = 64
        y[is_("timber") & ne] = 66
        y[is_("building") & ne] = 66
        y[plant & south] = 64
        y[plant & south & (self.cx > 352)] = 65                         # SE mound with sun loungers
        y[is_("grass_setts")] = 64
        lower = land & (self.t >= 9.5) & (self.s > -1) & (self.s < 3.4) & ~ne & np.isin(cls, list(PAVED))
        y[lower] = 63                                                   # lower quay walk +1.2
        y[land & south & np.isin(cls, list(PAVED))] = 64                # parking +2.25 and SE square +2.3
        sw = is_("swim_steps")
        y[sw] = 64
        y[sw & (dw < 2.6)] = 63                                         # +1.1 / +0.7 steps; landing +1.5
        y[plant & ne] = np.where(ndimage.distance_transform_edt(~sw)[plant & ne] < 5, 65, 66)
        # paved components that carry spot heights: inverse-distance mean of their spots (ramps come out of it)
        lab, nlab = ndimage.label(land & np.isin(cls, list(PAVED) + [K["swim_steps"]]) & ~lower & ~south)
        spots = {}
        for sx, sz, h in SPOTS:
            i, k = int(sx) - WIN[0], int(sz) - WIN[1]
            if 0 <= i < self.nx and 0 <= k < self.nz and lab[i, k]:
                spots.setdefault(lab[i, k], []).append((sx, sz, h))
        for c, sp in spots.items():
            m = lab == c
            if cls[m][0] == K["swim_steps"]:
                continue
            P = np.array(sp)
            d2 = (self.cx[m][:, None] - P[:, 0]) ** 2 + (self.cz[m][:, None] - P[:, 1]) ** 2 + 1.0
            w = 1 / d2 ** 1.5
            h = (w * P[:, 2]).sum(1) / w.sum(1)
            y[m] = 62 + np.floor(h + 0.5).astype(np.int32)
        # the planted mound by the dog-park square (+3.8)
        mound = lab_at(ndimage.label(plant & ~ne & ~south)[0], 254.9, 1516.2)
        if mound is not None:
            y[mound] = 66
        # steps: between their high and low sides
        st = is_("steps")
        if st.any():
            near = ndimage.binary_dilation(st, iterations=2) & land & ~st
            lab_s, ns = ndimage.label(st)
            for i in range(1, ns + 1):
                m = lab_s == i
                ring = ndimage.binary_dilation(m, iterations=2) & near
                if not ring.any():
                    y[m] = 64
                    continue
                hi, lo = int(y[ring].max()), int(y[ring].min())
                dhi = ndimage.distance_transform_edt(~(ring & (y == hi)))
                dlo = ndimage.distance_transform_edt(~(ring & (y == lo)))
                y[m] = (lo + (hi - lo) * dlo[m] / np.maximum(dlo[m] + dhi[m], 1e-6) + 0.5).astype(np.int32)
        # edges: where a walkable or planted cell meets outside ground 2+ blocks away, bring it to within 1
        # and fade the correction out over TAPER m (the plan's levels and the 2026 street model differ by
        # up to 2 m at Panamankatu and by the dog-park square)
        out_land = outside_ground(self, yt, sea)
        oy = np.where(out_land, yt, -1)
        onb = np.full(oy.shape, -1)
        for a, b in NB4:
            onb = np.maximum(onb, shift(oy, a, b, -1))
        adj = land & (onb >= 0) & ~np.isin(cls, [K["riprap"], K["steps"], K["building"]])
        delta = np.where(adj, np.clip(y, onb - 1, onb + 1) - y, 0)
        src = delta != 0
        self.taper_cells = 0
        if src.any():
            dd, (ix, iz) = ndimage.distance_transform_edt(~src, return_indices=True)
            f = np.clip(1 - dd / TAPER, 0, 1)
            corr = np.rint(delta[ix, iz] * f).astype(np.int32)
            corr[~land | is_("riprap")] = 0
            y += corr
            self.taper_cells = int((corr != 0).sum())
        # riprap: from the ground behind it (ours or outside) down to the water
        rr = is_("riprap")
        top = (land & ~rr) | out_land
        hsrc = np.where(out_land, yt, y)
        dl, (ix, iz) = ndimage.distance_transform_edt(~top, return_indices=True)
        hl = hsrc[ix, iz]
        f = dw / np.maximum(dw + dl, 1e-6)
        y[rr] = (62 + (hl[rr] - 62) * f[rr] + 0.5).astype(np.int32)
        y[rr] = np.maximum(y[rr], 62)
        self.y = y

    # -------------------------------------------------------------- blocks
    def build(self, Gw, yt, sea):
        P, cls, land, y = self.P, self.cls, self.land, self.y
        nx, nz = self.nx, self.nz
        H = Gw.shape[2]
        stone, dirt, water, quay = P("stone"), P("dirt"), P("water[level=0]"), P("stone_bricks")
        sand, gravel = P("sand"), P("gravel")
        # current bed under existing water (open sea keeps its depth; the dug basin gets HS -3.40)
        isw = Gw[:, :, SEA_TOP] == water
        below = Gw[:, :, :SEA_TOP] != water
        cur_bed = np.where(isw, SEA_TOP - 1 - np.argmax(below[:, :, ::-1], axis=2), 99)
        # the 2026 sea (bed at build.py's SEABED, 52) keeps its depth; future_jatkasaari's dug basin (bed 56) and
        # former land get the plan's basin bottom
        target = np.where(cur_bed <= 54, cur_bed, BED)
        ds = np.where(self.water & self.inb, ndimage.distance_transform_edt(self.water), 0)
        swim = self.inb & (cls == K["swim_steps"])
        dsw = ndimage.distance_transform_edt(~swim)
        self.surface = np.zeros((nx, nz), np.int32)
        # ---- water
        wm = self.inb & self.water
        for i, k in zip(*np.nonzero(wm)):
            bed = max(int(target[i, k]), 61 - int((ds[i, k] - 1) // 1.5))
            col = Gw[i, k]
            col[Y_LO:bed] = stone
            blk = gravel if _h01(self.wx[i, k], self.wz[i, k], 1) < 0.33 else sand
            if dsw[i, k] <= 2.5:                                         # winter-swim steps go on under water
                bed = 61 if dsw[i, k] <= 1.5 else 60
                col[Y_LO:bed] = stone
                blk = P("smooth_stone")
            col[bed] = blk
            col[bed + 1:SEA_TOP + 1] = water
            col[SEA_TOP + 1:Y_TOP] = AIR
            yt[i, k] = SEA_TOP
            sea[i, k] = True
        # ---- land
        nearw = ndimage.binary_dilation(self.water & self.inb, iterations=1)
        for i, k in zip(*np.nonzero(land)):
            yy = int(y[i, k])
            c = CLS[cls[i, k]]
            col = Gw[i, k]
            col[Y_LO:yy] = stone
            if c == "riprap":
                col[max(yy - 3, Y_LO):yy] = P("cobblestone")
            elif nearw[i, k] and c not in ("riprap",):
                col[56:yy] = quay                                       # quay wall face
            else:
                col[max(yy - 3, Y_LO):yy] = dirt
            col[yy] = P(self.top_block(c, i, k))
            col[yy + 1:Y_TOP] = AIR
            yt[i, k] = yy
            sea[i, k] = False
            self.surface[i, k] = yy

    def top_block(self, c, i, k):
        wx, wz = int(self.wx[i, k]), int(self.wz[i, k])
        if c == "riprap":
            return RIPRAP[int(_h01(wx, wz, 2) * len(RIPRAP)) % len(RIPRAP)]
        if c == "grass_setts":                                          # granite setts with grass joints
            return GRASS if (wx + 2 * wz) % 3 == 0 else "andesite"
        return SURFACE.get(c) or "smooth_stone"


def outside_ground(m, yt, sea):
    """Outside ground cells to match: land outside the boundary, not buildings, not single tall cells."""
    out = ~m.inb & ~sea & (yt > SEA_TOP) & ~m.fp_out
    med = ndimage.median_filter(np.where(out, yt, SEA_TOP + 2), size=5)
    return out & (np.abs(yt - med) <= 2)


def shift(arr, a, b, fill):
    """out[i, k] = arr[i + a, k + b] (fill where that falls outside)."""
    nx, nz = arr.shape
    out = np.full(arr.shape, fill, arr.dtype)
    out[max(-a, 0):nx - max(a, 0), max(-b, 0):nz - max(b, 0)] = arr[max(a, 0):nx - max(-a, 0), max(b, 0):nz - max(-b, 0)]
    return out


def lab_at(lab, x, z):
    i, k = int(x) - WIN[0], int(z) - WIN[1]
    if 0 <= i < lab.shape[0] and 0 <= k < lab.shape[1] and lab[i, k]:
        return lab == lab[i, k]
    return None


# ------------------------------------------------------------------ details
def _bars(P, Gw, cells, y0, y1, solid_ok=True):
    """Iron bars on `cells` (bool [nx, nz]) from y0 (per cell array) to y1 = y0 + n - 1, connected to each other."""
    nx, nz = cells.shape
    xs, zs = np.nonzero(cells)
    for i, k in zip(xs, zs):
        for yy in range(int(y0[i, k]), int(y1[i, k]) + 1):
            con = {}
            for (dx, dz), name in ((( 1, 0), "e"), ((-1, 0), "w"), ((0, 1), "s"), ((0, -1), "n")):
                a, b = i + dx, k + dz
                con[name] = "true" if (0 <= a < nx and 0 <= b < nz and cells[a, b]
                                       and int(y0[a, b]) <= yy <= int(y1[a, b])) else "false"
            Gw[i, k, yy] = P(BARS.format(**con))


def details(m, Gw, rep):
    P, cls, land, y = m.P, m.cls, m.land, m.y
    d = _data()
    nx, nz = m.nx, m.nz
    surf = m.surface
    used = np.zeros((nx, nz), bool)                 # cells that got furniture on top

    def free(i, k):
        return 0 <= i < nx and 0 <= k < nz and land[i, k] and Gw[i, k, surf[i, k] + 1] == AIR

    # ---- pontoon piers and booms on the water (decks replace the top water block)
    deck, boom = P("spruce_planks"), P("smooth_stone")
    pier = m.inb & m.pier
    Gw[pier, SEA_TOP] = deck
    bm = m.lines_mask(d["lines"]["boom"], 0.6) & m.inb & m.water & ~pier
    Gw[bm, SEA_TOP] = boom
    rep["pier_cells"], rep["boom_cells"] = int(pier.sum()), int(bm.sum())

    # ---- walls: natural-stone walls (LKM) and the concrete quay edge (BM)
    wall = m.lines_mask(d["lines"]["wall"], 0.8) & land & np.isin(cls, list(PAVED) + [K["timber"]] + list(PLANTING))
    for i, k in zip(*np.nonzero(wall)):
        edge = any(0 <= i + a < nx and 0 <= k + b < nz and (m.water[i + a, k + b] or cls[i + a, k + b] == K["riprap"])
                   for a, b in NB4)
        yy = surf[i, k]
        Gw[i, k, max(yy - 3, Y_LO):yy] = P("stone_bricks" if edge else "granite")
        Gw[i, k, yy] = P("stone_bricks" if edge else "polished_granite")
    # kerbs (red natural stone)
    kerb = m.lines_mask(d["lines"]["kerb"], 0.5) & land & np.isin(cls, list(PAVED) + list(PLANTING)) & ~wall
    Gw[np.nonzero(kerb)[0], np.nonzero(kerb)[1], surf[kerb]] = P("polished_granite")
    # parking lines
    pl = m.lines_mask(d["lines"]["parking_line"], 0.4) & land & (cls == K["grass_setts"])
    Gw[np.nonzero(pl)[0], np.nonzero(pl)[1], surf[pl]] = P("smooth_stone")

    # ---- stairs blocks on the step flights: a stair on the lower cell, facing its higher neighbour
    st = land & (cls == K["steps"])
    for i, k in zip(*np.nonzero(st)):
        yy = surf[i, k]
        for (a, b) in NB4:
            j, l = i + a, k + b
            if 0 <= j < nx and 0 <= l < nz and land[j, l] and surf[j, l] == yy + 1 and Gw[i, k, yy + 1] == AIR:
                f = FACING[(a, b)]
                Gw[i, k, yy + 1] = P(STAIRS.format(f=f) if f in ("east", "west") else HALF_STEP)
                break
    # stairs also where the lower quay walk meets the higher squares at the flights' ends
    rep["step_cells"] = int(st.sum())

    # ---- dog park: 1.8 m fence round the gravel, gates where the plan has them
    dog = land & (cls == K["dog_gravel"])
    ring = dog & ~ndimage.binary_erosion(dog, structure=np.ones((3, 3)), border_value=0)
    gates = m.lines_mask(d["lines"]["gate"], 0.5) & ring
    fence = ring & ~gates
    _bars(P, Gw, fence, surf + 1, surf + 2)
    for i, k in zip(*np.nonzero(gates)):         # gates: doors in the fence line
        along_x = (0 <= i - 1 and ring[i - 1, k]) or (i + 1 < nx and ring[i + 1, k])
        f = "south" if along_x else "east"
        Gw[i, k, surf[i, k] + 1] = P(DOOR.format(f=f, h="lower"))
        Gw[i, k, surf[i, k] + 2] = P(DOOR.format(f=f, h="upper"))
    rep["dog_fence_cells"], rep["gate_cells"] = int(fence.sum()), int(gates.sum())
    used |= ring
    # the other 1.8 m fences of the plan (A05_aita away from the dog park, e.g. the winter-swim place), on land
    of = m.lines_mask(d["lines"]["dog_fence"], 0.6) & land & ~ndimage.binary_dilation(dog, iterations=3)
    of &= (cls != K["steps"]) & ~used
    _bars(P, Gw, of, surf + 1, surf + 2)
    used |= of
    rep["other_fence_cells"] = int(of.sum())

    # ---- railings: 1.1 m on the outer edge of the timber decks, and the plan's railing lines elsewhere
    tim = land & (cls == K["timber"])
    outer = tim & ndimage.binary_dilation(land & (cls == K["riprap"]) | (m.water & m.inb), structure=np.ones((3, 3)))
    # the plan's railing lines, where they stand on an edge (a drop of a block or more); the rest of that layer
    # is the low plant-protection fence (h 0.5 m), left out
    drop = np.zeros((nx, nz), bool)
    for a, b in NB4:
        drop |= shift(np.where(land, surf, 0), a, b, 0) < surf
    rl = m.lines_mask(d["lines"]["railing"], 0.7) & land & drop & np.isin(cls, list(PAVED) + [K["timber"]])
    rl |= m.lines_mask(d["lines"]["pipe_rail"], 0.7) & land
    rl &= ~ndimage.binary_dilation(dog, iterations=2) & (cls != K["steps"]) & (cls != K["riprap"])
    # the railing on the wall between the lower walk (+1.2) and the parking (+2.25)
    low = land & (surf == 63) & ~m.south & (m.t >= 9.5)
    up = np.zeros((nx, nz), bool)
    for a, b in NB4:
        up |= shift(low, a, b, False)
    up &= land & (surf == 64) & m.south & (cls != K["steps"])
    rails = (outer | rl | up) & ~used
    ii, kk = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")
    rails &= Gw[ii, kk, np.clip(surf + 1, 0, Gw.shape[2] - 1)] == AIR
    _bars(P, Gw, rails, surf + 1, surf + 1)
    used |= rails
    rep["railing_cells"] = int(rails.sum())

    # ---- buildings: service building (huoltorakennus) by Panamankatu, City WC by the dog park
    bl = land & (cls == K["building"])
    lab, nb = ndimage.label(bl)
    for c in range(1, nb + 1):
        b = lab == c
        big = b.sum() > 40
        yy = int(surf[b].max())
        wall_b = P("dark_oak_planks" if big else "light_gray_concrete")
        roof = P("gray_concrete" if big else "smooth_stone")
        h = 3 if big else 2                       # walls above the floor (service building about 3.1 m, section B-B)
        edge = b & ~ndimage.binary_erosion(b)
        for i, k in zip(*np.nonzero(b)):
            Gw[i, k, yy] = P("smooth_stone")
            Gw[i, k, yy + 1:yy + 1 + h] = wall_b if edge[i, k] else AIR
            Gw[i, k, yy + 1 + h] = roof
            if edge[i, k] and big and (int(m.wx[i, k]) + int(m.wz[i, k])) % 3 and h >= 2:
                Gw[i, k, yy + 2] = P("glass")
        # a door on the side facing the swim place / the square (south)
        cand = [(i, k) for i, k in zip(*np.nonzero(edge)) if k + 1 < nz and land[i, k + 1] and not bl[i, k + 1]]
        if cand:
            i, k = sorted(cand, key=lambda q: (q[0] - np.mean(np.nonzero(b)[0])) ** 2)[0]
            Gw[i, k, yy + 1] = P(DOOR.format(f="south", h="lower"))
            Gw[i, k, yy + 2] = P(DOOR.format(f="south", h="upper"))
        used |= b
        rep.setdefault("buildings", []).append(dict(cells=int(b.sum()), floor_y=yy, roof_y=yy + 1 + h))
        if not big:
            # VARAUS: harbour waste and electrical cabinets next to the WC (dashed box in the plan), 4 m east of it
            xs, zs = np.nonzero(b)
            ci, ck = int(xs.mean()), int(zs.mean())
            for di, dk, blk in ((5, -2, BARREL), (6, -2, BARREL), (7, -3, "light_gray_concrete"),
                                (8, -3, "light_gray_concrete")):
                i, k = ci + di, ck + dk
                if free(i, k):
                    Gw[i, k, surf[i, k] + 1] = P(blk)
                    if blk != BARREL:
                        Gw[i, k, surf[i, k] + 2] = P(blk)
                    used[i, k] = True
    m.footprint = bl

    # ---- EV chargers: six posts at the north ends of the first stall lines (tilavaraus latausinfralle)
    lines_p = sorted((LineString(p) for p in d["lines"]["parking_line"] if 4 < LineString(p).length < 7),
                     key=lambda g: g.centroid.x)
    nch = 0
    for g in lines_p[:7]:
        a, b = g.coords[0], g.coords[-1]
        if a[1] > b[1]:
            a, b = b, a                                   # a = north end, at the wall
        p = g.interpolate(1.2 if g.coords[0] == a else g.length - 1.2)
        i, k = int(p.x) - WIN[0], int(p.y) - WIN[1]
        if nch < 6 and free(i, k) and not used[i, k]:
            Gw[i, k, surf[i, k] + 1] = P("white_concrete")
            Gw[i, k, surf[i, k] + 2] = P("green_concrete")
            used[i, k] = True
            nch += 1
    rep["ev_chargers"] = nch

    # ---- furniture from the plan's symbols
    seat = P(SEAT)
    nbench = 0
    for kind in ("bench", "lounger"):
        for x, z, size, ang in d["points"].get(kind, []):
            r = max(size, 1.0) / 2
            dx, dz = np.cos(np.radians(ang)) * r, np.sin(np.radians(ang)) * r
            g = LineString([(x - dx, z - dz), (x + dx, z + dz)]).buffer(0.35, cap_style=2)
            cm = m.rast([g])
            for i, k in zip(*np.nonzero(cm)):
                if free(i, k) and not used[i, k]:
                    Gw[i, k, surf[i, k] + 1] = seat
                    used[i, k] = True
            nbench += 1
    rep["benches"] = nbench
    for kind, blk in (("bin", BARREL), ("rock", "tuff"), ("bike_rack", BARS.format(e="false", n="false", s="false",
                                                                                      w="false"))):
        for x, z, size, ang in d["points"].get(kind, []):
            i, k = int(x) - WIN[0], int(z) - WIN[1]
            if free(i, k) and not used[i, k] and cls[i, k] not in (K["riprap"],):
                Gw[i, k, surf[i, k] + 1] = P(blk)
                used[i, k] = True
    for x, z, size, ang in d["points"].get("seat_stone", []):          # flat sitting stones in the riprap edge
        i, k = int(x) - WIN[0], int(z) - WIN[1]
        if 0 <= i < nx and 0 <= k < nz and land[i, k]:
            Gw[i, k, surf[i, k]] = P("polished_andesite")
    # lamp posts
    nl = 0
    for x, z, size, ang in d["points"].get("lamp", []):
        i, k = int(x) - WIN[0], int(z) - WIN[1]
        if not (0 <= i < nx and 0 <= k < nz and m.inb[i, k]) or used[i, k]:
            continue
        yy = surf[i, k] if land[i, k] else (SEA_TOP if m.pier[i, k] else None)
        if yy is None or Gw[i, k, yy + 1] != AIR:
            continue
        for dy in range(1, 5):
            Gw[i, k, yy + dy] = P(POST)
        Gw[i, k, yy + 5] = P(LANTERN)
        used[i, k] = True
        nl += 1
    rep["lamps"] = nl
    m.used = used


def planting(m, Gw, rep):
    """Lawn, meadow and shrub beds, then the plan's 72 + 6 deciduous and 21 coniferous trees."""
    P, cls, land, surf = m.P, m.cls, m.land, m.surface
    nx, nz = m.nx, m.nz
    short, leaf = P("short_grass"), P(LEAF_BED)
    for i, k in zip(*np.nonzero(land & np.isin(cls, list(PLANTING)))):
        if m.used[i, k] or Gw[i, k, surf[i, k] + 1] != AIR:
            continue
        wx, wz = int(m.wx[i, k]), int(m.wz[i, k])
        r = _h01(wx, wz, 3)
        c = CLS[cls[i, k]]
        yy = surf[i, k]
        if c == "shrubs":
            if r < 0.7:
                Gw[i, k, yy + 1] = leaf
        elif c == "tall_shrubs":
            Gw[i, k, yy + 1] = leaf
            if r < 0.6:
                Gw[i, k, yy + 2] = leaf
        elif c == "meadow":
            if r < 0.4:
                Gw[i, k, yy + 1] = short
            elif r < 0.5:
                Gw[i, k, yy + 1] = P(FLOWERS[int(r * 1000) % len(FLOWERS)])
        elif c == "lawn" and r < 0.1:
            Gw[i, k, yy + 1] = short
    nt = 0
    d = _data()
    for kind_pl, pts in (("deciduous", d["points"]["tree_deciduous"]), ("conifer", d["points"]["tree_conifer"])):
        for x, z, size, ang in pts:
            i, k = int(x) - WIN[0], int(z) - WIN[1]
            if not (0 <= i < nx and 0 <= k < nz and land[i, k]):
                continue
            wx, wz = int(m.wx[i, k]), int(m.wz[i, k])
            yy = int(surf[i, k])
            for dy in range(1, 3):
                if Gw[i, k, yy + dy] in (short, leaf) or CLS[cls[i, k]] in ("meadow",):
                    Gw[i, k, yy + dy] = AIR
            if kind_pl == "conifer":
                kind, hgt = "spruce", 6 + 1.6 * size * _h01(wx, wz, 5) / 2 + size / 2
            else:
                kind = "birch" if _h01(wx, wz, 6) < 0.4 else "oak"
                hgt = (6.5 if size < 4 else 9.0) + 3.0 * _h01(wx, wz, 7)
            rng = np.random.default_rng((wx * 100003 + wz * 7 + 11) % (1 << 62))
            _tree(P, Gw, i, k, yy + 1, kind, hgt, rng)
            nt += 1
    rep["trees"] = nt


def _tree(P, G, x, z, y, kind, hgt, rng):
    """build.place_tree, bounded to this array (same shapes and states)."""
    W, D, H = G.shape
    log = P(f"{kind}_log[axis=y]")
    leaves = P(f"{kind}_leaves[distance=1,persistent=true,waterlogged=false]")
    trunk = max(3, int(hgt * 0.45))
    r = max(2, min(4, int(hgt / 3.5)))
    top = y + int(hgt)
    for dy in range(trunk):
        if y + dy < H and G[x, z, y + dy] == AIR:
            G[x, z, y + dy] = log
    cy = y + trunk + (int(hgt) - trunk) // 2
    for dx in range(-r, r + 1):
        for dz in range(-r, r + 1):
            for dy in range(-r, r + 2):
                yy = cy + dy
                if yy >= min(top + 1, H) or yy < y + trunk - 1:
                    continue
                rr = dx * dx + dz * dz + (dy * 1.3) ** 2
                if kind == "spruce":
                    rr = (dx * dx + dz * dz) * (1 + (dy + r) / (2 * r)) ** 2 / 1.5
                if rr <= r * r + rng.uniform(-1, 1):
                    xx, zz = x + dx, z + dz
                    if 0 <= xx < W and 0 <= zz < D and G[xx, zz, yy] == AIR:
                        G[xx, zz, yy] = leaves
    for dy in range(trunk, int(hgt)):
        if y + dy < H:
            G[x, z, y + dy] = log


def repave_outside(m, Gw, yt, sea, rep):
    """Water left outside the plan boundary on the Barbadoksenkatu side: future_jatkasaari's plain basin pokes
    past the plan's quay line, and between it and that street's paving lies a 4-6 m strip of 2026 sea. In the
    plan the street meets the quay wall, so these cells get the nearest street column."""
    P = m.P
    inb = m.inb
    out_land = ~inb & ~sea & (yt > SEA_TOP) & ~m.fp_out
    old = m.rast([Polygon(FUT_BASIN_W)]) & ndimage.binary_dilation(inb, iterations=8)
    old |= m.rast([Polygon(EAST_STRIP)])
    old &= ~inb & sea
    fixed = 0
    if old.any():
        ok = out_land & ~old
        _, (ix, iz) = ndimage.distance_transform_edt(~ok, return_indices=True)
        for i, k in zip(*np.nonzero(old)):
            j, l = ix[i, k], iz[i, k]
            yy = int(yt[j, l])
            col = Gw[i, k]
            col[Y_LO:yy - 3] = P("stone")
            col[yy - 3:yy] = P("dirt")
            col[yy] = Gw[j, l, yy]
            col[yy + 1:Y_TOP] = AIR
            yt[i, k] = yy
            sea[i, k] = False
            fixed += 1
    rep["outside_water_cells_repaved"] = fixed


def edges(m, Gw, yt, sea, rep):
    """Quay walls where the basin meets outside land, and retaining walls where a planting bed lies 2+ blocks
    below the outside ground."""
    P = m.P
    nx, nz = m.nx, m.nz
    inb = m.inb
    out_land = outside_ground(m, yt, sea)
    # outside land level next to each of our cells (max / min over the 4 neighbours)
    oy = np.where(out_land, yt, -1)
    ohi = np.full((nx, nz), -1)
    olo = np.full((nx, nz), 999)
    for a, b in NB4:
        sh = shift(oy, a, b, -1)
        ohi = np.maximum(ohi, sh)
        olo = np.where(sh >= 0, np.minimum(olo, sh), olo)
    walls = steps = quays = 0
    surf = m.surface
    for i, k in zip(*np.nonzero(inb & (ohi >= 0))):
        c = CLS[m.cls[i, k]]
        col = Gw[i, k]
        if m.water[i, k] or not m.land[i, k]:
            if m.water[i, k] and not m.pier[i, k]:
                # water against outside land: the quay wall (Barbadoksenkatu rantamuuri), granite top at street level
                yy = int(ohi[i, k])
                col[Y_LO:yy] = P("stone_bricks")
                col[yy] = P("stone_bricks")
                col[yy + 1:Y_TOP] = AIR
                yt[i, k] = yy
                sea[i, k] = False
                quays += 1
            continue
        yy = int(surf[i, k])
        hi = int(ohi[i, k])
        if hi - yy >= 2:
            if c in ("riprap",):
                continue
            # a wall up to the outside level, 1 block thick (the plan's retaining walls at the street boundary)
            col[yy:hi] = P("granite")
            col[hi] = P("polished_granite")
            col[hi + 1:Y_TOP] = AIR
            yt[i, k] = hi
            surf[i, k] = hi
            walls += 1
        lo = int(olo[i, k])
        if lo < 999 and yy - lo >= 2 and c in ("slab", "setts", "stone_dust", "grass_setts", "timber", "meadow",
                                                 "lawn", "field_stone"):
            steps += 1
    rep["edge_walls"], rep["edge_high_cells"], rep["quay_wall_cells"] = walls, steps, quays


# ------------------------------------------------------------------ entry
def build(ctx):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    x0, z0, x1, z1 = WIN
    gx0, gz0 = x0 - C.GX0, z0 - C.GZ0               # window origin in grid coordinates
    rep = {"name": "Saukonnokanallas small-boat basin and dog park"}
    if gx0 < 0 or gx0 + (x1 - x0) > W or gz0 + (z1 - z0) > D:
        rep["notes"] = ["window not in this grid (x or south edge)"]
        return rep
    part = gz0 < 0
    if part and PART_Z - PART_MARGIN - C.GZ0 < 0:
        rep["notes"] = ["grid holds too little of the window"]
        return rep
    m = Model(ctx)
    # grid window (rows north of the grid in a partial grid are filled with open water: they are never written)
    nx, nz = m.nx, m.nz
    k0 = max(-gz0, 0)
    Gw = np.zeros((nx, nz, H), G.dtype)
    Gw[:, :, :52] = P("stone")
    Gw[:, :, 52:SEA_TOP + 1] = P("water[level=0]")
    yt = np.full((nx, nz), SEA_TOP, np.int32)
    sea = np.ones((nx, nz), bool)
    Gw[:, k0:] = G[gx0:gx0 + nx, gz0 + k0:gz0 + nz]
    yt[:, k0:] = ctx["ytop"][gx0:gx0 + nx, gz0 + k0:gz0 + nz]
    sea[:, k0:] = ctx["sea"][gx0:gx0 + nx, gz0 + k0:gz0 + nz]
    before = Gw.copy()
    m.fp_out = np.zeros((nx, nz), bool)            # outside buildings: not ground to match
    m.fp_out[:, k0:] = ctx["footprint"][gx0:gx0 + nx, gz0 + k0:gz0 + nz]
    m.classes()
    repave_outside(m, Gw, yt, sea, rep)
    m.heights(yt, sea)
    m.build(Gw, yt, sea)
    details(m, Gw, rep)
    edges(m, Gw, yt, sea, rep)
    planting(m, Gw, rep)
    # ---- copy back: changed cells only; a partial grid only the rows z >= PART_Z
    rows = np.ones((nx, nz), bool)
    if part:
        rows[:, :PART_Z - z0] = False
    rows[:, :k0] = False
    ch = (Gw != before).any(axis=2) & rows
    xs, zs = np.nonzero(ch)
    G[xs + gx0, zs + gz0] = Gw[xs, zs]
    sl = (slice(gx0, gx0 + nx), slice(gz0 + k0, gz0 + nz))
    ctx["ytop"][sl] = np.where(rows[:, k0:], yt[:, k0:], ctx["ytop"][sl])
    ctx["sea"][sl] = np.where(rows[:, k0:], sea[:, k0:], ctx["sea"][sl])
    ctx["tree_skip"][sl] |= (ndimage.binary_dilation(m.inb, iterations=3) & rows)[:, k0:]
    ctx["footprint"][sl] |= (m.footprint & rows)[:, k0:]
    rep["edge_taper_cells"] = m.taper_cells
    rep.update(mode="part (rows z >= %d)" % PART_Z if part else "whole", cells_changed=int(len(xs)),
               area_m2=int(m.inb.sum()), water_m2=int((m.inb & m.water).sum()),
               dog_park_m2=int((m.land & (m.cls == K["dog_gravel"])).sum()))
    if len(xs):
        rep["world_box"] = [int(xs.min()) + x0, int(zs.min()) + z0, int(xs.max()) + x0 + 1, int(zs.max()) + z0 + 1]
    return rep
