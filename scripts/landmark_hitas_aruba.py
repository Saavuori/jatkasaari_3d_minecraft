"""Asunto Oy Helsingin Aruba (Hitas), Barbadoksenkatu 4 / Kanariankatu 10, Jätkäsaari: modelled as designed.

Under construction (ready 8-10/2027 by the sales brochure), so the building register and the 2021 DEM know
nothing of it: the generic world has a fill heap of the construction phase here (y 73-74 where the street
is at y 64-65). This hook lowers that heap on the plot and in the two streets next to it and eases it back
with a ramp.

Design by Lahdelma & Mahlamäki (LMA), sales brochure 30.10.2025 (data/raw/hitas/aruba/esite.pdf):
an L-shaped brick block on the west corner of block 20079 (plot 20079/2, 26.0 x 55.75 m):

  * Barbadoksenkatu wing 14 m deep, 53.7 m long: VI storeys for 29.8 m from the corner, V beyond;
  * Kanariankatu wing 13.6 m deep, 25.9 m along the street: VI to 20 m from the corner, V beyond;
  * street faces: a patchwork of brick tones in multi-storey patches (cream, light salmon, salmon brown,
    red brown, dark red), a blue ground floor round the corner restaurant (Ravintola T1), red panels at the
    south end, narrow cantilevered steel balconies in front of the winter gardens (viherhuone);
  * courtyard faces light, with glazed balconies (two stacked per frame) and green entrance panels for
    stairwells A (inner corner, also from Kanariankatu) and B (south part, also from Barbadoksenkatu);
  * house sauna on the 6th floor behind the framed loggia on Barbadoksenkatu, flat roofs.

Frame: a along Kanariankatu from the west plot corner (Kanariankatu x Barbadoksenkatu) to the north-east,
b along Barbadoksenkatu to the south-east. Storey heights 4 + 3 m (drawings: +3.6 m, then 3.1 m).
"""
import numpy as np

import landmark_hitas_common as H
from landmark_hitas_common import rect

NAME = "As Oy Helsingin Aruba (Hitas)"
# plot 20079/2 corners (Kaavayksikot WFS): west corner -> north-east corner along Kanariankatu
_O, _U, _V = H.frame((25494786.5, 6671100.7), (25494809.1, 6671113.5))
GB = 65            # ground-floor slab: streets at +3.0-3.3 m N2000 (y 64-65 in the world), floor +3.82 m

L_BAR, D_BAR = 53.7, 14.0          # Barbadoksenkatu wing length / depth
L_KAN, D_KAN = 25.9, 13.6          # Kanariankatu wing (from the corner) / depth
B_VI, A_VI = 29.8, 20.0            # end of the VI-storey parts along each street

MASSES = [
    dict(name="barN", poly=rect(0, D_BAR, 0, B_VI), n=6, mat="calcite", roof="gray_concrete"),
    dict(name="barS", poly=rect(0, D_BAR, B_VI, L_BAR), n=5, mat="calcite", roof="gray_concrete"),
    dict(name="kanW", poly=rect(D_BAR, A_VI, 0, D_KAN), n=6, mat="calcite", roof="gray_concrete"),
    dict(name="kanE", poly=rect(A_VI, L_KAN, 0, D_KAN), n=5, mat="calcite", roof="gray_concrete"),
]

CR, WT, TC, BR, RT = "calcite", "white_terracotta", "terracotta", "bricks", "red_terracotta"
# facade tone patches: (mass, side, t0, t1, k0, k1, block); a0 = Barbadoksenkatu (t = b), b0 = Kanariankatu
# (t = a). Read off the 1:400 elevations (brochure p. 8); first match wins.
PATCHES = [
    # Barbadoksenkatu, ground floor
    (None, "a0", 0, 16.9, 0, 1, "blue_concrete"), (None, "a0", 16.9, 26.6, 0, 1, TC),
    (None, "a0", 26.6, 35.9, 0, 1, WT), (None, "a0", 35.9, 41.3, 0, 1, TC),
    (None, "a0", 41.3, 43.2, 0, 1, WT), (None, "a0", 43.2, 60, 0, 1, "red_concrete"),
    # Barbadoksenkatu, storeys 2-4
    (None, "a0", 0, 7.0, 1, 4, CR), (None, "a0", 7.0, 13.2, 1, 4, WT), (None, "a0", 13.2, 26.6, 1, 4, BR),
    (None, "a0", 26.6, 35.9, 2, 4, TC), (None, "a0", 26.6, 35.9, 1, 2, WT),
    (None, "a0", 35.9, 41.3, 3, 4, TC), (None, "a0", 35.9, 41.3, 2, 3, CR), (None, "a0", 35.9, 41.3, 1, 2, WT),
    (None, "a0", 41.3, 60, 1, 5, WT),
    # Barbadoksenkatu, storeys 5-6
    (None, "a0", 0, 10.3, 4, 7, TC), (None, "a0", 10.3, 16.9, 4, 7, CR), (None, "a0", 16.9, 18.4, 4, 7, WT),
    (None, "a0", 18.4, 23.0, 5, 7, TC), (None, "a0", 18.4, 26.6, 4, 5, WT), (None, "a0", 23.0, 26.6, 5, 7, WT),
    (None, "a0", 26.6, 35.9, 4, 7, TC), (None, "a0", 35.9, 41.3, 4, 5, RT),
    # Kanariankatu
    (None, "b0", 0, 13.8, 0, 1, "blue_concrete"), (None, "b0", 13.8, 30, 0, 1, WT),
    (None, "b0", 0, 8.4, 1, 4, CR), (None, "b0", 8.4, 15.6, 1, 3, RT), (None, "b0", 15.6, 30, 1, 3, WT),
    (None, "b0", 8.4, 20.0, 3, 7, TC), (None, "b0", 20.0, 30, 3, 7, CR), (None, "b0", 0, 8.4, 4, 7, WT),
    # courtyard: green entrance panels of stairwells A and B
    ("barN", "a1", 13.6, 18.3, 0, 1, "lime_terracotta"), ("barS", "a1", 41.3, 48.1, 0, 1, "lime_terracotta"),
    ("barS", "a1", 26.8, 28.3, 0, 2, "light_gray_concrete"), ("barS", "a1", 42.5, 44.5, 1, 3, "light_gray_concrete"),
]


def _rows(rows, kinds=None):
    """{k: [(t0, t1), ...]} -> opening tuples; kinds maps (t0, t1) -> kind (default win)."""
    out = []
    for k, ws in rows.items():
        for t0, t1 in ws:
            out.append((t0, t1, (kinds or {}).get((t0, t1), "win"), (k,)))
    return out


# window rows measured on the elevations (automatic extraction, checked by eye); balcony doors are "tall"
_A0 = {1: [(4.4, 6.6), (7.7, 9.7), (10.8, 12.6), (14.0, 16.0), (17.4, 19.4), (20.5, 22.5), (24.0, 25.9),
           (30.2, 31.8), (33.1, 35.3), (42.1, 43.8), (45.0, 46.5), (47.2, 49.6), (50.8, 52.5)],
       2: [(4.1, 6.6), (7.6, 9.7), (10.8, 12.6), (14.0, 16.3), (17.4, 19.4), (20.5, 22.5), (24.0, 26.1),
           (27.1, 28.6), (33.4, 35.3), (39.5, 40.8), (42.1, 43.8), (45.0, 46.5), (47.2, 49.6), (50.8, 52.5)],
       3: [(1.0, 3.1), (4.1, 6.6), (7.7, 9.7), (10.8, 12.6), (14.0, 16.3), (17.4, 19.4), (20.5, 22.5),
           (24.0, 26.1), (27.1, 28.6), (30.2, 31.9), (33.1, 35.3), (36.6, 37.9), (39.2, 40.7), (42.1, 43.6),
           (45.0, 46.5), (47.2, 49.6), (51.3, 53.0)],
       4: [(1.7, 3.1), (4.4, 6.6), (7.7, 9.7), (10.8, 12.6), (13.6, 16.6), (17.9, 19.4), (20.3, 22.7),
           (24.0, 26.1), (27.1, 28.6), (30.2, 31.8), (33.4, 35.3), (36.3, 37.8), (39.2, 40.8), (42.1, 43.6),
           (45.0, 46.5), (47.4, 49.6), (50.8, 52.5)],
       5: [(1.7, 3.1), (4.4, 6.0), (7.6, 9.2), (10.8, 12.6), (13.7, 16.0), (24.0, 25.9), (27.1, 28.6)]}
_B0 = {k: [(0.7, 2.7), (5.2, 6.9), (9.1, 11.0), (12.8, 14.5), (16.2, 18.4), (20.5, 21.9), (23.0, 25.2)]
       for k in (1, 2, 3, 4)}
_A1 = {1: [(17.0, 18.4), (20.3, 21.3), (23.7, 25.3), (27.4, 29.3), (30.0, 31.9), (32.8, 35.9), (38.3, 39.8),
           (44.7, 45.8), (47.0, 49.1), (50.5, 52.0)],
       2: [(16.7, 18.4), (19.9, 21.3), (23.7, 25.3), (27.4, 29.3), (30.5, 31.4), (32.6, 34.7), (38.3, 39.8),
           (41.8, 43.4), (47.7, 49.4), (50.5, 52.6)],
       3: [(16.7, 18.4), (19.9, 21.3), (23.2, 25.7), (26.8, 28.3), (29.5, 32.8), (35.0, 36.6), (39.7, 40.9),
           (44.7, 46.1), (47.0, 50.4)],
       4: [(16.7, 18.4), (19.9, 21.3), (23.2, 25.7), (26.8, 28.3), (30.3, 32.8), (39.7, 40.9), (44.7, 46.1),
           (47.5, 50.4)],
       5: [(16.7, 18.4), (19.9, 21.5), (23.2, 25.7), (26.8, 28.3)]}

OPENINGS = {
    # Barbadoksenkatu: restaurant glazing in blue panels, restaurant door, stairwell B door, B30 french window
    (None, "a0"): [(1.0, 3.4, "shop", (0,)), (4.4, 6.3, "shop", (0,)), (7.6, 9.8, "shop", (0,)),
                   (11.0, 13.0, "shop", (0,)), (14.1, 15.4, "door", (0,)), (17.4, 19.8, "high", (0,)),
                   (23.6, 25.9, "door", (0,)), (30.7, 32.0, "win", (0,)), (33.4, 35.2, "french", (0,)),
                   (38.4, 40.6, "high", (0,)), (41.8, 43.0, "door", (0,)), (48.4, 50.1, "high", (0,)),
                   (51.0, 52.8, "win", (0,))]
    + _rows(_A0),
    # Kanariankatu: restaurant windows and doors, stairwell A door, technical rooms
    (None, "b0"): [(0.7, 2.7, "shop", (0,)), (3.9, 5.0, "door", (0,)), (5.6, 8.4, "shop", (0,)),
                   (9.3, 10.4, "door", (0,)), (12.2, 13.2, "door", (0,)), (16.9, 18.0, "door", (0,)),
                   (20.9, 22.5, "high", (0,)), (24.0, 25.4, "door", (0,))]
    + _rows(_B0) + [(0.7, 2.7, "win", (5,)), (5.2, 6.7, "tall", (5,)), (8.7, 10.6, "dark", (5,)),
                    (13.1, 15.2, "dark", (5,)), (16.4, 18.3, "dark", (5,))],
    # courtyard face of the Barbadoksenkatu wing (t = b): doors of A and B, flat terraces
    ("barN", "a1"): [(14.2, 15.4, "door", (0,)), (16.0, 17.6, "win", (0,)), (23.6, 25.1, "door", (0,)),
                     (27.1, 28.1, "door", (0,))] + _rows({k: [w for w in v if w[1] <= B_VI] for k, v in _A1.items()}),
    ("barS", "a1"): [(30.0, 31.8, "win", (0,)), (33.2, 35.0, "door", (0,)), (36.8, 38.6, "win", (0,)),
                     (44.2, 45.4, "door", (0,)), (48.3, 49.7, "door", (0,)), (51.2, 52.9, "win", (0,))]
    + _rows({k: [w for w in v if w[0] >= B_VI] for k, v in _A1.items() if k < 5}),
    # courtyard face of the Kanariankatu wing (t = a): stairwell A glazing, flats
    (None, "b1"): [(14.2, 16.3, "shop", (0,)), (15.4, 16.3, "win", (1, 2, 3, 4, 5)),
                   (16.4, 17.8, "win", (1, 2, 3, 4, 5)), (19.5, 21.1, "win", (4,)), (22.1, 24.6, "win", (3, 4)),
                   (23.5, 25.0, "win", (1, 2)), (21.0, 21.9, "win", (1, 2, 3)),
                   # south gable of the Barbadoksenkatu wing (t = a < 14)
                   (1.8, 3.0, "door", (0,)), (10.2, 12.2, "win", (0,)), (5.0, 5.9, "win", (1, 2, 3, 4)),
                   (7.4, 8.3, "win", (1, 2, 3, 4))],
}

# winter-garden balconies on the streets (narrow, open steel), glazed balconies on the courtyard
_ST = dict(depth=1.3)
_GL = dict(depth=2.0, glazed=True)
BALCONIES = [
    dict(mass="barN", side="a0", t0=4.4, t1=7.0, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="barN", side="a0", t0=13.5, t1=16.4, storeys=(1, 2, 3, 4, 5), **_ST),
    dict(mass="barN", side="a0", t0=20.0, t1=22.9, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="barN", side="a0", t0=23.4, t1=26.4, storeys=(1, 2, 3, 4, 5), **_ST),
    dict(mass="barS", side="a0", t0=32.9, t1=35.9, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="barS", side="a0", t0=47.1, t1=50.0, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="kanW", side="b0", t0=16.0, t1=18.6, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="kanE", side="b0", t0=22.8, t1=25.4, storeys=(1, 2, 3, 4), **_ST),
    dict(mass="barS", side="a1", t0=46.0, t1=49.2, storeys=(1, 3, 4), **_GL),
    dict(mass="barS", side="a1", t0=49.8, t1=53.0, storeys=(2,), **_GL),
    dict(mass="barS", side="a1", t0=32.7, t1=35.9, storeys=(0, 1, 2), **_GL),
    dict(mass="barS", side="a1", t0=30.0, t1=32.9, storeys=(3, 4), **_GL),
    dict(mass="barN", side="a1", t0=26.8, t1=29.3, storeys=(2,), **_GL),
    dict(mass="barN", side="a1", t0=23.0, t1=25.8, storeys=(1, 3, 4, 5), depth=1.2),
    dict(mass="kanW", side="b1", t0=17.8, t1=21.0, storeys=(1, 2, 3), **_GL),
    dict(mass="kanE", side="b1", t0=22.1, t1=24.6, storeys=(4,), depth=1.2),
]

# sauna loggia of the 6th floor behind a framed opening (Barbadoksenkatu)
RECESSES = [dict(mass="barN", side="a0", t0=18.4, t1=23.0, depth=1.8, storeys=(5,), front="open",
                 floor="spruce_planks", frame="smooth_sandstone")]

# stair cores (brochure p. 16-17): A next to the inner corner, B in the south part of the Barbadoksenkatu wing
CORES = {
    "A": dict(c=(10.5, 10.3), mass="barN", path=[(12.7, 0.6), (12.2, 7.0), (12.6, 13.0), (13.6, 15.0)]),
    "B": dict(c=(9.4, 40.5), mass="barS", path=[(0.6, 42.4), (5.0, 42.0), (9.0, 43.0), (13.6, 44.8)]),
}

_UP = (1, 2, 3, 4, 5)
PARTITIONS = [
    # ground floor: restaurant, stores, B30, club room
    dict(seg=[(0, 16.9), (7.8, 16.9)], storeys=(0,), doors=[]),
    dict(seg=[(7.8, 0), (7.8, 16.9)], storeys=(0,), doors=[3.0, 9.0]),
    dict(seg=[(0, 29.6), (14, 29.6)], storeys=(0,), doors=[10.0]),
    dict(seg=[(0, 38.0), (7.0, 38.0)], storeys=(0,), doors=[3.5]),
    dict(seg=[(0, 46.5), (14, 46.5)], storeys=(0,), doors=[4.0, 11.0]),
    dict(seg=[(14, 8.6), (25.9, 8.6)], storeys=(0,), doors=[3.0, 8.0]),
    # flats, corridors (2nd floor plan, repeated on the floors above)
    dict(seg=[(7.8, 7.0), (7.8, 29.6)], storeys=_UP, doors=[5.4, 11.5, 19.2]),
    dict(seg=[(9.8, 15.5), (9.8, 29.6)], storeys=_UP, doors=[3.0]),
    dict(seg=[(7.8, 6.5), (23.7, 6.5)], storeys=_UP, doors=[1.0, 4.2, 12.7]),
    dict(seg=[(13.7, 8.6), (23.7, 8.6)], storeys=_UP, doors=[1.3]),
    dict(seg=[(0, 10.1), (7.8, 10.1)], storeys=_UP, doors=[]),
    dict(seg=[(0, 16.5), (7.8, 16.5)], storeys=_UP, doors=[]),
    dict(seg=[(0, 23.2), (7.8, 23.2)], storeys=_UP, doors=[]),
    dict(seg=[(0, 29.6), (14, 29.6)], storeys=_UP, doors=[]),
    dict(seg=[(9.8, 15.5), (14, 15.5)], storeys=_UP, doors=[]),
    dict(seg=[(0, 32.9), (7.8, 32.9)], storeys=_UP, doors=[]),
    dict(seg=[(0, 41.6), (7.8, 41.6)], storeys=_UP, doors=[]),
    dict(seg=[(0, 50.0), (7.8, 50.0)], storeys=_UP, doors=[]),
    dict(seg=[(7.8, 38.0), (14, 38.0)], storeys=_UP, doors=[]),
    dict(seg=[(7.8, 43.6), (14, 43.6)], storeys=_UP, doors=[]),
    dict(seg=[(7.8, 32.9), (7.8, 50.0)], storeys=_UP, doors=[1.5, 6.5, 11.0, 15.0]),
    dict(seg=[(7.8, 0), (7.8, 6.5)], storeys=_UP, doors=[]),
    dict(seg=[(18.8, 0), (18.8, 6.5)], storeys=_UP, doors=[]),
    dict(seg=[(21.6, 8.6), (21.6, D_KAN)], storeys=_UP, doors=[]),
    # rooms of the 2nd floor flats (A1-A7, B31-B34)
    dict(seg=[(4.5, 0), (4.5, 7.5)], storeys=(1,), doors=[5.0]),
    dict(seg=[(0, 7.5), (4.5, 7.5)], storeys=(1,), doors=[2.0]),
    dict(seg=[(13.7, 0), (13.7, 6.5)], storeys=(1,), doors=[3.5]),
    dict(seg=[(16.0, 0), (16.0, 6.5)], storeys=(1,), doors=[4.5]),
    dict(seg=[(18.8, 3.5), (23.0, 3.5)], storeys=(1,), doors=[2.0]),
    dict(seg=[(23.0, 0), (23.0, 8.6)], storeys=(1,), doors=[5.0]),
    dict(seg=[(18.0, 8.6), (18.0, 11.0), (21.6, 11.0)], storeys=(1,), doors=[1.5]),
    dict(seg=[(0, 13.4), (5.0, 13.4)], storeys=(1,), doors=[3.5]),
    dict(seg=[(5.0, 10.1), (5.0, 16.5)], storeys=(1,), doors=[4.5]),
    dict(seg=[(0, 19.8), (5.0, 19.8)], storeys=(1,), doors=[3.5]),
    dict(seg=[(0, 26.2), (7.8, 26.2)], storeys=(1,), doors=[4.0]),
    dict(seg=[(9.8, 21.0), (14, 21.0)], storeys=(1,), doors=[1.0]),
    dict(seg=[(9.8, 25.0), (14, 25.0)], storeys=(1,), doors=[1.0]),
    dict(seg=[(7.8, 33.5), (14, 33.5)], storeys=(1,), doors=[1.5]),
    dict(seg=[(0, 37.0), (7.8, 37.0)], storeys=(1,), doors=[5.5]),
    dict(seg=[(0, 46.0), (7.8, 46.0)], storeys=(1,), doors=[5.5]),
    dict(seg=[(7.8, 48.5), (14, 48.5)], storeys=(1,), doors=[1.5]),
    dict(seg=[(3.0, 50.0), (3.0, L_BAR)], storeys=(1,), doors=[1.5]),
]

_PLOT = rect(0, 26.0, 0, 55.75)
_COURT = [rect(D_BAR, 26.0, D_KAN, 55.75), rect(0, D_BAR, L_BAR, 55.75)]
SITE = dict(clear=[_PLOT], yard=_COURT, ground=GB, margin=3.0,
            cut=[rect(-16, 0, -14, 64), rect(0, 30, -14, 0), rect(0, 14, 55.75, 64)], ramp=12.0, slope=0.8)

YARD = [
    (_COURT[0], "grass_block"), (_COURT[1], "grass_block"),
    (rect(D_BAR, 16.6, 23.0, 37.0), "smooth_stone"),                  # terraces of the ground-floor flats
    (rect(D_BAR, 16.6, 47.5, 51.0), "smooth_stone"),
    (("path", [(14.0, 15.0), (18.0, 16.5), (26.0, 17.5)], 1.1), "polished_andesite"),
    (("path", [(14.0, 44.8), (20.0, 45.0), (26.0, 46.5)], 1.1), "polished_andesite"),
    (("path", [(20.3, 13.6), (20.3, 55.75)], 0.9), "polished_andesite"),
    (("path", [(0.0, 54.7), (26.0, 54.7)], 0.9), "polished_andesite"),
    (("disc", (23.3, 31.0), 2.3), "sand"),
    (("disc", (23.3, 23.0), 1.6), "moss_block"),
]


def extra(ctx):
    """Courtyard furniture, sauna, restaurant tables, roof vents."""
    S, sub = ctx.S, ctx.sub
    for i, (a, b) in enumerate([(17.5, 21.5), (24.5, 25.5), (17.5, 40.5), (24.5, 39.5), (17.0, 52.0),
                                (24.5, 52.5)]):
        H.tree(ctx, a, b, i)
    for b in np.arange(23.4, 37.0, 1.2):
        H.shrub(ctx, 16.9, b)
    for b in np.arange(47.6, 51.0, 1.2):
        H.shrub(ctx, 16.9, b)
    H.bench(ctx, 21.6, 28.0, -1, 0, 3)
    H.bench(ctx, 21.6, 36.0, -1, 0, 2)
    H.lamp(ctx, 21.2, 19.0)
    H.lamp(ctx, 21.2, 42.0)
    H.lamp(ctx, 21.2, 52.0)
    # swing frame over the sand
    y = ctx.ground
    for b in (29.6, 32.4):
        for dy in range(1, 4):
            ctx.put(23.3, b, y + dy, H.FENCE0, only_air=False, mask=ctx.yard)
    for b in (30.4, 31.6):
        ctx.put(23.3, b, y + 3, "spruce_slab[type=top,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(23.3, b, y + 2, "chain[axis=y,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(23.3, b, y + 1, "spruce_slab[type=bottom,waterlogged=false]", only_air=False, mask=ctx.yard)
    # 6th floor house sauna behind the loggia: spruce-lined room with benches
    m = S.MASSES[ctx.MI["barN"]]
    y5 = GB + H.levels(m)[5]
    room = (ctx.A >= 1.8) & (ctx.A < 7.5) & (ctx.B >= 17.5) & (ctx.B < 23.6) & (ctx.mid == ctx.MI["barN"])
    inner = room.copy()
    for dx, dz in H.NB4:
        inner &= np.roll(np.roll(room, dx, 0), dz, 1)
    spr = ctx.bid("spruce_planks")
    for x, z in zip(*np.nonzero(room)):
        sub[x, z, y5] = spr
        if not inner[x, z]:
            for yy in (y5 + 1, y5 + 2):
                if sub[x, z, yy] != ctx.bid("glass"):
                    sub[x, z, yy] = spr
        elif ctx.A[x, z] >= 5.5:
            sub[x, z, y5 + 1] = ctx.bid("spruce_slab[type=top,waterlogged=false]")
    # sauna door towards the loggia side corridor
    x, z = ctx.grid(4.0, 17.5)
    if ctx.inside(x, z):
        sub[x, z, y5 + 1:y5 + 3] = H.AIR
    # restaurant tables (oak fence leg + spruce slab top) and chairs along Barbadoksenkatu
    rest = (ctx.mid == ctx.MI["barN"]) & (ctx.A > 1.5) & (ctx.A < 6.0) & (ctx.B > 1.5) & (ctx.B < 15.5)
    fence = "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
    for a in (2.6, 4.8):
        for b in np.arange(2.5, 15.0, 3.0):
            x, z = ctx.grid(a, b)
            if ctx.inside(x, z) and rest[x, z] and sub[x, z, GB + 1] == H.AIR:
                sub[x, z, GB + 1] = ctx.bid(fence)
                sub[x, z, GB + 2] = ctx.bid("spruce_slab[type=bottom,waterlogged=false]")
    # roof vents and the access ladder over the south gable
    for (a, b, mass) in [(4.0, 8.0, "barN"), (10.0, 22.0, "barN"), (5.0, 38.0, "barS"), (10.0, 50.0, "barS"),
                         (17.0, 4.0, "kanW"), (23.0, 6.0, "kanE")]:
        x, z = ctx.grid(a, b)
        if ctx.inside(x, z) and ctx.mid[x, z] == ctx.MI[mass]:
            yt = int(ctx.top[x, z])
            sub[x, z, yt + 1] = ctx.bid("polished_andesite")
            sub[x, z, yt + 2] = ctx.bid("smooth_stone_slab[type=bottom,waterlogged=false]")


def build(G, P, ytop):
    import sys
    return H.build(sys.modules[__name__], G, P, ytop)


def build_aruba(ctx):
    """Hook for landmarks.build_landmarks()."""
    return build(ctx["G"], ctx["P"], ctx["ytop"])
