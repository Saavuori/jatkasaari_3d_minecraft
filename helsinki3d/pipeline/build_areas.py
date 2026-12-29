"""areas/*/ -> public/world/: models, ground pictures and one index the viewer reads. No network needed.

    python pipeline/build_areas.py              # every area
    python pipeline/build_areas.py --check      # validate only (fast), what CI runs first
    python pipeline/build_areas.py ID [ID ...]  # only these areas are rebuilt; the index is always complete

An area is a folder areas/<id>/ with an area.toml. docs/UPDATING.md explains every key.
"""
import datetime
import json
import math
import re
import shutil
import sys
import tomllib
import zlib

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import Polygon, shape

import common as c
import facades
import vehicles
from gltf import Mesh, write_glb

STATUS = ("live", "planned", "draft")
KEYS = {"title", "status", "order", "source", "source_url", "updated", "cut", "buildings", "ground", "trees", "mesh",
        "model", "view", "refresh", "note"}
SURFACES = set(facades.GROUND)
CHUNK = 1000.0           # metres: buildings of one area are written in squares of this size
BAY = 3.3                # window bay
TINTS = dict(plaster=[(1, .97, .9), (.96, .9, .78), (.93, .93, .92), (.95, .84, .72), (.84, .88, .88), (1, 1, 1)],
             concrete=[(1, 1, 1), (.9, .92, .95), (1, .96, .9)], wood=[(1, 1, 1), (.62, .55, .5), (1.0, .9, .8), (.75, .4, .33)],
             metal=[(1, 1, 1), (.65, .67, .7), (.8, .72, .6)])


class AreaError(Exception):
    pass


def rnd(*key):
    """0..1, the same on every machine and every run."""
    return zlib.crc32(repr(key).encode()) / 0xFFFFFFFF


# ------------------------------------------------------------------ reading and checking
def load(folder):
    f = folder / "area.toml"
    try:
        a = tomllib.loads(f.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise AreaError(f"{f}: {e}") from None
    a["id"], err = folder.name, []
    if not re.fullmatch(r"[a-z0-9_]+", a["id"]):
        err.append("the folder name may only have a-z, 0-9 and _")
    err += [f"unknown key '{k}'" for k in set(a) - KEYS - {"id"}]
    err += [f"'{k}' is missing" for k in ("title", "status", "source", "updated") if not a.get(k)]
    if a.get("status") not in STATUS:
        err.append(f"status must be one of {STATUS}")
    try:
        datetime.date.fromisoformat(str(a.get("updated")))
    except ValueError:
        err.append("'updated' must be a date like 2026-12-28")
    if not any(k in a for k in ("buildings", "ground", "mesh", "model", "cut")):
        err.append("nothing to show: add [buildings], [ground], [mesh], [[model]] or at least a [cut]")
    for part in ("buildings", "ground", "trees"):
        if part in a:
            a[f"_{part}"] = read_geojson(folder, a[part].get("file", f"{part}.geojson"), err)
    cut = a.get("cut", {})
    if cut.get("from", "none") not in ("buildings", "ground", "file", "none"):
        err.append("[cut] from must be buildings, ground, file or none")
    if cut.get("from") == "file":
        a["_cut"] = read_geojson(folder, cut.get("file", "cut.geojson"), err)
    if cut.get("from") in ("buildings", "ground") and f"_{cut['from']}" not in a:
        err.append(f"[cut] from = {cut['from']} needs [{cut['from']}]")
    for i, f in enumerate(a.get("_buildings", ())):
        p, tag = f["properties"], f"buildings feature {i + 1}"
        if f["_g"].geom_type != "Polygon":
            err.append(f"{tag}: must be a Polygon, is {f['_g'].geom_type}")
        if not isinstance(p.get("ground"), (int, float)):
            err.append(f"{tag}: 'ground' (metres N2000) is missing")
        if not (isinstance(p.get("floors"), int) and 1 <= p["floors"] <= 80):
            err.append(f"{tag}: 'floors' must be a whole number from 1 to 80")
        if p.get("facade", "plaster") not in facades.WALLS:
            err.append(f"{tag}: facade '{p['facade']}' is not one of {facades.WALLS}")
    for i, f in enumerate(a.get("_ground", ())):
        if f["properties"].get("surface") not in SURFACES:
            err.append(f"ground feature {i + 1}: surface must be one of {sorted(SURFACES)}")
    for m in a.get("model", []):
        if not (folder / m.get("file", "?")).is_file():
            err.append(f"model file {m.get('file')} not found")
        if not {"lon", "lat", "ground"} <= set(m):
            err.append(f"model {m.get('file')}: lon, lat and ground are needed")
    if "mesh" in a and not str(a["mesh"].get("url", "")).startswith("https://"):
        err.append("[mesh] url must be an https address of a tileset.json")
    if err:
        raise AreaError(f"areas/{a['id']}/area.toml:\n  - " + "\n  - ".join(sorted(err)))
    return a


def read_geojson(folder, name, err):
    f = folder / name
    if not f.is_file():
        err.append(f"{name} not found")
        return []
    W, S, E, N = c.WORLD["bounds"]
    out = []
    try:
        feats = json.loads(f.read_text(encoding="utf-8"))["features"]
    except (json.JSONDecodeError, KeyError) as e:
        err.append(f"{name}: not GeoJSON ({e})")
        return []
    for i, d in enumerate(feats):
        g = shape(d["geometry"])
        w, s, e, n = g.bounds
        if not (W <= w and e <= E and S <= s and n <= N):
            err.append(f"{name} feature {i + 1}: outside Helsinki; coordinates must be lon, lat (WGS84)")
            return []
        if not g.is_valid:
            err.append(f"{name} feature {i + 1}: {shapely.is_valid_reason(g)}")
        d["_g"] = c.to_gk(g)
        out.append(d)
    return out


def cut_polygon(a):
    """What this area removes from the base mesh, EPSG:3879."""
    how = a.get("cut", {})
    kind, buf = how.get("from", "none"), float(how.get("buffer", 0))
    if kind == "none":
        return None
    src = a["_cut"] if kind == "file" else a[f"_{kind}"]
    g = shapely.union_all([f["_g"].buffer(buf, join_style="mitre", mitre_limit=2) for f in src])
    return g.buffer(0.5, join_style="mitre").buffer(-0.5, join_style="mitre")


# ------------------------------------------------------------------ buildings
class Builder:
    def __init__(self, feats):
        self.B = []
        for f in feats:
            p = f["properties"]
            fh = float(p.get("floor_height", 3.1))
            self.B.append(dict(p=p, g=shapely.geometry.polygon.orient(shapely.simplify(f["_g"], 0.05)), fh=fh,
                               z=float(p["ground"]), top=float(p["ground"]) + float(p.get("height") or p["floors"] * fh + 0.4)))
        self.tree = shapely.STRtree([b["g"] for b in self.B])

    def beside(self, b, x, y):
        """Top of the tallest other building at a point (a neighbour hides that much of the wall)."""
        q = shapely.Point(x, y)
        return max((self.B[i]["top"] for i in self.tree.query(q, "within") if self.B[i] is not b), default=-1e9)

    def build(self, m, b, to_enu):
        p, g, z0, top, fh = b["p"], b["g"], b["z"], b["top"], b["fh"]
        key, wall = str(p.get("id", g.centroid.wkt)), p.get("facade", "plaster")
        tints = TINTS.get(wall, [(1, 1, 1), (.93, .93, .93), (1, .95, .9)])
        tint = p.get("tint") or tints[int(rnd(key, "t") * len(tints)) % len(tints)]
        home = p.get("use", "home") == "home"
        n = p["floors"]
        gable = p.get("roof") == "gable" and not g.interiors
        shop = n >= 5 or (not home and n >= 3)

        def P(x, y, z):
            q = to_enu(x, y)
            return (q[0], q[1], q[2] + z)
        if gable:
            rect = shapely.oriented_envelope(g)
            gable = rect.area > 0 and g.area / rect.area > 0.86
        for ring in [g.exterior, *g.interiors]:
            pts = np.array(ring.coords)
            for i in range(len(pts) - 1):
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]
                L = math.hypot(x1 - x0, y1 - y0)
                if L < 0.05:
                    continue
                ux, uy = (x1 - x0) / L, (y1 - y0) / L
                ox, oy = uy, -ux                                            # outwards
                xm, ym = (x0 + x1) / 2 + ox * 0.4, (y0 + y1) / 2 + oy * 0.4
                lo = max(z0 - 1.5, min(self.beside(b, xm, ym), top))
                if lo >= top - 0.05:
                    continue
                bays = max(1, round(L / BAY)) if L > 1.7 else 0
                s = int(rnd(key, i) * 4)
                u0, u1 = (s / 4, s / 4 + bays / 4) if bays else (0.005, 0.03)
                sh = min(z0 + fh * 1.05, top) if shop and lo < z0 + 1 else lo
                vs = int(rnd(key, i, "v") * 4) / 4

                def strip(mat, za, zb, v0, t):
                    m.quad(mat, P(x0, y0, za), P(x1, y1, za), P(x1, y1, zb), P(x0, y0, zb),
                           (u0, v0, u1, v0 + (zb - za) / fh / 4), t)
                if lo < z0:                                                 # plinth, goes under sloping ground
                    m.quad("trim", P(x0, y0, lo), P(x1, y1, lo), P(x1, y1, z0), P(x0, y0, z0), (0, 0, 1, 1), (.5, .5, .5))
                    lo = z0
                    sh = max(sh, z0)
                if sh > lo:
                    strip("shop", lo, sh, 0, (1, 1, 1))
                strip(wall, sh, top, vs + (0 if shop else (sh - z0) / fh / 4), tint)
                if not gable:                                               # parapet
                    w = 0.3
                    a, d = (x0, y0), (x1, y1)
                    ai, di = (x0 - ox * w, y0 - oy * w), (x1 - ox * w, y1 - oy * w)
                    tp = top + 0.45
                    m.quad("trim", P(*a, top), P(*d, top), P(*d, tp), P(*a, tp), (0, 0, 1, 1), (.62, .62, .63))
                    m.quad("trim", P(*a, tp), P(*d, tp), P(*di, tp), P(*ai, tp), (0, 0, 1, 1), (.62, .62, .63))
                    m.quad("trim", P(*di, top), P(*ai, top), P(*ai, tp), P(*di, tp), (0, 0, 1, 1), (.5, .5, .5))
                if home and n >= 3 and bays >= 3 and not p.get("no_balconies"):
                    self._balconies(m, b, P, key, i, (x0, y0), (ux, uy), (ox, oy), L, bays, tint)
        if gable:
            self._gable(m, b, P, rect, wall, tint, key)
        else:
            self._flat(m, b, P, key)

    def _balconies(self, m, b, P, key, i, a, u, o, L, bays, tint):
        step = 2 + int(rnd(key, i, "bs") * 3)
        start = int(rnd(key, i, "b0") * step)
        d, w = 1.5, min(L / bays * 0.92, 3.6)
        e = np.array(P(a[0] + u[0], a[1] + u[1], 0)) - np.array(P(*a, 0))
        for k in range(start, bays, step):
            t = (k + 0.5) * L / bays
            cx, cy = a[0] + u[0] * t + o[0] * d / 2, a[1] + u[1] * t + o[1] * d / 2
            if self.beside(b, cx + o[0] * d, cy + o[1] * d) > b["z"] + b["fh"]:
                continue
            for s in range(1, b["p"]["floors"]):
                z = b["z"] + s * b["fh"]
                q = P(cx, cy, z - 0.18)
                uu, oo = (e[0], e[1]), (e[1], -e[0])
                m.box("trim", q, uu, oo, (w / 2, d / 2), 0.2, (.86, .86, .85))
                front = (q[0] + oo[0] * (d / 2 - 0.04), q[1] + oo[1] * (d / 2 - 0.04), z)
                m.box("rail", front, uu, oo, (w / 2, 0.02), 1.1, bottom=False)
                for side in (-1, 1):
                    m.box("rail", (q[0] + uu[0] * side * w / 2, q[1] + uu[1] * side * w / 2, z), oo, uu, (d / 2, 0.02), 1.1,
                          bottom=False)

    def _flat(self, m, b, P, key):
        g, top = b["g"], b["top"]
        mat = {"green": "sedum", "flat": None}.get(b["p"].get("roof", "flat")) or ("sedum" if rnd(key, "r") < 0.25 else "roof")
        for t in shapely.get_parts(shapely.constrained_delaunay_triangles(g)):
            q = np.array(shapely.geometry.polygon.orient(t).exterior.coords)[:3]
            m.add(mat, [P(x, y, top) for x, y in q], (0, 0, 1), q % 1000 / 9.0, [0, 1, 2])
        rect = np.array(shapely.oriented_envelope(g).exterior.coords)
        e = max((rect[1] - rect[0], rect[2] - rect[1]), key=lambda v: np.hypot(*v))
        e = e / np.hypot(*e)
        w = np.array((-e[1], e[0]))
        core = g.buffer(-3.6)
        if b["p"]["floors"] >= 3 and not core.is_empty:                     # stair and plant rooms
            big = max(shapely.get_parts(core), key=lambda q: q.area)
            spots = [big.representative_point()] if big.area < 400 else \
                [big.exterior.interpolate(f, normalized=True) for f in (0.1, 0.6)]
            for q in spots:
                m.box("trim", P(q.x, q.y, top), e, w, (3.0, 2.1), 2.7, (.58, .6, .62), bottom=False)
        if rnd(key, "pv") < 0.4 and g.area > 220:                            # solar panels facing south
            inner = g.buffer(-5.5)
            x0, y0, x1, y1 = inner.bounds if not inner.is_empty else (0, 0, 0, 0)
            for y in np.arange(y0, y1, 2.6):
                for x in np.arange(x0, x1, 2.1):
                    if inner.contains(shapely.Point(x, y)) and rnd(key, "pv", int(y - y0)) < 0.85:
                        m.quad("panel", P(x - 1, y - .5, top + .15), P(x + 1, y - .5, top + .15),
                               P(x + 1, y + .45, top + .55), P(x - 1, y + .45, top + .55), (0, 0, 1, 1))

    def _gable(self, m, b, P, rect, wall, tint, key):
        q = np.array(shapely.geometry.polygon.orient(rect).exterior.coords)[:4]
        if np.hypot(*(q[1] - q[0])) < np.hypot(*(q[2] - q[1])):
            q = np.roll(q, -1, axis=0)
        u = (q[1] - q[0]) / np.hypot(*(q[1] - q[0]))
        w = (q[3] - q[0]) / np.hypot(*(q[3] - q[0]))
        W, top = np.hypot(*(q[3] - q[0])), b["top"]
        rise, o = W / 2 * (0.45 + 0.25 * rnd(key, "g")), 0.45
        r0, r1 = (q[0] + q[3]) / 2, (q[1] + q[2]) / 2
        for a, d, r in ((q[3], q[0], r0), (q[1], q[2], r1)):                 # gable ends
            t = [P(*a, top), P(*d, top), P(*r, top + rise)]
            n = np.cross(np.subtract(t[1], t[0]), np.subtract(t[2], t[0]))
            m.add(wall, t, n / np.linalg.norm(n), [(0.004, 0), (0.03, 0), (0.015, 0.2)], [0, 1, 2], tint)
        k = rise / (W / 2)
        for a, d, s in ((q[0], q[1], -1), (q[2], q[3], 1)):
            du = u if s < 0 else -u
            lo0, lo1 = a - du * o + w * s * o, d + du * o + w * s * o
            hi1, hi0 = (r1 + du * o, r0 - du * o) if s < 0 else (r0 + du * o, r1 - du * o)
            L = np.hypot(*(lo1 - lo0))
            pts = [P(*lo0, top - k * o), P(*lo1, top - k * o), P(*hi1, top + rise), P(*hi0, top + rise)]
            m.quad("seam", *pts, (0, 0, L / 4, W / 8))
            m.quad("seam", *pts[::-1], (0, 0, L / 4, W / 8), (.5, .5, .5))


# ------------------------------------------------------------------ trees
def tree_mesh(seed):
    """A broadleaf tree 1 m high and 1 m wide (scaled per tree): trunk, and leaf cards on an uneven crown."""
    rng = np.random.default_rng(seed)
    m = Mesh()
    for i in range(6):
        a, b = i * math.tau / 6, (i + 1) * math.tau / 6
        m.quad("bark", (.028 * math.cos(a), .028 * math.sin(a), 0), (.028 * math.cos(b), .028 * math.sin(b), 0),
               (.014 * math.cos(b), .014 * math.sin(b), .55), (.014 * math.cos(a), .014 * math.sin(a), .55), (0, 0, 1, 3))
    lobes = [(rng.normal(0, .15), rng.normal(0, .15), rng.uniform(.42, .78), rng.uniform(.2, .3)) for _ in range(7)]
    for x, y, z, r in lobes:
        for _ in range(9):
            v = rng.normal(size=3)
            v /= np.linalg.norm(v)
            o = np.array((x, y, z)) + v * r * rng.uniform(.45, .85)
            t = np.cross(v, rng.normal(size=3))
            t /= np.linalg.norm(t)
            s = np.cross(v, t)
            h = rng.uniform(.13, .19)
            crown = o - np.array((0, 0, .52))
            n = crown / (np.linalg.norm(crown) or 1)
            n = n * .8 + np.array((0, 0, .35))
            shade = float(np.clip(.58 + .6 * (o[2] - .3) + .18 * v[2], .4, 1.05))
            m.add("leaf", [o - t * h - s * h, o + t * h - s * h, o + t * h + s * h, o - t * h + s * h], n / np.linalg.norm(n),
                  [(0, 0), (1, 0), (1, 1), (0, 1)], [0, 1, 2, 0, 2, 3], (shade, shade, shade * .92))
    return m


def materials(prefix):
    def t(name, *maps, **kw):
        d = dict(pbrMetallicRoughness=dict(baseColorTexture=f"{prefix}{name}_base.{'png' if name == 'leaf' else 'jpg'}",
                                           roughnessFactor=1, metallicFactor=1 if "orm" in maps else 0), **kw)
        if "orm" in maps:
            d["pbrMetallicRoughness"]["metallicRoughnessTexture"] = f"{prefix}{name}_orm.jpg"
        if "normal" in maps:
            d["normalTexture"] = f"{prefix}{name}_normal.jpg"
        if "emissive" in maps:
            d["emissiveTexture"], d["emissiveFactor"] = f"{prefix}{name}_emissive.jpg", [1, 1, 1]
        return d
    M = {n: t(n, "normal", "orm", "emissive") for n in (*facades.WALLS, "shop")}
    M |= {n: t(n, "normal", "orm") for n in ("roof", "sedum", "seam")}
    M |= dict(trim=t("trim"), bark=t("bark"), leaf=t("leaf", alphaMode="MASK", alphaCutoff=0.45, doubleSided=True))
    plain = lambda col, r, me, **k: dict(pbrMetallicRoughness=dict(baseColorFactor=col, roughnessFactor=r, metallicFactor=me), **k)  # noqa: E731
    M["rail"] = plain([.62, .7, .74, .38], .1, .1, alphaMode="BLEND", doubleSided=True)
    M["panel"] = plain([.02, .035, .09, 1], .15, .4, doubleSided=True)
    return M


def write_textures(out):
    out.mkdir(parents=True, exist_ok=True)
    for name in facades.MATERIALS:
        for kind, im in facades.make(name).items():
            if im.mode == "RGBA":
                im.save(out / f"{name}_{kind}.png", optimize=True)
            else:
                im.save(out / f"{name}_{kind}.jpg", quality=86 if kind == "base" else 80)


# ------------------------------------------------------------------ one area
def build(a, out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cells = {}
    if "_buildings" in a:
        bl = Builder(a["_buildings"])
        for b in bl.B:
            q = b["g"].centroid
            cells.setdefault((int(q.x // CHUNK), int(q.y // CHUNK)), dict(b=[], t=[]))["b"].append(b)
    for f in a.get("_trees", ()):
        q = f["_g"]
        cells.setdefault((int(q.x // CHUNK), int(q.y // CHUNK)), dict(b=[], t=[]))["t"].append(
            (q.x, q.y, float(f["properties"]["ground"]), float(f["properties"].get("height", 9))))
    models, tri = [], 0
    kinds = [tree_mesh(s) for s in range(3)]
    for (cx, cy), cell in sorted(cells.items()):
        lon, lat = c.gk_to_ll((cx + .5) * CHUNK, (cy + .5) * CHUNK)
        enu = c.Enu(lon, lat)

        def to_enu(x, y):
            return enu.from_gk(np.float64(x), np.float64(y))
        m = Mesh()
        for b in cell["b"]:
            bl.build(m, b, to_enu)
        inst = []
        for k, km in enumerate(kinds):
            t = [v for v in cell["t"] if int(rnd(round(v[0], 1), round(v[1], 1)) * 3) == k]
            pos = [to_enu(x, y) + (0, 0, z) for x, y, z, _ in t]
            sc = [(h * (.62 + .2 * rnd(x, "w")),) * 2 + (h,) for x, y, z, h in t]
            inst.append((km, np.array(pos).reshape(-1, 3), np.array([rnd(x, y) * math.tau for x, y, *_ in t]),
                         np.array(sc).reshape(-1, 3)))
        name = f"{cx}_{cy}.glb"
        write_glb(out / name, m, materials("../../facades/"), inst)
        models.append(dict(url=f"areas/{a['id']}/{name}", lon=round(lon, 8), lat=round(lat, 8), height=0))
        tri += m.triangles
    for md in a.get("model", []):
        shutil.copy(c.AREAS / a["id"] / md["file"], out / md["file"])
        models.append(dict(url=f"areas/{a['id']}/{md['file']}", lon=md["lon"], lat=md["lat"], height=md["ground"],
                           heading=md.get("heading", 0), scale=md.get("scale", 1)))
    e = {k: a[k] for k in ("id", "title", "status", "source", "source_url", "updated", "note", "view") if k in a}
    e.update(order=a.get("order", 50), updated=str(a["updated"]), models=models, buildings=len(a.get("_buildings", ())))
    if "_ground" in a:
        e["overlay"] = ground_overlay(a, out)
    if "mesh" in a:
        e["mesh"] = dict(url=a["mesh"]["url"], height_offset=a["mesh"].get("height_offset", 0))
    print(f"{a['id']}: {e['buildings']} buildings, {tri:,} triangles, {len(a.get('_trees', ())):,} trees, "
          f"{sum(f.stat().st_size for f in out.iterdir()) / 1e6:.1f} MB")
    return e


def ground_overlay(a, out, mpp=0.25, limit=8192):
    """[ground] painted as one picture that lies on the terrain."""
    polys = [(f["properties"]["surface"], shapely.transform(f["_g"], lambda q: np.column_stack(c.gk_to_ll(q[:, 0], q[:, 1]))))
             for f in a["_ground"]]
    w, s, e, n = shapely.union_all([g for _, g in polys]).buffer(0.0001).bounds
    mx, my = 111320 * math.cos(math.radians((s + n) / 2)), 111320
    mpp = max(mpp, (e - w) * mx / limit, (n - s) * my / limit)
    W, H = int((e - w) * mx / mpp), int((n - s) * my / mpp)
    layers = {}
    for surface, g in polys:
        im = layers.setdefault(surface, Image.new("L", (W, H), 0))
        d = ImageDraw.Draw(im)
        px = lambda r: [((x - w) / (e - w) * W, (n - y) / (n - s) * H) for x, y in r.coords]     # noqa: E731
        for p in shapely.get_parts(g):
            d.polygon(px(p.exterior), fill=255)
            for r in p.interiors:
                d.polygon(px(r), fill=0)
    order = ("asphalt", "paving", "gravel", "grass", "planting", "sand", "play", "water")
    im = facades.paint_ground((W, H), [(k, layers[k]) for k in order if k in layers])
    im.save(out / "ground.webp", quality=82, alpha_quality=90)
    return dict(url=f"areas/{a['id']}/ground.webp", rectangle=[round(v, 7) for v in (w, s, e, n)])


def ring_ll(r):
    q = np.column_stack(c.gk_to_ll(*np.array(r.coords)[:-1].T))
    return np.round(q, 7).ravel().tolist()


TILE = 180 / 2 ** 15          # degrees; the viewer keeps terrain tiles of this level and finer in place where they touch a cut


def terrain_tiles(cuts):
    """The terrain tiles under some cuts (EPSG:3879), as one shape in lon/lat."""
    out = set()
    for p in cuts:
        q = c.to_ll(p)
        w, s, e, n = ((v + o) / TILE for v, o in zip(q.bounds, (180, 90, 180, 90)))
        for i in range(math.floor(w), math.floor(e) + 1):
            for j in range(math.floor(s), math.floor(n) + 1):
                out.add((i, j))
    return shapely.union_all([shapely.box(i * TILE - 180, j * TILE - 90, (i + 1) * TILE - 180, (j + 1) * TILE - 90) for i, j in out])


def main(argv):
    folders = sorted(f for f in c.AREAS.iterdir() if (f / "area.toml").is_file())
    areas, bad = [], []
    for f in folders:
        try:
            areas.append(load(f))
        except AreaError as e:
            bad.append(str(e))
    if bad:
        sys.exit("\n".join(bad))
    print(f"{len(areas)} areas are valid: {', '.join(a['id'] for a in areas)}")
    if "--check" in argv:
        return
    only = [v for v in argv if not v.startswith("--")]
    if set(only) - {a["id"] for a in areas}:
        sys.exit(f"no such area: {', '.join(set(only) - {a['id'] for a in areas})}")
    c.OUT.mkdir(parents=True, exist_ok=True)
    old = {}
    if only and (c.OUT / "index.json").is_file():
        old = {e["id"]: e for e in json.loads((c.OUT / "index.json").read_text(encoding="utf-8"))["areas"]}
    if not only or not (c.OUT / "facades" / "roof_base.jpg").is_file():
        write_textures(c.OUT / "facades")
        vehicles.build()
    entries, land, filled = [], [], []
    taken = None
    for a in sorted(areas, key=lambda a: -a.get("order", 50)):              # higher order cuts first
        e = build(a, c.OUT / "areas" / a["id"]) if not only or a["id"] in only or a["id"] not in old else old[a["id"]]
        g = cut_polygon(a)
        if g is not None:
            g = g if taken is None else g.difference(taken.buffer(0.05))
            taken = g if taken is None else taken.union(g)
        parts = [p for p in shapely.get_parts(g) if p.area > 1] if g is not None else []
        e["ground"] = any(k in a for k in ("buildings", "ground", "model"))   # a cut in the sea or a new mesh needs no terrain
        if e["ground"]:
            land += parts
            new = [f["_g"].buffer(3) for k in ("_ground", "_buildings", "_trees") for f in a.get(k, ())
                   if f["properties"].get("surface") != "water"]
            filled.append(shapely.union_all(new).buffer(20).buffer(-18))          # land that is, or will be, where the sea was
        e["cuts"] = [dict(outer=ring_ll(p.exterior), holes=[ring_ll(r) for r in p.interiors if Polygon(r).area > 1])
                     for p in parts if p.geom_type == "Polygon"]
        whole = [v["_g"] for k in ("_buildings", "_ground", "_cut") for v in a.get(k, ())]
        if whole:
            w, s, x, n = c.to_ll(shapely.box(*shapely.union_all(whole).bounds)).bounds
            e["bounds"] = [round(v, 6) for v in (w, s, x, n)]
        entries.append(e)
    for f in ("groundmap.webp", "tracks.json", "track_heights.json", "bridges.json", "water.geojson"):
        shutil.copy(c.DATA / f, c.OUT / f)
    with Image.open(c.DATA / "groundmap.webp") as im:            # for the models and vehicles, to save video memory
        im.convert("RGB").reduce(2).save(c.OUT / "groundmap_small.webp", quality=90)
    # Where the terrain shows it must stop at the shore: it fills the sea in at the height of the quays
    sea = shapely.union_all([shapely.make_valid(shape(f["geometry"]))
                             for f in json.loads((c.DATA / "sea.geojson").read_text(encoding="utf-8"))["features"]])
    near = c.to_gk(terrain_tiles(land)).difference(shapely.union_all(filled))
    shore = [dict(outer=ring_ll(p.exterior), holes=[ring_ll(r) for r in p.interiors])
             for p in shapely.get_parts(c.to_gk(sea).intersection(near).simplify(2)) if p.geom_type == "Polygon" and p.area > 400]
    for f in (c.OUT / "areas").iterdir():
        if f.name not in {a["id"] for a in areas}:
            shutil.rmtree(f)                                        # an area that no longer exists
    (c.OUT / "index.json").write_text(json.dumps(dict(areas=entries, shore=shore), ensure_ascii=False), encoding="utf-8")
    print(f"wrote {c.OUT.relative_to(c.ROOT)}: {sum(f.stat().st_size for f in c.OUT.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main(sys.argv[1:])
