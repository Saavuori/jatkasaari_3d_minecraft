"""West Harbour (Länsisatama): West Terminal 2, berths LJ5-LJ8, check-in, marshalling, taxis and buses.

Measured: register footprints (geom.py), quay edges from the model's own sea edge, OSM masts / fences / parking /
bus stops, linkspan and gangway positions from the 2024 orthophoto (0.25 m). Interior layout: guess from published
descriptions (see research.md). No ship: the LJ7 berth is kept free for the separate `megastar` feature.
"""
import math

import numpy as np
import shapely
from shapely.geometry import Polygon

import satama_geom as geom
import satama_kit as K
from satama_kit import Frame

# ------------------------------------------------------------------ fixed geometry (world x, z)
# LJ7 quay: first sea cells fitted from the model (x 934 at z 1770 ... x 838 at z 1950)
E7 = Frame((934.0, 1770.0), (-0.4706, 0.8824), flip=True)  # s along the quay toward the pier tip, t > 0 = sea
LJ8 = [(799.0, 1682.0), (672.0, 1918.0)]             # LJ8 quay (Victoria's berth)
LJ6 = [(995.0, 1733.0), (1129.0, 1484.0)]            # LJ6 quay (rebuilt 2026-2028)
LJ5 = [(1152.0, 1501.0), (1182.0, 1452.0), (1346.0, 1104.0)]
LHBC = [(1137.0, 1889.0), (1404.0, 1390.0)]          # Munkkisaari quay, berths LHC (south) and LHB (north)
LHD = [(1120.0, 1925.0), (1314.0, 2167.0)]           # Hernesaari quay LHD

# LJ7 stern-ramp linkspan (orthophoto 2024): seaward face centre and the landward axis
LJ7_FACE = (957.0, 1764.5)
LJ7_AXIS = (0.4706, -0.8824)                         # from the face into the quay
LJ7_SPAN = Frame(LJ7_FACE, LJ7_AXIS)                 # s = 0 at the face, s > 0 landward; t across (26 m deck)
SPAN_HALF = 13
SPAN_LEN = 16
SPAN_DECK_Y = 65                                     # top block of the deck (quay level)
UPPER_RAMP = (0, 9, 46, 72)       # t0, t1, s where it meets the quay, top block y (level over the lower deck)
SPAN_FACE_S = -2.6                 # the deck reaches the Megastar stern doors (their face at s = -2.7)

# LJ7 passenger gangways (orthophoto: two truss bridges from the east arm, at quay stations s 31 and 137)
# stations = centres of Megastar's starboard passenger doors (feature megastar: deck 7 s 48.8-52, deck 8 s 152.4-155.6
# from its transom at E7 s -12.97); the gangway floors meet the door floors
GANGWAYS = ((37.43, 80, "deck 7"), (141.03, 86, "deck 8"))
FLOOR = 74                                           # departure level floor block (the lounge is ~10 m up)
GW_END_T = 2.9                                       # the telescopic end reaches the hull face (megastar)

# Megastar's hull (feature `megastar`, a landmark that runs after satama): never written. Its quay line runs
# through (941.44, 1758.13) along E7, hull 2 m off it and the transom 1 m off the linkspan face.
_MU = np.array([-0.47076, 0.88226]) / np.hypot(-0.47076, 0.88226)
_MW = np.array([-_MU[1], _MU[0]])
_MC = np.array([941.44, 1758.13])
MEGASTAR = [tuple(_MC + _MU * a - _MW * b) for a, b in ((0.6, 1.6), (212.6, 1.6), (212.6, 33.0), (0.6, 33.0))]

# Victoria (feature `victoria`) and its gangway: never written (hull hull of its blocks + 1 m)
VICTORIA = [(770.1, 1668.5), (767.7, 1670.9), (695.6, 1806.1), (691.5, 1819.3), (690.5, 1827.4), (690.5, 1837.6),
            (691.7, 1846.0), (699.0, 1842.4), (708.1, 1836.3), (719.3, 1825.1), (793.5, 1716.8), (795.5, 1682.1),
            (793.1, 1679.7), (784.0, 1674.6), (771.7, 1668.5)]

HEAD = Polygon([(874.1, 1679.2), (900.5, 1693.4), (867.3, 1755.7), (840.9, 1741.4)]).buffer(0.8, join_style=2)
WARM = Polygon([(813.0, 1719.8), (807.6, 1716.9), (799.5, 1732.0), (744.7, 1834.7), (736.7, 1849.6),
                (742.1, 1852.4), (780.9, 1779.9), (795.5, 1754.5)])
T2 = Polygon(geom.T2)
TUBE_T2 = Polygon(geom.TUBE).intersection(Polygon([(830, 1690), (982, 1690), (982, 1710), (850, 1910), (830, 1910)]))
TAXI_CANOPY = Polygon([(917.0, 1655.0), (933.0, 1686.0), (906.0, 1702.0)])
FIELD = Polygon([(1002, 1512), (1058, 1512), (1030, 1600), (1012, 1628), (990, 1628), (977, 1612)])
PORT = shapely.unary_union([Polygon(o["pts"]) for o in K.osm_of("west", "port")]).buffer(25)

HEAD_F = Frame((887.3, 1686.3), (-0.4706, 0.8824))  # head: s 0 (north end) .. 72, t -15 .. 15 (t > 0 = east)


def frame_cells(fr, s0, s1, t0, t1):
    return K.cells_in(fr.rect(s0, s1, t0, t1))


def edge_cells(cells):
    st = set(cells)
    return [(x, z) for x, z in cells if any((x + dx, z + dz) not in st for dx, dz in K.NB4)]


def build(wr, notes):
    t2_label_clear(wr)
    terminal_t2(wr)
    east_arm(wr)
    gw = [gangway(wr, s, i, fy, deck) for i, (s, fy, deck) in enumerate(GANGWAYS)]
    span = linkspan_lj7(wr)
    taxi_canopy(wr)
    checkin(wr)
    marshalling(wr)
    quays(wr)
    furniture(wr)
    notes.append(f"LJ7 linkspan: {span}")
    for g in gw:
        notes.append(f"LJ7 gangway: {g}")
    return {"lj7_linkspan": span, "lj7_gangways": gw}


# ------------------------------------------------------------------ T2
def mesh_roof(wr, x, z, lo, hi, default):
    """Roof block y from the 2024 mesh (median of the 3 x 3 cells around), clipped."""
    v = [wr.roof(x + a, z + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
    v = [r for r in v if r is not None]
    if not v:
        return default
    return int(min(max(int(np.median(v)), lo), hi))


def t2_label_clear(wr):
    """Remove the generic register buildings (T2 and the T2 end of the long passenger tube) the way l3_makasiini does:
    the label of the building inside its footprint, cleared above the ground."""
    for poly in (T2, TUBE_T2):
        cells = K.cells_in(poly)
        labs = [wr.lab(x, z) for x, z in cells if wr._in(x, z)]
        labs = [v for v in labs if v]
        if not labs:
            continue
        lab = np.bincount(labs).argmax()
        x0, z0, x1, z1 = (int(v) for v in poly.bounds)
        for x in range(x0 - 2, x1 + 3):
            for z in range(z0 - 2, z1 + 3):
                if wr.ok(x, z) and wr.lab(x, z) == lab:
                    inside = poly.buffer(2).contains(shapely.Point(x + 0.5, z + 0.5))
                    if inside:
                        wr.clear(x, z, wr.gy(x, z) + 1, 140)


def terminal_t2(wr):
    """West Terminal 2 (PES-Architects 2017): a compact head with the entrance and exit lobbies on the ground, the
    departure lounge raised 10 m on the whole footprint so traffic passes under the hall, a pine-slat ceiling
    and glass walls, the thin west arm to LJ8."""
    allc = K.cells_in(T2)
    head = set(K.cells_in(T2.intersection(HEAD)))
    arm = set(K.cells_in(T2.intersection(WARM))) - head
    hall = set(allc) - head - arm
    allset = set(allc)
    edge = set(edge_cells(allc))
    head_edge = set(edge_cells(list(head)))
    for (x, z) in allc:
        if not wr.ok(x, z):
            continue
        g = wr.gy(x, z)
        wr.footprint(x, z)
        zone = "head" if (x, z) in head else ("arm" if (x, z) in arm else "hall")
        R = mesh_roof(wr, x, z, 79, 89, 84) if zone != "arm" else mesh_roof(wr, x, z, 79, 81, 79)
        on_edge = (x, z) in edge
        # ground level
        if zone == "head":
            wr.set(x, z, g, "polished_andesite" if (x + z) % 2 else "smooth_stone")
            if (x, z) in head_edge and (x, z) in edge:
                for y in range(g + 1, FLOOR):
                    wr.set(x, z, y, "light_gray_concrete" if (x * 3 + z) % 5 == 0 or y == FLOOR - 1 else K.GLASS)
            elif (x, z) in head_edge:            # wall between the head lobby and the open space under the hall
                for y in range(g + 1, FLOOR):
                    wr.set(x, z, y, "white_concrete" if y > g + 3 else K.GLASS)
            elif (x % 7 == 0 and z % 7 == 0):
                wr.set(x, z, FLOOR - 1, K.LIGHT)
        else:
            # the hall and the arm stand on columns; traffic passes underneath
            if x % 9 == 0 and z % 9 == 0 or (zone == "arm" and on_edge and (x + z) % 12 == 0):
                for y in range(g + 1, FLOOR):
                    wr.set(x, z, y, "white_concrete")
        # departure floor and the lounge
        wr.set(x, z, FLOOR, "light_gray_concrete" if on_edge else "smooth_stone")
        if on_edge:
            for y in range(FLOOR + 1, R):
                mull = (x * 3 + z) % 6 == 0 or y == FLOOR + 4
                wr.set(x, z, y, "white_concrete" if mull else K.GLASS)
            wr.set(x, z, R, "light_gray_concrete")
        else:
            if zone != "arm":
                wr.set(x, z, R - 1, "spruce_slab[type=top,waterlogged=false]")      # pine slat ceiling
                if x % 6 == 0 and z % 6 == 3:
                    wr.set(x, z, R - 2, K.LIGHT)
            elif (x + z) % 6 == 0:
                wr.set(x, z, R - 1, K.LIGHT)
            if zone == "head":
                wr.set(x, z, R, "gray_concrete")
                if x % 3 != 0 and z % 4 != 0:
                    wr.set(x, z, R + 1, "daylight_detector[inverted=false,power=0]")   # solar panels (ortho)
            else:
                wr.set(x, z, R, "white_concrete" if zone == "hall" else "light_gray_concrete")
    head_interior(wr)
    lounge_interior(wr, hall, edge)
    # facade lettering "T2" on the north end of the head, readable from the north
    fr = Frame((896.5, 1690.0), (-0.8824, -0.4706))
    K.board(wr, fr, 10.0, -0.4, FLOOR + 9, "T2", fg="white_concrete", bg="blue_concrete", posts=False)


def head_interior(wr):
    """Ground floor of the head: entrance lobby, ticket machines, Tallink Silja and Eckerö Line service desks,
    café, seating, escalators and stairs to the departure level, lift, toilets, exit lobby with luggage lockers."""
    f = HEAD_F
    face_n = f.axis_facing(-1)          # toward the north end
    face_s = f.axis_facing(1)

    def at(s, t):
        return tuple(math.floor(v) for v in f.w(s, t))

    def gy(c):
        return wr.gy(*c)

    # entrance doors on the north end (toward the taxi canopy) and the east face
    for t in (-3, -2, 2, 3):
        c = at(0.4, t)
        door_column(wr, c, f)
    # ticket machines along the west wall at the entrance
    for k in range(4):
        c = at(5 + 2 * k, -12.5)
        g = gy(c)
        wr.set(c[0], c[1], g + 1, "iron_block")
        wr.set(c[0], c[1], g + 2, K.DARK_GLASS)
        wr.count("ticket machines", at=c)
    # service desks: Tallink Silja (west half) and Eckerö Line (east half), with staff behind them
    for (t0, t1, name) in ((-12, -3, "TALLINK"), (3, 12, "ECKERO")):
        for t in range(t0, t1 + 1):
            c = at(16.5, t + 0.5)
            g = gy(c)
            wr.set(c[0], c[1], g + 1, K.DESK)
            b = at(18.5, t + 0.5)
            if t % 3 == 0:
                wr.set(b[0], b[1], g + 1, K.stairs(face_n, "spruce_stairs"))
            wr.count(f"T2 {name.lower()} desk metres", at=c)
        # a back wall with the operator's name
        for t in range(t0, t1 + 1):
            c = at(20.5, t + 0.5)
            g = gy(c)
            for y in range(g + 1, g + 6):
                wr.set(c[0], c[1], y, "blue_concrete" if name == "TALLINK" else "red_concrete")
        bf = Frame(f.w(20.0, t0 + 0.5), f.v)
        K.board(wr, bf, 0.0, 0.0, gy(at(20.5, t0)) + 7, name[:7], fg="white_concrete",
                bg="blue_concrete" if name == "TALLINK" else "red_concrete", posts=False, pad=0)
    # café (counter, barrels, tables) and seating rows
    for t in range(-12, -4):
        c = at(25.5, t + 0.5)
        wr.set(c[0], c[1], gy(c) + 1, K.DESK)
    for t in (-11, -8):
        c = at(27.5, t + 0.5)
        wr.set(c[0], c[1], gy(c) + 1, "barrel[facing=up,open=false]")
    for (s, t) in ((29, -11), (29, -7), (32, -11), (32, -7)):
        table(wr, at(s + 0.5, t + 0.5), face_n)
    wr.count("T2 cafés", at=at(25.5, -8))
    for s in (24, 27, 30, 33):
        for t in range(3, 12):
            c = at(s + 0.5, t + 0.5)
            wr.set(c[0], c[1], gy(c) + 1, K.stairs(face_s if s % 2 else face_n))
    # escalators and a stair to the departure level (cardinal: they climb toward the south)
    esc_base = at(37.0, -2.0)
    g0 = gy(esc_base)
    rise = FLOOR - g0                                   # the top step is the departure floor level
    for lane in range(4):                               # escalator up, escalator down, a stair, a balustrade
        x = esc_base[0] + lane
        for k in range(rise + 2):
            z = esc_base[1] + k
            y = g0 + 1 + k
            if lane == 3:
                if k < rise:
                    wr.set(x, z, y + 1, K.GLASS)
                continue
            if k < rise:
                wr.set(x, z, y, "smooth_quartz_stairs[facing=south,half=bottom,shape=straight,waterlogged=false]"
                       if lane < 2 else "stone_brick_stairs[facing=south,half=bottom,shape=straight,"
                                        "waterlogged=false]")
                for yy in range(y + 1, min(y + 4, FLOOR + 3)):
                    wr.set(x, z, yy, K.AIR)
            else:
                for yy in range(FLOOR + 1, FLOOR + 3):
                    wr.set(x, z, yy, K.AIR)
    wr.count("T2 escalators", 2, at=esc_base)
    wr.count("T2 stairs", 1, at=esc_base)
    # lift: a glass shaft
    lc = at(37.0, 6.0)
    g = gy(lc)
    for a in range(2):
        for b in range(2):
            for y in range(g + 1, FLOOR + 4):
                if a == 0 and b == 0 and y <= FLOOR:
                    wr.set(lc[0] + a, lc[1] + b, y, K.GLASS)
                else:
                    wr.set(lc[0] + a, lc[1] + b, y, K.GLASS if y != FLOOR else "iron_block")
            wr.set(lc[0] + a, lc[1] + b, FLOOR + 4, "iron_block")
    wr.count("T2 lifts", at=lc)
    # toilets: three rooms with doors
    for k, (t0, t1) in enumerate(((-13, -7), (-6, 0), (1, 6))):
        room(wr, f, 44, 52, t0, t1, door_side="n", fixtures=3)
    wr.count("T2 toilet rooms", 3, at=at(48, 0))
    # exit lobby: luggage lockers along the west wall, doors to the south-west (toward the arrival kerb)
    for s in range(56, 66):
        c = at(s + 0.5, -13.0)
        g = gy(c)
        wr.set(c[0], c[1], g + 1, "iron_block")
        wr.set(c[0], c[1], g + 2, "iron_block")
    wr.count("T2 luggage locker rows", at=at(60, -13))
    for t in (-2, -1, 0, 1):
        door_column(wr, at(69.5, t), f)
    # signs (block signs; their text needs block-entity support, see report)
    c = at(1.5, 0.5)
    wr.sign(c[0], c[1], gy(c) + 4, face_s, ["Lähtöselvitys", "Check-in", "Incheckning"])
    c = at(36.0, -4.0)
    wr.sign(c[0], c[1], gy(c) + 3, face_n, ["Lähtevät", "Departures", "Avgående"])


def door_column(wr, c, f):
    g = wr.gy(*c)
    face = f.axis_facing(-1)
    wr.set(c[0], c[1], g + 1, K.door(face, "lower"))
    wr.set(c[0], c[1], g + 2, K.door(face, "upper"))
    for y in range(g + 3, g + 5):
        wr.set(c[0], c[1], y, K.GLASS)


def table(wr, c, face):
    g = wr.gy(*c)
    wr.set(c[0], c[1], g + 1, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
    dx, dz = {"north": (0, -1), "south": (0, 1), "east": (1, 0), "west": (-1, 0)}[face]
    wr.set(c[0] + dx, c[1] + dz, g + 1, K.stairs(K._opp(face)))
    wr.set(c[0] - dx, c[1] - dz, g + 1, K.stairs(face))


def room(wr, f, s0, s1, t0, t1, door_side="n", fixtures=3, y0=None, height=4, wall="white_concrete"):
    """An enclosed room (toilet) in frame f: walls, a door, sinks (cauldrons) and stall partitions, a light."""
    cells = K.cells_in(f.rect(s0, s1, t0, t1))
    rim = set(edge_cells(cells))
    door = tuple(math.floor(v) for v in f.w(s0 + 0.5 if door_side == "n" else s1 - 0.5, (t0 + t1) / 2))
    for x, z in cells:
        g = wr.gy(x, z) if y0 is None else y0
        if (x, z) in rim:
            for y in range(g + 1, g + 1 + height):
                wr.set(x, z, y, wall)
        else:
            for y in range(g + 1, g + 1 + height):
                wr.set(x, z, y, K.AIR)
            wr.set(x, z, g + height, K.LIGHT if (x + z) % 4 == 0 else K.AIR)
        wr.set(x, z, g + 1 + height, wall)
    g = wr.gy(*door) if y0 is None else y0
    face = f.axis_facing(-1 if door_side == "n" else 1)
    wr.set(door[0], door[1], g + 1, K.door(face, "lower"))
    wr.set(door[0], door[1], g + 2, K.door(face, "upper"))
    # sinks along the far wall
    for k in range(fixtures):
        c = tuple(math.floor(v) for v in f.w(s1 - 1.5, t0 + 1.5 + k * max(1, (t1 - t0 - 3) // max(fixtures - 1, 1))))
        if c in rim:
            continue
        g = wr.gy(*c) if y0 is None else y0
        wr.set(c[0], c[1], g + 1, K.BIN)


def lounge_interior(wr, hall, edge):
    """Departure lounge on the raised floor: seating rows, a café, a restaurant by the sea-side glass, a kiosk,
    toilet rooms, gate desks at the arms and boards. Seats on a world grid, away from the walls and the escalators."""
    y = FLOOR + 1
    res = []
    # restaurant (west side, sea view to LJ8) and café (by the east arm), kiosk, toilets
    rest = Frame((800.0, 1765.0), (0.4706, -0.8824))
    for t in range(2, 16):
        c = tuple(math.floor(v) for v in rest.w(1.5, t + 0.5))
        if c in hall and c not in edge:
            wr.set(c[0], c[1], y, K.DESK)
    for (s, t) in ((-6, 4), (-6, 9), (-6, 14), (-11, 4), (-11, 9), (-11, 14), (-16, 6), (-16, 11)):
        c = tuple(math.floor(v) for v in rest.w(s + 0.5, t + 0.5))
        if c in hall and c not in edge:
            wr.set(c[0], c[1], y, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            for dx, dz, fc in ((1, 0, "west"), (-1, 0, "east")):
                if (c[0] + dx, c[1] + dz) in hall:
                    wr.set(c[0] + dx, c[1] + dz, y, K.stairs(fc))
            res.append(c)
    wr.count("T2 restaurants", at=(800, 1765))
    cafe = [(858, 1790), (859, 1790), (860, 1790), (861, 1790), (862, 1790)]
    for c in cafe:
        if c in hall and c not in edge:
            wr.set(c[0], c[1], y, K.DESK)
    for c in ((858, 1793), (862, 1793), (858, 1797), (862, 1797)):
        if c in hall and c not in edge:
            wr.set(c[0], c[1], y, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            wr.set(c[0] - 1, c[1], y, K.stairs("east"))
            wr.set(c[0] + 1, c[1], y, K.stairs("west"))
    wr.count("T2 cafés", at=(860, 1790))
    for c in ((835, 1760), (836, 1760), (837, 1760)):                 # kiosk counter
        wr.set(c[0], c[1], y, K.DESK)
        wr.set(c[0], c[1] - 1, y, "barrel[facing=up,open=false]")
        wr.set(c[0], c[1] - 1, y + 1, "barrel[facing=up,open=false]")
    wr.count("T2 kiosks", at=(836, 1760))
    tf = Frame((818.0, 1748.0), (1.0, 0.0))
    for t0 in (0, 6):
        room(wr, tf, 0, 7, t0, t0 + 5, door_side="s", fixtures=2, y0=FLOOR, wall="white_concrete")
    wr.count("T2 toilet rooms", 2, at=(818, 1748))
    # seating rows: back-to-back pairs facing the big glass walls
    for (x, z) in hall:
        if (x, z) in edge or not wr.ok(x, z):
            continue
        near = any((x + a, z + b) in edge for a in range(-3, 4) for b in range(-3, 4))
        if near:
            continue
        if 798 <= x <= 812 and 1748 <= z <= 1772:      # restaurant
            continue
        if 816 <= x <= 838 and 1746 <= z <= 1762:      # toilets and kiosk
            continue
        if 855 <= x <= 865 and 1787 <= z <= 1800:      # café
            continue
        m = z % 8
        if 2 <= x % 12 <= 9 and m in (2, 3):
            if wr.get(x, z, y) == "minecraft:air":
                wr.set(x, z, y, K.stairs("south" if m == 2 else "north"))
                if x % 12 == 2 and m == 2:
                    wr.count("T2 lounge seat rows", 2, at=(x, z))
    # gate desks where the arms leave the hall
    for c in ((790, 1758), (791, 1758), (866, 1800), (866, 1801)):
        wr.set(c[0], c[1], y, K.DESK)
    wr.count("T2 gate desks", 2, at=(790, 1758))
    # departure board above the lounge entry (pixel board, readable from the south)
    fr = Frame((828.0, 1745.0), (1.0, 0.0))
    K.board(wr, fr, 0.0, 0.0, FLOOR + 8, "PORTTI GATE", fg="yellow_concrete", bg="black_concrete", posts=False, pad=0)


# ------------------------------------------------------------------ east arm, gangways, linkspan
def east_arm(wr):
    """The T2 end of the passenger tube along LJ7 (register 103303985L), rebuilt as a raised glass corridor at the
    departure level on columns."""
    cells = K.cells_in(TUBE_T2)
    edge = set(edge_cells(cells))
    for x, z in cells:
        if not wr.ok(x, z) or T2.contains(shapely.Point(x + 0.5, z + 0.5)):
            continue
        wr.footprint(x, z)
        g = wr.gy(x, z)
        R = mesh_roof(wr, x, z, 79, 82, 80)
        if (x, z) in edge and (x + 2 * z) % 11 == 0:
            for y in range(g + 1, FLOOR):
                wr.set(x, z, y, "light_gray_concrete")
        wr.set(x, z, FLOOR, "smooth_stone")
        if (x, z) in edge:
            for y in range(FLOOR + 1, R):
                wr.set(x, z, y, "white_concrete" if (x * 3 + z) % 7 == 0 else K.GLASS)
        elif (x + z) % 7 == 0:
            wr.set(x, z, R - 1, K.LIGHT)
        wr.set(x, z, R, "light_gray_concrete")
    wr.count("T2 east arm corridor", at=(900, 1782))


def gangway(wr, s, idx, door_floor, deck):
    """Passenger gangway from the east arm to the ship: a fixed glazed bridge, a green steel tower on the quay and a
    telescopic end reaching past the quay edge. Returns the end cells and floor y."""
    f = E7
    W = 1.5
    # where is the corridor? the arm runs at t -29.5 .. -23.5
    t_start, t_tower0, t_tower1 = -24.0, -7.0, -3.0
    cells_floor = []
    end = []
    for tt in np.arange(t_start, GW_END_T, 0.5):
        for ss in np.arange(s - W, s + W + 0.01, 0.5):
            c = tuple(math.floor(v) for v in f.w(ss, tt))
            cells_floor.append(c)
    cells = sorted(set(cells_floor))
    side = set()
    for c in cells:
        st = f.st(*c)
        if abs(st[0] - s) > W - 0.6:
            side.add(c)
    # The floor climbs in whole-block stair steps (one stone brick stair per world x column, facing east,
    # i.e. up toward the ship). Because the bridge runs mostly east (v = (0.88, 0.47)), a level that depends on x only
    # keeps every north/south neighbour level and every east/west step a single stair rise.
    rise = door_floor - FLOOR
    xs_lo = max(c[0] for c in cells if f.st(*c)[1] <= -22.5)        # these stay at the departure level
    xs_hi = min(c[0] for c in cells if f.st(*c)[1] >= t_tower1)     # from here on at the door floor
    assert xs_hi - xs_lo >= rise, (xs_lo, xs_hi, rise)
    x0 = xs_lo + (xs_hi - xs_lo - rise) // 2

    def fy_of(x):
        """Floor block y of a world column: the departure level at the arm, the door floor at the tower."""
        return FLOOR + min(max(x - x0, 0), rise)

    stair = K.stairs("east", "stone_brick_stairs")
    for (x, z) in cells:
        st = f.st(x, z)
        tele = st[1] > t_tower1
        fy = fy_of(x)
        for y in range(FLOOR, fy):
            wr.set(x, z, y, "light_gray_concrete")            # the bridge's rising floor
        if fy > fy_of(x - 1) and (x, z) not in side:
            wr.set(x, z, fy, stair)                            # one stair per rise of 1
        else:
            wr.set(x, z, fy, "gray_concrete" if tele else "smooth_stone")
        if (x, z) in side:
            wr.set(x, z, fy + 1, "white_concrete" if tele else K.GLASS)
            wr.set(x, z, fy + 2, K.GLASS)
            wr.set(x, z, fy + 3, K.GLASS)
            wr.set(x, z, fy + 4, "white_concrete")
        else:
            for y in range(fy + 1, fy + 4):
                wr.set(x, z, y, K.AIR)                        # 3 blocks of headroom above every step
            wr.set(x, z, fy + 4, "white_concrete" if tele else "light_gray_concrete")
        if st[1] > GW_END_T - 1.0:
            end.append((x, z))
    # the end is open toward the ship (a rubber bellows frame around the opening)
    for (x, z) in end:
        for y in range(door_floor + 1, door_floor + 4):
            wr.set(x, z, y, K.AIR)
        wr.set(x, z, door_floor + 4, "black_concrete")
        wr.set(x, z, door_floor, "black_concrete")
    # truss bridge chords under the fixed part, the green tower on the quay
    for tt in np.arange(t_start, t_tower0, 0.5):
        for ss in (s - W, s + W):
            c = tuple(math.floor(v) for v in f.w(ss, tt))
            wr.set(c[0], c[1], FLOOR - 1, "green_concrete")
    for tt in np.arange(t_tower0, t_tower1 + 0.01, 1.0):
        for ss in (s - W, s + W):
            c = tuple(math.floor(v) for v in f.w(ss, tt))
            g = wr.gy(*c)
            corner = abs(tt - t_tower0) < 0.6 or abs(tt - t_tower1) < 0.6
            fy = fy_of(c[0])
            for y in range(g + 1, fy):
                if corner:
                    wr.set(c[0], c[1], y, "green_concrete")
                elif (y - g) % 4 == 0:
                    wr.set(c[0], c[1], y, "green_concrete")
            wr.set(c[0], c[1], fy - 1, "green_concrete")
    # crane rail along the quay for the tower (painted on the ground) and a stair to the tower top
    for ss in np.arange(s - 10, s + 10.01, 1.0):
        for tt in (t_tower0 - 0.5, t_tower1 + 0.5):
            c = tuple(math.floor(v) for v in f.w(ss, tt))
            wr.set(c[0], c[1], wr.gy(*c), "iron_block")
    lab = f"LJ7 gangway {'A' if idx == 0 else 'B'} (Megastar {deck} door)"
    mid = tuple(math.floor(v) for v in f.w(s, -15.0))
    wr.count("LJ7 passenger gangways", at=mid)
    endc = sorted(end)
    ex = [c[0] for c in endc]
    ez = [c[1] for c in endc]
    return {"name": lab, "quay_station_s": s, "end_cells_xz": [list(c) for c in endc],
            "end_box": [min(ex), min(ez), max(ex), max(ez)], "end_line_xz": [[round(v, 1) for v in f.w(s - W, GW_END_T)],
                                                                  [round(v, 1) for v in f.w(s + W, GW_END_T)]],
            "floor_y": door_floor, "opening_y": [door_floor + 1, door_floor + 3], "arm_floor_y": FLOOR,
            "stairs_x": [x0 + 1, x0 + rise], "stair_state": stair, "direction_to_ship": [0.8824, 0.4706]}


def linkspan_lj7(wr):
    """LJ7 stern-ramp linkspan (orthophoto 2024): a 26 m wide lower deck hinged on the quay, a lifting gantry with four
    towers at the seaward end, and an upper-deck ramp rising from the quay to the gantry. The face is where the
    ship's stern ramp lands. The water in front of it is left free."""
    f = LJ7_SPAN
    deck = []
    for x, z in K.cells_in(f.rect(SPAN_FACE_S, SPAN_LEN, -SPAN_HALF, SPAN_HALF)):
        s, t = f.st(x, z)
        deck.append((x, z))
        y = SPAN_DECK_Y
        edge_t = abs(t) > SPAN_HALF - 1
        face = s < SPAN_FACE_S + 1.0
        wr.set(x, z, y, "yellow_concrete" if (edge_t or (face and int(t) % 2 == 0)) else
               ("black_concrete" if face else ("white_concrete" if abs(t) < 0.5 and int(s) % 4 < 2 else
                                                "light_gray_concrete")))
        for yy in range(y + 1, y + 4):
            if wr.get(x, z, yy) != "minecraft:air" and not (edge_t and yy == y + 1):
                wr.set(x, z, yy, K.AIR)
        if edge_t:
            wr.set(x, z, y + 1, K.bars())                                  # side rails
        if s < 4.0:                                                       # pontoon under the face
            for yy in range(K.SEA_TOP - 2, y):
                wr.set(x, z, yy, "gray_concrete")
        elif wr.is_sea(x, z):
            if int(s) % 6 == 0 and int(t) % 6 == 0:
                for yy in range(50, y):
                    wr.set(x, z, yy, "gray_concrete")                        # piles
    # hinge: a concrete abutment line at the landward end
    for x, z in K.cells_in(f.rect(SPAN_LEN, SPAN_LEN + 1, -SPAN_HALF, SPAN_HALF)):
        wr.set(x, z, SPAN_DECK_Y, "polished_andesite")
    # gantry: four towers, cross beams and hoist chains
    for s in (1.0, 13.0):
        for t in (-SPAN_HALF - 1.0, SPAN_HALF + 1.0):
            for a in (0, 1):
                for b in (0, 1):
                    x, z = (math.floor(v) for v in f.w(s + a, t + b - 0.5))
                    base = min(wr.gy(x, z), SPAN_DECK_Y)
                    for y in range(K.SEA_TOP - 2 if wr.is_sea(x, z) else base + 1, 80):
                        wr.set(x, z, y, "light_gray_concrete" if (a + b) % 2 else "iron_block")
    for s in (1.0, 13.0):
        for t in np.arange(-SPAN_HALF - 1.0, SPAN_HALF + 2.0, 0.5):
            x, z = (math.floor(v) for v in f.w(s + 0.5, t))
            wr.set(x, z, 80, "iron_block")
            wr.set(x, z, 81, "yellow_concrete")
    for t in np.arange(-SPAN_HALF - 1.0, SPAN_HALF + 2.0, 0.5):
        for s in np.arange(1.0, 14.0, 0.5):
            if abs(t) > SPAN_HALF:
                x, z = (math.floor(v) for v in f.w(s, t))
                wr.set(x, z, 80, "iron_block")
    for t in (-8.0, 11.0):
        x, z = (math.floor(v) for v in f.w(1.5, t))
        for y in range(SPAN_DECK_Y + 8, 80):
            wr.set(x, z, y, "chain[axis=y,waterlogged=false]")
    # upper-deck ramp from the quay up to the gantry
    t0, t1, s_q, y_face = UPPER_RAMP
    g0 = SPAN_DECK_Y
    # The ramp descends in half-block (slab) steps. It runs mostly north-south (u = (0.47, -0.88)), so its level
    # depends on the world z only: every east/west neighbour is level and every north/south step is at most half a
    # block, walkable and drivable without jumping.
    cells = K.cells_in(f.rect(SPAN_FACE_S, s_q, t0, t1))
    z_top = min(z for x, z in cells if f.st(x, z)[0] <= SPAN_LEN)      # from here on the deck-5 level
    z_foot = max(z for x, z in cells if f.st(x, z)[0] >= s_q - 1.0)    # from here on the quay
    n = 2 * (y_face - g0)                                             # half steps from the quay to the deck

    def half_steps(z):
        return min(max((z - z_foot) * n // (z_top - z_foot), 0), n)

    for x, z in cells:
        s, t = f.st(x, z)
        L = half_steps(z)
        yb = g0 + L // 2                                              # top full block
        edge = abs(t - t0) <= 1 or abs(t - t1) <= 1
        if yb > wr.gy(x, z):
            wr.set(x, z, yb, "yellow_concrete" if edge else "gray_concrete")
        top = yb
        if L % 2:
            top = yb + 1
            wr.set(x, z, top, K.SLAB_LOW)                             # the half step
        if top <= wr.gy(x, z):
            continue
        rail = abs(t - t0) <= 0.8 or abs(t - t1) <= 0.8
        for yy in range(top + 1, top + 4):
            if not (rail and yy == top + 1):
                wr.set(x, z, yy, K.AIR)                               # 3 blocks of headroom
        if rail:
            wr.set(x, z, top + 1, K.bars())
        if s > SPAN_LEN and int(s) % 8 == 4 and rail:
            for yy in range(max(yb - 12, 50), yb):
                if wr.get(x, z, yy) in ("minecraft:air", "minecraft:water[level=0]"):
                    wr.set(x, z, yy, "light_gray_concrete")
    # painted berth name on the deck, readable from the land
    K.paint_text(wr, Frame(f.w(SPAN_LEN - 2.0, 5.0), (-f.v[0], -f.v[1])), 0.0, 0.0, "LJ7", K.PAINT, y=SPAN_DECK_Y)
    for x, z in deck:
        wr.footprint(x, z, building=False)
    wr.count("linkspans", at=tuple(math.floor(v) for v in f.w(8, 0)))
    face_cells = sorted({tuple(math.floor(v) for v in f.w(SPAN_FACE_S + 0.3, t)) for t in np.arange(-SPAN_HALF + 0.5,
                                                                                         SPAN_HALF, 0.5)})
    xs = [c[0] for c in face_cells]
    zs = [c[1] for c in face_cells]
    return {"face_centre_xz": [round(LJ7_FACE[0], 1), round(LJ7_FACE[1], 1)],
            "face_from_xz": [round(float(v), 1) for v in f.w(SPAN_FACE_S, -SPAN_HALF)],
            "face_to_xz": [round(float(v), 1) for v in f.w(SPAN_FACE_S, SPAN_HALF)],
            "upper_face_from_xz": [round(float(v), 1) for v in f.w(SPAN_FACE_S, t0)],
            "upper_face_to_xz": [round(float(v), 1) for v in f.w(SPAN_FACE_S, t1)],
            "face_box": [min(xs), min(zs), max(xs), max(zs)], "deck_top_y": SPAN_DECK_Y, "drive_y": SPAN_DECK_Y + 1,
            "ship_axis_from_face": [-LJ7_AXIS[0], -LJ7_AXIS[1]],
            "upper_deck_top_y": y_face, "upper_clear_y": [y_face + 1, 79], "upper_ramp_t": [t0, t1]}


def taxi_canopy(wr):
    """The steel-and-glass canopy at the main entrance over the taxi station (ortho: the glazed triangle)."""
    cells = K.cells_in(TAXI_CANOPY)
    rim = set(edge_cells(cells))
    for x, z in cells:
        R = mesh_roof(wr, x, z, 72, 80, 76)
        wr.set(x, z, R, "light_gray_concrete" if (x, z) in rim else K.GLASS)
        if (x, z) in rim and (x + z) % 8 == 0:
            for y in range(wr.gy(x, z) + 1, R):
                wr.set(x, z, y, "light_gray_concrete")
        wr.footprint(x, z, building=False)
    # taxi bays painted along the head (5 cars), a TAXI text and a rank sign
    fr = Frame((905.5, 1676.0), (-0.4706, 0.8824))
    for k in range(6):
        for d in range(0, 3):
            c = tuple(math.floor(v) for v in fr.w(k * 5.5, d + 0.5))
            wr.set(c[0], c[1], wr.gy(*c), K.PAINT_Y)
    K.paint_text(wr, Frame(fr.w(4.0, 4.0), fr.u), 0.0, 0.0, "TAXI", K.PAINT_Y)
    c = tuple(math.floor(v) for v in fr.w(-1.0, 1.0))
    g = wr.gy(*c)
    for y in range(g + 1, g + 4):
        wr.set(c[0], c[1], y, K.POST)
    wr.set(c[0], c[1], g + 4, "yellow_concrete")
    wr.sign(c[0] + 1, c[1], g + 3, "east", ["TAKSI", "TAXI"])
    wr.count("taxi ranks", at=c)
    wr.count("taxi bays", 5, at=c)


def checkin(wr):
    """Vehicle check-in plaza on the check-in road before the terminal (location and number of lanes: guess from
    the orthophoto lane markings): five lanes, booths on islands, a canopy, lift-gate barriers, numbers."""
    f = E7
    s_booth = -115.0
    lanes = 5
    lane_w = 4.0
    t0 = -40.0
    ground = {}
    for k in range(lanes + 1):
        t = t0 + k * lane_w
        # lane lines (white, dashed beyond the booths)
        for s in np.arange(s_booth - 18, s_booth + 14, 1.0):
            if s > s_booth + 4 and int(s) % 4 >= 2:
                continue
            c = tuple(math.floor(v) for v in f.w(s, t))
            wr.set(c[0], c[1], wr.gy(*c), K.PAINT)
    for k in range(lanes):
        tc = t0 + k * lane_w + lane_w / 2
        num = str(k + 1)
        K.paint_text(wr, Frame(f.w(s_booth - 14.0, tc + 1.5), (-f.v[0], -f.v[1])), 0.0, 0.0, num, K.PAINT_Y)
        # booth on the island on the lane's left (t0 side) for lanes 1..5, last island after lane 5
    for k in range(lanes + 1):
        t = t0 + k * lane_w
        cells = K.checkin_booth(wr, f, s_booth - 1.0, t - 1.0, wr.gy(*[math.floor(v) for v in f.w(s_booth, t)]))
        if k < lanes:
            K.boom_barrier(wr, f, s_booth + 3.0, t + 1.0, lane_w - 1, ground=wr.gy(*[math.floor(v) for v in
                                                                                    f.w(s_booth + 3, t + 1)]))
    # canopy over the booth row on four columns
    g = wr.gy(*[math.floor(v) for v in f.w(s_booth, t0)])
    for x, z in K.cells_in(f.rect(s_booth - 4, s_booth + 4, t0 - 2, t0 + lanes * lane_w + 2)):
        wr.set(x, z, g + 7, "white_concrete")
        s, t = f.st(x, z)
        if (abs(s - (s_booth - 3.5)) < 0.6 or abs(s - (s_booth + 3.5)) < 0.6) and int(t - t0) % 8 == 0:
            for y in range(wr.gy(x, z) + 1, g + 7):
                wr.set(x, z, y, "light_gray_concrete")
    for x, z in K.cells_in(f.rect(s_booth - 4, s_booth + 4, t0 - 2, t0 + lanes * lane_w + 2)):
        s, t = f.st(x, z)
        if abs(s - (s_booth - 4)) < 0.7:
            wr.set(x, z, g + 6, "blue_concrete")                  # fascia
    K.paint_text(wr, Frame(f.w(s_booth - 4.5, t0 + 2.0), f.v), 0.0, 0.0, "CHECK IN", "white_concrete", y=g + 7)
    c = tuple(math.floor(v) for v in f.w(s_booth - 5.0, t0 - 2.5))
    wr.sign(c[0], c[1], wr.gy(*c) + 1, f.axis_facing(-1), ["Lähtöselvitys", "Check-in", "T2"], wall=False)
    wr.count("check-in lanes", lanes, at=c)


def marshalling(wr):
    """Marshalling field north-east of T2 (orthophoto): stacking lanes parallel to the quay, 3.5 m apart, numbered."""
    f = E7
    cells = K.cells_in(FIELD)
    lanes = {}
    for x, z in cells:
        s, t = f.st(x, z)
        k = math.floor((t + 60.0) / 3.5)
        r = (t + 60.0) - k * 3.5
        if r < 0.9:
            wr.set(x, z, wr.gy(x, z), K.PAINT)
            lanes.setdefault(k, []).append(s)
    n = 0
    for k, ss in sorted(lanes.items()):
        if len(ss) < 20:
            continue
        t = k * 3.5 - 60.0 + 1.75
        smax = max(ss)
        num = str(n + 1)
        n += 1
        K.paint_text(wr, Frame(f.w(smax - 2.0, t + 1.0), (-f.v[0], -f.v[1])), 0.0, 0.0, num, K.PAINT_Y)
    c = tuple(math.floor(v) for v in FIELD.centroid.coords[0])
    wr.count("marshalling lanes", n, at=c)


# ------------------------------------------------------------------ quays and furniture
def span_skip(x, z):
    s, t = LJ7_SPAN.st(x, z)
    return -3 <= s <= SPAN_LEN + 34 and -SPAN_HALF - 3 <= t <= SPAN_HALF + 3


def quays(wr):
    K.quay(wr, [E7.w(-2, 0), E7.w(186, 0)], "LJ7", mast=None, skip=span_skip)
    K.quay(wr, LJ8, "LJ8", mast=None)
    K.quay(wr, LJ6, "LJ6", mast=None, skip=span_skip)
    K.quay(wr, LJ5, "LJ5", mast=60.0, mast_h=18)
    K.quay(wr, LHBC, "LHB/LHC", bollard=15.0, mast=60.0, mast_h=18)
    K.quay(wr, LHD, "LHD", bollard=15.0, mast=60.0, mast_h=18)
    # berth names painted on the quays (2 m letters), readable from the land side
    for name, p, u in (("LJ7", E7.w(95, -6), E7.u), ("LJ8", (760.0, 1800.0), (-0.477, 0.879)),
                       ("LJ6", (1050.0, 1610.0), (0.4706, -0.8824)), ("LHC", (1220.0, 1745.0), (0.472, -0.882)),
                       ("LHB", (1335.0, 1530.0), (0.472, -0.882)), ("LHD", (1215.0, 2045.0), (0.626, 0.78))):
        K.paint_text(wr, Frame(p, u), 0.0, 0.0, name, K.PAINT, scale=2)


def furniture(wr):
    for o in K.osm_of("west", "mast"):
        x, z = (math.floor(v) for v in o["pts"][0])
        if not wr.is_sea(x, z):
            K.light_mast(wr, x, z, 20, heads=((1, 0), (-1, 0), (0, 1), (0, -1)))
    K.port_fences(wr, "west", PORT)
    for o in K.osm_of("west", "parking"):
        if len(o["pts"]) >= 4:
            K.parking_bays(wr, o["pts"])
    # bus shelters at the mapped T2 stops
    for (x, z), u in (((945.0, 1647.0), (0.4706, -0.8824)), ((864.0, 1594.0), (0.4706, -0.8824))):
        fr = Frame((x + 2.0, z), u)
        K.bus_shelter(wr, fr, -2.0, 0.0, wr.gy(math.floor(x + 2), math.floor(z)), length=5)
        c = (math.floor(x + 2), math.floor(z) - 4)
        g = wr.gy(*c)
        for y in range(g + 1, g + 4):
            wr.set(c[0], c[1], y, K.POST)
        wr.set(c[0], c[1], g + 4, "yellow_concrete")
        wr.sign(c[0], c[1] - 1, g + 3, "north", ["Länsiterminaali", "T2", "HSL"])
    # CCTV poles at the gangway towers and the check-in plaza, bins and benches at the T2 entrance
    for p in (E7.w(25, -10), E7.w(143, -10), E7.w(-112, -44), (909.0, 1709.0)):
        K.cctv(wr, math.floor(p[0]), math.floor(p[1]))
    for p in ((902.0, 1671.0), (898.0, 1666.0), (909.0, 1662.0)):
        K.waste_bin(wr, math.floor(p[0]), math.floor(p[1]))
    for p in ((900.0, 1662.0), (896.0, 1660.0)):
        K.bench(wr, math.floor(p[0]), math.floor(p[1]), "north", 3)
