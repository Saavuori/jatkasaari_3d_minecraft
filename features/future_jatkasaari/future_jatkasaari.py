"""Jätkäsaari as planned: the blocks, parks and squares that are zoned or designed but not built yet (Dec 2026).

Hook for build.py, called once per tile right after park.build_park and before build_trees:

    rep = future_jatkasaari.build_future_jatkasaari(ctx)
    # ctx["future_mask"]:  bool (W, D), every cell built on or landscaped (plots, parks, repaved streets, canal)
    # ctx["future_label"]: int32 (W, D), nonzero on new building footprints only

ctx needs G, P, ytop, dem, sea, label, rasterize, place_tree (and optionally deck). ytop and sea are updated in place
where the ground is levelled or the canal is dug, so the tree step that follows sees the new ground.

Sources and the plot table: data/raw/future/research.md. Geometry:
- Plots: City of Helsinki WFS avoindata:Kaavayksikot (plan units of the plans in force, with use class and permitted
  floor area), saved in data/raw/future/wfs_Kaavayksikot.json (EPSG:3879). A plot is built only if the building
  register has nothing on it (all candidates were checked against the 2026 orthophoto: empty, parking or site).
- Building areas: the zoning map (WMS avoindata:Ajantasa_asemakaava, data/raw/future/wms/) was read by eye for the
  permitted storeys and the tall parts; the building masses are generated: Jätkäsaari perimeter blocks along every
  plot edge that faces a street, park or water (depth 12-14 m), courtyards where plots meet.
- Keskuskortteli (central block, Skanska "Jätkän syke", ONE Architects, not yet zoned): the city's location map and
  competition text (5-storey podium, towers of 24, 18 and 16 storeys), on the street parcel it will replace.
- Ahdinallas plots (plan 12655 / 12750, Royal Areena Oy): the plan's absolute height limits (+17.7 ... +117.5 m).

- Storeys: the plan's maximum per plot, stepped down section by section (and the block opened where needed) until
  the gross floor area is about 1.15 x the permitted k-m2.

Tiled build: plots are built only in a grid that holds them whole. Parks (some are bigger than a tile margin) are
built in part, from the full park geometry and a fixed level. All randomness is seeded by plot id or world cell, and
world positions come from config.GX0/GZ0 (_O), so the halves of a plot or park on a tile seam match (checked by
scripts/test_future_jatkasaari.py). Each plot or park is processed on a small window of the grid (fast: ~3 s a tile).
Left to other hooks: Bunkkeri, Naurunkatu 1, Hyväntoivonpuisto, and the three Hitas sites: their exact write areas
(computed from landmark_hitas_*.py site data) get no building or park of ours; their street cut and ramp are paved
here and only lowered by the Hitas hooks.
Block states: only states that are already in out/palette.json (see PALETTE_NOTE).
"""
import json
import zlib
from pathlib import Path

import numpy as np
from scipy import ndimage
from shapely.geometry import LineString, Polygon, box as shp_box, shape
from shapely.ops import unary_union
from shapely import affinity
import shapely

import config as C

PAD = 18              # grid window margin around a plot or park
from config import RAW as C_RAW  # noqa: E402
RAW = C_RAW / "future"
AIR = 0
PALETTE_NOTE = "no new block states: everything below is in out/palette.json"

# ------------------------------------------------------------------ block states (all in out/palette.json)
GRASS = "grass_block[snowy=false]"
LIGHT = "light[level=13,waterlogged=false]"
DOOR = "oak_door[facing={f},half={h},hinge=left,open=false,powered=false]"
LADDER = "ladder[facing={f},waterlogged=false]"
BENCH = "spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
FENCE = "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
BARS = "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"
SLAB = "spruce_slab[type=bottom,waterlogged=false]"
SOLAR = "daylight_detector[inverted=false,power=0]"
LEAF_BED = "azalea_leaves[distance=1,persistent=true,waterlogged=false]"
FLOWERS = ["allium", "cornflower", "oxeye_daisy", "azure_bluet", "pink_tulip", "dandelion", "poppy"]
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

# Facade palettes. The plans ask for brick: 12555 and 12643 "dark outer facades, light courtyard facades";
# Melkinlaituri illustrations show varied light, beige, red and grey brick; the Keskuskortteli render is pale.
STYLES = {
    "dark": dict(out=["bricks", "nether_bricks", "brown_terracotta", "gray_terracotta", "deepslate_bricks",
                      "mud_bricks", "red_terracotta", "polished_deepslate", "terracotta"],
                 court=["white_terracotta", "calcite", "smooth_sandstone", "white_concrete"]),
    "mixed": dict(out=["white_terracotta", "light_gray_terracotta", "bricks", "smooth_sandstone", "terracotta",
                       "gray_terracotta", "calcite", "yellow_terracotta", "brown_terracotta", "mud_bricks",
                       "red_terracotta", "light_gray_concrete"],
                  court=["white_terracotta", "calcite", "smooth_sandstone", "white_concrete",
                         "light_gray_terracotta"]),
    "light": dict(out=["calcite", "white_concrete", "smooth_quartz", "light_gray_concrete"],
                  court=["calcite", "smooth_quartz"]),
    "office": dict(out=["light_gray_concrete", "gray_concrete", "polished_andesite", "white_concrete",
                        "cyan_terracotta", "smooth_stone"],
                   court=["light_gray_concrete", "white_concrete"]),
    "arena": dict(out=["light_gray_concrete", "white_concrete", "polished_andesite", "smooth_stone"],
                  court=["light_gray_concrete"]),
    "pavilion": dict(out=["dark_oak_planks", "spruce_planks", "birch_planks"], court=["spruce_planks"]),
}
ROOFS = ["gray_concrete", "light_gray_concrete", "gray_concrete", "polished_andesite"]

# ------------------------------------------------------------------ the plots
# key: (plan, plan-unit id without the 091020 prefix) as in Kaavayksikot.kaavayksikkotunnus[5:]
# S = storeys (plan maximum read from the zoning map, see research.md), parts = taller/lower parts:
#   ("box", x, z, half_along, half_across, S or None, H or None)  world coords, axes of the plot's main direction;
#   H = absolute roof height (m N2000) from the plan instead of storeys.
# kind: "AK" perimeter block (depth 13), "A" low rows (depth 11), "K" office (4 m storeys), "pav" small pavilion.
P_ = dict
PLOTS = {
    # --- Saukonlaituri north (plan 12270, 2014; 12643, 2020), Keskuskortteli neighbours
    ("12270", "000600001"): P_(name="20060 Panamankatu", S=6, kind="AK", style="dark", status="zoned"),
    ("12270", "000590001"): P_(name="20059 Panamankatu", S=6, kind="AK", style="dark", status="zoned"),
    ("12270", "000610001"): P_(name="20061/1 Karibiankatu", S=5, kind="AK", style="dark", status="zoned"),
    ("12270", "000610002"): P_(name="20061/2 Karibiankatu", S=6, kind="AK", style="dark", status="zoned"),
    ("12270", "000610003"): P_(name="20061/3 Karibiankatu", S=6, kind="AK", style="dark", status="zoned"),
    ("12270", "000610004"): P_(name="20061/4 Karibiankatu", S=7, kind="AK", style="dark", status="zoned"),
    ("12270", "000610005"): P_(name="20061/5 Karibiankatu", S=8, kind="AK", style="dark", status="zoned"),
    ("12643", "000620002"): P_(name="20062/2 Saukonkatu 8", S=7, kind="AK", style="dark", status="under construction"),
    ("12643", "000620003"): P_(name="20062/3 Saukonkatu 4", S=7, kind="AK", style="dark", status="under construction"),
    ("12643", "000620004"): P_(name="20062/4 Bahamankuja 4", S=7, kind="AK", style="dark",
                               parts=[("box", 561, 999, 9, 9, 13, None)], status="under construction"),
    # --- Saukonkanava island (12270; 12447, 2018: three storeys along the canal)
    ("12270", "000560001"): P_(name="20056 Panamankatu 7 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12270", "000570001"): P_(name="20057 Panamankatu 9 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12447", "000630004"): P_(name="20063 Poseidoninkuja 3 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12447", "000640004"): P_(name="20064 Panamanranta 7 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12447", "000650003"): P_(name="20065 Poseidoninkuja 4", S=3, kind="AK", depth=14, style="mixed", status="zoned"),
    ("12447", "000660003"): P_(name="20066 Panamanranta 3", S=3, kind="AK", style="mixed", status="zoned"),
    ("12270", "000580001"): P_(name="20058 Panamankuja 2 (KTY-2, marina)", S=3, kind="pav", area=260,
                               style="office", status="plot offered 2026"),
    ("12270", "000550001"): P_(name="20055 Panamankatu 5 (P, service)", S=1, kind="pav", area=150,
                               style="pavilion", status="zoned"),
    # --- Saukonkanava south blocks (12555, 2019)
    ("12555", "000720004"): P_(name="20072/4 Kuubankatu 7", S=6, kind="AK", style="dark", status="plot sale"),
    ("12555", "000720003"): P_(name="20072/3 Kuubankatu 5", S=5, kind="AK", style="dark", status="plot sale"),
    ("12555", "000730008"): P_(name="20073 Karibianranta 16", S=7, kind="AK", style="dark", status="plot sale"),
    ("12555", "000730011"): P_(name="20073 Kuubankatu 8", S=6, kind="AK", style="dark", status="plot sale"),
    ("12555", "000730012"): P_(name="20073 Haitinkuja 4", S=6, kind="AK", style="dark", status="plot sale"),
    ("12555", "000730007"): P_(name="20073 Karibianranta 18", S=7, kind="AK", style="dark", status="plot sale"),
    ("12555", "000730013"): P_(name="20073 Haitinkuja 2", S=6, kind="AK", style="dark", status="plot sale"),
    ("12555", "000740006"): P_(name="20074 Haitinkuja 1", S=6, kind="AK", style="dark", status="plot sale 2025"),
    ("12555", "000740005"): P_(name="20074 Kanariankatu 9", S=6, kind="AK", style="dark", status="plot sale 2025"),
    ("12663", "000770002"): P_(name="20077 Samoankuja 1", S=6, kind="AK", style="mixed", status="zoned"),
    ("12663", "000770003"): P_(name="20077 Samoankuja 1 b", S=6, kind="AK", style="mixed", status="zoned"),
    # --- Melkinlaituri (12500, 2019; 12842, 2024)
    ("12500", "000790004"): P_(name="20079/1+3 Kiribatinkatu 1", S=5, kind="AK", style="mixed",
                               status="under construction"),
    ("12500", "000860001"): P_(name="20086/1 Tulimaankatu 1", S=5, kind="AK", style="mixed", status="plot sale 2026"),
    ("12500", "000860011"): P_(name="20086/11 Barbadoksenkatu 10 (A)", S=3, kind="A", style="mixed",
                               status="plot sale 2026"),
    ("12500", "000870001"): P_(name="20087/1 Tulimaankatu 3", S=5, kind="AK", style="mixed", status="zoned"),
    ("12500", "000870002"): P_(name="20087/2 Neptunuksenkatu 7 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12500", "000870003"): P_(name="20087/3 Tulimaankatu 5", S=4, kind="AK", style="mixed", status="zoned"),
    ("12500", "000870004"): P_(name="20087/4 Neptunuksenkatu 5 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12500", "000880001"): P_(name="20088/1 Tulimaankatu 7", S=5, kind="AK", style="mixed", status="zoned"),
    ("12500", "000880002"): P_(name="20088/2 Neptunuksenkatu 3 (A)", S=3, kind="A", style="mixed", status="zoned"),
    ("12500", "000840010"): P_(name="20084 Tongankuja 10 (A)", S=3, kind="A", style="mixed", status="sold 2024"),
    ("12500", "000840008"): P_(name="20084/1 Vanuatunkatu 1", S=4, kind="AK", style="mixed", status="sold 2024"),
    ("12500", "000840009"): P_(name="20084 Tongankuja 8 (A rows)", S=3, kind="A", style="mixed", status="sold 2024"),
    ("12500", "000890001"): P_(name="20089/1 Neptunuksenkatu (KL kiosk)", S=1, kind="pav", area=260,
                               style="pavilion", status="zoned"),
    ("12500", "000890002"): P_(name="20089/2 Neptunuksenkatu (KL kiosk)", S=1, kind="pav", area=260,
                               style="pavilion", status="zoned"),
    # --- Länsisatamankatu (12272, 2015: block 20026; 12608, 2020; 12331, 2015)
    ("12272", "000260008"): P_(name="20026/8 Länsisatamankatu 20a", S=7, kind="K", style="office",
                               status="free business plot"),
    ("12272", "000260011"): P_(name="20026/10 Messipojankuja 11", S=7, kind="K", style="office",
                               status="free business plot"),
    ("12272", "000260012"): P_(name="20026/10 Länsisatamankatu 20b", S=7, kind="K", style="office",
                               parts=[("box", 681, 798, 10, 10, 12, None)], status="free business plot"),
    ("12608", "008330001"): P_(name="20833/1 Länsisatamankatu 27", S=8, kind="AK", style="mixed",
                               parts=[("box", 718, 981, 9, 9, 15, None)], status="zoned"),
    ("12608", "008340004"): P_(name="20834/2 Atlantinkatu 8d", S=8, kind="AK", style="mixed", status="zoned"),
    ("12608", "008340005"): P_(name="20834/3 Atlantinkatu 8c", S=8, kind="AK", style="mixed", status="zoned"),
    ("12331", "008320004"): P_(name="20832/4 Länsisatamankatu 33b", S=7, kind="AK", style="mixed", status="zoned"),
    # --- Ahdinallas (12750, 2023; 12655, 2021): Royal Areena Oy, timetable uncertain
    ("12750", "008350001"): P_(name="20835 KL-1 Länsisatamankatu (offices)", S=None, H=17.7, kind="K",
                               style="office", parts=[("box", 884, 1390, 9, 9, None, 38.2),
                                                      ("box", 906, 1384, 10, 9, None, 60.0)],
                               status="zoned, uncertain"),
    ("12655", "008360002"): P_(name="20836/2 Tyynenmerenkatu 27", S=None, H=14.0, kind="K", style="office",
                               parts=[("box", 905, 1471, 12, 11, None, 64.5)], status="zoned, uncertain"),
    ("12655", "008360003"): P_(name="20836/3 Tyynenmerenkatu 29 (arena + tower)", S=None, H=32.0, kind="arena",
                               style="arena", parts=[("box", 865, 1582, 11, 10, None, 117.5)],
                               status="zoned, uncertain (Royal Arena)"),
    # --- Saukonpaasi shore pavilions (11030)
    ("11030", "000240003"): P_(name="20024/3 Saukonpaadenranta 1 (sauna)", S=1, kind="pav", area=220,
                               style="pavilion", status="winter swimming place, built 2026-27"),
    ("11030", "000410001"): P_(name="20041 Saukonpaadenranta 3 (KL)", S=2, kind="pav", area=260,
                               style="pavilion", status="zoned"),
}

# Keskuskortteli: not zoned yet; on the street parcel 'Tyynenmerenkatu 6a' (plan 8043) that it replaces.
# property-register parcel 091-020-9906-0011 'Tyynenmerenkatu 6a' (12,343 m2), world x, z; first edge = north-west
KESKUS_PARCEL_W = [(557.5, 888.8), (658.3, 831.5), (661.9, 837.2), (664.3, 841.6), (666.4, 846.3), (668.7, 852.5),
                   (687.8, 912.8), (688.8, 919.2), (688.2, 924.3), (686.0, 929.7), (682.5, 934.2), (672.8, 946.2),
                   (662.2, 958.4), (645.7, 978.4), (630.4, 999.4), (627.1, 1001.1), (624.9, 1000.5), (619.1, 996.1),
                   (615.9, 991.8)]
KESKUS = dict(name="Keskuskortteli (Skanska 'Jätkän syke', ONE Architects)",
              inset=3.0, inset_north=9.0, S=5, depth=15, style="light",
              towers=[(612, 978, 11, 11, 24), (572, 898, 11, 11, 18), (676, 902, 10, 10, 16)],
              status="design competition won 2023, reservation 2025, plan in preparation")

PARKS = {
    ("12500", "099030027"): dict(name="Neptunuksenpuisto", play=True),
    ("12842", "099030027"): dict(name="Neptunuksenpuisto (east end)", play=False),
    ("12500", "099030025"): dict(name="Tulimaanpuisto", play=True),
    ("12500", "099030026"): dict(name="Naurunpuisto", play=False),
    ("12270", "099030022"): dict(name="Poseidoninpuisto", play=True),
    ("12270", "099030023"): dict(name="Tritoninpuisto", play=False),
    ("12842", "099040004"): dict(name="Ahdinranta (beach park)", play=False, beach=True),
}
# streets and squares of the new areas (repaved where the ground is still a building site)
STREET_PLANS = {"12270", "12447", "12555", "12500", "12842", "12663", "12643", "12655", "12750", "12608"}
CANAL_UNITS = {("12270", "099090002"), ("12447", "099090002")}      # Saukonkanava
# Saukonnokanallas small-boat basin: the 'vl' water area inside LV 099060017 (plan 12270), read from the zoning map
BASIN_W = [(238.75, 1438.75), (352.5, 1386.25), (380.0, 1446.25), (265.0, 1495.0)]

# Sites handled by other modules / left alone (world x0, z0, x1, z1)
EXCLUDE_BOXES = [(1060, 1000, 1200, 1125)]            # Bunkkeri swimming centre + Bunkkerinaukio
# Hitas landmark hooks (landmark_hitas_*.py, run after this one): their write areas are computed from their own site
# data (see _hitas_masks), so nothing of this module is overwritten and nothing is built twice.
HITAS_MODULES = ("landmark_hitas_aruba", "landmark_hitas_atolli", "landmark_hitas_ahdinlaituri")
EXCLUDE_UNITS = {("12500", "000790002"),               # As Oy Helsingin Aruba (Barbadoksenkatu 4), Hitas agent
                 ("12331", "099030024")}               # Hyväntoivonpuisto
# Naurunkatu 1 (landmark_naurunkatu1): south corner and frame
_N1_O = np.array([25495012.9265417, 6670919.33801335])
_N1_NW = np.array([25494964.4687944, 6670965.21243358])


# ------------------------------------------------------------------ helpers
def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell (same in every tile)."""
    v = (int(wx) * 73856093) ^ (int(wz) * 19349663) ^ (int(salt) * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def _hs(*a):
    return zlib.crc32(repr(a).encode()) & 0xFFFFFFFF


_UNITS = None


def _units():
    global _UNITS
    if _UNITS is None:
        feats = json.load(open(RAW / "wfs_Kaavayksikot.json", encoding="utf-8"))["features"]
        _UNITS = []
        for f in feats:
            p = f["properties"]
            _UNITS.append(dict(key=(p["kaavatunnus"], p["kaavayksikkotunnus"][5:]), use=p["kayttotarkoitusluokka_koodi"],
                               area_right=p.get("rakennusoikeus"), addr=p.get("osoite"), geom=shapely.make_valid(shape(f["geometry"])).buffer(0)))
    return _UNITS


def _unit(key):
    for u in _units():
        if u["key"] == key:
            return u
    return None


def _g(geom):
    """EPSG:3879 geometry -> current grid coordinates."""
    return shapely.transform(geom, lambda c: np.column_stack((c[:, 0] - C.E0, C.N0 - c[:, 1])))


# world position of local index (0, 0). The hook works on windows of the tile grid (a plot plus a margin), so every
# function below takes local arrays and uses _O for world coordinates and world-seeded hashes.
_O = [0, 0]


def _window(ctx, geom, pad, fn):
    """Run fn(local_ctx, local_rasterize, to_local, sl) on the grid window around `geom` (grid coordinates)."""
    W, D = ctx["ytop"].shape
    bx0, bz0, bx1, bz1 = geom.bounds
    x0, z0 = max(int(bx0) - pad, 0), max(int(bz0) - pad, 0)
    x1, z1 = min(int(np.ceil(bx1)) + pad, W), min(int(np.ceil(bz1)) + pad, D)
    sl = (slice(x0, x1), slice(z0, z1))
    lctx = dict(ctx)
    for k in ("G", "ytop", "dem", "sea", "label", "deck"):
        if ctx.get(k) is not None:
            lctx[k] = ctx[k][sl]
    w, d = x1 - x0, z1 - z0
    wb = shp_box(x0, z0, x1, z1)
    lrast = lambda geoms: ctx["rasterize"](list(geoms), w, d)                        # noqa: E731
    # (a geometry inside the window is only shifted: clipping would reorder its ring and move the facade sections)
    def to_local(q, clip=True):
        return affinity.translate(q if (not clip or wb.contains(q)) else q.intersection(wb), -x0, -z0)
    saved = list(_O)
    _O[0], _O[1] = saved[0] + x0, saved[1] + z0
    try:
        return fn(lctx, lrast, to_local, sl)
    finally:
        _O[0], _O[1] = saved


def _w2g(x, z):
    return x - _O[0], z - _O[1]


def _whole(geom, W, D, pad=2):
    x0, z0, x1, z1 = geom.bounds
    return x0 >= pad and z0 >= pad and x1 <= W - pad and z1 <= D - pad


def _angle(poly):
    """Direction (unit vector) of the longest edge of the minimum rotated rectangle."""
    r = poly.minimum_rotated_rectangle
    pts = np.array(r.exterior.coords)[:4]
    e = [pts[(i + 1) % 4] - pts[i] for i in range(4)]
    v = max(e, key=lambda a: np.hypot(*a))
    v = v / (np.hypot(*v) or 1)
    if v[0] < 0 or (v[0] == 0 and v[1] < 0):
        v = -v
    return v


def _box(cx, cz, ha, hb, u):
    n = np.array([-u[1], u[0]])
    c = np.array([cx, cz], float)
    pts = [c + u * sa * ha + n * sb * hb for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    return Polygon(pts)


def _hitas_masks(W, D, zone=False):
    """Cells the Hitas hooks can write, in the current grid, from their own site data (landmark_hitas_common.build:
    masses + margin, plot ('clear'), yard, street cut, extras inside the plot). Returns (all, core)."""
    import importlib
    import landmark_hitas_common as H
    hit_all = np.zeros((W, D), bool)
    hit_core = np.zeros((W, D), bool)
    hit_zone = np.zeros((W, D), bool)          # with the ramp zone (for the test's overlap report)
    # The Hitas modules live in their own feature folders; put those on the path here, so the masks never depend
    # on whether a Hitas feature happened to run earlier in the same build (one-tile builds differed otherwise).
    import sys
    for modname in HITAS_MODULES:
        d = str(Path(__file__).resolve().parent.parent / modname.replace("landmark_", ""))
        if d not in sys.path:
            sys.path.append(d)
    for modname in HITAS_MODULES:
        try:
            S = importlib.import_module(modname)
        except ImportError:
            continue
        site = S.SITE
        margin, ramp = site.get("margin", 3.0), site.get("ramp", 0.0)        # ramp only sizes the window
        pts = [p for m in S.MASSES for p in m["poly"]] + [p for k in ("clear", "yard", "cut")
                                                           for poly in site.get(k, []) for p in poly]
        pad = margin + 4 + ramp
        amin, amax = min(p[0] for p in pts) - pad, max(p[0] for p in pts) + pad
        bmin, bmax = min(p[1] for p in pts) - pad, max(p[1] for p in pts) + pad
        cs = []
        for a in (amin, amax):
            for b in (bmin, bmax):
                e = S._O[0] + a * S._U[0] + b * S._V[0]
                n = S._O[1] + a * S._U[1] + b * S._V[1]
                cs.append((int(np.floor(e - C.E0)), int(np.floor(C.N0 - n))))
        x0, x1 = max(min(c[0] for c in cs) - 3, 0), min(max(c[0] for c in cs) + 4, W)
        z0, z1 = max(min(c[1] for c in cs) - 3, 0), min(max(c[1] for c in cs) + 4, D)
        if x1 <= x0 or z1 <= z0:
            continue
        gx, gz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
        e = C.E0 + gx + 0.5 - S._O[0]
        n = C.N0 - (gz + 0.5) - S._O[1]
        A, B = e * S._U[0] + n * S._U[1], e * S._V[0] + n * S._V[1]
        core = np.zeros(gx.shape, bool)
        for m in S.MASSES:
            core |= H.in_poly(A, B, m["poly"]) | (H.dist_poly(A, B, m["poly"]) < margin)
        for k in ("clear", "yard"):
            for poly in site.get(k, []):
                core |= H.in_poly(A, B, poly)
        # street cut: cleared above the street level. Its ramp zone (ramp m round the cut) only lowers columns whose
        # ytop is above the ramp line; everything built here sets ytop to its ground, so the ramp leaves it alone.
        cut = np.zeros(gx.shape, bool)
        for poly in site.get("cut", []):
            cut |= H.in_poly(A, B, poly)
        hit_core[x0:x1, z0:z1] |= ndimage.binary_dilation(core, iterations=1)
        hit_all[x0:x1, z0:z1] |= ndimage.binary_dilation(core | cut, iterations=2)
        if zone:
            rz = np.zeros(gx.shape, bool)
            for poly in site.get("cut", []):
                rz |= H.dist_poly(A, B, poly) < ramp
            hit_zone[x0:x1, z0:z1] |= core | cut | rz
    return (hit_all, hit_core, hit_zone) if zone else (hit_all, hit_core)


# ------------------------------------------------------------------ main
def build_future_jatkasaari(ctx):
    G, P, ytop, dem, sea = ctx["G"], ctx["P"], ctx["ytop"], ctx["dem"], ctx["sea"]
    label, rasterize = ctx["label"], ctx["rasterize"]
    deck = ctx.get("deck")
    W, D, H = G.shape
    _O[0], _O[1] = C.GX0, C.GZ0
    rast = lambda geoms: rasterize(list(geoms), W, D)     # noqa: E731  (explicit size: works in any caller)
    fmask = np.zeros((W, D), bool)
    flabel = np.zeros((W, D), np.int32)
    ctx["future_mask"], ctx["future_label"] = fmask, flabel
    rep = dict(name="future_jatkasaari", plots=[], parks=[], notes=[], built=0, skipped=0)
    gridbox = shp_box(C.E0 - 50, C.N0 - D - 50, C.E0 + W + 50, C.N0 + 50)
    units = [u for u in _units() if u["geom"].intersects(gridbox)]
    if not units:
        rep["notes"].append("no plan units in this grid")
        return rep

    # cells nobody else may lose: existing register buildings, other modules' sites, bridges
    protect = ndimage.binary_dilation(label > 0, iterations=1)
    if deck is not None:
        protect |= deck
    for x0, z0, x1, z1 in EXCLUDE_BOXES:
        gx0, gz0 = _w2g(x0, z0)
        gx1, gz1 = _w2g(x1, z1)
        protect[max(gx0, 0):max(min(gx1, W), 0), max(gz0, 0):max(min(gz1, D), 0)] = True
    ex = [_g(u["geom"]).buffer(1.0) for u in units if u["key"] in EXCLUDE_UNITS]
    u_ = (_N1_NW - _N1_O) / np.linalg.norm(_N1_NW - _N1_O)
    v_ = np.array([u_[1], -u_[0]])
    n1 = Polygon([_N1_O + a * u_ + b * v_ for a, b in ((-3, -3), (70, -3), (70, 56), (-3, 56))])
    ex.append(_g(n1))
    if ex:
        protect |= rast(ex)

    # Hitas sites: `hit_all` = building + 3 m margin, plot, yard and street cut (+2 m): nothing of ours but paving;
    # `hit_core` = the same without the street cut (+1 m): no paving either. The cut is paved here and only lowered
    # by the Hitas hook (top block kept); its ramp zone round the cut only lowers columns whose ytop stands above
    # the ramp line, and everything built here has ytop at its ground, so the surfaces meet without steps.
    hit_all, hit_core = _hitas_masks(W, D)
    protect_pave = protect | hit_core
    protect = protect | hit_all
    rep["hitas_cells"] = dict(all=int(hit_all.sum()), core=int(hit_core.sum()))

    bplots = unary_union([_g(u["geom"]) for u in units if u["use"] not in ("L", "V", "W")])
    streets = [u for u in units if u["use"] in ("L", "LV") and u["key"][0] in STREET_PLANS]

    # ---- canal first (changes sea / ytop), then streets, then plots and parks on top
    _dig_canal(ctx, units, rast, protect, fmask, rep)

    # ---- plots
    for key, spec in PLOTS.items():
        u = _unit(key)
        if u is None:
            rep["notes"].append(f"plan unit {key} not found")
            continue
        g = _g(u["geom"])
        if not g.intersects(shp_box(0, 0, W, D)):
            continue
        if not _whole(g, W, D):
            rep["skipped"] += 1
            continue
        r = _window(ctx, g, PAD, lambda lc, lr, T, sl: _build_plot(
            lc, lr, key, spec, T(g), u, T(bplots), protect[sl], fmask[sl], flabel[sl]))
        rep["plots"].append(r)
        rep["built"] += 1
    gk = Polygon([_w2g(x, z) for x, z in KESKUS_PARCEL_W])
    r = None
    if gk.intersects(shp_box(0, 0, W, D)) and _whole(gk, W, D):
        r = _window(ctx, gk.buffer(10), PAD, lambda lc, lr, T, sl: _build_keskus(
            lc, lr, units, protect[sl], fmask[sl], flabel[sl], *lc["ytop"].shape))
    if r:
        rep["plots"].append(r)
        rep["built"] += 1

    # ---- parks
    street_geom = unary_union([_g(u["geom"]) for u in units if u["use"] == "L"])
    for key, spec in PARKS.items():
        u = _unit(key)
        if u is None:
            continue
        g = _g(u["geom"])
        if not g.intersects(shp_box(0, 0, W, D)):
            continue
        # parks are built in part where they do not fit the grid: everything is placed from the full park
        # geometry and world-cell hashes, so the parts in neighbouring tiles match
        rep["parks"].append(_window(ctx, g, PAD, lambda lc, lr, T, sl: _build_park(
            lc, lr, key, spec, T(g, clip=False), T(street_geom, clip=False), protect[sl], fmask[sl])))

    # ---- streets and squares of the new areas: repave building-site ground
    n = _pave_streets(ctx, rast, streets, bplots, protect_pave, fmask)
    rep["street_cells"] = n
    rep["future_cells"] = int(fmask.sum())
    rep["building_cells"] = int((flabel > 0).sum())
    return rep


# ------------------------------------------------------------------ ground
SITE_KEEP = {"gray_concrete", "polished_andesite", "stone_bricks", "light_blue_concrete", "cobblestone",
             "spruce_planks", "water"}


def _base(state):
    return state.split(":")[-1].split("[")[0]


def _level(ctx, cells_x, cells_z, gy, surf_id):
    """Set the ground of these cells to y = gy with the given surface block; clear everything above."""
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    dirt, stone = P("dirt"), P("stone")
    for x, z in zip(cells_x, cells_z):
        yt = int(ytop[x, z])
        if yt > gy:
            G[x, z, gy + 1:] = AIR
        else:
            G[x, z, gy + 1:] = AIR
            G[x, z, max(yt - 2, 0):gy] = dirt
            if yt - 3 > 0:
                G[x, z, yt - 3] = stone
        G[x, z, gy] = surf_id
        ytop[x, z] = gy


def _ground_y(ctx, mask):
    """Finished street level around a plot: low percentile of the 2021 DEM (site mounds and surcharge
    embankments stand higher), clipped to the plan's spot heights in Jätkäsaari (+2.8 ... +7.5 m)."""
    d = ctx["dem"][mask]
    if not len(d):
        return 65
    h = float(np.clip(np.percentile(d, 25), 2.8, 7.0))
    return int(62 + round(h))


# ------------------------------------------------------------------ buildings
def _build_plot(ctx, rast, key, spec, g, u, bplots, protect, fmask, flabel):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    pid = f"{key[0]}:{key[1]}"
    plot = rast([g]) & ~protect
    if plot.sum() < 20:
        return dict(name=spec["name"], plot=pid, notes=["plot protected / empty"])
    kind = spec["kind"]
    ring = rast([g.buffer(6)]) & ~rast([g])
    gy = _ground_y(ctx, ring | plot)
    u_dir = _angle(g)

    if kind == "pav":
        # small pavilion: rectangle of the given area in the middle of the plot, plot's direction
        a = spec.get("area", 200)
        c = g.representative_point()
        L_, B_ = np.sqrt(a * 1.6), np.sqrt(a / 1.6)
        fp = _box(c.x, c.y, L_ / 2, B_ / 2, u_dir).intersection(g.buffer(-1.0))
        bmask = rast([fp]) & plot
    elif kind in ("arena", "K"):
        # offices and the arena fill their plot (1.5 m off the edge); big plots keep an inner light court
        inner = g.buffer(-1.5, join_style=2)
        core = g.buffer(-(1.5 + spec.get("depth", 18)), join_style=2)
        zone = inner if (kind == "arena" or core.is_empty or core.area < 150) else inner.difference(core)
        bmask = rast([zone]) & plot
    else:
        depth = spec.get("depth", 11 if kind == "A" else 13)
        others = bplots.difference(g.buffer(0.01))
        front = g.boundary.difference(others.buffer(0.8))
        if front.is_empty:
            front = g.boundary
        zone = g.intersection(front.buffer(depth, cap_style=2, join_style=2))
        bmask = rast([zone]) & plot
    # tall parts (towers) take their whole box
    for _, x, z, ha, hb, S, Hm in spec.get("parts", []):
        gx, gz = _w2g(x, z)
        bmask |= _rast_local(_box(gx, gz, ha, hb, u_dir), W, D) & plot
    if kind not in ("pav", "arena"):
        bmask = _tidy(bmask, plot)
    if bmask.sum() < 12:
        return dict(name=spec["name"], plot=pid, notes=["no building area"])

    seeds = _segment_seeds(g, bmask)
    sec = _sections(bmask, seeds)
    right = u["area_right"]
    S_sec, bmask, sec = _fit_storeys(pid, spec, kind, bmask, sec, len(seeds), right, u_dir, plot)
    ys = _roof_map(spec, kind, bmask, gy, u_dir, sec, S_sec)
    rep = _make_building(ctx, pid, spec, kind, bmask, plot, ys, gy, sec, len(seeds))
    # ground and courtyard
    court = plot & ~bmask
    _courtyard(ctx, pid, court, bmask, gy, spec)
    fmask |= plot
    flabel[bmask] = 1
    floor = int(rep.pop("_floor_area"))
    rep.update(name=spec["name"], plot=pid, status=spec.get("status"), ground_y=gy,
               world_bbox=[int(np.nonzero(plot)[0].min() + _O[0]), int(np.nonzero(plot)[1].min() + _O[1]),
                           int(np.nonzero(plot)[0].max() + _O[0]), int(np.nonzero(plot)[1].max() + _O[1])],
               footprint_m2=int(bmask.sum()), floor_area_m2=floor, permitted_k_m2=right,
               ratio=round(floor / right, 2) if right else None)
    return rep


def _tidy(bmask, plot):
    """Fill slivers: courtyard bits under ~6 m wide become building."""
    court = plot & ~bmask
    thin = court & ~ndimage.binary_opening(court, iterations=2)
    bmask = bmask | (thin & ndimage.binary_dilation(bmask, iterations=1))
    lab, n = ndimage.label(plot & ~bmask)
    for i in range(1, n + 1):
        m = lab == i
        if ndimage.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1].max() < 3:
            bmask |= m
    return bmask


def _sections(bmask, seeds):
    """Facade section index per cell (-1 outside): nearest seed on the plot outline."""
    sec = np.full(bmask.shape, -1, np.int32)
    xs, zs = np.nonzero(bmask)
    d2 = (xs[:, None] + 0.5 - seeds[None, :, 0]) ** 2 + (zs[:, None] + 0.5 - seeds[None, :, 1]) ** 2
    sec[xs, zs] = np.argmin(d2, axis=1)
    return sec


GROSS = 1.15          # gross floor area / permitted k-m² (stairs, walls, technical space are outside k-m²)


def _fit_storeys(pid, spec, kind, bmask, sec, nsec, right, u_dir, plot):
    """Storeys per facade section. The plan gives the maximum (S) and a floor-area cap (k-m²): sections step down
    from S toward S_min in a fixed (plot-seeded) order until the gross area fits, and if that is not enough, some
    sections are left out, which opens the block (Jätkäsaari's semi-open perimeter blocks). Tall parts stay."""
    S = spec.get("S")
    S_sec = np.full(nsec, S or 0, np.int32)
    if not S or not right or kind == "pav":
        return S_sec, bmask, sec
    W, D = bmask.shape
    fixed = np.zeros_like(bmask)
    fixed_area = 0
    for _, x, z, ha, hb, Sp, Hm in spec.get("parts", []):
        gx, gz = _w2g(x, z)
        m = _rast_local(_box(gx, gz, ha, hb, u_dir), W, D) & bmask & ~fixed
        fixed |= m
        fixed_area += int(m.sum()) * (Sp or S)
    n = np.bincount(sec[bmask & ~fixed], minlength=nsec)[:nsec]
    target = right * GROSS
    S_min = spec.get("S_min", 2 if kind == "A" else max(3, S - 3))
    order = sorted(range(nsec), key=lambda i: _hs(pid, i, "fit"))
    area = lambda: fixed_area + int((n * S_sec).sum())          # noqa: E731
    changed = True
    while area() > target and changed:
        changed = False
        for i in order:
            if area() <= target:
                break
            if S_sec[i] > S_min and n[i]:
                S_sec[i] -= 1
                changed = True
    # still too big: leave sections out (at most 40 % of them, never two neighbours, never next to a tower)
    removed = 0
    if area() > target * 1.08:
        nb_fixed = set(np.unique(sec[ndimage.binary_dilation(fixed, iterations=3) & bmask & ~fixed]).tolist())
        for i in order:
            if area() <= target * 1.08 or removed >= 0.4 * nsec:
                break
            if not n[i] or i in nb_fixed or S_sec[(i - 1) % nsec] == 0 or S_sec[(i + 1) % nsec] == 0:
                continue
            S_sec[i] = 0
            removed += 1
        cut = bmask & ~fixed & (sec >= 0) & (S_sec[np.clip(sec, 0, None)] == 0)
        bmask = bmask & ~cut
        bmask &= ~(bmask & ~ndimage.binary_opening(bmask, iterations=2) & ~fixed)    # no stubs left behind
        sec = np.where(bmask, sec, -1)
    return S_sec, bmask, sec


def _roof_map(spec, kind, bmask, gy, u_dir, sec, S_sec):
    """Roof block y per cell (0 outside)."""
    W, D = bmask.shape

    def storey_top(S):
        if kind in ("K", "arena"):
            return gy + 5 + 4 * (S - 1)
        return gy + 4 + 3 * (S - 1)

    def from_h(Hm):
        return int(62 + round(Hm))

    if spec.get("S"):
        ys = np.where(bmask, storey_top(S_sec[np.clip(sec, 0, None)]), 0).astype(np.int32)
    else:
        ys = np.where(bmask, from_h(spec["H"]), 0).astype(np.int32)
    for part in spec.get("parts", []):
        _, x, z, ha, hb, S, Hm = part
        gx, gz = _w2g(x, z)
        poly = _box(gx, gz, ha, hb, u_dir)
        m = _rast_local(poly, W, D) & bmask
        ys[m] = storey_top(S) if S else from_h(Hm)
    return ys


def _rast_local(poly, W, D):
    from PIL import Image, ImageDraw
    img = Image.new("1", (W, D), 0)
    ImageDraw.Draw(img).polygon([(x - 0.5, z - 0.5) for x, z in poly.exterior.coords], fill=1)
    return np.array(img, dtype=bool).T


def _segment_seeds(g, bmask, step=17.0):
    """Facade sections: seeds every `step` m along the plot outline (stable: from the plot geometry)."""
    b = shapely.normalize(g).exterior          # canonical ring start: the same sections in every tile
    n = max(int(b.length // step), 1)
    pts = [b.interpolate(i * b.length / n) for i in range(n)]
    return np.array([[p.x, p.y] for p in pts])


def _make_building(ctx, pid, spec, kind, bmask, plot, ys, gy, sec_map, nsec):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    style = STYLES[spec.get("style", "mixed")]
    xs, zs = np.nonzero(bmask)
    sec = np.clip(sec_map[xs, zs], 0, None)
    sec_out = [P(style["out"][_hs(pid, i, "o") % len(style["out"])]) for i in range(nsec)]
    # neighbouring sections should differ: shift a colour that equals the previous one
    for i in range(1, nsec):
        if sec_out[i] == sec_out[i - 1]:
            sec_out[i] = P(style["out"][(_hs(pid, i, "o") + 1) % len(style["out"])])
    court_wall = P(style["court"][_hs(pid, "c") % len(style["court"])])
    sec_pat = [_hs(pid, i, "w") % 3 for i in range(nsec)]
    sec_roof = []
    for i in range(nsec):
        r = _hs(pid, i, "r") % 100
        sec_roof.append("green" if r < 22 else "solar" if r < 45 else "plain")
    glass, light = P("glass"), P(LIGHT)
    resid = kind in ("AK", "A")
    floor_blk = P("birch_planks" if resid else "polished_andesite")
    roofblk = [P(ROOFS[_hs(pid, i, "rb") % len(ROOFS)]) for i in range(nsec)]
    moss, solar, deckb = P("moss_block"), P(SOLAR), P("spruce_planks")

    ext = np.pad(ys, 1)               # 0 outside the building
    inplot = np.pad(plot, 1)
    floor_area = 0
    # storey slabs (shared levels so neighbouring sections line up)
    if kind in ("K", "arena"):
        levels = [gy] + list(range(gy + 5, H, 4))
    else:
        levels = [gy] + list(range(gy + 4, H, 3))
    shop_ground = kind in ("K",) or (resid and spec.get("S", 3) >= 5)
    ytop, dirt = ctx["ytop"], P("dirt")
    for k, (x, z) in enumerate(zip(xs, zs)):
        yr = int(ys[x, z])
        wx, wz = x + _O[0], z + _O[1]
        col = G[x, z]
        col[gy + 1:yr + 1] = AIR
        col[yr + 1:] = AIR
        yt = int(ytop[x, z])
        if yt < gy - 1:
            col[yt + 1:gy] = dirt                  # fill under the ground slab
        ytop[x, z] = gy                            # ground level (later steps, e.g. ramps, see the ground)
        slabs = [l for l in levels if l < yr]
        if kind == "arena":
            slabs = [gy] + [l for l in levels if l < yr and (l > gy + 26 or l == gy)]   # hall: one tall space
        for s in slabs:
            col[s] = floor_blk
        floor_area += len(slabs)
        if wx % 6 == 3 and wz % 6 == 3:
            for a, b in zip(slabs, slabs[1:] + [yr]):
                if b - 1 > a:
                    col[b - 1] = light
        i = sec[k]
        # roof
        hx, hz = x + 1, z + 1
        nbmax = max(ext[hx + 1, hz], ext[hx - 1, hz], ext[hx, hz + 1], ext[hx, hz - 1])
        near_tall = ext[hx - 3:hx + 4, hz - 3:hz + 4].max() > yr + 2
        edge = min(ext[hx + 1, hz], ext[hx - 1, hz], ext[hx, hz + 1], ext[hx, hz - 1]) < yr
        if near_tall and resid:
            col[yr] = deckb                    # roof terrace on the setback next to a taller part
            if edge and yr + 1 < H:
                col[yr + 1] = glass            # glass balustrade
        elif sec_roof[i] == "green":
            col[yr] = moss
        else:
            col[yr] = roofblk[i]
            if sec_roof[i] == "solar" and not edge and (wz % 3 != 0) and (wx % 5 not in (0,)) and yr + 1 < H \
                    and nbmax <= yr:
                col[yr + 1] = solar
        # walls
        lows = [(dx, dz, ext[hx + dx, hz + dz]) for dx, dz in NB4]
        wall_from = min(v for _, _, v in lows)
        if wall_from >= yr:
            continue
        exposed = [(dx, dz) for dx, dz, v in lows if v < yr]
        outside = any(not inplot[hx + dx, hz + dz] for dx, dz in exposed)
        street_side = outside
        wb = sec_out[i] if (street_side or kind in ("K", "arena", "pav")) else court_wall
        lo = max(wall_from + 1, gy + 1) if wall_from > 0 else gy + 1
        col[lo:yr + 1] = wb
        if spec.get("style") != "arena" or True:
            # parapet on the top edge (not on terraces)
            if not (near_tall and resid) and yr + 1 < H and col[yr + 1] == AIR:
                col[yr + 1] = wb
        exE = any(dx != 0 for dx, dz in exposed)
        exN = any(dz != 0 for dx, dz in exposed)
        if exE == exN:
            continue                           # corner or diagonal step: solid
        along = wz if exE else wx
        pat = sec_pat[i]
        for a, b in zip(slabs, slabs[1:] + [yr]):
            h_ = b - a
            if a < lo - 1:
                continue
            if kind == "arena":
                rows = range(a + 1, b) if (a == gy or b == yr) else range(0)
                on = along % 4 != 0 if a == gy else along % 2 == 0
            elif a == gy and (shop_ground and street_side or kind in ("K", "pav")):
                rows = range(a + 1, b)
                on = along % 4 != 0
            elif kind == "K":
                rows = range(a + 1, b)
                on = along % 3 != 0
            else:
                rows = range(a + 1, min(a + 3, b))
                on = (along % 3 != 0) if pat == 0 else (along % 4 in (1, 2)) if pat == 1 else (along % 5 != 0)
            if on:
                for yy in rows:
                    if lo <= yy < yr:
                        col[yy] = glass
    _doors_and_ladder(ctx, pid, bmask, plot, ys, gy)
    return dict(sections=int(nsec), _floor_area=floor_area,
                storeys=sorted({int(v) for v in np.unique(ys[bmask])}), roof_y_max=int(ys.max()))


def _doors_and_ladder(ctx, pid, bmask, plot, ys, gy):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    pb = np.pad(bmask, 1)
    pp = np.pad(plot, 1)
    cands = []
    for x, z in zip(*np.nonzero(bmask)):
        out = [(dx, dz) for dx, dz in NB4 if not pb[x + 1 + dx, z + 1 + dz]]
        if len(out) != 1:
            continue
        dx, dz = out[0]
        ox, oz = x + dx, z + dz
        if not (0 <= ox < W and 0 <= oz < D):
            continue
        cands.append((x, z, dx, dz, not pp[ox + 1, oz + 1]))
    if not cands:
        return
    # street doors every ~24 m of facade (world-cell hash picks them), at least one per plot, plus yard doors
    placed = []
    for x, z, dx, dz, street in sorted(cands, key=lambda c: _h01(c[0] + _O[0], c[1] + _O[1], 7)):
        if any(abs(x - px) + abs(z - pz) < 22 for px, pz in placed):
            continue
        if ys[x, z] < gy + 4:
            continue
        f = FACING[(dx, dz)]
        G[x, z, gy + 1] = P(DOOR.format(f=f, h="lower"))
        G[x, z, gy + 2] = P(DOOR.format(f=f, h="upper"))
        ox, oz = x + dx, z + dz
        G[ox, oz, gy + 1:gy + 3] = AIR
        placed.append((x, z))
    # one ladder between all storeys, against an outer wall away from the doors
    best = None
    for x, z, dx, dz, street in cands:
        cx, cz = x - dx, z - dz
        if not (0 <= cx < W and 0 <= cz < D) or not bmask[cx, cz] or ys[cx, cz] != ys[x, z]:
            continue
        if any(not pb[cx + 1 + a, cz + 1 + b] for a, b in NB4):
            continue
        if any(abs(x - px) + abs(z - pz) < 4 for px, pz in placed):
            continue
        s = (-int(ys[x, z]), _h01(x + _O[0], z + _O[1], 9))
        if best is None or s < best[0]:
            best = (s, cx, cz, dx, dz)
    if best:
        _, cx, cz, dx, dz = best
        f = FACING[(-dx, -dz)]
        for y in range(gy + 1, int(ys[cx, cz])):
            G[cx, cz, y] = P(LADDER.format(f=f))
        # roof hatch: open the roof above the ladder (parapet-free cell)
        G[cx, cz, int(ys[cx, cz])] = P(LADDER.format(f=f))


def _build_keskus(ctx, rast, units, protect, fmask, flabel, W, D):
    G, P = ctx["G"], ctx["P"]
    g0 = Polygon([_w2g(x, z) for x, z in KESKUS_PARCEL_W])
    if not g0.intersects(shp_box(0, 0, W, D)) or not _whole(g0, W, D):
        return None
    # block = parcel minus 3 m, and 9 m off the north-west edge (the street there stays)
    north = LineString([_w2g(*KESKUS_PARCEL_W[0]), _w2g(*KESKUS_PARCEL_W[1])])
    g = g0.buffer(-KESKUS["inset"], join_style=2).difference(north.buffer(KESKUS["inset_north"], cap_style=2))
    if g.geom_type == "MultiPolygon":
        g = max(g.geoms, key=lambda q: q.area)
    plot = rast([g]) & ~protect
    ring = rast([g0.buffer(8)]) & ~rast([g0])
    gy = _ground_y(ctx, ring | plot)
    zone = g.difference(g.buffer(-KESKUS["depth"], join_style=2))
    bmask = rast([zone]) & plot
    u_dir = _angle(g)
    spec = dict(name=KESKUS["name"], S=KESKUS["S"], kind="AK", style=KESKUS["style"],
                parts=[("box", x, z, ha, hb, S, None) for x, z, ha, hb, S in KESKUS["towers"]])
    for _, x, z, ha, hb, S, Hm in spec["parts"]:
        gx, gz = _w2g(x, z)
        bmask |= _rast_local(_box(gx, gz, ha, hb, u_dir), W, D) & plot
    seeds = _segment_seeds(g, bmask, step=22.0)
    sec = _sections(bmask, seeds)
    S_sec = np.full(len(seeds), KESKUS["S"], np.int32)
    ys = _roof_map(spec, "AK", bmask, gy, u_dir, sec, S_sec)
    rep = _make_building(ctx, "keskus", spec, "AK", bmask, plot, ys, gy, sec, len(seeds))
    court = plot & ~bmask
    _courtyard(ctx, "keskus", court, bmask, gy, spec)
    fmask |= plot
    flabel[bmask] = 1
    floor = int(rep.pop("_floor_area"))
    rep.update(name=KESKUS["name"], plot="(not zoned yet; parcel Tyynenmerenkatu 6a)", status=KESKUS["status"],
               ground_y=gy, footprint_m2=int(bmask.sum()), floor_area_m2=floor,
               world_bbox=[int(np.nonzero(plot)[0].min() + _O[0]), int(np.nonzero(plot)[1].min() + _O[1]),
                           int(np.nonzero(plot)[0].max() + _O[0]), int(np.nonzero(plot)[1].max() + _O[1])])
    return rep


# ------------------------------------------------------------------ courtyards
def _courtyard(ctx, pid, court, bmask, gy, spec):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    if not court.any():
        return
    xs, zs = np.nonzero(court)
    _level(ctx, xs, zs, gy, P(GRASS))
    dist = ndimage.distance_transform_edt(~bmask)
    dcourt = ndimage.distance_transform_edt(np.pad(court, 1))[1:-1, 1:-1]
    path = court & (dist <= 2.0)
    pave = P("polished_andesite")
    G[np.nonzero(path)[0], np.nonzero(path)[1], gy] = pave
    lab, n = ndimage.label(court)
    for i in range(1, n + 1):
        m = lab == i
        area = int(m.sum())
        if area < 60:
            continue
        dm = np.where(m, dcourt, 0)
        cx, cz = np.unravel_index(int(np.argmax(dm)), dm.shape)
        wx0, wz0 = cx + _O[0], cz + _O[1]
        # play area in the middle of bigger yards
        if area >= 250 and dm[cx, cz] >= 5:
            r = min(4.5, dm[cx, cz] - 2)
            for x in range(int(cx - r), int(cx + r) + 1):
                for z in range(int(cz - r), int(cz + r) + 1):
                    if 0 <= x < W and 0 <= z < D and m[x, z] and (x - cx) ** 2 + (z - cz) ** 2 <= r * r:
                        G[x, z, gy] = P("sand")
            _playhouse(ctx, cx, cz, gy)
        # trees on a jittered 7 m world grid, away from walls and the play area
        for x, z in zip(*np.nonzero(m & (dcourt >= 3.5) & (dist >= 4))):
            wx, wz = x + _O[0], z + _O[1]
            if wx % 7 or wz % 7:
                continue
            jx = int(_h01(wx, wz, 21) * 3) - 1
            jz = int(_h01(wx, wz, 22) * 3) - 1
            tx, tz = x + jx, z + jz
            if not (0 <= tx < W and 0 <= tz < D) or not m[tx, tz] or (tx - cx) ** 2 + (tz - cz) ** 2 < 49:
                continue
            if _h01(wx, wz, 23) < 0.35:
                continue
            h = _h01(wx, wz, 24)
            kind = "birch" if h < 0.4 else ("cherry" if h < 0.6 else "oak")
            rng = np.random.default_rng((wx * 100003 + wz * 7 + 1) % (1 << 62))
            ctx["place_tree"](G, tx, tz, gy + 1, kind, 5 + 3 * _h01(wx, wz, 25), rng)
        # benches next to the paved edge
        gdx, gdz = np.gradient(dist)
        for x, z in zip(*np.nonzero(m & (dist > 2.0) & (dist <= 3.0))):
            wx, wz = x + _O[0], z + _O[1]
            if _h01(wx, wz, 26) > 0.04 or G[x, z, gy + 1] != AIR:
                continue
            gx_, gz_ = gdx[x, z], gdz[x, z]
            f = FACING[(1, 0) if abs(gx_) >= abs(gz_) and gx_ > 0 else (-1, 0) if abs(gx_) >= abs(gz_)
                       else (0, 1) if gz_ > 0 else (0, -1)]
            # stairs "facing" is the back side: sit facing away from the wall
            opp = {"east": "west", "west": "east", "north": "south", "south": "north"}[f]
            G[x, z, gy + 1] = P(BENCH.format(f=opp))
    # sprinkle grass tufts and flowers on the lawn
    for x, z in zip(xs, zs):
        if G[x, z, gy] == P(GRASS) and G[x, z, gy + 1] == AIR:
            r = _h01(x + _O[0], z + _O[1], 27)
            if r < 0.10:
                G[x, z, gy + 1] = P("short_grass")
            elif r < 0.13:
                G[x, z, gy + 1] = P(FLOWERS[int(r * 1000) % len(FLOWERS)])


def _playhouse(ctx, cx, cz, gy):
    """Small play tower: 2 x 2 plank platform on fence posts with a slab roof, a sandbox around it."""
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    for dx in (0, 1):
        for dz in (0, 1):
            x, z = cx + dx, cz + dz
            if 0 <= x < W and 0 <= z < D:
                G[x, z, gy + 1] = P(FENCE)
                G[x, z, gy + 2] = P("oak_planks")
                G[x, z, gy + 3] = P(FENCE)
                G[x, z, gy + 4] = P(SLAB)
    x, z = cx - 1, cz
    if 0 <= x < W:
        G[x, z, gy + 1] = P("red_concrete")          # slide end / step


# ------------------------------------------------------------------ parks
def _build_park(ctx, rast, key, spec, g, street_geom, protect, fmask):
    G, P, sea = ctx["G"], ctx["P"], ctx["sea"]
    W, D, H = G.shape
    pid = f"{key[0]}:{key[1]}"
    m = rast([g]) & ~protect & ~sea
    if m.sum() < 30:
        return dict(name=spec["name"], notes=["empty"])
    # parks can be bigger than a tile margin and are then built in part in each tile: a fixed finished level
    # (+3 m N2000, the level of the surrounding new streets) keeps the parts identical
    gy = spec.get("y", 65)
    xs, zs = np.nonzero(m)
    _level(ctx, xs, zs, gy, P(GRASS))
    # shore promenade: cells within 5 m of the sea
    dsea = ndimage.distance_transform_edt(~sea)
    shore = m & (dsea <= 5.5)
    beach = m & (dsea <= 9) if spec.get("beach") else np.zeros_like(m)
    G[np.nonzero(beach)[0], np.nonzero(beach)[1], gy] = P("sand")
    G[np.nonzero(shore & ~beach)[0], np.nonzero(shore & ~beach)[1], gy] = P("light_gray_concrete_powder")
    edge = m & (dsea <= 1.5) & ~beach
    G[np.nonzero(edge)[0], np.nonzero(edge)[1], gy] = P("stone_bricks")
    # paths: from the entrances (where the park meets a street) to the middle
    centre = g.representative_point() if g.area < 4000 else shapely.ops.polylabel(g, 1.0) \
        if hasattr(shapely, "ops") else g.representative_point()
    try:
        from shapely.ops import polylabel
        centre = polylabel(g, 1.0)
    except Exception:
        centre = g.representative_point()
    bd = g.exterior
    n = max(int(bd.length // 2), 8)
    ents = []
    for i in range(n):
        p = bd.interpolate(i * bd.length / n)
        if street_geom.distance(p) < 2.0:
            ents.append(p)
    chosen = []
    if ents:
        chosen = [ents[_hs(pid, "e") % len(ents)]]
        while len(chosen) < min(4, len(ents)):
            far = max(ents, key=lambda p: min(p.distance(q) for q in chosen))
            if min(far.distance(q) for q in chosen) < 18:
                break
            chosen.append(far)
    paths = [LineString([(p.x, p.y), (centre.x, centre.y)]).buffer(1.5, cap_style=2) for p in chosen]
    pm = (rast(paths) & m & ~shore) if paths else np.zeros_like(m)
    hub = rast([centre.buffer(4.5)]) & m
    pm |= hub & ~shore
    G[np.nonzero(pm)[0], np.nonzero(pm)[1], gy] = P("light_gray_concrete_powder")
    dpath = ndimage.distance_transform_edt(~(pm | shore))
    dedge = ndimage.distance_transform_edt(np.pad(m, 1))[1:-1, 1:-1]
    # play area beside the hub
    play = np.zeros_like(m)
    if spec.get("play") and g.area > 1500:
        cands = np.nonzero(m & (dpath >= 4) & (dpath <= 8) & (dedge >= 8))
        if len(cands[0]):
            # nearest candidate to the hub (from the park geometry, so the same in every tile)
            k = int(np.argmin((cands[0] + 0.5 - centre.x) ** 2 + (cands[1] + 0.5 - centre.y) ** 2
                              + 0.01 * np.array([_h01(x + _O[0], z + _O[1], 39) for x, z in zip(*cands)])))
            cx, cz = cands[0][k], cands[1][k]
            for x in range(cx - 5, cx + 6):
                for z in range(cz - 5, cz + 6):
                    if 0 <= x < W and 0 <= z < D and m[x, z] and (x - cx) ** 2 + (z - cz) ** 2 <= 25:
                        G[x, z, gy] = P("sand" if (x - cx) ** 2 + (z - cz) ** 2 <= 12 else "red_concrete")
                        play[x, z] = True
            _playhouse(ctx, cx, cz, gy)
    # trees: jittered 8 m world grid, groups by hash, off paths, play area and the promenade
    ntree = 0
    ok = m & (dpath >= 3) & (dedge >= 2.5) & ~play & ~beach & (dsea > 7)
    for x, z in zip(*np.nonzero(ok)):
        wx, wz = x + _O[0], z + _O[1]
        if wx % 8 or wz % 8:
            continue
        tx = x + int(_h01(wx, wz, 31) * 5) - 2
        tz = z + int(_h01(wx, wz, 32) * 5) - 2
        if not (0 <= tx < W and 0 <= tz < D) or not ok[tx, tz]:
            continue
        # groups: a coarse 24 m noise decides open lawn vs grove
        if _h01(wx // 24, wz // 24, 33) < 0.35 or _h01(wx, wz, 34) < 0.25:
            continue
        h = _h01(wx, wz, 35)
        kind = "oak" if h < 0.45 else "birch" if h < 0.7 else "spruce" if (h < 0.85 and dsea[tx, tz] < 30) \
            else "cherry"
        rng = np.random.default_rng((wx * 100003 + wz * 7 + 3) % (1 << 62))
        ctx["place_tree"](G, tx, tz, gy + 1, kind, 6 + 5 * _h01(wx, wz, 36), rng)
        ntree += 1
    # benches along paths and the promenade, lamps every ~20 m
    pathy = pm | (shore & ~edge)
    dp = ndimage.distance_transform_edt(~pathy)
    gx_, gz_ = np.gradient(dp)
    nb = 0
    for x, z in zip(*np.nonzero(m & (dp > 0.5) & (dp <= 1.5) & ~play)):
        wx, wz = x + _O[0], z + _O[1]
        r = _h01(wx, wz, 37)
        if G[x, z, gy + 1] != AIR:
            continue
        if r < 0.035:
            a, b = gx_[x, z], gz_[x, z]
            toward = (-1, 0) if abs(a) >= abs(b) and a > 0 else (1, 0) if abs(a) >= abs(b) \
                else (0, -1) if b > 0 else (0, 1)
            # the stair's back faces away from the path
            back = FACING[(-toward[0], -toward[1])]
            G[x, z, gy + 1] = P(BENCH.format(f=back))
            nb += 1
        elif r > 0.985 and wx % 3 == 0:
            for dy in range(1, 5):
                G[x, z, gy + dy] = P(POST)
            G[x, z, gy + 5] = P(LANTERN)
    # lawn texture
    for x, z in zip(xs, zs):
        if G[x, z, gy] == P(GRASS) and G[x, z, gy + 1] == AIR:
            r = _h01(x + _O[0], z + _O[1], 38)
            if r < 0.12:
                G[x, z, gy + 1] = P("short_grass")
            elif r < 0.145:
                G[x, z, gy + 1] = P(FLOWERS[int(r * 1000) % len(FLOWERS)])
    fmask |= m
    return dict(name=spec["name"], unit=pid, ground_y=gy, area_m2=int(m.sum()), trees=ntree, benches=nb,
                entrances=len(chosen),
                world_bbox=[int(xs.min() + _O[0]), int(zs.min() + _O[1]), int(xs.max() + _O[0]),
                            int(zs.max() + _O[1])])


# ------------------------------------------------------------------ streets and canal
def _pave_streets(ctx, rast, streets, bplots, protect, fmask):
    """Street and square parcels of the new areas: building-site ground (and site mounds) becomes paving.
    Finished pavement stays. Andesite sidewalks within 3 m of the plots, stone paving elsewhere, granite on quays."""
    G, P, ytop, sea = ctx["G"], ctx["P"], ctx["ytop"], ctx["sea"]
    W, D, H = G.shape
    if not streets:
        return 0
    m = rast([_g(u["geom"]) for u in streets]) & ~protect & ~sea & ~fmask
    if not m.any():
        return 0
    xs_, zs_ = np.nonzero(m)
    x0, z0 = max(xs_.min() - 20, 0), max(zs_.min() - 20, 0)
    x1, z1 = min(xs_.max() + 21, W), min(zs_.max() + 21, D)
    sl = (slice(x0, x1), slice(z0, z1))
    Gl, yl, sl_sea, ml = G[sl], ytop[sl], sea[sl], m[sl]
    w, d = x1 - x0, z1 - z0
    keep = np.array([_base(s) in SITE_KEEP for s in P.states], bool)
    top = Gl[np.arange(w)[:, None], np.arange(d)[None, :], np.clip(yl, 0, H - 1)]
    lowp = ndimage.percentile_filter(yl.astype(float), 25, size=15)
    todo = ml & (~keep[top] | (yl > lowp + 1))
    # street level: the low 10 % of a 31 m window, so fill heaps (some 30 m wide) come down to the streets round them
    lvl = ndimage.percentile_filter(yl.astype(float), 10, size=31)
    bp = rast([bplots])[sl]
    near_plot = ndimage.distance_transform_edt(~bp) <= 3.0
    dsea = ndimage.distance_transform_edt(~sl_sea)
    lctx = dict(ctx, G=Gl, ytop=yl)
    sw, cob, gran = P("polished_andesite"), P("stone_bricks"), P("stone_bricks")
    xs, zs = np.nonzero(todo)
    for x, z in zip(xs, zs):
        gy = int(np.clip(min(yl[x, z], max(lvl[x, z], 64)), 64, 70))
        blk = gran if dsea[x, z] <= 2.5 else (sw if near_plot[x, z] else cob)
        _level(lctx, [x], [z], gy, blk)
    fmask[sl] |= todo
    return int(len(xs))


def _dig_canal(ctx, units, rast, protect, fmask, rep):
    """Saukonkanava as zoned (plan 12270 W area): dig the parts that are still land, quay walls of granite."""
    G, P, ytop, sea = ctx["G"], ctx["P"], ctx["ytop"], ctx["sea"]
    W, D, H = G.shape
    geoms = [_g(u["geom"]) for u in units if u["key"] in CANAL_UNITS]
    if not geoms:
        return
    geoms.append(Polygon([_w2g(x, z) for x, z in BASIN_W]))
    m = rast(geoms) & ~sea & ~protect
    if not m.any():
        return
    water, sand, stone, quay = P("water[level=0]"), P("sand"), P("stone"), P("stone_bricks")
    xs, zs = np.nonzero(m)
    bed = 56
    for x, z in zip(xs, zs):
        G[x, z, bed + 1:] = AIR
        G[x, z, :bed] = stone
        G[x, z, bed] = sand if (x + z + _O[0] + _O[1]) % 3 else P("gravel")
        G[x, z, bed + 1:63] = water
        ytop[x, z] = 62
        sea[x, z] = True
    # quay walls: land cells next to the new water get granite down to the bed
    edge = ndimage.binary_dilation(m, iterations=1) & ~sea
    for x, z in zip(*np.nonzero(edge)):
        yt = int(ytop[x, z])
        G[x, z, bed:yt] = quay
    fmask |= m
    rep["canal_cells"] = int(m.sum())
