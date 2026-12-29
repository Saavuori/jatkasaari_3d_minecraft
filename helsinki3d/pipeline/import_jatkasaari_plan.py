"""areas/jatkasaari_planned/: Jätkäsaari as planned, from the Minecraft project's plan table (../features).

    python pipeline/import_jatkasaari_plan.py

Reuses what that project worked out from the zoning plans and the sales brochures:
- features/future_jatkasaari: PLOTS (storeys, towers, building type per plan unit), KESKUS, PARKS, and its rules for
  perimeter blocks, facade sections and stepping storeys down to the permitted floor area. The rules worked on 1 m
  cells there; here they are the same rules on exact polygons.
- features/hitas_*: the massing of the three Hitas blocks, read from their brochures.
- features/melkinlaituri_school/building.toml: the school's masses.

A plot is left out as soon as the city's register has a finished building on it; that building then comes from the
new_buildings area. So: run this again after a plan changes or a block is finished, and review the diff.
"""
import importlib
import math
import sys
import tomllib

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, shape

import common as c

REPO = c.ROOT.parent
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "features" / "future_jatkasaari"),
                *(str(REPO / "features" / f) for f in ("hitas_aruba", "hitas_atolli", "hitas_ahdinlaituri"))]
import future_jatkasaari as fj  # noqa: E402

WX, WZ = 25494400, 6672500                       # the Minecraft world's origin: x = E - WX, z = WZ - N
OUT = c.AREAS / "jatkasaari_planned"
FACADES = dict(dark=["brick_red", "brick_dark", "brick_red", "brick_light"],
               mixed=["brick_light", "plaster", "brick_red", "plaster", "brick_dark", "concrete"],
               light=["plaster", "brick_light"], office=["glass", "metal", "concrete"], arena=["metal"], pavilion=["wood"])
BLOCKS = dict(calcite="brick_light", white_concrete="plaster", polished_deepslate="brick_dark",
              deepslate_bricks="brick_dark", spruce_planks="wood")


def to_world(g):
    return shapely.transform(g, lambda q: np.column_stack((q[:, 0] - WX, WZ - q[:, 1])))


def from_world(g):
    return shapely.transform(g, lambda q: np.column_stack((q[:, 0] + WX, WZ - q[:, 1])))


def polys(g, least=12.0):
    return [p for p in shapely.get_parts(shapely.make_valid(g)) if p.geom_type == "Polygon" and p.area >= least]


def sections(g, zone):
    """The zone split into facade sections of about 17 m: nearest seed on the plot outline (as _sections does)."""
    seeds = fj._segment_seeds(g, None)
    cells = shapely.voronoi_polygons(shapely.MultiPoint(seeds), extend_to=g.buffer(60))
    out = [None] * len(seeds)
    for cell in shapely.get_parts(cells):
        i = int(np.argmin([cell.distance(Point(s)) + cell.centroid.distance(Point(s)) * 1e-6 for s in seeds]))
        out[i] = zone.intersection(cell)
    return [q if q is not None else Polygon() for q in out]


def fit_storeys(pid, spec, parts, fixed_area, right):
    """Storeys per section: the plan's maximum, stepped down until the gross area fits (see _fit_storeys)."""
    S, n = spec.get("S"), [p.area for p in parts]
    out = [S or 0] * len(parts)
    if not S or not right or spec["kind"] == "pav":
        return out
    target = right * fj.GROSS
    least = spec.get("S_min", 2 if spec["kind"] == "A" else max(3, S - 3))
    order = sorted(range(len(parts)), key=lambda i: fj._hs(pid, i, "fit"))
    area = lambda: fixed_area + sum(a * s for a, s in zip(n, out))              # noqa: E731
    changed = True
    while area() > target and changed:
        changed = False
        for i in order:
            if area() <= target:
                break
            if out[i] > least and n[i]:
                out[i] -= 1
                changed = True
    removed = 0
    for i in order:                                                             # open the block if still too big
        if area() <= target * 1.08 or removed >= 0.4 * len(parts):
            break
        if n[i] and out[i - 1] and out[(i + 1) % len(parts)] and not spec.get("parts"):
            out[i], removed = 0, removed + 1
    return out


def plot_buildings(key, spec, unit, all_plots, dem):
    """[(polygon in world metres, properties)] of one plot."""
    pid, g, kind = f"{key[0]}:{key[1]}", to_world(unit["geom"]), spec["kind"]
    u = fj._angle(g)
    if kind == "pav":
        a = spec.get("area", 200)
        q = g.representative_point()
        zone = fj._box(q.x, q.y, math.sqrt(a * 1.6) / 2, math.sqrt(a / 1.6) / 2, u).intersection(g.buffer(-1))
    elif kind in ("arena", "K"):
        inner, core = g.buffer(-1.5, join_style=2), g.buffer(-(1.5 + spec.get("depth", 18)), join_style=2)
        zone = inner if kind == "arena" or core.area < 150 else inner.difference(core)
    else:
        front = g.boundary.difference(all_plots.difference(g.buffer(.01)).buffer(.8))
        front = g.boundary if front.is_empty else front
        zone = g.intersection(front.buffer(spec.get("depth", 11 if kind == "A" else 13), cap_style=2, join_style=2))
        for hole in polys(g.difference(zone), 0):                               # slivers of yard become building
            if hole.buffer(-3).is_empty:
                zone = zone.union(hole)
    ground = round(min(max(dem.ground(unit["geom"]), 2.8), 7.0), 1)
    fh = 4.0 if kind in ("K", "arena") else 3.1
    style = FACADES[spec.get("style", "mixed")]
    base = dict(ground=ground, floor_height=fh, use="other" if kind in ("K", "arena", "pav") else "home",
                kind=spec["name"], planned=spec.get("status", "zoned"), plan=key[0])
    out, towers, fixed = [], Polygon(), 0
    for i, (_, x, z, ha, hb, S, H) in enumerate(spec.get("parts", [])):
        t = fj._box(x, z, ha, hb, u).intersection(g).difference(towers)
        floors = S or max(1, round((H - ground) / fh))
        towers, fixed = towers.union(t), fixed + t.area * floors
        for p in polys(t):
            out.append((p, dict(base, id=f"{pid}:t{i}", floors=floors, height=round(H - ground, 1) if H else None,
                                facade=style[fj._hs(pid, "t", i) % len(style)])))
    zone = zone.difference(towers.buffer(.05))
    if spec.get("H"):
        for i, p in enumerate(polys(zone)):
            out.append((p, dict(base, id=f"{pid}:{i}", floors=max(1, round((spec["H"] - ground) / fh)),
                                height=round(spec["H"] - ground, 1), facade=style[fj._hs(pid, i) % len(style)])))
        return out, ground
    parts = [zone] if kind in ("pav", "K", "arena") else sections(g, zone)
    last = None
    for i, (part, S) in enumerate(zip(parts, fit_storeys(pid, spec, parts, fixed, unit["area_right"]))):
        k = fj._hs(pid, i, "o") % len(style)
        k = (k + 1) % len(style) if style[k] == last else k
        last = style[k]
        for j, p in enumerate(polys(part, 25)) if S else ():
            out.append((p, dict(base, id=f"{pid}:{i}.{j}", floors=S, facade=style[k])))
    return out, ground


def hand_made():
    """The Hitas blocks and the school: [(name, [(polygon in EPSG:3879, properties)], plot polygon)]."""
    import landmark_hitas_common as H
    out = []
    jobs = []
    for m in fj.HITAS_MODULES:
        S = importlib.import_module(m)
        jobs.append((S.NAME, S._O, S._U, S._V, S.GB, S.MASSES, S.SITE.get("clear", []), "home"))
    d = tomllib.loads((REPO / "features/melkinlaituri_school/building.toml").read_text(encoding="utf-8"))
    o, u, v = H.frame(d["frame"]["origin"], d["frame"]["toward"], d["frame"]["flip"])
    jobs.append((d["name"], o, u, v, d["gb"], d["masses"], d["site"]["clear"], "other"))
    for name, o, u, v, gb, masses, clear, use in jobs:
        en = lambda ring: Polygon([(o + a * u + b * v) for a, b in ring])        # noqa: E731,B023
        blds, used = [], Polygon()
        for m in sorted(masses, key=lambda m: -m["n"]):                          # tallest first where masses overlap
            hs = m.get("hs") or [m.get("s0", 4)] + [3.1] * (m["n"] - 1)
            for j, p in enumerate(polys(en(m["poly"]).difference(used.buffer(.02)))):
                blds.append((p, dict(id=f"{name}:{m['name']}.{j}", kind=name, ground=round(m.get("gb", gb) - 62 + .8, 1),
                                     floors=m["n"], floor_height=round(sum(hs) / m["n"], 2), use=use, planned="under construction",
                                     facade=BLOCKS.get(m["mat"], "plaster"), roof="green" if "moss" in m.get("roof", "") else None)))
            used = used.union(en(m["poly"]))
        out.append((name, blds, shapely.union_all([used.buffer(3), *[en(r) for r in clear]])))
    return out


def main():
    print("plan units ...", flush=True)
    keys = {k for k in (*fj.PLOTS, *fj.PARKS)}
    plans = sorted({k[0] for k in keys} | fj.STREET_PLANS)
    units = [dict(key=(f["properties"]["kaavatunnus"], f["properties"]["kaavayksikkotunnus"][5:]),
                  use=f["properties"]["kayttotarkoitusluokka_koodi"], area_right=f["properties"].get("rakennusoikeus"),
                  geom=shapely.make_valid(shape(f["geometry"])).buffer(0))
             for f in c.wfs("Kaavayksikot", "kaavatunnus IN (" + ",".join(f"'{p}'" for p in plans) + ")")
             if f["properties"]["sijaintialue"] == "020"]
    byk = {u["key"]: u for u in units}
    zone = shapely.union_all([u["geom"] for u in units]).buffer(30)
    w, s, e, n = zone.bounds
    reg = [(shapely.make_valid(shape(f["geometry"])), f["properties"]) for f in
           c.wfs("Rakennukset_alue_rekisteritiedot", f"BBOX(geom,{w},{s},{e},{n},'EPSG:3879')")]
    done = shapely.union_all([g for g, p in reg if p["c_valmpvm"] and (p["i_kerrosala"] or 0) > 50])
    print(f"{len(units)} plan units, {len(reg)} register buildings", flush=True)
    dem = c.Dem()
    plots_w = shapely.union_all([to_world(u["geom"]) for u in units if u["use"] not in ("L", "V", "W")])

    blds, yards, streets, grass, report = [], [], [], [], []
    hands = hand_made()
    taken = shapely.union_all([z for _, _, z in hands])
    for name, b, z in hands:
        if done.intersection(z).area > 0.15 * z.area:
            report.append(f"{name}: finished, left to new_buildings")
            continue
        blds += b
        yards.append(z)
    for key, spec in fj.PLOTS.items():
        u = byk.get(key)
        if u is None:
            report.append(f"{spec['name']}: plan unit {key} is no longer in the plan register")
        elif done.intersection(u["geom"]).area > 0.10 * u["geom"].area:
            report.append(f"{spec['name']}: finished, left to new_buildings")
        elif u["geom"].intersection(taken).area > 0.2 * u["geom"].area:
            report.append(f"{spec['name']}: modelled from its own drawings")
        else:
            b, _ = plot_buildings(key, spec, u, plots_w, dem)
            blds += [(from_world(p), q) for p, q in b]
            yards.append(u["geom"])
    k = fj.KESKUS                                                               # the central block, not yet zoned
    g = Polygon(fj.KESKUS_PARCEL_W)
    if done.intersection(from_world(g)).area < 100:
        inner = g.buffer(-k["inset"], join_style=2)
        ground, uu = round(dem.ground(from_world(g)), 1), fj._angle(g)
        towers = Polygon()
        base = dict(kind=k["name"], ground=ground, planned=k["status"], facade="plaster")
        for i, (x, z, ha, hb, S) in enumerate(k["towers"]):
            t = fj._box(x, z, ha, hb, uu).intersection(inner)
            towers = towers.union(t)
            blds += [(from_world(p), dict(base, id=f"keskus:t{i}", floors=S, use="home")) for p in polys(t)]
        ring = inner.difference(inner.buffer(-k["depth"], join_style=2)).difference(towers.buffer(.05))
        blds += [(from_world(p), dict(base, id=f"keskus:{i}", floors=k["S"], use="home", facade="brick_light"))
                 for i, p in enumerate(polys(ring))]
        yards.append(from_world(g))
    # nothing may stand on a finished building, whatever the plan says
    keep = done.buffer(2.0)
    solid = []
    for p, q in blds:
        for i, r in enumerate(polys(p.difference(keep), 20)):
            solid.append((shapely.simplify(r, 0.1), dict(q, id=q["id"] + ("" if i == 0 else f"+{i}"))))
    foot = shapely.union_all([p for p, _ in solid])
    yard = shapely.union_all(yards)
    street = [u["geom"] for u in units if u["use"] in ("L", "LV") and u["key"][0] in fj.STREET_PLANS]
    street = shapely.union_all(street).intersection(yard.buffer(26)).difference(keep)
    park = {k: byk[k]["geom"] for k in fj.PARKS if k in byk}
    parks = shapely.union_all(list(park.values())).difference(keep)
    # the cut: everything new, without holes too small to matter
    cut = shapely.union_all([yard, street, parks]).difference(keep).buffer(1).buffer(-1)
    cut = [Polygon(p.exterior, [r for r in p.interiors if Polygon(r).area > 60]) for p in polys(cut, 150)]
    cutg = shapely.union_all(cut)

    # ground: streets with a carriageway, yards with paths and lawns, parks
    road = street.buffer(-3.2).buffer(-1).buffer(1)
    court = yard.difference(foot.buffer(.1)).intersection(cutg)
    lawn = court.buffer(-3.0).buffer(-1.2, join_style=1).buffer(1.2)
    surf = [("paving", cutg), ("asphalt", road.intersection(cutg)), ("grass", lawn)]
    for key, g in park.items():
        spec = fj.PARKS[key]
        g = g.intersection(cutg)
        if spec.get("beach"):
            surf.append(("sand", g))
            surf.append(("grass", g.difference(shapely.union_all([street, yard]).buffer(-400)).buffer(-14)))
            continue
        surf.append(("grass", g))
        q = g.minimum_rotated_rectangle if not g.is_empty else None
        if q is not None and q.geom_type == "Polygon":
            r = np.array(q.exterior.coords)
            for a, b in ((r[0], r[2]), (r[1], r[3]), ((r[0] + r[1]) / 2, (r[2] + r[3]) / 2)):
                surf.append(("gravel", LineString([a, b]).buffer(1.6).intersection(g)))
        if spec.get("play") and not g.is_empty:
            surf.append(("play", g.representative_point().buffer(9).intersection(g)))
    ground = [c.feature(p.simplify(.1), surface=k) for k, g in surf for p in polys(g, 8)]

    # trees: rows along the streets, groups in the yards and parks; places seeded by position
    trees = []

    def plant(points, area, clear, h0, h1):
        for x, y in points:
            q = Point(x, y)
            if area.contains(q) and foot.distance(q) > clear and all((x - t[0]) ** 2 + (y - t[1]) ** 2 > 16 for t in trees):
                trees.append((x, y, h0 + (h1 - h0) * fj._h01(round(x), round(y), 3)))

    edge = street.buffer(-2.2)
    for ln in (r for p in polys(edge, 50) for r in (p.exterior, *p.interiors)):
        plant([ln.interpolate(d).coords[0] for d in np.arange(6, ln.length, 11.0)], cutg, 3.5, 6, 9)
    for g, step in ((lawn, 9), (parks.intersection(cutg), 11)):
        if g.is_empty:
            continue
        w, s, e, n = g.bounds
        pts = [(x + 7 * (fj._h01(int(x), int(y), 1) - .5), y + 7 * (fj._h01(int(x), int(y), 2) - .5))
               for x in np.arange(w, e, step) for y in np.arange(s, n, step) if fj._h01(int(x), int(y), 5) < .55]
        plant(pts, g.buffer(-1), 4.5, 5, 10)
    z = dem.at([t[0] for t in trees], [t[1] for t in trees])
    trees, z = zip(*((t, g) for t, g in zip(trees, z) if not g <= 0.3))         # 0 is water in the terrain model

    src = "City of Helsinki zoning plans (WFS Kaavayksikot, CC BY 4.0) and builders' published drawings; see research.md"
    c.write_geojson(OUT / "buildings.geojson", [c.feature(p, **q) for p, q in sorted(solid, key=lambda v: v[1]["id"])], source=src)
    c.write_geojson(OUT / "ground.geojson", ground, source=src)
    c.write_geojson(OUT / "cut.geojson", [c.feature(p.simplify(.1)) for p in cut], source=src)
    c.write_geojson(OUT / "trees.geojson", [c.feature(Point(x, y), ground=round(float(np.nan_to_num(g, nan=3.0)), 1), height=round(h, 1))
                                            for (x, y, h), g in zip(trees, z)], source="generated; seeded by position")
    print("\n".join("  " + r for r in report))
    print(f"{len(solid)} building parts, {len(ground)} surfaces, {len(trees)} trees, cut {cutg.area / 1e4:.1f} ha")


if __name__ == "__main__":
    main()
