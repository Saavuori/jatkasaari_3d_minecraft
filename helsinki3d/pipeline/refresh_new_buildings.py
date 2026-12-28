"""areas/new_buildings/buildings.geojson: buildings that are finished in the register but missing from the mesh.

    python pipeline/refresh_new_buildings.py

1. Takes every building the city's register says was completed on or after [refresh] completed_after in area.toml.
2. Measures the reality mesh at each footprint. If the mesh already stands as high as the building should, the
   photographed building is better than a generated one, and it is left alone.
3. Writes the rest with storeys, facade material and ground height, for build_areas.py to model.

The data-refresh workflow runs this weekly and opens a pull request when the answer changes.
"""
import json
import math
import struct
import tomllib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from io import BytesIO

import numpy as np
import shapely
from pyproj import Transformer
from shapely.geometry import shape

import common as c

MESH = c.WORLD["base"]["mesh"]["url"].rsplit("/", 1)[0] + "/"
# building register code c_julkisivu -> facade (see pipeline/facades.py)
FACADE = {"1": "concrete", "2": "brick_red", "3": "metal", "4": "plaster", "5": "wood", "6": "glass", "7": "plaster"}


def mesh_get(path):
    f = c.CACHE / "mesh" / path
    if not f.exists():
        b = c.get(MESH + path, timeout=120).content
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    return f.read_bytes()


def tiles_for(points, gerr):
    """Mesh tiles (coarsest with geometric error <= gerr) under each lon/lat point: {path: {point index}}."""
    P = np.radians(points)
    out, todo = {}, [("2/tileset.json", np.arange(len(P)))]
    with ThreadPoolExecutor(12) as ex:
        while todo:                                             # nested tilesets, one level at a time
            level, todo = todo, []
            for (path, idx), raw in zip(level, ex.map(mesh_get, [t[0] for t in level])):
                folder = path.rsplit("/", 1)[0] + "/"
                stack = [(json.loads(raw)["root"], idx)]
                while stack:
                    n, i = stack.pop()
                    w, s, e, nn = n["boundingVolume"]["region"][:4]
                    i = i[(P[i, 0] >= w) & (P[i, 0] <= e) & (P[i, 1] >= s) & (P[i, 1] <= nn)]
                    if not len(i):
                        continue
                    uri = (n.get("content") or {}).get("uri")
                    if uri and uri.endswith(".json"):
                        todo.append((folder + uri, i))
                    elif uri and (n["geometricError"] <= gerr or not n.get("children")):
                        out.setdefault(folder + uri, set()).update(i.tolist())
                    else:
                        stack += [(k, i) for k in n.get("children", [])]
    return out


def decode(path):
    """Points on one b3dm tile as EPSG:3879 east, north and N2000 height; None if the tile is broken."""
    import trimesh
    to_grid = Transformer.from_pipeline(
        "+proj=pipeline +step +inv +proj=cart +ellps=GRS80 "
        "+step +proj=tmerc +lat_0=0 +lon_0=25 +k=1 +x_0=25500000 +y_0=0 +ellps=GRS80")
    try:
        b = mesh_get(path)
        ftj, ftb, btj, btb = struct.unpack("<4I", b[12:28])
        rtc = np.array(json.loads(b[28:28 + ftj]).get("RTC_CENTER", [0, 0, 0]), np.float64)
        scene = trimesh.load(BytesIO(b[28 + ftj + ftb + btj + btb:]), file_type="glb", process=False)
        out = []
        for name, g in scene.geometry.items():
            for node in scene.graph.geometry_nodes.get(name, []):
                V = trimesh.transform_points(g.vertices, scene.graph[node][0])
                V = np.column_stack([V[:, 0], -V[:, 2], V[:, 1]]) + rtc          # glTF y-up -> z-up, ECEF
                tri = V[np.asarray(g.faces)]
                out += [V, tri.mean(axis=1), (tri[:, 0] + tri[:, 1]) / 2]        # corners, centres, an edge middle
        return np.column_stack(to_grid.transform(*np.concatenate(out).T))
    except Exception as e:                                      # one broken tile must not stop the refresh
        print("  skipped", path, e, flush=True)
        return None


def mesh_height(polys):
    """The mesh's roof height inside each footprint (75th percentile, N2000), NaN where it has nothing."""
    pts = np.array([c.gk_to_ll(*p.representative_point().coords[0]) for p in polys])
    tiles = tiles_for(pts, 3.0)
    print(f"  {len(tiles)} mesh tiles under {len(polys)} footprints", flush=True)
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(mesh_get, tiles))
    print("  downloaded", flush=True)
    got = [[] for _ in polys]
    with ProcessPoolExecutor(4) as ex:
        for idx, V in zip(tiles.values(), ex.map(decode, tiles, chunksize=4)):
            for i in idx if V is not None else ():
                q = polys[i].buffer(-0.8)
                w, s, e, n = polys[i].bounds
                v = V[(V[:, 0] > w) & (V[:, 0] < e) & (V[:, 1] > s) & (V[:, 1] < n)]
                if len(v) and not q.is_empty:
                    got[i].append(v[shapely.contains_xy(q, v[:, 0], v[:, 1]), 2])
    out = []
    for g in got:
        z = np.concatenate(g) if g else np.zeros(0)
        out.append(float(np.percentile(z, 75)) if len(z) >= 3 else math.nan)
    return np.array(out)


def main():
    area = tomllib.loads((c.AREAS / "new_buildings" / "area.toml").read_text(encoding="utf-8"))
    r = area["refresh"]
    feats = c.wfs("Rakennukset_alue_rekisteritiedot", f"c_valmpvm >= '{r['completed_after']}T00:00:00Z'")
    dem = c.Dem()
    B = []
    for f in feats:
        p = f["properties"]
        g = shapely.make_valid(shape(f["geometry"]))
        floors = int(p["i_kerrlkm"] or 1)
        for g in (q for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area >= r["min_footprint_m2"]):
            home = p["tyyppi"] in ("Asuinrakennus", "Asuin- ja liikerakennus", "Palvelutalo", "Sauna")
            fh = 3.1 if home else 4.0
            B.append(dict(geom=shapely.simplify(g, 0.15), floors=floors, fh=fh, p=p, use="home" if home else "other",
                          ground=round(dem.ground(g), 1)))
    print(f"{len(feats)} register buildings completed after {r['completed_after']}, {len(B)} footprints", flush=True)
    top = mesh_height([b["geom"] for b in B])
    out, there = [], 0
    for b, z in zip(B, top):
        want = b["floors"] * b["fh"]
        have = z - b["ground"]
        if not math.isnan(have) and have >= r["mesh_ok_share"] * want:
            there += 1
            continue
        p = b["p"]
        addr = " ".join(str(v) for v in (p["katunimi_suomi"], p["osoitenumero"]) if v)
        out.append(c.feature(
            b["geom"], id=str(p["vtj_prt"] or p["id"]), name=addr or p["tyyppi"], kind=p["tyyppi"], use=b["use"],
            floors=b["floors"], floor_height=b["fh"], ground=b["ground"],
            facade=FACADE.get(p["c_julkisivu"], "plaster"),
            roof="gable" if b["floors"] <= 2 and b["geom"].area < 260 and b["use"] == "home" else "flat",
            completed=p["c_valmpvm"][:10]))
    out.sort(key=lambda f: (f["properties"]["id"], f["geometry"]["coordinates"][0][0]))
    c.write_geojson(c.AREAS / "new_buildings" / "buildings.geojson", out,
                    source="City of Helsinki building register, WFS Rakennukset_alue_rekisteritiedot (CC BY 4.0)")
    print(f"already in the mesh: {there}; modelled: {len(out)}")


if __name__ == "__main__":
    main()
