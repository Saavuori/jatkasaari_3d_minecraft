"""South Harbour (Eteläsatama): the Olympia terminal (berths EO1, EO2), the Makasiini quay (EMA) and the Market
Square end quay (Pakkahuoneenlaituri). Port equipment only around the Market Square.

Measured: register footprints, quay edges (snapped to the model's sea edge), OSM bus stops / fences / parking.
From the orthophoto: the EO2 bow linkspan position (guess for its size). Interior layout: guess.
"""
import math

import shapely
from shapely.geometry import Polygon

import satama_geom as geom
import satama_kit as K
from satama_kit import Frame

OLYMPIA_Q = [(3234.0, 318.0), (3254.0, 355.0), (3299.0, 400.0), (3321.0, 445.0), (3333.0, 462.0)]  # EO2, model sea edge
EO1_Q = [(3380.0, 495.0), (3448.0, 620.0)]           # EO1
EMA_Q = [(3057.0, 57.0), (3247.0, 293.0)]            # Makasiini quay (EMA), construction behind it
MARKET_Q = [(3051.0, -66.0), (3058.0, 64.0)]         # Pakkahuoneenlaituri at the Market Square end
EO2_SPAN = ((3362.0, 479.0), (0.68, 0.73))           # bow linkspan at the corner (face, landward axis): guess
M1 = Polygon(geom.OLYMPIA_M1)
PORT = shapely.unary_union([Polygon(o["pts"]) for o in K.osm_of("south", "port")]).buffer(20)
STAGING = [(3057.0, 143.0), (3075.0, 129.0), (3158.0, 230.0), (3140.0, 245.0)]   # OSM parking: lorry staging
M1_GROUND = 64        # ground floor block y (from the model)


def build(wr, notes):
    f, L = K.old_terminal(wr, "Olympia", M1, [M1_GROUND, M1_GROUND + 5], M1_GROUND + 9, M1_GROUND + 11,
                          wall="white_concrete", band=K.GLASS, roof="white_concrete", solar=True,
                          operator=("TALLINK SILJA", "blue_concrete"),
                          sign=("OLYMPIATERMINAALI", M1_GROUND + 10, "blue_concrete", "white_concrete"))
    span = K.linkspan(wr, "EO2", EO2_SPAN[0], EO2_SPAN[1], 12, 6)
    K.quay(wr, OLYMPIA_Q, "EO2 Olympia", bollard=13.0, mast=45.0, mast_h=18, skip=_span_skip(span, 12, 6))
    K.quay(wr, EO1_Q, "EO1", bollard=13.0, mast=45.0, mast_h=18, skip=_span_skip(span, 12, 6))
    K.quay(wr, EMA_Q, "EMA Makasiini", bollard=13.0, mast=50.0, mast_h=18)
    K.quay(wr, MARKET_Q, "Market Square quay", bollard=13.0, mast=None, coping=True)
    for name, p, u in (("EO2", (3265.0, 376.0), (0.68, 0.73)), ("EO1", (3405.0, 560.0), (0.43, 0.9)),
                       ("EMA", (3147.0, 175.0), (0.63, 0.78))):
        K.paint_text(wr, Frame(p, u), 0.0, 0.0, name, K.PAINT, scale=2)
    K.parking_bays(wr, STAGING, stall=3.5, depth=16.0)        # lorry staging lanes
    for o in K.osm_of("south", "parking"):
        if len(o["pts"]) >= 4 and o["pts"] != STAGING:
            K.parking_bays(wr, o["pts"])
    K.port_fences(wr, "south", PORT)
    for (x, z) in ((3184.0, 427.0), (3167.0, 431.0), (3177.0, 496.0)):
        fr = Frame((x, z), (0.0, 1.0))
        K.bus_shelter(wr, fr, -2.0, 0.0, wr.gy(math.floor(x), math.floor(z)), length=4)
    c = (3260, 446)
    wr.sign(c[0], c[1], wr.gy(*c) + 2, "west", ["Olympiaterminaali", "Olympia Terminal"], wall=False)
    for p in ((3300.0, 440.0), (3360.0, 500.0)):
        K.cctv(wr, math.floor(p[0]), math.floor(p[1]))
    notes.append(f"Olympia terminal rebuilt, frame length {L:.0f} m")
    return {"olympia_length_m": round(L, 1)}


def _span_skip(f, length, half):
    def skip(x, z):
        s, t = f.st(x, z)
        return -3 <= s <= length + 3 and -half - 3 <= t <= half + 3
    return skip
