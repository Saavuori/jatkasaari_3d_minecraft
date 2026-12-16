"""Shared builder for the hand-modelled Hitas apartment blocks (landmark_hitas_<name>.py).

Same approach as landmark_naurunkatu1.py, made data-driven so the three Hitas modules only hold their
measured data. A building module ("spec") defines, in its own local frame (metres, a and b axes):

    NAME, _O (EPSG:3879 origin), _U, _V (unit vectors of +a and +b in E/N), GB (ground-floor slab y)
    MASSES      list of dict(name, poly=[(a, b), ...], n=storeys, gb=GB, s0=4 (ground storey blocks),
                s=3 (upper storey blocks), mat=facade block, roof=..., solar=bool, top=parapet block)
    PATCHES     list of (mass|None, side|None, t0, t1, k0, k1, block): facade tone patches (first match wins)
    OPENINGS    {(mass|None, side): [(t0, t1, kind, storeys|None), ...]}
    RECESSES    glazed or open loggias cut into the mass; BALCONIES cantilevered or glazed balconies
    CORES       stair cores (switchback stone-brick stairs to a roof hatch) and ground-floor lobbies
    PARTITIONS  interior walls as segments [(a, b), (a, b)] with doorways, optionally per storey
    SITE        dict(clear=[polygons], yard=[polygons], cut=[polygons], margin=m, ground=y,
                ground_fn=f(ctx) -> int array of per-cell ground levels (optional, sloping sites))
    OWN_IDS     building-register ids of the building itself (their generic copies are cleared)
    extra(ctx)  optional: anything special (roof terraces, playgrounds, ...), called last

Sides: an edge of a mass polygon parallel to the b axis is "a0" (outward normal -a) or "a1" (+a); parallel
to a: "b0" / "b1"; any other edge "e<i>" (i = vertex index). The facade coordinate t is b on a-sides,
a on b-sides, and the projection onto the edge direction (pointing to +a / +b) on skewed edges, so it is
an absolute coordinate of the frame. Storey k = 0 is the ground storey, k = n the roof slab.

Geometry runs through config.E0/N0 (shifted by set_grid), world-position patterns add config.GX0/GZ0, so a
building comes out identical in every tile whose grid holds it whole; a tile that holds it only in part
is left untouched (all or nothing). Every block state used is already in the deployed palette unless the
module says otherwise.
"""
import json
import zlib

import numpy as np

import config as C

AIR = 0
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
BARS0 = "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"
SLAB_TOP = "smooth_stone_slab[type=top,waterlogged=false]"
SLAB_BOT = "smooth_stone_slab[type=bottom,waterlogged=false]"
LIGHT = "light[level=13,waterlogged=false]"
DOOR = "oak_door[facing={f},half={h},hinge=left,open=false,powered=false]"
STAIR = "stone_brick_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
FENCE0 = "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
LAMP_POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
LEAVES = "{k}_leaves[distance=1,persistent=true,waterlogged=false]"
FLOOR = "birch_planks"
INWALL = "white_concrete"
CORE_FLOOR = "polished_andesite"


# ------------------------------------------------------------------ frame helpers
def frame(o_en, toward_en, flip=False):
    """Origin and unit vectors: +a from o toward `toward`, +b = +a turned clockwise (flip: counter-cw)."""
    o = np.asarray(o_en, float)
    u = np.asarray(toward_en, float) - o
    u /= np.linalg.norm(u)
    v = np.array([u[1], -u[0]])
    return o, u, (-v if flip else v)


def world_to_en(x, z):
    return np.array([C.WORLD_E0 + x, C.WORLD_N0 - z], float)


def to_local(S, e, n):
    d = np.array([e, n], float) - S._O
    return float(d @ S._U), float(d @ S._V)


def poly_local(S, pts_world):
    """World (x, z) block coordinates (as printed from the register) -> local polygon."""
    return [tuple(round(v, 2) for v in to_local(S, *world_to_en(x, z))) for x, z in pts_world]


def rect(a0, a1, b0, b1):
    return [(a0, b0), (a1, b0), (a1, b1), (a0, b1)]


def h01(*k):
    return (zlib.crc32(repr(k).encode()) & 0xFFFF) / 0xFFFF


def in_poly(a, b, poly):
    inside = np.zeros(np.shape(a), bool)
    n = len(poly)
    for i in range(n):
        (a1, b1), (a2, b2) = poly[i], poly[(i + 1) % n]
        cond = (b1 > b) != (b2 > b)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (a2 - a1) * (b - b1) / (b2 - b1 + 1e-12) + a1
        inside ^= cond & (a < at)
    return inside


def dist_polyline(a, b, pts):
    d = np.full(np.shape(a), 1e9)
    if len(pts) == 1:
        return np.hypot(a - pts[0][0], b - pts[0][1])
    for (a1, b1), (a2, b2) in zip(pts[:-1], pts[1:]):
        va, vb = a2 - a1, b2 - b1
        t = np.clip(((a - a1) * va + (b - b1) * vb) / (va * va + vb * vb), 0, 1)
        d = np.minimum(d, np.hypot(a - (a1 + t * va), b - (b1 + t * vb)))
    return d


def levels(m):
    """Slab offsets above the mass base for its n storeys; the last one is the roof slab."""
    hs = m.get("hs") or ([m.get("s0", 4)] + [m.get("s", 3)] * (m["n"] - 1))
    out = [0]
    for h in hs:
        out.append(out[-1] + h)
    return out


def edges(poly):
    """Edges of a polygon: list of dict(p0, p1, dir, nrm (outward), side, len)."""
    P = [np.array(p, float) for p in poly]
    n = len(P)
    area = sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n)) / 2
    out = []
    for i in range(n):
        p0, p1 = P[i], P[(i + 1) % n]
        d = p1 - p0
        L = np.linalg.norm(d)
        if L < 1e-6:
            continue
        d = d / L
        nrm = np.array([d[1], -d[0]]) if area > 0 else np.array([-d[1], d[0]])
        if abs(nrm[0]) > 0.999:
            side = "a1" if nrm[0] > 0 else "a0"
        elif abs(nrm[1]) > 0.999:
            side = "b1" if nrm[1] > 0 else "b0"
        else:
            side = f"e{i}"
        dpos = d if (d[np.argmax(np.abs(d))] > 0) else -d
        out.append(dict(p0=p0, p1=p1, dir=d, dpos=dpos, nrm=nrm, side=side, len=L))
    return out


def t_of(e, a, b):
    """Facade coordinate along edge e (absolute: b on a-sides, a on b-sides)."""
    if e["side"][0] == "a" and len(e["side"]) == 2:
        return b
    if e["side"][0] == "b" and len(e["side"]) == 2:
        return a
    return a * e["dpos"][0] + b * e["dpos"][1]


# ------------------------------------------------------------------ building register (neighbours)
_REG = {}


def register_polys():
    if "polys" not in _REG:
        feats = json.load(open(C.RAW / "Rakennukset_alue_rekisteritiedot.json", encoding="utf-8"))["features"]
        polys = []
        for f in feats:
            g = f["geometry"]
            rings = [p[0] for p in g["coordinates"]] if g["type"] == "MultiPolygon" else [g["coordinates"][0]]
            for r in rings:
                polys.append((f["properties"].get("id"), np.asarray(r, float)[:, :2]))
        _REG["polys"] = polys
    return _REG["polys"]


# ------------------------------------------------------------------ context
class Ctx:
    """Everything the shared steps and a module's extra() need."""

    def __init__(self, S, G, P, ytop):
        self.S, self.G, self.P, self.ytop = S, G, P, ytop
        self.ids = {}

    def bid(self, s):
        if s not in self.ids:
            self.ids[s] = self.P(s)
        return self.ids[s]

    # local <-> grid (sub-grid coordinates)
    def local(self, x, z):
        S = self.S
        e = C.E0 + np.asarray(x) + 0.5 - S._O[0]
        n = C.N0 - (np.asarray(z) + 0.5) - S._O[1]
        return e * S._U[0] + n * S._U[1], e * S._V[0] + n * S._V[1]

    def grid(self, a, b):
        S = self.S
        e = S._O[0] + a * S._U[0] + b * S._V[0]
        n = S._O[1] + a * S._U[1] + b * S._V[1]
        return int(np.floor(e - C.E0)) - self.x0, int(np.floor(C.N0 - n)) - self.z0

    def gdir(self, da, db):
        """Local direction -> grid unit vector (dx, dz) along the closest world axis."""
        S = self.S
        de = da * S._U[0] + db * S._V[0]
        dn = da * S._U[1] + db * S._V[1]
        return (int(np.sign(de)), 0) if abs(de) >= abs(dn) else (0, int(-np.sign(dn)))

    def ldir(self, dx, dz):
        """Grid direction -> local (da, db)."""
        S = self.S
        de, dn = dx, -dz
        return de * S._U[0] + dn * S._U[1], de * S._V[0] + dn * S._V[1]

    def gy_at(self, a, b):
        """Ground level at local (a, b) (SITE ground or ground_fn)."""
        x, z = self.grid(a, b)
        if self.inside(x, z):
            return int(self.gmap[x, z])
        return int(self.ground)

    def inside(self, x, z):
        return 0 <= x < self.nx and 0 <= z < self.nz

    def put(self, a, b, y, state, only_air=True, mask=None):
        x, z = self.grid(a, b)
        if self.inside(x, z) and (mask is None or mask[x, z]) and (not only_air or self.sub[x, z, y] == AIR):
            self.sub[x, z, y] = self.bid(state)
            return True
        return False


# ------------------------------------------------------------------ main entry
def build(S, G, P, ytop):
    W, D, H = G.shape
    ctx = Ctx(S, G, P, ytop)
    # site extent: masses + margin + site polygons
    margin = S.SITE.get("margin", 3.0)
    pts = [p for m in S.MASSES for p in m["poly"]] + [p for k in ("clear", "yard", "cut") for poly in
                                                       S.SITE.get(k, []) for p in poly]
    ramp = S.SITE.get("ramp", 0.0)
    pad = margin + 4 + ramp
    amin, amax = min(p[0] for p in pts) - pad, max(p[0] for p in pts) + pad
    bmin, bmax = min(p[1] for p in pts) - pad, max(p[1] for p in pts) + pad
    ctx.x0 = ctx.z0 = 0
    corners = [ctx.grid(a, b) for a in (amin, amax) for b in (bmin, bmax)]
    x0, x1 = min(c[0] for c in corners), max(c[0] for c in corners) + 1
    z0, z1 = min(c[1] for c in corners), max(c[1] for c in corners) + 1
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return dict(name=S.NAME, notes=["outside this tile grid"])
    ctx.x0, ctx.z0, ctx.nx, ctx.nz = x0, z0, x1 - x0, z1 - z0
    sub = ctx.sub = G[x0:x1, z0:z1]
    gx, gz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    A, B = ctx.local(gx, gz)
    ctx.A, ctx.B = A, B
    nx, nz = gx.shape

    # masses
    M = S.MASSES
    MI = {m["name"]: i for i, m in enumerate(M)}
    ctx.MI = MI
    mid = np.full((nx, nz), -1, np.int16)
    for i, m in enumerate(M):
        mid[in_poly(A, B, m["poly"]) & (mid < 0)] = i
    bld = mid >= 0
    LV = [levels(m) for m in M]
    GBm = np.array([m.get("gb", S.GB) for m in M])
    top = np.where(bld, (GBm + np.array([lv[-1] for lv in LV]))[np.maximum(mid, 0)], -1)
    base = np.where(bld, GBm[np.maximum(mid, 0)], -1)
    EDG = [edges(m["poly"]) for m in M]
    ctx.mid, ctx.bld, ctx.top, ctx.base, ctx.LV, ctx.EDG = mid, bld, top, base, LV, EDG

    # neighbours from the building register: never touched
    protect = np.zeros((nx, nz), bool)
    own = set(getattr(S, "OWN_IDS", ()))
    ownm = np.zeros((nx, nz), bool)
    e_lo, e_hi = C.E0 + x0 - 2, C.E0 + x1 + 2
    n_lo, n_hi = C.N0 - z1 - 2, C.N0 - z0 + 2
    for rid, r in register_polys():
        if r[:, 0].max() < e_lo or r[:, 0].min() > e_hi or r[:, 1].max() < n_lo or r[:, 1].min() > n_hi:
            continue
        loc = [((e - S._O[0]) * S._U[0] + (n - S._O[1]) * S._U[1],
                (e - S._O[0]) * S._V[0] + (n - S._O[1]) * S._V[1]) for e, n in r]
        if rid in own:
            ownm |= in_poly(A, B, loc)
        else:
            protect |= in_poly(A, B, loc)
    # a 1-cell ring around neighbours stays too (their walls are rasterised a little wider)
    ring = protect.copy()
    for dx, dz in NB4:
        ring |= np.roll(np.roll(protect, dx, 0), dz, 1)
    protect = ring & ~bld
    ctx.protect = protect

    yard = np.zeros((nx, nz), bool)
    for poly in S.SITE.get("yard", []):
        yard |= in_poly(A, B, poly)
    yard &= ~bld & ~protect
    clear_extra = np.zeros((nx, nz), bool)
    for poly in S.SITE.get("clear", []):
        clear_extra |= in_poly(A, B, poly)
    cut = np.zeros((nx, nz), bool)
    dcut = np.full((nx, nz), 1e9)
    for poly in S.SITE.get("cut", []):
        cut |= in_poly(A, B, poly)
        dcut = np.minimum(dcut, dist_poly(A, B, poly))
    cut &= ~protect
    near = np.zeros((nx, nz), bool)
    for m in M:
        aa = [p[0] for p in m["poly"]]
        bb = [p[1] for p in m["poly"]]
        near |= in_poly(A, B, m["poly"]) | (
            (A >= min(aa) - margin) & (A < max(aa) + margin) & (B >= min(bb) - margin) & (B < max(bb) + margin)
            & (dist_poly(A, B, m["poly"]) < margin))
    ctx.yard = yard
    gy = S.SITE.get("ground", S.GB)
    ctx.ground = gy
    # per-cell ground level (SITE["ground_fn"](ctx) -> int array (nx, nz)); default: flat at `ground`
    ctx.ytop_sub = ytop[x0:x1, z0:z1]
    gfn = S.SITE.get("ground_fn")
    gmap = np.full((nx, nz), gy, int) if gfn is None else np.asarray(gfn(ctx), int)
    ctx.gmap = gmap

    # ---------------------------------------------------------- 1. clear
    # terrain heaps of the 2021 DEM in the cut zone are lowered to the ground level (the top block moves
    # down with it), and a ramp of width SITE["ramp"] around the zone eases them back to the old surface
    slope = S.SITE.get("slope", 0.8)
    for x, z in zip(*np.nonzero(~cut & ~protect & ~bld & (dcut < ramp))):
        yt = int(ytop[x + x0, z + z0])
        cap = int(gmap[x, z]) + int(dcut[x, z] * slope)
        if yt > cap:
            col = sub[x, z]
            topb = col[yt]
            col[cap + 1:] = AIR
            col[cap] = topb
    clear = (bld | near | yard | clear_extra | ownm | cut) & ~protect
    for x, z in zip(*np.nonzero(clear)):
        col = sub[x, z]
        yt = int(ytop[x + x0, z + z0])
        gy = int(gmap[x, z])
        if bld[x, z]:
            g = int(base[x, z])
            col[min(yt, g) + 1:] = AIR
            if yt < g:
                col[yt + 1:g + 1] = ctx.bid("dirt")
            col[g] = ctx.bid(S.SITE.get("plinth", "stone"))
        elif yard[x, z] or cut[x, z] or clear_extra[x, z] or ownm[x, z]:
            sub_top = col[yt]
            if cut[x, z] and not (yard[x, z] or clear_extra[x, z] or ownm[x, z]):
                col[max(yt, gy) + 1:] = AIR               # streets are only lowered, never raised
                if yt > gy:
                    col[gy + 1:] = AIR
                    col[gy] = sub_top
                continue
            col[gy + 1:] = AIR
            if yt < gy:
                col[yt + 1:gy + 1] = ctx.bid("dirt")
            if yt > gy or ownm[x, z] or clear_extra[x, z]:
                col[gy] = ctx.bid(S.SITE.get("cut_surface", "polished_andesite"))
        else:
            col[yt + 1:] = AIR
            if yt > gy + 1:                       # terrain heaps (2021 DEM) next to the walls: level them
                col[gy + 1:] = AIR
                col[gy] = ctx.bid(S.SITE.get("cut_surface", "polished_andesite"))

    # ---------------------------------------------------------- 2. shell
    shell(ctx)
    # ---------------------------------------------------------- 3. loggias, partitions, cores, doors
    recesses(ctx)
    partitions(ctx)
    stairs_at = cores(ctx)
    stairs_at.update(ladders(ctx))
    doors(ctx)
    # ---------------------------------------------------------- 4. balconies, bars, roof, yard
    balconies(ctx)
    connect_bars(ctx)
    roofs(ctx)
    if getattr(S, "YARD", None):
        surfaces(ctx, S.YARD)
    if hasattr(S, "extra"):
        S.extra(ctx)
    connect_bars(ctx)
    return dict(name=S.NAME, grid_box=(int(x0), int(z0), int(x1), int(z1)),
                world_box=(int(x0 + C.GX0), int(z0 + C.GZ0), int(x1 + C.GX0), int(z1 + C.GZ0)),
                floor_y=int(S.GB), top_y=int(top.max()), stairs=stairs_at, palette_new=len(ctx.ids))


def dist_poly(a, b, poly):
    return dist_polyline(a, b, list(poly) + [poly[0]])


# ------------------------------------------------------------------ shell
def mat_at(S, mname, side, t, k):
    for (m, s, t0, t1, k0, k1, blk) in getattr(S, "PATCHES", ()):
        if (m is None or m == mname) and (s is None or s == side) and t0 <= t < t1 and k0 <= k < k1:
            return blk
    m = S.MASSES[S._MI[mname]] if hasattr(S, "_MI") else next(mm for mm in S.MASSES if mm["name"] == mname)
    by_side = m.get("side_mat", {})
    return by_side.get(side, m["mat"])


def openings_for(S, mname, side):
    O = S.OPENINGS
    return O.get((mname, side), []) + O.get((None, side), [])


def pick_edge(ctx, i, a, b, exposed):
    """Facade edge of mass i for a cell at (a, b) exposed towards the grid directions `exposed`."""
    best, bd = None, 1e9
    for e in ctx.EDG[i]:
        # distance to the segment
        p = np.array([a, b]) - e["p0"]
        t = np.clip(p @ e["dir"], 0, e["len"])
        d = np.linalg.norm(p - t * e["dir"])
        score = d
        if exposed:
            al = max(np.dot(ctx.ldir(*dd), e["nrm"]) for dd in exposed)
            score += 0 if al > 0.35 else 3.0
        if score < bd:
            bd, best = score, e
    return best


def shell(ctx):
    S, sub, A, B = ctx.S, ctx.sub, ctx.A, ctx.B
    S._MI = ctx.MI
    mid, bld, top, base = ctx.mid, ctx.bld, ctx.top, ctx.base
    nx, nz = ctx.nx, ctx.nz
    glass = ctx.bid("glass")
    light = ctx.bid(LIGHT)
    floor = ctx.bid(getattr(S, "FLOOR", FLOOR))
    ctx.door_cells = []
    ctx.bars = []

    def solid(x, z, y):
        if not (0 <= x < nx and 0 <= z < nz) or not bld[x, z]:
            return False
        return base[x, z] <= y <= top[x, z]
    ctx.solid = solid

    for x, z in zip(*np.nonzero(bld)):
        i = int(mid[x, z])
        m = S.MASSES[i]
        lv = ctx.LV[i]
        n = m["n"]
        g = int(base[x, z])
        a, b = float(A[x, z]), float(B[x, z])
        col = sub[x, z]
        ytopc = int(top[x, z])
        roofb = ctx.bid(m.get("roof", "gray_concrete"))
        wx, wz = x + ctx.x0 + C.GX0, z + ctx.z0 + C.GZ0
        cache = {}
        for y in range(g, ytopc + 1):
            rel_y = y - g
            k = max(j for j in range(len(lv)) if lv[j] <= rel_y)
            rel = rel_y - lv[k]
            exposed = [d for d in NB4 if not solid(x + d[0], z + d[1], y)]
            if not exposed:
                if rel == 0:
                    col[y] = roofb if k == n else floor
                continue
            key = tuple(exposed)
            if key not in cache:
                cache[key] = pick_edge(ctx, i, a, b, exposed)
            e = cache[key]
            side = e["side"]
            t = t_of(e, a, b)
            col[y] = ctx.bid(mat_at(S, m["name"], side, t, k))
            if k == n:
                continue
            hs = lv[k + 1] - lv[k]
            for (t0, t1, kind, st) in openings_for(S, m["name"], side):
                if not (t0 <= t <= t1) or (st is not None and k not in st):
                    continue
                if kind == "door":
                    if rel in (1, 2):
                        ctx.door_cells.append((x, z, y, rel, exposed, e, t, (t0 + t1) / 2))
                        col[y] = glass
                    elif rel >= 3 and rel < hs:
                        col[y] = glass
                elif kind in ("tall", "shop"):
                    if 1 <= rel <= hs - 1:
                        col[y] = glass
                elif kind == "win":
                    if 1 <= rel <= min(2, hs - 1):
                        col[y] = glass
                elif kind == "high":
                    if rel == hs - 1:
                        col[y] = glass
                elif kind == "dark":
                    if 1 <= rel <= min(2, hs - 1):
                        col[y] = ctx.bid("black_stained_glass")
                elif kind == "french":                       # floor-to-ceiling window with a bar rail
                    if 1 <= rel <= hs - 1:
                        col[y] = glass
        # parapet + cap
        y = ytopc + 1
        par = int(m.get("parapet", 1))
        edge = any(not solid(x + d[0], z + d[1], y - 1) or (0 <= x + d[0] < nx and 0 <= z + d[1] < nz and
                   bld[x + d[0], z + d[1]] and top[x + d[0], z + d[1]] < ytopc) for d in NB4)
        if edge and par > 0:
            e = pick_edge(ctx, i, a, b, [d for d in NB4 if not solid(x + d[0], z + d[1], y - 1)])
            pm = m.get("top") or mat_at(S, m["name"], e["side"], t_of(e, a, b), n)
            for j in range(par):
                col[y + j] = ctx.bid(pm)
            col[y + par] = ctx.bid(m.get("cap", SLAB_BOT))
        # ceiling lights (world pattern as in the generic builder)
        if wx % 6 == 3 and wz % 6 == 3:
            for k in range(n):
                yy = g + lv[k + 1] - 1
                if col[yy] == AIR:
                    col[yy] = light


# ------------------------------------------------------------------ loggias
def edge_for(ctx, i, side, tmid):
    """The edge of mass i on `side` whose facade-coordinate range holds tmid (masses may have two)."""
    cands = [e for e in ctx.EDG[i] if e["side"] == side]
    for e in cands:
        ta, tb = sorted((t_of(e, *e["p0"]), t_of(e, *e["p1"])))
        if ta - 0.01 <= tmid <= tb + 0.01:
            return e
    return cands[0]


def recesses(ctx):
    """dict(mass, side, t0, t1, depth, storeys, front='glazed'|'open'|'entry', floor=block, frame=block|None,
    back=block|None): loggias (rail + glazing in the facade plane, floor, back wall with balcony door and
    window; with `back` only the first 55 % of the back wall is glass) and entrance recesses ('entry':
    open front, door in the middle of the back wall). Side walls first, openings second."""
    S, sub = ctx.S, ctx.sub
    glass = ctx.bid("glass")
    jobs = []
    for r in getattr(S, "RECESSES", ()):
        i = ctx.MI[r["mass"]]
        e = edge_for(ctx, i, r["side"], (r["t0"] + r["t1"]) / 2)
        depth = r.get("depth", 1.6)
        sel = ctx.mid == i
        p_a, p_b = ctx.A - e["p0"][0], ctx.B - e["p0"][1]
        d_in = -(p_a * e["nrm"][0] + p_b * e["nrm"][1])
        tt = t_of(e, ctx.A, ctx.B)
        jobs.append((r, i, e, depth, sel & (d_in >= 0) & (d_in < depth + 1.0), d_in, tt))
    for pass_ in (0, 1):
        for r, i, e, depth, cand, d_in, tt in jobs:
            m = S.MASSES[i]
            lv = ctx.LV[i]
            st = r.get("storeys") or range(1, m["n"])
            front = r.get("front", "glazed")
            tc = (r["t0"] + r["t1"]) / 2
            for x, z in zip(*np.nonzero(cand)):
                t, d = float(tt[x, z]), float(d_in[x, z])
                inside_t = r["t0"] <= t <= r["t1"]
                beside = (r["t0"] - 0.5 <= t < r["t0"]) or (r["t1"] < t <= r["t1"] + 0.5)
                col = sub[x, z]
                g = int(ctx.base[x, z])
                for k in st:
                    yb = g + lv[k]
                    hs = lv[k + 1] - lv[k]
                    if pass_ == 0:
                        if beside and d < depth:
                            wall = ctx.bid(mat_at(S, m["name"], r["side"], t, k))
                            for yy in range(yb + 1, yb + hs):
                                col[yy] = wall
                        continue
                    if not inside_t:
                        continue
                    if d < 1.0 and front != "entry":          # front: rail + glazing (or open)
                        col[yb] = ctx.bid(r.get("floor", "smooth_stone"))
                        col[yb + 1] = ctx.bid(BARS0)
                        ctx.bars.append((x, z, yb + 1))
                        for yy in range(yb + 2, yb + hs):
                            col[yy] = glass if front == "glazed" and yy == yb + 2 else AIR
                        if r.get("frame") and hs >= 3:
                            col[yb + hs - 1] = ctx.bid(r["frame"])
                    elif d < depth:
                        col[yb] = ctx.bid(r.get("floor", "smooth_stone"))
                        for yy in range(yb + 1, yb + hs):
                            col[yy] = AIR
                    elif front == "entry":                     # back wall with the entrance door
                        wall = ctx.bid(r.get("back") or mat_at(S, m["name"], r["side"], t, k))
                        for yy in range(yb + 1, yb + hs):
                            col[yy] = wall
                        if abs(t - tc) < 0.55:
                            for rel in (1, 2):
                                ctx.door_cells.append((x, z, yb + rel, rel, [ctx.gdir(*e["nrm"])], e, t, tc))
                    else:                                       # back wall: balcony door + window
                        frac = (t - r["t0"]) / max(r["t1"] - r["t0"], 1e-6)
                        blk = glass if (not r.get("back") or frac < 0.55) else ctx.bid(r["back"])
                        for yy in range(yb + 1, yb + hs):
                            col[yy] = blk


# ------------------------------------------------------------------ partitions
def partitions(ctx):
    """S.PARTITIONS: dict(seg=[(a, b), (a, b), ...], storeys=None|iterable, door_every=6.0)."""
    S, sub = ctx.S, ctx.sub
    inwall = ctx.bid(INWALL)
    light = ctx.bid(LIGHT)
    for pt in getattr(S, "PARTITIONS", ()):
        seg = pt["seg"]
        d = dist_polyline(ctx.A, ctx.B, seg)
        band = ctx.bld & (d < 0.52)
        every = pt.get("door_every", 6.0)
        (a1, b1), (a2, b2) = seg[0], seg[-1]
        L = max(np.hypot(a2 - a1, b2 - b1), 1e-6)
        ua, ub = (a2 - a1) / L, (b2 - b1) / L
        doors = pt.get("doors")
        for x, z in zip(*np.nonzero(band)):
            i = int(ctx.mid[x, z])
            m = S.MASSES[i]
            if pt.get("mass") and m["name"] not in pt["mass"]:
                continue
            lv = ctx.LV[i]
            g = int(ctx.base[x, z])
            along = (ctx.A[x, z] - a1) * ua + (ctx.B[x, z] - b1) * ub
            col = sub[x, z]
            st = pt.get("storeys")
            for k in range(m["n"]):
                if st is not None and k not in st:
                    continue
                yb = g + lv[k]
                for y in range(yb + 1, g + lv[k + 1]):
                    if col[y] in (AIR, light):
                        if doors is not None:
                            isdoor = any(abs(along - dd) < 0.55 for dd in doors)
                        else:
                            isdoor = (along % every) < 1.0
                        col[y] = AIR if (isdoor and y - yb <= 2) else inwall


# ------------------------------------------------------------------ stair cores
def cores(ctx):
    """S.CORES: {key: dict(c=(a, b), mass=name, path=[(a, b), ...])}: a world-axis box of 8 x 4 with
    switchback stone-brick stairs (flights along x), landings, a doorway per storey and a roof hatch."""
    S, sub = ctx.S, ctx.sub
    inwall = ctx.bid(INWALL)
    cf = ctx.bid(CORE_FLOOR)
    stairs_at = {}
    for key, cs in getattr(S, "CORES", {}).items():
        i = ctx.MI[cs["mass"]]
        m = S.MASSES[i]
        lv = levels(m)
        g = m.get("gb", S.GB)
        ylv = [g + v for v in lv]
        # lobby along the path (ground storey): core floor, partitions removed
        if cs.get("path"):
            dpath = dist_polyline(ctx.A, ctx.B, cs["path"])
            lob = ctx.bld & (dpath < 1.3)
            for x, z in zip(*np.nonzero(lob)):
                col = sub[x, z]
                gg = int(ctx.base[x, z])
                col[gg] = cf
                for y in range(gg + 1, gg + 4):
                    if col[y] == inwall:
                        col[y] = AIR
        gx, gz = ctx.grid(*cs["c"])
        cxs, czs = gx - 3, gz - 1
        if not (1 <= cxs and cxs + 7 <= ctx.nx and 1 <= czs and czs + 3 <= ctx.nz):
            continue
        for xx in range(cxs - 1, cxs + 7):
            for zz in range(czs - 1, czs + 3):
                col = sub[xx, zz]
                wall = xx in (cxs - 1, cxs + 6) or zz in (czs - 1, czs + 2)
                if not ctx.bld[xx, zz]:
                    continue
                for y in range(g + 1, ylv[-1]):
                    if wall:
                        if col[y] != ctx.bid("glass"):
                            col[y] = inwall
                    else:
                        col[y] = AIR
                if not wall:
                    col[g] = cf
        for k in range(len(lv) - 2):
            f, f2 = ylv[k], ylv[k + 1]
            h = f2 - f
            d = 1 if k % 2 == 0 else -1
            start = 1 if d > 0 else 4
            zz = czs + (k % 2)
            facing = FACING[(d, 0)]
            for j in range(h - 1):
                xx = cxs + start + d * j
                if 0 <= xx < ctx.nx:
                    sub[xx, zz, f + 1 + j] = ctx.bid(STAIR.format(f=facing))
                    for yy in range(f + 2 + j, min(f + 5 + j, f2)):
                        sub[xx, zz, yy] = AIR
            land = range(start + d * (h - 1), 6) if d > 0 else range(0, start + d * (h - 1) + 1)
            for li in land:
                for s2 in (0, 1):
                    sub[cxs + li, czs + s2, f2] = cf
            endx = cxs + 6 if d > 0 else cxs - 1
            for s2 in (0, 1):
                sub[endx, czs + s2, f2 + 1:f2 + 3] = AIR
        for s2 in (0, 1):                          # ground-floor doorways at both ends of the box
            for ex in cs.get("open", (cxs - 1, cxs + 6)):
                if ctx.bld[ex, czs + s2]:
                    sub[ex, czs + s2, g + 1:g + 3] = AIR
        # lift shaft next to the stairs (closed, two cells), roof hatch box over the stairs
        roof = ctx.bid(m.get("roof", "gray_concrete"))
        for xx in range(cxs, cxs + 3):
            for zz in range(czs, czs + 2):
                sub[xx, zz, ylv[-1] + 1:ylv[-1] + 3] = roof
        stairs_at[key] = (int(cxs + ctx.x0 + C.GX0), int(czs + ctx.z0 + C.GZ0), int(g + 1))
    return stairs_at


def ladders(ctx):
    """S.LADDERS: {key: dict(c=(a, b), mass=name, face=(da, db))}: a ladder shaft from the ground floor to
    the top storey (holes in the slabs), backed by a wall on the side opposite `face` (for small
    entrances such as maisonette stairs)."""
    S, sub = ctx.S, ctx.sub
    out = {}
    for key, ld in getattr(S, "LADDERS", {}).items():
        i = ctx.MI[ld["mass"]]
        m = S.MASSES[i]
        lv = levels(m)
        g = m.get("gb", S.GB)
        x, z = ctx.grid(*ld["c"])
        d = ctx.gdir(*ld["face"])
        bx, bz = x - d[0], z - d[1]
        if not (ctx.inside(x, z) and ctx.inside(bx, bz) and ctx.bld[x, z]):
            continue
        st = ctx.bid(f"ladder[facing={FACING[d]},waterlogged=false]")
        wall = ctx.bid(INWALL)
        for y in range(g + 1, g + lv[m["n"] - 1] + 1):
            sub[x, z, y] = st
            if sub[bx, bz, y] in (AIR, ctx.bid(LIGHT), ctx.bid(getattr(S, "FLOOR", FLOOR))) or ctx.bld[bx, bz]:
                if sub[bx, bz, y] != ctx.bid("glass"):
                    sub[bx, bz, y] = wall
        for y in range(g + lv[m["n"] - 1] + 1, g + lv[m["n"] - 1] + 3):
            sub[x, z, y] = AIR
        out[key] = (int(x + ctx.x0 + C.GX0), int(z + ctx.z0 + C.GZ0), int(g + 1))
    return out


# ------------------------------------------------------------------ doors
def doors(ctx):
    sub = ctx.sub
    glass = ctx.bid("glass")
    seen = {}
    for (x, z, y, rel, exposed, e, t, tc) in ctx.door_cells:
        key = (e["side"], round(tc, 1), y - rel)
        if key in seen and seen[key][0] <= abs(t - tc):
            continue
        seen[key] = (abs(t - tc), x, z, y - rel, exposed, e)
    for (_, x, z, yb, exposed, e) in seen.values():
        d = ctx.gdir(*e["nrm"])
        if d not in exposed:
            d = exposed[0]
        f = FACING[d]
        sub[x, z, yb + 1] = ctx.bid(DOOR.format(f=f, h="lower"))
        sub[x, z, yb + 2] = ctx.bid(DOOR.format(f=f, h="upper"))
        ix, iz = x - d[0], z - d[1]
        if ctx.inside(ix, iz) and ctx.bld[ix, iz]:
            for yy in (yb + 1, yb + 2):
                if sub[ix, iz, yy] not in (AIR, glass):
                    sub[ix, iz, yy] = AIR
        ox, oz = x + d[0], z + d[1]                    # keep the way out free of hedges/bars
        if ctx.inside(ox, oz) and not ctx.bld[ox, oz]:
            for yy in (yb + 1, yb + 2):
                sub[ox, oz, yy] = AIR


# ------------------------------------------------------------------ balconies
def balconies(ctx):
    """S.BALCONIES: dict(mass, side, t0, t1, depth=1.5, storeys=None (1..n-1), glazed=False, posts=False,
    slab=block, roof=False): cantilevered slabs outside the facade with an iron-bar rail; glazed ones get
    a glass band above the rail and, with roof=True, a slab over the top balcony."""
    S, sub = ctx.S, ctx.sub
    A, B = ctx.A, ctx.B
    nx, nz = ctx.nx, ctx.nz
    glass = ctx.bid("glass")
    for bal in getattr(S, "BALCONIES", ()):
        i = ctx.MI[bal["mass"]]
        m = S.MASSES[i]
        lv = ctx.LV[i]
        g = m.get("gb", S.GB)
        e = edge_for(ctx, i, bal["side"], (bal["t0"] + bal["t1"]) / 2)
        pa = (A - e["p0"][0]) * e["nrm"][0] + (B - e["p0"][1]) * e["nrm"][1]
        tt = t_of(e, A, B)
        depth = bal.get("depth", 1.5)
        cells = (pa > 0) & (pa <= depth) & (tt >= bal["t0"]) & (tt <= bal["t1"]) & ~ctx.bld & ~ctx.protect
        if not cells.any():
            continue
        ring = np.zeros_like(cells)
        for dx, dz in NB4:
            sh = np.zeros_like(cells)
            xs_ = slice(max(dx, 0), nx + min(dx, 0))
            xd_ = slice(max(-dx, 0), nx + min(-dx, 0))
            zs_ = slice(max(dz, 0), nz + min(dz, 0))
            zd_ = slice(max(-dz, 0), nz + min(-dz, 0))
            sh[xd_, zd_] = ~(cells | ctx.bld)[xs_, zs_]
            ring |= cells & sh
        st = bal.get("storeys") or range(1, m["n"])
        slab = ctx.bid(bal.get("slab", SLAB_TOP))
        for k in st:
            y = g + lv[k]
            hs = lv[k + 1] - lv[k]
            for x, z in zip(*np.nonzero(cells)):
                sub[x, z, y] = slab
                if ring[x, z]:
                    sub[x, z, y + 1] = ctx.bid(BARS0)
                    ctx.bars.append((x, z, y + 1))
                    if bal.get("glazed"):
                        for yy in range(y + 2, y + hs):
                            sub[x, z, yy] = glass
                else:
                    for yy in range(y + 1, y + hs):
                        if sub[x, z, yy] != AIR and sub[x, z, yy] != slab:
                            sub[x, z, yy] = AIR
            if bal.get("glazed") and (k + 1) not in st:
                for x, z in zip(*np.nonzero(cells)):
                    sub[x, z, y + hs] = slab
        if bal.get("posts"):
            cand = np.argwhere(cells & (pa > depth - 1.0))
            if len(cand):
                tv = tt[cand[:, 0], cand[:, 1]]
                for (x, z) in (cand[int(np.argmin(tv))], cand[int(np.argmax(tv))]):
                    for y in range(g + 1, g + lv[max(st)]):
                        if sub[x, z, y] == AIR:
                            sub[x, z, y] = ctx.bid(BARS0)
                            ctx.bars.append((x, z, y))


def connect_bars(ctx):
    """Iron bars connect to neighbouring bars and solid walls (glass, slabs, lights excluded)."""
    sub, P = ctx.sub, ctx.P
    b0 = ctx.ids.get(BARS0)
    cells = set()
    for (x, z, y) in ctx.bars:
        v = int(sub[x, z, y])
        if v == b0 or P.states[v].startswith("minecraft:iron_bars"):
            cells.add((x, z, y))
    nonsolid = ("air", "glass", "slab", "light", "door", "stairs", "lantern", "leaves", "fence", "wall",
                "bars", "carpet", "chain")
    for (x, z, y) in cells:
        con = {}
        for (dx, dz), nm in (((1, 0), "east"), ((-1, 0), "west"), ((0, 1), "south"), ((0, -1), "north")):
            xx, zz = x + dx, z + dz
            ok = False
            if ctx.inside(xx, zz):
                if (xx, zz, y) in cells:
                    ok = True
                else:
                    s = P.states[int(sub[xx, zz, y])]
                    ok = not any(w in s for w in nonsolid)
            con[nm] = "true" if ok else "false"
        sub[x, z, y] = ctx.bid(f"iron_bars[east={con['east']},north={con['north']},south={con['south']},"
                               f"waterlogged=false,west={con['west']}]")
    ctx.bars = []


# ------------------------------------------------------------------ roofs
def roofs(ctx):
    """Solar panel rows on masses with solar=True (world-z pattern), keeping 2 m from the edges."""
    S, sub = ctx.S, ctx.sub
    panel = ctx.bid("polished_deepslate_slab[type=bottom,waterlogged=false]")
    for x, z in zip(*np.nonzero(ctx.bld)):
        i = int(ctx.mid[x, z])
        m = S.MASSES[i]
        if not m.get("solar"):
            continue
        a, b = ctx.A[x, z], ctx.B[x, z]
        if dist_poly(np.array([a]), np.array([b]), m["poly"])[0] < 2.2:
            continue
        y = int(ctx.top[x, z]) + 1
        if sub[x, z, y] == AIR and (z + ctx.z0 + C.GZ0) % 3 != 0:
            sub[x, z, y] = panel


# ------------------------------------------------------------------ yard helpers (also for extra())
def surfaces(ctx, items):
    """items: list of (shape, block). shape = polygon [(a, b), ...] or ("path", pts, half_width) or
    ("disc", (a, b), r). Later items win. Only yard cells are painted (at the yard ground level)."""
    for shp, blk in items:
        if isinstance(shp, tuple) and shp[0] == "path":
            m = dist_polyline(ctx.A, ctx.B, shp[1]) < shp[2]
        elif isinstance(shp, tuple) and shp[0] == "disc":
            m = np.hypot(ctx.A - shp[1][0], ctx.B - shp[1][1]) < shp[2]
        else:
            m = in_poly(ctx.A, ctx.B, shp)
        m &= ctx.yard
        xs, zs = np.nonzero(m)
        ctx.sub[xs, zs, ctx.gmap[xs, zs]] = ctx.bid(blk)


def tree(ctx, a, b, i, kind=None, hgt=None):
    """Young street/courtyard tree (birch, oak-like maple, spruce or cherry), deterministic."""
    sub = ctx.sub
    x, z = ctx.grid(a, b)
    if not (2 <= x < ctx.nx - 2 and 2 <= z < ctx.nz - 2) or not ctx.yard[x, z]:
        return
    y = int(ctx.gmap[x, z])
    hh = h01("tree", ctx.S.NAME, i)
    kind = kind or ("birch" if hh < 0.4 else ("cherry" if hh > 0.85 else "oak"))
    hgt = hgt or 5 + int(h01("th", ctx.S.NAME, i) * 3)
    trunk = 3 if kind != "spruce" else 1
    sub[x, z, y] = ctx.bid("coarse_dirt")
    for dy in range(1, hgt):
        sub[x, z, y + dy] = ctx.bid(f"{kind}_log[axis=y]")
    r = 1 if kind == "birch" or h01("tr", ctx.S.NAME, i) < 0.5 else 2
    leaves = ctx.bid(LEAVES.format(k=kind))
    for dx in range(-r, r + 1):
        for dz in range(-r, r + 1):
            for dy in range(trunk + 1, hgt + 1):
                rr = dx * dx + dz * dz
                lim = (r + 0.3) ** 2 if kind != "spruce" else (0.6 + (hgt - dy) * 0.4) ** 2
                if rr <= lim and (dy < hgt or rr <= 1):
                    xx, zz = x + dx, z + dz
                    if ctx.inside(xx, zz) and not ctx.bld[xx, zz] and sub[xx, zz, y + dy] == AIR:
                        sub[xx, zz, y + dy] = leaves


def shrub(ctx, a, b, kind="azalea"):
    x, z = ctx.grid(a, b)
    if ctx.inside(x, z) and ctx.yard[x, z] and ctx.sub[x, z, int(ctx.gmap[x, z]) + 1] == AIR:
        ctx.sub[x, z, int(ctx.gmap[x, z]) + 1] = ctx.bid(LEAVES.format(k=kind))


def bench(ctx, a, b, face_da, face_db, n=2):
    """Bench of spruce stairs; (face_da, face_db) is the direction the sitter looks."""
    d = ctx.gdir(-face_da, -face_db)
    f = FACING[d]
    pa, pb = -face_db, face_da                    # along the bench
    for j in range(n):
        o = j - (n - 1) / 2
        ctx.put(a + o * pa, b + o * pb, ctx.gy_at(a + o * pa, b + o * pb) + 1, f"spruce_stairs[facing={f},half=bottom,shape=straight,"
                                                         f"waterlogged=false]", mask=ctx.yard)


def lamp(ctx, a, b, h=4):
    x, z = ctx.grid(a, b)
    if ctx.inside(x, z) and ctx.yard[x, z]:
        y = int(ctx.gmap[x, z])
        for dy in range(1, h + 1):
            ctx.sub[x, z, y + dy] = ctx.bid(LAMP_POST)
        ctx.sub[x, z, y + h + 1] = ctx.bid(LANTERN)


def box(ctx, poly, y0, y1, blk, only_yard=True, hollow=False):
    """Fill a local polygon between y0 and y1 (inclusive) with blk."""
    m = in_poly(ctx.A, ctx.B, poly)
    if only_yard:
        m &= ctx.yard
    if hollow:
        inner = m.copy()
        for dx, dz in NB4:
            inner &= np.roll(np.roll(m, dx, 0), dz, 1)
        m &= ~inner
    for x, z in zip(*np.nonzero(m)):
        ctx.sub[x, z, y0:y1 + 1] = ctx.bid(blk)
    return m


def roof_cells(ctx, mass, inset=0.0):
    """Mask of the roof of a mass (cells of the mass at least `inset` m from its outline)."""
    i = ctx.MI[mass]
    m = ctx.mid == i
    if inset > 0:
        m &= dist_poly(ctx.A, ctx.B, ctx.S.MASSES[i]["poly"]) >= inset
    return m
