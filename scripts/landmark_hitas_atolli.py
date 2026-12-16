"""As Oy Helsingin Atolli (Hitas), Kiribatinkatu 2, Jätkäsaari: modelled as built (completed 3/2025).

Arkkitehdit Kirsi Korhonen ja Mika Penttinen Oy, sales brochure 9.6.2023 (data/raw/hitas/atolli/esite.pdf):
62 flats in two buildings on the west side of block 20078 (plot 20078/2), sharing the courtyard with
Heka Tahitinkatu 1:

  * building AB (register 879135): Hitas A, VI storeys, an L on the corner of Kanariankatu and
    Kiribatinkatu (stairwell A), and Hitas B, IV storeys, the southern 19 m along Kiribatinkatu
    (stairwell B). Clean-laid dark red-brown brick on the streets, natural light brick on the courtyard,
    recessed glazed loggias in a checkerboard rhythm (balcony back walls painted concrete), a house sauna
    with a timber-decked loggia in the 6th storey on Kiribatinkatu, mosaic-tiled entrance recesses;
  * building C (register 878934): Hitas C, IV storeys, black-grey brick, an L whose arm reaches into the
    courtyard; small stairs C-G, maisonettes C52-C54 entered from a gallery (luhtikäytävä), yard
    terraces with timber decks for C41-C43, D59, E60, F61, G62;
  * flat roofs with solar panels (2026 orthophoto).

The building register traces the inner wall line behind the street loggias: the brick faces stand on the
plot line, 2.1 m (AB) and ~2 m (C) further out, as the 2026 orthophoto shows. Frame: a along
Kiribatinkatu from the north-west corner (Kanariankatu) to the south, b from the street into the block.
"""
import numpy as np

import landmark_hitas_common as H
from landmark_hitas_common import rect

NAME = "As Oy Helsingin Atolli (Hitas)"
_O, _U, _V = H.frame((25494853.35, 6671138.66), (25494875.22, 6671100.14), flip=True)
GB = 65            # ground floor slab: the world (2021 DEM) has the yard and streets at y 64-65 here
OWN_IDS = (879135, 878934)

A_VI = 25.2                        # end of the VI-storey part along Kiribatinkatu
B_ST, C_ST = -2.1, -10.6           # street faces (plot line) of AB and C
MASSES = [
    dict(name="A6", poly=[(0, B_ST), (A_VI, B_ST), (A_VI, 11.68), (13.73, 11.68), (13.73, 24.42), (0, 24.42)],
         n=6, mat="calcite", solar=True),
    dict(name="B4", poly=rect(A_VI, 44.3, B_ST, 11.68), n=4, mat="calcite", solar=True, parapet=2),
    dict(name="C4", poly=[(52.3, C_ST), (79.91, C_ST), (79.91, 3.16), (62.5, 3.16), (62.5, 21.64), (52.3, 21.64)],
         n=4, s0=3, mat="calcite", solar=True),
]

RB, BG = "bricks", "deepslate_bricks"      # dark red-brown / black-grey clean-laid brick
PATCHES = [
    ("A6", "b0", -99, 99, 0, 9, RB), ("B4", "b0", -99, 99, 0, 9, RB), ("A6", "a0", -99, 99, 0, 9, RB),
    ("B4", "a1", -99, 99, 0, 9, RB), ("A6", "a1", -99, 11.68, 0, 9, RB),
    ("C4", "b0", -99, 99, 0, 9, BG), ("C4", "a0", -99, 99, 0, 9, BG), ("C4", "a1", -99, 3.16, 0, 9, BG),
    # the dark frame round the big windows under the sauna loggia (Kiribatinkatu)
    ("A6", "b0", 19.0, 24.5, 3, 5, "polished_blackstone"),
]


def _bays(bays, storeys, loggia, win, depth=2.0, flip0=0):
    """Checkerboard of recessed glazed loggias and windows: in bay i, storey k the loggia comes first
    when (i + k + flip0) is even. Returns (recess tuples, window tuples)."""
    rec, wins = [], []
    for i, (s, e) in enumerate(bays):
        for k in storeys:
            if (i + k + flip0) % 2 == 0:
                rec.append((s, s + loggia, k))
                wins.append((s + loggia + 0.5, e, "win", (k,)))
            else:
                wins.append((s, s + win, "win", (k,)))
                rec.append((s + win + 0.5, e, k))
    return rec, wins


# Kiribatinkatu, AB: seven bays of 5.6 m (elevation p. 9, scaled to the register length 44.3 m)
_AB_BAYS = [(0.54, 6.1), (6.6, 12.2), (12.9, 18.4), (19.0, 24.5), (25.6, 30.8), (31.3, 36.9), (37.6, 43.1)]
_rec_w, _win_w = [], []
for _i, _bay in enumerate(_AB_BAYS):
    _st = [k for k in (range(6) if _i < 4 else range(4))]
    if _i == 3:
        _st = [0, 1, 2]                                # bay 4 has the sauna frame above
    if _i == 0:
        _st = [1, 2, 3, 4, 5]                          # ground floor: door + window instead
    if _i == 6:
        _st = [1, 2, 3]                                # ground floor: entrance recess of stairwell B
    r, w = _bays([_bay], _st, 3.6, 1.4, flip0=_i)
    _rec_w += r
    _win_w += w
# Kanariankatu arm: two loggia bays; C: four bays of 5.4 m on Kiribatinkatu
_rec_n, _win_n = _bays([(12.2, 18.0), (18.5, 24.2)], range(1, 6), 3.6, 1.4)
_rec_c, _win_c = _bays([(53.1, 58.5), (59.5, 64.8), (65.7, 71.2), (72.1, 77.5)], range(4), 3.8, 1.2)

_GLZ = dict(front="glazed", floor="smooth_stone", back="light_gray_concrete")
RECESSES = (
    [dict(mass="A6" if t1 <= A_VI else "B4", side="b0", t0=t0, t1=t1, storeys=(k,), depth=2.0, **_GLZ)
     for t0, t1, k in _rec_w]
    + [dict(mass="A6", side="a0", t0=t0, t1=t1, storeys=(k,), depth=2.0, **_GLZ) for t0, t1, k in _rec_n]
    + [dict(mass="C4", side="b0", t0=t0, t1=t1, storeys=(k,), depth=2.0, **_GLZ) for t0, t1, k in _rec_c]
    + [
        # 6th floor house sauna loggia with a timber deck (Kiribatinkatu)
        dict(mass="A6", side="b0", t0=19.2, t1=24.3, storeys=(5,), depth=2.4, front="open",
             floor="spruce_planks", frame="polished_blackstone"),
        # mosaic-tiled entrance recesses: stairwell B (Kiribatinkatu), A (Kanariankatu, two bays)
        dict(mass="B4", side="b0", t0=37.6, t1=41.1, storeys=(0,), depth=2.2, front="entry",
             floor="smooth_sandstone", back="white_terracotta"),
        dict(mass="A6", side="a0", t0=20.5, t1=24.2, storeys=(0,), depth=2.0, front="entry",
             floor="smooth_sandstone", back="white_terracotta"),
        dict(mass="A6", side="a0", t0=14.2, t1=18.0, storeys=(0,), depth=2.0, front="entry",
             floor="smooth_sandstone", back="white_terracotta"),
    ])

OPENINGS = {
    ("A6", "b0"): [w for w in _win_w if w[1] <= A_VI] + [
        (0.54, 1.7, "door", (0,)), (2.2, 5.8, "win", (0,)), (19.6, 21.6, "french", (3, 4)),
        (22.0, 24.0, "french", (3, 4)), (8.0, 11.5, "high", (0,)), (13.0, 18.0, "win", (0,))],
    ("B4", "b0"): [w for w in _win_w if w[0] >= A_VI] + [(42.0, 43.0, "door", (0,))],
    ("A6", "a0"): _win_n + [(9.6, 11.0, "win", (1, 2, 3, 4, 5)), (4.9, 7.1, "win", (1, 2, 3, 4, 5)),
                            (8.7, 10.8, "win", (0,)), (5.8, 7.1, "win", (0,)), (12.4, 14.2, "door", (0,))],
    # courtyard: east face of the Kiribatinkatu wing (t = a), south face of the arm (t = b)
    ("A6", "b1"): [(23.5, 25.0, "win", (1, 2, 3, 4)), (20.3, 22.6, "win", (1, 3)), (21.0, 22.4, "win", (2, 4)),
                   (16.9, 18.5, "win", (1, 2, 3, 4, 5)), (13.9, 16.1, "win", (2, 4)), (14.5, 16.0, "win", (1, 3, 5)),
                   (23.0, 25.0, "dark", (5,)), (20.5, 22.0, "win", (5,)), (14.5, 16.0, "win", (0,)),
                   (17.0, 18.5, "win", (0,)), (20.3, 22.6, "win", (0,)), (23.5, 25.0, "door", (0,))],
    ("A6", "a1"): [(12.3, 14.0, "win", (1, 2, 3, 4, 5)), (21.8, 23.4, "win", (1, 2, 3, 4, 5)),
                   (15.0, 16.2, "door", (0,)), (12.3, 14.0, "win", (0,)), (21.8, 23.4, "win", (0,)),
                   (3.0, 4.6, "win", (4, 5)), (7.0, 8.6, "win", (4, 5))],
    ("B4", "b1"): [(39.2, 40.5, "win", (1, 2, 3)), (37.3, 38.0, "win", (1, 2, 3)), (30.8, 33.1, "tall", (0, 1, 2, 3)),
                   (28.1, 29.1, "win", (1, 2, 3)), (42.7, 43.7, "door", (0,)), (37.4, 40.5, "win", (0,)),
                   (33.8, 36.6, "high", (0,)), (28.1, 29.0, "door", (0,))],
    ("B4", "a1"): [(3.0, 4.5, "win", (1, 2, 3)), (7.0, 8.5, "win", (1, 2, 3)), (5.0, 6.2, "door", (0,))],
    # C: Kiribatinkatu loggias + windows, north face (gallery maisonettes C52-C54, doors C-F), courtyard
    ("C4", "b0"): _win_c,
    ("C4", "a0"): [(16.0, 20.0, "french", (2, 3)), (9.8, 14.0, "french", (2, 3)), (3.8, 7.8, "french", (2, 3)),
                   (18.8, 20.0, "win", (1,)), (16.0, 17.8, "win", (1,)), (12.8, 14.0, "win", (1,)),
                   (9.8, 11.7, "win", (1,)), (6.6, 7.8, "win", (1,)), (3.8, 5.5, "win", (1,)),
                   (0.2, 2.3, "win", (1, 3)), (1.1, 2.3, "win", (2,)), (-2.6, -1.4, "win", (1, 3)),
                   (-3.5, -1.4, "win", (2,)), (-7.2, -5.1, "win", (1, 3)), (-6.3, -5.1, "win", (2,)),
                   (18.8, 20.2, "door", (0,)), (12.8, 14.0, "door", (0,)), (6.6, 7.8, "door", (0,)),
                   (16.0, 17.8, "win", (0,)), (9.8, 11.7, "win", (0,)), (3.8, 5.5, "win", (0,)),
                   (0.3, 1.5, "door", (0, 2)), (-3.5, -1.4, "win", (0,)), (-7.2, -5.1, "win", (0,))],
    ("C4", "b1"): [(77.8, 79.2, "win", (0, 1, 3)), (77.8, 79.4, "win", (2,)), (74.0, 76.1, "win", (1, 3)),
                   (74.0, 75.4, "win", (2,)), (70.2, 71.3, "high", (1, 2, 3)), (66.5, 67.8, "tall", (0, 1, 2, 3)),
                   (75.5, 76.6, "door", (0,)), (73.6, 74.9, "win", (0,)), (68.3, 69.6, "door", (0,)),
                   (60.7, 61.8, "dark", (3,)), (55.9, 57.1, "win", (1, 3)), (53.4, 55.2, "win", (2,)),
                   (56.0, 62.0, "dark", (0,))],
    ("C4", "a1"): [(-6.0, -4.5, "win", (1, 2, 3)), (-1.0, 0.5, "win", (1, 2, 3)),
                   (5.5, 7.0, "win", (0, 1, 2, 3)), (9.5, 11.0, "win", (0, 1, 2, 3)), (13.5, 15.0, "win", (0, 1, 2, 3)),
                   (17.5, 19.0, "win", (0, 1, 2, 3)), (7.6, 8.6, "door", (0,)), (15.6, 16.6, "door", (0,))],
}

BALCONIES = [
    # glazed balconies on the courtyard face of the arm (brochure plans show them on the south face)
    dict(mass="A6", side="a1", t0=17.0, t1=21.0, storeys=(1, 2, 3, 4, 5), depth=1.6, glazed=True),
    # gallery (luhtikäytävä) to the maisonettes C52-C54 on the north face of C, 3rd storey level
    dict(mass="C4", side="a0", t0=-0.5, t1=21.2, storeys=(2,), depth=1.6, slab="spruce_slab[type=top,waterlogged=false]"),
]

CORES = {
    "A": dict(c=(10.0, 12.5), mass="A6", path=[(0.4, 13.3), (5.0, 13.0), (10.0, 12.5), (13.4, 15.6)]),
    "B": dict(c=(30.8, 7.0), mass="B4", path=[(39.3, 0.3), (37.0, 3.0), (30.8, 7.0), (43.2, 11.4)]),
    "C": dict(c=(57.0, -4.5), mass="C4", path=[(52.6, 0.9), (57.0, -4.5), (69.0, 2.8)]),
}
# small stairs of the maisonettes (D-F on the north face of C's arm, G from the courtyard)
LADDERS = {
    "D": dict(c=(55.2, 19.5), mass="C4", face=(-1, 0)),
    "E": dict(c=(55.2, 13.4), mass="C4", face=(-1, 0)),
    "F": dict(c=(55.2, 7.2), mass="C4", face=(-1, 0)),
    "G": dict(c=(76.0, 0.6), mass="C4", face=(0, 1)),
}

_ALL = (0, 1, 2, 3, 4, 5)
_UP = (1, 2, 3, 4, 5)
PARTITIONS = [
    # AB: flats across the wing (2nd floor plan p. 13), stairwell corridors
    dict(seg=[(7.8, B_ST), (7.8, 8.0)], storeys=_UP, doors=[]),
    dict(seg=[(12.6, B_ST), (12.6, 7.5)], storeys=_UP, doors=[]),
    dict(seg=[(19.1, B_ST), (19.1, 11.68)], storeys=_UP, doors=[]),
    dict(seg=[(25.1, B_ST), (25.1, 11.68)], storeys=(1, 2, 3), doors=[]),
    dict(seg=[(36.6, B_ST), (36.6, 11.68)], storeys=(1, 2, 3), doors=[]),
    dict(seg=[(26.5, 5.3), (35.5, 5.3)], storeys=(1, 2, 3), doors=[1.0, 4.0, 8.0]),
    dict(seg=[(0, 17.7), (8.6, 17.7)], storeys=_UP, doors=[]),
    dict(seg=[(5.5, 8.6), (5.5, 11.3), (0, 11.3)], storeys=_UP, doors=[1.5]),
    dict(seg=[(13.0, 8.0), (19.1, 8.0)], storeys=_UP, doors=[2.0]),
    # rooms of the 2nd floor flats A4-A8, B29-B32
    dict(seg=[(0, 5.0), (7.8, 5.0)], storeys=(1,), doors=[4.0]),
    dict(seg=[(3.7, 8.9), (6.7, 8.9)], storeys=(1,), doors=[1.0]),
    dict(seg=[(7.8, 4.0), (12.6, 4.0)], storeys=(1,), doors=[2.0]),
    dict(seg=[(4.5, 17.7), (4.5, 24.42)], storeys=(1,), doors=[3.0]),
    dict(seg=[(0, 21.0), (4.5, 21.0)], storeys=(1,), doors=[2.0]),
    dict(seg=[(13.6, 4.0), (19.1, 4.0)], storeys=(1,), doors=[3.0]),
    dict(seg=[(19.1, 5.0), (25.1, 5.0)], storeys=(1,), doors=[2.0]),
    dict(seg=[(25.1, 4.0), (30.2, 4.0)], storeys=(1,), doors=[1.5]),
    dict(seg=[(30.2, B_ST), (30.2, 5.3)], storeys=(1,), doors=[]),
    dict(seg=[(36.6, 5.0), (44.3, 5.0)], storeys=(1,), doors=[2.5]),
    dict(seg=[(40.5, B_ST), (40.5, 5.0)], storeys=(1,), doors=[4.0]),
    # AB ground floor: stores, club room, bike room
    dict(seg=[(7.8, B_ST), (7.8, 11.68)], storeys=(0,), doors=[6.0]),
    dict(seg=[(19.1, B_ST), (19.1, 11.68)], storeys=(0,), doors=[8.0]),
    dict(seg=[(36.6, B_ST), (36.6, 11.68)], storeys=(0,), doors=[8.0]),
    # C: maisonettes and flats
    dict(seg=[(58.5, C_ST), (58.5, 3.16)], storeys=(0, 1, 2, 3), doors=[]),
    dict(seg=[(64.6, C_ST), (64.6, 3.16)], storeys=(0, 1, 2, 3), doors=[]),
    dict(seg=[(71.2, C_ST), (71.2, 3.16)], storeys=(0, 1, 2, 3), doors=[]),
    dict(seg=[(52.3, 10.4), (62.5, 10.4)], storeys=(0, 1, 2, 3), doors=[]),
    dict(seg=[(52.3, 16.3), (62.5, 16.3)], storeys=(0, 1, 2, 3), doors=[]),
    dict(seg=[(58.0, 3.16), (58.0, 21.64)], storeys=(1,), doors=[2.0, 8.0, 14.0]),
    dict(seg=[(64.6, -3.0), (79.91, -3.0)], storeys=(1,), doors=[2.0, 9.0, 13.0]),
]

_PLOT = [(0.02, 24.42), (0.01, -2.13), (52.31, -2.16), (52.26, -12.59), (79.98, -12.58), (79.96, 24.46)]
SITE = dict(clear=[_PLOT], yard=[_PLOT], ground=GB, margin=3.0)

YARD = [
    (_PLOT, "grass_block"),
    (rect(44.3, 52.3, -2.2, 24.5), "polished_andesite"),                 # passage between B and C
    (rect(0, 52.3, -2.2, -2.0), "smooth_stone"),
    (rect(52.3, 80.0, -12.6, C_ST), "smooth_stone"),                     # street front of C
    (("path", [(13.73, 15.6), (17.0, 17.5), (21.0, 16.0), (25.0, 18.5), (30.0, 17.0), (36.0, 19.5),
               (41.0, 16.0), (44.5, 12.5)], 1.0), "polished_andesite"),
    (("path", [(25.0, 18.5), (24.0, 24.4)], 0.9), "polished_andesite"),
    (("path", [(44.3, 9.5), (44.3, 13.0)], 0.9), "polished_andesite"),
    (rect(64.6, 79.91, 3.16, 5.6), "spruce_planks"),                    # yard terraces C41-C43, G62
    (rect(62.5, 64.6, 5.0, 14.0), "spruce_planks"),                     # D59, E60, F61
    (("path", [(68.9, 3.2), (68.9, 9.0), (72.0, 14.0), (80.0, 16.0)], 1.0), "polished_andesite"),
    (("path", [(76.0, 3.2), (76.0, 8.0)], 0.8), "polished_andesite"),
    (("path", [(62.5, 8.1), (66.0, 9.5)], 0.8), "polished_andesite"),
    (("disc", (21.0, 20.5), 2.6), "sand"),                                  # play area (site plan item 2)
    (("disc", (31.5, 21.5), 1.8), "sand"),
    (("disc", (36.0, 14.5), 2.0), "moss_block"),
]


def extra(ctx):
    """Trees, hedges, benches, lamps, play equipment, gallery stair and doors."""
    for i, (a, b) in enumerate([(17.0, 22.5), (27.0, 14.5), (34.5, 22.5), (41.5, 21.5), (47.5, 19.5),
                                (70.0, 12.0), (76.5, 14.0), (66.0, 20.5), (73.5, 21.5), (48.5, 3.0)]):
        H.tree(ctx, a, b, i)
    for a in np.arange(65.0, 79.5, 1.3):
        H.shrub(ctx, a, 6.0)
    for b in np.arange(5.2, 14.0, 1.3):
        H.shrub(ctx, 65.0, b)
    for a in np.arange(53.0, 79.5, 2.6):
        H.shrub(ctx, a, -11.8)
    H.bench(ctx, 26.0, 21.0, -1, 0, 3)
    H.bench(ctx, 40.0, 19.0, 0, -1, 2)
    H.bench(ctx, 71.0, 17.5, 0, -1, 2)
    for a, b in ((20.0, 16.0), (35.0, 17.0), (46.0, 10.0), (70.0, 9.5)):
        H.lamp(ctx, a, b)
    y = ctx.ground
    # swing over the sand
    for b in (19.0, 22.0):
        for dy in range(1, 4):
            ctx.put(21.0, b, y + dy, H.FENCE0, only_air=False, mask=ctx.yard)
    for b in (20.0, 21.0):
        ctx.put(21.0, b, y + 3, "spruce_slab[type=top,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(21.0, b, y + 2, "chain[axis=y,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(21.0, b, y + 1, "spruce_slab[type=bottom,waterlogged=false]", only_air=False, mask=ctx.yard)
    # climbing frame on the small sand area
    for da in (-0.6, 0.6):
        for db in (-0.6, 0.6):
            for dy in (1, 2):
                ctx.put(31.5 + da, 21.5 + db, y + dy, H.FENCE0, only_air=False, mask=ctx.yard)
            ctx.put(31.5 + da, 21.5 + db, y + 3, "spruce_slab[type=bottom,waterlogged=false]", only_air=False,
                    mask=ctx.yard)
    # gallery: straight outdoor stair from the passage up to the deck (north face of C, slab at GB + 6),
    # climbing eastwards (+b is east-north-east here) to the deck's west end
    m = ctx.S.MASSES[ctx.MI["C4"]]
    ydeck = GB + H.levels(m)[2]
    x1, z1 = ctx.grid(51.3, -1.0)
    n = ydeck - y
    for j in range(n):
        x, z = x1 - (n - 1 - j), z1
        if ctx.inside(x, z) and not ctx.bld[x, z] and not ctx.protect[x, z]:
            ctx.sub[x, z, y + 1 + j] = ctx.bid("stone_brick_stairs[facing=east,half=bottom,shape=straight,"
                                               "waterlogged=false]")
            ctx.sub[x, z, y + 2 + j:y + 5 + j] = H.AIR
    # maisonette doors from the gallery (C52-C54)
    for b in (8.6, 14.8, 20.6):
        _door_in_wall(ctx, 52.3 + 0.4, b, ydeck, (-1, 0))


def _door_in_wall(ctx, a, b, yfloor, out):
    """Oak door in the facade cell at (a, b) whose outside is the local direction `out`."""
    x, z = ctx.grid(a, b)
    if not ctx.inside(x, z) or not ctx.bld[x, z]:
        return
    d = ctx.gdir(*out)
    f = H.FACING[d]
    ctx.sub[x, z, yfloor + 1] = ctx.bid(H.DOOR.format(f=f, h="lower"))
    ctx.sub[x, z, yfloor + 2] = ctx.bid(H.DOOR.format(f=f, h="upper"))
    ix, iz = x - d[0], z - d[1]
    if ctx.inside(ix, iz) and ctx.bld[ix, iz]:
        ctx.sub[ix, iz, yfloor + 1:yfloor + 3] = H.AIR


def build(G, P, ytop):
    import sys
    return H.build(sys.modules[__name__], G, P, ytop)


def build_atolli(ctx):
    """Hook for landmarks.build_landmarks()."""
    return build(ctx["G"], ctx["P"], ctx["ytop"])
