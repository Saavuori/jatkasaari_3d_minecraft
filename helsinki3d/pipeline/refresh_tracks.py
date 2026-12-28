"""data/tracks.json and data/bridges.json: where rail vehicles run and where the road is on a bridge.

    python pipeline/refresh_tracks.py

tracks    HSL's timetable data (GTFS, CC BY 4.0): the most used shape of every tram and metro route and direction.
          The live layer puts trams on their rails with it. Keys are HFP's "route:direction", e.g. "1009:2".
bridges   the city's street network (WFS Liikennevaylat, "Silta, ylikulku"): there a vehicle's height comes from the
          mesh, not from the ground below.
"""
import collections
import csv
import io
import json
import zipfile

import numpy as np
import shapely
from shapely.geometry import LineString, shape

import common as c

RAIL = {"0", "1"}        # GTFS route_type: tram (light rail 15 is 900 below), metro


def tracks():
    f = c.CACHE / "hsl.zip"
    c.CACHE.mkdir(exist_ok=True)
    if not f.exists():
        f.write_bytes(c.get(c.UP["gtfs"], timeout=600).content)
    z = zipfile.ZipFile(f)
    rows = lambda n: csv.DictReader(io.TextIOWrapper(z.open(n), "utf-8-sig"))      # noqa: E731
    routes = {r["route_id"] for r in rows("routes.txt") if r["route_type"] in RAIL | {"900"}}
    use = collections.defaultdict(collections.Counter)
    for t in rows("trips.txt"):
        if t["route_id"] in routes:
            use[(t["route_id"], int(t["direction_id"]) + 1)][t["shape_id"]] += 1
    want = {s.most_common(1)[0][0] for s in use.values()}
    pts = collections.defaultdict(list)
    for p in rows("shapes.txt"):
        if p["shape_id"] in want:
            pts[p["shape_id"]].append((int(p["shape_pt_sequence"]), float(p["shape_pt_lon"]), float(p["shape_pt_lat"])))
    out = {}
    for (route, d), s in sorted(use.items()):
        xy = np.array([q[1:] for q in sorted(pts[s.most_common(1)[0][0]])])
        line = c.to_ll(c.to_gk(LineString(xy)).simplify(0.3))
        q = np.round(np.array(line.coords) * 1e6).astype(int)
        out[f"{route}:{d}"] = np.vstack([q[:1], np.diff(q, axis=0)]).ravel().tolist()     # delta coded, 1e-6 degrees
    (c.DATA / "tracks.json").write_text(json.dumps(out, separators=(",", ":")).replace("],", "],\n") + "\n")
    print("tracks:", len(out), "route directions")


def bridges():
    out = []
    for f in c.wfs("Liikennevaylat", "silta_alikulku='Silta, ylikulku'"):
        if not f["geometry"]:
            continue
        for g in shapely.get_parts(shape(f["geometry"])):
            q = np.round(np.array(c.to_ll(g.simplify(0.5)).coords)[:, :2], 6)
            out.append(q.tolist())
    out.sort()
    (c.DATA / "bridges.json").write_text(json.dumps(out, separators=(",", ":")).replace("]],", "]],\n") + "\n")
    print("bridges:", len(out))


if __name__ == "__main__":
    c.DATA.mkdir(exist_ok=True)
    tracks()
    bridges()
