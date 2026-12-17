"""Katajanokka terminal (Viking Line): the 1937 customs warehouse K8 (Gunnar Taucher; terminal since 1977) with its
2008 glass extension toward the quay, berths EK6 / EK7, the cruise quay ERA, the EKL quay (east of Allas and the
SkyWheel), the marshalling field, check-in booths and furniture.

Measured: register footprint of K8, quay edges (snapped to the model's sea edge), OSM parking / fences / bus stop.
From the orthophoto: the glass extension outline, the EK6 bow linkspan and the marshalling field (guesses for sizes).
"""
import math

import shapely
from shapely.geometry import Polygon

import satama_geom as geom
import satama_kit as K
from satama_kit import Frame

EKL_Q = [(3400.0, -68.0), (3714.0, 142.0)]           # EKL / EK6 quay (OSM Katajanokan laituri), east of SkyWheel
K8_Q = [(3701.0, 168.0), (3880.0, 214.0), (3900.0, 224.0)]   # quay in front of K8 (EK7 end)
ERA_Q = [(3914.0, 264.0), (4166.0, 92.0), (4204.0, 50.0), (4279.0, -1.0)]  # cruise quay ERA
EK6_SPAN = ((3704.0, 158.0), (0.83, 0.56))           # EK6 bow linkspan (face, landward axis): guess from the ortho
K8 = Polygon(geom.K8)
K8_EXT = Polygon([(3808.7, 176.8), (3872.9, 200.1), (3878.0, 201.0), (3874.0, 214.0), (3803.0, 189.0)])
FIELD = Polygon([(3690.0, 100.0), (3712.0, 70.0), (3800.0, 118.0), (3790.0, 152.0), (3760.0, 150.0)])
PORT = shapely.unary_union([Polygon(o["pts"]) for o in K.osm_of("katajanokka", "port")]).buffer(20)
K8_GROUND = 64


def build(wr, notes):
    floors = [K8_GROUND, K8_GROUND + 5, K8_GROUND + 10]
    K.old_terminal(wr, "Katajanokka K8", K8, floors, K8_GROUND + 14, K8_GROUND + 17,
                   wall="smooth_sandstone", band=K.GLASS, roof="gray_concrete",
                   operator=("VIKING LINE", "red_concrete"),
                   sign=("VIKING LINE", K8_GROUND + 16, "red_concrete", "white_concrete"))
    glass_extension(wr)
    span = K.linkspan(wr, "EK6", EK6_SPAN[0], EK6_SPAN[1], 12, 6)
    skip = _span_skip(span, 12, 6)
    K.quay(wr, EKL_Q, "EKL/EK6", bollard=13.0, mast=45.0, mast_h=18, skip=skip)
    K.quay(wr, K8_Q, "EK7 K8 quay", bollard=13.0, mast=45.0, mast_h=18, skip=skip)
    K.quay(wr, ERA_Q, "ERA", bollard=15.0, mast=50.0, mast_h=18)
    for name, p, u in (("EK6", (3606.0, 58.0), (0.83, 0.56)), ("EK7", (3780.0, 185.0), (0.97, 0.24)),
                       ("ERA", (4070.0, 135.0), (0.83, -0.56)), ("EKL", (3476.0, -29.0), (0.83, 0.56))):
        K.paint_text(wr, Frame(p, u), 0.0, 0.0, name, K.PAINT, scale=2)
    marshalling(wr)
    checkin(wr)
    for o in K.osm_of("katajanokka", "parking"):
        if len(o["pts"]) >= 4:
            K.parking_bays(wr, o["pts"])
    K.port_fences(wr, "katajanokka", PORT)
    fr = Frame((3848.0, 120.0), (1.0, 0.0))
    K.bus_shelter(wr, fr, -2.0, 0.0, wr.gy(3848, 120), length=4)
    for p in ((3760.0, 160.0), (3700.0, 110.0), (3900.0, 210.0)):
        K.cctv(wr, math.floor(p[0]), math.floor(p[1]))
    c = (3800, 125)
    wr.sign(c[0], c[1], wr.gy(*c) + 2, "north", ["Katajanokan", "terminaali", "Viking Line"], wall=False)
    notes.append("Katajanokka K8 rebuilt with the 2008 glass extension")
    return {}


def glass_extension(wr):
    """The 2008 glass extension (Ari Bungers) on the quay side of K8: a two-storey glazed hall."""
    K.clear_register(wr, K8_EXT, pad=0)
    cells = K.cells_in(K8_EXT)
    rim = K.edge_set(cells)
    for x, z in cells:
        if not wr.ok(x, z) or K8.contains(shapely.Point(x + 0.5, z + 0.5)):
            continue
        wr.footprint(x, z)
        R = K8_GROUND + 10
        wr.set(x, z, K8_GROUND, "smooth_stone")
        wr.set(x, z, K8_GROUND + 5, "polished_andesite")
        for y in range(K8_GROUND + 1, R):
            if (x, z) in rim:
                wr.set(x, z, y, "white_concrete" if (x + 2 * z) % 6 == 0 or y == K8_GROUND + 5 else K.GLASS)
            elif y != K8_GROUND + 5:
                wr.set(x, z, y, K.AIR)
        wr.set(x, z, R, K.GLASS if (x, z) not in rim else "white_concrete")
        if (x, z) not in rim and (x + z) % 3 == 0:
            wr.set(x, z, K8_GROUND + 6, K.stairs("south"))      # lounge seats facing the sea
    wr.count("K8 glass extension", at=(3840, 195))


def marshalling(wr):
    """Car lanes parallel to the passenger corridor (direction ~ (0.77, 0.64)), 3.5 m apart, numbered."""
    f = Frame((3690.0, 100.0), (0.77, 0.64))
    lanes = {}
    for x, z in K.cells_in(FIELD):
        s, t = f.st(x, z)
        k = math.floor(t / 3.5)
        if t - k * 3.5 < 0.9:
            wr.set(x, z, wr.gy(x, z), K.PAINT)
            lanes.setdefault(k, []).append(s)
    n = 0
    for k, ss in sorted(lanes.items()):
        if len(ss) < 15:
            continue
        n += 1
        K.paint_text(wr, Frame(f.w(max(ss) - 2.0, k * 3.5 + 1.0), (-f.v[0], -f.v[1])), 0.0, 0.0, str(n), K.PAINT_Y)
    wr.count("Katajanokka marshalling lanes", n, at=(3745, 110))


def checkin(wr):
    """Check-in booths at the field entrance (guess): four lanes with booths, a canopy and barriers."""
    f = Frame((3712.0, 70.0), (0.77, 0.64))
    s_b = 6.0
    lanes, lw = 4, 4.0
    g = wr.gy(*[math.floor(v) for v in f.w(s_b, 8.0)])
    for k in range(lanes + 1):
        t = 2.0 + k * lw
        K.checkin_booth(wr, f, s_b - 1.0, t - 1.0, wr.gy(*[math.floor(v) for v in f.w(s_b, t)]))
        if k < lanes:
            K.boom_barrier(wr, f, s_b + 3.0, t + 1.0, lw - 1)
    for x, z in K.cells_in(f.rect(s_b - 3, s_b + 4, 0.0, 2.0 + lanes * lw + 2.0)):
        wr.set(x, z, g + 7, "white_concrete")
        s, t = f.st(x, z)
        if abs(s - (s_b - 2.5)) < 0.6 and int(t) % 6 == 1:
            for y in range(wr.gy(x, z) + 1, g + 7):
                wr.set(x, z, y, "light_gray_concrete")
        if abs(s - (s_b - 3)) < 0.7:
            wr.set(x, z, g + 6, "red_concrete")
    wr.count("Katajanokka check-in lanes", lanes, at=tuple(math.floor(v) for v in f.w(s_b, 8)))


def _span_skip(f, length, half):
    def skip(x, z):
        s, t = f.st(x, z)
        return -3 <= s <= length + 3 and -half - 3 <= t <= half + 3
    return skip
