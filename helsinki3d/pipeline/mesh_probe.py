"""Measures the city's reality mesh: which points of its surface lie inside given polygons.

Used by refresh_new_buildings.py (is this building in the mesh yet?), refresh_tracks.py (how high is the metro viaduct?)
and refresh_berths.py (which ships were photographed at the quays?). Tiles are kept in .cache/mesh.
"""
import json
import struct
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from io import BytesIO

import numpy as np
import shapely
from pyproj import Transformer

import common as c

MESH = c.WORLD["base"]["mesh"]["url"].rsplit("/", 1)[0] + "/"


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


def mesh_points(polys, gerr, inset=0.0):
    """For each polygon (EPSG:3879) an n x 3 array of mesh points inside it: east, north, N2000 height.

    gerr: geometric error of the tiles in metres. 3 is enough for "is there a building", 0.5 shows a kerb."""
    pts = np.array([c.gk_to_ll(*p.representative_point().coords[0]) for p in polys])
    tiles = tiles_for(pts, gerr)
    print(f"  {len(tiles)} mesh tiles under {len(polys)} outlines", flush=True)
    with ThreadPoolExecutor(12) as ex:
        list(ex.map(mesh_get, tiles))
    print("  downloaded", flush=True)
    got = [[] for _ in polys]
    with ProcessPoolExecutor(4) as ex:
        for idx, V in zip(tiles.values(), ex.map(decode, tiles, chunksize=4)):
            for i in idx if V is not None else ():
                q = polys[i].buffer(-inset) if inset else polys[i]
                w, s, e, n = polys[i].bounds
                v = V[(V[:, 0] > w) & (V[:, 0] < e) & (V[:, 1] > s) & (V[:, 1] < n)]
                if len(v) and not q.is_empty:
                    got[i].append(v[shapely.contains_xy(q, v[:, 0], v[:, 1])])
    return [np.concatenate(g) if g else np.zeros((0, 3)) for g in got]
