"""Asunto Oy Helsingin Ahdinlaituri (Hitas), Länsisatamankatu 41, Jätkäsaari: modelled as built.

Completed 12.12.2025 (Arkkitehtiryhmä A6, sales brochure data/raw/hitas/ahdinlaituri/esite.pdf): 212 flats and
four commercial spaces on plot 20830/4 between Länsisatamankatu (east), Melkinlaituri (south) and
Hyväntoivonpuisto (west). Five lift stairwells A-E round a courtyard shared by the whole block:

  * A: the tower on the Länsisatamankatu x Melkinlaituri corner, XIV storeys with a XV storey penthouse
    (three house saunas and a club room) next to a roof terrace with a glass railing (photos);
    lower five storeys dark grey-brown brick with shop windows (restaurant, shops), white concrete above
    with glazed balconies wrapping the street faces;
  * B: V storeys on Länsisatamankatu, dark brick, green roof;
  * C: IX storeys along Melkinlaituri, red brick below, white concrete above, the angled link to A dark;
  * D: VI storeys along the park, light beige brick, white top storey, plus-shaped roof structure;
  * E: III-IX storeys on the north edge, black-brown brick below, white concrete above.

Footprints: building register polygons 879921 (C), 879922 (A+B), 879462 (D+E), slightly simplified.
The site slopes: Melkinlaituri lies at y 65, Länsisatamankatu at y 69, the park and the north street at
y 68-71 (2021 DEM). Ground floors follow the streets they face (C 66, A 68, B 69, D 68, E 69/70) and the
courtyard slopes between them (SITE["ground_fn"]). Storeys 3 m, shop storeys 4 m.

Frame: a along the Melkinlaituri face of C from its south-west corner to the north-east, b to the
north-west (into the block). Elevations and plans: data/raw/hitas/ahdinlaituri/*.png.
"""
import numpy as np

import landmark_hitas_common as H
from landmark_hitas_common import rect

NAME = "As Oy Helsingin Ahdinlaituri (Hitas)"
# register 879921 (C): south-west corner -> south-east corner of the Melkinlaituri face (EPSG:3879)
_O, _U, _V = H.frame((25495215.10, 6671134.77), (25495243.51, 6671153.18), flip=True)
GB = 66                                    # reference floor (C); masses carry their own gb
OWN_IDS = (879462, 879921, 879922)

WC, DK = "white_concrete", "polished_deepslate"

# plot 20830/4 (Kiinteisto_alue WFS) in the local frame
_PLOT = [(-1.84, -6.88), (23.18, -6.88), (42.53, -29.43), (83.1, -28.07), (82.27, -20.15), (81.75, -7.54),
         (81.99, 3.51), (82.75, 13.14), (47.89, 19.29), (42.22, 37.38), (52.89, 35.47), (39.91, 65.45),
         (6.94, 75.62), (0.9, 51.05), (-1.49, 34.84), (-2.36, 23.02), (-1.97, -5.24)]
_SOUTH = [(-1.84, -6.88), (23.18, -6.88), (42.53, -29.43), (83.1, -28.07)]       # Melkinlaituri edge

_C = [(0, 0), (33.86, 0), (38.43, -8.13), (45.01, -4.42), (36.31, 11.01), (33.18, 11.01), (33.18, 14.16),
      (0, 14.16)]
_A = [(38.43, -8.13), (47.76, -24.2), (82.3, -24.2), (82.3, -10.1), (48.41, -10.1), (45.01, -4.42)]
_AP = rect(55.5, 75.0, -21.8, -12.4)
_B = rect(68.5, 82.0, -10.1, 5.9)
_D = [(1.73, 22.55), (14.08, 22.56), (17.23, 48.56), (12.6, 49.1), (12.73, 50.97), (5.16, 51.42),
      (3.7, 41.6), (1.5, 41.6), (0.8, 35.2), (2.7, 34.9)]
_E3 = [(3.22, 51.66), (9.59, 51.35), (11.09, 58.58), (5.07, 60.6)]
_E = [(5.07, 60.6), (41.55, 49.21), (46.73, 49.64), (39.86, 65.48), (10.86, 74.41), (7.77, 71.13)]

MASSES = [
    dict(name="Ap", poly=_AP, n=15, gb=68, s0=4, mat=WC, roof="gray_concrete"),
    dict(name="A", poly=_A, n=14, gb=68, s0=4, mat=WC, roof="gray_concrete", solar=True),
    dict(name="B", poly=_B, n=5, gb=69, s0=4, mat=DK, roof="gray_concrete"),
    dict(name="C", poly=_C, n=9, gb=66, s0=3, mat=WC, roof="gray_concrete", solar=True),
    dict(name="D", poly=_D, n=6, gb=68, s0=3, mat=WC, roof="gray_concrete"),
    dict(name="E3", poly=_E3, n=3, gb=69, s0=3, mat="deepslate_bricks", roof="gray_concrete"),
    dict(name="E", poly=_E, n=9, gb=70, s0=3, mat=WC, roof="gray_concrete", solar=True),
]
_GBM = {m["name"]: m["gb"] for m in MASSES}

# brick below (five storeys above the street, the brochure: white concrete elements "above the 5th
# storey"), white concrete above; the C-A link dark (south-east elevation)
PATCHES = [
    ("C", "e1", -99, 99, 0, 6, DK), ("C", "e2", -99, 99, 0, 6, DK), ("C", "e3", -99, 99, 0, 6, DK),
    ("C", None, -99, 99, 0, 6, "bricks"),
    ("A", None, -99, 99, 0, 5, DK),
    ("D", None, -99, 99, 0, 5, "white_terracotta"),
    ("E", None, -99, 99, 0, 5, "deepslate_bricks"),
]


# ------------------------------------------------------------------ openings
def _edge(poly, i):
    p = np.array(poly[i], float)
    return next(e for e in H.edges(poly) if np.allclose(e["p0"], p))


def _auto(name, poly, bands):
    """Regular window rows on every facade of a mass: bands of (k0, k1, kind, width, pitch, only, skip)."""
    out = {}
    for e in H.edges(poly):
        if e["len"] < 2.6:
            continue
        t0, t1 = H.t_of(e, *e["p0"]), H.t_of(e, *e["p1"])
        lo, hi = min(t0, t1), max(t0, t1)
        for (k0, k1, kind, w, p, only, skip) in bands:
            if (only and e["side"] not in only) or e["side"] in skip:
                continue
            n = int((hi - lo - 1.0 - w) // p) + 1
            if n <= 0:
                continue
            c0 = (lo + hi) / 2 - (n - 1) * p / 2
            for j in range(n):
                c = c0 + j * p
                out.setdefault((name, e["side"]), []).append((c - w / 2, c + w / 2, kind, tuple(range(k0, k1))))
    return out


def _door(out, name, poly, i, a, b, k=0, w=1.2, kind="door"):
    e = _edge(poly, i)
    t = H.t_of(e, a, b)
    out.setdefault((name, e["side"]), []).append((t - w / 2, t + w / 2, kind, (k,)))


_ST = ("b0", "a1")                       # street faces of A (Melkinlaituri, Länsisatamankatu)
OPENINGS = {}
for _nm, _poly, _bands in [
    ("C", _C, [(0, 6, "win", 1.5, 3.0, None, ()), (6, 9, "tall", 2.0, 3.0, None, ())]),
    ("A", _A, [(0, 1, "shop", 2.4, 3.0, _ST, ()), (0, 1, "win", 1.5, 3.0, None, _ST),
               (1, 5, "win", 1.5, 3.0, None, ()), (5, 14, "tall", 2.0, 3.0, None, _ST)]),
    ("B", _B, [(0, 1, "shop", 2.4, 3.0, ("a1",), ()), (0, 1, "win", 1.5, 3.0, None, ("a1",)),
               (1, 5, "win", 1.5, 3.0, None, ())]),
    ("D", _D, [(0, 5, "win", 1.5, 3.0, None, ()), (5, 6, "tall", 2.0, 3.0, None, ())]),
    ("E", _E, [(0, 5, "win", 1.3, 2.6, None, ()), (5, 9, "tall", 2.0, 3.0, None, ())]),
    ("E3", _E3, [(0, 3, "win", 1.5, 3.0, None, ())]),
    ("Ap", _AP, [(14, 15, "tall", 2.4, 3.0, None, ())]),
]:
    for _k, _v in _auto(_nm, _poly, _bands).items():
        OPENINGS.setdefault(_k, []).extend(_v)

# entrances (site plan arrows, elevations): street and courtyard doors of each stairwell, shop doors
for _args in [
    ("A", _A, 1, 60.0, -24.2), ("A", _A, 1, 52.0, -24.2), ("A", _A, 1, 72.0, -24.2),     # A + shops (Melk.)
    ("A", _A, 2, 82.3, -16.0), ("A", _A, 3, 64.0, -10.1),                               # restaurant, court
    ("B", _B, 1, 82.0, -2.0), ("B", _B, 1, 82.0, 3.5), ("B", _B, 3, 68.5, -1.0),         # B street, shop, court
    ("C", _C, 0, 19.0, 0.0), ("C", _C, 6, 19.0, 14.16),                                 # C street, court
    ("D", _D, 1, 15.6, 36.0),                                                            # D court (blue door)
    ("E", _E, 0, 24.0, 54.6), ("E", _E, 3, 26.0, 69.7),                                 # E court, street
]:
    _door(OPENINGS, *_args)
_door(OPENINGS, "Ap", _AP, 3, 55.5, -15.0, k=14)                                         # penthouse -> terrace
_door(OPENINGS, "Ap", _AP, 3, 55.5, -19.0, k=14, w=2.0, kind="tall")


# glazed balconies wrapping the white storeys of the tower: loggias in 5 m bays behind white mullions
def _bays(lo, hi, w=5.0, gap=1.2):
    out, t = [], lo
    while t + 1.8 <= hi:
        out.append((t, min(t + w, hi)))
        t += w + gap
    return out


RECESSES = ([dict(mass="A", side="b0", t0=t0, t1=t1, depth=1.6, storeys=range(5, 14), front="glazed",
                  floor=WC) for t0, t1 in _bays(48.6, 81.7)]
            + [dict(mass="A", side="a1", t0=t0, t1=t1, depth=1.6, storeys=range(5, 14), front="glazed",
                    floor=WC) for t0, t1 in _bays(-23.6, -10.7)])

# every flat has a glazed balcony: on the courtyard faces they are cantilevered
_GL = dict(depth=1.5, glazed=True)
BALCONIES = (
    [dict(mass="C", side="b1", t0=t, t1=t + 3.0, storeys=range(1, 9), **_GL) for t in (2.0, 9.0, 23.5, 29.5)]
    + [dict(mass="A", side="b1", t0=t, t1=t + 3.0, storeys=range(1, 14), **_GL) for t in (50.0, 56.5)]
    + [dict(mass="B", side="a0", t0=t, t1=t + 3.0, storeys=range(1, 5), **_GL) for t in (-7.0, 1.5)]
    + [dict(mass="D", side=_edge(_D, 1)["side"], t0=t, t1=t + 3.0, storeys=range(1, 6), **_GL)
       for t in (26.0, 41.0, 46.0)]
    + [dict(mass="E", side=_edge(_E, 0)["side"], t0=t, t1=t + 3.0, storeys=range(1, 9), **_GL)
       for t in (-3.0, 12.0, 18.0)]
)

# stairwells with lifts (floor plans: A central corridor with stairs at both ends of the lift lobby;
# B, C, D, E one stair each in the middle of the lamella)
CORES = {
    "A": dict(c=(61.0, -17.0), mass="Ap", path=[(60.0, -24.2), (61.0, -17.0), (64.0, -10.1)]),
    "B": dict(c=(75.0, -2.0), mass="B", path=[(68.5, -1.0), (75.0, -2.0), (82.0, -2.0)]),
    "C": dict(c=(19.0, 7.0), mass="C", path=[(19.0, 0.0), (19.0, 14.16)]),
    "D": dict(c=(9.0, 36.5), mass="D", path=[(15.6, 36.0), (9.0, 36.5)]),
    "E": dict(c=(26.0, 62.0), mass="E", path=[(24.0, 54.6), (26.0, 62.0), (26.0, 69.7)]),
}


# ------------------------------------------------------------------ interior walls
def _e_line(a, off):
    """Point on a line parallel to E's south face, `off` metres in (north)."""
    bs = 57.84 - 0.307 * (a - 13.48)
    return (a - 0.298 * off, bs + 0.955 * off)


_A_UP = range(1, 14)
PARTITIONS = [
    # A: central corridor (b -18.6 .. -16.6), flats on both sides (3rd floor plan, all floors)
    dict(seg=[(53.5, -18.6), (71.0, -18.6)], storeys=_A_UP, mass=("A", "Ap"), doors=[3.0, 8.0, 12.5, 16.5]),
    dict(seg=[(53.5, -16.6), (71.0, -16.6)], storeys=_A_UP, mass=("A", "Ap"), doors=[1.5, 10.0, 16.5]),
    dict(seg=[(60.1, -24.2), (60.1, -18.6)], storeys=_A_UP, doors=[]),
    dict(seg=[(62.9, -24.2), (62.9, -18.6)], storeys=_A_UP, doors=[]),
    dict(seg=[(72.1, -24.2), (72.1, -18.6)], storeys=_A_UP, doors=[]),
    dict(seg=[(56.3, -16.6), (56.3, -10.1)], storeys=_A_UP, doors=[]),
    dict(seg=[(65.3, -16.6), (65.3, -10.1)], storeys=_A_UP, doors=[]),
    dict(seg=[(70.8, -16.6), (70.8, -10.1)], storeys=_A_UP, doors=[]),
    dict(seg=[(71.0, -18.6), (71.0, -16.6)], storeys=_A_UP, doors=[]),
    dict(seg=[(53.5, -17.6), (44.0, -12.0)], storeys=_A_UP, doors=[]),
    # A, 3rd floor: rooms of A7-A12 (plan p. 28)
    dict(seg=[(67.0, -24.2), (67.0, -20.6)], storeys=(2,), doors=[2.0]),
    dict(seg=[(62.9, -20.6), (72.1, -20.6)], storeys=(2,), doors=[2.0, 6.5]),
    dict(seg=[(76.0, -24.2), (76.0, -20.6)], storeys=(2,), doors=[2.5]),
    dict(seg=[(79.2, -24.2), (79.2, -20.6)], storeys=(2,), doors=[2.5]),
    dict(seg=[(72.1, -20.6), (82.3, -20.6)], storeys=(2,), doors=[1.5, 5.5, 8.5]),
    dict(seg=[(70.8, -13.6), (82.3, -13.6)], storeys=(2,), doors=[3.0, 8.0]),
    dict(seg=[(76.5, -16.6), (76.5, -13.6)], storeys=(2,), doors=[1.5]),
    dict(seg=[(61.0, -16.6), (61.0, -10.1)], storeys=(2,), doors=[3.5]),
    dict(seg=[(56.3, -14.0), (61.0, -14.0)], storeys=(2,), doors=[2.0]),
    dict(seg=[(50.0, -24.2), (50.0, -18.0)], storeys=(2,), doors=[3.5]),
    dict(seg=[(55.0, -21.5), (60.1, -21.5)], storeys=(2,), doors=[2.5]),
    dict(seg=[(48.0, -14.5), (48.0, -10.1)], storeys=(2,), doors=[2.0]),
    # A ground floor: four shops / restaurant
    dict(seg=[(57.0, -24.2), (57.0, -18.6)], storeys=(0,), doors=[]),
    dict(seg=[(72.0, -24.2), (72.0, -18.6)], storeys=(0,), doors=[]),
    dict(seg=[(53.5, -18.6), (75.0, -18.6)], storeys=(0,), doors=[4.0, 18.0]),
    # C: corridor along the lamella, flats on both sides
    dict(seg=[(3.0, 6.1), (33.0, 6.1)], storeys=range(1, 9), door_every=5.0),
    dict(seg=[(3.0, 8.1), (33.0, 8.1)], storeys=range(1, 9), door_every=5.0),
    *[dict(seg=[(a, 0.0), (a, 6.1)], storeys=range(1, 9), doors=[]) for a in (7.0, 13.5, 25.0, 30.0)],
    *[dict(seg=[(a, 8.1), (a, 14.16)], storeys=range(1, 9), doors=[]) for a in (7.0, 13.5, 25.0, 30.0)],
    # D: corridor along the lamella, cross walls
    dict(seg=[(6.9, 23.0), (10.0, 50.0)], storeys=range(1, 6), door_every=5.0),
    dict(seg=[(8.9, 23.0), (12.0, 50.0)], storeys=range(1, 6), door_every=5.0),
    *[dict(seg=[(0.5, b), (17.0, b)], storeys=range(1, 6), doors=[]) for b in (29.0, 43.0)],
    # E: corridor parallel to the faces, cross walls
    dict(seg=[_e_line(8.0, 6.7), _e_line(40.0, 6.7)], storeys=range(1, 9), door_every=5.0),
    dict(seg=[_e_line(8.0, 8.7), _e_line(40.0, 8.7)], storeys=range(1, 9), door_every=5.0),
    *[dict(seg=[_e_line(a, 0.0), _e_line(a, 16.0)], storeys=range(1, 9), doors=[]) for a in (14.0, 34.0)],
]


# ------------------------------------------------------------------ site
def _ground(ctx):
    """Courtyard levels: inverse-distance blend of the ground floors round it, kerb at Melkinlaituri;
    outside the plot the terrain stays as it is."""
    A, B = ctx.A, ctx.B
    num = np.zeros(A.shape)
    den = np.zeros(A.shape)
    for m in MASSES:
        d = H.dist_poly(A, B, m["poly"])
        w = 1.0 / (d * d + 1.0)
        num += w * m["gb"]
        den += w
    g = np.minimum(num / den, 66.0 + 0.9 * H.dist_polyline(A, B, _SOUTH))
    return np.where(H.in_poly(A, B, _PLOT), np.rint(g), ctx.ytop_sub).astype(int)


SITE = dict(clear=[_PLOT], yard=[_PLOT], ground=GB, ground_fn=_ground, margin=3.0)

_PAVE = "polished_andesite"
YARD = [
    (_PLOT, "grass_block"),
    ([(-3, -8), (34, -8), (34, 0), (-3, 0)], "smooth_stone"),                        # Melkinlaituri side of C
    (rect(42, 84, -30, -24.2), "smooth_stone"),                                       # restaurant terrace
    (rect(-3, 14, 14.16, 22.5), _PAVE),                                               # west passage (park)
    (rect(68, 84, 5.9, 15), _PAVE),                                                   # east passage
    (("path", [(-2, 18), (10, 18.5), (22, 17.5), (36, 15), (48, 9), (60, 7.5), (68, 8), (83, 9.5)], 1.3), _PAVE),
    (("path", [(17, 20), (18.5, 30), (20, 42), (23, 52), (24, 54.6)], 1.0), _PAVE),
    (("path", [(24, 54.6), (32, 51.5), (40, 47), (46, 42)], 1.0), _PAVE),
    (("path", [(36, 15), (38, 24), (34, 33), (27, 38), (20, 42)], 0.9), _PAVE),
    (("path", [(19, 14.16), (19, 17.5)], 1.0), _PAVE),
    (("path", [(15.6, 36), (18.6, 36)], 0.9), _PAVE),
    (("path", [(64, -10.1), (62, 7.5)], 1.0), _PAVE),
    (("path", [(68.5, -1), (63, 2), (60, 7.5)], 0.9), _PAVE),
    (("path", [(1.2, 23), (1.8, 34), (3.0, 50.5)], 1.2), "smooth_stone"),            # park-side terraces
    (("disc", (54.0, -3.0), 2.4), "sand"),                                            # play area
    (("disc", (59.5, 1.5), 1.8), "sand"),
]


def extra(ctx):
    S, sub = ctx.S, ctx.sub
    AIR = H.AIR
    # retaining edge along the plot line where the courtyard/terrace stands above the street: stone, not dirt
    edge = ctx.yard & (H.dist_polyline(ctx.A, ctx.B, _PLOT + [_PLOT[0]]) < 1.2)
    dirt, wall = ctx.bid("dirt"), ctx.bid("stone_bricks")
    for x, z in zip(*np.nonzero(edge)):
        g = int(ctx.gmap[x, z])
        for y in range(g - 4, g):
            if sub[x, z, y] == dirt:
                sub[x, z, y] = wall
    # restaurant door on Länsisatamankatu: the street is a step above the floor, half slab in the notch
    x, z = ctx.grid(82.9, -16.0)
    if ctx.inside(x, z) and not ctx.bld[x, z]:
        y = 68 + 1
        if sub[x, z, y] == AIR:
            sub[x, z, y] = ctx.bid(H.SLAB_BOT)
    # green roofs (site plan): B, E3, D
    moss = ctx.bid("moss_block")
    for mass in ("B", "E3", "D"):
        m = H.roof_cells(ctx, mass, inset=1.0)
        for x, z in zip(*np.nonzero(m)):
            y = int(ctx.top[x, z]) + 1
            if sub[x, z, y] == AIR:
                sub[x, z, y] = moss
    # plus-shaped roof structure on D, technical room on E
    for poly, mass in ((rect(6.5, 12.5, 31.0, 43.0), "D"), (rect(4.5, 14.5, 34.5, 39.5), "D"),
                       (rect(14.0, 20.0, 62.0, 67.0), "E")):
        sel = H.in_poly(ctx.A, ctx.B, poly) & (ctx.mid == ctx.MI[mass])
        for x, z in zip(*np.nonzero(sel)):
            y = int(ctx.top[x, z])
            sub[x, z, y + 1:y + 3] = ctx.bid(WC)
            sub[x, z, y + 3] = ctx.bid(H.SLAB_BOT)
    # roof terrace of the tower west of the penthouse: deck, glass railing, tables, planters
    ia = ctx.MI["A"]
    terr = (ctx.mid == ia) & (ctx.A < 55.5)
    deck = ctx.bid(H.SLAB_BOT)
    panel = ctx.bid("polished_deepslate_slab[type=bottom,waterlogged=false]")
    glass = ctx.bid("glass")
    for x, z in zip(*np.nonzero(terr)):
        y = int(ctx.top[x, z]) + 1
        if sub[x, z, y] in (AIR, panel):
            sub[x, z, y] = deck
        elif sub[x, z, y + 1] == deck:                      # parapet with its cap -> glass railing on top
            sub[x, z, y + 1] = glass
    ytr = int(ctx.top[terr].max()) + 2 if terr.any() else None
    fence = "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
    if ytr:
        for a, b in ((50.0, -20.0), (52.0, -14.5), (47.0, -15.0)):
            ctx.put(a, b, ytr, fence, mask=terr)
            ctx.put(a, b, ytr + 1, "spruce_slab[type=bottom,waterlogged=false]", mask=terr)
        for a, b in ((54.0, -23.0), (53.5, -11.5), (44.5, -12.0), (49.0, -22.5)):
            ctx.put(a, b, ytr, "spruce_planks", mask=terr)
            ctx.put(a, b, ytr + 1, H.LEAVES.format(k="azalea"), mask=terr)
    # house sauna on the 15th storey (penthouse): spruce-lined room with benches
    ip = ctx.MI["Ap"]
    y14 = 68 + H.levels(S.MASSES[ip])[14]
    room = (ctx.mid == ip) & (ctx.A >= 67.0) & (ctx.A < 74.5) & (ctx.B >= -21.3) & (ctx.B < -15.5)
    inner = room.copy()
    for dx, dz in H.NB4:
        inner &= np.roll(np.roll(room, dx, 0), dz, 1)
    spr = ctx.bid("spruce_planks")
    for x, z in zip(*np.nonzero(room)):
        sub[x, z, y14] = spr
        if not inner[x, z]:
            for yy in (y14 + 1, y14 + 2):
                if sub[x, z, yy] != glass:
                    sub[x, z, yy] = spr
        elif ctx.A[x, z] >= 72.5:
            sub[x, z, y14 + 1] = ctx.bid("spruce_slab[type=top,waterlogged=false]")
    x, z = ctx.grid(68.5, -15.5)
    if ctx.inside(x, z):
        sub[x, z, y14 + 1:y14 + 3] = AIR
    # courtyard: trees on the planted islands, shrubs, benches, lamps, play equipment
    for i, (a, b) in enumerate([(24, 23), (29.5, 21), (31.5, 27.5), (25, 30), (22.5, 35), (28, 44.5),
                                (33.5, 43), (36.5, 38.5), (50, 3), (66, -6), (66, 3), (44, 1), (40, 7.5),
                                (8, 20), (-0.5, 45), (-1, 28)]):
        H.tree(ctx, a, b, i)
    for a, b in [(21, 26), (21.5, 31), (27, 34), (31, 36.5), (36, 32), (30, 41), (26, 47), (35, 46.5),
                 (47, -3), (49, -6), (62, -7.5), (45, 5)]:
        H.shrub(ctx, a, b)
    for b in np.arange(24.0, 50.0, 2.5):
        H.shrub(ctx, -1.5, b, "flowering_azalea")
    H.bench(ctx, 33.0, 19.0, 0, 1, 3)
    H.bench(ctx, 26.0, 40.5, 1, 0, 2)
    H.bench(ctx, 52.5, 3.5, 0, -1, 3)
    for a, b in [(12, 19.5), (30, 17), (45, 11), (66, 9), (21, 45), (36, 49)]:
        H.lamp(ctx, a, b)
    # swing over the larger sand disc, climbing frame on the small one
    for b in (-4.6, -1.4):
        y = ctx.gy_at(54.0, b)
        for dy in range(1, 4):
            ctx.put(54.0, b, y + dy, H.FENCE0, only_air=False, mask=ctx.yard)
    for b in (-3.6, -2.4):
        y = ctx.gy_at(54.0, b)
        ctx.put(54.0, b, y + 3, "spruce_slab[type=top,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(54.0, b, y + 2, "chain[axis=y,waterlogged=false]", only_air=False, mask=ctx.yard)
        ctx.put(54.0, b, y + 1, "spruce_slab[type=bottom,waterlogged=false]", only_air=False, mask=ctx.yard)
    for da in (-0.8, 0.0, 0.8):
        for db in (-0.8, 0.8):
            y = ctx.gy_at(59.5 + da, 1.5 + db)
            ctx.put(59.5 + da, 1.5 + db, y + 1, H.FENCE0, mask=ctx.yard)
            ctx.put(59.5 + da, 1.5 + db, y + 2, "spruce_slab[type=bottom,waterlogged=false]", mask=ctx.yard)
    # restaurant terrace tables on Melkinlaituri, allotment planters by the C-A link
    for a in np.arange(50.0, 81.0, 4.0):
        y = ctx.gy_at(a, -26.4)
        ctx.put(a, -26.4, y + 1, fence, mask=ctx.yard)
        ctx.put(a, -26.4, y + 2, "spruce_slab[type=bottom,waterlogged=false]", mask=ctx.yard)
    for j in range(6):
        a, b = 30.5 + 1.9 * j, -9.0 - 2.2 * j
        y = ctx.gy_at(a, b)
        ctx.put(a, b, y + 1, "spruce_planks", mask=ctx.yard)
        ctx.put(a, b, y + 2, H.LEAVES.format(k="flowering_azalea"), mask=ctx.yard)


def build(G, P, ytop):
    import sys
    return H.build(sys.modules[__name__], G, P, ytop)


def build_ahdinlaituri(ctx):
    """Hook for landmarks.build_landmarks()."""
    return build(ctx["G"], ctx["P"], ctx["ytop"])
