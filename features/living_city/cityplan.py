"""living_city: what is decided for the whole map before any tile is built.

Everything here comes from the building register, OSM and feature.toml only, never from a tile grid, so
every tile (and every test crop) gets the same answers:

    buildings()        the register buildings in world coordinates with their kind (flats, house, office ...)
    footprint(id)      the cells a building owns
    plan()             per building: is it a candidate, how many villagers (density cap), whether it hosts
                       a vegetable plot; and the planned bell sites
    osm()              entrances, the shops of each building, buildings on a main street, streets for cars
    road_mask(box)     cells on or beside a street for cars (no bells there)

See research.md for the rules and numbers.
"""
import functools
import json
import math
import tomllib
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely import ops
from shapely.geometry import LineString, Point, box, shape
from shapely.strtree import STRtree

import config as C

HERE = Path(__file__).resolve().parent
CFG = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))["city"]

PAD = 8                      # spare cells round a footprint window (door steps, water check)
MAXB = 140                   # a building longer than this is not fitted out: with its yard it must fit
FARM_MAXB = 100              # whole inside the 192-block tile margin (so every tile agrees)
FARM_PAD = 30                # a plot host looks this far round its footprint for a lawn
MIN_AREA = 30                # m2: smaller buildings stay as they are
CAP = CFG["cap"]             # villagers in any circle of CAP_R blocks
CAP_R = CFG["cap_radius"]
LAT = 40                     # the cap is checked on circles round the points of this lattice
BELL_CELL = CFG["bell_cell"]
FARM_CELL = CFG["farm_cell"]


def h01(*a):
    """Stable pseudo-random number in [0, 1) from any key (world cell, building id ...)."""
    return (zlib.crc32(repr(a).encode()) & 0xFFFFFF) / 0x1000000


# ---------------------------------------------------------------- kinds of building
# register use code (c_kayttark, Statistics Finland 1994 classification) -> kind
_CODE = {"011": "house", "012": "house", "013": "house", "021": "row", "022": "row", "032": "flats", "039": "flats",
         "111": "shop", "112": "shop", "119": "shop", "121": "hotel", "123": "hotel", "124": "hotel", "129": "hotel",
         "131": "flats", "139": "flats", "141": "restaurant", "151": "office",
         "211": "ward", "213": "ward", "214": "ward", "215": "ward", "219": "ward", "221": "flats", "222": "flats",
         "223": "flats", "229": "ward", "231": "school", "239": "school",
         "311": "hall", "312": "hall", "322": "library", "323": "hall", "324": "hall", "331": "hall",
         "341": "church", "342": "church", "349": "hall", "351": "sports", "352": "sports", "353": "sports",
         "354": "sports", "359": "sports", "369": "hall",
         "511": "school", "521": "school", "531": "school", "532": "school", "541": "school", "549": "school"}
_TYPE = {"Asuinrakennus": "flats", "Asuin- ja liikerakennus": "flats", "Liikerakennus": "shop",
         "Toimistorakennus": "office", "Opetusrakennus": "school", "Päiväkoti": "school", "Kirkko": "church",
         "Halli": "sports", "Sairaala": "ward", "Palvelutalo": "flats"}
# register types that stay shells whatever the use code says (outbuildings, plant, storage, parking)
SHELL_TYPES = {"Talousrakennus", "Vapaa-ajan rakennus", "Varastorakennus", "Vaja", "Tehdas", "Räystäs (stereo)",
               "Muuntamo", "Kauppa tai kioski", "Autotalli", "Parakki", "Käymälä", "Sauna", "Vartiorakennus",
               "Huoltorakennus", "Paikoitustalo", "Pienteollisuusrakennus", "Pumppaamo", "Asemarakennus",
               "Pukusuoja", "Huoltoasema", "Lämpökeskus", "Katos"}
RESIDENTIAL = ("flats", "house")
OPEN_KINDS = ("house", "church", "hall", "sports")          # one open room per storey, no corridor


def kind_of(pr, area):
    """(kind or None, why not)."""
    typ = pr.get("tyyppi") or ""
    code = pr.get("c_kayttark")
    if typ in SHELL_TYPES:
        return None, f"shell: {typ}"
    kind = _CODE.get(code) if code else None
    if kind is None and code and code[0] in "16789":
        return None, f"shell: use code {code[0]}xx"            # transport, industry, storage, rescue, other
    if kind is None:
        kind = _TYPE.get(typ)
    if kind is None:
        return None, f"shell: {typ or 'unknown type'}"
    storeys = pr.get("i_kerrlkm") or 0
    if kind == "row":
        kind = "house" if area <= 170 else "flats"
    elif kind == "flats" and not code and storeys <= 2 and area < 220:
        kind = "house"
    elif kind == "house" and area > 400:
        kind = "flats"
    return kind, None


class B:
    """One register building."""
    __slots__ = ("id", "poly", "pr", "area", "bounds", "kind", "why", "index", "c")


@functools.lru_cache(maxsize=1)
def buildings():
    """Register buildings, biggest first (the plain map's order: where footprints overlap, the bigger
    building owns the cells)."""
    feats = json.load(open(C.RAW / "Rakennukset_alue_rekisteritiedot.json", encoding="utf-8"))["features"]
    out = []
    for f in feats:
        g = shape(f["geometry"])
        if g.is_empty or g.area < 6:
            continue
        out.append((g, f["properties"]))
    out.sort(key=lambda b: (-round(b[0].area, 3), b[1].get("id") or 0))
    res = []
    for i, (g, pr) in enumerate(out):
        b = B()
        b.index, b.id, b.pr, b.area = i, pr.get("id"), pr, g.area
        b.poly = ops.transform(lambda e, n, *a: (np.asarray(e) - C.WORLD_E0, C.WORLD_N0 - np.asarray(n)), g)
        b.bounds = b.poly.bounds
        b.c = ((b.bounds[0] + b.bounds[2]) / 2, (b.bounds[1] + b.bounds[3]) / 2)
        b.kind, b.why = kind_of(pr, g.area)
        res.append(b)
    return res


@functools.lru_cache(maxsize=1)
def _index():
    bs = buildings()
    return {b.id: b for b in bs if b.id is not None}, STRtree([b.poly for b in bs])


def find(reg_id):
    return _index()[0][reg_id]


def raster(g, x0, z0, w, d):
    """Cells [x, z] of a world polygon in the window (x0, z0, w, d): the same cells as build.rasterize
    gives (cell (x, z) covers [x, x+1) x [z, z+1))."""
    img = Image.new("1", (w, d), 0)
    dr = ImageDraw.Draw(img)
    for p in (g.geoms if g.geom_type == "MultiPolygon" else [g]):
        dr.polygon([(c[0] - 0.5 - x0, c[1] - 0.5 - z0) for c in p.exterior.coords], fill=1)
        for h in p.interiors:
            dr.polygon([(c[0] - 0.5 - x0, c[1] - 0.5 - z0) for c in h.coords], fill=0)
    return np.array(img, dtype=bool).T


def window(b, pad=PAD):
    """(x0, z0, w, d) of a building's window in world blocks."""
    x0, z0 = int(math.floor(b.bounds[0])) - pad, int(math.floor(b.bounds[1])) - pad
    return x0, z0, int(math.ceil(b.bounds[2])) + pad + 1 - x0, int(math.ceil(b.bounds[3])) + pad + 1 - z0


def footprint(reg_id, pad=PAD):
    """(x0, z0, mask[x, z]) of a building in world blocks: its polygon minus the cells of bigger
    buildings that overlap it."""
    b = find(reg_id)
    x0, z0, w, d = window(b, pad)
    m = raster(b.poly, x0, z0, w, d)
    bs = buildings()
    for j in _index()[1].query(b.poly):
        if j < b.index:
            m &= ~raster(bs[j].poly, x0, z0, w, d)
    return x0, z0, m


def building_mask(x0, z0, w, d):
    """Cells of any register building in a world window."""
    img = np.zeros((w, d), bool)
    bs = buildings()
    for j in _index()[1].query(box(x0 - 1, z0 - 1, x0 + w + 1, z0 + d + 1)):
        img |= raster(bs[j].poly, x0, z0, w, d)
    return img


# ---------------------------------------------------------------- OSM
def _osm():
    import build
    return build.osm_all()


def _xz(en):
    return [(float(e) - C.WORLD_E0, C.WORLD_N0 - float(n)) for e, n in en if np.isfinite(e)]


CAR = {"motorway": 14, "trunk": 12, "primary": 12, "secondary": 10, "tertiary": 8, "unclassified": 6,
       "residential": 7, "living_street": 6, "service": 4, "motorway_link": 7, "primary_link": 6,
       "secondary_link": 6, "tertiary_link": 6}
MAIN = ("primary", "secondary", "tertiary")
# OSM shop / amenity value -> (Finnish label, villager jobs, may the OSM name go on the sign)
_T = {}
for _keys, _label, _jobs, _named in (
        ("supermarket convenience greengrocer deli kiosk alcohol beverages confectionery chocolate health_food "
         "farm frozen_food dairy cheese tea coffee wine", "Ruokakauppa", ("farmer", "butcher"), True),
        ("bakery pastry", "Leipomo", ("farmer",), True),
        ("butcher", "Lihakauppa", ("butcher",), True),
        ("seafood fishing", "Kalakauppa", ("fisherman",), True),
        ("cafe ice_cream", "Kahvila", ("farmer", "butcher"), True),
        ("restaurant fast_food food_court", "Ravintola", ("butcher", "farmer"), True),
        ("bar pub nightclub", "Baari", ("farmer", "cleric"), True),
        ("pharmacy chemist", "Apteekki", ("cleric",), True),
        ("doctors dentist clinic veterinary optician medical_supply hearing_aids herbalist", "Terveysasema",
         ("cleric",), False),
        ("clothes shoes tailor fabric second_hand boutique fashion_accessories bag leather sewing wool",
         "Vaatekauppa", ("shepherd", "leatherworker"), True),
        ("books library", "Kirjakauppa", ("librarian",), True),
        ("stationery newsagent copyshop", "Paperikauppa", ("cartographer", "librarian"), True),
        ("travel_agency post_office bank estate_agent bureau_de_change ticket", "Toimisto", ("cartographer",), True),
        ("hardware doityourself bicycle car_repair locksmith tool_hire paint car_parts", "Rautakauppa",
         ("toolsmith", "weaponsmith", "mason"), True),
        ("hairdresser beauty massage tattoo cosmetics perfumery", "Parturi-kampaamo", ("shepherd",), False),
        ("florist garden_centre", "Kukkakauppa", ("farmer",), True),
        ("pet", "Eläinkauppa", ("shepherd", "farmer"), True),
        ("sports outdoor hunting toys games", "Urheilukauppa", ("fletcher",), True),
        ("jewelry watches antiques art gift interior_decoration furniture frame kitchen houseware music "
         "electronics mobile_phone computer hifi photo department_store variety_store mall", "Kauppa",
         ("mason", "toolsmith", "cartographer"), True)):
    for _k in _keys.split():
        _T[_k] = (_label, _jobs, _named)
AMENITIES = ("cafe", "restaurant", "bar", "pub", "fast_food", "pharmacy", "bank", "library", "dentist", "doctors",
             "clinic", "post_office", "veterinary", "ice_cream", "food_court", "nightclub", "bureau_de_change")


def _poi(tg):
    """(label, jobs, name or None, rank) of an OSM shop-like element on the ground floor, or None.
    Names of practices, offices and hairdressers are often a person's name: those get the label only,
    unless OSM gives a brand."""
    lvl = str(tg.get("level", "0")).split(";")[0]
    if lvl not in ("0", "0.5", ""):
        return None
    shop = tg.get("shop")
    amen = tg.get("amenity") if tg.get("amenity") in AMENITIES else None
    if shop in ("vacant", "no"):
        return None
    kind = shop or amen
    if kind in _T:
        label, jobs, named = _T[kind]
        if kind == "library":
            label = "Kirjasto"
    elif kind:
        label, jobs, named = "Kauppa", ("mason", "toolsmith", "cartographer"), True
    elif tg.get("craft"):
        label, jobs, named = "Paja", ("toolsmith", "mason", "weaponsmith"), False
    elif tg.get("office"):
        label, jobs, named = "Toimisto", ("cartographer",), False
    else:
        return None
    name = tg.get("name") if (named or tg.get("brand")) else None
    rank = (0 if name else 1, 0 if shop else 1 if amen else 2)
    return label, jobs, name, rank


@functools.lru_cache(maxsize=1)
def osm():
    """dict(entrances [(x, z)], pois {building id: [(label, jobs, name)] at most 3}, main {ids of buildings
    on a primary, secondary or tertiary street}, car [(points, half width)])."""
    bs = buildings()
    tree = _index()[1]
    ents, found, car, main = [], {}, [], []
    for el in _osm():
        tg = el.get("tags") or {}
        en = el.get("_en")
        if en is None or not len(en) or not tg:
            continue
        if el["type"] == "node" and "entrance" in tg:
            ents.append(_xz(en)[0])
        if el["type"] == "way" and tg.get("highway") in CAR:
            if tg.get("tunnel") in ("yes", "building_passage") or tg.get("area") == "yes" or \
                    tg.get("covered") == "yes" or tg.get("indoor") == "yes" or str(tg.get("level", "0")).startswith("-"):
                continue
            pts = _xz(en)
            if len(pts) > 1:
                car.append((pts, CAR[tg["highway"]] / 2))
                if tg["highway"] in MAIN:
                    main.append(LineString(pts))
    # shops: from osm_pois.json in this folder (pois.py; the map's OSM extract leaves shops out)
    pfile = HERE / "osm_pois.json"
    for typ, oid, x, z, tg in (json.loads(pfile.read_text(encoding="utf-8")) if pfile.exists() else []):
        p = _poi(tg)
        if not p:
            continue
        pt = Point(x, z)
        best = None
        for j in tree.query(pt.buffer(1.5)):
            j = int(j)
            if bs[j].poly.distance(pt) <= 1.5 and (best is None or j < best):
                best = j
        if best is not None and bs[best].id is not None:
            found.setdefault(bs[best].id, []).append((p[3], oid, p[:3]))
    on_main = set()
    for ln in main:
        for j in tree.query(ln.buffer(14)):
            j = int(j)
            if bs[j].id is not None and bs[j].poly.distance(ln) <= 14:
                on_main.add(bs[j].id)
    pois = {}
    for rid, lst in found.items():
        seen, keep = set(), []
        for _, _, p in sorted(lst, key=lambda t: t[:2]):
            if (p[2] or p[0]) not in seen:
                seen.add(p[2] or p[0])
                keep.append(p)
        pois[rid] = keep[:3]
    return dict(entrances=ents, pois=pois, main=on_main, car=car)


def road_mask(x0, z0, w, d, extra=4.0):
    """Cells within `extra` blocks of a street for cars, in a world window. Coordinates are rounded to
    half blocks first, so the same world cell gets the same answer whatever the window."""
    img = Image.new("1", (w, d), 0)
    dr = ImageDraw.Draw(img)
    for pts, half in osm()["car"]:
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        m = half + extra + 2
        if max(xs) < x0 - m or min(xs) > x0 + w + m or max(zs) < z0 - m or min(zs) > z0 + d + m:
            continue
        q = [(round(x * 2) / 2 - x0, round(z * 2) / 2 - z0) for x, z in pts]
        wid = int(round(2 * (half + extra)))
        dr.line(q, fill=1, width=wid)
        for x, z in q:
            dr.ellipse((x - wid / 2, z - wid / 2, x + wid / 2, z + wid / 2), fill=1)
    return np.array(img, dtype=bool).T


# ---------------------------------------------------------------- other features
def exclusions():
    """World boxes (x0, z0, x1, z1) of other features' buildings and grounds (feature.toml [city] exclude):
    no building that touches one is fitted out and no bell or plot is put in one."""
    return [tuple(e[:4]) for e in CFG["exclude"]]


def excluded(b):
    """Does a fifth or more of a building's footprint lie in one of the boxes? (A box is the bounding
    box of a feature that may be L-shaped: a neighbour that only reaches into its corner stays in.)"""
    for e in exclusions():
        if b.bounds[0] < e[2] and b.bounds[2] > e[0] and b.bounds[1] < e[3] and b.bounds[3] > e[1]:
            if b.poly.intersection(box(*e)).area >= 0.2 * b.poly.area:
                return True
    return False


@functools.lru_cache(maxsize=1)
def _excluded():
    return [b for b in buildings() if excluded(b)]


def excluded_mask(x0, z0, w, d):
    """Footprint cells of the register buildings that belong to other features, in a world window."""
    out = np.zeros((w, d), bool)
    for b in _excluded():
        if b.bounds[0] < x0 + w and b.bounds[2] > x0 and b.bounds[1] < z0 + d and b.bounds[3] > z0:
            out |= raster(b.poly, x0, z0, w, d)
    return out


# ---------------------------------------------------------------- the plan
def demand(b):
    """Villagers a building would like (before the density cap)."""
    k, pr = b.kind, b.pr
    flats = int(pr.get("i_asuinhuoneistojen_lkm") or 0)
    if k == "house":
        return 1 if h01(b.id, "house") < CFG["house_share"] else 0
    if k == "flats":
        return 1 if flats <= 8 else 2 if flats <= 30 else 3 if flats <= 70 else 4
    if k in ("shop", "office", "school", "hotel", "ward", "library"):
        return 2 if b.area < 600 else 3
    if k == "restaurant":
        return 2
    if k == "church":
        return 1 if b.area < 500 else 2
    return 1                                                   # hall, sports


def static_skip(b):
    """Why a building is never fitted out (register only), or None."""
    if b.id is None:
        return "no register id"
    if not (C.BOX_X0 <= b.c[0] < C.BOX_X1 and C.BOX_Z0 <= b.c[1] < C.BOX_Z1):
        return "outside the map box"
    if b.bounds[0] < C.BOX_X0 + 2 or b.bounds[1] < C.BOX_Z0 + 2 or b.bounds[2] > C.BOX_X1 - 2 or b.bounds[3] > C.BOX_Z1 - 2:
        return "on the edge of the map box"
    if b.kind is None:
        return b.why
    if b.area < MIN_AREA:
        return "tiny (under 30 m2)"
    if max(b.bounds[2] - b.bounds[0], b.bounds[3] - b.bounds[1]) > MAXB:
        return f"longer than {MAXB} blocks"
    if b.pr.get("c_valmpvm") is None:
        return "no completion date (planned or under construction)"
    if excluded(b):
        return "inside another feature's area"
    return None


@functools.lru_cache(maxsize=1)
def plan():
    """dict(info {id: dict(kind, want, n, farm, skip)}, bells [(x, z)], peak)."""
    bs = buildings()
    info, cands = {}, []
    for b in bs:
        if b.id is None:
            continue
        why = static_skip(b)
        info[b.id] = dict(kind=b.kind, n=0, want=0, farm=False, skip=why)
        if why is None:
            info[b.id]["want"] = demand(b)
            cands.append(b)
    # ---- density cap: at most CAP villagers in any circle of CAP_R blocks. Every such circle lies
    # inside a circle of CAP_R + LAT * 0.71 round a lattice point, so those are counted.
    R = CAP_R + LAT * 0.7072
    nx, nz = (C.BOX_X1 - C.BOX_X0) // LAT + 12, (C.BOX_Z1 - C.BOX_Z0) // LAT + 12
    count = np.zeros((nx, nz), np.int32)
    k = int(R // LAT) + 1
    off = [(i, j) for i in range(-k, k + 1) for j in range(-k, k + 1)]

    def near(b):
        fx, fz = (b.c[0] - C.BOX_X0) / LAT + 6, (b.c[1] - C.BOX_Z0) / LAT + 6
        ix, iz = int(round(fx)), int(round(fz))
        return [(ix + i, iz + j) for i, j in off
                if 0 <= ix + i < nx and 0 <= iz + j < nz and math.hypot(ix + i - fx, iz + j - fz) * LAT <= R]
    cells = {b.id: near(b) for b in cands}
    order = sorted(cands, key=lambda b: (h01(b.id, "order"), b.id))
    for rnd in range(4):
        for b in order:
            if info[b.id]["want"] <= rnd:
                continue
            cs = cells[b.id]
            if all(count[c] < CAP for c in cs):
                for c in cs:
                    count[c] += 1
                info[b.id]["n"] += 1
    # ---- bells: one per BELL_CELL lattice cell with villager homes, at their centre of weight
    acc = {}
    for b in cands:
        n = info[b.id]["n"]
        if n:
            a = acc.setdefault((int(b.c[0] // BELL_CELL), int(b.c[1] // BELL_CELL)), [0.0, 0.0, 0])
            a[0] += b.c[0] * n
            a[1] += b.c[1] * n
            a[2] += n
    bells = sorted((int(round(a[0] / a[2])), int(round(a[1] / a[2]))) for a in acc.values())
    # ---- vegetable plots: in each FARM_CELL lattice cell the residential villager building with the
    # lowest hash looks for a lawn (inside its own cell, so two hosts never compete for one lawn)
    best = {}
    for b in cands:
        if info[b.id]["n"] and b.kind in RESIDENTIAL and \
                max(b.bounds[2] - b.bounds[0], b.bounds[3] - b.bounds[1]) <= FARM_MAXB:
            key = (int(b.c[0] // FARM_CELL), int(b.c[1] // FARM_CELL))
            v = (h01(b.id, "farm"), b.id)
            if h01(key, "farmcell") < CFG["farm_share"] and (key not in best or v < best[key]):
                best[key] = v
    for _, rid in best.values():
        info[rid]["farm"] = True
    hosts = [b for b in cands if info[b.id]["farm"]]
    return dict(info=info, bells=bells, peak=int(count.max()), hosts=hosts)
