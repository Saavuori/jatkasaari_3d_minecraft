"""Make features/underground/tunnels.json from OpenStreetMap and the published depths in research.md.

    .venv/Scripts/python features/underground/make_data.py          # writes tunnels.json, prints a summary

Dev tool, not part of the build: the feature (feature.py) reads only tunnels.json. Everything is in world
coordinates (x = E - 25494400, z = 6672500 - N). Heights: block y = 62 + N2000 height. For each object the
floor block y is given ("F"): people (or rails) stand on top of it.

Levels used (sources and guesses in research.md):
  metro station: platform top block y_p = 62 + platform height; track bed F = y_p - 2 (rail at F + 1)
  metro line between stations: F interpolated by chainage between the station and control points
  service tunnels: floor heights per way below (KEHU, Kluuvi tunnel, Suomenlinna tunnel are guesses)
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import rasterio
from shapely.geometry import LineString, Point, Polygon, mapping
from shapely.ops import unary_union, substring

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import config as C          # noqa: E402

OUT = HERE / "tunnels.json"
BOX = (0, -1500, 4600, 2300)          # world x0, z0, x1, z1 of the data box

# ------------------------------------------------------------------ inputs
_dem = None


def ground(x, z):
    """DEM height (N2000 m) at world x, z."""
    global _dem
    if _dem is None:
        with rasterio.open(C.RAW / "dem_2021_1m.tif") as ds:
            _dem = ds.read(1).T
    xi, zi = int(math.floor(x)) - C.BOX_X0, int(math.floor(z)) - C.BOX_Z0
    return float(_dem[xi, zi])


def ytop(x, z):
    return max(63, 62 + round(ground(x, z)))


def osm_ways():
    import build
    out = {}
    for el in build.osm_all():
        if el["type"] in ("way", "node") and "_en" in el and len(el["_en"]):
            pts = [(float(e - C.WORLD_E0), float(C.WORLD_N0 - n)) for e, n in el["_en"] if e == e]
            out[(el["type"], el["id"])] = dict(tags=el.get("tags", {}), pts=pts)
    return out


# ------------------------------------------------------------------ metro
# platform top heights (N2000 m). Ruoholahti: "26 m deep" below the ground at the station.
STATIONS = {
    "Ruoholahti": dict(ids=[132880861, 559501548], mode="poly", depth=26.0),
    "Kamppi": dict(ids=[28931419, 300319780], mode="between", h=-15.0),
    "Rautatientori": dict(ids=[18378772, 300319781], mode="between", h=-22.0),
    "Helsingin yliopisto": dict(ids=[35744431, 560328564], mode="split", h=-22.0),
    "Hakaniemi": dict(ids=[1113145702, 1113145704], mode="hull", h=-21.0),
}
MAIN = [373890219, 384381070, 320761265, 1302542786, 1302542787, 35744552, 122595259]
# control points on the line between stations: (x, z, rail-top height N2000, note)
CONTROLS = [
    (0, 195, -30.0, "guess: Länsimetro descending toward Lauttasaarensalmi (box edge)"),
    (2857, -1222, -28.0, "Kaupunkiliikenne: track 28 m below sea level under Pitkäsilta"),
]
STATION_H = 9            # cavern height above the track bed
TRACK_R, TRACK_H = 3.0, 6    # half width of one track tube, clear height above the bed
PLATFORM_CLEAR = 1.7     # platform edge to track centre line (m)
SPLIT_W = 10.0           # width of each platform hall of a split station (from the OSM platform edge)

# entrances with stair/escalator shafts: (station, OSM node id, label)
ENTRANCES = [
    ("Ruoholahti", 2399857026, "Itämerenkatu 14 (the only entrance)"),
    ("Kamppi", 14258325010, "Kamppi B (west entrance, Fredrikinkatu side)"),
    ("Kamppi", 256267084, "Kamppi D (east, Simonkatu side)"),
    ("Rautatientori", 189437356, "Rautatientori A (Asema-aukio / Kaivokatu)"),
    ("Helsingin yliopisto", 176233847, "Helsingin yliopisto C (Kaisaniemenkatu)"),
]
HALL_DEPTH = 6           # ticket-hall floor below the street (m)
ESC_SLOPE = 0.577        # 30 degree escalator shafts
STAIR_SLOPE = 1.0        # street stairs

# ------------------------------------------------------------------ service tunnels
# (name, kind, [way ids in order along the chain], r, h, [(chain position, F)], portal_start, portal_end)
#   chain position: "start", "end", float metres, or ("near", x, z)
# F values are floor block y = 62 + floor height (N2000).
KEHU_LEVEL = 62 - 10          # guess: KEHU level sections at N2000 -10 m
PARK_LOW, PARK_UP = KEHU_LEVEL, KEHU_LEVEL + 4


def portal_f(way_pts, end):
    x, z = way_pts[0] if end == 0 else way_pts[-1]
    return 62 + ground(x, z)


ROADS = [
    # KEHU west ramp: portal at Ruoholahdenkatu (Lapinrinne), down to the west roundabout (max grade 7 %)
    dict(name="KEHU ramp (Ruoholahdenkatu)", kind="road", ways=[32732949, 34572844], r=6.5, h=7,
         levels=[("start", "ground"), ("end", KEHU_LEVEL)], portal=(True, False), lining="andesite"),
    dict(name="KEHU west roundabout (under Lapinlahdenkatu / Albertinkatu)", kind="road", ways=[43997240], r=6.5, h=7,
         levels=[("start", KEHU_LEVEL)], portal=(False, False), lining="andesite"),
    dict(name="KEHU main tunnel east", kind="road", ways=[43997238, 1122952689], r=6.5, h=7,
         levels=[("start", KEHU_LEVEL)], portal=(False, False), lining="andesite"),
    dict(name="KEHU loop (Stockmann service yard side)", kind="road", ways=[29050024], r=4.0, h=6,
         levels=[("start", KEHU_LEVEL)], portal=(False, False), lining="andesite"),
    dict(name="KEHU branch up toward Stockmann", kind="road", ways=[34573416], r=4.0, h=6,
         levels=[("start", KEHU_LEVEL), ("end", KEHU_LEVEL + 5)], portal=(False, False), lining="andesite"),
    dict(name="KEHU branch to the parking cavern", kind="road", ways=[1014258368], r=3.5, h=5,
         levels=[("start", KEHU_LEVEL), ("end", PARK_UP)], portal=(False, False), lining="andesite"),
    dict(name="parking cavern link (upper level)", kind="road", ways=[(1014258369, 1)], r=3.0, h=4,
         levels=[("start", PARK_UP)], portal=(False, False), lining="andesite"),
    dict(name="parking cavern ramp to the lower level", kind="road", ways=[(1014258365, 1)], r=3.0, h=4,
         levels=[("start", PARK_UP), ("end", PARK_LOW)], portal=(False, False), lining="andesite"),
    # Kluuvi U-shaped service tunnel: portals on Puutarhakatu (west leg) and Fabianinkatu (east leg)
    dict(name="Kluuvi service tunnel (Kluuvitunneli)", kind="road",
         ways=[1321510986, 1321510985, 27193233, 1321510987], r=3.5, h=5,
         levels=[("start", "ground"), ("slope", 0.08, 62 - 6), ("end", "ground")], portal=(True, True), lining="andesite"),
    # Mallaskatu road tunnel (cut and cover, 1969): floor +4.0 at the south portal, +7.0 at the north
    dict(name="Mallaskatu tunnel", kind="road", ways=[15103559], r=4.5, h=5,
         levels=[("start", 62 + 4.0), ("end", 62 + 7.0)], portal=(True, True), lining="light_gray_concrete"),
    # Kamppi bus terminal ramp from Antinkatu
    dict(name="Kamppi bus terminal ramp (Antinkatu)", kind="road", ways=[88551602], r=4.0, h=5,
         levels=[("start", "ground"), ("end", "TERMINAL")], portal=(True, False), lining="light_gray_concrete"),
    # Suomenlinna service tunnel (utility tunnel, 15 m2): Kaivopuisto portal -> Länsi-Mustasaari
    dict(name="Suomenlinna service tunnel (Suomenlinnan huoltotunneli)", kind="utility", ways=[24428545], r=2.0, h=4,
         levels=[("start", "ground"), ("slope", 0.10, 62 - 18), ("end", "ground")], portal=(True, True),
         lining="andesite", slope_end=0.14),
    # Kaisantunneli pedestrian and cycle tunnel (2024): 8 m wide, floor 6 m below the railway platforms
    dict(name="Kaisantunneli", kind="walk", ways=[753384651], r=4.0, h=4,
         levels=[("start", "ground"), ("slope", 0.12, 62 - 1.5), ("end", "ground")], portal=(True, True),
         lining="light_gray_concrete"),
]
TERMINAL_STOPS = "Kamppi, laituri"       # bus-stop nodes of the long-distance terminal (level -1)
TERMINAL_DEPTH = 6.0                     # "about 6 m below ground"
PARKING = dict(name="parking cavern off KEHU (two levels, OSM parking aisles)",
               upper=[1014258370, 1014258371], lower=[1014255660, 1014258367], r=8.0)


# ------------------------------------------------------------------ helpers
def chain(ways, W):
    """Concatenate ways (id or (id, skip_first_n_points)) into one point list, reversing where needed."""
    pts = []
    for w in ways:
        skip = 0
        if isinstance(w, tuple):
            w, skip = w
        p = list(W[("way", w)]["pts"])[skip:]
        if pts:
            if math.dist(pts[-1], p[-1]) < math.dist(pts[-1], p[0]):
                p = p[::-1]
            if math.dist(pts[-1], p[0]) < 0.5:
                p = p[1:]
        pts += p
    return pts


def resample(pts, step=4.0):
    ls = LineString(pts)
    n = max(1, int(math.ceil(ls.length / step)))
    out = [ls.interpolate(i * ls.length / n) for i in range(n + 1)]
    if ls.is_ring or math.dist(pts[0], pts[-1]) < 0.5:
        out[-1] = out[0]
    return [(q.x, q.y) for q in out], ls.length


def profile(pts, levels, slope_end=None):
    """Floor F per point. levels: list of (pos, F); F may be "ground"; ("slope", s, F_mid) builds a
    portal-to-portal profile: from each end the floor goes from the ground at grade s to F_mid."""
    ls = LineString(pts)
    s = np.array([ls.project(Point(p)) for p in pts])
    s[-1] = ls.length
    L = ls.length

    def val(v, end):
        if v == "ground":
            x, z = pts[0] if end == 0 else pts[-1]
            return 62 + ground(x, z)
        return float(v)

    slope = [lv for lv in levels if lv[0] == "slope"]
    if slope:
        _, g, fmid = slope[0]
        g2 = slope_end or g
        f0, f1 = val("ground", 0), val("ground", 1)
        return np.maximum(np.maximum(fmid, f0 - g * s), np.maximum(fmid, f1 - g2 * (L - s))).tolist()
    ks, vs = [], []
    for pos, v in levels:
        if pos == "start":
            ks.append(0.0), vs.append(val(v, 0))
        elif pos == "end":
            ks.append(L), vs.append(val(v, 1))
        else:
            ks.append(float(pos)), vs.append(float(v))
    return np.interp(s, ks, vs).tolist()


def clip_box(pts):
    x0, z0, x1, z1 = BOX
    return all(x0 <= x < x1 and z0 <= z < z1 for x, z, *_ in pts)


# ------------------------------------------------------------------ build the data
def main():
    W = osm_ways()
    objs = []

    # ---- stations: platform polygons and levels
    tracks = {wid: LineString(W[("way", wid)]["pts"]) for wid in MAIN}
    spurs = [k[1] for k, v in W.items() if k[0] == "way" and v["tags"].get("railway") == "subway"
             and k[1] not in MAIN and any(0 <= x < 4600 and -1500 <= z < 2300 for x, z in v["pts"])]
    all_tracks = unary_union([LineString(W[("way", w)]["pts"]) for w in MAIN + spurs])
    st_info = {}
    for name, sd in STATIONS.items():
        geoms = [W[("way", i)]["pts"] for i in sd["ids"]]
        if sd["mode"] == "poly":
            plat = unary_union([Polygon(g) for g in geoms])
        elif sd["mode"] == "hull":
            plat = unary_union([Polygon(g) for g in geoms]).convex_hull
        else:
            a, b = geoms
            if math.dist(a[0], b[0]) > math.dist(a[0], b[-1]):
                b = b[::-1]
            plat = Polygon(a + b[::-1]).buffer(0)
        between = plat
        if sd["mode"] == "split":
            # two platform halls, one along each track, joined by a concourse where the escalators land
            plat = unary_union([LineString(g).buffer(SPLIT_W, cap_style=2).intersection(between) for g in geoms])
        hp = sd.get("h")
        if hp is None:
            c = plat.centroid
            hp = ground(c.x, c.y) - sd["depth"]
        yp = int(round(62 + hp))
        F = yp - 2
        # platform: the polygon minus the track clearance; cavern: platform grown to hold the tracks
        near = all_tracks.intersection(plat.buffer(25))
        platform = plat.difference(near.buffer(PLATFORM_CLEAR, cap_style=2))
        # axis of the platform (long side of its rotated rectangle)
        rr = list(plat.minimum_rotated_rectangle.exterior.coords)
        e1 = np.subtract(rr[1], rr[0])
        e2 = np.subtract(rr[2], rr[1])
        ax = e1 if np.hypot(*e1) > np.hypot(*e2) else e2
        L = float(np.hypot(*ax))
        ax = ax / L
        cen = plat.centroid
        st_info[name] = dict(F=F, yp=yp, hp=hp, plat=plat, platform=platform, axis=ax, centre=(cen.x, cen.y), L=L,
                             between=between, mode=sd["mode"], near=near)
        print(f"station {name:20s} platform top y {yp} (N2000 {hp:+.1f}) bed F {F} length {L:.0f} m "
              f"platform area {platform.area:.0f} m2 centre {cen.x:.0f},{cen.y:.0f}")

    # ---- metro line levels: station ends and control points, interpolated by chainage
    ctrl = []
    for name, si in st_info.items():
        c, ax, L = np.array(si["centre"]), si["axis"], si["L"]
        for t in (-L / 2 + 2, 0, L / 2 - 2):
            p = c + ax * t
            ctrl.append((p[0], p[1], si["F"]))
    for x, z, h, _ in CONTROLS:
        ctrl.append((x, z, 61 + h))

    def main_profile(pts):
        ls = LineString(pts)
        ks = []
        for x, z, F in ctrl:
            if ls.distance(Point(x, z)) < 60:
                ks.append((ls.project(Point(x, z)), F))
        ks.sort()
        s = [ls.project(Point(p)) for p in pts]
        if not ks:
            return None
        return np.interp(s, [k for k, _ in ks], [f for _, f in ks]).tolist()

    track_objs = []
    for wid in MAIN:
        pts, _ = resample(W[("way", wid)]["pts"], 4.0)
        F = main_profile(pts)
        track_objs.append((wid, pts, F))
    main_pts = np.array([(x, z) for _, pts, F in track_objs for x, z in pts])
    main_F = np.array([f for _, pts, F in track_objs for f in F])
    for wid in spurs:
        pts, _ = resample(W[("way", wid)]["pts"], 4.0)
        F = [float(main_F[np.argmin(np.hypot(*(main_pts - p).T))]) for p in pts]
        track_objs.append((wid, pts, F))
    for wid, pts, F in track_objs:
        t = W[("way", wid)]["tags"]
        line = [[round(x, 2), round(z, 2), round(f, 2)] for (x, z), f in zip(pts, F)]
        if not any(BOX[0] <= x < BOX[2] and BOX[1] <= z < BOX[3] for x, z, _ in line):
            continue
        objs.append(dict(id=f"metro_{wid}", kind="track", name=t.get("name", "metro") + (f" ({t['service']})" if t.get("service") else ""),
                         osm=wid, line=line, r=TRACK_R, h=TRACK_H, portal=[False, False], lining="andesite"))
    print("metro tracks:", len(track_objs), "ways; F range", round(min(main_F), 1), round(max(main_F), 1))

    # ---- entrance shafts: street stairs -> ticket hall -> escalator shaft onto the platform
    for sname, nid, label in ENTRANCES:
        si = st_info[sname]
        ex, ez = W[("node", nid)]["pts"][0]
        c, ax, L = np.array(si["centre"]), si["axis"], si["L"]
        t = float(np.dot(np.array([ex, ez]) - c, ax))
        tA = float(np.clip(t, -L / 2 + 4, L / 2 - 4))
        side = 1 if t >= 0 else -1
        A = c + ax * tA
        # move A onto the platform middle (the polygon point nearest to the axis point)
        pl = si["platform"]
        if si["mode"] != "split" and not pl.contains(Point(*A)):
            from shapely.ops import nearest_points
            A = np.array(nearest_points(pl.buffer(-1.5), Point(*A))[0].coords[0])
        F0 = ytop(ex, ez)
        Fh = F0 - HALL_DEPTH
        dEA = math.dist((ex, ez), A)
        fA = max(Fh, F0 - STAIR_SLOPE * dEA)
        run = (fA - si["yp"]) / ESC_SLOPE + 3
        P = A - ax * side * run
        tP = float(np.dot(P - c, ax))
        if abs(tP) > L / 2 - 2:
            print(f"  WARNING {label}: escalator run {run:.0f} m leaves the platform")
        si.setdefault("landings", []).append((np.array(A), np.array(P)))
        pts = [(ex, ez), tuple(A), tuple(P)]
        rs, Ls = resample(pts, 1.0)
        ls = LineString(pts)
        sA = ls.project(Point(*A))
        F = []
        for x, z in rs:
            s = ls.project(Point(x, z))
            if s <= sA:
                F.append(max(Fh, F0 - STAIR_SLOPE * s))
            else:
                F.append(max(si["yp"], fA - ESC_SLOPE * (s - sA)))
        line = [[round(x, 2), round(z, 2), round(f, 2)] for (x, z), f in zip(rs, F)]
        objs.append(dict(id=f"entrance_{nid}", kind="shaft", name=f"{label}", osm_node=nid, line=line, r=2.0, h=4,
                         portal=[True, False], lining="polished_andesite", station=sname))
        print(f"entrance {label}: street y {F0}, hall {Fh}, {dEA:.0f} m to the escalator top, escalator {run:.0f} m, "
              f"platform y {si['yp']}")

    # ---- station objects (split stations get their concourse where the escalators land)
    for name, si in st_info.items():
        plat, platform = si["plat"], si["platform"]
        for A, P in si.get("landings", []) if si["mode"] == "split" else []:
            c, ax = np.array(si["centre"]), si["axis"]
            t0, t1 = sorted((float(np.dot(A - c, ax)), float(np.dot(P - c, ax))))
            nrm = np.array([-ax[1], ax[0]])
            q = [c + ax * t + nrm * v for t, v in ((t0 - 4, -60), (t1 + 4, -60), (t1 + 4, 60), (t0 - 4, 60))]
            conc = Polygon(q).intersection(si["between"])
            plat = unary_union([plat, conc])
            platform = unary_union([platform, conc.difference(si["near"].buffer(PLATFORM_CLEAR, cap_style=2))])
        c, ax, nrm = np.array(si["centre"]), si["axis"], np.array([-si["axis"][1], si["axis"][0]])
        t = [float(np.dot(np.array(q) - c, ax)) for q in plat.exterior.coords] if plat.geom_type == "Polygon" else \
            [float(np.dot(np.array(q) - c, ax)) for g in plat.geoms for q in g.exterior.coords]
        band = Polygon([c + ax * a + nrm * b for a, b in ((min(t) - 2, -40), (max(t) + 2, -40), (max(t) + 2, 40), (min(t) - 2, 40))])
        near_b = si["near"].intersection(band)
        si["near"] = near_b
        cavern = unary_union([plat.buffer(1.0, join_style=2), near_b.buffer(3.5, cap_style=2)]).buffer(1.5).buffer(-1.5)
        cavern = cavern if cavern.geom_type == "Polygon" else max(cavern.geoms, key=lambda g: g.area)
        # everything in the cavern away from the tracks stands at platform height (escape ledges outside the tracks)
        platform = cavern.difference(si["near"].buffer(PLATFORM_CLEAR, cap_style=2)).buffer(-0.3).buffer(0.3)
        objs.insert(0, dict(id=f"station_{name}", kind="station", name=f"{name} metro station", F=si["F"], h=STATION_H,
                            cavern=[list(map(list, np.round(cavern.exterior.coords, 2)))],
                            platform=[list(map(list, np.round(g.exterior.coords, 2)))
                                      for g in getattr(platform, "geoms", [platform]) if g.area > 4],
                            platform_y=si["yp"], platform_h=round(si["hp"], 1), length=round(si["L"], 1)))
        print(f"station {name}: cavern {cavern.area:.0f} m2, platform {platform.area:.0f} m2")

    # ---- service, road, utility and walking tunnels
    term_nodes = [v["pts"][0] for k, v in W.items() if k[0] == "node" and str(v["tags"].get("name", "")).startswith(TERMINAL_STOPS)
                  and v["tags"].get("level") == "-1" and v["tags"].get("highway") == "bus_stop"]
    tn = np.array(term_nodes)
    term_ground = np.median([ground(x, z) for x, z in term_nodes])
    term_F = int(round(62 + term_ground - TERMINAL_DEPTH))
    for rd in ROADS:
        pts0 = chain(rd["ways"], W)
        pts, L = resample(pts0, 2.0)
        lv = [tuple(l) if l[0] == "slope" else (l[0], term_F if l[1] == "TERMINAL" else l[1]) for l in rd["levels"]]
        F = profile(pts, lv, rd.get("slope_end"))
        line = [[round(x, 2), round(z, 2), round(f, 2)] for (x, z), f in zip(pts, F)]
        line = [p for p in line if BOX[0] <= p[0] < BOX[2] and BOX[1] <= p[1] < BOX[3]]
        objs.append(dict(id="road_" + "_".join(str(w if not isinstance(w, tuple) else w[0]) for w in rd["ways"]),
                         kind=rd["kind"], name=rd["name"], osm=[w if not isinstance(w, tuple) else w[0] for w in rd["ways"]],
                         line=line, r=rd["r"], h=rd["h"], portal=list(rd["portal"]), lining=rd["lining"]))
        print(f"{rd['name']}: {L:.0f} m, F {min(F):.1f}..{max(F):.1f}")

    # ---- Kamppi bus terminal hall (rectangle around the stop nodes, PCA axis)
    m = tn.mean(axis=0)
    u, sv, vt = np.linalg.svd(tn - m)
    a1, a2 = vt[0], vt[1]
    p1, p2 = (tn - m) @ a1, (tn - m) @ a2
    lo1, hi1, lo2, hi2 = p1.min() - 6, p1.max() + 6, p2.min() - 6, p2.max() + 6
    rect = [list(np.round(m + a1 * s + a2 * t, 2)) for s, t in ((lo1, lo2), (hi1, lo2), (hi1, hi2), (lo1, hi2), (lo1, lo2))]
    objs.append(dict(id="kamppi_terminal", kind="hall", name="Kamppi long-distance bus terminal (level -1)", F=term_F, h=5,
                     poly=[rect], stops=[list(map(float, p)) for p in tn], lining="light_gray_concrete"))
    print(f"terminal: {len(tn)} stops, {hi1 - lo1:.0f} x {hi2 - lo2:.0f} m, floor y {term_F} (ground {term_ground:.1f})")

    # ---- parking cavern (two levels along the OSM aisles)
    up = LineString(chain(PARKING["upper"], W))
    lo = LineString(chain(PARKING["lower"], W))
    foot = unary_union([up.buffer(PARKING["r"], cap_style=2), lo.buffer(PARKING["r"], cap_style=2)]).buffer(0)
    objs.append(dict(id="parking_kehu", kind="parking", name=PARKING["name"], F=PARK_LOW, F_up=PARK_UP, h=3,
                     poly=[list(map(list, np.round(foot.exterior.coords, 2)))],
                     aisles=[[list(map(float, p)) for p in up.coords], [list(map(float, p)) for p in lo.coords]],
                     lining="light_gray_concrete"))
    print(f"parking: {foot.area:.0f} m2 per level, floors y {PARK_LOW} and {PARK_UP}")

    json.dump(dict(note="generated by make_data.py from OpenStreetMap (ODbL) and the depths in research.md",
                   objects=objs), open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("wrote", OUT, len(objs), "objects")


if __name__ == "__main__":
    main()
