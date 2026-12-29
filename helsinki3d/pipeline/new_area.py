"""Starts a new area: makes areas/<id>/ with an area.toml to fill in and, where it can, the data too.

    python pipeline/new_area.py kalasatama_2027 --mesh https://kartta.hel.fi/3d/mesh/Kalasatama_2027/tileset.json
        the city re-scanned a place: shows that mesh there. The outline is worked out from its tiles.
    python pipeline/new_area.py pasila_tower --bbox 24.930,60.197,24.935,60.199 --since 2025-01-01
        copies the buildings of the city's register in that box, to be corrected by hand
    python pipeline/new_area.py kruunusillat --model
        a place for your own .glb model
    python pipeline/new_area.py kaivopuisto_plan
        an empty area with one example building

Then fill in area.toml, run  python pipeline/build_areas.py <id>  and look at it with  npm run dev. New areas are
drafts: they show only with ?drafts in the address until status is changed.
"""
import argparse
import datetime
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import shapely
from shapely.geometry import Point, box, shape

import common as c

VIEW = """
[view]                           # where "Show" takes the camera
lon = {lon}
lat = {lat}
height = {height}
heading = 0
pitch = -35
"""


def leaves(url):
    """(lon, lat, radius) of the finest tiles of a 3D Tiles set, nested sets included, not finer than 1 m of error."""
    out, todo = [], [(url, None)]
    from pyproj import Transformer
    geo = Transformer.from_crs(4978, 4979, always_xy=True)

    def note(v):
        if "region" in v:
            w, s, e, n = np.degrees(v["region"][:4])
            return (w + e) / 2, (s + n) / 2, math.hypot((e - w) * 55_500, (n - s) * 111_300) / 2
        if "sphere" in v:
            x, y, z, r = v["sphere"]
        else:
            b = v["box"]
            (x, y, z), r = b[:3], max(math.hypot(*b[i:i + 3]) for i in (3, 6, 9)) * 1.41
        lon, lat, _ = geo.transform(x, y, z)
        return lon, lat, r
    with ThreadPoolExecutor(8) as ex:
        while todo:
            batch, todo = todo, []
            for (base, _), r in zip(batch, ex.map(lambda t: c.get(t[0]).json(), batch)):
                stack = [r["root"]]
                while stack:
                    t = stack.pop()
                    uri = (t.get("content") or {}).get("uri") or (t.get("content") or {}).get("url") or ""
                    kids = [k for k in t.get("children", []) if k["geometricError"] >= 0.9 or k.get("children")]
                    if uri.split("?")[0].endswith(".json"):
                        todo.append((requests_join(base, uri), None))
                    elif kids and t["geometricError"] > 1.1:
                        stack += kids
                    else:
                        lon, lat, rad = note(t["boundingVolume"])
                        if rad > 2:
                            out.append((lon, lat, rad))
    return out


def requests_join(base, uri):
    from urllib.parse import urljoin
    return urljoin(base, uri)


def mesh_area(url):
    circles = [c.to_gk(Point(lon, lat)).buffer(r * 0.8, 12) for lon, lat, r in leaves(url)]
    g = shapely.union_all(circles).buffer(12).buffer(-20).simplify(1.5)
    parts = [shapely.Polygon(p.exterior) for p in shapely.get_parts(g) if p.area > 100]
    print(f"outline from {len(circles)} tiles: {sum(p.area for p in parts) / 1e4:.1f} ha. Trim cut.geojson (geojson.io) if a hole shows at its edge.")
    toml = f'\n[mesh]\nurl = "{url}"\nheight_offset = -17.7            # metres from ellipsoid to N2000 here; use 0 if the set is already in N2000\n' \
           '\n[cut]\nfrom = "file"\nfile = "cut.geojson"\n'
    return toml, {"cut.geojson": [c.feature(p) for p in parts]}, shapely.union_all(parts)


def register_area(bbox, since):
    from refresh_new_buildings import FACADE
    b = c.to_gk(box(*bbox))
    w, s, e, n = b.bounds
    cql = f"BBOX(geom,{w},{s},{e},{n},'EPSG:3879')"
    if since:
        cql += f" AND c_valmpvm >= '{since}T00:00:00Z'"
    dem, out = c.Dem(), []
    for f in c.wfs("Rakennukset_alue_rekisteritiedot", cql):
        p = f["properties"]
        for g in shapely.get_parts(shapely.make_valid(shape(f["geometry"]))):
            if g.geom_type != "Polygon" or g.area < 20:
                continue
            home = p["tyyppi"] in ("Asuinrakennus", "Asuin- ja liikerakennus")
            out.append(c.feature(shapely.simplify(g, .15), id=str(p["vtj_prt"] or p["id"]),
                                 name=" ".join(str(p[k]) for k in ("katunimi_suomi", "osoitenumero") if p[k]) or p["tyyppi"],
                                 use="home" if home else "other", floors=int(p["i_kerrlkm"] or 1), floor_height=3.1 if home else 4.0,
                                 ground=round(float(dem.ground(g)), 1), facade=FACADE.get(p["c_julkisivu"], "plaster"), roof="flat"))
    print(f"{len(out)} buildings from the register")
    if not out:
        sys.exit("nothing in that box; is it west,south,east,north in degrees?")
    toml = '\n[cut]\nfrom = "buildings"\nbuffer = 1.5\n\n[buildings]\nfile = "buildings.geojson"\n'
    return toml, {"buildings.geojson": out}, b


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("id", help="folder name: a-z, 0-9 and _")
    a.add_argument("--title")
    a.add_argument("--mesh", metavar="URL", help="tileset.json of a re-scanned area")
    a.add_argument("--bbox", help="west,south,east,north in degrees")
    a.add_argument("--since", help="with --bbox: only buildings completed on or after YYYY-MM-DD")
    a.add_argument("--model", action="store_true", help="for a .glb of your own")
    v = a.parse_args()
    if not re.fullmatch(r"[a-z0-9_]+", v.id):
        sys.exit("the id may only have a-z, 0-9 and _")
    out = c.AREAS / v.id
    if out.exists():
        sys.exit(f"{out} exists already")
    source, url = "City of Helsinki", "https://hri.fi/"
    centre = Point(24.9414, 60.1719)
    if v.mesh:
        toml, files, g = mesh_area(v.mesh)
        centre, source, url = c.to_ll(g.centroid), "City of Helsinki reality mesh", v.mesh
    elif v.bbox:
        toml, files, g = register_area([float(x) for x in v.bbox.split(",")], v.since)
        centre, source = c.to_ll(g.centroid), "City of Helsinki building register"
    elif v.model:
        toml, files = ('\n[[model]]\nfile = "model.glb"              # y up, metres, base at 0; put it in this folder\n'
                       f"lon = {centre.x}\nlat = {centre.y}\nground = 5.0                    # N2000 height of its base\nheading = 0\nscale = 1.0\n"
                       '\n[cut]\nfrom = "file"                   # draw round what it replaces, or use from = "none"\nfile = "cut.geojson"\n'), {
            "cut.geojson": [c.feature(c.to_gk(centre).buffer(20, 2))]}
    else:
        q = c.to_gk(centre)
        toml = '\n[cut]\nfrom = "buildings"\nbuffer = 1.5\n\n[buildings]\nfile = "buildings.geojson"\n'
        files = {"buildings.geojson": [c.feature(box(q.x, q.y, q.x + 30, q.y + 14), id="example", name="Example", use="home", floors=6,
                                                floor_height=3.1, ground=5.0, facade="brick_red", roof="flat")]}
    out.mkdir(parents=True)
    head = f'title = {json.dumps(v.title or v.id.replace("_", " ").capitalize(), ensure_ascii=False)}\n' \
           'status = "draft"                 # draft: only with ?drafts in the address; then "live" (built) or "planned"\n' \
           'order = 60                       # where two areas overlap the higher one wins\n' \
           f'source = "{source}"\nsource_url = "{url}"\nupdated = "{datetime.date.today()}"\n'
    view = VIEW.format(lon=round(centre.x, 5), lat=round(centre.y - 0.003, 5), height=250)
    (out / "area.toml").write_text(head + toml + view, encoding="utf-8")
    for name, feats in files.items():
        c.write_geojson(out / name, feats, source=source)
    print(f"made {out.relative_to(c.ROOT)}. Next: edit area.toml, then  python pipeline/build_areas.py {v.id}  and  npm run dev  (add ?drafts)")


if __name__ == "__main__":
    main()
