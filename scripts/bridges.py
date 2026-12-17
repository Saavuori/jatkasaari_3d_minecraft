"""Bridges: deck profile from data, deck with ramps and railings, piers, underpasses,
truss sides and cable-stayed pylons/cables.

Called from build.py after terrain, before rails and buildings:
    report = build_bridges(ctx)   # ctx: dict, see build.main
It updates ctx["ytop"] on deck cells (top full block of the deck) and sets ctx["deck"] (bool mask).
"""
import json
import math

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, unary_union

from blocks import WALL, Matcher

BRIDGE_VALUES = {"yes", "viaduct", "movable", "cantilever", "trestle", "covered", "aqueduct"}
WIDTHS = {"motorway": 14, "trunk": 12, "primary": 12, "secondary": 10, "tertiary": 8,
          "unclassified": 6, "residential": 7, "living_street": 6, "service": 4,
          "pedestrian": 5, "footway": 3, "cycleway": 3, "path": 2, "steps": 3, "track": 3,
          "motorway_link": 7, "primary_link": 6, "secondary_link": 6}
CAR = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
       "living_street", "service", "motorway_link", "primary_link", "secondary_link"}
SLAB = {"gray_concrete": "polished_deepslate_slab", "polished_andesite": "polished_andesite_slab",
        "stone_bricks": "stone_brick_slab", "spruce_planks": "spruce_slab",
        "smooth_stone": "smooth_stone_slab", "gravel": "andesite_slab"}
CLEARANCE_WATER = 2.5     # m between water and deck underside when no data
CLEARANCE_LAND = 3        # min blocks of headroom to dig an underpass

# Towers measured from the 5 cm orthophoto of 14-17 April 2026 (EPSG:3879 metres).
# Shadows point due north (solar noon), sun elevation 39.9 deg -> height = shadow * tan(39.9).
# feet: ends of the white cross-beam at the quay edge; legs rise from them to one apex (A-frame).
# anchors: backstay anchor blocks on the quay behind the tower.
PHOTO_TOWERS = {
    "Santasilta": dict(feet=[(25495419.5, 6672113.75), (25495426.75, 6672113.75)],
                       apex=(25495423.1, 6672113.75), height=12.3,          # shadow 14.75 m
                       anchors=[(25495419.5, 6672122.25), (25495426.75, 6672122.25)],
                       note="backstay anchors mirrored from Laivapojansilta"),
    "Laivapojansilta": dict(feet=[(25495489.4, 6672096.25), (25495496.5, 6672096.25)],
                            apex=(25495493.0, 6672096.25), height=10.7,     # shadow 12.75 m
                            anchors=[(25495490.5, 6672087.75), (25495496.75, 6672087.75)]),
}


def surface_block(t):
    hw = t.get("highway")
    s = t.get("surface", "asphalt")
    if t.get("railway") == "tram":
        return "gray_concrete"
    if hw in CAR:
        return "gray_concrete" if s in ("asphalt", "paved", "concrete") else "stone_bricks"
    if s in ("paving_stones", "sett", "cobblestone"):
        return "stone_bricks"
    if s == "wood":
        return "spruce_planks"
    return "polished_andesite"


class Bridge:
    def __init__(self, name, poly, structure):
        self.name = name or "-"
        self.poly = poly
        self.structure = structure or "beam"
        self.ways = []            # (LineString, tags)
        self.notes = []


# ---------------------------------------------------------------- discovery
def find_bridges(osm, osm_line, W, D):
    box = Polygon([(0, 0), (W, 0), (W, D), (0, D)])
    outlines = []
    for el in osm:
        t = el.get("tags", {})
        if el["type"] == "way" and t.get("man_made") == "bridge" and len(el.get("geometry", [])) >= 4:
            p = Polygon(osm_line(el)).buffer(0)
            if p.intersects(box):
                b = Bridge(t.get("name"), p, t.get("bridge:structure"))
                outlines.append(b)
    loose = []
    for el in osm:
        t = el.get("tags", {})
        if el["type"] != "way" or len(el.get("geometry", [])) < 2:
            continue
        if t.get("bridge") not in BRIDGE_VALUES or t.get("indoor") == "yes":
            continue
        hw = t.get("highway")
        if not (hw in WIDTHS or t.get("railway") == "tram"):
            continue
        line = LineString(osm_line(el))
        if not line.intersects(box):
            continue
        best = None
        for b in outlines:
            inter = line.intersection(b.poly).length
            if inter >= min(10, 0.5 * line.length) and (best is None or inter > best[0]):
                best = (inter, b)
        if best:
            best[1].ways.append((line, t))
            if t.get("bridge:structure") and best[1].structure == "beam":
                best[1].structure = t["bridge:structure"]
        else:
            loose.append((line, t))
    # loose bridge ways: group touching ways into one bridge each
    groups = []
    for line, t in loose:
        w = WIDTHS.get(t.get("highway"), 4) if t.get("railway") != "tram" else 4
        poly = line.buffer(w / 2 + 1, cap_style=2)
        merged = [g for g in groups if g["poly"].intersects(poly)]
        g = {"poly": unary_union([poly] + [m["poly"] for m in merged]),
             "ways": [(line, t)] + [x for m in merged for x in m["ways"]]}
        groups = [x for x in groups if x not in merged] + [g]
    for g in groups:
        t0 = g["ways"][0][1]
        b = Bridge(t0.get("bridge:name") or t0.get("name"), g["poly"].buffer(0),
                   t0.get("bridge:structure"))
        b.ways = g["ways"]
        b.notes.append("no OSM outline")
        outlines.append(b)
    return outlines


def bridge_axis(b):
    lines = [l for l, _ in b.ways]
    if lines:
        u = unary_union(lines)
        merged = linemerge(u) if u.geom_type == "MultiLineString" else u
        parts = list(merged.geoms) if merged.geom_type == "MultiLineString" else [merged]
        axis = max(parts, key=lambda l: l.length)
    else:
        r = b.poly.minimum_rotated_rectangle
        c = list(r.exterior.coords)[:4]
        e = [(c[i], c[(i + 1) % 4]) for i in range(4)]
        e.sort(key=lambda s: -math.dist(*s))
        (a1, a2), (b1, b2) = e[0], e[1]
        m1 = ((a1[0] + b2[0]) / 2, (a1[1] + b2[1]) / 2)
        m2 = ((a2[0] + b1[0]) / 2, (a2[1] + b1[1]) / 2)
        axis = LineString([m1, m2]) if math.dist(m1, m2) > 1 else LineString([a1, a2])
    # extend both ends 30 m so every outline cell projects inside
    (x0, z0), (x1, z1) = axis.coords[0], axis.coords[1]
    (xa, za), (xb, zb) = axis.coords[-2], axis.coords[-1]
    d0 = math.dist((x0, z0), (x1, z1)) or 1
    d1 = math.dist((xa, za), (xb, zb)) or 1
    start = (x0 - (x1 - x0) / d0 * 30, z0 - (z1 - z0) / d0 * 30)
    end = (xb + (xb - xa) / d1 * 30, zb + (zb - za) / d1 * 30)
    return LineString([start] + list(axis.coords) + [end])


# ---------------------------------------------------------------- geometry helpers
def line3d(p, q):
    n = int(max(abs(q[0] - p[0]), abs(q[1] - p[1]), abs(q[2] - p[2]))) + 1
    t = np.linspace(0, 1, n + 1)
    pts = np.rint(np.outer(1 - t, p) + np.outer(t, q)).astype(int)
    return np.unique(pts, axis=0)


def slope_limit(Y, step=0.5):
    Y = Y.copy()
    for _ in range(3):
        for i in range(1, len(Y)):
            Y[i] = np.clip(Y[i], Y[i - 1] - step, Y[i - 1] + step)
        for i in range(len(Y) - 2, -1, -1):
            Y[i] = np.clip(Y[i], Y[i + 1] - step, Y[i + 1] + step)
    return Y


# ---------------------------------------------------------------- main
def build_bridges(ctx):
    G, P = ctx["G"], ctx["P"]
    ytop, dem, sea, mesh, osm = ctx["ytop"], ctx["dem"], ctx["sea"], ctx["mesh"], ctx["osm"]
    rasterize, osm_line, mesh_lookup = ctx["rasterize"], ctx["osm_line"], ctx["mesh_lookup"]
    bld = ctx["building_mask"]
    W, D, H = G.shape
    SEABED, SEA_TOP = ctx["SEABED"], ctx["SEA_TOP"]
    AIR = 0
    wall_m = Matcher(WALL)

    # roads that run *under* bridges (not bridges themselves)
    under_geoms = {}
    for el in osm:
        t = el.get("tags", {})
        if el["type"] != "way" or len(el.get("geometry", [])) < 2 or t.get("bridge") in BRIDGE_VALUES:
            continue
        hw = t.get("highway")
        if hw in WIDTHS and t.get("tunnel") != "yes":
            under_geoms.setdefault(surface_block(t), []).append(
                LineString(osm_line(el)).buffer(WIDTHS[hw] / 2, cap_style=2))
    under_block = np.zeros((W, D), np.uint16)
    for blk, geoms in under_geoms.items():
        under_block[rasterize(geoms)] = P(blk)

    bridges = find_bridges(osm, osm_line, W, D)
    apply_photo_trusses(bridges)
    deck_mask = np.zeros((W, D), bool)
    report = []
    rail_cells = {}          # (x, z) -> y  for iron-bar connection pass
    side_view = []
    for bi, b in enumerate(bridges):
        m = rasterize([b.poly])
        xs, zs = np.nonzero(m)
        if len(xs) < 6:
            continue
        axis = bridge_axis(b)
        pts = shapely.points(xs + 0.5, zs + 0.5)
        s = shapely.line_locate_point(axis, pts)
        s_min, s_max = s.min(), s.max()
        L = s_max - s_min
        # lateral offset (signed) from the axis
        a = shapely.line_interpolate_point(axis, s)
        a2 = shapely.line_interpolate_point(axis, np.minimum(s + 0.5, axis.length))
        ax_, az_ = shapely.get_x(a), shapely.get_y(a)
        tx, tz = shapely.get_x(a2) - ax_, shapely.get_y(a2) - az_
        tn = np.hypot(tx, tz) + 1e-9
        lat = ((xs + 0.5 - ax_) * tz - (zs + 0.5 - az_) * tx) / tn
        halfw = np.percentile(np.abs(lat), 95)
        water = sea[xs, zs]
        k = np.floor(s - s_min).astype(int)
        nk = k.max() + 1

        # --- end heights (ground just beyond each end)
        def end_height(sv):
            vals = []
            for off in np.arange(1, 8):
                for lo in np.linspace(-halfw * 0.6, halfw * 0.6, 5):
                    p = shapely.line_interpolate_point(axis, sv)
                    q = shapely.line_interpolate_point(axis, sv + (0.5 if sv > s_min else -0.5))
                    dx, dz = shapely.get_x(q) - shapely.get_x(p), shapely.get_y(q) - shapely.get_y(p)
                    nrm = math.hypot(dx, dz) or 1
                    dx, dz = dx / nrm, dz / nrm
                    x = int(shapely.get_x(p) + dx * off - dz * lo)
                    z = int(shapely.get_y(p) + dz * off + dx * lo)
                    if 0 <= x < W and 0 <= z < D and not sea[x, z] and not m[x, z]:
                        vals.append(ytop[x, z])
            return float(np.median(vals)) if vals else None

        eA, eB = end_height(s_min), end_height(s_max)
        land_y = ytop[xs, zs][~water]
        if eA is None:
            eA = float(np.median(land_y)) if len(land_y) else 65.0
        if eB is None:
            eB = float(np.median(land_y)) if len(land_y) else 65.0

        # --- deck height sources (in "Y real": top block = round(Y))
        centre = np.abs(lat) <= max(halfw - 1.5, 1)
        Y_dem = np.full(nk, np.nan)
        Y_mesh = np.full(nk, np.nan)
        ymesh_cell = 62 + mesh["top"][xs, zs] + 0.5
        okm = (mesh["top"][xs, zs] > -100) & (ymesh_cell > SEA_TOP + 1.5) & \
              (ymesh_cell < max(eA, eB) + 12) & centre
        ydem_cell = 62 + dem[xs, zs]
        okd = ~water & centre
        for kk in range(nk):
            sel = k == kk
            if (sel & okm).sum() >= 1:
                Y_mesh[kk] = np.median(ymesh_cell[sel & okm])
            if (sel & okd).sum() >= 1:
                Y_dem[kk] = np.median(ydem_cell[sel & okd])
        lerp = eA + (eB - eA) * (np.arange(nk) + 0.5) / max(nk, 1)
        wat_k = np.array([water[k == kk].mean() if (k == kk).any() else 0 for kk in range(nk)])
        land_frac = 1 - water.mean()

        # under-ground height for land cells: nearest low land outside the bridge
        ring = ndimage.binary_dilation(m, iterations=8) & ~ndimage.binary_dilation(m, iterations=1) & ~sea
        source = "profile"
        # opened in 2024 or later: the 2024 mesh may show it half-built
        new_bridge = any(str(t.get("start_date") or t.get("opening_date") or "")[:4] >= "2024" for _, t in b.ways)
        if land_frac > 0.6 and np.nanmax(np.nan_to_num(Y_dem - lerp, nan=-9)) > 2:
            Y = Y_dem
            source = "dem2021"
        elif not new_bridge and np.isfinite(Y_mesh).mean() >= 0.5 and \
                np.nanmedian(np.abs(Y_mesh - lerp)) < 6 and \
                np.nanmedian(np.abs(np.diff(Y_mesh[np.isfinite(Y_mesh)]))) <= 0.6 and \
                np.nanmax(Y_mesh) - np.nanmin(Y_mesh) <= max(4, 0.15 * L):
            Y = Y_mesh
            source = "mesh"
        else:
            Y = np.full(nk, np.nan)
        thick = 2 if any(t.get("highway") in CAR or t.get("railway") == "tram" for _, t in b.ways) else 1
        need = SEA_TOP + CLEARANCE_WATER + thick
        u = (np.arange(nk) + 0.5) / max(nk, 1)
        crest = lerp + np.maximum(0, need - lerp.max()) * np.sin(np.pi * u) ** 0.5
        if source == "profile":
            Y = np.where(wat_k > 0.3, np.maximum(lerp, crest), lerp)
            Y = np.maximum(Y, np.where(wat_k > 0.3, need, -1))
        # fill gaps, smooth, anchor ends, limit slope
        idx = np.arange(nk)
        good = np.isfinite(Y)
        Y = np.interp(idx, idx[good], Y[good]) if good.any() else lerp
        Y = ndimage.median_filter(Y, size=5, mode="nearest")
        if wat_k.any():
            Y = np.where(wat_k > 0.3, np.maximum(Y, need), Y)
        Y[0] = 0.5 * Y[0] + 0.5 * eA
        Y[-1] = 0.5 * Y[-1] + 0.5 * eB
        Y = slope_limit(Y, 0.5)

        # --- per-cell deck
        tram_ways = [l.buffer(2.2) for l, t in b.ways if t.get("railway") == "tram"]
        tram_cell = rasterize(tram_ways)[xs, zs] if tram_ways else np.zeros(len(xs), bool)
        surf_id = np.full(len(xs), P("polished_andesite"), np.uint16)
        slab_name = np.full(len(xs), "polished_andesite_slab", object)
        order = sorted(b.ways, key=lambda w: (w[1].get("highway") in CAR) or w[1].get("railway") == "tram")
        for line, t in order:
            wdt = WIDTHS.get(t.get("highway"), 4)
            mm = rasterize([line.buffer(wdt / 2, cap_style=2)])[xs, zs]
            blk = surface_block(t)
            surf_id[mm] = P(blk)
            slab_name[mm] = SLAB.get(blk, "smooth_stone_slab")
        Yc = Y[k]
        Yq = np.where(tram_cell, np.rint(Yc), np.rint(Yc * 2) / 2)
        yfull = np.floor(Yq).astype(int)
        half = (Yq - yfull) > 0.25
        yfull = np.clip(yfull, 1, H - 12)

        # side edges -> railing, end edges -> no railing
        inside = m
        side = np.zeros(len(xs), bool)
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = np.clip(xs + dx, 0, W - 1), np.clip(zs + dz, 0, D - 1)
            out = ~inside[nx, nz]
            if not out.any():
                continue
            sn = shapely.line_locate_point(axis, shapely.points(nx + 0.5, nz + 0.5))
            side |= out & (np.abs(sn - s) < 0.75)
        side &= (s > s_min + 1.5) & (s < s_max - 1.5)

        mesh_struct = ctx.get("struct_color", {})
        deck_mat = P("white_concrete" if b.structure == "cable-stayed" else "smooth_stone")
        steel = P("light_gray_concrete")
        quay = P("stone_bricks")
        ground_under = ytop[xs, zs].copy()
        if ring.any() and (~water).any():
            low = ring & (ytop < np.median(yfull) - CLEARANCE_LAND)
            if low.any():
                dist, (ix, iz) = ndimage.distance_transform_edt(~low, return_indices=True)
                gy = ytop[ix[xs, zs], iz[xs, zs]]
                ground_under = np.where(~water & (dist[xs, zs] < 40), gy, ground_under)

        dug = embank = 0
        min_clear_w, min_clear_l = 99, 99
        for i in range(len(xs)):
            x, z, yf = xs[i], zs[i], yfull[i]
            col = G[x, z]
            bottom = yf - thick + 1
            if water[i]:
                min_clear_w = min(min_clear_w, bottom - 1 - SEA_TOP)
            else:
                gy = int(ground_under[i])
                if bottom - 1 - gy >= CLEARANCE_LAND and gy < ytop[x, z]:
                    # dig the underpass
                    col[gy + 1:bottom] = AIR
                    ub = under_block[x, z]
                    col[gy] = ub if ub else P("gravel")
                    dug += 1
                    min_clear_l = min(min_clear_l, bottom - 1 - gy)
                elif bottom - 1 - ytop[x, z] >= CLEARANCE_LAND:
                    # the ground is already low enough (a street under the bridge): leave it open
                    min_clear_l = min(min_clear_l, bottom - 1 - ytop[x, z])
                elif ytop[x, z] < bottom:
                    col[ytop[x, z] + 1:bottom] = quay      # embankment under a low ramp
                    embank += 1
            col[bottom:yf] = deck_mat
            col[yf] = surf_id[i]
            top_clear = yf + 1
            if half[i] and not side[i]:
                col[yf + 1] = P(f"{slab_name[i]}[type=bottom,waterlogged=false]")
                top_clear = yf + 2
            col[top_clear:min(yf + 7, H)] = AIR
            if side[i]:
                col[bottom:yf + 1] = deck_mat
                rail_cells[(x, z)] = yf + 1
            ytop[x, z] = yf
            deck_mask[x, z] = True

        # abutments at both ends over water
        for i in np.nonzero(water & ((s < s_min + 2) | (s > s_max - 2)))[0]:
            G[xs[i], zs[i], SEABED:yfull[i] - thick + 1] = quay

        # piers
        span = {"beam": 24, "truss": 45, "cable-stayed": 60, "arch": 60,
                "photo-truss": 999}.get(b.structure, 30)
        n_p = max(0, int(round(L / span)) - 1)
        piers = []
        for j in range(n_p):
            sp = s_min + L * (j + 1) / (n_p + 1)
            sel = (np.abs(s - sp) < 1.0) & (np.abs(lat) <= halfw - 1.5)
            if not sel.any():
                continue
            if (under_block[xs[sel], zs[sel]] > 0).mean() > 0.3 and not water[sel].any():
                continue          # a road runs under here
            for i in np.nonzero(sel)[0]:
                base = SEABED if water[i] else int(ground_under[i])
                G[xs[i], zs[i], base:yfull[i] - thick + 1] = P("smooth_stone")
            piers.append(round(sp - s_min))

        # truss sides
        if b.structure == "truss":
            for i in np.nonzero(side)[0]:
                kk = int(s[i])
                panel = kk // 4
                r = kk % 4
                yb = yfull[i]
                G[xs[i], zs[i], yb + 3] = steel
                for row in (1, 2):
                    diag = (r == row) if panel % 2 == 0 else (r == 4 - row)
                    if r == 0 or diag:
                        G[xs[i], zs[i], yb + row] = steel
                rail_cells[(xs[i], zs[i])] = yb + 1

        # cable-stayed: pylons from the mesh, else a synthetic mast pair
        pylons = []
        if b.name in PHOTO_TOWERS:
            pylons = build_a_frame(PHOTO_TOWERS[b.name], b, ctx, xs, zs, s, yfull, side, axis, deck_mask)
        elif b.structure == "cable-stayed":
            zone = rasterize([b.poly.buffer(4)])
            zx, zz = np.nonzero(zone)
            sz = shapely.line_locate_point(axis, shapely.points(zx + 0.5, zz + 0.5))
            kz = np.clip(np.floor(sz - s_min).astype(int), 0, nk - 1)
            ytop_m = 63 + mesh["top"][zx, zz]
            tall = (mesh["top"][zx, zz] > -100) & (ytop_m >= Y[kz] + 8) & ~bld[zx, zz]
            if tall.any() and source == "mesh":     # bridge is in the mesh: trust its pylons
                lab_img = np.zeros((W, D), np.int32)
                lab_img[zx[tall], zz[tall]] = 1
                sub_img = lab_img[zx.min():zx.max() + 1, zz.min():zz.max() + 1]
                lab, n = ndimage.label(ndimage.binary_dilation(sub_img, iterations=3),
                                       structure=np.ones((3, 3)))
                lab = lab * (sub_img > 0)
                for c in range(1, n + 1):
                    cx_, cz_ = np.nonzero(lab == c)
                    cx_, cz_ = cx_ + zx.min(), cz_ + zz.min()
                    if len(cx_) < 2 or len(cx_) > 80:
                        continue
                    top = int((63 + mesh["top"][cx_, cz_]).max())
                    pylons.append((cx_, cz_, top))
                if pylons:
                    deck_ref = float(np.median(Y))
                    hmax = max(p[2] for p in pylons) - deck_ref
                    pylons = [p for p in pylons if p[2] - deck_ref >= 0.7 * hmax and len(p[0]) >= 3]
            if not pylons:
                b.notes.append("pylon guessed")
                sp = s_min + 0.35 * L
                for sgn in (-1, 1):
                    p = shapely.line_interpolate_point(axis, sp)
                    q = shapely.line_interpolate_point(axis, sp + 1)
                    dx, dz = shapely.get_x(q) - shapely.get_x(p), shapely.get_y(q) - shapely.get_y(p)
                    nrm = math.hypot(dx, dz) or 1
                    px = int(shapely.get_x(p) - dz / nrm * sgn * (halfw + 0.5))
                    pz = int(shapely.get_y(p) + dx / nrm * sgn * (halfw + 0.5))
                    top = int(Y[min(int(sp - s_min), nk - 1)] + max(10, 0.25 * L))
                    pylons.append((np.array([px]), np.array([pz]), top))
            for cx_, cz_, top in pylons:
                for x, z in zip(cx_, cz_):
                    if not (0 <= x < W and 0 <= z < D):
                        continue
                    base = SEABED if sea[x, z] else max(1, int(ytop[x, z]) - 4)
                    ys = np.arange(base, min(top, H - 1) + 1)
                    rgb, ok = mesh_lookup(mesh, np.full(len(ys), x), np.full(len(ys), z), ys)
                    col_ids = np.where(ok, np.array([P(n) for n in wall_m.names], np.uint16)[
                        wall_m.match(rgb)], P("white_concrete"))
                    G[x, z, base:base + len(ys)] = col_ids
                    deck_mask[x, z] = True
            # cables from side edges to the pylon heads
            bar_id = P("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
            for cx_, cz_, top in pylons:
                pcx, pcz = float(cx_.mean()), float(cz_.mean())
                ps = float(shapely.line_locate_point(axis, Point(pcx + 0.5, pcz + 0.5)))
                cand = np.nonzero(side & (np.abs(s - ps) > 5))[0]
                if not len(cand):
                    continue
                dmax = np.abs(s[cand] - ps).max()
                for i in cand:
                    if int(s[i]) % 6:
                        continue
                    d = abs(s[i] - ps)
                    if d > max(dmax, 1) or d > 2.2 * (top - yfull[i]):
                        continue
                    head = top - 1 - int(round((d / dmax) * min(8, (top - yfull[i]) / 2)))
                    for x, z, y in line3d((xs[i], zs[i], yfull[i] + 1), (pcx, pcz, head)):
                        if 0 <= x < W and 0 <= z < D and 0 <= y < H and G[x, z, y] == AIR:
                            G[x, z, y] = bar_id

        # lamps on car bridges
        if thick == 2:
            for i in np.nonzero(side)[0]:
                if int(s[i] - s_min) % 18 == 9:
                    yb = yfull[i]
                    for dy in range(1, 5):
                        G[xs[i], zs[i], yb + dy] = P("andesite_wall[east=none,north=none,south=none,"
                                                     "up=true,waterlogged=false,west=none]")
                    G[xs[i], zs[i], yb + 5] = P("lantern[hanging=false,waterlogged=false]")
                    rail_cells.pop((xs[i], zs[i]), None)

        if getattr(b, "photo", None):
            build_photo_truss(b.photo, ctx, xs, zs, yfull)
            b.notes.append("truss from 2026 photo")

        rep = dict(name=b.name, structure=b.structure, source=source, length=round(L),
                   width=round(2 * halfw, 1), cells=int(len(xs)), water=round(float(water.mean()), 2),
                   deck_y=[int(yfull.min()), int(yfull.max())], ends=[round(eA, 1), round(eB, 1)],
                   clear_water=None if min_clear_w == 99 else int(min_clear_w),
                   clear_land=None if min_clear_l == 99 else int(min_clear_l), dug=dug, embank=embank,
                   piers=piers, pylons=[int(p[2]) for p in pylons], notes=b.notes,
                   centre=[float(b.poly.centroid.x), float(b.poly.centroid.y)])   # grid coords; tiles pick by centre
        report.append(rep)
        side_view.append(dict(rep=rep, axis=axis, s_min=s_min, s_max=s_max, halfw=halfw,
                              bbox=b.poly.buffer(10).bounds))

    # railings: iron bars connected along each edge, steps filled
    for (x, z), y in rail_cells.items():
        if G[x, z, y] != AIR:
            continue
        con = {}
        for name, (dx, dz) in (("east", (1, 0)), ("west", (-1, 0)), ("south", (0, 1)), ("north", (0, -1))):
            ny = rail_cells.get((x + dx, z + dz))
            con[name] = "true" if ny is not None and abs(ny - y) <= 1 else "false"
        G[x, z, y] = P(f"iron_bars[east={con['east']},north={con['north']},south={con['south']},"
                       f"waterlogged=false,west={con['west']}]")
    ctx["bridge_gaps"] = close_end_gaps(G, ytop, sea, deck_mask)
    ctx["deck"] = deck_mask
    ctx["bridge_views"] = side_view
    return report


def close_end_gaps(G, ytop, sea, deck, reach=14):
    """A mapped bridge can stop short of the bank, where the water is wider than the bridge in OpenStreetMap
    (Saukonkanava is drawn at its planned width, its bridges at today's). Carry such a deck end on along the
    bridge's own axis to land, copying its end section (deck, edge, railings), when land is within `reach` m;
    an end farther out (a pier, a jetty) is left as it is."""
    W, D, H = G.shape
    gaps = []
    lab, n = ndimage.label(deck)
    for i in range(1, n + 1):
        xs, zs = np.nonzero(lab == i)
        if len(xs) < 8:
            continue
        pts = np.stack([xs, zs], 1).astype(float)
        c = pts.mean(0)
        u = np.linalg.svd(pts - c, full_matrices=False)[2][0]          # long axis
        sp = (pts - c) @ u
        for sgn, send in ((-1, sp.min()), (1, sp.max())):
            sec = pts[np.abs(sp - send) <= 1.0].astype(int)            # end cross-section
            mid = c + u * send
            # distance to land along the axis from the end's middle; it must be water (not deck) all the way
            dist = None
            for st in np.arange(1.0, reach + 0.5, 0.5):
                x, z = int(round(mid[0] + sgn * u[0] * st)), int(round(mid[1] + sgn * u[1] * st))
                if not (0 <= x < W and 0 <= z < D) or (deck[x, z] and lab[x, z] != i):
                    break
                if not sea[x, z]:
                    dist = st
                    break
            if dist is None or dist <= 1.0:
                continue
            yd = int(np.median(ytop[sec[:, 0], sec[:, 1]]))
            lo, hi = max(yd - 3, 63), min(yd + 3, H)
            added = 0
            for st in np.arange(0.5, dist + 1.0, 0.5):
                for x, z in sec:
                    tx, tz = int(round(x + sgn * u[0] * st)), int(round(z + sgn * u[1] * st))
                    if not (0 <= tx < W and 0 <= tz < D) or deck[tx, tz] or not sea[tx, tz]:
                        continue
                    col = G[x, z, lo:hi]
                    keep = (col != 0) & (col != G[tx, tz, 62])
                    G[tx, tz, lo:hi][keep] = col[keep]
                    ytop[tx, tz] = ytop[x, z]
                    deck[tx, tz] = True
                    added += 1
            if added:
                gaps.append(dict(centre=[float(mid[0]), float(mid[1])], length=round(dist), cells=added))
    return gaps


# ---------------------------------------------------------------- review images
def render_views(G, states, views, path, block_rgb, scale=3):
    """Side elevation of every bridge (looking across the axis), stacked into one image.
    With path=None the image is returned instead of saved."""
    from PIL import Image, ImageDraw
    W, D, H = G.shape
    rgb_of = np.array([block_rgb(s) for s in states], np.uint8)
    transparent = np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in states])
    tiles = []
    for v in views:
        x0, z0, x1, z1 = [int(c) for c in v["bbox"]]
        x0, z0, x1, z1 = max(x0, 0), max(z0, 0), min(x1, W - 1), min(z1, D - 1)
        if x1 <= x0 or z1 <= z0:
            continue
        xs, zs = np.meshgrid(np.arange(x0, x1 + 1), np.arange(z0, z1 + 1), indexing="ij")
        xs, zs = xs.ravel(), zs.ravel()
        pts = shapely.points(xs + 0.5, zs + 0.5)
        s = shapely.line_locate_point(v["axis"], pts) - v["s_min"]
        a = shapely.line_interpolate_point(v["axis"], s + v["s_min"])
        dist = np.hypot(shapely.get_x(a) - xs - 0.5, shapely.get_y(a) - zs - 0.5)
        keep = (s > -12) & (s < v["s_max"] - v["s_min"] + 12) & (dist < v["halfw"] + 6)
        xs, zs, s, dist = xs[keep], zs[keep], s[keep], dist[keep]
        if not len(xs):
            continue
        ylo, yhi = 40, 140
        Wimg = int(s.max() - s.min()) + 1
        img = np.full((yhi - ylo, Wimg, 3), (200, 225, 255), np.uint8)
        depth = np.full((yhi - ylo, Wimg), 1e9)
        si = (s - s.min()).astype(int)
        cols = G[xs, zs, ylo:yhi]
        for j in range(len(xs)):
            c = cols[j]
            vis = ~transparent[c]
            yy = np.nonzero(vis)[0]
            closer = dist[j] < depth[yy, si[j]]
            yy = yy[closer]
            depth[yy, si[j]] = dist[j]
            img[yy, si[j]] = rgb_of[c[yy]]
        im = Image.fromarray(img[::-1]).resize((Wimg * scale, (yhi - ylo) * scale), Image.NEAREST)
        r = v["rep"]
        dr = ImageDraw.Draw(im)
        dr.text((4, 4), f"{r['name']}  {r['structure']}  src={r['source']}  L={r['length']}m  "
                        f"deck y{r['deck_y']}  {' '.join(r['notes'])}", fill=(0, 0, 0))
        tiles.append(im)
    if not tiles:
        return
    Wt = max(t.width for t in tiles)
    out = Image.new("RGB", (Wt, sum(t.height + 6 for t in tiles)), (255, 255, 255))
    y = 0
    for t in tiles:
        out.paste(t, (0, y))
        y += t.height + 6
    if path is None:
        return out
    out.save(path)


def build_a_frame(spec, b, ctx, xs, zs, s, yfull, side, axis, deck_mask):
    """A-frame tower from measured photo geometry: two legs from the cross-beam ends to one apex,
    cross-beam under the deck, fan cables over the span and backstays to quay anchors."""
    from config import to_mc
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    W, D, H = G.shape
    white = P("white_concrete")
    bars = P("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
    anchor_blk = P("polished_andesite")
    ax, az = to_mc(*spec["apex"])
    i0 = int(np.argmin((xs + 0.5 - ax) ** 2 + (zs + 0.5 - az) ** 2))
    ydeck = int(yfull[i0])                       # deck block level at the tower
    head = int(round(ydeck + spec["height"]))
    feet = [to_mc(*f) for f in spec["feet"]]
    on_deck = np.zeros((W, D), bool)
    on_deck[xs, zs] = True

    def put(x, z, y, blk, only_air=False):
        if 0 <= x < W and 0 <= z < D and 0 <= y < H and (not only_air or G[x, z, y] == 0):
            G[x, z, y] = blk

    # cross-beam: under the deck surface, at deck level where it sticks out past the edges
    for x, z, _ in line3d((feet[0][0], feet[0][1], 0), (feet[1][0], feet[1][1], 0)):
        put(x, z, ydeck - 1, white)
        if not on_deck[x, z]:
            put(x, z, ydeck, white)
    # legs (2 blocks thick in the line direction comes from the line itself), foot down to the ground
    for fx, fz in feet:
        gx, gz = int(fx), int(fz)
        if 0 <= gx < W and 0 <= gz < D:
            for y in range(int(min(ytop[gx, gz], ydeck)) + 1, ydeck):
                put(gx, gz, y, white)
        for x, z, y in line3d((fx, fz, ydeck), (ax, az, head)):
            put(x, z, y, white)
            deck_mask[x, z] = deck_mask[x, z] or on_deck[x, z]
    put(int(ax), int(az), head + 1, white)
    # which way the span runs: away from the anchors
    ps = float(shapely.line_locate_point(axis, Point(ax, az)))
    a_mc = [to_mc(*a) for a in spec.get("anchors", [])]
    back = np.sign(np.mean([shapely.line_locate_point(axis, Point(x, z)) for x, z in a_mc]) - ps) if a_mc else 0
    # fan cables to both deck edges every 4 m over the span
    cand = np.nonzero(side & ((s - ps) * back < 0) & (np.abs(s - ps) > 4))[0]
    for i in cand:
        if int(abs(s[i] - ps)) % 4:
            continue
        for x, z, y in line3d((xs[i] + 0.5, zs[i] + 0.5, yfull[i] + 1), (ax, az, head - 1)):
            if not (x == int(ax) and z == int(az)):
                put(x, z, y, bars, only_air=True)
    # backstays
    for x0, z0 in a_mc:
        gx, gz = int(x0), int(z0)
        gy = int(ytop[gx, gz]) if 0 <= gx < W and 0 <= gz < D else ydeck
        put(gx, gz, gy + 1, anchor_blk)
        for x, z, y in line3d((x0, z0, gy + 2), (ax, az, head - 1)):
            put(x, z, y, bars, only_air=True)
    b.notes.append("tower from 2026 photo" + (f" ({spec['note']})" if spec.get("note") else ""))
    return [(np.array([int(ax)]), np.array([int(az)]), head)]


# ---------------------------------------------------------------- photo-measured trusses
def load_photo_trusses():
    from config import RAW
    f = RAW / "bridge_photos" / "photo_trusses.json"
    if not f.exists():
        return []
    import config as C
    specs = json.load(open(f, encoding="utf-8"))["trusses"]
    for spec in specs:       # axis is in world x, z (the pilot grid); the tiled build shifts it into the tile grid
        spec["axis"] = [[x - C.GX0, z - C.GZ0] for x, z in spec["axis"]]
    return specs


def _truss_frame(spec):
    p, q = np.array(spec["axis"][0], float), np.array(spec["axis"][1], float)
    u = (q - p) / np.linalg.norm(q - p)
    n = np.array([-u[1], u[0]])
    st = np.array(spec["stations"], float)

    def pt(sv, side):
        lat = np.interp(sv, st, spec["left"] if side < 0 else spec["right"])
        return p + u * sv + n * lat
    return pt


def apply_photo_trusses(bridges):
    """Replace the outline of bridges that have a photo-measured truss (deck = truss plan)."""
    for spec in load_photo_trusses():
        pt = _truss_frame(spec)
        s0, s1 = spec["truss_s"]
        ss = np.linspace(s0 - 1.5, s1 + 1.5, 60)
        outline = Polygon([pt(v, -1) for v in ss] + [pt(v, 1) for v in ss[::-1]]).buffer(0)
        best = max(bridges, key=lambda b: b.poly.intersection(outline).area, default=None)
        if best is None or best.poly.intersection(outline).area < 0.2 * outline.area:
            continue
        best.poly = outline
        best.structure = "photo-truss"
        best.photo = spec
        best.name = spec["name"] if best.name == "-" else f"{spec['name']} ({best.name})"


def build_photo_truss(spec, ctx, xs, zs, yfull):
    """Box truss: side trusses on the measured left/right chords (verticals at the panel points,
    alternating diagonals), top cross-members and X-bracing between panel points."""
    from scipy.spatial import cKDTree
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    col = P(spec["color"])
    ht = int(spec["height"])
    pt = _truss_frame(spec)
    tree = cKDTree(np.c_[xs + 0.5, zs + 0.5])

    def ydeck(xy):
        return int(yfull[tree.query(xy)[1]])

    def put(x, z, y):
        if 0 <= x < W and 0 <= z < D and 0 <= y < H:
            G[x, z, y] = col

    def seg(a, b):                      # a, b: (x, z, y) with x, z in metres
        for x, z, y in line3d((a[0] - 0.5, a[1] - 0.5, a[2]), (b[0] - 0.5, b[1] - 0.5, b[2])):
            put(x, z, y)

    panels = spec["panels"]
    for side in (-1, 1):
        for sv in np.arange(panels[0], panels[-1] + 0.01, 0.3):
            x, z = pt(sv, side)
            yd = ydeck((x, z))
            put(int(x), int(z), yd + 1)
            put(int(x), int(z), yd + ht)
        for i, sv in enumerate(panels):
            a = pt(sv, side)
            ya = ydeck(a)
            seg((a[0], a[1], ya + 1), (a[0], a[1], ya + ht))
            if i + 1 < len(panels):
                b = pt(panels[i + 1], side)
                yb = ydeck(b)
                if i % 2 == 0:
                    seg((a[0], a[1], ya + 1), (b[0], b[1], yb + ht))
                else:
                    seg((a[0], a[1], ya + ht), (b[0], b[1], yb + 1))
    for i, sv in enumerate(panels):
        a, b = pt(sv, -1), pt(sv, 1)
        y = ydeck((a + b) / 2) + ht
        seg((a[0], a[1], y), (b[0], b[1], y))
        if i + 1 < len(panels):
            a2, b2 = pt(panels[i + 1], -1), pt(panels[i + 1], 1)
            y2 = ydeck((a2 + b2) / 2) + ht
            seg((a[0], a[1], y), (b2[0], b2[1], y2))
            seg((b[0], b[1], y), (a2[0], a2[1], y2))
