"""Helsinki underground: metro tunnels and stations, service, road, utility and walking tunnels, caverns.

Feature underground. Sources, depths and guesses: research.md. Geometry: tunnels.json, made by make_data.py
from OpenStreetMap plan positions and the published depths. Everything is carved out of the solid ground
below the plain map, in world coordinates only, so every tile grid gives the same blocks.

Object kinds in tunnels.json (floor block y "F": one stands on top of it):
  track    one metro track tube: bed, rails, walkway, ceiling lamps            (line, r, h)
  station  metro station cavern with platforms at platform_y and edge lines   (cavern, platform polygons)
  shaft    street stairs, ticket-hall passage and escalator shaft to a platform (line, opens at the street)
  road     service and road tunnels: road surface, centre line, lamps         (line; portals open to the sky)
  utility  utility tunnel with pipes along both walls                         (line)
  walk     pedestrian and cycle tunnel                                        (line)
  hall     Kamppi bus terminal hall with raised stop islands                  (polygon)
  parking  two-level parking cavern with pillars and bay lines                (polygon + aisles)

Rules kept by the carver:
  - only inside the data box (x 0..4599, z -1500..2299);
  - under and within 2 blocks of water nothing is carved above y 49, so at least 3 solid blocks (y 50-52)
    stay between a tunnel and the sea (the seabed is y 52);
  - elsewhere at least 1 block of ground stays over a tunnel (carving stops at ytop - 2), except at the
    real portals and entrances, which open to the street within PORTAL_LEN of their end;
  - the rock between tunnels stays as it is; tunnels get a 1-block lining of their own material.
"""
import json
import math
from pathlib import Path

import numpy as np
from scipy import ndimage

HERE = Path(__file__).resolve().parent
BOX = (0, -1500, 4600, 2300)
WET_TOP = 49            # highest carved y under / beside water
PORTAL_LEN = 70.0       # metres from a portal end where a tunnel may open to the sky
_DATA = None


def data():
    global _DATA
    if _DATA is None:
        _DATA = json.load(open(HERE / "tunnels.json", encoding="utf-8"))["objects"]
    return _DATA


# ------------------------------------------------------------------ geometry on the grid
def line_cells(line, rext, gx0, gz0, Wg, Dg):
    """Cells within rext of a polyline [[x, z, F], ...] (world). Returns dict of arrays (grid x, z, distance d,
    signed offset o (left +), chainage s, floor F, tangent tx, tz) or None. Nearest segment wins."""
    pts = np.array(line, float)
    xy = pts[:, :2]
    seglen = np.hypot(*np.diff(xy, axis=0).T)
    s0 = np.concatenate([[0], np.cumsum(seglen)])
    x0 = int(math.floor(xy[:, 0].min() - rext)) - gx0
    x1 = int(math.ceil(xy[:, 0].max() + rext)) + 1 - gx0
    z0 = int(math.floor(xy[:, 1].min() - rext)) - gz0
    z1 = int(math.ceil(xy[:, 1].max() + rext)) + 1 - gz0
    # clip to the grid and the data box
    x0, z0 = max(x0, 0, BOX[0] - gx0), max(z0, 0, BOX[1] - gz0)
    x1, z1 = min(x1, Wg, BOX[2] - gx0), min(z1, Dg, BOX[3] - gz0)
    if x0 >= x1 or z0 >= z1:
        return None
    nx, nz = x1 - x0, z1 - z0
    best = np.full((nx, nz), np.inf)
    o_ = np.zeros((nx, nz))
    s_ = np.zeros((nx, nz))
    F_ = np.zeros((nx, nz))
    tx_ = np.zeros((nx, nz))
    tz_ = np.zeros((nx, nz))
    for i in range(len(pts) - 1):
        L = seglen[i]
        if L < 1e-6:
            continue
        (ax, az), (bx, bz) = xy[i], xy[i + 1]
        sx0 = max(int(math.floor(min(ax, bx) - rext)) - gx0 - x0, 0)
        sx1 = min(int(math.ceil(max(ax, bx) + rext)) + 1 - gx0 - x0, nx)
        sz0 = max(int(math.floor(min(az, bz) - rext)) - gz0 - z0, 0)
        sz1 = min(int(math.ceil(max(az, bz) + rext)) + 1 - gz0 - z0, nz)
        if sx0 >= sx1 or sz0 >= sz1:
            continue
        cx = np.arange(sx0, sx1)[:, None] + x0 + gx0 + 0.5
        cz = np.arange(sz0, sz1)[None, :] + z0 + gz0 + 0.5
        ux, uz = (bx - ax) / L, (bz - az) / L
        t = np.clip((cx - ax) * ux + (cz - az) * uz, 0, L)
        px, pz = ax + ux * t, az + uz * t
        d = np.hypot(cx - px, cz - pz)
        o = (cx - ax) * (-uz) + (cz - az) * ux          # left of the direction of travel is +
        sub = best[sx0:sx1, sz0:sz1]
        win = d < sub
        sub[win] = d[win]
        o_[sx0:sx1, sz0:sz1][win] = np.broadcast_to(o, d.shape)[win]
        s_[sx0:sx1, sz0:sz1][win] = (s0[i] + t)[win]
        F_[sx0:sx1, sz0:sz1][win] = (pts[i, 2] + (pts[i + 1, 2] - pts[i, 2]) * t / L)[win]
        tx_[sx0:sx1, sz0:sz1][win] = ux
        tz_[sx0:sx1, sz0:sz1][win] = uz
    m = best <= rext
    if not m.any():
        return None
    ix, iz = np.nonzero(m)
    return dict(x=ix + x0, z=iz + z0, d=best[m], o=o_[m], s=s_[m], F=F_[m], tx=tx_[m], tz=tz_[m], L=float(s0[-1]))


def poly_mask(polys, gx0, gz0, Wg, Dg, grow=0):
    """Cells whose centres lie in the polygons (world), clipped to the grid and box: (x, z) grid arrays."""
    import shapely
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    g = unary_union([Polygon(p).buffer(0) for p in polys])
    if grow:
        g = g.buffer(grow, join_style=2)
    bx0, bz0, bx1, bz1 = g.bounds
    x0 = max(int(math.floor(bx0)) - gx0, 0, BOX[0] - gx0)
    z0 = max(int(math.floor(bz0)) - gz0, 0, BOX[1] - gz0)
    x1 = min(int(math.ceil(bx1)) + 1 - gx0, Wg, BOX[2] - gx0)
    z1 = min(int(math.ceil(bz1)) + 1 - gz0, Dg, BOX[3] - gz0)
    if x0 >= x1 or z0 >= z1:
        return np.zeros(0, int), np.zeros(0, int)
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    inside = shapely.contains_xy(g, X + gx0 + 0.5, Z + gz0 + 0.5)
    return X[inside], Z[inside]


def dist_to_lines(lines, wx, wz):
    """Distance from world points to a set of polylines (for small point sets)."""
    best = np.full(wx.shape, np.inf)
    for ln in lines:
        p = np.array(ln, float)[:, :2]
        for (ax, az), (bx, bz) in zip(p[:-1], p[1:]):
            L = math.hypot(bx - ax, bz - az)
            if L < 1e-6:
                continue
            ux, uz = (bx - ax) / L, (bz - az) / L
            t = np.clip((wx - ax) * ux + (wz - az) * uz, 0, L)
            best = np.minimum(best, np.hypot(wx - ax - ux * t, wz - az - uz * t))
    return best


# ------------------------------------------------------------------ build
def build(ctx):
    import config as C
    G, P, ytop, sea = ctx["G"], ctx["P"], ctx["ytop"], ctx["sea"]
    Wg, Dg, H = G.shape
    gx0, gz0 = C.GX0, C.GZ0
    name = "Helsinki underground (metro, service tunnels, caverns)"
    bmask = ctx.get("building_mask")

    B = {}

    def S(state):
        if state not in B:
            B[state] = P(state)
        return B[state]

    AIR = 0
    blocks = dict(
        andesite=S("andesite"), light_gray_concrete=S("light_gray_concrete"), polished_andesite=S("polished_andesite"),
        smooth_stone=S("smooth_stone"), stone=S("stone"), gravel=S("gravel"), gray=S("gray_concrete"),
        white=S("white_concrete"), yellow=S("yellow_concrete"), lantern=S("sea_lantern"),
        light=S("light[level=15,waterlogged=false]"), stone_bricks=S("stone_bricks"),
        slab=S("smooth_stone_slab[type=bottom,waterlogged=false]"), heat=S("orange_terracotta"),
        water_pipe=S("cyan_terracotta"), cable=S("black_concrete"), iron=S("iron_block"),
        bars=S("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"),
    )
    stairs = {f: S(f"stone_brick_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]")
              for f in ("north", "south", "east", "west")}
    rails = {sh: S(f"rail[shape={sh},waterlogged=false]") for sh in
             ("north_south", "east_west", "ascending_north", "ascending_south", "ascending_east", "ascending_west")}
    is_water = np.array([s.split("[")[0] in ("minecraft:water", "minecraft:kelp", "minecraft:seagrass")
                         for s in P.states] + [False] * 64)
    wet = ndimage.binary_dilation(sea, structure=np.ones((5, 5), bool))

    report = dict(name=name, objects={}, notes=[])
    objs = []
    # the outermost cells of the grid lack their neighbours (stairs, rails, edges, wet zone): keep them as
    # they were. They are never in a tile core, so the region files do not see this.
    EB = 4
    border = [(np.s_[:EB], G[:EB].copy()), (np.s_[Wg - EB:], G[Wg - EB:].copy())]
    zborder = [(np.s_[:EB], G[:, :EB].copy()), (np.s_[Dg - EB:], G[:, Dg - EB:].copy())]

    # ---------------------------------------------------------------- 1. cells, floors and carve tops
    for ob in data():
        k = ob["kind"]
        if k in ("station", "hall", "parking"):
            polys = ob["cavern"] if k == "station" else ob["poly"]
            x, z = poly_mask(polys, gx0, gz0, Wg, Dg)
            if not len(x):
                continue
            rx, rz = poly_mask(polys, gx0, gz0, Wg, Dg, grow=1.2)
            inner = np.zeros((Wg, Dg), bool)
            inner[x, z] = True
            ring = np.zeros((Wg, Dg), bool)
            ring[rx, rz] = True
            ring &= ~inner
            ringx, ringz = np.nonzero(ring)
            F = np.full(len(x), ob["F"], np.int32)
            top = F + (ob["h"] if k != "parking" else (ob["F_up"] - ob["F"]) + ob["h"])
            c = dict(x=x, z=z, F=F, top=top, portal=np.zeros(len(x), bool), d=np.zeros(len(x)), s=np.zeros(len(x)),
                     o=np.zeros(len(x)), tx=np.zeros(len(x)), tz=np.zeros(len(x)), ringx=ringx, ringz=ringz)
        else:
            r = ob["r"]
            lc = line_cells(ob["line"], r + 1.0, gx0, gz0, Wg, Dg)
            if lc is None:
                continue
            inn = lc["d"] <= r
            c = {kk: (v[inn] if isinstance(v, np.ndarray) else v) for kk, v in lc.items()}
            c["ringx"], c["ringz"] = lc["x"][~inn], lc["z"][~inn]
            c["ringF"] = np.floor(lc["F"][~inn] + 0.5).astype(np.int32)
            c["ringtop"] = c["ringF"] + ob["h"]
            c["rings"] = lc["s"][~inn]
            F = np.floor(c["F"] + 0.5).astype(np.int32)
            arch = (c["d"] > r - 1.0) & (r >= 2.5)
            top = F + ob["h"] - arch.astype(np.int32)
            pe = np.zeros(len(F), bool)
            if ob["portal"][0]:
                pe |= c["s"] <= PORTAL_LEN
            if ob["portal"][1]:
                pe |= c["s"] >= c["L"] - PORTAL_LEN
            c.update(F=F, top=top, portal=pe)
        yt = ytop[c["x"], c["z"]]
        w = wet[c["x"], c["z"]]
        top = c["top"].copy()
        F = c["F"]
        top = np.where(w, np.minimum(top, WET_TOP), top)
        opened = c["portal"] & (top >= yt - 1) & ~w
        if bmask is not None:
            # under a building only the first steps past its wall stay open (the real entrances are in the
            # facades); deeper down the building keeps its floor and the tunnel runs under it
            opened &= ~(bmask[c["x"], c["z"]] & (F < yt - 5))
        top = np.where(opened, yt, np.minimum(top, yt - 2))
        keep = (F <= yt) & ((top >= F + 1) | (F == yt))
        rep = dict(kind=k, cells=0)
        rep["clipped_wet"] = int((w & (F + 1 > WET_TOP)).sum())
        rep["low_cover"] = int((~opened & (c["top"] > yt - 2) & keep).sum())
        for kk in ("x", "z", "F", "d", "s", "o", "tx", "tz", "portal"):
            c[kk] = c[kk][keep]
        c["top"], c["open"] = top[keep], opened[keep]
        if not len(c["x"]):
            continue
        rep["cells"] = int(len(c["x"]))
        rep["open_cells"] = int(c["open"].sum())
        if bmask is not None and rep["open_cells"]:
            rep["open_in_buildings"] = int(bmask[c["x"][c["open"]], c["z"][c["open"]]].sum())
        wx, wz = c["x"] + gx0, c["z"] + gz0
        rep["box"] = [int(wx.min()), int(wz.min()), int(wx.max()) + 1, int(wz.max()) + 1]
        rep["y"] = [int(c["F"].min()), int(c["top"].max())]
        report["objects"][ob["id"]] = rep
        objs.append((ob, c))

    def solid(x, z, y):
        g = G[x, z, y]
        return (g != AIR) & ~is_water[g]

    # ---------------------------------------------------------------- 2. lining (only replaces solid ground)
    LINING = {n: S(n) for n in ("andesite", "light_gray_concrete", "polished_andesite", "smooth_stone")}
    for ob, c in objs:
        lin = LINING.get(ob.get("lining", "andesite"), blocks["andesite"])
        x, z, F, top = c["x"], c["z"], c["F"], c["top"]
        yt = ytop[x, z]
        # floor base and ceiling
        for yy, ok in ((F, np.ones(len(x), bool)), (top + 1, ~c["open"] & (top + 1 <= yt - 1))):
            ok = ok & (yy >= 1) & (yy < H)
            m = ok & solid(x, z, np.clip(yy, 0, H - 1))
            G[x[m], z[m], yy[m]] = lin
        # walls
        if "ringF" in c:
            rx, rz, rF, rtop = c["ringx"], c["ringz"], c["ringF"], c["ringtop"]
        else:
            rx, rz = c["ringx"], c["ringz"]
            rF = np.full(len(rx), int(c["F"].min()), np.int32)
            rtop = np.full(len(rx), int(c["top"].max()) + 1, np.int32)
        if len(rx):
            ryt = ytop[rx, rz]
            rw = wet[rx, rz]
            hi = np.where(rw, np.minimum(rtop + 1, WET_TOP + 1), np.minimum(rtop + 1, ryt - 1))
            for k in range(0, int((hi - rF).max()) + 1 if len(hi) else 0):
                yy = rF + k
                m = (yy <= hi) & (yy >= 1)
                m &= solid(rx, rz, np.clip(yy, 0, H - 1))
                G[rx[m], rz[m], yy[m]] = lin

    # ---------------------------------------------------------------- 3. carve
    carved = 0
    for ob, c in objs:
        x, z, F, top = c["x"], c["z"], c["F"], c["top"]
        for k in range(1, int((top - F).max()) + 1):
            m = F + k <= top
            G[x[m], z[m], F[m] + k] = AIR
            carved += int(m.sum())

    # ---------------------------------------------------------------- 4. furnish
    road_floor = np.full((Wg, Dg), 10 ** 6, np.int32)       # lowest road/ramp floor per column (parking slab holes)
    for ob, c in objs:
        if ob["kind"] in ("road", "walk", "shaft"):
            np.minimum.at(road_floor, (c["x"], c["z"]), c["F"])

    def put_stairs(c, floor_block, center_only=None):
        """Floor blocks; where the floor rises by one toward a 4-neighbour of the same object, a stair."""
        x, z, F = c["x"], c["z"], c["F"]
        G[x, z, F] = floor_block
        idx = np.full((Wg, Dg), -10 ** 6, np.int32)
        idx[x, z] = F
        sel = np.ones(len(x), bool) if center_only is None else center_only
        for dx, dz, f in ((1, 0, "east"), (-1, 0, "west"), (0, 1, "south"), (0, -1, "north")):
            nx_, nz_ = np.clip(x + dx, 0, Wg - 1), np.clip(z + dz, 0, Dg - 1)
            up = (idx[nx_, nz_] == F + 1) & sel
            # prefer the direction of travel: only where this axis is the dominant one of the tangent
            if dx:
                up &= np.abs(c["tx"]) >= np.abs(c["tz"]) - 0.05
            else:
                up &= np.abs(c["tz"]) >= np.abs(c["tx"]) - 0.05
            up &= G[x, z, np.clip(F + 1, 0, H - 1)] == AIR
            G[x[up], z[up], F[up] + 1] = stairs[f]

    def lamps(c, every, light_y=None):
        """Sea lanterns in the ceiling along the centre line, every `every` metres."""
        m = (c["d"] < 0.71) & (np.mod(c["s"], every) < 1.0) & ~c["open"]
        x, z, t = c["x"][m], c["z"][m], c["top"][m] + 1
        ok = t <= ytop[x, z] - 1
        G[x[ok], z[ok], t[ok]] = blocks["lantern"]
        if light_y is not None:
            yy = c["F"][m] + light_y
            G[x, z, yy] = np.where(G[x, z, yy] == AIR, blocks["light"], G[x, z, yy])

    def railings(ob, c):
        """Iron bars along the sides of an opening to the street, not across its mouth."""
        if not c["open"].any() or "ringx" not in c:
            return
        op = np.zeros((Wg, Dg), bool)
        op[c["x"][c["open"]], c["z"][c["open"]]] = True
        near = ndimage.binary_dilation(op, structure=np.ones((3, 3), bool))
        rx, rz = c["ringx"], c["ringz"]
        rs = c.get("rings", np.zeros(len(rx)))
        mouth = np.zeros(len(rx), bool)
        if ob["portal"][0]:
            mouth |= rs < 2.0
        if ob["portal"][1]:
            mouth |= rs > c["L"] - 2.0
        m = near[rx, rz] & ~mouth & ~op[rx, rz]
        yy = ytop[rx[m], rz[m]] + 1
        ok = (yy < H) & (G[rx[m], rz[m], np.clip(yy, 0, H - 1)] == AIR)
        if bmask is not None:
            ok &= ~bmask[rx[m], rz[m]]
        G[rx[m][ok], rz[m][ok], yy[ok]] = blocks["bars"]

    order = {"station": 0, "parking": 1, "hall": 2, "track": 3, "road": 4, "utility": 5, "walk": 6, "shaft": 7}
    for ob, c in sorted(objs, key=lambda oc: order[oc[0]["kind"]]):
        k = ob["kind"]
        x, z, F, top = c["x"], c["z"], c["F"], c["top"]
        wx, wz = x + gx0, z + gz0
        if k == "station":
            G[x, z, F] = blocks["smooth_stone"]
            px, pz = poly_mask(ob["platform"], gx0, gz0, Wg, Dg)
            inc = np.zeros((Wg, Dg), bool)
            inc[x, z] = True
            pm = np.zeros((Wg, Dg), bool)
            pm[px, pz] = True
            pm &= inc
            px, pz = np.nonzero(pm)
            yp = ob["platform_y"]
            for y in range(ob["F"] + 1, yp):
                G[px, pz, y] = blocks["stone_bricks"]
            G[px, pz, yp] = blocks["polished_andesite"]
            edge = np.zeros_like(pm)
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nb = np.roll(np.roll(inc & ~pm, -dx, axis=0), -dz, axis=1)
                edge |= pm & nb
            ex, ez = np.nonzero(edge)
            G[ex, ez, yp] = blocks["yellow"]
            # ceiling lanterns every 5 m and lights above the platform every 6 m
            m = (np.mod(wx, 5) == 2) & (np.mod(wz, 5) == 2)
            t = top[m] + 1
            ok = t <= ytop[x[m], z[m]] - 1
            G[x[m][ok], z[m][ok], t[ok]] = blocks["lantern"]
            lm = pm[x, z] & (np.mod(wx, 6) == 0) & (np.mod(wz, 6) == 0)
            G[x[lm], z[lm], yp + 4] = blocks["light"]
        elif k == "hall":
            G[x, z, F] = blocks["gray"]
            st = np.array(ob["stops"])
            dd = dist_to_lines([[p, p] for p in st.tolist()], wx + 0.5, wz + 0.5) if len(st) else np.full(len(x), 9.0)
            isl = dd < 1.6
            G[x[isl], z[isl], F[isl] + 1] = blocks["slab"]
            m = (np.mod(wx, 6) == 0) & (np.mod(wz, 6) == 0)
            G[x[m], z[m], F[m] + 3] = blocks["light"]
            t = top + 1
            lm = (np.mod(wx, 8) == 4) & (np.mod(wz, 4) == 0) & (t <= ytop[x, z] - 1)
            G[x[lm], z[lm], t[lm]] = blocks["lantern"]
        elif k == "parking":
            Fl, Fu, h = ob["F"], ob["F_up"], ob["h"]
            up, lo = ob["aisles"]
            du = dist_to_lines([up], wx + 0.5, wz + 0.5)
            dl = dist_to_lines([lo], wx + 0.5, wz + 0.5)
            G[x, z, Fl] = blocks["gray"]
            hole = road_floor[x, z] < Fu
            sl = ~hole
            G[x[sl], z[sl], Fu] = blocks["smooth_stone"]
            for lvl, dist in ((Fl, dl), (Fu, du)):
                bay = (dist > 3.2) & (np.mod(wx, 3) == 0) & ((lvl == Fl) | sl)
                G[x[bay], z[bay], lvl] = blocks["white"]
                lm = (np.mod(wx, 6) == 3) & (np.mod(wz, 6) == 3) & ((lvl == Fl) | sl)
                G[x[lm], z[lm], lvl + 3 - (lvl == Fl)] = blocks["light"]
            pil = (np.mod(wx, 8) == 0) & (np.mod(wz, 8) == 0) & (du > 3.5) & (dl > 3.5) & ~hole
            for y in range(Fl + 1, Fu + h + 1):
                G[x[pil], z[pil], y] = np.where(y == Fu, blocks["smooth_stone"], blocks["light_gray_concrete"])
        elif k == "track":
            bed = c["d"] <= 1.6
            G[x, z, F] = np.where(bed, blocks["gravel"], blocks["smooth_stone"])
            rl = c["d"] < 0.55
            rx_, rz_, rF = x[rl], z[rl], F[rl]
            ew = np.abs(c["tx"][rl]) >= np.abs(c["tz"][rl])
            shape = np.where(ew, rails["east_west"], rails["north_south"])
            idx = np.full((Wg, Dg), -10 ** 6, np.int32)
            idx[rx_, rz_] = rF
            for dx, dz, sh in ((1, 0, "ascending_east"), (-1, 0, "ascending_west"),
                               (0, 1, "ascending_south"), (0, -1, "ascending_north")):
                nb = idx[np.clip(rx_ + dx, 0, Wg - 1), np.clip(rz_ + dz, 0, Dg - 1)] == rF + 1
                shape = np.where(nb & (ew == bool(dx)), rails[sh], shape)
            free = G[rx_, rz_, rF + 1] == AIR
            G[rx_[free], rz_[free], rF[free] + 1] = shape[free]
            lamps(c, 16)
        elif k in ("road", "walk", "shaft"):
            floor = {"road": blocks["gray"], "walk": blocks["polished_andesite"], "shaft": blocks["polished_andesite"]}[k]
            put_stairs(c, floor)
            if k == "road" and ob["r"] >= 3.5:
                cl = (c["d"] < 0.5) & (np.mod(c["s"], 6) < 3) & (G[x, z, F + 1] == AIR)
                G[x[cl], z[cl], F[cl]] = blocks["white"]
            if k == "walk":
                cyc = (c["o"] < 0) & (G[x, z, F] == floor)
                G[x[cyc], z[cyc], F[cyc]] = blocks["gray"]
            lamps(c, {"road": 12, "walk": 8, "shaft": 6}[k], light_y=3)
            railings(ob, c)
        elif k == "utility":
            put_stairs(c, blocks["smooth_stone"], center_only=c["d"] < 1.0)
            side = c["d"] >= 1.0
            for dy, pos, neg in ((1, blocks["light_gray_concrete"], blocks["water_pipe"]),
                                 (2, blocks["heat"], blocks["water_pipe"]),
                                 (3, blocks["cable"], blocks["cable"])):
                m = side & (F + dy <= top)
                G[x[m], z[m], F[m] + dy] = np.where(c["o"][m] > 0, pos, neg)
            lamps(c, 10, light_y=2)
            railings(ob, c)
    for sl, v in border:
        G[sl] = v
    for sl, v in zborder:
        G[:, sl] = v
    report["carved_blocks"] = carved
    if not objs:
        report["notes"].append("outside this tile grid")
    return report
