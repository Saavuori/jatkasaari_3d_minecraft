"""Build the Helsinki city world tile by tile: terrain, sea, streets, bridges, buildings, trees, lamps,
then the hand-made features in features/ (see features.py and docs/PIPELINE.md).

    python scripts/build.py --changed       # only tiles whose code, data or features changed (usual)
    python scripts/build.py                 # every tile -> out/region, previews in data/work
    python scripts/build.py --feature ID    # only the tiles that feature touches (drafts allowed)
    python scripts/build.py --help          # all options

Each tile grid G[x, z, y] covers the tile core (2 x 2 regions) plus config.MARGIN blocks on every
side, world y 0..255, uint16 palette ids. Only the core regions are written. Anything that depends on
position uses world coordinates or stable ids (building id, OSM id), so both sides of a tile edge
come out the same.
"""
import json
import os
import math
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import rasterio
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import LineString, Polygon, box as shp_box, shape
from shapely.ops import polygonize, unary_union
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=RuntimeWarning)
from shapely.ops import transform as shp_transform

import config as C
import mca
from blocks import BLOCK_DTYPE, COLORS, GROUND, ROOF, WALL, Matcher, Palette

W = D = 0             # grid size of the current tile (set in build_tile)
H = 256               # world y 0..255
SEA_TOP = 62          # top water block
SEABED = 52
DIG_CANALS = True     # Saukonkanava is still being dug (OSM construction=canal); build it as water
CANAL_WIDTH = 14
P = Palette()
AIR = 0
for s in ("stone", "bedrock"):
    P(s)

FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}


# ---------------------------------------------------------------- helpers
def to_mc_geom(g):
    e0, n0 = C.E0, C.N0
    return shp_transform(lambda e, n, *z: (np.asarray(e) - e0, n0 - np.asarray(n)), g)


def rasterize(geoms, w=None, d=None):
    """Boolean mask [x, z] of (multi)polygons, pixel (x, z) covers [x, x+1) x [z, z+1).
    Draws only inside the geometries' bounding box (same pixels as drawing on the whole grid)."""
    w, d = w or W, d or D
    out = np.zeros((w, d), bool)
    polys = []
    for g in geoms:
        if g.is_empty:
            continue
        for p in (g.geoms if g.geom_type in ("MultiPolygon", "GeometryCollection") else [g]):
            if not p.is_empty and p.geom_type == "Polygon":
                polys.append(p)
    if not polys:
        return out
    b = np.array([p.bounds for p in polys])
    x0, z0 = max(int(math.floor(b[:, 0].min())) - 2, 0), max(int(math.floor(b[:, 1].min())) - 2, 0)
    x1, z1 = min(int(math.ceil(b[:, 2].max())) + 2, w), min(int(math.ceil(b[:, 3].max())) + 2, d)
    if x1 <= x0 or z1 <= z0:
        return out
    img = Image.new("1", (x1 - x0, z1 - z0), 0)
    dr = ImageDraw.Draw(img)
    for p in polys:
        dr.polygon([(x - 0.5 - x0, z - 0.5 - z0) for x, z in p.exterior.coords], fill=1)
        for hole in p.interiors:
            dr.polygon([(x - 0.5 - x0, z - 0.5 - z0) for x, z in hole.coords], fill=0)
    out[x0:x1, z0:z1] = np.array(img, dtype=bool).T
    return out


_OSM = None


def osm_all():
    """All OSM elements with geometry pre-projected to EPSG:3879 ("_en" arrays)."""
    global _OSM
    if _OSM is None:
        from pyproj import Transformer
        t = Transformer.from_crs(4326, 3879, always_xy=True)
        import os
        els = json.load(open(os.environ.get("HMC_OSM", C.RAW / "osm.json"), encoding="utf-8"))["elements"]
        for el in els:
            if "geometry" in el:
                g = el["geometry"]
                lon = np.array([p["lon"] if p else np.nan for p in g])
                lat = np.array([p["lat"] if p else np.nan for p in g])
                e, n = t.transform(lon, lat)
                el["_en"] = np.c_[e, n]
                el["_closed"] = len(g) >= 4 and g[0] == g[-1]
            elif "lon" in el:
                el["_en"] = np.array([t.transform(el["lon"], el["lat"])])
            if el["type"] == "relation":
                for m in el.get("members", []):
                    if "geometry" in m:
                        mg = [p for p in m["geometry"] if p]
                        e, n = t.transform(np.array([p["lon"] for p in mg]), np.array([p["lat"] for p in mg]))
                        m["_en"] = np.c_[e, n]
                el["_en"] = np.concatenate([m["_en"] for m in el.get("members", []) if "_en" in m] or
                                           [np.zeros((0, 2))])
        _OSM = els
    return _OSM


def osm_elements():
    """OSM elements that touch the current grid (plus 100 m)."""
    e0, n0 = C.E0, C.N0
    out = []
    for el in osm_all():
        en = el.get("_en")
        if en is None or not len(en):
            continue
        x = en[:, 0] - e0
        z = n0 - en[:, 1]
        if np.nanmax(x) < -100 or np.nanmin(x) > W + 100 or np.nanmax(z) < -100 or np.nanmin(z) > D + 100:
            continue
        out.append(el)
    return out


def osm_line(el):
    en = el["_en"]
    return [(e - C.E0, C.N0 - n) for e, n in en if np.isfinite(e)]


def osm_point(el):
    e, n = el["_en"][0]
    return e - C.E0, C.N0 - n


def osm_polygons(osm, rule):
    """Polygons (grid coords) of closed ways and multipolygon relations whose tags match rule."""
    out = []
    for el in osm:
        t = el.get("tags", {})
        if not rule(t):
            continue
        if el["type"] == "way" and el.get("_closed"):
            out.append(Polygon(osm_line(el)).buffer(0))
        elif el["type"] == "relation" and t.get("type") == "multipolygon":
            outer, inner = [], []
            for m in el.get("members", []):
                if "_en" not in m or len(m["_en"]) < 2:
                    continue
                ln = LineString([(e - C.E0, C.N0 - n) for e, n in m["_en"]])
                (inner if m.get("role") == "inner" else outer).append(ln)
            polys = list(polygonize(unary_union(outer))) if outer else []
            if not polys:
                continue
            g = unary_union(polys)
            if inner:
                holes = list(polygonize(unary_union(inner)))
                if holes:
                    g = g.difference(unary_union(holes))
            out.append(g.buffer(0))
    return out


def hash01(*a):
    return (zlib.crc32(repr(a).encode()) & 0xFFFF) / 0xFFFF


# ---------------------------------------------------------------- inputs
_GLOBAL = {}


def load_global():
    """Inputs in data-box coordinates (x = E - E_MIN, z = N_MAX - N), loaded once."""
    if _GLOBAL:
        return _GLOBAL
    with rasterio.open(C.RAW / "dem_2021_1m.tif") as ds:
        dem = ds.read(1).astype(np.float32)
        assert (ds.bounds.left, ds.bounds.top) == (C.E_MIN, C.N_MAX) and dem.shape == (C.SIZE_Z, C.SIZE_X), \
            "DEM does not match the data box: re-run fetch_data.py dem --force"
    dem[dem < -100] = 0
    _GLOBAL["dem"] = dem.T.copy()
    _GLOBAL["ortho"] = np.asarray(Image.open(C.WORK / "ortho_1m.png").convert("RGB")).transpose(1, 0, 2).copy()
    m = np.load(C.MESH_VOX)
    _GLOBAL["mesh"] = {k: m[k] for k in ("x", "z", "h", "rgb")}
    _GLOBAL["mesh"]["h_off"] = int(m["h_off"])
    _GLOBAL["sea"] = [shape(f["geometry"]) for name in ("merialue", "muut_vesialueet")
                      for f in json.load(open(C.RAW / f"{name}.json", encoding="utf-8"))["features"]]
    _GLOBAL["buildings"] = [(shape(f["geometry"]), f["properties"]) for f in
                            json.load(open(C.RAW / "Rakennukset_alue_rekisteritiedot.json",
                                           encoding="utf-8"))["features"]]
    return _GLOBAL


def crop(arr, fill=0):
    """Box-coordinate array [x, z, ...] -> current grid, `fill` outside the data box."""
    out = np.full((W, D) + arr.shape[2:], fill, arr.dtype)
    ox, oz = C.GX0 - C.BOX_X0, C.GZ0 - C.BOX_Z0     # grid (0,0) in box coords
    bx0, bz0 = max(ox, 0), max(oz, 0)
    bx1, bz1 = min(ox + W, arr.shape[0]), min(oz + D, arr.shape[1])
    if bx1 > bx0 and bz1 > bz0:
        out[bx0 - ox:bx1 - ox, bz0 - oz:bz1 - oz] = arr[bx0:bx1, bz0:bz1]
    return out


def inbox_mask():
    m = np.zeros((W, D), bool)
    x0, z0 = C.BOX_X0 - C.GX0, C.BOX_Z0 - C.GZ0
    m[max(x0, 0):max(min(x0 + C.SIZE_X, W), 0), max(z0, 0):max(min(z0 + C.SIZE_Z, D), 0)] = True
    return m


def load_inputs(osm):
    g = load_global()
    dem2 = crop(g["dem"])
    orth2 = crop(g["ortho"])
    inbox = inbox_mask()

    gridbox = shp_box(C.E0, C.N0 - D, C.E0 + W, C.N0)
    sea_geoms = [to_mc_geom(s.intersection(gridbox)) for s in g["sea"] if s.intersects(gridbox)]
    # inland water: OSM water polygons, canals (dug even if under construction)
    sea_geoms += osm_polygons(osm, lambda t: t.get("natural") == "water")
    for el in osm:
        t = el.get("tags", {})
        if el["type"] == "way" and t.get("waterway") == "canal" and DIG_CANALS:
            w = float(str(t.get("width", CANAL_WIDTH)).replace(",", "."))
            sea_geoms.append(LineString(osm_line(el)).buffer(w / 2, cap_style=2))
    sea = rasterize(sea_geoms)
    # close slivers of low land between water polygons (piers and jetties stand higher and stay)
    sea |= ndimage.binary_closing(sea, iterations=2) & (dem2 < 1.2)
    sea |= ~inbox

    m = g["mesh"]
    h_off = m["h_off"]
    mx = m["x"].astype(np.int64) + (C.BOX_X0 - C.GX0)
    mz = m["z"].astype(np.int64) + (C.BOX_Z0 - C.GZ0)
    sel = (mx >= 0) & (mx < W) & (mz >= 0) & (mz < D)
    mx, mz, mh, rgb = mx[sel], mz[sel], m["h"][sel].astype(np.int64), m["rgb"][sel]
    keys = (mx * D + mz) * 256 + mh
    order = np.argsort(keys)
    mesh = {"keys": keys[order], "rgb": rgb[order], "h_off": h_off}
    top = np.full((W, D), -999, np.int32)
    o = np.argsort(mh)
    top[mx[o], mz[o]] = mh[o] - h_off          # height bin (m) of the top voxel
    mesh["top"] = top
    return dem2, orth2, sea, mesh


def mesh_lookup(mesh, x, z, y):
    """Colour of mesh voxel at block (x, z, y) or None-mask. Block y <-> height bin y-63."""
    hb = y - 63 + mesh["h_off"]
    k = (x.astype(np.int64) * D + z) * 256 + hb
    if not len(mesh["keys"]):
        return np.zeros((len(k), 3), np.uint8), np.zeros(len(k), bool)
    i = np.searchsorted(mesh["keys"], k)
    i = np.clip(i, 0, len(mesh["keys"]) - 1)
    ok = (mesh["keys"][i] == k) & (hb >= 0) & (hb < 256)
    return mesh["rgb"][i], ok


# ---------------------------------------------------------------- terrain
def build_terrain(G, dem, ortho, sea, osm):
    ytop = (62 + np.rint(dem)).astype(np.int32)
    ytop = np.clip(ytop, 63, H - 1)
    ytop[sea] = SEA_TOP

    # Ground surface material from shadow-corrected orthophoto
    rgb = ortho.astype(np.float32)
    lum = rgb.mean(axis=2, keepdims=True)
    gain = np.clip(110 / np.maximum(lum, 1), 1, 2.2)
    corr = np.clip(rgb * np.where(lum < 110, gain, 1), 0, 255)
    gm = Matcher([g for g in GROUND if g not in ("grass_block", "moss_block", "red_terracotta",
                                                  "green_terracotta", "calcite")])
    surf = np.array([P(n) for n in gm.names], BLOCK_DTYPE)[gm.match(corr)]
    veg = (rgb[..., 1] - rgb[..., 0] > 4) & (rgb[..., 1] - rgb[..., 2] > 4)
    surf[veg] = P("grass_block")

    # OSM areas (closed ways and multipolygon relations)
    area_rules = [
        (lambda t: t.get("landuse") in ("grass", "meadow", "village_green", "forest", "recreation_ground",
                                        "cemetery")
         or t.get("leisure") in ("park", "garden") or
         t.get("natural") in ("grassland", "scrub", "wood", "heath"), "grass_block"),
        (lambda t: t.get("natural") == "bare_rock", "stone"),
        (lambda t: t.get("natural") in ("beach", "sand"), "sand"),
        (lambda t: t.get("leisure") == "playground", "sand"),
        (lambda t: t.get("leisure") == "pitch" and t.get("surface") in ("tartan",), "red_terracotta"),
        (lambda t: t.get("leisure") == "pitch" and t.get("surface") in ("artificial_turf", "grass"),
         "green_terracotta"),
        (lambda t: t.get("amenity") == "parking" and t.get("parking") not in ("underground",
                                                                            "multi-storey"),
         "gray_concrete"),
        (lambda t: t.get("area:highway") or (t.get("highway") == "pedestrian" and
                                            t.get("area") == "yes"), "polished_andesite"),
    ]
    for rule, block in area_rules:
        polys = osm_polygons(osm, rule)
        if polys:
            m = rasterize(polys)
            m &= ~sea
            if block == "stone":          # bare rock only where the photo isn't green
                m &= ~veg
            surf[m] = P(block)

    # Streets (line buffers)
    widths = {"motorway": 14, "trunk": 12, "primary": 12, "secondary": 10, "tertiary": 8,
              "unclassified": 6, "residential": 7, "living_street": 6, "service": 4,
              "pedestrian": 5, "footway": 2.5, "cycleway": 2.5, "path": 1.5, "steps": 2.5,
              "track": 3, "motorway_link": 7, "primary_link": 6, "secondary_link": 6, "tertiary_link": 6}
    car = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified",
           "residential", "living_street", "service", "motorway_link", "primary_link",
           "secondary_link", "tertiary_link"}
    roads_mask = np.zeros((W, D), bool)
    layers = {}
    for el in osm:
        if el["type"] != "way" or "geometry" not in el:
            continue
        t = el.get("tags", {})
        hw = t.get("highway")
        if hw not in widths or t.get("tunnel") in ("yes", "building_passage") or t.get("area") == "yes" or \
                t.get("covered") == "yes" or t.get("indoor") == "yes" or t.get("level", "0").startswith("-"):
            continue
        line = LineString(osm_line(el))
        surface = t.get("surface", "asphalt")
        if hw in car:
            block = "gray_concrete" if surface in ("asphalt", "paved", "concrete") else "stone_bricks"
        elif surface in ("paving_stones", "sett", "cobblestone", "unhewn_cobblestone"):
            block = "stone_bricks"
        elif surface in ("gravel", "fine_gravel", "compacted", "dirt", "ground", "unpaved"):
            block = "dirt_path" if hw == "path" else "gravel"
        elif surface == "wood":
            block = "spruce_planks"
        else:
            block = "polished_andesite"
        rank = 2 if hw in car else 1
        layers.setdefault((rank, block), []).append(line.buffer(widths[hw] / 2, cap_style=2))
    for (rank, block), geoms in sorted(layers.items()):
        m = rasterize(geoms) & ~sea
        surf[m] = P(block)
        if rank == 2:
            roads_mask |= m

    # Fill columns
    dirt, stone, sand, gravel, water = P("dirt"), P("stone"), P("sand"), P("gravel"), P("water[level=0]")
    quay = P("stone_bricks")
    land = ~sea
    coast = land & ndimage.binary_dilation(sea, iterations=1)
    yy = np.arange(H, dtype=np.int32)[None, None, :]
    xg, zg = np.meshgrid(np.arange(W) + C.GX0, np.arange(D) + C.GZ0, indexing="ij")
    seabed_blk = np.where((xg + zg) % 3, sand, gravel).astype(BLOCK_DTYPE)
    step = 128
    for xs in range(0, W, step):
        sl = slice(xs, xs + step)
        s = sea[sl][..., None]
        yt = ytop[sl][..., None]
        c = coast[sl][..., None]
        lnd = ~s
        n = s.shape[0]
        g = np.zeros((n, D, H), BLOCK_DTYPE)
        g[np.broadcast_to(lnd & (yy < yt), g.shape)] = stone
        g[np.broadcast_to(lnd & ~c & (yy >= yt - 3) & (yy < yt), g.shape)] = dirt
        g[np.broadcast_to(lnd & c & (yy >= SEABED) & (yy < yt), g.shape)] = quay
        g = np.where(lnd & (yy == yt), surf[sl][..., None], g)
        g[np.broadcast_to(s & (yy < SEABED), g.shape)] = stone
        g = np.where(s & (yy == SEABED), seabed_blk[sl][..., None], g)
        g[np.broadcast_to(s & (yy > SEABED) & (yy <= SEA_TOP), g.shape)] = water
        G[sl] = g
    return ytop, roads_mask


def build_rails(G, ytop, osm, sea, deck=None):
    cells = set()
    for el in osm:
        # trams, the main line into the Central Railway Station, metro where it is above ground
        if el["type"] != "way" or "geometry" not in el or \
                el.get("tags", {}).get("railway") not in ("tram", "rail", "light_rail", "subway", "narrow_gauge"):
            continue
        t = el["tags"]
        if t.get("tunnel") in ("yes", "building_passage") or t.get("level", "0").startswith("-") or \
                t.get("location") == "underground" or t.get("service") in ("siding_disused",):
            continue
        pts = osm_line(el)
        for (x0, z0), (x1, z1) in zip(pts, pts[1:]):
            n = int(max(abs(x1 - x0), abs(z1 - z0)) * 2) + 1
            prev = None
            for i in range(n + 1):
                x = int(math.floor(x0 + (x1 - x0) * i / n))
                z = int(math.floor(z0 + (z1 - z0) * i / n))
                if prev and x != prev[0] and z != prev[1]:
                    cells.add((x, prev[1]))     # keep 4-connected
                cells.add((x, z))
                prev = (x, z)
    for x, z in cells:
        if not (0 <= x < W and 0 <= z < D) or (sea[x, z] and not (deck is not None and deck[x, z])):
            continue
        n = (x, z - 1) in cells
        s = (x, z + 1) in cells
        e = (x + 1, z) in cells
        w = (x - 1, z) in cells
        if (n or s) and not (e or w):
            shape_ = "north_south"
        elif (e or w) and not (n or s):
            shape_ = "east_west"
        elif n and e:
            shape_ = "north_east"
        elif n and w:
            shape_ = "north_west"
        elif s and e:
            shape_ = "south_east"
        elif s and w:
            shape_ = "south_west"
        else:
            shape_ = "north_south"
        y = ytop[x, z] + 1
        if y < H and G[x, z, y] == AIR:
            G[x, z, y] = P(f"rail[shape={shape_},waterlogged=false]")


# ---------------------------------------------------------------- buildings
FACADE = {
    "1": ["white_concrete", "light_gray_concrete", "smooth_stone", "calcite"],
    "2": ["bricks", "red_terracotta", "brown_terracotta", "light_gray_terracotta", "white_terracotta",
          "mud_bricks"],
    "3": ["light_gray_concrete", "gray_concrete", "iron_block", "cyan_terracotta"],
    "4": ["polished_andesite", "stone_bricks", "polished_granite"],
    "5": ["spruce_planks", "birch_planks", "dark_oak_planks"],
    "6": ["light_gray_concrete", "white_concrete"],
    "7": ["white_concrete", "calcite", "white_terracotta", "yellow_terracotta", "light_gray_concrete",
          "orange_terracotta", "smooth_sandstone"],
}
# plastered stone buildings before 1940 (Punavuori, Eira, Ullanlinna): ochre, cream, pink, grey-green
OLD_PLASTER = ["yellow_terracotta", "white_terracotta", "smooth_sandstone", "orange_terracotta",
               "light_gray_terracotta", "calcite", "cyan_terracotta", "terracotta"]
NO_WINDOWS = {"Varastorakennus", "Tehdas", "Muuntamo", "Vaja", "Talousrakennus", "Katos"}
COMMERCIAL = {"Liikerakennus", "Toimistorakennus", "Opetusrakennus", "Tehdas", "Varastorakennus",
              "Paikoitustalo", "Muu rakennus", "Liikenteen rakennus", "Kokoontumisrakennus"}


def building_year(pr):
    v = pr.get("c_valmpvm")
    try:
        return int(v[:4]) if v else None
    except ValueError:
        return None


def build_buildings(G, ytop, dem, ortho, sea, mesh, osm, roads_mask):
    gridbox = shp_box(C.E0 - 5, C.N0 - D - 5, C.E0 + W + 5, C.N0 + 5)
    blds = []
    for g0, pr in load_global()["buildings"]:
        if not g0.intersects(gridbox):
            continue
        g = to_mc_geom(g0)
        if g.is_empty or g.area < 6:
            continue
        blds.append((g, pr))
    # stable order: biggest first, ties by id (same label winner in every tile)
    blds.sort(key=lambda b: (-round(b[0].area, 3), b[1].get("id") or 0))
    label = np.zeros((W, D), np.int32)
    for i, (g, _) in enumerate(blds, start=1):
        minx, minz, maxx, maxz = [int(v) for v in g.bounds]
        x0, z0 = max(minx - 1, 0), max(minz - 1, 0)
        x1, z1 = min(maxx + 2, W), min(maxz + 2, D)
        if x1 <= x0 or z1 <= z0:
            continue
        sub = rasterize([shp_transform(lambda x, z, *a: (np.asarray(x) - x0, np.asarray(z) - z0), g)],
                        x1 - x0, z1 - z0)
        region = label[x0:x1, z0:z1]
        region[sub & (region == 0)] = i

    roof_m = Matcher(ROOF)
    wall_m = Matcher(WALL)
    roof_ids = np.array([P(n) for n in roof_m.names], BLOCK_DTYPE)
    wall_ids = np.array([P(n) for n in wall_m.names], BLOCK_DTYPE)
    glass = P("glass")
    light = P("light[level=13,waterlogged=false]")
    dist_road = ndimage.distance_transform_edt(~roads_mask)

    # OSM entrances
    entrances = [osm_point(e) for e in osm if e["type"] == "node" and "entrance" in e.get("tags", {})]

    stats = {"mesh": 0, "storeys": 0}
    info = []
    for i, (g, pr) in enumerate(blds, start=1):
        bid = pr.get("id") or pr.get("vtj_prt") or i
        minx, minz, maxx, maxz = [int(v) for v in g.bounds]
        x0, z0 = max(minx - 2, 0), max(minz - 2, 0)
        x1, z1 = min(maxx + 3, W), min(maxz + 3, D)
        if x1 <= x0 or z1 <= z0:
            continue
        inb = label[x0:x1, z0:z1] == i
        if inb.sum() < 4:
            continue
        xs, zs = np.nonzero(inb)
        gx, gz = xs + x0, zs + z0
        typ = pr.get("tyyppi") or ""
        year = building_year(pr)
        old = year is not None and year < 1940
        S = pr.get("i_kerrlkm")
        S = int(S) if S else None
        gb = int(62 + round(float(np.percentile(dem[gx, gz], 20))))
        gb = max(gb, 63)
        y0 = gb + 1

        # Storey heights (old stone buildings have tall storeys)
        def storey_heights(n):
            if typ in COMMERCIAL:
                return [4] * n
            if old:
                return [4] + [4 if k % 2 else 3 for k in range(n - 1)]    # ~3.5 m average
            if typ == "Asuin- ja liikerakennus":
                return [4] + [3] * (n - 1)
            return [3] * n

        hm = mesh["top"][gx, gz] + 1 - dem[gx, gz]   # mesh top above ground (m)
        est_S = S or (1 if typ in NO_WINDOWS or typ in ("Parakki", "Vaja", "Muuntamo") else 2)
        est_H = sum(storey_heights(est_S))
        covered = np.mean(hm >= 2.5) >= 0.6
        # the storey count says little about churches and halls (one tall space): trust the mesh
        tall_space = typ in ("Kirkko", "Halli", "Kokoontumisrakennus") or (S is not None and S <= 2 and old)
        # the 2024 mesh may show a building finished in 2024 or later half-built: trust the register
        use_mesh = covered and not (year is not None and year >= 2024) and np.median(hm) >= 0.6 * est_H and \
            (np.median(hm) <= 1.6 * est_H + 6 or (tall_space and np.median(hm) <= 40))
        roof = np.zeros(inb.shape, np.int32)
        if use_mesh:
            stats["mesh"] += 1
            yr = 63 + mesh["top"][gx, gz]
            med = int(np.median(yr))
            church = typ == "Kirkko" or (tall_space and np.percentile(hm, 99) > 30)
            # columns far above the median are noise (cranes, trees), except church spires and towers
            yr = np.where((yr < y0 + 2) | (yr > med + (90 if church else 25)), med, yr)
            roof[xs, zs] = yr
            filt = ndimage.median_filter(roof, size=3)
            keep = inb & church & (roof > med + 6)         # thin spires survive the median filter
            roof = np.where(inb, np.where(keep | (filt <= 0), roof, filt), 0)
            Htot = int(np.median(roof[inb])) - gb
            if S is None:
                S = max(1, round(Htot / (3.6 if old else 3.2)))
            fh = max(Htot / S, 2.5)
            slabs = [gb + int(round(k * fh)) for k in range(S + 1)]
            slabs = sorted(set(s for s in slabs if s - gb >= 0))
            parapet = False
        else:
            stats["storeys"] += 1
            S = est_S
            hs = storey_heights(S)
            slabs = [gb]
            for h_ in hs:
                slabs.append(slabs[-1] + h_)
            roof[inb] = slabs[-1]
            parapet = True
        roof = np.minimum(roof, H - 3)
        top_slab = slabs[-1]

        # Wall test: lowest neighbour roof (outside -> gb-1)
        pad = np.pad(np.where(inb, roof, gb - 1), 1, constant_values=gb - 1)
        nb = np.stack([pad[2:, 1:-1], pad[:-2, 1:-1], pad[1:-1, 2:], pad[1:-1, :-2]])
        wall_from = nb.min(axis=0)
        ex = np.stack([~np.pad(inb, 1)[2:, 1:-1], ~np.pad(inb, 1)[:-2, 1:-1],
                       ~np.pad(inb, 1)[1:-1, 2:], ~np.pad(inb, 1)[1:-1, :-2]])   # +x,-x,+z,-z outside

        mat_key = pr.get("c_julkisivu")
        if mat_key is None and old:
            opts = OLD_PLASTER
        else:
            opts = FACADE.get(mat_key or "7", FACADE["7"])
        base_wall = P(opts[int(hash01(bid, "wall") * len(opts)) % len(opts)])
        # wall colours from the mesh, except for buildings from 2017 on with a facade code: the 2024 mesh
        # textures make their new facades grey and streaky, the register's material is closer
        mesh_colour = use_mesh and not (mat_key is not None and year is not None and year >= 2017)
        floor_block = P("birch_planks" if typ.startswith("Asuin") else "polished_andesite")
        windows = typ not in NO_WINDOWS

        roof_rgb = ortho[gx, gz]
        roof_blocks = roof_ids[roof_m.match(roof_rgb)]

        for k, (lx, lz) in enumerate(zip(xs, zs)):
            x, z = lx + x0, lz + z0
            wx, wz = x + C.GX0, z + C.GZ0          # world coords for repeating patterns
            yr = int(roof[lx, lz])
            wf = int(wall_from[lx, lz])
            col = G[x, z]
            col[gb + 1:yr + 1] = AIR
            # floors
            for s in slabs[:-1]:
                if s < yr:
                    col[s] = floor_block
            col[gb] = floor_block
            # ceiling lights
            if (wx % 6 == 3) and (wz % 6 == 3):
                for a, b in zip(slabs[:-1], slabs[1:]):
                    if b - 1 > a and b <= yr:
                        col[b - 1] = light
            # roof
            col[yr] = roof_blocks[k]
            # walls
            if wf < yr:
                exp = ex[:, lx, lz]
                ys = np.arange(max(wf + 1, gb), yr + 1)
                if mesh_colour:
                    rgbv, ok = mesh_lookup(mesh, np.full(len(ys), x), np.full(len(ys), z), ys)
                    if not ok.all():
                        # try one block outward
                        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                            r2, ok2 = mesh_lookup(mesh, np.full(len(ys), x + dx),
                                                  np.full(len(ys), z + dz), ys)
                            use = ~ok & ok2
                            rgbv[use] = r2[use]
                            ok |= ok2
                    wb = np.where(ok, wall_ids[wall_m.match(rgbv)], base_wall)
                else:
                    wb = np.full(len(ys), base_wall, BLOCK_DTYPE)
                if not exp.any():
                    # inner step of a pitched/stepped roof: roof material, not facade
                    wb = np.full(len(ys), roof_blocks[k], BLOCK_DTYPE)
                col[ys] = wb
                if windows and (exp[0] or exp[1]) != (exp[2] or exp[3]):
                    along = wz if (exp[0] or exp[1]) else wx
                    for a, b in zip(slabs[:-1], slabs[1:]):
                        fh_ = b - a
                        shop = (a == gb and fh_ >= 4 and typ != "Asuinrakennus")
                        if shop:
                            rows = range(a + 1, b)
                            on = along % 4 != 0
                        else:
                            # 2-high windows, 3-high in tall (old) storeys
                            rows = range(a + 1, min(a + (4 if fh_ >= 4 else 3), b))
                            on = along % 3 != 0
                        if on:
                            for yy in rows:
                                if wf < yy < yr:
                                    col[yy] = glass
                if parapet and yr == top_slab and wf < yr and yr + 1 < H:
                    col[yr + 1] = base_wall

        info.append(dict(i=i, x=gx, z=gz, inb=inb, x0=x0, z0=z0, gb=gb, slabs=slabs, roof=roof,
                         ex=ex, wall_from=wall_from))

    # Doors: OSM entrances, else nearest-to-road wall
    door_cells = {}
    ent_by_b = {}
    for ex_, ez_ in entrances:
        xi, zi = int(ex_), int(ez_)
        best = None
        for dx in range(-2, 3):
            for dz in range(-2, 3):
                x, z = xi + dx, zi + dz
                if 0 <= x < W and 0 <= z < D and label[x, z]:
                    d = dx * dx + dz * dz
                    if best is None or d < best[0]:
                        best = (d, x, z, label[x, z])
        if best:
            ent_by_b.setdefault(best[3], []).append((best[1], best[2]))
    for b in info:
        i = b["i"]
        inb, x0, z0, gb = b["inb"], b["x0"], b["z0"], b["gb"]
        cands = ent_by_b.get(i, [])
        placed = []
        for (x, z) in cands:
            lx, lz = x - x0, z - z0
            # snap to nearest wall column of this building
            best = None
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    ax, az = lx + dx, lz + dz
                    if 0 <= ax < inb.shape[0] and 0 <= az < inb.shape[1] and inb[ax, az] \
                            and b["ex"][:, ax, az].sum() == 1:
                        d = dx * dx + dz * dz
                        if best is None or d < best[0]:
                            best = (d, ax, az)
            if best:
                placed.append((best[1], best[2]))
        if not placed:
            best = None
            for ax, az in zip(*np.nonzero(inb)):
                e = b["ex"][:, ax, az]
                if e.sum() != 1:
                    continue
                d = [(1, 0), (-1, 0), (0, 1), (0, -1)][int(np.argmax(e))]
                ox, oz = ax + x0 + d[0], az + z0 + d[1]
                if not (0 <= ox < W and 0 <= oz < D) or sea[ox, oz] or label[ox, oz]:
                    continue
                score = (dist_road[ox, oz], ax + x0 + C.GX0, az + z0 + C.GZ0)
                if best is None or score < best[0]:
                    best = (score, ax, az)
            if best:
                placed.append((best[1], best[2]))
        for ax, az in placed[:6]:
            e = b["ex"][:, ax, az]
            d = [(1, 0), (-1, 0), (0, 1), (0, -1)][int(np.argmax(e))]
            x, z = ax + x0, az + z0
            if b["roof"][ax, az] < gb + 3:
                continue
            f = FACING[d]
            G[x, z, gb + 1] = P(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
            G[x, z, gb + 2] = P(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")
            ox, oz = x + d[0], z + d[1]
            if 0 <= ox < W and 0 <= oz < D and not label[ox, oz]:
                G[ox, oz, gb + 1:gb + 3] = AIR
                if ytop[ox, oz] < gb:
                    G[ox, oz, ytop[ox, oz] + 1:gb + 1] = P("stone_bricks")
            door_cells[(x, z)] = d

        # Ladder between storeys, against a wall away from the doors
        slabs = b["slabs"]
        if len(slabs) < 3:
            continue
        best = None
        for ax, az in zip(*np.nonzero(inb)):
            e = b["ex"][:, ax, az]
            if e.sum() != 1:
                continue
            d = [(1, 0), (-1, 0), (0, 1), (0, -1)][int(np.argmax(e))]
            cx, cz = ax - d[0], az - d[1]          # interior cell next to wall
            if not (0 <= cx < inb.shape[0] and 0 <= cz < inb.shape[1]) or not inb[cx, cz]:
                continue
            if b["ex"][:, cx, cz].any():
                continue
            if b["roof"][cx, cz] < slabs[-1] or b["roof"][ax, az] < slabs[-1]:
                continue
            if any(abs(ax + x0 - dx_) + abs(az + z0 - dz_) < 4 for dx_, dz_ in door_cells):
                continue
            score = (abs(ax - inb.shape[0] / 2) + abs(az - inb.shape[1] / 2), ax, az)
            if best is None or score < best[0]:
                best = (score, cx, cz, d)
        if best:
            _, cx, cz, d = best
            x, z = cx + b["x0"], cz + b["z0"]
            facing = FACING[(-d[0], -d[1])]
            for y in range(slabs[0] + 1, slabs[-2] + 1):
                G[x, z, y] = P(f"ladder[facing={facing},waterlogged=false]")
    print("  buildings:", stats, "doors:", len(door_cells))
    return label


# ---------------------------------------------------------------- vegetation & furniture
def tree_kind(genus):
    genus = genus.lower()
    if "betula" in genus:
        return "birch"
    if any(s in genus for s in ("pinus", "picea", "abies")):
        return "spruce"
    return "oak"


def build_trees(G, ytop, osm, sea, label, roads_mask, skip=None):
    """skip: cells where trees come from elsewhere (the register-based Hyväntoivonpuisto in park.py)."""
    n = 0
    if skip is None:
        skip = np.zeros((W, D), bool)
    occupied = set()
    for el in osm:
        if el["type"] != "node":
            continue
        t = el.get("tags", {})
        if t.get("natural") == "tree":
            x, z = (int(v) for v in osm_point(el))
            if not (0 <= x < W and 0 <= z < D) or sea[x, z] or label[x, z] or skip[x, z]:
                continue
            kind = tree_kind(t.get("genus") or t.get("species") or t.get("taxon") or "")
            rng = np.random.default_rng(el["id"])
            try:
                hgt = float(t.get("height", "0").split()[0])
            except ValueError:
                hgt = 0
            hgt = hgt or rng.uniform(6, 11)
            place_tree(G, x, z, ytop[x, z] + 1, kind, hgt, rng)
            occupied.add((x // 4, z // 4))
            n += 1
        elif t.get("highway") == "street_lamp":
            x, z = (int(v) for v in osm_point(el))
            if not (0 <= x < W and 0 <= z < D) or sea[x, z] or label[x, z]:
                continue
            y = ytop[x, z] + 1
            for dy in range(4):
                if G[x, z, y + dy] == AIR:
                    G[x, z, y + dy] = P("andesite_wall[east=none,north=none,south=none,up=true,"
                                        "waterlogged=false,west=none]")
            G[x, z, y + 4] = P("lantern[hanging=false,waterlogged=false]")
        elif t.get("amenity") == "bench":
            x, z = (int(v) for v in osm_point(el))
            if 0 <= x < W and 0 <= z < D and not sea[x, z] and not label[x, z]:
                y = ytop[x, z] + 1
                if G[x, z, y] == AIR:
                    G[x, z, y] = P("spruce_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")
    # woods and parks without mapped trees: a tree on a jittered 7 m world grid, snapped to the
    # nearest mesh canopy top, away from roads, buildings and mapped trees
    woods = osm_polygons(osm, lambda t: t.get("natural") in ("wood", "scrub", "tree_row") or
                         t.get("landuse") in ("forest", "cemetery", "grass") or
                         t.get("leisure") in ("park", "garden"))
    nw = 0
    if woods:
        wm = rasterize(woods) & ~sea & (label == 0) & ~ndimage.binary_dilation(roads_mask, iterations=2) & ~skip
        canopy = _GLOBAL_CANOPY["h"]
        spacing = 7
        gx0 = -((C.GX0) % spacing)
        gz0 = -((C.GZ0) % spacing)
        for cx in range(gx0, W, spacing):
            for cz in range(gz0, D, spacing):
                wx, wz = cx + C.GX0, cz + C.GZ0
                h = hash01(wx, wz, "wood")
                x = cx + int(h * 5)
                z = cz + int(hash01(wx, wz, "j") * 5)
                if not (2 <= x < W - 2 and 2 <= z < D - 2) or not wm[x, z]:
                    continue
                # snap to the highest canopy cell nearby (tree tops), skip open lawn
                win = canopy[x - 2:x + 3, z - 2:z + 3]
                if win.max() < 4 or win.max() > 30:
                    continue
                dx, dz = np.unravel_index(int(np.argmax(win)), win.shape)
                x, z = x + dx - 2, z + dz - 2
                if not wm[x, z]:
                    continue
                if any((x // 4 + a, z // 4 + b) in occupied for a in (-1, 0, 1) for b in (-1, 0, 1)):
                    continue
                rng = np.random.default_rng((wx * 100003 + wz) % (1 << 62))  # world z can be negative
                kind = "birch" if h < 0.2 else ("spruce" if h > 0.85 else "oak")
                place_tree(G, x, z, ytop[x, z] + 1, kind, float(np.clip(canopy[x, z], 5, 18)), rng)
                nw += 1
    print("  trees:", n, "park/wood trees:", nw)


_GLOBAL_CANOPY = {}


def canopy_height(mesh, dem, bmask):
    """Tree canopy height (m above ground) from the reality mesh (summer): mesh surface >= 3 m above the
    2021 DEM outside building footprints. The 2026 orthophoto is from April, with bare trees."""
    h = np.where(mesh["top"] > -100, mesh["top"] + 1 - dem, 0).astype(np.float32)
    h = np.where(ndimage.binary_dilation(bmask, iterations=2), 0, h)
    return np.where(h >= 3, h, 0)


def place_tree(G, x, z, y, kind, hgt, rng):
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


# ---------------------------------------------------------------- output
def state_colors():
    from blocks import block_rgb
    return np.array([block_rgb(s) for s in P.states], np.uint8)


def render_top(G):
    cols = state_colors()
    nonair = G != AIR
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].transpose(1, 0, 2)
    shade = (0.75 + 0.25 * (topy - 60) / 80).clip(0.6, 1.3).T[..., None]
    return (img * shade).clip(0, 255).astype(np.uint8)      # [z, x, 3]


def _write(args):
    """Write one region: its blocks with their block entities to out/region, its mobs to out/entities.
    bes / ents: SNBT strings of this region's block entities and mobs (extras.by_region)."""
    rx, rz, grid_path, states, out, gx0, gz0, bes, ents = args
    import extras
    import tilecache
    G = np.load(grid_path, mmap_mode="r")
    lx, lz = rx * 512 - gx0, rz * 512 - gz0
    sub = np.ascontiguousarray(G[lx:lx + 512, lz:lz + 512])
    path = out / f"r.{rx}.{rz}.mca"
    mca.write_region(path, rx, rz, sub, 0, states, extras.by_chunk(bes))
    epath = out.parent / "entities" / path.name
    esha = None
    if ents:
        epath.parent.mkdir(parents=True, exist_ok=True)
        mca.write_entities(epath, rx, rz, extras.by_chunk(ents))
        esha = tilecache.file_sha(epath)
    elif epath.exists():
        epath.unlink()                  # the region has no mobs any more
    return rx, rz, tilecache.file_sha(path), esha


_PARK_GRID = {"cells": 0}


def _keep_report(store, key, r):
    """Several tiles run each feature; keep the report of the tile that really built it, and the union
    of the world boxes the feature wrote in any tile ("written": [x0, z0, x1, z1], x1 and z1 exclusive)."""
    old = store.get(key)
    box = r.get("written")
    if old is not None and old.get("written") and box:
        o = old["written"]
        box = [min(o[0], box[0]), min(o[1], box[1]), max(o[2], box[2]), max(o[3], box[3])]
    elif old is not None and old.get("written"):
        box = old["written"]
    if old is None or {"register footprint not found", "outside this tile grid"} & set(old.get("notes", [])) \
            or (not old.get("written") and r.get("written")):
        store[key] = r
    if box:
        store[key]["written"] = box


def run_features(feats, phase, ctx, reports, tracker=None):
    """Run the features of one phase. Each report gets "written": the world box of the blocks the
    feature changed in this tile (None if none) and "outside_area": how many of them lie outside its
    declared area. tracker(feature, before_grid, ctx) is called after each feature with the grid from
    just before it ran (check.py uses it to see exactly which blocks a feature wrote)."""
    for f in feats:
        if f.phase != phase:
            continue
        t0 = time.time()
        before = ctx["G"].copy()
        n_be, n_ent = len(ctx["block_entities"]), len(ctx["entities"])
        r = f.load()(ctx)
        changed = (ctx["G"] != before).any(axis=2)
        if tracker:
            tracker(f, before, ctx)
        del before
        r = dict(r) if isinstance(r, dict) else {"result": r}
        r.setdefault("name", f.title)
        r["feature"] = f.id
        r["seconds"] = round(time.time() - t0, 1)
        if len(ctx["block_entities"]) > n_be or len(ctx["entities"]) > n_ent:
            r["block_entities"] = len(ctx["block_entities"]) - n_be
            r["entities"] = len(ctx["entities"]) - n_ent
        xs, zs = np.nonzero(changed)
        r["written"] = None
        if len(xs):
            r["written"] = [int(xs.min()) + C.GX0, int(zs.min()) + C.GZ0, int(xs.max()) + 1 + C.GX0,
                            int(zs.max()) + 1 + C.GZ0]
            if f.area:
                x0, z0, x1, z1 = f.area
                wx, wz = xs + C.GX0, zs + C.GZ0
                n_out = int(((wx < x0) | (wx >= x1) | (wz < z0) | (wz >= z1)).sum())
                if n_out:
                    r["outside_area"] = n_out
                    print(f"  WARNING feature {f.id} wrote {n_out} columns outside its area {f.area}", flush=True)
        _keep_report(reports, f.id, r)


def build_tile(core, write, feats, use_cache=True, tracker=None):
    """Build one tile core (+ margin) and write its core regions. Returns the tile's summary dict."""
    global W, D
    import bridges
    import features as FT
    import tilecache as TC
    from blocks import block_rgb
    cx0, cz0, cx1, cz1 = core
    W, D = cx1 - cx0 + 2 * C.MARGIN, cz1 - cz0 + 2 * C.MARGIN
    C.set_grid(cx0 - C.MARGIN, cz0 - C.MARGIN)
    t0 = time.time()
    print(f"== tile core x {cx0}..{cx1} z {cz0}..{cz1}  grid {W}x{D} at {C.GX0},{C.GZ0}", flush=True)
    feats = [f for f in feats if f.touches(C.GX0, C.GZ0, W, D)]
    osm = osm_elements()
    dem, ortho, sea, mesh = load_inputs(osm)
    for f in feats:
        if f.phase == "dem":
            f.load()(dem, rasterize)
    bkey = TC.base_key(core, [f for f in feats if f.phase == "dem"])
    base = TC.load_base(core, bkey) if use_cache else None
    lx0, lz0 = C.MARGIN, C.MARGIN
    if base is None:
        G = np.zeros((W, D, H), BLOCK_DTYPE)
        ytop, roads = build_terrain(G, dem, ortho, sea, osm)
        bmask = rasterize([to_mc_geom(g) for g, _ in load_global()["buildings"]
                           if g.intersects(shp_box(C.E0, C.N0 - D, C.E0 + W, C.N0))])
        canopy = canopy_height(mesh, dem, bmask)
        ctx = dict(G=G, P=P, ytop=ytop, dem=dem, sea=sea, mesh=mesh, osm=osm, rasterize=rasterize,
                   osm_line=osm_line, mesh_lookup=mesh_lookup, building_mask=bmask,
                   SEABED=SEABED, SEA_TOP=SEA_TOP, ortho=ortho)
        bridge_reports = []
        for r, v in zip(bridges.build_bridges(ctx), ctx["bridge_views"]):
            # keep each bridge once: in the tile whose core holds its centre
            cx, cz = r["centre"]
            if lx0 <= cx < lx0 + (cx1 - cx0) and lz0 <= cz < lz0 + (cz1 - cz0):
                r["centre"] = [int(cx + C.GX0), int(cz + C.GZ0)]
                view = bridges.render_views(G, P.states, [v], None, block_rgb)
                bridge_reports.append((r, None if view is None else np.asarray(view)))
        deck = ctx["deck"]
        build_rails(G, ytop, osm, sea, deck)
        label = build_buildings(G, ytop, dem, ortho, sea, mesh, osm, roads)
        if use_cache:
            TC.save_base(core, bkey, G, P.states, ytop=ytop, roads=roads, label=label, bmask=bmask,
                         canopy=canopy, deck=deck, bridges=bridge_reports)
    else:
        G = TC.remap(base["G"], base["states"], P)
        ytop, roads, label, bmask = base["ytop"], base["roads"], base["label"], base["bmask"]
        canopy, deck, bridge_reports = base["canopy"], base["deck"], base["bridges"]
    _GLOBAL_CANOPY["h"] = canopy
    ctx = dict(G=G, P=P, ytop=ytop, dem=dem, sea=sea, mesh=mesh, osm=osm, rasterize=rasterize,
               osm_line=osm_line, mesh_lookup=mesh_lookup, building_mask=bmask,
               SEABED=SEABED, SEA_TOP=SEA_TOP, ortho=ortho, deck=deck, label=label, place_tree=place_tree,
               tree_skip=np.zeros((W, D), bool), footprint=np.zeros((W, D), bool),
               # sign texts, chest contents ... and mobs of the features, in world coordinates (extras.py)
               block_entities=[], entities=[])
    feature_reports = {}
    run_features(feats, "pre_trees", ctx, feature_reports, tracker)
    label[ctx["footprint"] & (label == 0)] = 1 << 30      # feature buildings: a sentinel id, not a register id
    build_trees(G, ytop, osm, sea, label, roads, skip=ctx["tree_skip"])
    run_features(feats, "landmark", ctx, feature_reports, tracker)
    if tracker:
        tracker(None, None, ctx)          # end of tile: the final grid
    core_mask = np.zeros((W, D), bool)
    core_mask[lx0:lx0 + (cx1 - cx0), lz0:lz0 + (cz1 - cz0)] = True
    park_mask = ctx.get("park_mask")
    park_cells = int((park_mask & core_mask).sum()) if park_mask is not None else 0
    if write and park_cells > _PARK_GRID["cells"]:
        # the tile holding most of Hyväntoivonpuisto keeps its grid for animals.py (summon spots)
        _PARK_GRID["cells"] = park_cells
        np.save(C.WORK / "grid_park.npy", G)
        json.dump({"states": P.states, "gx0": C.GX0, "gz0": C.GZ0}, open(C.WORK / "grid_park.json", "w"))
    # per-tile previews and reports (composed into the whole-map files by main)
    tdir = TC.TILES / TC.tile_name(core)
    tdir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(render_top(G)[lz0:lz0 + (cz1 - cz0), lx0:lx0 + (cx1 - cx0)]).save(tdir / "top.png")
    json.dump({"bridges": [r for r, _ in bridge_reports], "features": feature_reports},
              open(tdir / "reports.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    views = [v for _, v in bridge_reports if v is not None]
    if views:
        Wt = max(v.shape[1] for v in views)
        img = np.full((sum(v.shape[0] + 6 for v in views), Wt, 3), 255, np.uint8)
        y = 0
        for v in views:
            img[y:y + v.shape[0], :v.shape[1]] = v
            y += v.shape[0] + 6
        Image.fromarray(img).save(tdir / "bridges_side.png")
    elif (tdir / "bridges_side.png").exists():
        (tdir / "bridges_side.png").unlink()
    print(f"  palette {len(P.states)}  {time.time() - t0:.0f}s", flush=True)
    summary = dict(base=bkey, out=TC.output_key(bkey, feats), features=[f.id for f in feats], regions={})
    if not write:
        return summary
    region_dir = C.OUT / "region"
    region_dir.mkdir(parents=True, exist_ok=True)
    grid_path = C.WORK / "grid_tile.npy"
    np.save(grid_path, G)
    json.dump({"states": P.states, "gx0": C.GX0, "gz0": C.GZ0}, open(C.WORK / "grid_tile.json", "w"))
    # block entities and mobs: every tile that holds the feature has them, the tile whose core holds
    # the block writes them (like the blocks)
    import extras
    bes = extras.in_core(ctx["block_entities"], core)
    for be in bes:
        x, y, z = extras.position(be)
        if G[x - C.GX0, z - C.GZ0, y] == AIR:
            print(f"  WARNING block entity {be.get('id')} at {x} {y} {z} has no block", flush=True)
    bes, ents = extras.by_region(bes), extras.by_region(extras.in_core(ctx["entities"], core))
    del G, ctx
    jobs = [(rx, rz, str(grid_path), list(P.states), region_dir, C.GX0, C.GZ0, bes.get((rx, rz), []),
             ents.get((rx, rz), []))
            for rx, rz in C.regions() if cx0 <= rx * 512 < cx1 and cz0 <= rz * 512 < cz1]
    summary["entities"] = {}
    with ProcessPoolExecutor(max_workers=4) as ex:
        for rx, rz, sha, esha in ex.map(_write, jobs):
            summary["regions"][f"r.{rx}.{rz}.mca"] = sha
            if esha:
                summary["entities"][f"r.{rx}.{rz}.mca"] = esha
            print("  wrote region", rx, rz, f"({len(bes.get((rx, rz), []))} block entities, "
                  f"{len(ents.get((rx, rz), []))} mobs)", flush=True)
    return summary


def _canvas_origin():
    """World x, z of the preview canvas corner: the region grid corner (can lie outside the box)."""
    rs = C.regions()
    return min(r[0] for r in rs) * 512, min(r[1] for r in rs) * 512


def _compose_outputs():
    """Whole-map preview and reports from every tile's last saved files (built now or earlier)."""
    import tilecache as TC
    ox, oz = _canvas_origin()
    big = np.zeros((C.BOX_Z1 - oz + 1024, C.BOX_X1 - ox + 1024, 3), np.uint8)
    bridges_all, feats_all, views = [], {}, []
    for core in C.tiles():
        tdir = TC.TILES / TC.tile_name(core)
        if (tdir / "top.png").exists():
            img = np.asarray(Image.open(tdir / "top.png"))
            bx, bz = core[0] - ox, core[1] - oz
            big[bz:bz + img.shape[0], bx:bx + img.shape[1]] = img
        if (tdir / "reports.json").exists():
            rep = json.load(open(tdir / "reports.json", encoding="utf-8"))
            bridges_all += rep["bridges"]
            for k, r in rep["features"].items():
                _keep_report(feats_all, k, r)
        if (tdir / "bridges_side.png").exists():
            views.append(Image.open(tdir / "bridges_side.png").convert("RGB"))
    Image.fromarray(big[C.BOX_Z0 - oz:C.BOX_Z1 - oz, C.BOX_X0 - ox:C.BOX_X1 - ox]).save(C.WORK / "render_top.png")
    json.dump(bridges_all, open(C.WORK / "bridges_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(feats_all, open(C.WORK / "features_report.json", "w", encoding="utf-8"), ensure_ascii=False,
              indent=1, default=str)
    if views:
        Wt = max(v.width for v in views)
        out = Image.new("RGB", (Wt, sum(v.height for v in views)), (255, 255, 255))
        y = 0
        for v in views:
            out.paste(v, (0, y))
            y += v.height
        out.save(C.WORK / "bridges_side.png")
    return bridges_all, feats_all


USAGE = """usage: build.py [--changed] [--tile X,Z] [--feature ID[,ID...]] [--drafts] [--no-write] [--no-cache]
  (no option)     build every tile and write all regions to out/region
  --changed       only tiles whose inputs, code or features changed since their regions were written
  --tile X,Z      only this tile (column, row as in config.tiles(); see data/work/cache/manifest.json)
  --feature IDS   only tiles that these features touch; the named features are built even as drafts
  --drafts        also build draft features (status = "draft")
  --no-write      previews and reports only, no region files
                  (HMC_OUT=DIR in the environment writes to DIR/region and DIR/entities instead of out/)
  --no-cache      rebuild the plain map instead of using data/work/cache"""


def main(argv=None):
    import features as FT
    import tilecache as TC
    argv = sys.argv[1:] if argv is None else argv
    if "-h" in argv or "--help" in argv:
        print(USAGE)
        return

    def opt(name):
        return argv[argv.index(name) + 1] if name in argv else None
    write = "--no-write" not in argv
    use_cache = "--no-cache" not in argv
    only_tile = tuple(int(v) for v in opt("--tile").split(",")) if opt("--tile") else None
    named = opt("--feature").split(",") if opt("--feature") else None
    feats = FT.discover(include_drafts="--drafts" in argv)
    if named:
        extra = [f for f in FT.discover(only=named) if f.id not in {g.id for g in feats}]
        feats = sorted(feats + extra, key=lambda f: (FT.PHASES.index(f.phase), f.order, f.id))
    C.WORK.mkdir(parents=True, exist_ok=True)
    load_global()
    osm_all()
    rs = C.regions()
    rx0, rz0 = min(r[0] for r in rs), min(r[1] for r in rs)
    man = TC.manifest()
    todo = []
    for core in C.tiles():
        key = ((core[0] // 512 - rx0) // 2, (core[1] // 512 - rz0) // 2)
        if only_tile and key != only_tile:
            continue
        gx0, gz0 = core[0] - C.MARGIN, core[1] - C.MARGIN
        w, d = core[2] - core[0] + 2 * C.MARGIN, core[3] - core[1] + 2 * C.MARGIN
        if named and not any(f.touches(gx0, gz0, w, d) for f in feats if f.id in named):
            continue
        if "--changed" in argv:
            tf = [f for f in feats if f.touches(gx0, gz0, w, d)]
            okey = TC.output_key(TC.base_key(core, [f for f in tf if f.phase == "dem"]), tf)
            old = man["tiles"].get(TC.tile_name(core), {})
            if old.get("out") == okey and all((C.OUT / "region" / r).exists() for r in old.get("regions", {})):
                continue
        todo.append((key, core))
    print(f"{len(todo)} tile(s) to build: {[k for k, _ in todo]}  features: {[f.id for f in feats]}", flush=True)
    for key, core in todo:
        summary = build_tile(core, write, feats, use_cache)
        summary["tile"] = list(key)
        if write:
            man["tiles"][TC.tile_name(core)] = summary
            man["regions"].update(summary["regions"])
            ents = man.setdefault("entities", {})
            for r in summary["regions"]:                 # the tile's regions: their mobs are replaced too
                ents.pop(r, None)
            ents.update(summary["entities"])
            TC.save_manifest(man)
    bridges_all, feats_all = _compose_outputs()
    for r in bridges_all:
        print("  bridge", {k: r.get(k) for k in ("name", "structure", "source", "length", "deck_y",
                                                 "clear_water", "clear_land", "dug", "embank", "piers", "pylons",
                                                 "notes")})
    for k, r in feats_all.items():
        print("  feature", k, {a: b for a, b in r.items() if a not in ("feature",)})
    print("palette size", len(P.states))
    if write and todo:
        json.dump({"states": P.states}, open(C.OUT / "palette.json", "w"))


if __name__ == "__main__":
    main()
