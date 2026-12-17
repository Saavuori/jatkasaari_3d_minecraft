"""Building kit for the satama feature: a writer on world coordinates and the port's furniture.

Every object is built inside a *group* with a fixed world box. A group is built only when the tile grid holds its
whole box, and it writes only inside that box (a write outside raises). Groups never write the same block as another
group (kit.Writer counts such conflicts; test_satama.py checks that there are none). Together this gives the same
blocks in every tile that builds a group, whatever the tile grid.

All coordinates here are world x, z (x = E - 25494400, z = 6672500 - N) and block y.
"""
import math

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

import config as C

SEA_TOP = 62
AIR = 0
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}

# ----------------------------------------------------------------- block states (all have review colours)
ASPHALT = "gray_concrete"
CONCRETE = "light_gray_concrete"
PAINT = "white_concrete"
PAINT_Y = "yellow_concrete"
COPING = "polished_andesite"             # granite / concrete quay coping
FENDER = "black_concrete"               # rubber fender
BOLLARD = "polished_blackstone"         # cast-iron bollard
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "sea_lantern"
GLASS = "glass"
DARK_GLASS = "black_stained_glass"
BLUE_GLASS = "light_blue_stained_glass"
LIGHT = "light[level=15,waterlogged=false]"
SLAB_TOP = "smooth_stone_slab[type=top,waterlogged=false]"
SLAB_LOW = "smooth_stone_slab[type=bottom,waterlogged=false]"
DESK = "smooth_quartz_slab[type=top,waterlogged=false]"
BIN = "cauldron"


def bars(n=False, s=False, e=False, w=False, wet=False):
    return (f"iron_bars[east={str(e).lower()},north={str(n).lower()},south={str(s).lower()},"
            f"waterlogged={str(wet).lower()},west={str(w).lower()}]")


def stairs(facing, block="spruce_stairs", half="bottom"):
    return f"{block}[facing={facing},half={half},shape=straight,waterlogged=false]"


def ladder(facing, wet=False):
    return f"ladder[facing={facing},waterlogged={str(wet).lower()}]"


def door(facing, half, hinge="left"):
    return f"oak_door[facing={facing},half={half},hinge={hinge},open=false,powered=false]"


def h01(x, z, salt=0):
    """Deterministic 0..1 from a world cell."""
    v = (int(x) * 73856093) ^ (int(z) * 19349663) ^ (int(salt) * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


CELL = 128                 # world tiling: a cell is written only by a tile grid that holds its whole 128-block square
READ = 32                  # ... with READ blocks to spare, so every cell an object reads is in the grid too


class Writer:
    """Writes world cells into the tile grid. A cell is written only if the grid holds the whole CELL x CELL world
    square around it (fixed world tiling), so a tile either writes a cell with the full model or not at all.
    Objects take every y level they need from fixed numbers or from the cell itself, never from cells around it,
    so the value of a cell does not depend on which tile computes it. core_only (the build): a tile writes only
    its own core (the base map differs slightly between tiles at their edges, and check.py compares every tile's
    changes with the owner's). exclude / exclude_polys: other features' boxes and footprints, never written."""

    def __init__(self, ctx, exclude=(), exclude_polys=(), core_only=True):
        self.ctx = ctx
        self.G, self.P = ctx["G"], ctx["P"]
        self.ytop = ctx["ytop"]
        self.label = ctx.get("label")
        self.ortho = ctx.get("ortho")
        self.sea = ctx.get("sea")
        self.gx0, self.gz0 = C.GX0, C.GZ0
        self.W, self.D = self.G.shape[0], self.G.shape[1]
        self._ids = {}
        self.exclude = list(exclude)
        # allowed[x, z] in grid coordinates: the world CELL square of the cell lies inside the grid
        tx = np.floor_divide(np.arange(self.W) + self.gx0, CELL)
        tz = np.floor_divide(np.arange(self.D) + self.gz0, CELL)
        m = C.MARGIN if core_only else READ
        okx = (tx * CELL >= self.gx0 + m) & ((tx + 1) * CELL <= self.gx0 + self.W - m)
        okz = (tz * CELL >= self.gz0 + m) & ((tz + 1) * CELL <= self.gz0 + self.D - m)
        self.allowed = okx[:, None] & okz[None, :]
        for x0, z0, x1, z1 in self.exclude:
            a, b = max(x0 - self.gx0, 0), max(z0 - self.gz0, 0)
            c, d = min(x1 - self.gx0, self.W), min(z1 - self.gz0, self.D)
            if a < c and b < d:
                self.allowed[a:c, b:d] = False
        for poly in exclude_polys:
            for x, z in cells_in(poly):
                if self._in(x, z):
                    self.allowed[x - self.gx0, z - self.gz0] = False
        self.core = (self.gx0 + C.MARGIN, self.gz0 + C.MARGIN, self.gx0 + self.W - C.MARGIN,
                     self.gz0 + self.D - C.MARGIN)
        self.counts = {}
        self.signs = []            # [x, y, z, facing, [lines]] for sign blocks (text needs block entities)
        self.writes = 0

    def ok(self, x, z):
        x, z = int(x) - self.gx0, int(z) - self.gz0
        return 0 <= x < self.W and 0 <= z < self.D and bool(self.allowed[x, z])

    def in_core(self, x, z):
        x0, z0, x1, z1 = self.core
        return x0 <= x < x1 and z0 <= z < z1

    # ------------------------------------------------------------- basics
    def id(self, s):
        i = self._ids.get(s)
        if i is None:
            i = self._ids[s] = self.P(s)
        return i

    def count(self, what, n=1, at=None):
        """Count an object for the report once: in the tile whose core holds its anchor cell."""
        if at is None or self.in_core(*at):
            self.counts[what] = self.counts.get(what, 0) + n

    def set(self, x, z, y, state):
        x, z, y = int(x), int(z), int(y)
        if not self.ok(x, z) or not 0 <= y < self.G.shape[2]:
            return
        self.G[x - self.gx0, z - self.gz0, y] = self.id(state) if isinstance(state, str) else state
        self.writes += 1

    def get(self, x, z, y):
        if not self._in(x, z):
            return "minecraft:air"
        return self.P.states[self.G[int(x) - self.gx0, int(z) - self.gz0, int(y)]]

    def _in(self, x, z):
        x, z = int(x) - self.gx0, int(z) - self.gz0
        return 0 <= x < self.W and 0 <= z < self.D

    def gy(self, x, z):
        """Top block of the ground (terrain) at a world cell (64 off the grid; such cells are never written)."""
        return int(self.ytop[int(x) - self.gx0, int(z) - self.gz0]) if self._in(x, z) else 64

    def is_sea(self, x, z):
        return bool(self.sea[int(x) - self.gx0, int(z) - self.gz0]) if self._in(x, z) else False

    def lab(self, x, z):
        if self.label is None or not self._in(x, z):
            return 0
        return int(self.label[int(x) - self.gx0, int(z) - self.gz0])

    def roof(self, x, z):
        """Block y of the 2024 mesh's top voxel at a cell (None where the mesh has nothing)."""
        if not self._in(x, z):
            return None
        t = int(self.ctx["mesh"]["top"][int(x) - self.gx0, int(z) - self.gz0])
        return None if t < -100 else t + 63

    def rgb(self, x, z):
        return self.ortho[int(x) - self.gx0, int(z) - self.gz0] if self._in(x, z) else np.zeros(3)

    def col(self, x, z, y0, y1, state):
        for y in range(int(y0), int(y1) + 1):
            self.set(x, z, y, state)

    def clear(self, x, z, y0, y1=200):
        """Air from y0 to y1 where something is (only changed blocks count as writes)."""
        if not self.ok(x, z):
            return
        g = self.G[int(x) - self.gx0, int(z) - self.gz0]
        for y in range(int(y0), int(y1) + 1):
            if g[y] != AIR:
                self.set(x, z, y, AIR)

    def footprint(self, x, z, building=True):
        """Mark a cell as a feature building / no generic tree or lamp."""
        if not self.ok(x, z):
            return
        if building:
            self.ctx["footprint"][int(x) - self.gx0, int(z) - self.gz0] = True
        self.ctx["tree_skip"][int(x) - self.gx0, int(z) - self.gz0] = True

    def sign(self, x, z, y, facing, lines, wall=True, wood="spruce"):
        """A real sign block; its text is kept in self.signs (writing text needs block entities in mca.py)."""
        if not self.ok(x, z):
            return
        st = f"{wood}_wall_sign[facing={facing},waterlogged=false]" if wall else \
            f"{wood}_sign[rotation={ {'south': 0, 'west': 4, 'north': 8, 'east': 12}[facing]},waterlogged=false]"
        self.set(x, z, y, st)
        if self.in_core(x, z):
            self.signs.append([int(x), int(y), int(z), facing, [str(t)[:15] for t in lines][:4]])
        self.count("sign blocks", at=(x, z))


# ----------------------------------------------------------------- geometry helpers
def cells_in(poly, box=None):
    """World cells whose centres lie in a shapely polygon (optionally clipped to a box)."""
    if not isinstance(poly, shapely.Geometry):
        poly = Polygon(poly)
    x0, z0, x1, z1 = box if box else poly.bounds
    xs = np.arange(math.floor(x0), math.ceil(x1))
    zs = np.arange(math.floor(z0), math.ceil(z1))
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    m = shapely.contains_xy(poly, X + 0.5, Z + 0.5)
    return list(zip(X[m].tolist(), Z[m].tolist()))


def line_cells(a, b, width=1.0):
    """Cells within width/2 of segment a-b (centres)."""
    g = LineString([a, b]).buffer(width / 2.0, cap_style=2)
    return cells_in(g)


def walk(a, b, step=1.0):
    """Points every `step` m from a to b (both ends included)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = max(int(round(np.hypot(*(b - a)) / step)), 1)
    return [tuple(a + (b - a) * t) for t in np.linspace(0, 1, n + 1)]


def unit(a, b):
    d = np.asarray(b, float) - np.asarray(a, float)
    return d / np.hypot(*d)


class Frame:
    """Local frame: u along `direction`, v = u turned 90 degrees: (-u_z, u_x), or (u_z, -u_x) with flip=True."""

    def __init__(self, origin, direction, flip=False):
        self.o = np.asarray(origin, float)
        self.u = np.asarray(direction, float) / np.hypot(*direction)
        self.v = np.array([-self.u[1], self.u[0]]) * (-1.0 if flip else 1.0)

    def w(self, s, t):
        return tuple(self.o + self.u * s + self.v * t)

    def st(self, x, z):
        d = np.array([x + 0.5, z + 0.5]) - self.o
        return float(d @ self.u), float(d @ self.v)

    def rect(self, s0, s1, t0, t1):
        return Polygon([self.w(s0, t0), self.w(s1, t0), self.w(s1, t1), self.w(s0, t1)])

    def box(self, s0, s1, t0, t1, pad=1):
        p = self.rect(s0, s1, t0, t1).bounds
        return (math.floor(p[0]) - pad, math.floor(p[1]) - pad, math.ceil(p[2]) + pad, math.ceil(p[3]) + pad)

    def axis_facing(self, sign_u=1):
        """Cardinal facing closest to +u (or -u)."""
        d = self.u * sign_u
        if abs(d[0]) >= abs(d[1]):
            return "east" if d[0] > 0 else "west"
        return "south" if d[1] > 0 else "north"


def facing_of(vec):
    d = np.asarray(vec, float)
    if abs(d[0]) >= abs(d[1]):
        return "east" if d[0] > 0 else "west"
    return "south" if d[1] > 0 else "north"


def bbox_of(points, pad=2):
    pts = np.asarray(points, float)
    return (math.floor(pts[:, 0].min()) - pad, math.floor(pts[:, 1].min()) - pad,
            math.ceil(pts[:, 0].max()) + pad, math.ceil(pts[:, 1].max()) + pad)


# ----------------------------------------------------------------- pixel font (3 x 5)
FONT = {
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "Q": "010101101110011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111", "0": "111101101101111", "1": "010110010010111",
    "2": "110001010100111", "3": "110001010001110", "4": "101101111001001", "5": "111100110001110",
    "6": "011100111101111", "7": "111001010010010", "8": "111101111101111", "9": "111101111001110",
    " ": "000000000000000", "-": "000000111000000", ".": "000000000000010", "/": "001001010100100",
    "Ä": "101010101111101", "Ö": "101010101101010", ":": "000010000010000", ">": "100010001010100",
    "<": "001010100010001", "&": "010101010101011",
}


def text_bitmap(text):
    """[col][row] booleans, rows top first, 1 empty column between letters."""
    cols = []
    for i, ch in enumerate(text.upper()):
        g = FONT.get(ch, FONT[" "])
        if i:
            cols.append([False] * 5)
        for c in range(3):
            cols.append([g[r * 3 + c] == "1" for r in range(5)])
    return cols


def paint_text(wr, frame, s0, t0, text, state, y=None, scale=1, ground_offset=0):
    """Paint text flat on the ground: letters run along +u, rows along +v (top of the letters at t0)."""
    bm = text_bitmap(text)
    for ci, colv in enumerate(bm):
        for ri, on in enumerate(colv):
            if not on:
                continue
            for a in range(scale):
                for b in range(scale):
                    x, z = frame.w(s0 + ci * scale + a + 0.5, t0 + ri * scale + b + 0.5)
                    x, z = math.floor(x), math.floor(z)
                    if y is None and wr.is_sea(x, z):
                        continue
                    yy = wr.gy(x, z) + ground_offset if y is None else y
                    wr.set(x, z, yy, state)


def board(wr, frame, s0, t, y_top, text, fg=PAINT, bg="black_concrete", posts=True, pad=1, post_state=POST,
          ground_y=None):
    """A sign board standing upright in the plane t = const: text along +u, readable from the +v side.
    Returns the board's cells."""
    bm = text_bitmap(text)
    wcols = len(bm) + 2 * pad
    rows = 5 + 2 * pad
    cells = []
    for ci in range(wcols):
        x, z = frame.w(s0 + ci + 0.5, t + 0.5)
        x, z = math.floor(x), math.floor(z)
        for ri in range(rows):
            y = y_top - ri
            li, lr = ci - pad, ri - pad
            on = 0 <= li < len(bm) and 0 <= lr < 5 and bm[li][lr]
            wr.set(x, z, y, fg if on else bg)
            cells.append((x, z, y))
        if posts and ci in (0, wcols - 1):
            g = wr.gy(x, z) if ground_y is None else ground_y
            for y in range(g + 1, y_top - rows + 1):
                wr.set(x, z, y, post_state)
    wr.count("sign boards", at=cells[0][:2])
    return cells


# ----------------------------------------------------------------- furniture
def light_mast(wr, x, z, height=15, heads=((1, 0), (-1, 0)), base=None):
    """Tall quay / field light mast: a post with lamp heads (sea lanterns) at the top."""
    g = wr.gy(x, z) if base is None else base
    for y in range(g + 1, g + height):
        wr.set(x, z, y, POST)
    top = g + height
    wr.set(x, z, top, "polished_andesite")
    for dx, dz in heads:
        wr.set(x + dx, z + dz, top, LANTERN)
    wr.count("light masts", at=(x, z))


def street_lamp(wr, x, z, height=6):
    g = wr.gy(x, z)
    for y in range(g + 1, g + height):
        wr.set(x, z, y, POST)
    wr.set(x, z, g + height, "lantern[hanging=false,waterlogged=false]")
    wr.count("street lamps", at=(x, z))


def cctv(wr, x, z, height=7):
    g = wr.gy(x, z)
    for y in range(g + 1, g + height):
        wr.set(x, z, y, POST)
    wr.set(x, z, g + height, "polished_blackstone")
    wr.count("CCTV poles", at=(x, z))


def bench(wr, x, z, facing, n=2):
    """n-seat bench along the axis perpendicular to `facing` (people face `facing`)."""
    g = wr.gy(x, z)
    d = (0, 1) if facing in ("east", "west") else (1, 0)
    for k in range(n):
        wr.set(x + d[0] * k, z + d[1] * k, g + 1, stairs(_opp(facing)))
    wr.count("benches", at=(x, z))


def _opp(f):
    return {"east": "west", "west": "east", "north": "south", "south": "north"}[f]


def waste_bin(wr, x, z):
    wr.set(x, z, wr.gy(x, z) + 1, BIN)
    wr.count("waste bins", at=(x, z))


def fence_line(wr, pts, height=2, keep=None):
    """Steel mesh fence (iron bars) along a polyline, connected. keep(x, z) -> False skips a cell (gates)."""
    cells = []
    for a, b in zip(pts[:-1], pts[1:]):
        for p in walk(a, b, 0.5):
            c = (math.floor(p[0]), math.floor(p[1]))
            if not cells or cells[-1] != c:
                cells.append(c)
    # 4-connect diagonal steps
    out = []
    for c in cells:
        if out and abs(c[0] - out[-1][0]) == 1 and abs(c[1] - out[-1][1]) == 1:
            out.append((c[0], out[-1][1]))
        out.append(c)
    s = set(c for c in out if keep is None or keep(*c))
    for (x, z) in s:
        n, so, e, w = (x, z - 1) in s, (x, z + 1) in s, (x + 1, z) in s, (x - 1, z) in s
        g = wr.gy(x, z)
        for y in range(g + 1, g + 1 + height):
            wr.set(x, z, y, bars(n, so, e, w))
    wr.count("fence metres", sum(1 for c in s if wr.in_core(*c)))
    return s


def boom_barrier(wr, frame, s, t0, length, ground=None):
    """Lift-gate boom across a lane: a post at t0 and a red/white arm along +v at 1 m."""
    x, z = (math.floor(v) for v in frame.w(s + 0.5, t0 + 0.5))
    g = wr.gy(x, z) if ground is None else ground
    wr.set(x, z, g + 1, "polished_blackstone")
    wr.set(x, z, g + 2, "polished_blackstone")
    for k in range(1, int(length)):
        x2, z2 = (math.floor(v) for v in frame.w(s + 0.5, t0 + k + 0.5))
        wr.set(x2, z2, g + 2, "red_concrete" if k % 2 else "white_concrete")
    wr.count("lane barriers", at=(x, z))


def checkin_booth(wr, frame, s, t, ground, window_side=-1, text=None):
    """A 2 x 3 m check-in booth (glass, white frame, flat roof) on an island; occupant faces -v (window_side)."""
    cells = []
    for a in range(3):
        for b in range(2):
            x, z = (math.floor(v) for v in frame.w(s + a + 0.5, t + b + 0.5))
            cells.append((x, z, a, b))
    for x, z, a, b in cells:
        wr.set(x, z, ground, "smooth_stone")                   # island kerb
        for y in range(ground + 1, ground + 4):
            edge = a in (0, 2) or True
            if y == ground + 1:
                wr.set(x, z, y, "white_concrete" if edge else AIR)
            elif y == ground + 2:
                wr.set(x, z, y, GLASS)
            else:
                wr.set(x, z, y, "white_concrete" if a in (0, 2) else GLASS)
        wr.set(x, z, ground + 4, "white_concrete")
    # inside: hollow the middle column (person space), desk at the window
    x, z, _, _ = cells[2] if window_side < 0 else cells[3]
    xi, zi, _, _ = cells[3] if window_side < 0 else cells[2]
    wr.set(xi, zi, ground + 1, DESK)
    wr.set(xi, zi, ground + 2, AIR)
    wr.set(x, z, ground + 1, stairs("north", "spruce_stairs"))
    wr.set(x, z, ground + 2, AIR)
    wr.set(xi, zi, ground + 3, LIGHT)
    wr.count("check-in booths", at=(x, z))
    return [(c[0], c[1]) for c in cells]


def bus_shelter(wr, frame, s, t, ground, length=4):
    """Glass bus shelter: back wall along u at t, roof, bench inside, open toward -v."""
    for a in range(length):
        xb, zb = (math.floor(v) for v in frame.w(s + a + 0.5, t + 0.5))
        xf, zf = (math.floor(v) for v in frame.w(s + a + 0.5, t - 0.5))
        for y in (ground + 1, ground + 2):
            wr.set(xb, zb, y, GLASS)
        wr.set(xb, zb, ground + 3, SLAB_LOW)
        wr.set(xf, zf, ground + 3, SLAB_LOW)
        if 0 < a < length - 1:
            wr.set(xf, zf, ground + 1, stairs(facing_of(-frame.v)))
    for a in (0, length - 1):
        xf, zf = (math.floor(v) for v in frame.w(s + a + 0.5, t - 0.5))
        wr.set(xf, zf, ground + 1, GLASS)
        wr.set(xf, zf, ground + 2, GLASS)
    wr.count("bus shelters", at=(xb, zb))


# ----------------------------------------------------------------- quays
def find_edge(wr, p, n, reach=12.0):
    """The quay edge near point p, searching along the normal n (either sign). Returns (land cell, sea cell, sea
    direction as a cardinal (dx, dz)) or None. Reads only cells within `reach` m of p."""
    best = None
    for k in np.arange(-reach, reach + 0.01, 0.5):
        q = np.asarray(p, float) + np.asarray(n, float) * k
        c = (math.floor(q[0]), math.floor(q[1]))
        if wr.is_sea(*c) or wr.gy(*c) < 63:
            continue
        for d in NB4:
            o = (c[0] + d[0], c[1] + d[1])
            if wr.is_sea(*o) and wr.gy(*o) <= SEA_TOP:
                if best is None or abs(k) < best[0]:
                    best = (abs(k), c, o, d)
    return None if best is None else best[1:]


def stations(pts, step, offset=0.0):
    """Points every `step` m along a polyline (arc length from its start, from `offset`), with unit tangents."""
    pts = [np.asarray(p, float) for p in pts]
    out, s0 = [], 0.0
    nxt = offset
    for a, b in zip(pts[:-1], pts[1:]):
        L = float(np.hypot(*(b - a)))
        u = (b - a) / L
        while nxt <= s0 + L + 1e-6:
            out.append((tuple(a + u * (nxt - s0)), tuple(u), nxt))
            nxt += step
        s0 += L
    return out


def quay(wr, pts, name, bollard=13.0, fender=10.0, ladder=50.0, mast=None, mast_h=16, storm_every=4, reach=12.0,
         coping=True, skip=None):
    """Port furniture along a quay edge given roughly by polyline pts: granite coping, bollards (every `storm_every`th
    a heavy storm bollard), rubber fenders on the quay face, ladders down to the water, and quay light masts.
    skip(x, z) -> True leaves a station out (linkspans, other features). Returns the coping cells."""
    cop = set()
    for (p, u, s) in stations(pts, 1.0):
        n = (-u[1], u[0])
        e = find_edge(wr, p, n, reach)
        if e is None:
            continue
        land, sea, d = e
        if skip and skip(*land):
            continue
        if coping and land not in cop:
            cop.add(land)
            g = wr.gy(*land)
            wr.set(land[0], land[1], g, COPING)
        si = int(round(s))
        f = FACING[d]
        if bollard and si % int(bollard) == 0:
            bx, bz = land[0] - d[0], land[1] - d[1]
            storm = (si // int(bollard)) % storm_every == 0
            bollard_at(wr, bx, bz, storm)
            wr.count(f"{name}: bollards", at=(bx, bz))
        if fender and si % int(fender) == 5 and wr.gy(*land) >= 64:
            g = wr.gy(*land)
            for y in range(SEA_TOP - 1, g):
                wr.set(sea[0], sea[1], y, FENDER)
            wr.count(f"{name}: fenders", at=sea)
        elif ladder and si % int(ladder) == 25:
            g = wr.gy(*land)
            for y in range(SEA_TOP - 3, g + 1):
                wr.set(sea[0], sea[1], y, ladder_state(f, wet=y <= SEA_TOP))
            wr.count(f"{name}: ladders", at=sea)
        if mast and si % int(mast) == int(mast) // 2:
            mx, mz = land[0] - 4 * d[0], land[1] - 4 * d[1]
            light_mast(wr, mx, mz, mast_h, heads=((d[0], d[1]), (-d[0], -d[1])))
    return cop


def ladder_state(facing, wet=False):
    return f"ladder[facing={facing},waterlogged={str(wet).lower()}]"


def bollard_at(wr, x, z, storm=False):
    g = wr.gy(x, z)
    wr.set(x, z, g + 1, BOLLARD)
    if storm:
        wr.set(x, z, g + 2, "polished_deepslate_slab[type=bottom,waterlogged=false]")
    wr.count("storm bollards" if storm else "bollards", at=(x, z))


# ----------------------------------------------------------------- OSM port objects (osm_port.json, ODbL)
_OSM = None


def osm_port():
    global _OSM
    if _OSM is None:
        import json
        from pathlib import Path
        _OSM = json.load(open(Path(__file__).resolve().parent / "osm_port.json", encoding="utf-8"))
    return _OSM


def osm_of(harbour, kind):
    return [o for o in osm_port() if o["harbour"] == harbour and o["kind"] == kind]


def port_fences(wr, harbour, near, roads_buffer=3.5, default_h=2):
    """OSM fences (barrier=fence) of a harbour whose middle lies in the shapely geometry `near`, with gaps where an
    OSM service road or street crosses (the gates are not mapped)."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    roads = [LineString(o["pts"]) for o in osm_port() if o["harbour"] == harbour and o["kind"] in
             ("service", "checkin_road") and len(o["pts"]) >= 2]
    cut = unary_union(roads).buffer(roads_buffer) if roads else None
    n = 0
    for o in osm_of(harbour, "fence:fence"):
        pts = o["pts"]
        if len(pts) < 2:
            continue
        mid = LineString(pts).interpolate(0.5, normalized=True)
        if not near.contains(mid):
            continue
        try:
            h = float(str(o["tags"].get("height", default_h)).split()[0])
        except ValueError:
            h = default_h
        h = int(min(max(round(h), 1), 4))
        keep = None if cut is None else (lambda x, z: not cut.contains(Point(x + 0.5, z + 0.5)))
        fence_line(wr, pts, h, keep)
        n += 1
    return n


def parking_bays(wr, poly, stall=2.5, depth=5.0, paint=PAINT):
    """Bay lines along the two longest edges of a parking polygon (world x, z points)."""
    P = Polygon(poly)
    if not P.is_valid or P.area < 60:
        return
    ring = list(P.exterior.coords)
    edges = sorted(((np.hypot(b[0] - a[0], b[1] - a[1]), a, b) for a, b in zip(ring[:-1], ring[1:])),
                   reverse=True)[:2]
    for L, a, b in edges:
        if L < 8:
            continue
        u = unit(a, b)
        fr = Frame(a, u)
        inward = 1 if P.contains(shapely.Point(*fr.w(L / 2, 1.0))) else -1
        k = 0
        s = stall
        while s < L - 1:
            for d in range(1, int(depth) + 1):
                x, z = (math.floor(v) for v in fr.w(s, inward * (d - 0.5)))
                if P.contains(shapely.Point(x + 0.5, z + 0.5)):
                    wr.set(x, z, wr.gy(x, z), paint)
            s += stall
            k += 1
        x, z = (math.floor(v) for v in fr.w(L / 2, inward))
        wr.count("parking bays", k, at=(x, z))


# ----------------------------------------------------------------- rebuilt register buildings
def clear_register(wr, poly, pad=2):
    """Remove the generic register building inside a footprint: the most common building label of its cells, cleared
    above the ground within pad m of the footprint (as l3_makasiini does)."""
    cells = cells_in(poly)
    labs = [wr.lab(x, z) for x, z in cells if wr._in(x, z)]
    labs = [v for v in labs if v]
    if not labs:
        return
    lab = np.bincount(labs).argmax()
    big = poly.buffer(pad)
    for x, z in cells_in(big):
        if wr.ok(x, z) and wr.lab(x, z) == lab:
            wr.clear(x, z, wr.gy(x, z) + 1, 140)


def edge_set(cells):
    st = set(cells)
    return {(x, z) for x, z in cells if any((x + dx, z + dz) not in st for dx, dz in NB4)}


def longest_edge_frame(poly, inward=True):
    """Frame on the footprint's longest edge: u along it, v pointing into the building."""
    ring = list(poly.exterior.coords)
    L, a, b = max(((np.hypot(b[0] - a[0], b[1] - a[1]), a, b) for a, b in zip(ring[:-1], ring[1:])))
    f = Frame(a, (b[0] - a[0], b[1] - a[1]))
    if not poly.contains(shapely.Point(*f.w(L / 2, 2.0))):
        f = Frame(a, (b[0] - a[0], b[1] - a[1]), flip=True)
    return f, L


def old_terminal(wr, name, poly, floors, roof_lo, roof_hi, wall="white_concrete", band=GLASS, roof="gray_concrete",
                 operator=("TALLINK", "blue_concrete"), sign=None, depth=None, solar=False):
    """A rebuilt terminal: rendered walls with ribbon windows on every storey, flat roof at the mesh height, and
    an interior: check-in desks with the operator's colour, seating, a café, toilet rooms, a stair to the upper
    floor(s) and an upper departure lounge. floors: list of floor block y (the first is the ground)."""
    clear_register(wr, poly)
    cells = cells_in(poly)
    rim = edge_set(cells)
    g0 = floors[0]
    for x, z in cells:
        if not wr.ok(x, z):
            continue
        wr.footprint(x, z)
        r = wr.roof(x, z)
        R = int(min(max(r if r is not None else roof_hi, roof_lo), roof_hi))
        for fy in floors:
            wr.set(x, z, fy, "smooth_stone" if fy == g0 else "polished_andesite")
        for y in range(g0 + 1, R):
            if (x, z) in rim:
                rel = [(y - fy) for fy in floors if y > fy]
                k = min(rel) if rel else 0
                st = band if k in (2, 3) else wall
                if y in floors:
                    st = wall
                wr.set(x, z, y, st)
            elif y not in floors:
                wr.set(x, z, y, AIR)
        for fy in floors:
            if (x, z) not in rim and x % 6 == 0 and z % 6 == 0:
                nxt = [f2 for f2 in floors if f2 > fy]
                top = (nxt[0] if nxt else R) - 1
                wr.set(x, z, top, LIGHT)
        wr.set(x, z, R, roof)
        if (x, z) in rim:
            wr.set(x, z, R + 1, wall)                       # parapet
        elif solar and x % 3 != 0 and z % 4 != 0 and not any((x + a, z + b) in rim for a in (-3, 0, 3)
                                                              for b in (-3, 0, 3)):
            wr.set(x, z, R + 1, "daylight_detector[inverted=false,power=0]")     # solar panels (ortho)
    f, L = longest_edge_frame(poly)
    D = depth or 14

    def at(s, t):
        return tuple(math.floor(v) for v in f.w(s, t))

    cs = set(cells)
    # check-in / service desks with a coloured back wall and the operator's name
    op, col = operator
    for s in np.arange(5.0, min(5.0 + 4 * len(op) + 2, L - 6), 1.0):
        c, b = at(s, 4.5), at(s, 2.0)
        if c in cs and c not in rim:
            wr.set(c[0], c[1], g0 + 1, DESK)
        if b in cs and b not in rim:
            for y in range(g0 + 1, g0 + 4):
                wr.set(b[0], b[1], y, col)
    wr.count(f"{name} check-in desks", at=at(6, 4.5))
    # seating rows
    for s in np.arange(6.0, L - 20.0, 1.0):
        for t in (8.5, 9.5, 12.5, 13.5):
            c = at(s, t)
            if c in cs and c not in rim and int(s) % 8 != 0:
                wr.set(c[0], c[1], g0 + 1, stairs(facing_of(f.v if t in (8.5, 12.5) else -f.v)))
    # café
    for s in np.arange(L - 16.0, L - 8.0, 1.0):
        c = at(s, 4.5)
        if c in cs and c not in rim:
            wr.set(c[0], c[1], g0 + 1, DESK)
    for s in (L - 14.0, L - 10.0):
        c = at(s, 8.5)
        if c in cs and c not in rim:
            wr.set(c[0], c[1], g0 + 1, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
    wr.count(f"{name} cafés", at=at(L - 12, 4.5))
    # toilet rooms against the back
    rooms = 0
    for s0 in (L / 2 - 4.0, L / 2 + 1.0):
        rc = cells_in(f.rect(s0, s0 + 5.0, D - 1.0, D + 5.0))
        rc = [c for c in rc if c in cs and c not in rim]
        if len(rc) < 12:
            continue
        rr = edge_set(rc)
        for x, z in rc:
            for y in range(g0 + 1, g0 + 4):
                wr.set(x, z, y, "white_concrete" if (x, z) in rr else AIR)
        door = at(s0 + 2.5, D - 0.5)
        if door in rr:
            fc = facing_of(-f.v)
            wr.set(door[0], door[1], g0 + 1, door_state(fc, "lower"))
            wr.set(door[0], door[1], g0 + 2, door_state(fc, "upper"))
        inner = [c for c in rc if c not in rr]
        for c in inner[:2]:
            wr.set(c[0], c[1], g0 + 1, BIN)
        rooms += 1
    wr.count(f"{name} toilet rooms", rooms, at=at(L / 2, D))
    # stair to the upper floors: a straight cardinal flight near the end of the hall
    if len(floors) > 1:
        sx, sz = at(L - 22.0, D - 3.0)
        rise = floors[1] - g0
        d = (1, 0) if abs(f.u[0]) >= abs(f.u[1]) else (0, 1)
        fc = {(1, 0): "east", (0, 1): "south"}[d]
        ok = all((sx + d[0] * k, sz + d[1] * k) in cs and (sx + d[0] * k, sz + d[1] * k) not in rim
                 for k in range(rise + 1))
        if ok:
            for k in range(rise):
                x, z = sx + d[0] * k, sz + d[1] * k
                y = g0 + 1 + k
                wr.set(x, z, y, stairs(fc, "stone_brick_stairs"))
                for yy in range(y + 1, y + 4):
                    wr.set(x, z, yy, AIR)
            wr.count(f"{name} stairs", at=(sx, sz))
        # upper lounge seating on every upper floor
        for fy in floors[1:]:
            for x, z in cells:
                if (x, z) in rim or not wr.ok(x, z):
                    continue
                s, t = f.st(x, z)
                if 3 < t < D + 6 and 4 < s < L - 26 and int(t) % 5 in (1, 2) and int(s) % 9 != 0:
                    wr.set(x, z, fy + 1, stairs(facing_of(f.v if int(t) % 5 == 1 else -f.v)))
            wr.count(f"{name} lounge floors", at=at(10, 10))
    if sign:
        txt, ytop, fg, bg = sign
        width = len(text_bitmap(txt)) + 2
        s0 = max((L - width) / 2.0, 0.0)
        board(wr, Frame(f.w(0, -0.6), f.u, flip=True), s0, 0.0, ytop, txt, fg=fg, bg=bg, posts=False)
    return f, L


def door_state(facing, half):
    return door(facing, half)


def linkspan(wr, name, face, axis, length, half, deck_y=65, towers=True):
    """A ro-ro linkspan: deck hinged on the quay (s = length) with its seaward face at s = 0, yellow edges, side
    rails, a pontoon under the face and a two-tower lifting gantry."""
    f = Frame(face, axis)
    for x, z in cells_in(f.rect(0, length, -half, half)):
        s, t = f.st(x, z)
        e = abs(t) > half - 1
        wr.set(x, z, deck_y, "yellow_concrete" if e or s < 1 else "light_gray_concrete")
        for yy in range(deck_y + 1, deck_y + 4):
            wr.set(x, z, yy, AIR)
        if e:
            wr.set(x, z, deck_y + 1, bars())
        if s < 3:
            for yy in range(SEA_TOP - 2, deck_y):
                wr.set(x, z, yy, "gray_concrete")
        wr.footprint(x, z, building=False)
    if towers:
        for t in (-half - 1.0, half):
            for s in (0.5, 1.5):
                x, z = (math.floor(v) for v in f.w(s, t + 0.5))
                for y in range(SEA_TOP - 2 if wr.is_sea(x, z) else wr.gy(x, z) + 1, deck_y + 12):
                    wr.set(x, z, y, "iron_block" if s < 1 else "light_gray_concrete")
        for t in np.arange(-half - 1.0, half + 1.0, 0.5):
            x, z = (math.floor(v) for v in f.w(1.0, t))
            wr.set(x, z, deck_y + 12, "yellow_concrete")
    wr.count("linkspans", at=tuple(math.floor(v) for v in f.w(length / 2, 0)))
    return f
