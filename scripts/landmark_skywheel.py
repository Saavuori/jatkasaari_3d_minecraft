"""SkyWheel Helsinki and Allas Sea Pool on Katajanokanlaituri, by hand.

SkyWheel Helsinki (ex Finnair SkyWheel, opened 3 June 2014): Dutch Wheels R40, 40 m high, 30 gondolas
(28 blue-and-white, the black glass-floored VIP gondola, the wood-panelled SkySauna gondola). Still operating
in 2026; the city's permit lets it stay until 31 Aug 2030 at most. White tubular A-frame legs (four, splayed
both ways), octagonal hub drums, lattice spokes set off the hub tangentially, a two-ring white rim with the
gondolas hanging between the rings. Low dark timber buildings at its foot (boarding hall, bar/terrace).

Allas Sea Pool (Huttunen-Lipasti-Pakkanen, 2016-17): floating pontoons with a 25 m sea-water pool, a warm pool,
an open sea dipping basin, the sauna/changing pavilions (saunas rebuilt 2022-23) and a stepped wooden
amphitheatre; on the quay the two-storey timber building (golden spruce battens) with roof terraces.

Sources, measurements and guesses: data/work/skywheel/skywheel.md. Positions come from the 5 cm 2026 orthophoto
(kartta.hel.fi WMS avoindata:Ortoilmakuva_2026_5cm) and the city building register; heights from shadows in that
photo (sun 39.9 deg, shadows due north: height = shadow x 0.836) and from photos on Wikimedia Commons.

Called from landmarks.build_landmarks(ctx):  build_skywheel(ctx) -> report dict. It runs after the generic
buildings, so it clears the generic versions of these buildings on its own sites and rebuilds them. It builds
only when the tile grid holds the whole site and otherwise returns dict(name, notes=["outside this tile grid"])
without changing anything. All constants are world block coordinates (x = E - 25494400, z = 6672500 - N),
shifted into the tile grid with config.GX0/GZ0 at call time, so every tile that holds the site builds the same.
"""
import math

import numpy as np

import config as C

NAME = "SkyWheel Helsinki + Allas Sea Pool"
SITE = (3200, -234, 3378, -124)          # world x0, z0, x1, z1 (exclusive) of everything this module touches

GROUND = 65                              # quay surface block (DEM 2021 ~3 m N2000) at the wheel and Allas
SEABED, SEA_TOP = 52, 62                 # build.py defaults: sand at 52, water 53..62
DECK = 63                                # floating pontoon deck block (walking surface ~1 m above the sea)

# ------------------------------------------------------------------ SkyWheel (world coordinates, metres)
PLANE_X = 3349.0                         # wheel plane, N-S (between blocks 3348 | 3349); photo: E 25497749.25
HUB_Z = -149.0                           # photo: N 6672648.8 -> z -148.8
HUB_Y = 88.0                             # axle 22 m above the ground surface (y 66.0): hub shadow 26.5 m north
HUB = (3349, -149)                       # (x, z) for previews
RIM_R = 17.5                             # ring radius (gondola pivots); top of the rim 106 = 40 m above ground
RING_X = (3347, 3350)                    # the two white rim rings
GOND_X = (3348, 3349)                    # gondolas hang between the rings: 2 x 2 x 3 m boxes
N_GOND = 30
VIP, SAUNA = 14, 27                      # gondola indices (0 = at the boarding platform, counting via south)
N_SPOKE, SPOKE_TAN = 15, math.radians(16)   # lattice spokes per face, tangential offset at the rim
DRUM_X = ((3344, 3345), (3352, 3353))    # octagonal hub drums (bearing covers) on both axle ends
SPOKE_X = (3346, 3351)                   # spoke planes, between the drums and the rings
LEG_FEET = [(3341.0, -159.6), (3341.0, -138.4), (3357.0, -159.6), (3357.0, -138.4)]   # photo: +-8 m, -10.7/+10.5
LEG_TOP = {3341.0: 3346.5, 3357.0: 3351.5}                                          # x where each leg meets the hub
PLATFORM = (3346, -155, 3352, -142)      # boarding platform x0, z0, x1, z1 (exclusive), top block GROUND+1

# buildings at the foot of the wheel (register footprints; the boarding hall from the photo)
WHEEL_LOT = (3328, -170, 3364, -128)     # cleared above the ground before rebuilding
SW_BUILDINGS = [  # x0, z0, x1, z1 (exclusive), wall top y, wall, roof
    ((3337, -168, 3347, -161), 69, "polished_deepslate", "gray_concrete"),    # bar / service (register 831813)
    ((3339, -160, 3346, -138), 69, "polished_deepslate", "deepslate_tiles"),  # boarding hall (photo)
    ((3336, -145, 3339, -138), 68, "polished_deepslate", "gray_concrete"),    # annex (register 831789)
    ((3337, -137, 3347, -130), 69, "polished_deepslate", "gray_concrete"),    # restaurant (register 831803)
    ((3357, -154, 3362, -143), 68, "spruce_planks", "gray_concrete"),         # service building (register 831818)
    ((3354, -151, 3356, -147), 68, "smooth_quartz", "smooth_quartz"),         # white ticket kiosk (photo)
]
HUT = ((3356.1, -134.85), 34.0, 2.6)     # small pitched-roof hut (register 831787): centre, rotation deg, half size
TERRACE = (3329, -161, 3336, -135)       # wooden terrace with tables west of the hall

# ------------------------------------------------------------------ Allas Sea Pool
# main building: city register footprint 103531931P (2 storeys, 2061 m2), world coordinates
ALLAS_POLY = [(3269.2, -174.9), (3257.1, -172.0), (3260.7, -156.7), (3272.8, -159.6), (3273.9, -155.3),
              (3286.9, -158.4), (3271.9, -220.7), (3263.9, -226.1), (3257.3, -224.3)]
_AO = np.array([3271.9, -220.7])                      # NE corner; frame: a along the building to the south,
_AU = np.array([15.0, 62.3]) / math.hypot(15.0, 62.3)  # b across it to the west (sea side)
_AV = np.array([-_AU[1], _AU[0]])
LOW_WING_A, STAIR_A, MAIN_B, APPX_A = 14.0, 27.0, 13.3, 43.9
WALL_Y0, SLAB1, ROOF_LOW, ROOF_MAIN = GROUND + 1, 70, 70, 74
FLUES = [(18.0, 2.5), (19.5, 2.5), (21.0, 2.5), (34.0, 2.5), (35.5, 2.5), (37.0, 2.5)]

POOL_RECT = (3205, -228, 3252, -133)     # area returned to the sea before the pontoons go in
PONTOONS = [(3213, -222, 3248, -162), (3215, -162, 3249, -138)]
SAUNAS = [(3218, -222, 3226, -219), (3216, -219, 3228, -214), (3216, -213, 3228, -209), (3217, -208, 3228, -204)]
SAUNA_HUT = (3234, -166, 3237, -163)     # small technical / lifeguard hut (register 879558)
DIP = (3217, -203, 3229, -194)           # open sea dipping basin
WARM = (3217, -182, 3230, -164)          # warm pool, lanes N-S (light blue)
SEAPOOL = (3218, -158, 3246, -142)       # 25 m sea-water pool, lanes E-W
BLEACH_X = 3239                          # stepped amphitheatre x 3239..3247, z -182..-163, rising to the east
BLEACH_Z = (-182, -162)
GANGWAYS = [(-212, -210), (-167, -164)]  # z ranges of the bridges over the channel to the quay (x 3248..3251)
KIOSK = (3257, -180, 3261, -176)         # white terrace kiosk, x0, z0, x1, z1
PILES = [(3208, z) for z in (-221, -206, -190, -174, -157, -141)] + [(x, -136) for x in range(3219, 3247, 5)]


# ------------------------------------------------------------------ helpers
def _seg(p0, p1, r=0.0, step=0.2):
    """World cells (x, y, z) along a segment; r > 0 thickens it."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    n = max(2, int(np.linalg.norm(p1 - p0) / step) + 1)
    pts = p0[None] + (p1 - p0)[None] * np.linspace(0, 1, n)[:, None]
    if r > 0:
        offs = np.array([(0, 0, 0), (r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)])
        pts = (pts[:, None, :] + offs[None]).reshape(-1, 3)
    return {tuple(c) for c in np.floor(pts).astype(int)}


def _thin(p0, p1):
    """Thin (8-connected) line of world cells (x, y, z) for a segment that lies near a plane x = const:
    Bresenham in (y, z), x interpolated."""
    (x0, y0, z0), (x1, y1, z1) = p0, p1
    a0, b0 = int(math.floor(y0)), int(math.floor(z0))
    a1, b1 = int(math.floor(y1)), int(math.floor(z1))
    n = max(abs(a1 - a0), abs(b1 - b0), 1)
    out = []
    for i in range(n + 1):
        t = i / n
        out.append((int(math.floor(x0 + (x1 - x0) * t)), int(round(a0 + (a1 - a0) * t)),
                    int(round(b0 + (b1 - b0) * t))))
    return out


def _in_poly(px, pz, poly):
    """Even-odd point in polygon, vectorised (world coordinates)."""
    inside = np.zeros(np.shape(px), bool)
    n = len(poly)
    for i in range(n):
        (x1, z1), (x2, z2) = poly[i], poly[(i + 1) % n]
        crosses = ((z1 > pz) != (z2 > pz))
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = x1 + (pz - z1) * (x2 - x1) / (z2 - z1)
        inside ^= crosses & (px < xi)
    return inside


IRON = {}      # (n, s, e, w) -> iron_bars state


def _iron(n, s, e, w):
    return (f"iron_bars[east={str(e).lower()},north={str(n).lower()},south={str(s).lower()},"
            f"waterlogged=false,west={str(w).lower()}]")


class _Writer:
    """Writes world-coordinate cells into the tile grid."""

    def __init__(self, G, P):
        self.G, self.P = G, P
        self.gx, self.gz = C.GX0, C.GZ0
        self.ids = {}

    def bid(self, state):
        i = self.ids.get(state)
        if i is None:
            i = self.ids[state] = self.P(state)
        return i

    def put(self, x, y, z, state):
        self.G[x - self.gx, z - self.gz, y] = self.bid(state) if isinstance(state, str) else state

    def get(self, x, y, z):
        return self.G[x - self.gx, z - self.gz, y]

    def col(self, x, z, y0, y1, state):
        self.G[x - self.gx, z - self.gz, y0:y1] = self.bid(state) if isinstance(state, str) else state

    def rail(self, cells, y):
        """Iron-bar railing on a set of (x, z) cells, connected to its 4-neighbours in the set."""
        for x, z in cells:
            st = _iron((x, z - 1) in cells, (x, z + 1) in cells, (x + 1, z) in cells, (x - 1, z) in cells)
            if self.get(x, y, z) == 0:
                self.put(x, y, z, st)


# ------------------------------------------------------------------ entry point
def build_skywheel(ctx):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    x0, z0, x1, z1 = SITE[0] - C.GX0, SITE[1] - C.GZ0, SITE[2] - C.GX0, SITE[3] - C.GZ0
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return dict(name=NAME, notes=["outside this tile grid"])
    n0 = len(P.states)
    w = _Writer(G, P)
    seabed = ctx.get("SEABED", SEABED)
    sea_top = ctx.get("SEA_TOP", SEA_TOP)
    ytop = ctx.get("ytop")
    notes = []
    if ytop is not None:
        g = int(np.median(ytop[3335 - C.GX0:3363 - C.GX0, -165 - C.GZ0:-133 - C.GZ0]))
        if g != GROUND:
            notes.append(f"terrain at the wheel is y {g}, module assumes {GROUND}")
    wheel = _wheel_site(w)
    allas = _allas(w, seabed, sea_top)
    return dict(name=NAME, hub_world=[PLANE_X, HUB_Y, HUB_Z], top_y=wheel["top_y"], gondolas=wheel["gondolas"],
                allas=allas, grid_box=[int(x0), int(z0), int(x1), int(z1)],
                palette_new=len(P.states) - n0, states_used=len(w.ids),
                notes=notes + ["wheel: 2026 orthophoto (position, legs, shadow heights) + Commons photos",
                               "Allas: register footprint + 2026 orthophoto; heights from photos"])


# ------------------------------------------------------------------ the wheel and its foot
def _wheel_site(w):
    white = "white_concrete"
    # clear the generic buildings / props on the lot, keep the ground
    lx0, lz0, lx1, lz1 = WHEEL_LOT
    for x in range(lx0, lx1):
        for z in range(lz0, lz1):
            w.col(x, z, GROUND + 1, 140, 0)
            w.put(x, GROUND, z, "polished_andesite" if w.get(x, GROUND, z) == 0 else w.get(x, GROUND, z))

    # terrace deck with tables
    tx0, tz0, tx1, tz1 = TERRACE
    for x in range(tx0, tx1):
        for z in range(tz0, tz1):
            w.put(x, GROUND, z, "spruce_planks")
    for x in range(tx0 + 1, tx1 - 1, 3):
        for z in range(tz0 + 2, tz1 - 1, 4):
            w.put(x, GROUND + 1, z, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            w.put(x, GROUND + 2, z, "spruce_slab[type=top,waterlogged=false]")
    w.rail({(tx0 - 1, z) for z in range(tz0, tz1)} | {(x, tz0 - 1) for x in range(tx0 - 1, tx1)}
           | {(x, tz1) for x in range(tx0 - 1, tx1)}, GROUND + 1)

    # buildings at the foot
    for (bx0, bz0, bx1, bz1), top, wall, roof in SW_BUILDINGS:
        for x in range(bx0, bx1):
            for z in range(bz0, bz1):
                edge = x in (bx0, bx1 - 1) or z in (bz0, bz1 - 1)
                w.put(x, GROUND, z, "polished_andesite")
                for y in range(GROUND + 1, top + 1):
                    if edge:
                        win = (y in (GROUND + 2, GROUND + 3) and (x + z) % 4 != 0 and wall != "smooth_quartz")
                        w.put(x, y, z, "black_stained_glass" if win else wall)
                    elif y == top:
                        w.put(x, y, z, "light[level=15,waterlogged=false]" if (x + z) % 5 == 0 else 0)
                w.put(x, top + 1, z, roof)
    # big glazing of the restaurant towards the sea (south face), door of the hall onto the platform
    for x in range(3338, 3346):
        for y in (GROUND + 1, GROUND + 2, GROUND + 3):
            w.put(x, y, -131, "black_stained_glass")
    for z in range(-151, -147):
        for y in (GROUND + 1, GROUND + 2):
            w.put(3345, y, z, 0)
    # kiosk window towards the queue
    for z in (-150, -149):
        w.put(3354, GROUND + 2, z, "black_stained_glass")
    # pitched-roof hut, rotated
    (hx, hz), rot, hs = HUT
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for x in range(int(hx) - 5, int(hx) + 6):
        for z in range(int(hz) - 5, int(hz) + 6):
            dx, dz = x + 0.5 - hx, z + 0.5 - hz
            a, b = dx * ca + dz * sa, -dx * sa + dz * ca
            if abs(a) <= hs + 0.4 and abs(b) <= hs + 0.4:
                ridge = GROUND + 4 + (1 if abs(b) < 1.2 else 0)
                inner = abs(a) <= hs - 0.6 and abs(b) <= hs - 0.6
                for y in range(GROUND + 1, GROUND + 4):
                    w.put(x, y, z, 0 if inner else "spruce_planks")
                for y in range(GROUND + 4, ridge + 1):
                    w.put(x, y, z, "deepslate_tiles")

    # boarding platform under the wheel, steps on its east side
    px0, pz0, px1, pz1 = PLATFORM
    for x in range(px0, px1):
        for z in range(pz0, pz1):
            w.put(x, GROUND + 1, z, "smooth_stone")
    for z in range(-152, -145):
        w.put(px1, GROUND + 1, z, "smooth_stone_slab[type=bottom,waterlogged=false]")
    w.rail({(x, pz0 - 1) for x in range(px0, px1 + 1)} | {(x, pz1) for x in range(px0, px1 + 1)}, GROUND + 2)

    # legs (white tubes) with footings, the maintenance stair along the north-east leg
    for fx, fz in LEG_FEET:
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                w.put(int(math.floor(fx)) + dx, GROUND, int(math.floor(fz)) + dz, "light_gray_concrete")
        w.put(int(math.floor(fx)), GROUND + 1, int(math.floor(fz)), "smooth_stone")
        for c in _seg((fx, GROUND + 1.5, fz), (LEG_TOP[fx], HUB_Y - 1.0, HUB_Z), r=0.45):
            w.put(c[0], c[1], c[2], white)
    stair = _seg((3357.0 + 0.2, GROUND + 1.0, -159.6 - 1.4), (3352.0, HUB_Y - 2.5, HUB_Z - 1.6))
    for c in stair:
        if w.get(c[0], c[1], c[2]) == 0:
            w.put(c[0], c[1], c[2], _iron(False, False, False, False))

    # hub: axle and octagonal drums
    for x in range(DRUM_X[0][0], DRUM_X[1][1] + 1):
        drum = any(x in d for d in DRUM_X)
        for y in range(int(HUB_Y) - 3, int(HUB_Y) + 3):
            for z in range(int(HUB_Z) - 3, int(HUB_Z) + 3):
                dy, dz = abs(y + 0.5 - HUB_Y), abs(z + 0.5 - HUB_Z)
                if (drum and max(dy, dz) <= 1.6 and dy + dz <= 2.4) or (max(dy, dz) <= 0.6):
                    w.put(x, y, z, white)

    # rim: two rings
    ring = []
    for y in range(int(HUB_Y - RIM_R) - 2, int(HUB_Y + RIM_R) + 3):
        for z in range(int(HUB_Z - RIM_R) - 2, int(HUB_Z + RIM_R) + 3):
            r = math.hypot(y + 0.5 - HUB_Y, z + 0.5 - HUB_Z)
            if abs(r - RIM_R) <= 0.55:
                ring.append((y, z))
    for x in RING_X:
        for y, z in ring:
            w.put(x, y, z, white)
    top_y = max(y for y, _ in ring)

    # spokes: lattice beams from the drums to the rings, set off tangentially; the two faces' beams line up
    # face-on, so the wheel shows 15 spokes as in the photos
    for k in range(N_SPOKE):
        th = 2 * math.pi * k / N_SPOKE + math.pi / N_SPOKE
        for xs, xe in ((SPOKE_X[0] + 0.5, SPOKE_X[0] + 0.5), (SPOKE_X[1] + 0.5, SPOKE_X[1] + 0.5)):
            p0 = (xs, HUB_Y - 1.6 * math.cos(th), HUB_Z + 1.6 * math.sin(th))
            te = th + SPOKE_TAN
            p1 = (xe, HUB_Y - (RIM_R - 0.6) * math.cos(te), HUB_Z + (RIM_R - 0.6) * math.sin(te))
            for c in _thin(p0, p1):
                if w.get(c[0], c[1], c[2]) == 0:
                    w.put(c[0], c[1], c[2], white)

    # gondolas: hang between the rings below their pivots (0 = bottom, at the platform); 2 x 2 m, 3.5 m with
    # the roof cap (slab) under the pivot
    kinds = {}
    for k in range(N_GOND):
        ph = 2 * math.pi * k / N_GOND
        py = HUB_Y - RIM_R * math.cos(ph)
        pz = HUB_Z + RIM_R * math.sin(ph)
        zc = int(round(pz))
        top = int(math.floor(py)) - 1
        if k == VIP:          # black VIP gondola with a glass floor
            rows, cap = ["glass", "black_stained_glass", "black_stained_glass"], "polished_deepslate_slab"
        elif k == SAUNA:      # wood-panelled SkySauna gondola
            rows, cap = ["spruce_planks", "spruce_planks", "spruce_planks"], "spruce_slab"
        else:                 # white frame, blue-tinted glazing
            rows, cap = ["white_concrete", "light_blue_stained_glass", "light_blue_stained_glass"], "smooth_quartz_slab"
        kinds[k] = "vip" if k == VIP else "sauna" if k == SAUNA else "standard"
        for x in GOND_X:
            for z in (zc - 1, zc):
                w.put(x, top + 1, z, f"{cap}[type=bottom,waterlogged=false]")
                for i, st in enumerate(rows):
                    if k == SAUNA and i == 1 and z == zc:
                        st = "black_stained_glass"            # the sauna's window band
                    w.put(x, top - 2 + i, z, st)
    return dict(top_y=top_y, gondolas=dict(n=N_GOND, vip=VIP, sauna=SAUNA))


# ------------------------------------------------------------------ Allas Sea Pool
def _allas(w, seabed, sea_top):
    # 1. return the pontoon area to the sea (the generic build made it land)
    rx0, rz0, rx1, rz1 = POOL_RECT
    for x in range(rx0, rx1):
        for z in range(rz0, rz1):
            w.col(x, z, seabed + 1, sea_top + 1, "water[level=0]")
            w.put(x, seabed, z, "sand")
            w.col(x, z, sea_top + 1, 120, 0)
    # 2. pontoons: concrete float y 60-62, timber deck
    deck = set()
    for px0, pz0, px1, pz1 in PONTOONS:
        for x in range(px0, px1):
            for z in range(pz0, pz1):
                deck.add((x, z))
    for x, z in deck:
        w.col(x, z, DECK - 3, DECK, "light_gray_concrete")
        w.put(x, DECK, z, "spruce_planks")
    # 3. pools
    def pool(rect, lining, lanes_along):
        qx0, qz0, qx1, qz1 = rect
        for x in range(qx0 - 1, qx1 + 1):
            for z in range(qz0 - 1, qz1 + 1):
                inner = qx0 <= x < qx1 and qz0 <= z < qz1
                if inner:
                    w.put(x, DECK, z, 0)
                    w.col(x, z, DECK - 2, DECK, "water[level=0]")
                    lane = ((x - qx0) % 3 == 1) if lanes_along == "z" else ((z - qz0) % 3 == 1)
                    w.put(x, DECK - 3, z, "blue_concrete" if lane else lining)
                else:
                    w.col(x, z, DECK - 3, DECK, lining)
                    if (x + z) % 4 == 0:
                        w.put(x, DECK - 2, z, "sea_lantern")
    pool(WARM, "light_blue_concrete", "z")
    pool(SEAPOOL, "cyan_concrete", "x")
    # open dipping basin: deck and float removed, sea below
    dx0, dz0, dx1, dz1 = DIP
    for x in range(dx0, dx1):
        for z in range(dz0, dz1):
            w.col(x, z, DECK - 3, DECK + 1, "water[level=0]")
            w.put(x, DECK, z, 0)
            deck.discard((x, z))
    w.rail({(x, z) for x in range(dx0 - 1, dx1 + 1) for z in range(dz0 - 1, dz1 + 1)
            if not (dx0 <= x < dx1 and dz0 <= z < dz1) and (x, z) in deck and not (x == dx1 and dz0 + 3 < z < dz1 - 3)},
           DECK + 1)
    # 4. sauna and changing pavilions (black-stained timber, flat roofs, chimneys)
    for i, (sx0, sz0, sx1, sz1) in enumerate(SAUNAS + [SAUNA_HUT]):
        top = DECK + (3 if i < len(SAUNAS) else 2)
        for x in range(sx0, sx1):
            for z in range(sz0, sz1):
                edge = x in (sx0, sx1 - 1) or z in (sz0, sz1 - 1)
                for y in range(DECK + 1, top + 1):
                    if edge:
                        door = x == sx1 - 1 and z == (sz0 + sz1) // 2 and y <= DECK + 2
                        win = x == sx1 - 1 and y == DECK + 2 and (z - sz0) % 3 == 1
                        w.put(x, y, z, 0 if door else "black_stained_glass" if win else "polished_blackstone")
                    else:
                        w.put(x, y, z, "light[level=15,waterlogged=false]" if y == top and (x + z) % 4 == 0 else 0)
                w.put(x, top + 1, z, "gray_concrete")
        if 1 <= i <= 2:   # sauna stoves' chimneys
            for y in (top + 2, top + 3):
                w.put(sx0 + 2, y, sz0 + 1, "iron_block")
    # 5. stepped amphitheatre up to quay height on the east edge
    steps = {0: (DECK, None), 1: (DECK, "s"), 2: (DECK, "s"), 3: (DECK + 1, None), 4: (DECK + 1, None),
             5: (DECK + 1, "s"), 6: (DECK + 1, "s"), 7: (GROUND, None), 8: (GROUND, None)}
    for i, (yt, slab) in steps.items():
        x = BLEACH_X + i
        for z in range(BLEACH_Z[0], BLEACH_Z[1]):
            w.col(x, z, DECK, yt + 1, "spruce_planks")
            if slab:
                w.put(x, yt + 1, z, "spruce_slab[type=bottom,waterlogged=false]")
    # 6. gangways over the channel to the quay (x 3248..3251)
    for gz0, gz1 in GANGWAYS:
        high = gz0 > -190
        for x in range(3245, 3252):
            for z in range(gz0, gz1):
                y = GROUND if high or x >= 3250 else DECK + 1
                if x < 3248:
                    w.col(x, z, DECK, y, "spruce_planks")
                w.put(x, y, z, "spruce_planks")
                if not high and x in (3248, 3249):
                    w.put(x, y + 1, z, "spruce_slab[type=bottom,waterlogged=false]")
        w.rail({(x, gz0 - 1) for x in range(3248, 3252)}, GROUND + 1 if high else DECK + 2)
        w.rail({(x, gz1) for x in range(3248, 3252)}, GROUND + 1 if high else DECK + 2)
    # 7. railings round the pontoons (outer edges), black mooring piles
    edge = {(x, z) for x, z in deck if not all(n in deck for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)))}
    edge = {(x, z) for x, z in edge if x < BLEACH_X and not (WARM[0] <= x < WARM[2] and WARM[1] <= z < WARM[3])}
    w.rail(edge, DECK + 1)
    for x, z in PILES:
        w.col(x, z, seabed + 1, GROUND + 1, "black_concrete")
    # 8. the terrace kiosk on the quay (register 831815: the generic build made it two storeys; photo: one)
    kx0, kz0, kx1, kz1 = KIOSK
    for x in range(kx0, kx1):
        for z in range(kz0, kz1):
            w.col(x, z, GROUND + 1, 120, 0)
            edge = x in (kx0, kx1 - 1) or z in (kz0, kz1 - 1)
            for y in range(GROUND + 1, GROUND + 4):
                win = edge and y == GROUND + 2 and x == kx0 and z in (kz0 + 1, kz1 - 2)
                w.put(x, y, z, "black_stained_glass" if win else "smooth_quartz" if edge else 0)
            w.put(x, GROUND + 4, z, "gray_concrete")
    # 9. the main building on the quay
    return _allas_house(w)


def _allas_house(w):
    xs = np.arange(3250, 3292)
    zs = np.arange(-230, -150)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    cx, cz = X + 0.5, Z + 0.5
    inside = _in_poly(cx, cz, ALLAS_POLY)
    rel = np.stack([cx - _AO[0], cz - _AO[1]], -1)
    A, B = rel @ _AU, rel @ _AV
    # clear the generic version (footprint + 1 block)
    grow = inside.copy()
    for d in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
        grow |= np.roll(np.roll(inside, d[0], 0), d[1], 1)
    for i, j in zip(*np.nonzero(grow)):
        w.col(int(X[i, j]), int(Z[i, j]), GROUND + 1, 120, 0)
        w.put(int(X[i, j]), GROUND, int(Z[i, j]), "polished_andesite")

    def roof_y(a, b):
        if b > MAIN_B + 0.2:                       # appendix (south-west): one storey, roof terrace
            return ROOF_LOW
        if a < LOW_WING_A:                         # north wing: one storey
            return ROOF_LOW
        if a < STAIR_A and b > 7.0:                # glazed outdoor stair up to the roof terrace
            return ROOF_LOW + int((a - LOW_WING_A) / (STAIR_A - LOW_WING_A) * (ROOF_MAIN - ROOF_LOW))
        return ROOF_MAIN

    ins = {(int(X[i, j]), int(Z[i, j])) for i, j in zip(*np.nonzero(inside))}
    info = {(int(X[i, j]), int(Z[i, j])): (float(A[i, j]), float(B[i, j])) for i, j in zip(*np.nonzero(inside))}
    nb4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
    rails = {}
    for (x, z), (a, b) in info.items():
        top = roof_y(a, b)
        stair = a < STAIR_A and a >= LOW_WING_A and b > 7.0 and b <= MAIN_B + 0.2
        outer = [d for d in nb4 if (x + d[0], z + d[1]) not in ins]
        w.put(x, GROUND, z, "birch_planks")
        if outer:
            # which face: sea (west, b high), quay (east, b low), ends
            face_t = a if any(abs(d[0]) for d in outer) else b
            west = b > 6.5
            for y in range(WALL_Y0, top):
                upper = y > SLAB1
                if stair:
                    st = "glass" if y > ROOF_LOW - 1 else "oak_planks"
                elif not upper:
                    if west:
                        win = y < SLAB1 - 1 and int(face_t) % 5 in (1, 2, 3)
                    else:
                        win = y in (GROUND + 2, GROUND + 3) and int(face_t) % 8 in (2, 3, 4)
                    st = "black_stained_glass" if win else "oak_planks"
                else:
                    win = y in (SLAB1 + 1, SLAB1 + 2) and int(face_t) % 6 in (1, 2, 3)
                    st = "black_stained_glass" if win else "oak_planks"
                w.put(x, y, z, st)
            # entrances: quay side and the deck side
            if (not west and 29.0 <= a < 31.0) or (west and 49.0 <= a < 51.0) or (west and a < 0 and b > 9):
                for y in (GROUND + 1, GROUND + 2):
                    w.put(x, y, z, 0)
            rails[(x, z)] = top + 1
        else:
            for y in range(WALL_Y0, top):
                if y == SLAB1 and top > SLAB1 + 1:
                    w.put(x, y, z, "birch_planks")
                elif y in (SLAB1 - 1, top - 1) and (x + z) % 5 == 0:
                    w.put(x, y, z, "light[level=15,waterlogged=false]")
        w.put(x, top, z, "glass" if stair else "spruce_planks")
    # roof railings (each roof level's edges), stairs/terrace edges where the roof steps down
    by_y = {}
    for (x, z), y in rails.items():
        by_y.setdefault(y, set()).add((x, z))
    for (x, z), (a, b) in info.items():
        t = roof_y(a, b)
        for d in nb4:
            n = (x + d[0], z + d[1])
            if n in info and roof_y(*info[n]) < t - 1:
                by_y.setdefault(t + 1, set()).add((x, z))
    for y, cells in by_y.items():
        w.rail(cells, y)
    # rooftop flues (galvanised steel) and a pergola along the sea side of the main roof
    for a, b in FLUES:
        p = _AO + a * _AU + b * _AV
        for y in range(ROOF_MAIN + 1, ROOF_MAIN + 4):
            w.put(int(math.floor(p[0])), y, int(math.floor(p[1])), "iron_block")
    for a in np.arange(STAIR_A + 1, 60.0, 3.0):
        p = _AO + a * _AU + 11.5 * _AV
        x, z = int(math.floor(p[0])), int(math.floor(p[1]))
        if (x, z) in info and roof_y(*info[(x, z)]) == ROOF_MAIN:
            for y in (ROOF_MAIN + 1, ROOF_MAIN + 2):
                w.put(x, y, z, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            w.put(x, ROOF_MAIN + 3, z, "spruce_slab[type=bottom,waterlogged=false]")
    return dict(footprint_cells=len(info), roof_main_y=ROOF_MAIN, roof_low_y=ROOF_LOW)
