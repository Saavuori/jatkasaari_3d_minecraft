"""data/tracks.json, bridges.json and track_heights.json: where rail vehicles run and where the road is on a bridge.

    python pipeline/refresh_tracks.py

tracks    HSL's timetable data (GTFS, CC BY 4.0): the most used shape of every tram and metro route and direction.
          The live layer puts trams on their rails with it. Keys are HFP's "route:direction", e.g. "1009:2".
bridges   the city's street network (WFS Liikennevaylat, "Silta, ylikulku"): there a vehicle's height comes from the
          mesh, not from the ground below.
heights   the metro line above ground, measured from the mesh: viaducts, cuttings and under station roofs.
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


PORTAL_LON = 24.9705     # the metro comes out of its tunnel between Sörnäinen and Kalasatama
STEP = 8                 # metres between height samples


def flat(lon, lat):
    """The viewer's own metres (src/live/geo.ts), so distances along a track agree with it."""
    m = 111_412
    return (lon - 24.94) * m * np.cos(np.radians(60.19)) * 1.00251, (lat - 60.19) * m


def smooth_deck(z, step=STEP, slope=0.035):
    """Heights of a railway from raw samples from above: bridge it over roofs and gaps, then smooth."""
    n = len(z)
    s = np.arange(n) * step
    ok = ~np.isnan(z)
    if ok.sum() < 2:
        return np.zeros(n)
    z = np.interp(s, s[ok], z[ok])
    z = np.array([np.median(z[max(0, i - 2):i + 3]) for i in range(n)])            # single trees, signs, gaps
    env = np.array([(z + slope * np.abs(s - v)).min() for v in s])                # no railway climbs steeper than this
    roof = z > env + 1.5
    # what is under a roof keeps the slope between its two open ends
    z = np.interp(s, s[~roof], z[~roof])
    k = np.hanning(9)
    return np.convolve(np.pad(z, 4, "edge"), k / k.sum(), "valid")


def metro_heights():
    from mesh_probe import mesh_points
    T = json.loads((c.DATA / "tracks.json").read_text())
    w, _, e, _ = c.WORLD["bounds"]
    out, jobs = {}, []
    for key, a in T.items():
        if not key.startswith("31M"):
            continue
        q = np.cumsum(np.array(a).reshape(-1, 2), axis=0) / 1e6
        x, y = flat(q[:, 0], q[:, 1])
        s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        at = np.arange(0, s[-1], STEP)
        lon, lat = np.interp(at, s, q[:, 0]), np.interp(at, s, q[:, 1])
        ok = (lon > PORTAL_LON) & (lon < e)
        i0, i1 = np.flatnonzero(ok)[[0, -1]]
        g = np.column_stack(c.ll_to_gk(lon[i0:i1 + 1], lat[i0:i1 + 1]))
        jobs.append((key, int(i0) * STEP, [shapely.Point(p).buffer(1.6, 4) for p in g]))
    P = mesh_points([p for j in jobs for p in j[2]], 1.0)
    z = np.array([np.percentile(v[:, 2], 30) if len(v) else np.nan for v in P])
    n = 0
    for key, start, p in jobs:
        out[key] = dict(start=start, step=STEP, z=np.round(smooth_deck(z[n:n + len(p)]), 2).tolist())
        n += len(p)
    (c.DATA / "track_heights.json").write_text(json.dumps(out, separators=(",", ":")).replace("},", "},\n") + "\n")
    print(f"metro heights: {n} samples, {np.isnan(z).mean():.1%} empty")


if __name__ == "__main__":
    c.DATA.mkdir(exist_ok=True)
    tracks()
    bridges()
    metro_heights()
