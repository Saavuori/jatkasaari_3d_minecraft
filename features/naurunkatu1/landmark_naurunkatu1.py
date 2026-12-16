"""Asunto Oy Helsingin Merenranta (Naurunkatu 1 / Melkinlaituri 2 / Tongankuja 4, Jätkäsaari), by hand.

Hitas block of flats by the City of Helsinki housing production (ATT), architects Kirsi Korhonen &
Mika Penttinen, completed 28 May 2026: 79 flats, stairwells A, B, C, 4-6 storeys, brick facades in
three tones, winter gardens with narrow cantilevered concrete balconies towards the streets, a
two-storey gate passage on Naurunkatu, a 4-storey wing of stacked maisonettes along Tongankuja with
glazed loggias to the courtyard, and a shared block courtyard. Sources and measurements:
data/work/naurunkatu1.md.

Call once per tile, after the generic buildings, trees and park (so it has the last word on its own
cells), e.g. from landmarks.build_landmarks:    landmark_naurunkatu1.build_naurunkatu1(ctx)
or directly:    landmark_naurunkatu1.build(G, P, ytop)
It builds only when the tile grid holds the whole site (any tile whose core touches it does, thanks to the
192 m margin) and otherwise returns dict(name, notes=["outside this tile grid"]) without changing anything.

G is the tile grid [x, z, y] (uint8 palette ids), P the blocks.Palette, ytop the terrain top. Grid
coordinates come from config (set_grid per tile). Everything is computed in a local frame of the
building, so the result is the same whichever tile holds it:
    a = metres along the Naurunkatu facade from the south corner towards north-west
    b = metres along the Melkinlaituri facade from the south corner towards north-east
The building stands at ~43.6 degrees to the world axes, so its walls are block staircases.
"""
import zlib

import numpy as np

import config as C

# ------------------------------------------------------------------ frame and constants
# South corner (Naurunkatu x Melkinlaituri) and the two street corners of the register footprint
# (kartta.hel.fi building register, building 104141663F, EPSG:3879).
_O = np.array([25495012.9265417, 6670919.33801335])
_NW = np.array([25494964.4687944, 6670965.21243358])     # Naurunkatu x Tongankuja corner
_U = (_NW - _O) / np.linalg.norm(_NW - _O)               # +a: towards north-west along Naurunkatu
_V = np.array([_U[1], -_U[0]])                           # +b: towards north-east along Melkinlaituri

GB = 65            # ground-floor slab y: DEM 2021 gives 2.5-2.9 m N2000 around the site -> 62 + 3
STOREY0 = 4        # ground storey 4 blocks (3.25 m + slab), the others 3 (3.05 m floor to floor)
STOREY = 3

LIGHT, MID, DARK = "diorite", "stone_bricks", "deepslate_bricks"   # brick tones, see the note
ROOF = "gray_concrete"
FLOOR = "birch_planks"
INWALL = "white_concrete"
CORE_FLOOR = "polished_andesite"
PAVING = "polished_andesite"

# Masses: name, a0, a1, b0, b1, storeys, facade block per side (a0 = Melkinlaituri side / -a,
# a1 = +a, b0 = Naurunkatu side / -b, b1 = +b). Register footprint: Naurunkatu wing a 0-66.7 x
# b 0-15.1, Melkinlaituri wing a 0-15.1 x b 0-52.05, Tongankuja wing a 51.6-62.9 x b 15.1-37.2 with
# a 2.4 m dark end bay. Section breaks from the elevations and the site plan.
MASSES = [
    ("corner", 0.0, 15.1, 0.0, 19.0, 6, dict(a0=LIGHT, a1=LIGHT, b0=LIGHT, b1=LIGHT)),   # B
    ("mid", 15.1, 34.0, 0.0, 15.1, 5, dict(a0=LIGHT, a1=LIGHT, b0=MID, b1=LIGHT)),       # B
    ("gate", 34.0, 39.2, 0.0, 15.1, 4, dict(a0=DARK, a1=DARK, b0=DARK, b1=DARK)),        # passage
    ("nw", 39.2, 66.7, 0.0, 15.1, 5, dict(a0=DARK, a1=DARK, b0=DARK, b1=DARK)),          # C
    ("ivw", 51.6, 62.9, 15.1, 37.2, 4, dict(a0=LIGHT, a1=MID, b0=LIGHT, b1=LIGHT)),      # C maisonettes
    ("bump", 49.2, 54.5, 37.2, 39.6, 3, dict(a0=DARK, a1=DARK, b0=DARK, b1=DARK)),
    ("narrow", 0.0, 15.1, 19.0, 28.7, 5, dict(a0=DARK, a1=DARK, b0=DARK, b1=DARK)),      # A
    ("awing", 0.0, 15.1, 28.7, 52.05, 6, dict(a0=MID, a1=MID, b0=MID, b1=MID)),          # A
]
MI = {m[0]: i for i, m in enumerate(MASSES)}
NAME = "Asunto Oy Helsingin Merenranta (Naurunkatu 1)"
PASSAGE = (34.0, 39.2, 2)      # gate: a range, storeys of the open passage (ground + 2nd floor)

# Facade openings per (mass, side): (t0, t1, kind, storeys or None = all). t = b on a-sides, a on
# b-sides. kinds: big = winter-garden glazing (full height on the ground floor), win = window,
# door = entrance (ground floor), tall = double-height window (storeys 2-3 merged), loggia = glazed
# recessed balcony bay. Measured from the 1:200 elevations (6.5-13 px/m) and the site plan.
ALL = None
OPENINGS = {
    # --- Naurunkatu (b0), t = a
    ("corner", "b0"): [(2.5, 3.3, "win", ALL), (5.2, 7.9, "win", ALL), (9.4, 13.6, "big", ALL)],
    ("mid", "b0"): [(16.6, 20.8, "big", ALL), (23.1, 27.3, "big", ALL), (28.5, 32.7, "big", ALL)],
    ("gate", "b0"): [(34.6, 38.8, "win", (2, 3))],
    ("nw", "b0"): [(40.7, 44.9, "big", ALL), (47.8, 52.0, "big", range(1, 9)), (49.9, 52.0, "big", (0,)),
                   (47.9, 49.5, "door", (0,)),
                   (54.7, 58.9, "big", ALL), (61.3, 65.5, "big", ALL)],
    # --- Melkinlaituri (a0), t = b
    ("corner", "a0"): [(4.2, 8.3, "big", ALL), (9.8, 10.8, "win", ALL), (12.5, 16.3, "big", range(1, 9)),
                       (14.6, 16.3, "big", (0,)), (12.7, 14.3, "door", (0,)), (17.0, 18.2, "win", ALL)],
    ("narrow", "a0"): [(19.7, 23.9, "big", ALL), (25.4, 28.4, "big", ALL)],
    ("awing", "a0"): [(31.8, 35.8, "big", ALL), (38.0, 41.9, "big", range(1, 9)), (40.4, 41.9, "big", (0,)),
                      (38.4, 40.0, "door", (0,)), (45.8, 49.8, "big", ALL)],
    # --- Tongankuja end of the Naurunkatu wing (a1), t = b
    ("nw", "a1"): [(2.6, 4.6, "win", ALL), (6.8, 7.9, "win", ALL), (9.0, 10.2, "win", ALL),
                   (11.7, 12.8, "win", ALL)],
    # --- Tongankuja wing street side (a1): yard doors D-G, small windows, double-height windows
    ("ivw", "a1"): [(16.2, 17.4, "door", (0,)), (21.7, 22.9, "door", (0,)), (27.2, 28.4, "door", (0,)),
                    (32.7, 33.9, "door", (0,)),
                    (18.4, 19.8, "win", (0, 1)), (23.9, 25.3, "win", (0, 1)), (29.4, 30.8, "win", (0, 1)),
                    (34.9, 36.3, "win", (0, 1)),
                    (15.8, 17.7, "tall", (2,)), (21.1, 23.1, "tall", (2,)), (26.3, 28.2, "tall", (2,)),
                    (31.6, 33.5, "tall", (2,)),
                    (19.0, 19.6, "win", (2, 3)), (24.2, 24.8, "win", (2, 3)), (29.5, 30.1, "win", (2, 3)),
                    (34.7, 35.3, "win", (2, 3))],
    # --- courtyard faces
    ("mid", "b1"): [(15.7, 17.3, "door", (0,)), (19.2, 20.8, "win", ALL), (22.7, 24.3, "win", ALL),
                    (26.2, 27.8, "win", ALL), (29.7, 31.3, "win", ALL), (32.3, 33.3, "win", ALL),
                    (15.9, 17.1, "win", range(1, 9))],
    ("gate", "b1"): [(35.2, 38.2, "win", (2, 3))],
    ("nw", "b1"): [(40.2, 41.8, "win", ALL), (43.0, 44.6, "win", ALL), (47.1, 48.7, "door", (0,)),
                   (47.3, 48.5, "win", range(1, 9)), (49.6, 51.0, "win", ALL), (64.1, 65.5, "win", ALL)],
    ("corner", "a1"): [(16.6, 18.2, "win", ALL)],
    ("narrow", "a1"): [(19.8, 21.6, "win", ALL), (22.6, 24.4, "win", ALL), (25.6, 27.4, "win", ALL)],
    ("awing", "a1"): [(29.5, 31.1, "win", ALL), (32.4, 34.0, "win", ALL), (35.3, 36.9, "win", ALL),
                      (38.2, 38.9, "win", ALL), (40.6, 42.2, "door", (0,)), (40.8, 42.0, "win", range(1, 9)),
                      (43.4, 45.0, "win", ALL), (46.3, 47.9, "win", ALL), (49.2, 50.8, "win", ALL)],
    ("ivw", "a0"): [(16.1, 20.4, "loggia", ALL), (21.4, 25.8, "loggia", ALL), (26.8, 31.2, "loggia", ALL),
                    (32.2, 36.4, "loggia", ALL)],
    ("ivw", "b1"): [(56.0, 57.5, "win", ALL), (59.5, 61.0, "win", ALL)],
    ("bump", "a0"): [(37.8, 39.0, "win", ALL)],
    ("bump", "b1"): [(50.5, 53.0, "win", ALL)],
}

# Street balconies: (mass, side, t0, t1). Narrow cantilevered concrete slabs in front of the winter
# gardens on every storey above the ground floor, steel-bar railings, slim steel posts at the outer
# corners (listing photo "naurunkadulta"). Depth 1.5 m.
BAL_DEPTH = 1.5
BALCONIES = [
    ("corner", "b0", 9.0, 14.0), ("mid", "b0", 16.2, 21.2), ("mid", "b0", 22.8, 33.0),
    ("nw", "b0", 40.3, 45.3), ("nw", "b0", 47.4, 52.4), ("nw", "b0", 54.3, 59.3), ("nw", "b0", 60.9, 65.9),
    ("corner", "a0", 3.8, 8.7), ("corner", "a0", 12.1, 16.7), ("narrow", "a0", 19.3, 28.6),
    ("awing", "a0", 31.4, 42.3), ("awing", "a0", 45.4, 50.2),
]

# Stair cores (local centre, storeys) and the lobby path street door -> core -> courtyard door.
CORES = {
    "A": dict(c=(7.5, 40.5), n=6, path=[(0.0, 39.2), (7.5, 40.5), (15.1, 41.4)]),
    "B": dict(c=(8.0, 11.0), n=6, path=[(0.0, 13.5), (8.0, 11.0), (16.5, 15.1)]),
    "C": dict(c=(48.3, 7.5), n=5, path=[(48.7, 0.0), (48.3, 7.5), (47.9, 15.1)]),
}

# Interior partitions: (axis, coordinate, (lo, hi) along the other axis). Apartment party walls and
# the spine wall between street- and courtyard-side flats. 79 flats of 44-139 m2 (price list).
PARTITIONS = [
    ("b", 7.5, (15.1, 66.7)), ("a", 7.5, (19.0, 52.05)),                 # spines
    ("a", 15.1, (0.0, 15.1)), ("a", 24.5, (0.0, 15.1)), ("a", 44.2, (0.0, 15.1)),
    ("a", 53.5, (0.0, 15.1)), ("a", 60.0, (0.0, 15.1)),
    ("b", 19.0, (0.0, 15.1)), ("b", 28.7, (0.0, 15.1)), ("b", 35.0, (0.0, 15.1)), ("b", 46.0, (0.0, 15.1)),
    ("b", 20.6, (51.6, 62.9)), ("b", 26.1, (51.6, 62.9)), ("b", 31.6, (51.6, 62.9)),   # maisonettes
]

# Shared block courtyard (site plan of the sales brochure, registered to the footprint). Local
# polygon, minus the neighbouring Melkinlaituri 4 (register), which is left untouched.
COURT = [(15.1, 15.1), (51.6, 15.1), (51.6, 37.2), (49.2, 37.2), (49.2, 39.6), (56.0, 39.6),
         (56.0, 42.0), (46.5, 80.5), (45.1, 82.4), (15.1, 76.7)]
NEIGHBOUR = [(42.5, 96.0), (45.1, 82.4), (15.1, 76.7), (15.1, 52.05), (0.1, 52.05), (0.1, 89.5),
             (21.4, 92.2), (24.2, 92.6)]                                    # Melkinlaituri 4
YARDS = (62.9, 66.7, 15.1, 37.2)            # private yards of the maisonettes D-G (Tongankuja side)
MAIN_PATH = [(56.0, 46.5), (51.0, 48.5), (47.0, 51.5), (44.5, 56.5), (41.5, 60.5), (37.5, 62.0),
             (33.5, 63.0), (30.5, 66.5), (29.0, 71.0), (28.0, 77.0)]
BRANCH_PATH = [(44.5, 56.5), (46.5, 60.0), (47.0, 64.0)]
STONE_PATHS = [
    [(39.5, 31.0), (37.0, 35.0), (35.5, 39.5), (34.5, 45.0), (33.5, 50.5), (32.5, 56.0), (32.0, 60.5)],
    [(38.5, 31.5), (34.0, 31.0), (29.0, 30.5), (24.5, 30.5), (21.5, 31.0)],
    [(28.0, 24.0), (27.0, 30.0), (26.5, 36.0), (26.0, 41.5), (25.0, 46.0)],
]
SAND = [((40.0, 46.0), (40.5, 45.5)), ((24.0, 30.0), (61.5, 68.5))]        # sandpit, playground
LAWNS = [((29.0, 35.0), (42.5, 52.0)), ((34.0, 41.0), (47.0, 54.0)), ((19.0, 23.5), (33.0, 58.0))]
TREES = [(43.0, 23.5), (43.5, 28.5), (37.5, 24.0), (39.3, 28.5), (33.0, 25.5), (28.6, 29.5),
         (25.5, 26.5), (24.3, 30.5), (43.0, 36.5), (41.8, 39.2), (33.0, 46.5), (52.5, 45.0),
         (51.0, 52.0), (49.8, 55.0), (49.5, 58.5), (39.9, 51.5), (38.0, 55.3), (34.3, 57.7),
         (32.4, 60.3), (39.3, 71.5), (23.6, 57.7), (23.0, 65.3), (26.0, 69.5), (23.0, 36.5),
         (23.0, 44.0), (24.3, 49.0), (36.0, 75.0), (20.5, 72.0)]
SHRUBS = [((36.0, 44.0), (21.0, 30.0)), ((22.0, 28.0), (52.0, 60.0)), ((44.0, 50.0), (40.0, 46.0)),
          ((36.0, 42.0), (56.0, 61.0)), ((20.0, 26.0), (22.0, 29.0))]
BENCHES = [((30.0, 45.5), "b0"), ((36.5, 60.0), "a1"), ((28.5, 70.0), "a0"), ((41.0, 33.0), "b1"),
           ((46.0, 53.0), "a0"), ((20.0, 40.0), "a1")]
LAMPS = [(45.5, 50.0), (35.0, 62.5), (29.5, 74.0), (33.5, 38.0), (22.0, 46.0), (44.0, 20.0)]


# ------------------------------------------------------------------ geometry helpers
def _local(x, z):
    """Grid cell centres -> local (a, b)."""
    e = C.E0 + np.asarray(x) + 0.5 - _O[0]
    n = C.N0 - (np.asarray(z) + 0.5) - _O[1]
    return e * _U[0] + n * _U[1], e * _V[0] + n * _V[1]


def _grid(a, b):
    """Local (a, b) -> grid cell (x, z)."""
    e = _O[0] + a * _U[0] + b * _V[0]
    n = _O[1] + a * _U[1] + b * _V[1]
    return int(np.floor(e - C.E0)), int(np.floor(C.N0 - n))


def _dir(da, db):
    """Local direction -> grid unit vector (dx, dz) along the closest world axis."""
    de = da * _U[0] + db * _V[0]
    dn = da * _U[1] + db * _V[1]
    return (int(np.sign(de)), 0) if abs(de) >= abs(dn) else (0, int(-np.sign(dn)))


def _in_poly(a, b, poly):
    """Even-odd point in polygon, vectorised."""
    inside = np.zeros(np.shape(a), bool)
    n = len(poly)
    for i in range(n):
        (a1, b1), (a2, b2) = poly[i], poly[(i + 1) % n]
        cond = (b1 > b) != (b2 > b)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (a2 - a1) * (b - b1) / (b2 - b1 + 1e-12) + a1
        inside ^= cond & (a < at)
    return inside


def _dist_polyline(a, b, pts):
    d = np.full(np.shape(a), 1e9)
    for (a1, b1), (a2, b2) in zip(pts[:-1], pts[1:]):
        va, vb = a2 - a1, b2 - b1
        t = np.clip(((a - a1) * va + (b - b1) * vb) / (va * va + vb * vb), 0, 1)
        d = np.minimum(d, np.hypot(a - (a1 + t * va), b - (b1 + t * vb)))
    return d


def _levels(n):
    """Slab y offsets above GB for n storeys; the last one is the roof slab."""
    return [0] + [STOREY0 + STOREY * k for k in range(n)]


def _h01(*k):
    return (zlib.crc32(repr(k).encode()) & 0xFFFF) / 0xFFFF


FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


# ------------------------------------------------------------------ main
def build_naurunkatu1(ctx):
    """landmarks.build_landmarks entry: same as build(ctx["G"], ctx["P"], ctx["ytop"])."""
    return build(ctx["G"], ctx["P"], ctx["ytop"])


def build(G, P, ytop):
    W, D, H = G.shape
    # building + courtyard extent in grid coordinates (with a margin for balconies and the yard)
    corners = [_grid(a, b) for a in (-6, 72) for b in (-6, 86)]
    xs, zs = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1 = min(xs), max(xs) + 1
    z0, z1 = min(zs), max(zs) + 1
    # all or nothing: build only in a tile grid that holds the whole site (the core + 192 m margin of
    # any tile whose core touches it does), never a cut-off part
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return dict(name=NAME, notes=["outside this tile grid"])
    gx, gz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    A, B = _local(gx, gz)
    nx, nz = gx.shape

    # mass id per column (-1 = none)
    mid = np.full((nx, nz), -1, np.int16)
    for i, (_, a0, a1, b0, b1, _, _) in enumerate(MASSES):
        m = (A >= a0) & (A < a1) & (B >= b0) & (B < b1) & (mid < 0)
        mid[m] = i
    nstore = np.array([m[5] for m in MASSES])
    top = np.where(mid >= 0, GB + np.array([_levels(n)[-1] for n in nstore])[np.maximum(mid, 0)], -1)
    neigh = _in_poly(A, B, NEIGHBOUR)
    court = _in_poly(A, B, COURT) & (mid < 0) & ~neigh
    bld = mid >= 0
    passage = (mid == MI["gate"]) & (A >= PASSAGE[0] + 0.25) & (A < PASSAGE[1] - 0.25)
    pass_top = GB + _levels(4)[PASSAGE[2]] - 1               # open up to here

    ids = {}

    def bid(s):
        if s not in ids:
            ids[s] = P(s)
        return ids[s]

    AIR = 0
    sub = G[x0:x1, z0:z1]          # view

    # ---------------------------------------------------------- 1. clear
    near = np.zeros_like(bld)
    for a0, a1, b0, b1 in [(m[1], m[2], m[3], m[4]) for m in MASSES]:
        near |= (A >= a0 - 3) & (A < a1 + 3) & (B >= b0 - 3) & (B < b1 + 3)
    clear = (bld | near | court | ((A >= YARDS[0]) & (A < YARDS[1] + 0.5) & (B >= YARDS[2]) & (B < YARDS[3])))
    clear &= ~neigh
    cx, cz = np.nonzero(clear)
    for x, z in zip(cx, cz):
        col = sub[x, z]
        if bld[x, z] or court[x, z]:
            ground = GB
            col[GB + 1:] = AIR
            yt = int(ytop[x + x0, z + z0])
            if yt < GB:
                col[yt + 1:GB + 1] = bid("dirt")
        else:
            yt = max(int(ytop[x + x0, z + z0]), GB) if bld[x, z] else int(ytop[x + x0, z + z0])
            col[yt + 1:] = AIR

    # ---------------------------------------------------------- 2. shell: slabs, walls, windows
    def solid(x, z, y):
        """Building volume at (x, z, y) in sub coordinates (outside the view: not building)."""
        if not (0 <= x < nx and 0 <= z < nz) or not bld[x, z]:
            return False
        if y > top[x, z] or y <= GB - 1:
            return False
        if passage[x, z] and GB < y <= pass_top:
            return False
        return True

    glass = bid("glass")
    light = bid("light[level=13,waterlogged=false]")
    roofb = bid(ROOF)
    floor = bid(FLOOR)
    loggia_floor = bid("smooth_stone")
    bars0 = "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"
    bars_cells = []
    door_cells = []
    bx, bz = np.nonzero(bld)
    for x, z in zip(bx, bz):
        m = int(mid[x, z])
        name, a0, a1, b0, b1, n, mats = MASSES[m]
        lv = _levels(n)
        a, b = A[x, z], B[x, z]
        col = sub[x, z]
        ytopc = int(top[x, z])
        dist = {"a0": a - a0, "a1": a1 - a, "b0": b - b0, "b1": b1 - b}
        wx, wz = x + x0 + C.GX0, z + z0 + C.GZ0
        for y in range(GB, ytopc + 1):
            rel_y = y - GB
            k = max(i for i in range(len(lv)) if lv[i] <= rel_y)      # storey index (n = roof)
            rel = rel_y - lv[k]
            exposed = [d for d in NB4 if not solid(x + d[0], z + d[1], y)]
            if passage[x, z] and GB < y <= pass_top:
                continue                                              # open passage
            if y == GB and passage[x, z]:
                col[y] = bid(PAVING)
                continue
            if not exposed:
                if rel == 0:
                    col[y] = roofb if k == n else floor
                continue
            # facade side: nearest mass edge among exposed directions
            side = min(dist, key=dist.get)
            t = b if side[0] == "a" else a
            blk = bid(mats[side])
            if k == n:                       # roof slab edge
                col[y] = blk
                continue
            col[y] = blk
            hs = (lv[k + 1] - lv[k]) if k < n else 0
            for (t0, t1, kind, st) in OPENINGS.get((name, side), []):
                if not (t0 <= t <= t1):
                    continue
                if kind == "tall":
                    ok = (k == st[0] and rel >= 1) or (k == st[0] + 1 and rel <= 2)
                    if ok:
                        col[y] = glass
                    continue
                if st is not None and k not in st:
                    continue
                if kind == "loggia":
                    continue                 # handled below
                if kind == "door":
                    if rel in (1, 2):
                        door_cells.append((x, z, y, rel, exposed, side, t, (t0 + t1) / 2))
                        col[y] = glass
                    elif rel == 3:
                        col[y] = glass
                    continue
                top_rel = (hs - 1) if (kind == "big" and k == 0) else 2
                if 1 <= rel <= top_rel:
                    col[y] = glass
        # IV wing loggias (courtyard side): recessed glazed balconies, storeys 1-3; glazed ground floor
        if name == "ivw":
            d_in = a - a0
            bays = OPENINGS[("ivw", "a0")]
            if d_in < 2.6 and not any(t0 <= b <= t1 for (t0, t1, _, _) in bays):
                for k in range(1, n):               # brick piers between the loggias
                    yb = GB + lv[k]
                    col[yb + 1:GB + lv[k + 1]] = bid(LIGHT)
            for (t0, t1, kind, st) in bays:
                if not (t0 <= b <= t1) or d_in >= 4.1:
                    continue
                for k in range(n):
                    yb = GB + lv[k]
                    hs = lv[k + 1] - lv[k]
                    if k == 0:
                        if d_in < 1.45:
                            for r in range(1, hs):
                                col[yb + r] = glass
                        continue
                    if d_in < 1.45:
                        col[yb] = loggia_floor
                        col[yb + 1] = bid(bars0)
                        bars_cells.append((x, z, yb + 1))
                        col[yb + 2] = glass
                    elif d_in < 2.6:
                        col[yb] = loggia_floor
                        col[yb + 1:yb + hs] = AIR
                    else:
                        col[yb + 1:yb + hs] = glass if (t0 + 0.6 <= b <= t1 - 0.6) else bid(LIGHT)
            # double-height living rooms of the upper maisonettes: no slab behind the tall windows
            if a > a1 - 3.2 and any(t0 - 0.3 <= b <= t1 + 0.3 for (t0, t1, kd, _) in OPENINGS[("ivw", "a1")]
                                    if kd == "tall"):
                y = GB + lv[3]
                if col[y] == floor:
                    col[y] = AIR
        # parapet + metal flashing on top
        y = ytopc + 1
        if any(not solid(x + d[0], z + d[1], y - 1) or (0 <= x + d[0] < nx and 0 <= z + d[1] < nz and
               bld[x + d[0], z + d[1]] and top[x + d[0], z + d[1]] < ytopc) for d in NB4):
            side = min({"a0": a - a0, "a1": a1 - a, "b0": b - b0, "b1": b1 - b}.items(), key=lambda kv: kv[1])[0]
            col[y] = bid(mats[side])
            col[y + 1] = bid("smooth_stone_slab[type=bottom,waterlogged=false]")
        # ceiling lights in the flats (same world pattern as the generic builder)
        if wx % 6 == 3 and wz % 6 == 3 and not passage[x, z]:
            for k in range(n):
                y = GB + lv[k + 1] - 1
                if col[y] == AIR:
                    col[y] = light

    # ---------------------------------------------------------- 3. partitions
    inwall = bid(INWALL)
    for axis, c, (lo, hi) in PARTITIONS:
        u_, v_ = (A, B) if axis == "a" else (B, A)
        band = bld & (np.abs(u_ - c) < 0.73) & (v_ >= lo) & (v_ < hi) & ~passage
        for x, z in zip(*np.nonzero(band)):
            m = MASSES[int(mid[x, z])]
            lv = _levels(m[5])
            along = float(v_[x, z])
            col = sub[x, z]
            for k in range(m[5]):
                ybase = GB + lv[k]
                for y in range(ybase + 1, GB + lv[k + 1]):
                    if col[y] in (AIR, light):
                        door = (along % 6.0) < 1.0 and y - ybase <= 2
                        col[y] = AIR if door else inwall

    # ---------------------------------------------------------- 4. stair cores and lobbies
    stairs_at = {}
    for key, cs in CORES.items():
        # lobby: ground floor along the path from the street door to the courtyard door
        dpath = _dist_polyline(A, B, cs["path"])
        lob = bld & (dpath < 1.3)
        for x, z in zip(*np.nonzero(lob)):
            col = sub[x, z]
            col[GB] = bid(CORE_FLOOR)
            for y in range(GB + 1, GB + STOREY0):
                if col[y] == inwall:
                    col[y] = AIR
        gxc, gzc = _grid(*cs["c"])
        cxs, czs = gxc - x0 - 3, gzc - z0 - 1          # shaft interior: x cxs..cxs+5, z czs..czs+1
        lv = _levels(cs["n"])
        ylv = [GB + v for v in lv]
        if not (0 <= cxs - 1 and cxs + 7 <= nx and 0 <= czs - 1 and czs + 3 <= nz):
            continue
        for xx in range(cxs - 1, cxs + 7):
            for zz in range(czs - 1, czs + 3):
                col = sub[xx, zz]
                wall = xx in (cxs - 1, cxs + 6) or zz in (czs - 1, czs + 2)
                for y in range(GB + 1, ylv[-1]):
                    if wall:
                        col[y] = inwall
                    else:
                        col[y] = AIR
                if not wall:
                    col[GB] = bid(CORE_FLOOR)
        # flights: alternate sides and directions, landings at both ends
        for k in range(len(lv) - 2):
            f, f2 = ylv[k], ylv[k + 1]
            h = f2 - f
            side = k % 2
            d = 1 if k % 2 == 0 else -1
            start = 1 if d > 0 else 4
            zz = czs + side
            facing = FACING[(d, 0)]
            for j in range(h - 1):
                xx = cxs + start + d * j
                sub[xx, zz, f + 1 + j] = bid(f"stone_brick_stairs[facing={facing},half=bottom,"
                                             f"shape=straight,waterlogged=false]")
                for yy in range(f + 2 + j, f + 5 + j):
                    if yy < f2 and sub[xx, zz, yy] != AIR:
                        sub[xx, zz, yy] = AIR
            land = range(start + d * (h - 1), 6) if d > 0 else range(0, start + d * (h - 1) + 1)
            for li in land:
                for s2 in (0, 1):
                    sub[cxs + li, czs + s2, f2] = bid(CORE_FLOOR)
            # doorway from the landing through the end wall
            endx = cxs + 6 if d > 0 else cxs - 1
            for s2 in (0, 1):
                sub[endx, czs + s2, f2 + 1:f2 + 3] = AIR
        # ground floor: doorway at the start end
        for s2 in (0, 1):
            sub[cxs - 1, czs + s2, GB + 1:GB + 3] = AIR
        # roof hatch box
        for xx in range(cxs, cxs + 3):
            for zz in range(czs, czs + 2):
                sub[xx, zz, ylv[-1] + 1:ylv[-1] + 3] = bid(ROOF)
        stairs_at[key] = (cxs + x0 + C.GX0, czs + z0 + C.GZ0)

    # ---------------------------------------------------------- 5. doors
    seen = {}
    for (x, z, y, rel, exposed, side, t, tc) in door_cells:
        key = (side, round(tc, 1), y - rel)
        if key in seen and seen[key][0] <= abs(t - tc):
            continue
        seen[key] = (abs(t - tc), x, z, y - rel, exposed, side)
    for (_, x, z, yb, exposed, side) in seen.values():
        n_a, n_b = {"a0": (-1, 0), "a1": (1, 0), "b0": (0, -1), "b1": (0, 1)}[side]
        d = _dir(n_a, n_b)
        if d not in exposed:
            d = exposed[0]
        f = FACING[d]
        sub[x, z, yb + 1] = bid(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
        sub[x, z, yb + 2] = bid(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")
        # keep the way in open
        ix, iz = x - d[0], z - d[1]
        if 0 <= ix < nx and 0 <= iz < nz and bld[ix, iz]:
            for yy in (yb + 1, yb + 2):
                if sub[ix, iz, yy] not in (AIR,) and sub[ix, iz, yy] != glass:
                    sub[ix, iz, yy] = AIR

    # ---------------------------------------------------------- 6. street balconies
    slab_top = bid("smooth_stone_slab[type=top,waterlogged=false]")
    for (name, side, t0, t1) in BALCONIES:
        _, a0, a1, b0, b1, n, _ = MASSES[MI[name]]
        lv = _levels(n)
        dd = {"a0": a0 - A, "a1": A - a1, "b0": b0 - B, "b1": B - b1}[side]
        tt = B if side[0] == "a" else A
        cells = (dd > 0) & (dd <= BAL_DEPTH) & (tt >= t0) & (tt <= t1) & ~bld
        if not cells.any():
            continue
        ring = np.zeros_like(cells)
        for dx, dz in NB4:
            sh = np.zeros_like(cells)
            xs_ = slice(max(dx, 0), nx + min(dx, 0))
            xd_ = slice(max(-dx, 0), nx + min(-dx, 0))
            zs_ = slice(max(dz, 0), nz + min(dz, 0))
            zd_ = slice(max(-dz, 0), nz + min(-dz, 0))
            sh[xd_, zd_] = ~(cells | bld)[xs_, zs_]
            ring |= cells & sh
        # posts at the two outer corners
        cand = np.argwhere(cells & (dd > BAL_DEPTH - 1.0))
        posts = []
        if len(cand):
            tv = tt[cand[:, 0], cand[:, 1]]
            posts = [tuple(cand[int(np.argmin(tv))]), tuple(cand[int(np.argmax(tv))])]
        for k in range(1, n):
            y = GB + lv[k]
            for x, z in zip(*np.nonzero(cells)):
                sub[x, z, y] = slab_top
                if ring[x, z]:
                    sub[x, z, y + 1] = bid(bars0)
                    bars_cells.append((x, z, y + 1))
        ytop_bal = GB + lv[n - 1]
        for (x, z) in posts:
            for y in range(GB + 1, ytop_bal):
                if sub[x, z, y] == AIR:
                    sub[x, z, y] = bid(bars0)
                    bars_cells.append((x, z, y))

    # iron bars: connect to neighbouring bars and walls
    bars_ids = set()
    for x, z, y in bars_cells:
        if sub[x, z, y] == ids.get(bars0):
            bars_ids.add((x, z, y))
    nonconn = {AIR, glass, slab_top, light}
    for (x, z, y) in bars_ids:
        con = {}
        for (dx, dz), nm in (((1, 0), "east"), ((-1, 0), "west"), ((0, 1), "south"), ((0, -1), "north")):
            xx, zz = x + dx, z + dz
            ok = False
            if 0 <= xx < nx and 0 <= zz < nz:
                v = int(sub[xx, zz, y])
                ok = (xx, zz, y) in bars_ids or (v not in nonconn and P.states[v].split("[")[0] in
                                                 {"minecraft:" + s for s in (LIGHT, MID, DARK)})
            con[nm] = "true" if ok else "false"
        sub[x, z, y] = bid(f"iron_bars[east={con['east']},north={con['north']},south={con['south']},"
                           f"waterlogged=false,west={con['west']}]")

    # ---------------------------------------------------------- 7. roof: solar panels
    panel = bid("polished_deepslate_slab[type=bottom,waterlogged=false]")
    for x, z in zip(*np.nonzero(bld)):
        name, a0, a1, b0, b1, n, _ = MASSES[int(mid[x, z])]
        if name in ("gate", "ivw", "bump"):
            continue
        a, b = A[x, z], B[x, z]
        if min(a - a0, a1 - a, b - b0, b1 - b) < 2.2:
            continue
        y = int(top[x, z]) + 1
        if sub[x, z, y] == AIR and (z + z0 + C.GZ0) % 3 != 0:
            sub[x, z, y] = panel

    # ---------------------------------------------------------- 8. courtyard and yards
    _courtyard(sub, A, B, court, bld, bid, x0, z0, nx, nz)

    return dict(name=NAME,
                grid_box=(int(x0), int(z0), int(x1), int(z1)), stairs=stairs_at, palette_new=len(ids))


def _courtyard(sub, A, B, court, bld, bid, x0, z0, nx, nz):
    AIR = 0
    y = GB
    surf = np.full((nx, nz), -1, np.int32)
    grass, mulch = bid("grass_block"), bid("coarse_dirt")
    surf[court] = grass
    for (a0, a1), (b0, b1) in SHRUBS:
        m = court & (A >= a0) & (A < a1) & (B >= b0) & (B < b1)
        surf[m] = bid("moss_block")
    # paving along the building's courtyard faces (fire and maintenance access)
    pave = court & (((B < 19.0) & (A < 51.6)) | ((A < 18.6) & (B < 76.0)) | ((A > 48.0) & (B < 37.5)))
    surf[pave] = bid(PAVING)
    for (a0, a1), (b0, b1) in LAWNS:
        surf[court & (A >= a0) & (A < a1) & (B >= b0) & (B < b1)] = grass
    for (a0, a1), (b0, b1) in SAND:
        surf[court & (A >= a0) & (A < a1) & (B >= b0) & (B < b1)] = bid("sand")
    for pts in STONE_PATHS:
        surf[court & (_dist_polyline(A, B, pts) < 0.7)] = bid("gravel")
    surf[court & (_dist_polyline(A, B, MAIN_PATH) < 1.6)] = bid("smooth_sandstone")
    surf[court & (_dist_polyline(A, B, BRANCH_PATH) < 1.2)] = bid("smooth_sandstone")
    # entrance aprons at the stair doors
    for cs in CORES.values():
        surf[court & (_dist_polyline(A, B, [cs["path"][-1]]) < 2.5)] = bid(PAVING)
    # private yards D-G: lawn with a patio, hedges between them
    yard = ~bld & (A >= YARDS[0]) & (A < YARDS[1] + 0.5) & (B >= YARDS[2]) & (B < YARDS[3])
    surf[yard] = grass
    surf[yard & (A < YARDS[0] + 1.6)] = bid("smooth_stone")
    for x, z in zip(*np.nonzero(surf >= 0)):
        sub[x, z, y] = surf[x, z]
    hedge = bid("oak_leaves[distance=1,persistent=true,waterlogged=false]")
    for x, z in zip(*np.nonzero(yard)):
        a, b = A[x, z], B[x, z]
        if a > YARDS[1] - 0.6 or any(abs(b - c) < 0.5 for c in (20.6, 26.1, 31.6)):
            sub[x, z, y + 1] = hedge

    def put(a, b, dy, state):
        gx, gz = _grid(a, b)
        x, z = gx - x0, gz - z0
        if 0 <= x < nx and 0 <= z < nz and (court[x, z]) and sub[x, z, y + dy] == AIR:
            sub[x, z, y + dy] = bid(state)
            return True
        return False

    def putg(x, z, dy, state):
        if 0 <= x < nx and 0 <= z < nz and court[x, z] and sub[x, z, y + dy] == AIR:
            sub[x, z, y + dy] = bid(state)

    # trees: young birches, maples (oak shape) and a few pines, 5-8 m (courtyard photo, autumn 2026)
    for i, (a, b) in enumerate(TREES):
        h = _h01("tree", i)
        kind = "birch" if h < 0.45 else ("spruce" if h > 0.9 else "oak")
        gx, gz = _grid(a, b)
        x, z = gx - x0, gz - z0
        if not (2 <= x < nx - 2 and 2 <= z < nz - 2) or not court[x, z]:
            continue
        hgt = 5 + int(_h01("th", i) * 3)          # young trees, planted 2025-26
        trunk = 3 if kind != "spruce" else 1
        log = f"{kind}_log[axis=y]"
        leaves = f"{kind}_leaves[distance=1,persistent=true,waterlogged=false]"
        sub[x, z, y] = mulch
        for dy in range(1, hgt):
            sub[x, z, y + dy] = bid(log)
        r = 1 if kind == "birch" or _h01("tr", i) < 0.5 else 2
        for dx in range(-r, r + 1):
            for dz in range(-r, r + 1):
                for dy in range(trunk + 1, hgt + 1):
                    rr = dx * dx + dz * dz
                    lim = (r + 0.3) ** 2 if kind != "spruce" else (0.6 + (hgt - dy) * 0.4) ** 2
                    if rr <= lim and (dy < hgt or rr <= 1):
                        xx, zz = x + dx, z + dz
                        if 0 <= xx < nx and 0 <= zz < nz and not bld[xx, zz] and sub[xx, zz, y + dy] == AIR:
                            sub[xx, zz, y + dy] = bid(leaves)
    # waste shelter (jäteaitaus): timber walls, green roof, open towards the path
    for x, z in zip(*np.nonzero(court & (A >= 43.5) & (A < 47.5) & (B >= 64.0) & (B < 74.5))):
        a, b = A[x, z], B[x, z]
        edge = a < 44.5 or a > 46.5 or b < 65.0 or b > 73.5
        if edge and not (a < 44.5 and 67.5 < b < 71.0):
            for dy in (1, 2):
                sub[x, z, y + dy] = bid("spruce_planks")
        sub[x, z, y + 3] = bid("moss_block")
    # raised garden beds (2 x 3)
    for ia, a in enumerate((35.0, 37.5, 40.0)):
        for b in (64.5, 67.5):
            for x, z in zip(*np.nonzero(court & (A >= a) & (A < a + 1.8) & (B >= b) & (B < b + 2.0))):
                edge = (A[x, z] < a + 0.45) or (A[x, z] > a + 1.35) or (B[x, z] < b + 0.45) or (B[x, z] > b + 1.55)
                sub[x, z, y + 1] = bid("spruce_planks" if edge else "coarse_dirt")
    # playground: timber platform on posts, slide made of stairs, swing near the Tongankuja wing
    for x, z in zip(*np.nonzero(court & (A >= 25.5) & (A < 28.5) & (B >= 63.0) & (B < 66.0))):
        sub[x, z, y + 3] = bid("spruce_slab[type=bottom,waterlogged=false]")
    for (a, b) in ((25.7, 63.2), (28.3, 63.2), (25.7, 65.8), (28.3, 65.8)):
        for dy in (1, 2):
            put(a, b, dy, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
    for j, b in enumerate((66.5, 67.5)):
        put(27.0, b, 2 - j, "smooth_quartz_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]")
    gxa, gza = _grid(46.0, 42.5)
    gxb, gzb = _grid(46.0, 46.5)
    for (gx_, gz_) in ((gxa, gza), (gxb, gzb)):
        for dy in (1, 2, 3):
            putg(gx_ - x0, gz_ - z0, dy, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
    # beam between the posts (straight line of cells at y+4) and two swings
    n_ = max(abs(gxb - gxa), abs(gzb - gza))
    for i in range(n_ + 1):
        xx = gxa + round(i * (gxb - gxa) / max(n_, 1)) - x0
        zz = gza + round(i * (gzb - gza) / max(n_, 1)) - z0
        putg(xx, zz, 4, "spruce_planks")
        if 0 < i < n_ and i % 2 == 1:
            putg(xx, zz, 3, "chain[axis=y,waterlogged=false]")
            putg(xx, zz, 2, "chain[axis=y,waterlogged=false]")
            putg(xx, zz, 1, "spruce_slab[type=top,waterlogged=false]")
    # boulder
    for (a, b, dy) in ((30.0, 44.5, 1), (30.9, 44.5, 1), (30.0, 45.4, 1), (30.9, 45.4, 1), (30.4, 45.0, 2)):
        put(a, b, dy, "andesite" if dy == 1 else "tuff")
    # benches facing the paths, lamp posts
    for (a, b), side in BENCHES:
        n_a, n_b = {"a0": (-1, 0), "a1": (1, 0), "b0": (0, -1), "b1": (0, 1)}[side]
        d = _dir(-n_a, -n_b)
        f = FACING[d]
        for j in (-0.5, 0.5):
            ta, tb = (a + j * n_b, b + j * n_a)
            put(ta, tb, 1, f"spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]")
    for (a, b) in LAMPS:
        gx, gz = _grid(a, b)
        x, z = gx - x0, gz - z0
        if 0 <= x < nx and 0 <= z < nz and court[x, z]:
            for dy in range(1, 5):
                sub[x, z, y + dy] = bid("andesite_wall[east=none,north=none,south=none,up=true,"
                                        "waterlogged=false,west=none]")
            sub[x, z, y + 5] = bid("lantern[hanging=false,waterlogged=false]")
    # entrance canopies over the courtyard doors (steel frame, thin roof)
    for key, cs in CORES.items():
        a_, b_ = cs["path"][-1]
        if key == "A":
            cells = court & (A >= a_) & (A < a_ + 2.2) & (np.abs(B - b_) < 1.6)
        else:
            cells = court & (B >= b_) & (B < b_ + 2.2) & (np.abs(A - a_) < 1.6)
        pts = np.argwhere(cells)
        for x, z in pts:
            sub[x, z, y + 4] = bid("smooth_stone_slab[type=bottom,waterlogged=false]")
        if len(pts):
            far = max(pts, key=lambda p: (A[p[0], p[1]] - a_) ** 2 + (B[p[0], p[1]] - b_) ** 2)
            for dy in (1, 2, 3):
                putg(int(far[0]), int(far[1]), dy, "iron_bars[east=false,north=false,south=false,"
                                                    "waterlogged=false,west=false]")
