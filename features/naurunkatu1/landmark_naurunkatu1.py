"""Asunto Oy Helsingin Merenranta (Naurunkatu 1 / Melkinlaituri 2 / Tongankuja 4, Jätkäsaari), from its plans.

Hitas block of flats by the City of Helsinki housing production (ATT), architects Kirsi Korhonen & Mika
Penttinen, completed spring 2026: 79 flats, stairwells A, B and C, 4-6 storeys, brick facades in three
tones, winter gardens with narrow cantilevered balconies towards the streets, a two-storey gate passage on
Naurunkatu, a 4-storey wing of stacked maisonettes along Tongankuja with a glazed balcony and access-gallery
band towards the courtyard, and a shared block courtyard.

Everything comes from the sales brochure (City of Helsinki ATT, 18.9.2024), read by extract_brochure.py into
plans.json: the 1:400 floor plans of floors 1-6 (walls, openings, door swings, balconies, lifts, stairs, room
names), the 1:100 flat plans fitted onto them (room and fixture names of all 79 flats), the 1:400 courtyard
plan (surfaces, trees, waste shelter, raised beds) and the roof boxes drawn on the floor-5 and floor-6 plans.
Sources, the fit and what is guessed: research.md.

Feature entry: build_naurunkatu1(ctx) (landmark phase). It builds only when the tile grid holds the whole
site and otherwise returns dict(name, notes=["outside this tile grid"]) without changing anything. It sets
ctx["footprint"] and ctx["label"] on its building cells.

Everything is computed in a local frame of the building, so the result is the same whichever tile holds it:
    a = metres along the Naurunkatu facade from the south corner towards north-west
    b = metres along the Melkinlaituri facade from the south corner towards north-east
The building stands at ~43.6 degrees to the world axes: its facades are 4-connected block staircases and
its inner walls 8-connected ones (blocks touching at corners still close a wall in the game). On that grid a
narrow corridor or a doorway can close up, so after the walls and doors of each floor the parts of a flat
are joined, and every flat to its stair hall, through the fewest wall blocks next to a door swing of the
plan, and furniture is only placed where it does not cut a room in two.
"""
import base64
import heapq
import json
import zlib
from collections import deque
from pathlib import Path

import numpy as np

import config as C

# ------------------------------------------------------------------ frame and constants
# South corner (Naurunkatu x Melkinlaituri) and the Naurunkatu x Tongankuja corner of the register footprint
# (building register, building 104141663F, EPSG:3879).
_O = np.array([25495012.9265417, 6670919.33801335])
_NW = np.array([25494964.4687944, 6670965.21243358])
_U = (_NW - _O) / np.linalg.norm(_NW - _O)               # +a: towards north-west along Naurunkatu
_V = np.array([_U[1], -_U[0]])                           # +b: towards north-east along Melkinlaituri

GB = 65            # ground-floor slab y = the street surface around the site in the world (y 65)
STOREY0 = 4        # ground storey 4 blocks (clear height 3.4 m on the plans), the others 3
STOREY = 3
LV = [0] + [STOREY0 + STOREY * k for k in range(6)]      # slab offsets above GB: floor f at LV[f - 1]

NAME = "Asunto Oy Helsingin Merenranta (Naurunkatu 1)"
HERE = Path(__file__).resolve().parent
PLANS = json.loads((HERE / "plans.json").read_text(encoding="utf-8"))

# brick tones (facade elevations, pages 9-10): light grey-beige, brownish mid grey, near-black
LIGHT, MID, DARK = "diorite", "stone_bricks", "deepslate_bricks"
ROOF = "gray_concrete"
INWALL = "white_concrete"
FLAT_FLOOR = "birch_planks"
WET_FLOOR = "calcite"
COMMON_FLOOR = "polished_andesite"
PAVING = "polished_andesite"

# register footprint in (a, b)
FOOT = [(62.83, 37.18), (62.83, 15.03), (66.73, 15.03), (66.73, 0.0), (39.21, 0.0), (0.0, 0.0), (0.0, 51.99),
        (15.07, 52.0), (15.07, 15.03), (39.21, 15.03), (51.61, 15.03), (51.6, 37.15), (49.19, 37.15),
        (49.19, 39.58), (54.43, 39.58), (54.43, 37.18)]
# Sections: name, a0, a1, b0, b1, storeys, tone. Storeys from the floor plans (a part is in a floor's plan
# or it is roof) and the site plan; tones from the elevations. The gate is open through floors 1-2.
SECTIONS = [
    ("corner", 0.0, 15.07, 0.0, 19.2, 6, LIGHT),       # stair B, floor 6: B51, house sauna, plant room
    ("narrow", 0.0, 15.07, 19.2, 29.0, 5, DARK),
    ("awing", 0.0, 15.07, 29.0, 52.0, 6, MID),         # stair A, floor 6: A16/A17 upper floors, plant room
    ("bmid", 15.07, 34.0, 0.0, 15.03, 5, MID),
    ("gate", 34.0, 39.21, 0.0, 15.03, 4, DARK),        # passage through floors 1-2
    ("c", 39.21, 66.73, 0.0, 15.03, 5, DARK),          # stair C
    ("tong", 51.6, 62.83, 15.03, 37.18, 4, MID),       # maisonettes D76-G79 (1-2) and C58-C61 (3-4)
    ("bump", 49.19, 54.43, 37.15, 39.58, 3, DARK),     # stair to the access gallery
]
SEC = {s[0]: i for i, s in enumerate(SECTIONS)}
GATE_OPEN = 2                                   # floors of the open gate passage
BAND = (49.4, 51.6, 15.03, 37.15)              # courtyard band of the Tongankuja wing (outside the register)
BAND_FLOORS = {1: "glazed", 2: "glazed", 3: "gallery", 4: "glazed"}
YARDS = (62.83, 66.73, 15.03, 37.18)            # private yards of D76-G79 towards Tongankuja
STREET_BAL_EDGES = (3, 4, 5, 7)                 # footprint edges with the narrow balconies drawn (Naurunkatu,
                                                # Melkinlaituri, Melkinlaituri wing courtyard face)

ROOM_FLOOR = {"KPH": WET_FLOOR, "WC": WET_FLOOR, "KHH": WET_FLOOR, "S": "spruce_planks", "VIHERH.": "smooth_stone",
              "corridor": COMMON_FLOOR, "common": COMMON_FLOOR, "TALOSAUNA": "spruce_planks"}
COMMON = {"KERHOTILA", "KERHO", "PESULA", "KUIV", "KUIV.", "KUIVAUS", "LJH", "SPK", "IRT.", "UVV", "LVV", "TALO",
          "LAJIT-", "YTKN", "PRH", "TALOSAUNA", "IV-", "ETÄ-", "kk"}

# maisonettes (flat: lower floor) from the flat sheets found on two floor plans
MAISONETTES = {}
for _f in range(1, 7):
    for _fid in PLANS["floors"][str(_f)].get("flats", {}):
        MAISONETTES.setdefault(_fid, []).append(_f)
MAISONETTES = {k: min(v) for k, v in MAISONETTES.items() if len(v) == 2}
UPPER = {}
for _fid, _f in MAISONETTES.items():
    UPPER.setdefault(_f + 1, set()).add(_fid)

AIR = 0
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}


# ------------------------------------------------------------------ geometry helpers
def _local(x, z):
    """Grid cell centres -> local (a, b)."""
    e = C.E0 + np.asarray(x) + 0.5 - _O[0]
    n = C.N0 - (np.asarray(z) + 0.5) - _O[1]
    return e * _U[0] + n * _U[1], e * _V[0] + n * _V[1]


def _grid(a, b):
    """Local (a, b) -> grid cell (x, z)."""
    e = _O[0] + a * _U[0] + b * _V[0]
    n = _O[1] + a * _U[1] + b * _V[1]
    return int(np.floor(e - C.E0)), int(np.floor(C.N0 - n))


def _in_poly(a, b, poly):
    """Even-odd point in polygon, vectorised."""
    inside = np.zeros(np.shape(a), bool)
    n = len(poly)
    for i in range(n):
        (a1, b1), (a2, b2) = poly[i], poly[(i + 1) % n]
        cond = (b1 > b) != (b2 > b)
        with np.errstate(divide="ignore", invalid="ignore"):
            at = (a2 - a1) * (b - b1) / (b2 - b1 + 1e-12) + a1
        inside ^= cond & (a < at)
    return inside


def _seg_dist(a, b, p, q):
    """Distance of points to segment p-q and the position t (m) along it."""
    va, vb = q[0] - p[0], q[1] - p[1]
    L = max(np.hypot(va, vb), 1e-9)
    t = np.clip(((a - p[0]) * va + (b - p[1]) * vb) / L, 0, L)
    return np.hypot(a - (p[0] + t * va / L), b - (p[1] + t * vb / L)), t


def _h01(*k):
    return (zlib.crc32(repr(k).encode()) & 0xFFFF) / 0xFFFF


def _unpack(s, shape):
    return np.frombuffer(zlib.decompress(base64.b64decode(s)), np.uint8).reshape(shape)


# ------------------------------------------------------------------ entry
def build_naurunkatu1(ctx):
    return Builder(ctx).run()


class Builder:
    def __init__(self, ctx):
        self.ctx = ctx
        self.G, self.P, self.ytop = ctx["G"], ctx["P"], ctx["ytop"]
        self.ids = {}
        self.rep = dict(name=NAME)
        self.grp = {}

    def bid(self, s):
        if s not in self.ids:
            self.ids[s] = self.P(s)
        return self.ids[s]

    # -------------------------------------------------------------- set-up
    def run(self):
        G = self.G
        W, D, H = G.shape
        corners = [_grid(a, b) for a in (-8, 74) for b in (-8, 88)]
        xs, zs = [c[0] for c in corners], [c[1] for c in corners]
        x0, x1, z0, z1 = min(xs), max(xs) + 1, min(zs), max(zs) + 1
        # all or nothing: build only in a tile grid that holds the whole site
        if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
            return dict(name=NAME, notes=["outside this tile grid"])
        self.x0, self.z0 = x0, z0
        self.sub = G[x0:x1, z0:z1]
        gx, gz = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
        self.A, self.B = _local(gx, gz)
        self.WX, self.WZ = gx + C.GX0, gz + C.GZ0          # world cell coordinates (for seeds)
        self.nx, self.nz = gx.shape
        self.masks()
        self.clear_site()
        self.shell()
        self.band()
        self.balconies()
        for f in range(1, 7):
            self.interior(f)
        self.flat_stairs()
        self.stairs()
        self.roof_items()
        self.yards()
        self.courtyard()
        lab = self.ctx.get("label")
        fp = self.ctx.get("footprint")
        bld = self.foot | self.bandm
        if fp is not None:
            fp[x0:x1, z0:z1] |= bld
        if lab is not None:
            lab[x0:x1, z0:z1][bld & (lab[x0:x1, z0:z1] == 0)] = 1 << 30
        self.rep["palette_new"] = sorted(self.ids)
        return self.rep

    def masks(self):
        A, B = self.A, self.B
        self.foot = _in_poly(A, B, FOOT)
        # section of each footprint cell: the section rectangle nearest to the cell centre (0 = inside)
        dist = np.stack([np.hypot(np.maximum(np.maximum(a0 - A, A - a1), 0), np.maximum(np.maximum(b0 - B, B - b1), 0))
                         for _, a0, a1, b0, b1, _, _ in SECTIONS])
        sec = np.where(self.foot, np.argmin(dist, axis=0), -1).astype(np.int16)
        self.sec = sec
        nst = np.zeros(A.shape, np.int16)
        nst[self.foot] = np.array([s[5] for s in SECTIONS])[sec[self.foot]]
        self.nst = nst
        self.gate = self.foot & (sec == SEC["gate"])
        self.inside = {f: self.foot & (nst >= f) & ~(self.gate & (f <= GATE_OPEN)) for f in range(1, 7)}
        a0, a1, b0, b1 = BAND
        self.bandm = (A >= a0) & (A < a1 + 0.3) & (B >= b0) & (B < b1) & ~self.foot
        ya0, ya1, yb0, yb1 = YARDS
        self.yardm = (A >= ya0) & (A < ya1) & (B >= yb0) & (B < yb1) & ~self.foot & ~self.bandm
        self.court = _in_poly(A, B, [tuple(p) for p in PLANS["court"]["poly"]]) & ~self.foot & ~self.bandm
        lab = self.ctx.get("label")
        if lab is not None:
            sl = lab[self.x0:self.x0 + self.nx, self.z0:self.z0 + self.nz]
            ids, cnt = np.unique(sl[self.foot & (sl != 0)], return_counts=True)
            self.own = int(ids[np.argmax(cnt)]) if len(ids) else -1
            other = (sl != 0) & (sl != self.own) & (sl != (1 << 30))
            self.court &= ~other
            self.yardm &= ~other
            self.ownlab = (sl == self.own) & (self.own > 0)
        else:
            self.own, self.ownlab = -1, np.zeros(A.shape, bool)
        # tone per cell (facade material)
        self.tone = np.empty(A.shape, object)
        self.tone[:] = MID
        for i, s in enumerate(SECTIONS):
            self.tone[sec == i] = s[6]
        # nearest footprint edge per cell (for openings and balconies)
        ed = np.full(A.shape, 1e9)
        ei = np.full(A.shape, -1, np.int16)
        et = np.zeros(A.shape)
        for i, e in enumerate(PLANS["edges"]):
            d, t = _seg_dist(A, B, (e[0], e[1]), (e[2], e[3]))
            m = d < ed
            ed[m], ei[m], et[m] = d[m], i, t[m]
        self.edist, self.eidx, self.et = ed, ei, et

    def ytop_at(self, x, z):
        return int(self.ytop[x + self.x0, z + self.z0])

    def top_y(self, f):
        return GB + LV[f]

    def slab_y(self, f):
        return GB + LV[f - 1]

    # -------------------------------------------------------------- 1. clear the site
    def clear_site(self):
        sub = self.sub
        A, B = self.A, self.B
        bld = self.foot | self.bandm
        # the generic register building and anything above the ground on the building, band, court, yards
        clear = bld | self.court | self.yardm | self.ownlab
        for x, z in zip(*np.nonzero(clear)):
            yt = self.ytop_at(x, z)
            if bld[x, z]:
                sub[x, z, GB + 1:] = AIR
                if yt < GB:
                    sub[x, z, yt + 1:GB] = self.bid("dirt")
            else:
                sub[x, z, yt + 1:] = AIR
        # balconies overhang the streets: nothing to clear there but leftovers of the generic building
        self.rep["cleared_columns"] = int(clear.sum())

    # -------------------------------------------------------------- 2. slabs, facades, windows, roofs
    def shell(self):
        sub = self.sub
        nst, foot = self.nst, self.foot
        self.shellm = {}
        self.room_free = {}
        glass = self.bid("glass")
        roofb = self.bid(ROOF)
        for f in range(1, 7):
            ins = self.inside[f]
            out = ~ins
            sh = np.zeros_like(ins)
            for dx, dz in NB4:
                nb = np.ones_like(ins)
                xs = slice(max(dx, 0), self.nx + min(dx, 0))
                xd = slice(max(-dx, 0), self.nx + min(-dx, 0))
                zs = slice(max(dz, 0), self.nz + min(dz, 0))
                zd = slice(max(-dz, 0), self.nz + min(-dz, 0))
                nb[xd, zd] = out[xs, zs]
                sh |= ins & nb
            self.shellm[f] = sh
            ys, h = self.slab_y(f), (STOREY0 if f == 1 else STOREY) - 1
            ext = PLANS["floors"][str(f)]["ext"]
            byedge = {}
            for e, t0, t1, kind in ext:
                byedge.setdefault(e, []).append((t0, t1, kind))
            for x, z in zip(*np.nonzero(ins)):
                col = sub[x, z]
                if sh[x, z]:
                    tone = self.bid(self.tone[x, z])
                    col[ys:ys + h + 1] = tone
                    # window or winter-garden glazing from the plan's wall openings
                    kind = None
                    if self.edist[x, z] < 1.0:
                        t = self.et[x, z]
                        for t0, t1, k in byedge.get(int(self.eidx[x, z]), ()):
                            if t0 - 0.2 <= t <= t1 + 0.2:
                                kind = k
                                break
                    if kind:
                        top = h if (kind == "wg" or f > 1) else h - 1
                        col[ys + 1:ys + 1 + min(top, 2 if f > 1 else 3)] = glass
                else:
                    col[ys] = self.bid(FLAT_FLOOR)        # refined per room later
                    col[ys + 1:ys + h + 1] = AIR
                # roof above the top storey of this cell
                if nst[x, z] == f:
                    yr = self.top_y(f)
                    col[yr] = self.bid(self.tone[x, z]) if sh[x, z] else roofb
                    lower = any(not (0 <= x + dx < self.nx and 0 <= z + dz < self.nz)
                                or nst[x + dx, z + dz] < f for dx, dz in NB4)
                    if lower:
                        col[yr + 1] = self.bid(self.tone[x, z])     # parapet
        # gate passage: paved, open up to the floor-3 slab
        for x, z in zip(*np.nonzero(self.gate)):
            self.sub[x, z, GB] = self.bid(PAVING)
            self.sub[x, z, GB + 1:self.slab_y(GATE_OPEN + 1)] = AIR
        self.rep["storeys"] = {s[0]: s[5] for s in SECTIONS}

    # -------------------------------------------------------------- 3. courtyard band of the Tongankuja wing
    def band(self):
        sub, m = self.sub, self.bandm
        glass, bars = self.bid("glass"), self.bid("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
        floor = self.bid("smooth_stone")
        tone = self.bid(MID)
        outer = np.zeros_like(m)
        for x, z in zip(*np.nonzero(m)):
            for dx, dz in NB4:
                xx, zz = x + dx, z + dz
                if not (0 <= xx < self.nx and 0 <= zz < self.nz) or not (m[xx, zz] or self.foot[xx, zz]):
                    outer[x, z] = True
        # partitions between the private balconies: the party walls of the wing, continued
        part = np.zeros_like(m)
        for w in PLANS["floors"]["2"]["walls"]:
            if abs(w[1] - w[3]) < 0.05 and min(w[0], w[2]) < 52.5 and max(w[0], w[2]) > 49.6:
                d, _ = _seg_dist(self.A, self.B, (BAND[0], w[1]), (BAND[1] + 0.3, w[1]))
                part |= m & (d < 0.5)
        for f, kind in BAND_FLOORS.items():
            ys = self.slab_y(f)
            for x, z in zip(*np.nonzero(m)):
                col = sub[x, z]
                col[ys] = floor if f > 1 else self.bid(PAVING)
                col[ys + 1:ys + 3 + (1 if f == 1 else 0)] = AIR
                post = part[x, z] or (outer[x, z] and (self.B[x, z] < BAND[2] + 0.8 or self.B[x, z] > BAND[3] - 0.8))
                if post and kind != "gallery":
                    col[ys + 1:ys + (STOREY0 if f == 1 else STOREY)] = tone
                elif outer[x, z]:
                    if kind == "gallery":
                        col[ys + 1] = bars
                    else:
                        col[ys + 1:ys + (STOREY0 if f == 1 else STOREY)] = glass
        yr = self.top_y(4)
        for x, z in zip(*np.nonzero(m)):
            sub[x, z, yr] = self.bid(ROOF)
            if outer[x, z]:
                sub[x, z, yr] = tone
                sub[x, z, yr + 1] = tone

    # -------------------------------------------------------------- 4. street balconies
    def balconies(self):
        sub = self.sub
        slab = self.bid("smooth_stone_slab[type=top,waterlogged=false]")
        bars = self.bid("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
        n = 0
        edges = PLANS["edges"]
        for f in range(2, 7):
            for e, t0, t1, depth in PLANS["floors"][str(f)]["balconies"]:
                if e not in STREET_BAL_EDGES or depth > 1.2:
                    continue
                p, q = (edges[e][0], edges[e][1]), (edges[e][2], edges[e][3])
                d, t = _seg_dist(self.A, self.B, p, q)
                m = (~self.foot) & (d < 1.15) & (t >= t0 - 0.1) & (t <= t1 + 0.1) & ~self.bandm
                # only where the storey behind exists
                ok = np.zeros_like(m)
                for x, z in zip(*np.nonzero(m)):
                    if any(0 <= x + dx < self.nx and 0 <= z + dz < self.nz and self.inside[f][x + dx, z + dz]
                           for dx, dz in NB4):
                        ok[x, z] = True
                ys = self.slab_y(f)
                for x, z in zip(*np.nonzero(ok)):
                    if sub[x, z, ys] == AIR:
                        sub[x, z, ys] = slab
                        sub[x, z, ys + 1] = bars
                        n += 1
        self.rep["balcony_cells"] = n

    # -------------------------------------------------------------- 5. interiors
    def _cells_of_line(self, p, q, mask):
        """Cells along the local segment p-q (centre line), restricted to mask. The line is 8-connected:
        a wall of blocks that touch at their corners still stops players and light, and leaves the rooms
        of a building turned 45 degrees their size."""
        L = float(np.hypot(q[0] - p[0], q[1] - p[1]))
        n = max(2, int(L / 0.1) + 1)
        cells = []
        for s in np.linspace(0, 1, n):
            gx, gz = _grid(p[0] + (q[0] - p[0]) * s, p[1] + (q[1] - p[1]) * s)
            c = (gx - self.x0, gz - self.z0)
            if not cells or cells[-1] != c:
                cells.append(c)
        # drop the corner cells of single steps (keep the line 8-connected, not 4-connected)
        keep = []
        for i, c in enumerate(cells):
            if 0 < i < len(cells) - 1:
                a, b = cells[i - 1], cells[i + 1]
                if abs(a[0] - b[0]) == 1 and abs(a[1] - b[1]) == 1:
                    d = _seg_dist(*_local(c[0] + self.x0, c[1] + self.z0), p, q)[0]
                    if d > 0.35:
                        continue
            keep.append(c)
        return [c for c in keep if 0 <= c[0] < self.nx and 0 <= c[1] < self.nz and mask[c]]

    def _labels(self, f):
        """Room and fixture labels of floor f: [(code, a, b)]."""
        Fl = PLANS["floors"][str(f)]
        out = []
        for fid, fl in Fl.get("flats", {}).items():
            for code, a, b in fl["items"]:
                out.append((code, a, b, fid))
        for w in Fl["labels"]:
            code = w[0]
            if len(code) == 4 and code.startswith("ET") and code.endswith("-"):
                code = "ETÄ-"                        # the remote-work room; its Ä is lost in the PDF text
            if code in COMMON:
                out.append((code, w[1], w[2], None))
        return out

    def interior(self, f):
        sub = self.sub
        A, B = self.A, self.B
        ins, sh = self.inside[f], self.shellm[f]
        room = ins & ~sh
        Fl = PLANS["floors"][str(f)]
        ys, h = self.slab_y(f), (STOREY0 if f == 1 else STOREY) - 1
        # walls from the plan's wall centre lines; the exterior walls (within 0.6 m of the register outline,
        # parallel to it) are the shell already
        wall = np.zeros_like(ins)
        for a0, b0, a1, b1, t in Fl["walls"]:
            ma, mb = (a0 + a1) / 2, (b0 + b1) / 2
            dmin = min(_seg_dist(np.array(ma), np.array(mb), (e[0], e[1]), (e[2], e[3]))[0] for e in PLANS["edges"])
            par = any(abs((e[2] - e[0]) * (b1 - b0) - (e[3] - e[1]) * (a1 - a0)) < 1e-6 for e in PLANS["edges"])
            if dmin < 0.6 and par:
                continue
            if np.hypot(a1 - a0, b1 - b0) < 0.3:
                continue
            for c in self._cells_of_line((a0, b0), (a1, b1), room):
                wall[c] = True
        # the band's private-balcony partitions are built by band(); keep the band free of plan walls
        wall &= ~self.bandm
        free = room & ~wall
        inw = self.bid(INWALL)
        for x, z in zip(*np.nonzero(wall)):
            sub[x, z, ys] = self.bid(FLAT_FLOOR)
            sub[x, z, ys + 1:ys + h + 1] = inw
        # ---- rooms: components of free cells, split between the labels they hold (multi-source BFS)
        labels = self._labels(f)
        seeds = []
        for code, a, b, fid in labels:
            gx, gz = _grid(a, b)
            c = (gx - self.x0, gz - self.z0)
            best = None
            for r in range(0, 3):
                for dx in range(-r, r + 1):
                    for dz in range(-r, r + 1):
                        cc = (c[0] + dx, c[1] + dz)
                        if 0 <= cc[0] < self.nx and 0 <= cc[1] < self.nz and free[cc]:
                            d = np.hypot(A[cc] - a, B[cc] - b)
                            if best is None or d < best[0]:
                                best = (d, cc)
                if best:
                    break
            if best:
                seeds.append((code, best[1], fid, a, b))
        room_codes = {"AH", "OH", "KT", "K", "ET", "KPH", "KHH", "S", "VH", "VAR", "TK", "WC", "WC/", "VIHERH.", "RT",
                      "DH", "PRH"} | COMMON
        owner = -np.ones(free.shape, np.int32)
        dq = deque()
        rs = [s for s in seeds if s[0] in room_codes]
        for i, s in enumerate(rs):
            if owner[s[1]] < 0:
                owner[s[1]] = i
                dq.append(s[1])
        while dq:
            c = dq.popleft()
            for dx, dz in NB4:
                n = (c[0] + dx, c[1] + dz)
                if 0 <= n[0] < self.nx and 0 <= n[1] < self.nz and free[n] and owner[n] < 0:
                    owner[n] = owner[c]
                    dq.append(n)
        # class raster of the plan (1 flat floor, 2 wet room, 3 grey: winter garden / corridor, 5 cabinet)
        cls = _unpack(Fl["cls"], Fl["cls_shape"])
        res = PLANS["res_cls"]
        A_MIN, A_MAX, B_MIN, B_MAX = PLANS["extent"]

        def cls_at(a, b, k):
            r0, c0 = int((A_MAX - a) / res), int((b - B_MIN) / res)
            w = cls[max(r0 - 1, 0):r0 + 2, max(c0 - 1, 0):c0 + 2]
            return (w == k).mean() if w.size else 0.0

        code_of = np.empty(free.shape, object)
        for x, z in zip(*np.nonzero(free)):
            if owner[x, z] >= 0:
                code_of[x, z] = rs[owner[x, z]][0]
            else:
                a, b = A[x, z], B[x, z]
                code_of[x, z] = ("band" if self.bandm[x, z] else
                                 "KPH" if cls_at(a, b, 2) > 0.5 else "corridor" if cls_at(a, b, 3) > 0.5 else "room")
        # ---- floors, doors, furniture
        self._floors(f, free, code_of)
        door_cells = self._doors(f, wall, sh, free)
        door_cells |= self._connect(f, room, owner, rs)
        walk0 = room & (self.sub[:, :, ys + 1] == AIR) & (self.sub[:, :, ys + 2] == AIR)
        self._furnish(f, free, code_of, owner, rs, labels, door_cells, cls_at, walk0)
        self._unblock(f, walk0)
        self._voids(f, free, cls, cls_at)
        self.room_free[f] = (free, code_of)

    def _floors(self, f, free, code_of):
        ys = self.slab_y(f)
        for x, z in zip(*np.nonzero(free)):
            code = code_of[x, z]
            if code == "band":
                continue
            mat = ROOM_FLOOR.get(code)
            if mat is None:
                mat = COMMON_FLOOR if code in COMMON or code == "corridor" else FLAT_FLOOR
            self.sub[x, z, ys] = self.bid(mat)

    def _doors(self, f, wall, sh, free):
        """Carve the doorways of the plan's door swings (real doors: the wall continues past the closed leaf)."""
        sub = self.sub
        ys = self.slab_y(f)
        A, B = self.A, self.B
        out = set()
        n = 0
        for ha, hb, ea, eb, jh in PLANS["floors"][str(f)]["doors"]:
            if jh < 2:
                continue
            ma, mb = (ha + ea) / 2, (hb + eb) / 2
            w = float(np.hypot(ea - ha, eb - hb))
            gx, gz = _grid(ma, mb)
            cx, cz = gx - self.x0, gz - self.z0
            if not (2 <= cx < self.nx - 2 and 2 <= cz < self.nz - 2):
                continue
            r = max(0.75, w / 2 + 0.2)
            hit = []
            for dx in range(-2, 3):
                for dz in range(-2, 3):
                    x, z = cx + dx, cz + dz
                    if np.hypot(A[x, z] - ma, B[x, z] - mb) > r:
                        continue
                    if wall[x, z]:
                        hit.append((x, z))
                    elif sh[x, z]:
                        # exterior: entrances on the ground floor and doors onto the courtyard band
                        if f == 1 or any(0 <= x + ex < self.nx and 0 <= z + ez < self.nz and self.bandm[x + ex, z + ez]
                                         for ex, ez in NB4):
                            hit.append((x, z))
            for x, z in hit:
                sub[x, z, ys + 1:ys + 3] = AIR
                out.add((x, z))
                for ex, ez in NB4:
                    out.add((x + ex, z + ez))
            n += bool(hit)
        self.rep.setdefault("doors", {})[f] = n
        return out

    def _connect(self, f, room, owner, rs):
        """Open the doorways the block grid lost.

        At 45 degrees to the grid a wall is a staircase of blocks about a metre wide, so a 1.2-1.7 m corridor
        between two walls can close up, and a door swing that was not read leaves a room shut. Walls are opened
        one block at a time, nearest to a door swing of the plan: first between parts of the same flat (or of
        the common spaces), then between a flat that is still shut and the stair hall or common corridor."""
        from scipy import ndimage
        sub = self.sub
        ys = self.slab_y(f)
        A, B = self.A, self.B
        walk = room & (sub[:, :, ys + 1] == AIR) & (sub[:, :, ys + 2] == AIR)
        # group of every walkable cell: its flat, or "common"
        la = np.array([s[3] for s in rs] or [0.0])
        lb = np.array([s[4] for s in rs] or [0.0])
        lg = [s[2] if s[2] is not None else "common" for s in rs]
        grp = np.full(room.shape, None, object)
        for x, z in zip(*np.nonzero(walk)):
            o = owner[x, z]
            if o < 0 and rs:
                o = int(np.argmin((la - A[x, z]) ** 2 + (lb - B[x, z]) ** 2))
            grp[x, z] = lg[o] if o >= 0 else "common"
        doors = np.array([((d[0] + d[2]) / 2, (d[1] + d[3]) / 2) for d in PLANS["floors"][str(f)]["doors"]] or [(1e9, 1e9)])
        wallm = room & ~walk
        cost = np.full(room.shape, np.inf)
        for c in zip(*np.nonzero(wallm)):
            cost[c] = 1.0 + 0.3 * min(5.0, float(np.min(np.hypot(doors[:, 0] - A[c], doors[:, 1] - B[c]))))
        opened = set()

        def bridge(src, tgt):
            """Cheapest run of at most three wall cells from a cell of src to a cell of tgt (or None)."""
            pq, best, prev = [], {}, {}
            for c in zip(*np.nonzero(src)):
                for dx, dz in NB4:
                    m = (c[0] + dx, c[1] + dz)
                    if 0 <= m[0] < self.nx and 0 <= m[1] < self.nz and wallm[m] and cost[m] < best.get(m, np.inf):
                        best[m] = cost[m]
                        prev[m] = None
                        heapq.heappush(pq, (cost[m], 1, m))
            while pq:
                d, k, m = heapq.heappop(pq)
                if d > best.get(m, np.inf):
                    continue
                if any(0 <= m[0] + dx < self.nx and 0 <= m[1] + dz < self.nz and tgt[m[0] + dx, m[1] + dz]
                       for dx, dz in NB4):
                    path = []
                    while m is not None:
                        path.append(m)
                        m = prev[m]
                    return path
                if k >= 3:
                    continue
                for dx, dz in NB4:
                    n = (m[0] + dx, m[1] + dz)
                    if 0 <= n[0] < self.nx and 0 <= n[1] < self.nz and wallm[n] and d + cost[n] < best.get(n, np.inf):
                        best[n] = d + cost[n]
                        prev[n] = m
                        heapq.heappush(pq, (d + cost[n], k + 1, n))
            return None

        def open_path(path, g):
            for c in path:
                sub[c[0], c[1], ys + 1:ys + 3] = AIR
                walk[c] = True
                wallm[c] = False
                grp[c] = g
                opened.add(c)

        # 1. the parts of one flat (or of the common spaces) are joined
        groups = sorted({g for g in grp[walk] if g is not None}, key=str)
        gmask = {g: walk & (grp == g) for g in groups}
        for g in groups:
            for _ in range(30):
                m = walk & (grp == g)
                lab, n = ndimage.label(m)
                if n <= 1:
                    break
                sizes = ndimage.sum(m, lab, index=np.arange(1, n + 1))
                main = lab == int(np.argmax(sizes)) + 1
                path = bridge(main, m & ~main)
                if path is None:
                    break
                open_path(path, g)
        # 2. flats still shut are joined to a common space (their entrance door)
        for _ in range(60):
            lab, n = ndimage.label(walk)
            common = walk & (grp == "common")
            reached = np.isin(lab, np.unique(lab[common]))
            # the upper floor of a maisonette is reached by its own stair, not from the stair hall
            todo = walk & ~reached & ~np.isin(grp, [g for g in UPPER.get(f, ())] or ["-"])
            if not todo.any():
                break
            path = bridge(common, todo)
            if path is None:
                break
            open_path(path, "common")
        self.rep.setdefault("opened", {})[f] = len(opened)
        self.grp[f] = grp
        out = set(opened)
        for c in opened:
            out |= {(c[0] + dx, c[1] + dz) for dx, dz in NB4}
        return out

    def _unblock(self, f, walk0):
        """Take out the furniture that cuts a room's floor in two (on the block grid a counter or a bed can
        fill a whole corridor): within every walkable area, each part bigger than two blocks is joined to the
        biggest part through the fewest furniture blocks."""
        from scipy import ndimage
        sub = self.sub
        ys = self.slab_y(f)
        passable = {AIR, self.bid("light[level=13,waterlogged=false]"), self.bid("red_carpet")}
        pid = np.array(sorted(passable))
        ok = walk0 & np.isin(sub[:, :, ys + 1], pid) & np.isin(sub[:, :, ys + 2], pid)
        lab0, n0 = ndimage.label(walk0)
        removed = 0
        for k in range(1, n0 + 1):
            comp = lab0 == k
            for _ in range(50):
                lab, n = ndimage.label(ok & comp)
                if n <= 1:
                    break
                sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
                main = int(np.argmax(sizes)) + 1
                small = [i + 1 for i in range(n) if i + 1 != main and sizes[i] > 2]
                if not small:
                    break
                # 0-1 BFS from the small part to the main part through the component
                src = small[0]
                dist = {}
                prev = {}
                dq = deque()
                for c in zip(*np.nonzero(lab == src)):
                    dist[c] = 0
                    dq.append(c)
                goal = None
                while dq:
                    c = dq.popleft()
                    if lab[c] == main:
                        goal = c
                        break
                    for dx, dz in NB4:
                        m = (c[0] + dx, c[1] + dz)
                        if not (0 <= m[0] < self.nx and 0 <= m[1] < self.nz) or not comp[m]:
                            continue
                        w = 0 if ok[m] else 1
                        if m not in dist or dist[c] + w < dist[m]:
                            dist[m] = dist[c] + w
                            prev[m] = c
                            (dq.appendleft if w == 0 else dq.append)(m)
                if goal is None:
                    break
                c = goal
                while c in prev:
                    if not ok[c]:
                        for cc in [c] + [(c[0] + dx, c[1] + dz) for dx, dz in NB4]:
                            # a bed goes as a whole
                            if cc == c or "_bed" in self.P.states[sub[cc[0], cc[1], ys + 1]]:
                                if cc != c and not ("_bed" in self.P.states[sub[c[0], c[1], ys + 1]]):
                                    continue
                                if 0 <= cc[0] < self.nx and 0 <= cc[1] < self.nz and walk0[cc]:
                                    for y in (ys + 1, ys + 2):
                                        if sub[cc[0], cc[1], y] not in passable:
                                            sub[cc[0], cc[1], y] = AIR
                                    ok[cc] = True
                        removed += 1
                    c = prev[c]
        self.rep.setdefault("unblocked", {})[f] = removed

    def _cut_ok(self, c, walk0, ys, passable):
        """Furniture may go in c only if the free cells around c stay connected without it."""
        sub = self.sub

        def open_(m):
            return (0 <= m[0] < self.nx and 0 <= m[1] < self.nz and walk0[m] and
                    sub[m[0], m[1], ys + 1] in passable and sub[m[0], m[1], ys + 2] in passable)
        nbs = [(c[0] + dx, c[1] + dz) for dx, dz in NB4]
        nbs = [m for m in nbs if open_(m)]

        def pocket(m):
            # a nook of at most two cells (the notches of a 45-degree wall) may be shut off
            seen, dq = {c, m}, deque([m])
            while dq:
                q = dq.popleft()
                for dx, dz in NB4:
                    n = (q[0] + dx, q[1] + dz)
                    if n not in seen and open_(n):
                        seen.add(n)
                        dq.append(n)
                        if len(seen) > 3:
                            return False
            return True
        nbs = [m for m in nbs if not pocket(m)]
        if len(nbs) <= 1:
            return True
        seen = {nbs[0], c}
        dq = deque([nbs[0]])
        want = set(nbs[1:])
        while dq and want and len(seen) < 600:
            m = dq.popleft()
            want.discard(m)
            for dx, dz in NB4:
                n = (m[0] + dx, m[1] + dz)
                if n not in seen and open_(n):
                    seen.add(n)
                    dq.append(n)
        return not want

    def _furnish(self, f, free, code_of, owner, rs, labels, door_cells, cls_at, walk0):
        sub = self.sub
        ys = self.slab_y(f)
        h = (STOREY0 if f == 1 else STOREY) - 1
        A, B = self.A, self.B
        used = set()          # furniture placed
        near_door = set(door_cells)

        def wx(c):
            return int(self.WX[c]), int(self.WZ[c])

        passable = {AIR, self.bid("light[level=13,waterlogged=false]"), self.bid("red_carpet")}

        def isfree(c, by_door=False):
            # the cells at a doorway stay clear, except in the small wet rooms
            return (0 <= c[0] < self.nx and 0 <= c[1] < self.nz and free[c] and c not in used and
                    (by_door or c not in near_door) and self._cut_ok(c, walk0, ys, passable))

        def solid_side(c):
            """Directions in which the cell touches a wall / facade (not a free cell)."""
            return [d for d in NB4 if 0 <= c[0] + d[0] < self.nx and 0 <= c[1] + d[1] < self.nz
                    and not free[c[0] + d[0], c[1] + d[1]] and sub[c[0] + d[0], c[1] + d[1], ys + 1] != AIR]

        groups = {}
        for x, z in zip(*np.nonzero(free)):
            groups.setdefault(int(owner[x, z]), []).append((x, z))
        light = self.bid("light[level=13,waterlogged=false]")
        counts = {}
        for gi, cells in groups.items():
            code = rs[gi][0] if gi >= 0 else code_of[cells[0]]
            counts[code] = counts.get(code, 0) + 1
            # ceiling light near the centroid
            ca, cb = np.mean([A[c] for c in cells]), np.mean([B[c] for c in cells])
            lc = min(cells, key=lambda c: (A[c] - ca) ** 2 + (B[c] - cb) ** 2)
            if sub[lc[0], lc[1], ys + h] == AIR:
                sub[lc[0], lc[1], ys + h] = light
            order = sorted(cells, key=lambda c: _h01(*wx(c), f, "o"))
            if code == "AH":
                self._beds(f, cells, order, isfree, solid_side, used, ys)
            elif code in ("KT", "K"):
                self._kitchen(f, cells, isfree, solid_side, used, ys, cls_at, gi, labels)
            elif code in ("KPH", "WC", "WC/", "KHH"):
                # the WC bowl / basin (a cauldron) against a wall, else anywhere free
                ok = False
                for need_wall, by_door in ((True, False), (True, True), (False, True)):
                    for c in order:
                        if isfree(c, by_door) and (solid_side(c) or not need_wall):
                            sub[c[0], c[1], ys + 1] = self.bid("cauldron")
                            used.add(c)
                            ok = True
                            break
                    if ok:
                        break
                wet = self.rep.setdefault("bathrooms", [0, 0])
                wet[0] += 1
                wet[1] += ok
                if code == "KHH":
                    self._appliances(f, cells, isfree, used, ys, labels, {"PY", "PP/KR", "KR"})
            elif code in ("S", "TALOSAUNA"):
                bench = self.bid("spruce_slab[type=top,waterlogged=false]")
                k = 0
                for c in order:
                    if k < (2 if code == "S" else 6) and isfree(c) and solid_side(c):
                        sub[c[0], c[1], ys + 1] = bench
                        used.add(c)
                        k += 1
            elif code == "VIHERH.":
                for c in order:
                    if isfree(c) and len(solid_side(c)) >= 2:
                        sub[c[0], c[1], ys + 1] = self.bid("azalea_leaves[distance=1,persistent=true,waterlogged=false]")
                        used.add(c)
                        break
            elif code == "OH":
                inner = [c for c in cells if not solid_side(c) and isfree(c)]
                inner.sort(key=lambda c: (A[c] - ca) ** 2 + (B[c] - cb) ** 2)
                for c in inner[:4]:
                    sub[c[0], c[1], ys + 1] = self.bid("red_carpet")
                    used.add(c)
            elif code in ("VAR", "VH", "IRT.", "LJH", "UVV", "LVV", "TALO", "LAJIT-"):
                k = 0
                for c in order:
                    if k < max(1, len(cells) // 6) and isfree(c) and solid_side(c):
                        sub[c[0], c[1], ys + 1] = self.bid("barrel[facing=up,open=false]")
                        used.add(c)
                        k += 1
            elif code in ("KERHOTILA", "KERHO", "ETÄ-"):
                inner = [c for c in cells if not solid_side(c) and isfree(c)]
                inner.sort(key=lambda c: (A[c] - ca) ** 2 + (B[c] - cb) ** 2)
                for c in inner[:2]:
                    sub[c[0], c[1], ys + 1] = self.bid("spruce_slab[type=top,waterlogged=false]")
                    used.add(c)
            elif code == "PESULA":
                k = 0
                for c in order:
                    if k < 4 and isfree(c) and solid_side(c):
                        sub[c[0], c[1], ys + 1] = self.bid("smooth_quartz")
                        used.add(c)
                        k += 1
            elif code == "IV-":
                inner = [c for c in cells if isfree(c) and not solid_side(c)]
                for c in inner[: max(2, len(inner) // 3)]:
                    sub[c[0], c[1], ys + 1:ys + 3] = self.bid("iron_block")
                    used.add(c)
            # built-in cabinets drawn on the plan (white on the floor fill): wardrobes in bedrooms and halls
            if code in ("AH", "VH", "ET", "TK"):
                for c in cells:
                    if isfree(c) and cls_at(A[c], B[c], 5) >= 0.45 and solid_side(c) and code != "ET":
                        sub[c[0], c[1], ys + 1:ys + 3] = self.bid("spruce_planks")
                        used.add(c)
        self.rep.setdefault("rooms", {})[f] = counts

    def _beds(self, f, cells, order, isfree, solid_side, used, ys):
        """A bed with its head against a wall (two side by side in a big bedroom); in a room where no wall
        place fits, wherever two free cells in a row are."""
        sub = self.sub
        placed = 0
        want = 2 if len(cells) >= 11 else 1

        def put(c, foot, d):
            fac = FACING[d]
            sub[c[0], c[1], ys + 1] = self.bid(f"white_bed[facing={fac},occupied=false,part=head]")
            sub[foot[0], foot[1], ys + 1] = self.bid(f"white_bed[facing={fac},occupied=false,part=foot]")
            used.update({c, foot})

        for strict in (2, 3, 4):
            for c in order:
                if placed >= want or (placed and strict > 2):
                    break
                sides = solid_side(c) if strict < 4 else list(NB4)
                for d in sides:
                    foot = (c[0] - d[0], c[1] - d[1])
                    if foot not in cells or not (isfree(c) and isfree(foot)) or len(solid_side(foot)) >= strict:
                        continue
                    put(c, foot, d)
                    placed += 1
                    # second bed side by side (a double bed) where it fits
                    if placed < want:
                        for p in ((d[1], d[0]), (-d[1], -d[0])):
                            c2, f2 = (c[0] + p[0], c[1] + p[1]), (foot[0] + p[0], foot[1] + p[1])
                            if c2 in cells and f2 in cells and isfree(c2) and isfree(f2) and d in solid_side(c2):
                                put(c2, f2, d)
                                placed += 1
                                break
                    break
            if placed:
                break
        self.rep.setdefault("beds", 0)
        self.rep["beds"] += placed
        self.rep.setdefault("bedrooms", [0, 0])
        self.rep["bedrooms"][0] += 1
        self.rep["bedrooms"][1] += bool(placed)

    def _appliances(self, f, cells, isfree, used, ys, labels, codes, state="smooth_quartz", hgt=1):
        sub = self.sub
        cs = set(cells)
        n = 0
        for code, a, b, fid in labels:
            if code not in codes:
                continue
            gx, gz = _grid(a, b)
            c = (gx - self.x0, gz - self.z0)
            cand = [(c[0] + dx, c[1] + dz) for dx in (0, 1, -1) for dz in (0, 1, -1)]
            for cc in cand:
                if cc in cs and isfree(cc):
                    sub[cc[0], cc[1], ys + 1:ys + 1 + hgt] = self.bid(state)
                    used.add(cc)
                    n += 1
                    break
        return n

    def _kitchen(self, f, cells, isfree, solid_side, used, ys, cls_at, gi, labels):
        sub = self.sub
        A, B = self.A, self.B
        counter = self.bid("smooth_quartz")
        n = 0
        # counters: cabinet fill of the plan inside the kitchen, plus dishwasher / microwave positions
        for c in cells:
            if isfree(c) and cls_at(A[c], B[c], 5) >= 0.35 and solid_side(c):
                sub[c[0], c[1], ys + 1] = counter
                used.add(c)
                n += 1
        n += self._appliances(f, cells, isfree, used, ys, labels, {"APK", "APKV", "MUV"})
        fr = self._appliances(f, cells, isfree, used, ys, labels, {"JK", "PA", "JK/PA"}, "iron_block", 2)
        if n == 0:                                   # nothing drawn here: three counters along a wall
            for c in sorted(cells, key=lambda c: _h01(int(self.WX[c]), int(self.WZ[c]), "k")):
                if n < 3 and isfree(c) and solid_side(c):
                    sub[c[0], c[1], ys + 1] = counter
                    used.add(c)
                    n += 1
        if fr == 0:
            for c in cells:
                if isfree(c) and solid_side(c):
                    sub[c[0], c[1], ys + 1:ys + 3] = self.bid("iron_block")
                    used.add(c)
                    break

    def _voids(self, f, free, cls, cls_at):
        """Double-height living rooms of the C58-C61 maisonettes: floor 4 has no floor fill there."""
        if f != 4:
            return
        ys = self.slab_y(f)
        n = 0
        for x, z in zip(*np.nonzero(free & (self.sec == SEC["tong"]))):
            a, b = self.A[x, z], self.B[x, z]
            if a > 56.0 and cls_at(a, b, 0) > 0.95:
                self.sub[x, z, ys] = AIR
                n += 1
        self.rep["void_cells"] = n

    def flat_stairs(self):
        """The inner stair of each maisonette, as a ladder against an inner wall through the upper floor slab:
        where the plan draws the flight (A16, A17), else next to the upper floor's hall (JT / ET label)."""
        sub = self.sub
        A, B = self.A, self.B
        n = 0
        for fid, f in sorted(MAISONETTES.items()):
            ys1, ys2 = self.slab_y(f), self.slab_y(f + 1)
            g1, g2 = self.grp.get(f), self.grp.get(f + 1)
            if g1 is None or g2 is None:
                continue
            # target point: a flight drawn inside the flat on the upper floor, else its hall label
            items = PLANS["floors"][str(f + 1)]["flats"][fid]["items"]
            ia, ib = np.mean([i[1] for i in items]), np.mean([i[2] for i in items])
            tgt = None
            for a0, b0, a1, b1, ax, k in PLANS["floors"][str(f + 1)]["flights"]:
                ma, mb = (a0 + a1) / 2, (b0 + b1) / 2
                if np.hypot(ma - ia, mb - ib) < 8:
                    gx, gz = _grid(ma, mb)
                    if g2[gx - self.x0, gz - self.z0] == fid:
                        tgt = (ma, mb)
                        break
            if tgt is None:
                hall = [i for i in items if i[0] in ("JT", "ET", "PRH")]
                tgt = (hall[0][1], hall[0][2]) if hall else (ia, ib)
            cands = []
            for x, z in zip(*np.nonzero((g1 == fid) & (g2 == fid))):
                if any(sub[x, z, y] != AIR for y in (ys1 + 1, ys1 + 2, ys2 + 1, ys2 + 2)):
                    continue
                for d in NB4:
                    wx_, wz_ = x + d[0], z + d[1]
                    if not (0 <= wx_ < self.nx and 0 <= wz_ < self.nz):
                        continue
                    col = sub[wx_, wz_, ys1 + 1:ys2 + 1]
                    if (col != AIR).all() and "white_concrete" in self.P.states[sub[wx_, wz_, ys1 + 1]]:
                        cands.append((np.hypot(A[x, z] - tgt[0], B[x, z] - tgt[1]), x, z, d))
                        break
            if not cands:
                continue
            _, x, z, d = min(cands)
            fac = FACING[(-d[0], -d[1])]
            sub[x, z, ys1 + 1:ys2 + 1] = self.bid(f"ladder[facing={fac},waterlogged=false]")
            n += 1
        self.rep["flat_stairs"] = n

    # -------------------------------------------------------------- 6. stairs and lifts
    def stairs(self):
        sub = self.sub
        A, B = self.A, self.B
        lifts = [l for l in PLANS["floors"]["1"]["lifts"] if 0 < l[0] < 67 and 0 < l[1] < 52]
        core = self.bid("polished_andesite")
        shaft = self.bid("iron_block")
        rep = []
        for a0, b0, a1, b1 in lifts:
            m = (A >= a0 - 0.25) & (A <= a1 + 0.25) & (B >= b0 - 0.25) & (B <= b1 + 0.25)
            xs, zs = np.nonzero(m)
            if not len(xs):
                gx, gz = _grid((a0 + a1) / 2, (b0 + b1) / 2)
                xs, zs = np.array([gx - self.x0]), np.array([gz - self.z0])
            sx0, sx1, sz0, sz1 = xs.min(), xs.max(), zs.min(), zs.max()
            top = int(self.nst[(sx0 + sx1) // 2, (sz0 + sz1) // 2])
            # the lift shaft: solid from the ground floor to the top storey's ceiling
            sub[sx0:sx1 + 1, sz0:sz1 + 1, GB + 1:self.top_y(top)] = shaft
            # the stair winds around it: one step up per ring cell, landing on every floor
            ring = ([(x, sz0 - 1) for x in range(sx0 - 1, sx1 + 2)] + [(sx1 + 1, z) for z in range(sz0, sz1 + 2)] +
                    [(x, sz1 + 1) for x in range(sx1, sx0 - 2, -1)] + [(sx0 - 1, z) for z in range(sz1, sz0 - 1, -1)])
            L = len(ring)
            # start where the floor-1 stair hall is (its PRH label)
            prh = [w for w in PLANS["floors"]["1"]["labels"] if w[0] == "PRH" and
                   np.hypot(w[1] - (a0 + a1) / 2, w[2] - (b0 + b1) / 2) < 6]
            if prh:
                gx, gz = _grid(prh[0][1], prh[0][2])
                tx, tz = gx - self.x0, gz - self.z0
                i0 = int(np.argmin([(x - tx) ** 2 + (z - tz) ** 2 for x, z in ring]))
            else:
                i0 = 0
            levels = {LV[k]: k + 1 for k in range(top)}
            last = LV[top - 1]
            for i in range(0, last + 1):
                x, z = ring[(i0 + i) % L]
                nx_, nz_ = ring[(i0 + i + 1) % L]
                y = GB + i
                below = GB + max(1, i - L + 4)
                if i > 0:
                    sub[x, z, below:y] = core          # solid under the step (keeps headroom below)
                if i in levels:
                    sub[x, z, y] = core                # landing = floor level
                else:
                    sub[x, z, y] = self.bid(f"stone_brick_stairs[facing={FACING[(nx_ - x, nz_ - z)]},half=bottom,"
                                            f"shape=straight,waterlogged=false]")
                sub[x, z, y + 1:min(y + 4, self.top_y(top))] = AIR
            # the floors around the stair: stair-hall finish on each landing level
            rep.append(dict(lift=[round(a0, 1), round(b0, 1)], floors=top, ring=L))
        # the stair to the access gallery (bump, floors 1-3): a ladder against its outer wall
        bump = self.foot & (self.sec == SEC["bump"])
        cand = [(x, z) for x, z in zip(*np.nonzero(bump & ~self.shellm[1]))]
        for x, z in sorted(cand, key=lambda c: -B[c]):
            out = [d for d in NB4 if self.shellm[1][x + d[0], z + d[1]]]
            if out:
                d = out[0]
                fac = FACING[(-d[0], -d[1])]
                sub[x, z, GB + 1:self.slab_y(3) + 1] = self.bid(f"ladder[facing={fac},waterlogged=false]")
                break
        self.rep["stairs"] = rep

    # -------------------------------------------------------------- 7. roof boxes
    def roof_items(self):
        sub = self.sub
        n = 0
        for a, b, da, db, kind, fl in PLANS["roof"]:
            small = da <= 1.25 and db <= 1.25
            m = (np.abs(self.A - a) <= max(da / 2, 0.5)) & (np.abs(self.B - b) <= max(db / 2, 0.5)) & (self.nst == fl)
            if not m.any():
                gx, gz = _grid(a, b)
                c = (gx - self.x0, gz - self.z0)
                if self.nst[c] != fl:
                    continue
                m = np.zeros_like(m)
                m[c] = True
            st = self.bid("andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]") if small \
                else self.bid("daylight_detector[inverted=false,power=0]")
            for x, z in zip(*np.nonzero(m)):
                if not self.shellm[fl][x, z]:
                    sub[x, z, self.top_y(fl) + 1] = st
                    n += 1
        self.rep["roof_cells"] = n

    # -------------------------------------------------------------- 8. courtyard
    def _ground(self, mask):
        """Ground level per cell of mask: GB, raised in steps of at most one block towards higher terrain
        around it (the Tongankuja side lies 2-3 blocks higher in the world)."""
        t = np.full(mask.shape, -999, np.int32)
        t[mask] = GB
        yt = self.ytop[self.x0:self.x0 + self.nx, self.z0:self.z0 + self.nz].astype(np.int32)
        fixed = ~mask & ~self.foot & ~self.bandm
        for _ in range(6):
            for dx, dz in NB4:
                src = np.full(mask.shape, -999, np.int32)
                xs = slice(max(dx, 0), self.nx + min(dx, 0))
                xd = slice(max(-dx, 0), self.nx + min(-dx, 0))
                zs = slice(max(dz, 0), self.nz + min(dz, 0))
                zd = slice(max(-dz, 0), self.nz + min(-dz, 0))
                nb = np.where(fixed, yt, t)
                src[xd, zd] = nb[xs, zs]
                t = np.where(mask, np.maximum(t, src - 1), t)
        return t

    def courtyard(self):
        sub = self.sub
        Cj = PLANS["court"]
        cls = _unpack(Cj["cls"], Cj["shape"])
        a0, a1, b0, b1 = Cj["box"]
        res = Cj["res"]
        m = self.court
        t = self._ground(m)
        mats = {0: "grass_block[snowy=false]", 1: "moss_block", 2: "light_gray_concrete_powder", 3: "sand",
                4: "spruce_planks", 5: "smooth_sandstone", 6: "gravel"}
        plants = ["short_grass", "fern", "short_grass", "oxeye_daisy", "azure_bluet", "short_grass"]
        counts = {}
        for x, z in zip(*np.nonzero(m)):
            a, b = self.A[x, z], self.B[x, z]
            i, j = int((a - a0) / res), int((b - b0) / res)
            k = int(cls[i, j]) if 0 <= i < cls.shape[0] and 0 <= j < cls.shape[1] else 0
            y = int(t[x, z])
            yt = self.ytop_at(x, z)
            col = sub[x, z]
            if yt < y:
                col[yt + 1:y] = self.bid("dirt")
            col[y] = self.bid(mats[k])
            col[y + 1:] = AIR
            counts[mats[k].split("[")[0]] = counts.get(mats[k].split("[")[0], 0) + 1
            if k == 1:
                hh = _h01(int(self.WX[x, z]), int(self.WZ[x, z]), "pl")
                if hh < 0.45:
                    col[y + 1] = self.bid(plants[int(hh * 100) % len(plants)])
        self.ctx_ytop_update(m, t)
        # waste shelter: timber slats on posts with a green roof
        sh = Cj.get("shelter")
        if sh:
            poly = [tuple(p) for p in sh]
            inner = _in_poly(self.A, self.B, poly)
            cen = np.mean(np.array(poly), axis=0)
            edge = np.zeros_like(inner)
            for x, z in zip(*np.nonzero(inner)):
                if any(not inner[x + dx, z + dz] for dx, dz in NB4):
                    edge[x, z] = True
            # open towards the courtyard path: the long side facing the yard centre
            for x, z in zip(*np.nonzero(inner)):
                y = int(t[x, z]) if m[x, z] else GB
                col = sub[x, z]
                col[y] = self.bid("smooth_stone")
                col[y + 1:y + 4] = AIR
                if edge[x, z]:
                    toward = (self.A[x, z] - cen[0]) * (32.0 - cen[0]) + (self.B[x, z] - cen[1]) * (45.0 - cen[1]) > 0
                    gap = toward and abs((self.B[x, z] - cen[1])) < 2.5
                    if not gap:
                        col[y + 1:y + 3] = self.bid("spruce_planks") if _h01(int(self.WX[x, z]), int(self.WZ[x, z]), "s") < 0.5 \
                            else self.bid("spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
                elif _h01(int(self.WX[x, z]), int(self.WZ[x, z]), "bin") < 0.25:
                    col[y + 1] = self.bid("barrel[facing=up,open=false]")
                col[y + 3] = self.bid("moss_block")
        # raised beds
        for a, b in Cj.get("beds", []):
            gx, gz = _grid(a, b)
            c = (gx - self.x0, gz - self.z0)
            if m[c]:
                y = int(t[c])
                sub[c[0], c[1], y + 1] = self.bid("podzol[snowy=false]")
        # trees and shrubs (discs of the plan)
        nt = 0
        for a, b, dia, kind in Cj["trees"]:
            gx, gz = _grid(a, b)
            c = (gx - self.x0, gz - self.z0)
            if not (0 <= c[0] < self.nx and 0 <= c[1] < self.nz) or not (m[c] or self.yardm[c]):
                continue
            wx, wz = int(self.WX[c]), int(self.WZ[c])
            y = int(t[c]) if m[c] else int(self.yard_t[c])
            rng = np.random.default_rng(zlib.crc32(f"{wx},{wz},tree".encode()))
            if dia < 2.6:
                leaf = "flowering_azalea_leaves" if kind == "blossom" else "azalea_leaves"
                sub[c[0], c[1], y + 1] = self.bid(f"{leaf}[distance=1,persistent=true,waterlogged=false]")
                if dia >= 1.8:
                    for dx, dz in NB4[:2]:
                        if sub[c[0] + dx, c[1] + dz, y + 1] == AIR:
                            sub[c[0] + dx, c[1] + dz, y + 1] = self.bid(f"{leaf}[distance=1,persistent=true,waterlogged=false]")
                continue
            if kind == "conifer":
                tk, hgt = "spruce", 7 + 2 * _h01(wx, wz, "h")
            elif kind == "blossom":
                tk, hgt = "cherry", 4.5 + dia * 0.3
            else:
                tk = "birch" if _h01(wx, wz, "k") < 0.5 else "oak"
                hgt = 4.0 + dia * 0.6
            place = self.ctx.get("place_tree")
            if place is not None:
                place(self.G, c[0] + self.x0, c[1] + self.z0, y + 1, tk, hgt, rng)
                nt += 1
        self.rep["court"] = dict(cells=int(m.sum()), surfaces=counts, trees=nt)

    def ctx_ytop_update(self, m, t):
        yt = self.ytop[self.x0:self.x0 + self.nx, self.z0:self.z0 + self.nz]
        yt[m] = t[m]

    # -------------------------------------------------------------- 9. private yards (Tongankuja side)
    def yards(self):
        sub = self.sub
        m = self.yardm
        t = self._ground(m)
        self.yard_t = t
        wall = self.bid(MID)
        # yard partitions: the party walls of the ground-floor maisonettes, continued to the street wall
        parts = []
        for w in PLANS["floors"]["1"]["walls"]:
            if abs(w[1] - w[3]) < 0.05 and min(w[0], w[2]) < 53 and max(w[0], w[2]) > 61 and 16 < w[1] < 36.5:
                parts.append(w[1])
        for x, z in zip(*np.nonzero(m)):
            a, b = self.A[x, z], self.B[x, z]
            y = int(t[x, z])
            col = sub[x, z]
            yt = self.ytop_at(x, z)
            if yt < y:
                col[yt + 1:y] = self.bid("dirt")
            deck = a < YARDS[0] + 1.6
            col[y] = self.bid("spruce_planks" if deck else "grass_block[snowy=false]")
            col[y + 1:] = AIR
            street = a > YARDS[1] - 0.75
            party = any(abs(b - pb) < 0.5 for pb in parts) or b > YARDS[3] - 0.5
            if street or party:
                col[y + 1] = wall                 # the yard walls ("muuri") 1 block
        self.ctx_ytop_update(m, t)
        self.rep["yards"] = dict(cells=int(m.sum()), partitions=len(parts))
