"""Lived-in interiors for generic register buildings: the rule-based generator of living_city.

The plain map builds every register building as a shell (walls, windows, one floor per storey, light
blocks, a street door, a ladder). This library fits such a shell out for villagers and players:

    shell = Shell.read(G, P, building, gx0, gz0)     # what the plain map built, read back from the grid
    plans = plan_building(shell, info)               # per part: storeys, stairs, corridors, rooms, jobs
    Writer(P).building(plan)                         # blocks into the grid, block entities and mobs

Everything is decided from the register (footprint, use, number of flats), the grid (height, walls,
windows, doors) and OSM (entrances, shops), with randomness seeded by the building id and world cells, so
every tile gives the same result. The outside of a building is kept, except that windows move up or down
with the new storey heights. cityplan.py holds what is decided for the whole map (kinds, villager
budget, bell sites). See research.md for the rules and what is guessed.
"""
import math
from collections import deque

import numpy as np

import cityplan as CP
from cityplan import h01

GALLERY_DEPTH = 6            # wings up to 12 blocks wide inside get a corridor along one wall
PITCH = 4                    # floor to floor: 3 blocks of air (the plain map often has 3 = 2 of air)
FLOOR_BLOCKS = ("birch_planks", "polished_andesite")      # what build.build_buildings lays as floors
LEAVES = ("oak_leaves", "birch_leaves", "spruce_leaves")   # street trees reach into shells: cleared
SOFT = ("air", "light", "ladder") + LEAVES                 # shell interior besides the floors
NOT_ROOF = ("air", "light", "oak_leaves", "birch_leaves", "spruce_leaves", "oak_log", "birch_log",
            "spruce_log", "snow")
PLANTS = ("air", "light", "short_grass", "tall_grass", "fern", "dandelion", "poppy", "oxeye_daisy",
          "cornflower", "azure_bluet", "allium", "pink_tulip", "snow")
# ground a bell may stand on: yards, squares and paths (not lawns, not asphalt, not sports surfaces)
BELL_GROUND = ("polished_andesite", "stone_bricks", "gravel", "sand", "dirt_path", "smooth_stone", "andesite",
               "stone", "tuff", "light_gray_concrete", "packed_mud", "polished_diorite", "calcite")
# ground a vegetable plot may take: lawn and bare soil (no bell stands on these, so the two never compete)
PLOT_GROUND = ("grass_block", "dirt", "coarse_dirt", "moss_block", "podzol")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
WALK = 40                    # corridor steps from a villager's door to the room it works in, at most
MIN_PART = 24                # inside cells: a smaller part of a footprint stays a shell
TOWER = 8                    # storeys from this one up: flats without chests


# ---------------------------------------------------------------- palette lookups
_NAME = {}
_LUT = {}


def name_of(state):
    n = _NAME.get(state)
    if n is None:
        n = _NAME[state] = state.split("[")[0].split(":")[-1]
    return n


def luts(P):
    """Boolean lookup arrays over the palette ids (made again when the palette has grown)."""
    key = id(P)
    got = _LUT.get(key)
    if got is None or got["n"] != len(P.states):
        names = [name_of(s) for s in P.states]
        arr = lambda group: np.array([n in group for n in names], bool)
        got = _LUT[key] = dict(n=len(names), names=names, soft=arr(SOFT), notroof=arr(NOT_ROOF),
                               floor=arr(FLOOR_BLOCKS), plant=arr(PLANTS), water=arr(("water", "bubble_column")),
                               bell=arr(BELL_GROUND), grass=arr(PLOT_GROUND), rail=arr(("rail", "powered_rail")), leaf=arr(LEAVES))
    return got


# ---------------------------------------------------------------- the shell, read from the grid
class Shell:
    """A register building as the plain map built it. Arrays are [x, z] over the footprint window
    (world origin x0, z0, PAD spare cells on every side); y values are world y."""

    @classmethod
    def read(cls, G, P, b, gx0, gz0, pad=CP.PAD, taken=None, ground=None):
        """(shell, None) or (None, reason). taken[x, z]: grid cells of other features' buildings
        (ctx["footprint"]); ground[x, z]: cells of other features' parks and quarters (ctx["tree_skip"])."""
        s = cls()
        s.b, s.reg_id, s.pr, s.P = b, b.id, b.pr, P
        s.x0, s.z0, s.F = CP.footprint(b.id, pad)
        w, d = s.F.shape
        lx, lz = s.x0 - gx0, s.z0 - gz0
        if lx < 0 or lz < 0 or lx + w > G.shape[0] or lz + d > G.shape[1]:
            return None, "outside this tile grid"
        if s.F.sum() < CP.MIN_AREA:
            return None, "tiny (under 30 cells)"
        if taken is not None and (taken[lx:lx + w, lz:lz + d] & s.F).any():
            return None, "another feature's building"
        if ground is not None and (ground[lx:lx + w, lz:lz + d] & s.F).sum() > 0.1 * s.F.sum():
            return None, "inside another feature's grounds"
        # walls within two cells of another feature's building may be its walls too: no window moves and no
        # door is cut there
        s.shared = CP.excluded_mask(s.x0, s.z0, w, d)          # (not every feature marks its cells in `taken`)
        if taken is not None:
            s.shared = s.shared | taken[lx:lx + w, lz:lz + d]
        s.shared = _dilate(s.shared, 2)
        s.sub = G[lx:lx + w, lz:lz + d]                      # a view: writes go to the tile grid
        L = luts(P)
        solid = ~L["notroof"][s.sub]
        H = s.sub.shape[2]
        s.roof = np.where(s.F, H - 1 - np.argmax(solid[:, :, ::-1], axis=2), 0)      # top block per column
        # ground floor: the lowest floor block with air above, most common level over the footprint
        soft = L["soft"][s.sub]
        cand = L["floor"][s.sub[:, :, :-1]] & soft[:, :, 1:] & s.F[:, :, None]
        cand[:, :, :55] = False
        has = cand.any(axis=2)
        if has.sum() < 0.3 * s.F.sum():
            return None, "not a plain shell: no generic floors"
        first = np.argmax(cand, axis=2)
        vals, cnt = np.unique(first[has], return_counts=True)
        s.gb = gb = int(vals[np.argmax(cnt)])
        ids, cnt = np.unique(s.sub[:, :, gb][s.F & has & (first == gb)], return_counts=True)
        s.floor_id = int(ids[np.argmax(cnt)])
        s.floor_name = name_of(P.states[s.floor_id])
        # the plain map lays the ground floor under every column of the footprint that is not a wall: a
        # hole in it (a stair down, a shaft, another building) means another feature has built here
        broken = int((s.F & (s.sub[:, :, gb] != s.floor_id) & soft[:, :, gb + 1]).sum())
        if broken:
            return None, "not a plain shell: the ground floor is broken"
        # inside = columns with room above the ground floor; wall = the rest of the footprint
        s.inside = s.F & soft[:, :, gb + 1] & soft[:, :, gb + 2] & (s.roof >= gb + 3)
        s.wall = s.F & ~s.inside
        if s.inside.sum() < MIN_PART:
            return None, "no room inside"
        # is it still the plain shell? anything but floors, air, light and the ladder means another
        # feature (or a player) has built in it: leave it alone
        ys = np.arange(H)[None, None, :]
        body = s.inside[:, :, None] & (ys > gb) & (ys < s.roof[:, :, None])
        # a floor is one block of the floor material with air on both sides; the same material in a
        # run is a wall (the plain map takes wall colours from the 3D mesh, polished andesite included)
        isfloor = s.sub == s.floor_id
        isfloor[:, :, 1:-1] &= soft[:, :, 2:] & soft[:, :, :-2]
        isfloor[:, :, gb] = True
        # Inner walls under roof steps are legitimate: a solid run from somewhere up to the roof.
        # top[x, z] = the first block over the ground floor that is not air or a floor: the roof, or the
        # foot of such a wall. Anything soft above it, or a hard block that is not part of that run,
        # is foreign. A storey fits where its ceiling is at or below top.
        hard = ((~soft & ~isfloor) | (ys >= s.roof[:, :, None])) & (ys > gb)
        s.top = np.where(s.inside, np.argmax(hard, axis=2), 0)
        foreign = body & (ys > s.top[:, :, None]) & ~hard
        s.foreign = int((foreign.any(axis=2) & s.inside).sum())
        if s.foreign:
            return None, "not a plain shell: other blocks inside"
        # existing storey floors (most common set of floor levels)
        per_y = (isfloor & s.inside[:, :, None]).sum(axis=(0, 1))
        s.old_slabs = [int(y) for y in np.nonzero(per_y > 0.5 * s.inside.sum())[0] if y >= gb]
        s.lid = np.where(s.inside, np.argmax(~soft & (ys > gb), axis=2), 0)   # first block over the ground floor
        s._others = None
        s.water = L["water"][s.sub[:, :, max(gb - 5, 0):gb + 2]].any(axis=2)
        return s, None

    def others(self):
        """Cells of other register buildings in the window."""
        if self._others is None:
            w, d = self.F.shape
            self._others = CP.building_mask(self.x0, self.z0, w, d) & ~self.F
        return self._others

    def nm(self, x, z, y):
        return name_of(self.P.states[self.sub[x, z, y]])

    def col_names(self, x, z, y0, y1):
        st = self.P.states
        return [name_of(st[i]) for i in self.sub[x, z, y0:y1]]


def rect_all(A, w, h):
    """R[x, z] = A[x:x+w, z:z+h].all() (False where the rectangle leaves the array)."""
    S = np.zeros((A.shape[0] + 1, A.shape[1] + 1), np.int32)
    S[1:, 1:] = np.cumsum(np.cumsum(A, axis=0), axis=1)
    R = np.zeros(A.shape, bool)
    if A.shape[0] >= w and A.shape[1] >= h:
        R[:A.shape[0] - w + 1, :A.shape[1] - h + 1] = (S[w:, h:] - S[:-w, h:] - S[w:, :-h] + S[:-w, :-h]) == w * h
    return R


def rect_sum(A, w, h):
    S = np.zeros((A.shape[0] + 1, A.shape[1] + 1), np.int32)
    S[1:, 1:] = np.cumsum(np.cumsum(A, axis=0), axis=1)
    R = np.zeros(A.shape, np.int32)
    if A.shape[0] >= w and A.shape[1] >= h:
        R[:A.shape[0] - w + 1, :A.shape[1] - h + 1] = S[w:, h:] - S[:-w, h:] - S[w:, :-h] + S[:-w, :-h]
    return R


# ---------------------------------------------------------------- small grid tools (cells are (x, z) tuples)
def cells(mask):
    return set(zip(*(int_list(a) for a in np.nonzero(mask))))


def int_list(a):
    return [int(v) for v in a]


def bfs(starts, free):
    """Steps from the start cells to every cell of the set `free` (4-neighbours)."""
    dist = {c: 0 for c in starts}
    todo = deque(starts)
    while todo:
        x, z = todo.popleft()
        for dx, dz in N4:
            n = (x + dx, z + dz)
            if n in free and n not in dist:
                dist[n] = dist[(x, z)] + 1
                todo.append(n)
    return dist


def components(free):
    """4-connected components of a cell set, biggest first (ties: lowest cell)."""
    left, out = set(free), []
    while left:
        c = min(left)
        comp = set(bfs([c], left))
        left -= comp
        out.append(comp)
    return sorted(out, key=lambda c: (-len(c), min(c)))


def connected(free, must):
    """Are all cells of `must` in `free` and in one 4-connected piece?"""
    must = list(must)
    if not must:
        return True
    if any(m not in free for m in must):
        return False
    seen = bfs([must[0]], free)
    return all(m in seen for m in must)


def wall_distance(free):
    """Chessboard distance of every free cell to the nearest non-free cell (1 = touches one)."""
    d = {}
    layer = [c for c in free if any((c[0] + dx, c[1] + dz) not in free for dx, dz in N8)]
    k = 1
    while layer:
        for c in layer:
            d[c] = k
        nxt = set()
        for x, z in layer:
            for dx, dz in N8:
                n = (x + dx, z + dz)
                if n in free and n not in d:
                    nxt.add(n)
        layer = sorted(nxt)
        k += 1
    return d


def cheap_path(sources, target, free, cost):
    """Cheapest 4-neighbour path from any source cell to target (Dijkstra, deterministic ties)."""
    import heapq
    best = {s: 0.0 for s in sources}
    prev = {}
    heap = [(0.0, s) for s in sorted(sources)]
    heapq.heapify(heap)
    while heap:
        d, c = heapq.heappop(heap)
        if d > best.get(c, 1e18):
            continue
        if c == target:
            break
        for dx, dz in N4:
            n = (c[0] + dx, c[1] + dz)
            if n not in free:
                continue
            nd = d + cost(n)
            if nd < best.get(n, 1e18) - 1e-9:
                best[n] = nd
                prev[n] = c
                heapq.heappush(heap, (nd, n))
    path, c = [], target
    while c in prev:
        path.append(c)
        c = prev[c]
    path.append(c)
    return path[::-1] if c in best and (c in sources) else []



# ---------------------------------------------------------------- stair core
# Local core cells (u along, v across): u 0-1 landing, u 2-3 the two flights, u 4-5 half landing;
# v 0-1 flight up, v 2 the wall between the flights, v 3-4 flight on to the next floor. 5 x 6 inside,
# one more cell of wall around it. A storey of PITCH 4 = 2 steps up, turn, 2 steps up. Blocks for a
# storey with its floor at y = f:  v 0-1: stair f+1 at u 2, stair f+2 at u 3;  half landing f+2 at u 4-5;
# v 3-4: stair f+3 at u 3, stair f+4 at u 2, then the next landing (floor f+4) at u 0-1.
CORE_U, CORE_V = 6, 5


class Core:
    def __init__(self, ox, oz, rot):
        self.ox, self.oz, self.rot = ox, oz, rot             # rot 0..3: the +u direction is N4[rot]

    def cell(self, u, v):
        du = N4[self.rot]
        dv = (-du[1], du[0])                                  # +v: +u turned a quarter
        return self.ox + u * du[0] + v * dv[0], self.oz + u * du[1] + v * dv[1]

    @property
    def du(self):
        return N4[self.rot]

    def inner(self):
        return {self.cell(u, v) for u in range(CORE_U) for v in range(CORE_V)}

    def ring(self):
        inn = self.inner()
        return {(x + dx, z + dz) for x, z in inn for dx, dz in N8} - inn

    def landing(self):
        return {self.cell(u, v) for u in (0, 1) for v in range(CORE_V)}




class Mini:
    """The small stair: two lanes one block wide, 4 x 2 cells. Local cells (u along, v across): lane
    v = 0 goes up from u = 0 (stairs at u 1 and 2), u = 3 is the half landing over both lanes, lane v = 1
    comes back (stairs at u 2 and 1) and arrives at u = 0 on the next storey. Every storey enters and
    leaves at the u = 0 end, through the two cells at u = -1.
    walled=True (blocks of flats): a ring of wall round it with the two-cell opening at u = -1.
    walled=False (houses): open stairs in the room."""
    big = False
    U, V = 4, 2

    def __init__(self, ox, oz, rot, walled=True):
        self.ox, self.oz, self.rot, self.walled = ox, oz, rot, walled
        self.top_k = None                                     # the last storey it reaches (None: all)

    def cell(self, u, v):
        du = N4[self.rot]
        dv = (-du[1], du[0])
        return self.ox + u * du[0] + v * dv[0], self.oz + u * du[1] + v * dv[1]

    @property
    def du(self):
        return N4[self.rot]

    def inner(self):
        return {self.cell(u, v) for u in range(self.U) for v in range(self.V)}

    def ring(self):
        """Cells that become walls."""
        if not self.walled:
            return set()
        inn = self.inner()
        return {(x + dx, z + dz) for x, z in inn for dx, dz in N8} - inn - set(self.gap())

    def gap(self):
        """The two cells of the way in (kept open, three high)."""
        return [self.cell(-1, 0), self.cell(-1, 1)]

    def block(self):
        return self.inner() | self.ring() | set(self.gap())

    def opening(self):
        """(gap cell, gap cell, direction out): the cells just outside are where a storey meets the stairs."""
        d = (-self.du[0], -self.du[1])
        g = self.gap()
        if self.walled:
            return g[0], g[1], d
        return g[0], g[1], d

    def outs(self):
        g0, g1, d = self.opening()
        return [(g0[0] + d[0], g0[1] + d[1]), (g1[0] + d[0], g1[1] + d[1])]

    def landing_cell(self):
        return self.cell(0, 0)


class Big(Core):
    """The pilot's stair core: 6 x 5 inside, two flights two wide, a ring of wall with an opening."""
    big = True

    def __init__(self, ox, oz, rot, opening=None):
        Core.__init__(self, ox, oz, rot)
        self._opening = opening
        self.top_k = None

    def gap(self):
        return [self._opening[0], self._opening[1]]

    def block(self):
        return self.inner() | Core.ring(self)

    def ring(self):
        return Core.ring(self) - set(self.gap())

    def opening(self):
        return self._opening

    def outs(self):
        g0, g1, d = self._opening
        return [(g0[0] + d[0], g0[1] + d[1]), (g1[0] + d[0], g1[1] + d[1])]

    def landing_cell(self):
        return self.cell(0, 2)


def _uniq(masks):
    seen, out = set(), []
    for m in masks:
        k = frozenset(m)
        if k not in seen:
            seen.add(k)
            out.append(m)
    return out


def place_big(shell, masks, door_in):
    """The pilot's core where it fits: inside every storey, tucked against the outer wall, near the street
    door, leaving each storey in one piece. Returns a Big or None."""
    all_k = set.intersection(*masks)
    if len(all_k) < 300:
        return None
    w, d = shell.F.shape
    A = np.zeros((w, d), bool)
    for c in all_k:
        A[c] = True
    AW = A | shell.wall
    door = door_in
    cands = []
    for rot in range(4):
        c0 = Core(0, 0, rot)
        cs = [c0.cell(u, v) for u in (0, CORE_U - 1) for v in (0, CORE_V - 1)]
        mx, mz = min(c[0] for c in cs), min(c[1] for c in cs)
        iw, ih = max(c[0] for c in cs) - mx + 1, max(c[1] for c in cs) - mz + 1
        ok_in = rect_all(A, iw, ih)                           # [x, z] = corner of the inner rectangle
        ok_ring = np.zeros_like(ok_in)
        ok_ring[1:, 1:] = rect_all(AW, iw + 2, ih + 2)[:-1, :-1]
        onwall = np.zeros((w, d), np.int32)
        onwall[1:, 1:] = rect_sum(shell.wall, iw + 2, ih + 2)[:-1, :-1]
        for x, z in zip(*np.nonzero(ok_in & ok_ring)):
            x, z = int(x), int(z)
            if x - 4 < door[0] < x + iw + 3 and z - 4 < door[1] < z + ih + 3:       # keep the door clear
                continue
            ox, oz = x - mx, z - mz
            cx, cz = Core(ox, oz, rot).cell(2, 2)
            cands.append((-int(onwall[x, z]) * 3 + abs(cx - door[0]) + abs(cz - door[1]), rot, ox, oz))
    cands.sort()
    um = _uniq(masks)
    for _, rot, ox, oz in cands[:400]:
        core = Core(ox, oz, rot)
        block = core.inner() | core.ring()
        # opening: two ring cells side by side next to the landing, open to the floor on every storey
        ring = core.ring()
        land = core.landing()
        options = []
        for r in sorted(ring):
            for dx, dz in N4:
                inn_c = (r[0] - dx, r[1] - dz)
                out_c = (r[0] + dx, r[1] + dz)
                if inn_c in land and out_c in all_k and out_c not in block:
                    for sx, sz in ((-dz, dx), (dz, -dx)):          # the second cell beside it
                        r2 = (r[0] + sx, r[1] + sz)
                        if r2 in ring and (r2[0] - dx, r2[1] - dz) in land and \
                                (r2[0] + dx, r2[1] + dz) in all_k and (r2[0] + dx, r2[1] + dz) not in block:
                            options.append((abs(out_c[0] - door[0]) + abs(out_c[1] - door[1]), r, r2, (dx, dz)))
        if not options:
            continue
        _, r, r2, dirn = min(options)
        ok = True
        for m in um:
            free = m - block
            comp = bfs([(r[0] + dirn[0], r[1] + dirn[1])], free)
            # the ground floor stays in one piece with the street door; an upper storey may be cut in
            # two by a lower roof: the stairs must serve its bigger part
            if (m is masks[0] and (len(comp) < 0.92 * len(free) or door_in not in comp)) or \
                    len(comp) < 0.5 * len(free):
                ok = False
                break
        if ok:
            return Big(ox, oz, rot, (r, r2, dirn))
    return None


def place_mini(shell, masks, door_in, walled, outs_in=None, taken=(), ground_share=0.92, upper_share=0.5,
               ground_in=None):
    """The small stair where it fits on every storey of `masks`. outs_in: the cells in front of the way
    in must lie in this set on the top storey (a wing the main stairs do not reach). taken: cells of
    other cores. ground_in: on the ground floor the way in must lie in this set (what the lobby reaches)."""
    all_k = set.intersection(*masks) - set(taken)
    if len(all_k) < 14:
        return None
    walls = cells(shell.wall)
    xs = [c[0] for c in all_k]
    zs = [c[1] for c in all_k]
    cands = []
    for rot in range(4):
        for ox in range(min(xs), max(xs) + 1):
            for oz in range(min(zs), max(zs) + 1):
                if (ox, oz) not in all_k:
                    continue
                core = Mini(ox, oz, rot, walled)
                inn = core.inner()
                if not inn <= all_k:
                    continue
                gap, outs = core.gap(), core.outs()
                if not (gap[0] in all_k and gap[1] in all_k and outs[0] in all_k and outs[1] in all_k):
                    continue
                if outs_in is not None and not (outs[0] in outs_in and outs[1] in outs_in):
                    continue
                if ground_in is not None and not (outs[0] in ground_in and outs[1] in ground_in):
                    continue
                ring = core.ring()
                if not ring <= (all_k | walls):
                    continue
                block = inn | ring | set(gap)
                if door_in is not None and any(max(abs(door_in[0] - c[0]), abs(door_in[1] - c[1])) < 2 for c in block):
                    continue
                around = {(x + dx, z + dz) for x, z in inn for dx, dz in N4} - inn
                onwall = len((ring if walled else around) & walls)
                dd = abs(outs[0][0] - door_in[0]) + abs(outs[0][1] - door_in[1]) if door_in is not None else 0
                cands.append((-onwall * 3 + dd, rot, ox, oz))
    cands.sort()
    um = _uniq(masks)
    for _, rot, ox, oz in cands[:200]:
        core = Mini(ox, oz, rot, walled)
        block = core.block()
        o1 = core.outs()[0]
        ok = True
        for m in um:
            free = m - block - set(taken)
            comp = bfs([o1], free)
            if m is masks[0] and door_in is not None and ground_in is None and \
                    (len(comp) < ground_share * len(free) or door_in not in comp):
                ok = False
                break
            if outs_in is None and len(comp) < upper_share * len(free):
                ok = False
                break
        if ok:
            return core
    return None


# ---------------------------------------------------------------- one storey: corridor and rooms
class Floor:
    """The plan of one storey shape: corridor cells, rooms (each a dict), walls."""


def plan_floor(mask, cores, n_rooms, door_in=None, seed=0, more=()):
    """mask: the storey's inside cells; cores: the stairs that reach this storey. Returns a Floor with
         corridor   cells of the corridor (the lobby on the ground floor)
         rooms      [dict(cells=room cells, door=(wall cell, direction into the room), entry=...)]
         walls      cells that become partition walls
       door_in: the cell just inside the street door (ground floor): the corridor reaches it, and the
       cells inside further street doors (more), so the lobby leads through to the yard."""
    block = set()
    for c in cores:
        block |= c.block()
    starts = [o for c in cores for o in c.outs() if o in mask and o not in block]
    for c in ([door_in] if door_in is not None else []) + list(more):
        if c in mask and c not in block and c not in starts:
            starts.append(c)
    free = set()
    for o in starts:
        if o not in free:
            free |= set(bfs([o], mask - block))               # what can be reached from the stairs / door
    fl = Floor()
    fl.block = block
    if not free:
        fl.free, fl.corridor, fl.rooms, fl.walls = set(), set(), [], set()
        return fl
    wd = wall_distance(free)
    deep = max(wd.values())

    gallery = deep <= GALLERY_DEPTH

    def cost(c):
        if gallery:        # a narrow wing: the corridor runs along one outer wall, rooms take the rest
            return 1.0 + 3.0 * (wd[c] - 1) + 0.01 * h01(seed, c)
        # a deep plan: the corridor keeps to the middle, rooms on both sides get the windows
        return 1.0 + 3.0 * (deep - wd[c]) + 0.01 * h01(seed, c)
    path = set(starts[:2])
    for o in starts[2:]:                                      # further stairs and the street door
        if o not in path:
            p = cheap_path(path, o, free, cost)
            path |= set(p) if p else {o}
    for _ in range(5):                                        # branches towards the far ends
        dist = bfs(sorted(path), free)
        far = max(dist.items(), key=lambda kv: (kv[1], kv[0]))
        if far[1] < (17 if gallery else 12):
            break
        p = cheap_path(path, far[0], free, cost)
        path |= set(p[:max(len(p) - 6, 1)])                   # stop short: the end room wraps round
    corridor = set(path)
    for c in sorted(path):                                    # two wide
        if gallery:                                           # the cells one step in from the wall
            near = [(c[0] + dx, c[1] + dz) for dx, dz in N8]
            corridor |= {n for n in near if n in free and wd[n] <= 2}
        else:                                                 # a 2 x 2 brush along the path
            corridor |= {n for n in ((c[0] + 1, c[1]), (c[0], c[1] + 1), (c[0] + 1, c[1] + 1)) if n in free}
    fl.free, fl.corridor = free, corridor
    rest = free - corridor
    comps = [c for c in components(rest)]
    area = sum(len(c) for c in comps if len(c) >= 16) or 1
    label = {}
    seeds = []
    for comp in comps:
        cand = sorted(c for c in comp if any((c[0] + dx, c[1] + dz) in corridor for dx, dz in N4))
        if len(comp) < 16 or not cand:
            continue                                          # a sliver: stays shut (becomes wall)
        n = max(1, int(round(n_rooms * len(comp) / area)))
        n = min(n, max(1, len(comp) // 36))
        chosen = [cand[0]]
        while len(chosen) < n:
            dist = bfs(chosen, comp)
            nxt = max(cand, key=lambda c: (dist.get(c, 0), c))
            if dist.get(nxt, 0) < 5:
                break
            chosen.append(nxt)
        base = len(seeds)
        seeds += chosen
        dist = {c: (0, base + i) for i, c in enumerate(chosen)}      # multi-source: nearest seed owns
        todo = deque(chosen)
        while todo:
            c = todo.popleft()
            for dx, dz in N4:
                nb = (c[0] + dx, c[1] + dz)
                if nb in comp and nb not in dist:
                    dist[nb] = (dist[c][0] + 1, dist[c][1])
                    todo.append(nb)
        for c, (_, i) in dist.items():
            label[c] = i
    walls = set(rest) - set(label)                            # slivers
    # walls one cell thick, taken from the rooms: a room cell beside the corridor or beside a room with
    # a higher number. Side by side only: across a corner two such wall cells already close the gap.
    for c, i in label.items():
        for dx, dz in N4:
            nb = (c[0] + dx, c[1] + dz)
            if nb in corridor or label.get(nb, -1) > i:
                walls.add(c)
                break
    rooms = []
    for i, sd in enumerate(seeds):
        own = {c for c, j in label.items() if j == i}
        inner = own - walls
        if not inner:
            walls |= own
            continue
        comp = components(inner)
        room = comp[0]
        for extra in comp[1:]:
            walls |= extra
        # the door: a wall cell of this room between a corridor cell and a room cell, straight through
        opts = []
        for w in own & walls:
            for dx, dz in N4:
                if (w[0] - dx, w[1] - dz) in corridor and (w[0] + dx, w[1] + dz) in room:
                    opts.append((abs(w[0] - sd[0]) + abs(w[1] - sd[1]), w, (dx, dz)))
        if not opts or len(room) < 9:
            walls |= room                                      # no way in or a cupboard: shut
            continue
        _, w, d = min(opts)
        rooms.append(dict(cells=room, door=(w, d), entry=(w[0] + d[0], w[1] + d[1]), index=len(rooms)))
    for rm in rooms:
        walls.discard(rm["door"][0])
    fl.rooms, fl.walls = rooms, walls
    return fl



# ---------------------------------------------------------------- furniture
class Fit:
    """Puts furniture into a room without closing anything off: every placed thing keeps the entry and
    all earlier access cells connected, and the free floor stays in one piece."""

    def __init__(self, room, entry):
        self.room = set(room)
        self.free = set(room)
        self.entry = entry
        self.must = [entry]
        self.items = []                 # (cell, dy, state, extra dict or None)
        self.dist = bfs([entry], self.room)

    def walls_of(self, c):
        """Directions (dx, dz) in which the cell touches something that is not this room."""
        return [d for d in N4 if (c[0] + d[0], c[1] + d[1]) not in self.room]

    def can(self, blocked, access=()):
        blocked = set(blocked)
        if not blocked <= self.free or self.entry in blocked or any(m in blocked for m in self.must):
            return False
        left = self.free - blocked
        if any(a not in left for a in access):
            return False
        return len(bfs([self.entry], left)) == len(left)

    def put(self, blocked, access=()):
        if not self.can(blocked, access):
            return False
        self.free -= set(blocked)
        self.must += [a for a in access if a not in self.must]
        return True

    def add(self, cell, dy, state, **extra):
        self.items.append((cell, dy, state, extra or None))

    def wall_cells(self, near_entry=True):
        """Free cells against a wall, nearest the entry first (or farthest)."""
        c = [c for c in self.free if self.walls_of(c) and c != self.entry]
        return sorted(c, key=lambda c: ((self.dist.get(c, 99)) * (1 if near_entry else -1), c))

    def thing(self, state, near_entry=True, skip=(), **extra):
        """One block of furniture against a wall, facing into the room, with a free cell in front."""
        for c in self.wall_cells(near_entry):
            if c in skip:
                continue
            for w in self.walls_of(c):
                front = (c[0] - w[0], c[1] - w[1])
                if front in self.free and self.put([c], [front]):
                    self.add(c, 1, state.format(f=FACING[(-w[0], -w[1])]), **extra)
                    if name_of(state) in POT_ON:
                        self.top(c)
                    return c, front
        return None, None

    def keep(self, cs):
        """Cells that must stay free (the way to the stairs, a second door)."""
        self.must += [c for c in cs if c in self.room and c not in self.must]

    def top(self, c):
        """A potted plant on a full-height piece: villagers jump onto bare tables and workstations, stand
        there and give up their bed. A pot leaves no room to stand."""
        self.add(c, 2, POTS[int(h01(self.entry, c, len(self.room), "pot") * len(POTS))])

    def pattern(self, picks):
        """Furniture on a regular pattern: picks = [(cell, dy, state)]. All of it or nothing: it is kept
        only if the free floor stays in one piece."""
        cs = {c for c, _, _ in picks}
        if not cs or not cs <= self.free or self.entry in cs or any(m in cs for m in self.must):
            return False
        left = self.free - cs
        if len(bfs([self.entry], left)) != len(left):
            return False
        self.free = left
        for c, dy, st in picks:
            self.add(c, dy, st)
            if name_of(st) in POT_ON:
                self.top(c)
        return True


STAIR = "{w}_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
TABLE = "spruce_slab[type=top,waterlogged=false]"
COUNTER = "smooth_quartz_slab[type=top,waterlogged=false]"
FRAME = "spruce_slab[type=bottom,waterlogged=false]"         # a bed base without a bed: no villager claims it
CHEST = "chest[facing={f},type=single,waterlogged=false]"
LIGHT = "light[level=14,waterlogged=false]"
POTS = ("potted_fern", "potted_azure_bluet", "potted_oxeye_daisy", "potted_blue_orchid", "potted_cactus")
# full-height furniture (what stands on it touches it); the seats, bed frames and low workstations stay bare
POT_ON = ("spruce_slab", "smooth_quartz_slab", "smooth_stone_slab", "crafting_table", "chest", "loom",
          "cartography_table", "fletching_table", "smithing_table", "smoker", "blast_furnace", "barrel", "iron_block",
          "green_concrete", "blue_concrete", "brown_concrete", "gray_concrete")


def _bed(ft, key, real):
    """A bed (real: a bed block a villager claims; else a bed base of slabs) with its head on a wall, as
    far from the door as it goes. Returns (foot, head, access) or None."""
    colour = BED_COLOURS[int(h01(key, "bed") * len(BED_COLOURS))]
    for hcell in ft.wall_cells(near_entry=False):
        for w in ft.walls_of(hcell):
            foot = (hcell[0] - w[0], hcell[1] - w[1])
            sides = [(foot[0] + s[0], foot[1] + s[1]) for s in ((-w[1], w[0]), (w[1], -w[0]))]
            sides += [(foot[0] - w[0], foot[1] - w[1])]
            for acc in sides:
                if acc in ft.free and acc not in (hcell, foot) and ft.put([hcell, foot], [acc]):
                    if real:
                        f = FACING[w]                          # the bed points its head at the wall
                        ft.add(foot, 1, f"{colour}_bed[facing={f},occupied=false,part=foot]", kind="bed")
                        ft.add(hcell, 1, f"{colour}_bed[facing={f},occupied=false,part=head]", kind="bed")
                    else:
                        ft.add(foot, 1, FRAME)
                        ft.add(hcell, 1, FRAME)
                    return foot, hcell, acc
    return None


def _bath(ft, big):
    """A walled 2 x 2 with its own door in bigger rooms, else a tiled corner. The seat is a quartz stair
    (a cauldron would be a leatherworker's workstation)."""
    near_door = {(ft.entry[0] + dx, ft.entry[1] + dz) for dx, dz in N8} | {ft.entry}
    if big:
        opts = []
        for (x, z) in sorted(ft.free):
            Bx = {(x, z), (x + 1, z), (x, z + 1), (x + 1, z + 1)}
            around = {(c[0] + dx, c[1] + dz) for c in Bx for dx, dz in N8} - Bx
            ring = around & ft.room
            if not Bx <= ft.free or (Bx | ring) & near_door or (Bx | ring) & set(ft.must):
                continue
            opts.append((len(ring), ft.dist.get((x, z), 99), (x, z), Bx, ring))
        for _, _, _, Bx, ring in sorted(opts, key=lambda o: o[:3])[:40]:
            doors = []
            for w in sorted(ring):
                for dx, dz in N4:
                    if (w[0] + dx, w[1] + dz) in Bx and (w[0] - dx, w[1] - dz) in ft.free - ring - Bx:
                        doors.append((w, (dx, dz)))
            if not doors:
                continue
            w, d = doors[0]
            out = (w[0] - d[0], w[1] - d[1])
            if ft.put(Bx | ring, [out]):
                for c in sorted(ring):
                    if c == w:
                        ft.add(c, 1, f"oak_door[facing={FACING[d]},half=lower,hinge=left,open=false,powered=false]")
                        ft.add(c, 2, f"oak_door[facing={FACING[d]},half=upper,hinge=left,open=false,powered=false]")
                        ft.add(c, 3, "calcite")
                    else:
                        for dy in (1, 2, 3):
                            ft.add(c, dy, "calcite")
                inside = (w[0] + d[0], w[1] + d[1])
                tub = max(Bx, key=lambda c: (abs(c[0] - inside[0]) + abs(c[1] - inside[1]), c))
                ft.add(tub, 1, STAIR.format(w="smooth_quartz", f=FACING[d]), kind="bath")
                for c in Bx:
                    ft.add(c, 0, "polished_diorite")
                return True
    c, front = ft.thing(STAIR.format(w="smooth_quartz", f="{f}"), kind="bath")
    if c:
        ft.add(c, 0, "polished_diorite")
        ft.add(front, 0, "polished_diorite")
    return bool(c)


def _table(ft, seats=2, near_entry=False):
    t, _ = ft.thing(TABLE, near_entry=near_entry)
    if t:
        n = 0
        for dx, dz in N4:
            s = (t[0] + dx, t[1] + dz)
            if n < seats and s in ft.free and s not in ft.must and ft.put([s]):
                ft.add(s, 1, STAIR.format(w="spruce", f=FACING[(-dx, -dz)]))
                n += 1
    return t


def _carpet(ft, key):
    carpet = CARPETS[int(h01(key, "carpet") * len(CARPETS))]
    mid = sorted(ft.free, key=lambda c: (-min(4, len([1 for d in N8 if (c[0] + d[0], c[1] + d[1]) in ft.free])), c))
    for c in mid[:1]:
        for dx, dz in ((0, 0), (1, 0), (0, 1), (1, 1)):
            if (c[0] + dx, c[1] + dz) in ft.free:
                ft.add((c[0] + dx, c[1] + dz), 1, f"{carpet}_carpet")
        ft.add(c, 3, LIGHT)


def _work(ft, jobs, stations):
    """One workstation per job: against a wall, away from the door (in a big room: near it, a
    shorter walk from home). stations[index] = cell."""
    for i, job in jobs:
        c, _ = ft.thing(WORK[job], near_entry=len(ft.room) > 60, kind="work", job=job)
        if c:
            stations[i] = c


def _rows(ft, wood, gap=2, margin=2, aisle=True):
    """Rows of seats facing the far end of the room (pews, a class, an audience)."""
    xs = [c[0] for c in ft.room]
    zs = [c[1] for c in ft.room]
    along_x = max(xs) - min(xs) >= max(zs) - min(zs)
    lo = min(xs) if along_x else min(zs)
    hi = max(xs) if along_x else max(zs)
    a_entry = ft.entry[0] if along_x else ft.entry[1]
    front_hi = abs(hi - a_entry) >= abs(lo - a_entry)         # the far end is the front
    wd = wall_distance(ft.room)
    mid = (min(zs) + max(zs)) // 2 if along_x else (min(xs) + max(xs)) // 2
    face = ((-1, 0) if front_hi else (1, 0)) if along_x else ((0, -1) if front_hi else (0, 1))
    for g in (gap, gap + 1):
        picks = []
        for c in sorted(ft.free):
            a, b = (c[0], c[1]) if along_x else (c[1], c[0])
            if wd.get(c, 0) <= margin or (a - lo) % g or (aisle and b in (mid, mid + 1)):
                continue
            if abs(a - (hi if front_hi else lo)) < 4 or c in ft.must or c == ft.entry:
                continue
            picks.append((c, 1, STAIR.format(w=wood, f=FACING[face])))
        if picks and ft.pattern(picks):
            return len(picks)
    return 0


def _tables(ft, step=3, margin=1):
    """Tables with two seats each on a regular pattern (a restaurant, a canteen)."""
    wd = wall_distance(ft.room)
    for st in (step, step + 1):
        picks, used = [], set()
        for c in sorted(ft.free):
            if c[0] % st or c[1] % (st + 1) or wd.get(c, 0) <= margin:
                continue
            seats = [(c[0], c[1] - 1), (c[0], c[1] + 1)]
            trio = [c] + seats
            if any(q not in ft.free or q in ft.must or q == ft.entry or q in used for q in trio):
                continue
            used |= set(trio)
            picks.append((c, 1, TABLE))
            picks.append((seats[0], 1, STAIR.format(w="spruce", f="north")))
            picks.append((seats[1], 1, STAIR.format(w="spruce", f="south")))
        if picks and ft.pattern(picks):
            return len(picks) // 3
    return 0


def furnish(use, room, entry, key, beds=0, chest=False, jobs=(), must=()):
    """Furniture for one room. use: flat, home, house, upstairs, office, class, hotel, ward, shop, club,
    bike, laundry, bins, church, hall, sports, retail, dining. beds: real beds (one per villager living
    here). jobs: [(villager index, job)] whose workstations stand here.
    Returns (items, dict(beds=[(foot, head, access)], stations={index: cell}))."""
    ft = Fit(room, entry)
    ft.keep(must)
    out = dict(beds=[], stations={})
    n = len(room)
    if use in ("flat", "home", "house", "upstairs", "hotel"):
        if use != "upstairs":
            _bath(ft, n >= 40)
        for _ in range(beds):
            b = _bed(ft, key, True)
            if b:
                out["beds"].append(b)
        for _ in range((1 if n >= 60 else 0) + (0 if beds else 1) + (1 if use == "upstairs" and n >= 40 else 0)):
            _bed(ft, key, False)
        _work(ft, jobs, out["stations"])
        if use not in ("upstairs", "hotel"):
            # kitchen corner: a counter, a worktop and (in some flats) a food chest. No furnace, smoker
            # or barrel: they tick or are villager workstations.
            ft.thing(COUNTER)
            ft.thing("crafting_table")
            if chest:
                ft.thing(CHEST, kind="food")
        _table(ft)
        _carpet(ft, key)
        return ft.items, out
    if use in ("shop", "club", "retail", "dining"):
        _work(ft, jobs, out["stations"])
        for _ in range(beds):
            b = _bed(ft, key, True)
            if b:
                out["beds"].append(b)
        if use in ("shop", "retail"):                          # a counter between the door and the back
            k = 0
            for c in sorted(ft.free, key=lambda c: (abs(ft.dist.get(c, 99) - 3), c)):
                if k >= 3:
                    break
                if c != entry and c not in ft.must and ft.put([c]):
                    ft.add(c, 1, "smooth_stone_slab[type=top,waterlogged=false]")
                    ft.top(c)
                    k += 1
            if chest:
                ft.thing(CHEST, kind="stock")
        if use == "dining":
            ft.thing(COUNTER, near_entry=True)
            _tables(ft)
        elif use == "club":
            ft.thing(TABLE)
            ft.thing("crafting_table")
        elif use == "retail" and n >= 80:
            _tables(ft, step=4, margin=2)
    elif use == "office" and n >= 36 and h01(key, "meeting") < 0.25 and _tables(ft, step=3, margin=1):
        pass                                                   # a meeting room: tables with seats
    elif use == "office":
        for k in range(max(1, min(6, n // 14))):
            t, front = ft.thing(TABLE, near_entry=bool(k % 2))
            if t and front and front not in ft.must and ft.put([front]):
                ft.add(front, 1, STAIR.format(w="spruce", f=FACING[(front[0] - t[0], front[1] - t[1])]))
        if h01(key, "kitchen") < 0.2:
            ft.thing(COUNTER)
            ft.thing("crafting_table")
    elif use == "class":
        if not _rows(ft, "spruce", gap=2, margin=1, aisle=False):
            _table(ft, 2)
        ft.thing(TABLE, near_entry=False)
    elif use == "ward":
        for _ in range(max(1, min(4, n // 18))):
            _bed(ft, key, False)
        ft.thing(COUNTER)
    elif use in ("church", "hall", "sports"):
        _work(ft, jobs, out["stations"])
        for _ in range(beds):
            b = _bed(ft, key, True)
            if b:
                out["beds"].append(b)
        if use == "church":
            ft.thing("smooth_quartz_slab[type=top,waterlogged=false]", near_entry=False)     # the altar
            _rows(ft, "spruce", gap=2, margin=2)
        elif use == "hall":
            ft.thing(TABLE, near_entry=False)
            _rows(ft, "oak", gap=2, margin=2)
        else:
            for k in range(min(12, max(2, n // 40))):          # benches along the walls
                ft.thing(STAIR.format(w="spruce", f="{f}"), near_entry=bool(k % 2))
    elif use == "bike":
        for k in range(max(2, n // 8)):                        # rows of posts as bike stands
            ft.thing("oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]", near_entry=bool(k % 2))
    elif use == "laundry":
        for k in range(3):
            ft.thing("iron_block")                             # machines (no dropper: a block entity each)
        ft.thing("smooth_stone_slab[type=top,waterlogged=false]", near_entry=False)
    elif use == "bins":
        for col in ("green", "blue", "brown", "gray")[:max(2, n // 6)]:
            ft.thing(f"{col}_concrete")
    c = sorted(ft.free)[len(ft.free) // 2] if ft.free else entry
    ft.add(c, 3, LIGHT)
    return ft.items, out



# ---------------------------------------------------------------- shops and jobs
BED_COLOURS = ("white", "light_blue", "red", "lime", "yellow")
CARPETS = ("red", "blue", "green", "light_gray", "cyan", "yellow", "brown")
STARTER_FOOD = (("bread", 6), ("baked_potato", 4), ("potato", 8), ("carrot", 6), ("apple", 3))
# job -> workstation block state ({f} = facing). One stands in the building for each working villager and
# nowhere else: no spare ones in kitchens, bathrooms or lobbies.
WORK = {"armorer": "blast_furnace[facing={f},lit=false]", "butcher": "smoker[facing={f},lit=false]",
        "cartographer": "cartography_table", "cleric": "brewing_stand[has_bottle_0=false,has_bottle_1=false,has_bottle_2=false]",
        "farmer": "composter[level=0]", "fisherman": "barrel[facing=up,open=false]",
        "fletcher": "fletching_table", "mason": "stonecutter[facing={f}]", "shepherd": "loom[facing={f}]",
        "toolsmith": "smithing_table", "weaponsmith": "grindstone[face=floor,facing={f}]",
        "librarian": "lectern[facing={f},has_book=false,powered=false]", "leatherworker": "cauldron"}
# shops the rules invent where the register or the street says "shop" but OSM names none
GENERIC_SHOPS = (("Lähikauppa", ("farmer", "fisherman", "butcher")),
                 ("Paja", ("toolsmith", "mason", "weaponsmith")),
                 ("Käsityöpuoti", ("shepherd", "fletcher", "cartographer")),
                 ("Apteekki", ("cleric", "cartographer")))
CLUB_JOBS = ("fletcher", "mason", "shepherd", "cartographer", "toolsmith", "weaponsmith")
# kind -> (name of the main ground-floor room, jobs of its staff) where OSM names no shop
KIND_MAIN = {"restaurant": ("Ravintola", ("butcher", "farmer")), "library": ("Kirjasto", ("librarian", "cartographer")),
             "hotel": ("Vastaanotto", ("shepherd", "farmer")), "office": ("Aula", ("cartographer", "toolsmith")),
             "school": ("Kanslia", ("librarian", "cartographer")), "ward": ("Vastaanotto", ("cleric", "shepherd")),
             "church": ("Kirkko", ("cleric",)), "hall": ("Sali", ("cartographer",)), "sports": ("Halli", ("fletcher",))}
KIND_ROOM = {"flats": "flat", "house": "flat", "office": "office", "school": "class", "hotel": "hotel",
             "ward": "ward", "shop": "office", "restaurant": "office", "library": "class"}
DINING = ("Ravintola", "Kahvila", "Baari")
ROOM_SIGN = {"bike": "Pyörävarasto", "laundry": "Pesula", "bins": "Jätehuone", "club": "Kerhohuone"}
VILLAGER_TYPES = ("plains", "taiga", "plains", "snow")


def shops_of(b):
    """[(name on the sign, jobs, source, label)] of the ground-floor shops of a building: the OSM shops
    in it with their names; else by its kind; else an invented one where a block of flats stands on a
    main street or the register calls it residential and commercial."""
    o = CP.osm()
    pois = o["pois"].get(b.id)
    if pois:
        return [(name or label, jobs, "OSM", label) for label, jobs, name in pois]
    pick = GENERIC_SHOPS[sum(int(ch) for ch in str(b.id)) % len(GENERIC_SHOPS)]
    if b.kind == "shop":
        return [(pick[0], pick[1], "register", pick[0])]
    if b.kind in ("restaurant", "library", "hotel"):
        return [(KIND_MAIN[b.kind][0], KIND_MAIN[b.kind][1], "register", KIND_MAIN[b.kind][0])]
    if b.kind == "flats":
        if "liike" in (b.pr.get("tyyppi") or "").lower():
            return [(pick[0], pick[1], "register", pick[0])]
        if b.id in o["main"]:
            return [(pick[0], pick[1], "street", pick[0])]
    return []


def jobs_for(shell, kind, shops, n, plot):
    """[[job, shop index or None or "plot"]] for the n villagers of a building."""
    rid = shell.reg_id
    jobs = []
    for i in range(n):
        if shops:
            sh = i % len(shops)
            pool = shops[sh][1]
            job = pool[(i // len(shops) + int(h01(rid, "job") * 7)) % len(pool)]
        else:
            sh = None
            pool = KIND_MAIN[kind][1] if kind in KIND_MAIN else CLUB_JOBS
            job = pool[(i + int(h01(rid, "job") * len(pool))) % len(pool)]
        jobs.append([job, sh])
    if jobs and not shops and kind in CP.RESIDENTIAL and shell.water.any():
        jobs[0][0] = "fisherman"                               # a house by the sea
    if jobs and plot:
        jobs[-1] = ["farmer", "plot"]                          # its workstation is the plot's composter
    for i, j in enumerate(jobs):
        if j[1] != "plot" and h01(rid, i, "nitwit") < 0.07:
            j[0] = "nitwit"
    return jobs


# ---------------------------------------------------------------- a whole building
class Plan:
    """Everything decided for one part of a building, in window cells; Writer.building puts it into the grid."""


def outside_ok(shell, oc):
    """Can a villager stand at the cell outside a door and walk in: the ground there is level with the
    ground floor or one step below it, with air above. (A sign counts as air.)"""
    import walk
    w, d = shell.F.shape
    if not (0 <= oc[0] < w and 0 <= oc[1] < d) or shell.F[oc]:
        return False
    g = shell.gb
    c = [walk.classify(shell.P.states[i]) for i in shell.sub[oc[0], oc[1], g - 1:g + 3]]      # y = g-1 .. g+2
    if c[2] != walk.PASS or c[3] != walk.PASS:
        return False
    return c[1] == walk.FULL or (c[1] == walk.PASS and c[0] == walk.FULL)


def street_doors(shell):
    """[(door cell, cell just inside)] of the street doors the plain map made (ground floor) that can
    be walked through from outside."""
    out = []
    y = shell.gb + 1
    door_ids = [i for i, st in enumerate(shell.P.states) if name_of(st) == "oak_door"]
    inside = shell.inside
    for x, z in zip(*np.nonzero(shell.F & ~inside & np.isin(shell.sub[:, :, y], door_ids))):
        x, z = int(x), int(z)
        inn = [(x + dx, z + dz) for dx, dz in N4 if inside[x + dx, z + dz]]
        if inn and outside_ok(shell, (2 * x - inn[0][0], 2 * z - inn[0][1])):
            out.append(((x, z), inn[0]))
    return sorted(out)


def door_spots(shell, room):
    """Wall cells where a new street door fits into `room`: [(wall cell, (dx, dz) pointing out)].
    The cell outside must be open, not water, and its ground at floor level or one step below."""
    out = []
    w, d = shell.F.shape
    g = shell.gb
    L = luts(shell.P)
    for c in sorted(room):
        for dx, dz in N4:
            wc = (c[0] + dx, c[1] + dz)
            oc = (c[0] + 2 * dx, c[1] + 2 * dz)
            if not (0 <= oc[0] < w and 0 <= oc[1] < d) or not shell.wall[wc] or shell.F[oc] or shell.inside[wc] \
                    or shell.shared[wc]:
                continue
            col = shell.sub[oc[0], oc[1]]
            dry = not (L["water"][col[g]] or L["water"][col[g - 1]])
            if dry and outside_ok(shell, oc) and shell.roof[wc] >= g + 3:
                out.append((wc, (dx, dz)))
    return out


def _entrances(shell):
    e = _ENT.get("a")
    if e is None:
        e = _ENT["a"] = np.array(CP.osm()["entrances"] or [(1e9, 1e9)])
    w, d = shell.F.shape
    m = (e[:, 0] >= shell.x0) & (e[:, 0] < shell.x0 + w) & (e[:, 1] >= shell.z0) & (e[:, 1] < shell.z0 + d)
    return [(float(x) - shell.x0, float(z) - shell.z0) for x, z in e[m]]


_ENT = {}


def plan_building(shell, info, plot=None):
    """info: cityplan's dict(kind, n, ...). plot: the lawn rectangle of its vegetable plot, or None.
    Returns ([Plan per part], reason when nothing or not everything was planned)."""
    s = shell
    ground = cells(s.inside & (s.top >= s.gb + 3))
    comps = [c for c in components(ground) if len(c) >= MIN_PART][:4]
    if not comps:
        return [], "no room inside"
    if max(wall_distance(comps[0]).values()) < 2:
        return [], "under 3 blocks wide inside"
    doors = street_doors(s)
    ents = _entrances(s)
    near_ent = lambda c: min([abs(c[0] - e[0]) + abs(c[1] - e[1]) for e in ents] or [0])
    plans, why, number0 = [], None, 0
    for comp in comps:
        ds = sorted((d for d in doors if d[1] in comp), key=lambda d: (near_ent(d[0]), d))
        new = False
        if not ds:
            spots = door_spots(s, comp)
            if not spots:
                why = why or "no street door at ground level"
                continue
            wc, d = min(spots, key=lambda sp: (near_ent(sp[0]), sp))
            ds, new = [(wc, (wc[0] - d[0], wc[1] - d[1]))], True
        pl = plan_part(s, info, comp, ds, new, main=not plans, number0=number0, plot=plot if not plans else None)
        number0 += pl.n_flats
        plans.append(pl)
    return plans, why


def _wet(s, door, door_in):
    """Is there water within three blocks of the cell outside the street door?"""
    ox, oz = 2 * door[0] - door_in[0], 2 * door[1] - door_in[1]
    return bool(s.water[max(ox - 3, 0):ox + 4, max(oz - 3, 0):oz + 4].any())


def plan_part(s, info, comp, ds, new_door, main=True, number0=0, plot=None):
    kind = info["kind"]
    b = s.b
    pl = Plan()
    pl.shell, pl.kind, pl.part, pl.main = s, kind, set(comp), main
    pl.door, pl.door_in = ds[0]
    pl.new_door, pl.other_doors = new_door, ds[1:]
    tall = kind in ("church", "hall", "sports")
    pl.open = open_mode = kind in CP.OPEN_KINDS or len(comp) < 110
    pl.tall = tall
    # ---- storeys: PITCH blocks floor to floor while enough of the plan fits under the roof
    floors, masks = [s.gb], [set(comp)]
    while not tall:
        f = s.gb + PITCH * len(floors)
        m = {c for c in comp if s.top[c] >= f + PITCH}
        if len(m) < max(MIN_PART if open_mode else 40, (0.5 if open_mode else 0.2) * len(comp)):
            break
        floors.append(f)
        masks.append(m)
    if len(floors) > 1:                                        # the ground floor under an upper storey
        masks[0] = set(comp)
    # ---- stairs (drop top storeys they cannot reach)
    n = len(floors)
    core = None
    while n >= 2:
        if not open_mode:
            core = place_big(s, masks[:n], pl.door_in)
        if core is None:
            core = place_mini(s, masks[:n], pl.door_in, walled=not open_mode,
                              ground_share=0.8 if open_mode else 0.92)
        if core:
            break
        n -= 1
    floors, masks = floors[:n], masks[:n]
    pl.floors, pl.masks = floors, masks
    pl.cores = [core] if core else []
    if not open_mode and n >= 2:
        _wing_cores(pl)
    cores_at = lambda k: [c for c in pl.cores if c.top_k is None or k <= c.top_k]
    pl.cores_at = cores_at
    # ---- floor plans (one per storey shape)
    cache = {}
    pl.plans = []
    if open_mode:
        for k, m in enumerate(masks):
            block = set()
            for c in cores_at(k):
                block |= c.block()
            start = pl.door_in if k == 0 else core.outs()[0]
            fl = Floor()
            fl.block, fl.corridor, fl.walls = block, set(), set()
            fl.free = set(bfs([start], m - block))
            fl.rooms = [dict(cells=fl.free, door=None, entry=start, index=0)]
            pl.plans.append(fl)
    else:
        flats_reg = int(b.pr.get("i_asuinhuoneistojen_lkm") or b.pr.get("i_huoneistojen_lkm") or 2 * n)
        for k, m in enumerate(masks):
            per = int(min(12, max(2, round(flats_reg / n)))) if kind == "flats" else int(min(12, max(2, len(m) // 70)))
            key = (frozenset(m), k == 0, tuple(id(c) for c in cores_at(k)))
            if key not in cache:
                cache[key] = plan_floor(m, cores_at(k), per + (2 if k == 0 else 0),
                                        pl.door_in if k == 0 else None, seed=s.reg_id,
                                        more=[d[1] for d in pl.other_doors[:2]] if k == 0 else ())
            pl.plans.append(cache[key])
    # ---- who lives and works here
    ground = pl.plans[0]
    pl.back_door = None
    if not open_mode and not any(d[1] in ground.corridor for d in pl.other_doors):
        # no second street door: a back door where the lobby touches the outer wall, as far from the
        # street door as it goes (in a closed block that is the yard side, where the bell stands)
        spots = [sp for sp in door_spots(s, ground.corridor)
                 if max(abs(sp[0][0] - pl.door[0]), abs(sp[0][1] - pl.door[1])) >= 8]
        if spots:
            pl.back_door = max(spots, key=lambda sp: (abs(sp[0][0] - pl.door[0]) + abs(sp[0][1] - pl.door[1]), sp))
    n_v = info["n"] if main and ground.rooms and not _wet(s, pl.door, pl.door_in) else 0
    shops = shops_of(b) if main else []
    pl.shops = shops
    recs = []
    for k, fp in enumerate(pl.plans):
        for r in fp.rooms:
            recs.append(dict(storey=k, room=r, use=None, items=[], number=None, beds=[], villager=None,
                             jobs=[], shop=None, stations={}))
    g_recs = sorted((r for r in recs if r["storey"] == 0), key=lambda r: (-len(r["room"]["cells"]), r["room"]["index"]))
    mains = []
    default = KIND_ROOM.get(kind, "office")
    if open_mode:
        for r in recs:
            if r["storey"] == 0:
                r["use"] = kind if tall else "house" if kind in CP.RESIDENTIAL else \
                    "dining" if kind == "restaurant" else "retail"
            else:
                r["use"] = "upstairs" if kind in CP.RESIDENTIAL else "office"
        mains = g_recs[:1]
        homes = g_recs[:1] if n_v else []
        if mains and shops:
            mains[0]["shop"] = shops[0]
    else:
        need_main = bool(shops) or n_v > 0
        n_main = min(max(len(shops), 1), max(1, len(g_recs) - 1)) if need_main and g_recs else 0
        mains = g_recs[:n_main]
        for j, r in enumerate(mains):
            r["shop"] = shops[j] if j < len(shops) else None
            r["use"] = ("dining" if r["shop"][3] in DINING else "shop") if r["shop"] else "club"
        rest = g_recs[n_main:]
        if kind == "flats":                                   # the smallest ground rooms serve the house
            spare = len(rest) - min(n_v, 2)
            take = ["bins", "laundry", "bike"] if spare >= 4 else ["bins", "bike"] if spare == 3 else \
                ["bike"] if spare == 2 else []
            for u, r in zip(take, sorted(rest, key=lambda r: (len(r["room"]["cells"]), r["room"]["index"]))):
                r["use"] = u
        for r in recs:
            if r["use"] is None:
                r["use"] = default
        # homes: a room with a bed per villager, a short walk along the corridor from the main room
        # (where the workstations stand): on the ground floor, else one flight up
        homes = []
        if mains:
            front = lambda r: (r["room"]["door"][0][0] - r["room"]["door"][1][0], r["room"]["door"][0][1] - r["room"]["door"][1][1])
            d0 = bfs([front(mains[0])], ground.corridor)
            outs = [o for c in pl.cores for o in c.outs()]
            up = min([d0[o] for o in outs if o in d0] or [999]) + 14      # to the stairs and up one storey
            d1 = bfs([o for o in outs if o in pl.plans[1].corridor], pl.plans[1].corridor) if n > 1 else {}
            cand = []
            for r in recs:
                if r["use"] != default or len(r["room"]["cells"]) < 12 or r["storey"] > 1:
                    continue
                dist = d0.get(front(r), 999) if r["storey"] == 0 else up + d1.get(front(r), 999)
                if dist <= WALK:
                    cand.append((dist, r["storey"], r["room"]["index"], r))
            homes = [c[3] for c in sorted(cand, key=lambda c: c[:3])[:n_v]]
        for r in homes:
            r["use"] = "home"
    n_v = min(n_v, len(homes) if not open_mode else n_v)
    jobs = jobs_for(s, kind, shops, n_v, plot)
    pl.plot = plot if (jobs and jobs[-1][1] == "plot") else None
    for i, (job, sh) in enumerate(jobs):
        if job != "nitwit" and sh != "plot" and mains:
            mains[(sh or 0) % len(mains)]["jobs"].append((i, job))
        home = homes[0] if open_mode else homes[i]
        home.setdefault("lives", []).append(i)
    # ---- furniture (the same room shape with the same use is furnished the same on every storey)
    fcache = {}
    no = number0
    for rec in recs:
        r, use, k = rec["room"], rec["use"], rec["storey"]
        numbered = kind == "flats" and use in ("flat", "home", "house", "upstairs") and not open_mode
        if numbered:
            no += 1
            rec["number"] = no
        beds = len(rec.get("lives", []))
        chest = beds > 0 or bool(rec["jobs"]) or \
            (use in ("flat", "house") and k < TOWER and h01(s.reg_id, k, r["index"], "chest") < 0.25)
        must = []
        if open_mode:
            for c in pl.cores_at(k):                          # the way to the stairs, and nothing to climb
                must += c.outs()                              # on beside the open stairwell
                must += [(q[0] + dq[0], q[1] + dq[1]) for q in sorted(c.inner()) for dq in N4]
            if k == 0:
                must += [d[1] for d in pl.other_doors]
        key = (frozenset(r["cells"]), r["entry"], use, beds, chest, tuple(rec["jobs"]))
        if key not in fcache:
            fcache[key] = furnish(use, r["cells"], r["entry"], (s.reg_id, r["index"]), beds=beds, chest=chest,
                                  jobs=rec["jobs"], must=must)
        rec["items"], extra = fcache[key]
        rec["beds"], rec["stations"] = extra["beds"], extra["stations"]
    stations = {}
    for rec in mains:
        stations.update({i: (rec, c) for i, c in rec["stations"].items()})
    pl.villagers = []                                          # (index, job, home record, bed number in it)
    for rec in homes:
        for slot, i in enumerate(rec.get("lives", [])):
            if slot >= len(rec["beds"]):
                continue                                       # no room for the bed: nobody moves in
            job, sh = jobs[i]
            if job != "nitwit" and sh != "plot" and i not in stations:
                job = "nitwit"                                 # no room for the workstation
            pl.villagers.append((i, job, rec, slot))
    pl.rooms = recs
    pl.n_flats = no - number0
    pl.stations = {i: c for i, (rec, c) in stations.items()}
    return pl


def _wing_cores(pl):
    """Second stairs for parts of upper storeys that the first stairs do not reach (a lower roof in
    between): a small walled stair from the ground floor up into the biggest such wing, twice at most."""
    s = pl.shell
    n = len(pl.floors)
    for _ in range(2):
        block = set()
        for c in pl.cores:
            block |= c.block()
        best = None
        rems = {}
        for k in range(1, n):
            free = pl.masks[k] - {q for c in pl.cores if c.top_k is None or k <= c.top_k for q in c.block()}
            reach = set()
            for c in pl.cores:
                if c.top_k is None or k <= c.top_k:
                    o = c.outs()[0]
                    if o in free and o not in reach:
                        reach |= set(bfs([o], free))
            rem = free - reach
            if len(rem) < 60:
                continue
            comp = components(rem)[0]
            rems[k] = comp
            if len(comp) >= 60 and (best is None or len(comp) > len(rems[best])):
                best = k
        if best is None:
            return
        wing = rems[best]
        top = max(k for k, comp in rems.items() if len(comp & wing) >= 40)
        lobby = set(bfs([pl.door_in], pl.masks[0] - block))
        core = place_mini(s, pl.masks[:top + 1], None, walled=True, outs_in=rems[top] & wing if top != best else wing,
                          taken=block, ground_in=lobby)
        if core is None:
            return
        core.top_k = top
        pl.cores.append(core)



# ---------------------------------------------------------------- writing
BE_ID = {"chest": "chest", "smoker": "smoker", "blast_furnace": "blast_furnace", "barrel": "barrel",
         "brewing_stand": "brewing_stand", "bell": "bell", "lectern": "lectern"}
TICKING = ("smoker", "blast_furnace", "brewing_stand")      # block entities that tick while loaded


def sign_lines(text, width=15):
    """A name on a sign: up to four lines of about 15 characters."""
    lines, cur = [], ""
    for word in str(text).split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + " " + word).strip()
    lines.append(cur)
    return [l[:width + 3] for l in lines[:4]]


class Writer:
    """Writes plans into the tile grid and collects block entities and mobs (world coordinates)."""

    def __init__(self, P, G=None, gx0=0, gz0=0):
        import extras
        import walk
        self.X, self.walk = extras, walk
        self.P, self.G, self.gx0, self.gz0 = P, G, gx0, gz0
        self.bes = {}                     # (x, y, z) world -> block entity dict
        self.ents = []
        self.spots = set()                # cells where a villager stands already
        self.report = {}

    def set(self, s, c, y, state):
        """Block at window cell c of shell s, world y."""
        s.sub[c[0], c[1], y] = self.P(state) if isinstance(state, str) else state
        wpos = (c[0] + s.x0, y, c[1] + s.z0)
        self.bes.pop(wpos, None)
        if isinstance(state, str):
            name = state.split("[")[0]
            if name in BE_ID:
                self.bes[wpos] = self.X.block_entity(wpos[0], y, wpos[2], BE_ID[name])
            elif name.endswith("_bed"):
                self.bes[wpos] = self.X.block_entity(wpos[0], y, wpos[2], "bed")
        return wpos

    def solid(self, s, c, y):
        """Is the block a plain full block a sign can hang on (no glass, door or furniture)?"""
        st = self.P.states[s.sub[c[0], c[1], y]]
        n = name_of(st)
        return self.walk.classify(st) == self.walk.FULL and "glass" not in n and n not in BE_ID and \
            not n.endswith(("_table", "_slab", "_stairs", "loom", "stonecutter", "_block", "_concrete"))

    def building(self, pl, address):
        s, P, X = pl.shell, self.P, self.X
        AIR = 0
        floor_id = s.floor_id
        n = len(pl.floors)
        inside = pl.part
        keep_shell = n == 1 and not pl.tall                   # one storey: the shell above it stays

        def ceil(k, c):                                       # first block over storey k at cell c
            if keep_shell:
                return int(s.lid[c])
            t = int(s.top[c])
            return min(pl.floors[k + 1], t) if k + 1 < n else t
        counts = dict(kind=pl.kind, mode="open" if pl.open else "corridor", storeys=n, flats=0, beds=0, chests=0,
                      signs=0, doors=0, workstations=0, villagers=0, stairs=len(pl.cores), jobs={}, shops=[],
                      ticking=0, rooms=len(pl.rooms))
        door_st = "oak_door[facing={f},half={h},hinge=left,open=false,powered=false]"
        dx, dz = pl.door[0] - pl.door_in[0], pl.door[1] - pl.door_in[1]          # pointing out
        if pl.new_door:                                       # this part had no street door
            for h, y in (("lower", s.gb + 1), ("upper", s.gb + 2)):
                self.set(s, pl.door, y, door_st.format(f=FACING[(dx, dz)], h=h))
            counts["doors"] += 1
        # ---- 1. empty the shell and lay the new floors
        if keep_shell:                                        # only the leaves of street trees go
            leaf = luts(P)["leaf"]
            for c in sorted(inside):
                col = s.sub[c[0], c[1]]
                seg = col[s.gb + 1:int(s.lid[c])]
                seg[leaf[seg]] = AIR
        else:
            for c in sorted(inside):
                top = int(s.top[c])
                col = s.sub[c[0], c[1]]
                col[s.gb + 1:top] = AIR
                for k in range(1, n):
                    if pl.floors[k] < top:
                        col[pl.floors[k]] = floor_id
                for k in range(1, n):                         # where a storey does not fit: solid
                    if c not in pl.masks[k] and pl.floors[k] + 1 < top:
                        col[pl.floors[k] + 1:min(ceil(k, c), top)] = P("calcite")
        # ---- 2. windows follow the new storeys (same columns as before, two blocks high)
        if n >= 2 and (s.old_slabs[:n] != pl.floors or len(s.old_slabs) != n):
            glass = P("glass")
            rows = {f + dy for f in pl.floors for dy in (2, 3)}
            for x, z in zip(*np.nonzero(s.wall & ~s.shared)):
                x, z = int(x), int(z)
                if not any((x + ddx, z + ddz) in inside for ddx, ddz in N8):
                    continue
                col = s.sub[x, z]
                r = int(s.roof[x, z])
                names = s.col_names(x, z, s.gb + 1, r - 1)
                if "glass" not in names:
                    continue
                solid = [int(v) for v, nm in zip(col[s.gb + 1:r - 1], names) if nm not in ("glass", "air", "oak_door", "light")]
                if not solid:
                    continue
                wall_id = max(sorted(set(solid)), key=solid.count)
                for y, nm in zip(range(s.gb + 1, r - 1), names):
                    if nm == "oak_door":
                        continue
                    if y in rows:
                        col[y] = glass
                    elif nm == "glass":
                        col[y] = wall_id
        # ---- 3. the stairs
        lights = []
        for core in pl.cores:
            K = n - 1 if core.top_k is None else core.top_k
            g0, g1, dirn = core.opening()
            ring = core.ring()
            mat = "stone_bricks" if (core.big or core.walled) else "spruce_planks"
            stw = "stone_brick" if (core.big or core.walled) else "spruce"
            up = FACING[core.du]
            down = FACING[(-core.du[0], -core.du[1])]
            st = STAIR.format(w=stw, f="{f}")
            for k in range(K + 1):
                f = pl.floors[k]
                last = k == K
                for c in ring:
                    if c in inside:
                        for y in range(f + 1, ceil(k, c)):
                            self.set(s, c, y, "stone_bricks")
                for c in (g0, g1):                             # the way in: two wide, three high
                    for y in range(f + 1, min(f + 4, ceil(k, c))):
                        self.set(s, c, y, "minecraft:air")
                if core.big:
                    for u in range(CORE_U):
                        for v in range(CORE_V):
                            c = core.cell(u, v)
                            if k > 0:
                                # open over both flights and the half landing: a walker 1.95 high stepping
                                # up needs 2.5 blocks of air; kept: the landing, the last step, the middle wall
                                if not (u <= 1 or (u == 2 and v >= 2) or (u == 3 and v == 2)):
                                    self.set(s, c, f, "minecraft:air")
                            if u in (2, 3) and v == 2:         # wall between the flights
                                for y in range(f, ceil(k, c)):
                                    self.set(s, c, y, "stone_bricks")
                    if last:                                   # no flight up: a railing at the edge
                        for v in (0, 1, 0):                     # twice: the posts join each other
                            self.set(s, core.cell(1, v), f + 1, self.fence(s, core.cell(1, v), f + 1))
                    else:
                        for v in (0, 1):
                            self.set(s, core.cell(2, v), f + 1, st.format(f=up))
                            self.set(s, core.cell(3, v), f + 1, "stone_bricks")
                            self.set(s, core.cell(3, v), f + 2, st.format(f=up))
                        for u in (4, 5):                       # the half landing: one layer
                            for v in range(CORE_V):
                                self.set(s, core.cell(u, v), f + 2, "stone_bricks")
                        for v in (3, 4):
                            self.set(s, core.cell(3, v), f + 3, st.format(f=down))
                            self.set(s, core.cell(2, v), f + 4, st.format(f=down))
                    lights.append((core.cell(0, 2), f + 3))
                    if not last:
                        lights.append((core.cell(5, 2), f + 4))
                else:
                    # the small stair. Its floor is open over the flights and the half landing (a walker
                    # stepping up needs the air); nothing is filled in under the steps for the same reason.
                    if k > 0:
                        for u, v in ((1, 0), (2, 0), (3, 0), (3, 1), (2, 1)):
                            self.set(s, core.cell(u, v), f, "minecraft:air")
                    if not last:
                        self.set(s, core.cell(1, 0), f + 1, st.format(f=up))
                        self.set(s, core.cell(2, 0), f + 2, st.format(f=up))
                        for v in (0, 1):
                            self.set(s, core.cell(3, v), f + 2, mat)
                        self.set(s, core.cell(2, 1), f + 3, st.format(f=down))
                        self.set(s, core.cell(1, 1), f + 4, st.format(f=down))
                    if ceil(k, core.cell(0, 1)) > f + 3:
                        lights.append((core.cell(0, 1), f + 3))
        for c, y in lights:                                    # after the flights: nothing overwrites them
            if s.sub[c[0], c[1], y] == AIR:
                self.set(s, c, y, "light[level=14,waterlogged=false]")
        # ---- 4. storeys: partitions, doors, furniture
        for k, (f, fp) in enumerate(zip(pl.floors, pl.plans)):
            for c in sorted(fp.walls):
                for y in range(f + 1, ceil(k, c)):
                    self.set(s, c, y, "calcite")
            for c in sorted(fp.corridor):                      # corridor lights
                if (c[0] + s.x0 + c[1] + s.z0) % 5 == 0 and ceil(k, c) > f + 3:
                    self.set(s, c, f + 3, "light[level=13,waterlogged=false]")
        for rec in pl.rooms:
            k, r = rec["storey"], rec["room"]
            f = pl.floors[k]
            if r["door"]:
                w, d = r["door"]
                for h, y in (("lower", f + 1), ("upper", f + 2)):
                    self.set(s, w, y, door_st.format(f=FACING[d], h=h))
                for y in range(f + 3, ceil(k, w)):
                    self.set(s, w, y, "calcite")
                counts["doors"] += 1
            for c, dy, state, extra in rec["items"]:
                hi = ceil(k, c)
                if dy >= 1 and f + dy >= hi:
                    continue                                   # a low ceiling
                if state == "calcite" and dy == 3:
                    for y in range(f + 3, hi):
                        self.set(s, c, y, state)
                    continue
                wpos = self.set(s, c, f + dy, state)
                kind = (extra or {}).get("kind")
                if kind in ("food", "stock"):
                    rot = int(h01(wpos) * len(STARTER_FOOD))
                    items = [STARTER_FOOD[(rot + i) % len(STARTER_FOOD)] for i in range(3)]
                    if kind == "stock":
                        items = [("bread", 16), ("emerald", 4), ("paper", 8)]
                    self.bes[wpos] = X.container(wpos[0], wpos[1], wpos[2], "chest", items)
                    counts["chests"] += 1
                elif kind == "work":
                    counts["workstations"] += 1
                    counts["ticking"] += name_of(state) in TICKING
                elif kind == "bed" and "part=head" in state:
                    counts["beds"] += 1
            if len(r["cells"]) > 80:                           # a big room: ceiling lights on a grid
                for c in r["cells"]:
                    if (c[0] + s.x0) % 6 == 3 and (c[1] + s.z0) % 6 == 3:
                        y = min(f + (5 if pl.tall else 3), ceil(k, c) - 1)
                        if y > f + 1 and s.sub[c[0], c[1], y] == AIR:
                            self.set(s, c, y, "light[level=14,waterlogged=false]")
            if rec["use"] in ("flat", "home", "house", "upstairs") and pl.kind in CP.RESIDENTIAL:
                counts["flats"] += 1
            # the name of a shop (or of the main room) over its door, on the corridor side
            label = rec["shop"][0] if rec["shop"] else KIND_MAIN.get(pl.kind, ("Kerhohuone",))[0] if rec["use"] == "club" else None
            if rec["shop"]:
                counts["shops"].append(rec["shop"][0] + ("" if rec["shop"][2] != "OSM" else " (OSM)"))
            if label and r["door"]:
                w, d = r["door"]
                sc = (w[0] - d[0], w[1] - d[1])
                if ceil(k, sc) > f + 3 and ceil(k, w) > f + 3 and s.sub[sc[0], sc[1], f + 3] in (AIR, P("light[level=13,waterlogged=false]")):
                    wpos = self.set(s, sc, f + 3, f"oak_wall_sign[facing={FACING[(-d[0], -d[1])]},waterlogged=false]")
                    self.bes[wpos] = X.sign(*wpos, front=sign_lines(label))
                    counts["signs"] += 1
        for i, job, rec, slot in pl.villagers:
            f = pl.floors[rec["storey"]]
            acc = rec["beds"][slot][2]
            x, z = acc[0] + s.x0, acc[1] + s.z0
            tags = ["living", f"living_b{s.reg_id}", f"living_{pl.kind}"]
            if rec["number"]:
                tags.append(f"living_flat{rec['number']}")
            spot = (x, f + 1, z)
            own = {"UUID": X.uuid_for("villager", s.reg_id, i, spot)} if spot in self.spots else {}
            self.spots.add(spot)                               # two beds may share the cell beside them
            self.ents.append(X.villager(x + 0.5, f + 1, z + 0.5, job, **own,
                                        vtype=VILLAGER_TYPES[int(h01(s.reg_id, i) * len(VILLAGER_TYPES))],
                                        yaw=round(h01(s.reg_id, i, "yaw") * 360 - 180, 1), tags=tags))
            counts["villagers"] += 1
            counts["jobs"][job] = counts["jobs"].get(job, 0) + 1
        # ---- 5. signs: the flats of each storey beside the stairs, the address beside the street door
        pl.storey_signs = []
        if pl.kind == "flats" and not pl.open:
            homes = {rec["number"] for _, _, rec, _ in pl.villagers}
            for k, (f, fp) in enumerate(zip(pl.floors, pl.plans)):
                nums = sorted(rec["number"] for rec in pl.rooms if rec["storey"] == k and rec["number"])
                if not nums or not fp.corridor:
                    continue
                start = [o for c in pl.cores_at(k) for o in c.outs() if o in fp.corridor] or [pl.door_in]
                dist = bfs(start, fp.corridor)
                fronts = {(r["door"][0][0] - r["door"][1][0], r["door"][0][1] - r["door"][1][1]) for r in fp.rooms}
                done = False
                for c in sorted(fp.corridor, key=lambda c: (dist.get(c, 99), c)):
                    if dist.get(c, 99) > 8 or done:
                        break
                    if c in fronts or s.sub[c[0], c[1], f + 2] != AIR or ceil(k, c) <= f + 3:
                        continue
                    for d in N4:
                        nb = (c[0] + d[0], c[1] + d[1])
                        if nb in fp.corridor or not (nb in fp.walls or nb in fp.block) or not self.solid(s, nb, f + 2):
                            continue
                        wpos = self.set(s, c, f + 2, f"oak_wall_sign[facing={FACING[(-d[0], -d[1])]},waterlogged=false]")
                        taken = [v for v in nums if v in homes]
                        self.bes[wpos] = X.sign(*wpos, front=[
                            f"{k + 1}. kerros", f"Asunnot {nums[0]}-{nums[-1]}",
                            f"varattu: {','.join(str(v) for v in taken)}" if taken else "kaikki vapaita",
                            "vapaa: tuo sänky"])
                        counts["signs"] += 1
                        pl.storey_signs.append((c, f + 2))
                        done = True
                        break
        pl.address_sign = None
        if pl.main:
            for side in ((-dz, dx), (dz, -dx)):
                wc = (pl.door[0] + side[0], pl.door[1] + side[1])
                oc = (wc[0] + dx, wc[1] + dz)
                if s.wall[wc] and not s.F[oc] and s.nm(oc[0], oc[1], s.gb + 2) in ("air", "light") \
                        and s.nm(wc[0], wc[1], s.gb + 2) not in ("air", "light", "glass", "oak_door") \
                        and not any(s.others()[oc[0] + q[0], oc[1] + q[1]] for q in N4):
                    wpos = self.set(s, oc, s.gb + 2, f"oak_wall_sign[facing={FACING[(dx, dz)]},waterlogged=false]")
                    street, _, num = address.rpartition(" ")
                    shop = pl.shops[0][0] if pl.shops else ""
                    self.bes[wpos] = X.sign(*wpos, front=[street[:18], num] + (sign_lines(shop) + [""])[:2])
                    counts["signs"] += 1
                    pl.address_sign = oc
                    break
        # ---- 6. a shop gets its own street door where the pavement is level with its floor
        pl.shop_doors = []
        all_doors = [pl.door] + [q[0] for q in pl.other_doors]
        if pl.back_door:
            wc, d = pl.back_door
            for h, y in (("lower", s.gb + 1), ("upper", s.gb + 2)):
                self.set(s, wc, y, door_st.format(f=FACING[d], h=h))
            all_doors.append(wc)
            counts["doors"] += 1
        ground = pl.plans[0]
        if not pl.open:
            for rec in pl.rooms:
                if rec["storey"] == 0 and rec["shop"]:
                    taken = {c for c, dy, st, _ in rec["items"] if dy == 1 and not st.endswith("_carpet")}
                    spots = [(wc, d) for wc, d in door_spots(s, rec["room"]["cells"] - taken)
                             if all(max(abs(wc[0] - o[0]), abs(wc[1] - o[1])) > 2 for o in all_doors)]
                    if spots:
                        wc, d = min(spots, key=lambda sp: (abs(sp[0][0] - pl.door[0]) + abs(sp[0][1] - pl.door[1]), sp))
                        for h, y in (("lower", s.gb + 1), ("upper", s.gb + 2)):
                            self.set(s, wc, y, door_st.format(f=FACING[d], h=h))
                        pl.shop_doors.append((wc, d))
                        all_doors.append(wc)
                        counts["doors"] += 1
            # other street doors of the plain map: fine if they lead into a room, else closed with glass
            for dc, inn in pl.other_doors:
                if inn not in ground.corridor and not any(inn in r["cells"] for r in ground.rooms):
                    self.set(s, dc, s.gb + 1, "glass")
                    self.set(s, dc, s.gb + 2, "glass")
        key = s.reg_id
        if key in self.report:                                 # a further part of the same building
            old = self.report[key]
            for a, v in counts.items():
                if isinstance(v, (int, float)) and a != "storeys":
                    old[a] += v
            old["shops"] += counts["shops"]
            old["parts"] = old.get("parts", 1) + 1
            for j, v in counts["jobs"].items():
                old["jobs"][j] = old["jobs"].get(j, 0) + v
        else:
            self.report[key] = counts
        return counts

    def fence(self, s, c, y):
        """A fence post state joined to the fences and walls beside it (cells set before this call
        count, so place the neighbours first or call again)."""
        props = {}
        for (dx, dz), name in FACING.items():
            nb = (c[0] + dx, c[1] + dz)
            st = self.P.states[s.sub[nb[0], nb[1], y]]
            props[name] = name_of(st).startswith("oak_fence") or self.walk.classify(st) == self.walk.FULL
        return "oak_fence[" + ",".join(f"{k}={'true' if props[k] else 'false'}" for k in ("east", "north", "south")) + \
            f",waterlogged=false,west={'true' if props['west'] else 'false'}]"

    def flush(self, ctx):
        ctx["block_entities"].extend(self.bes[k] for k in sorted(self.bes))
        ctx["entities"].extend(self.ents)

    # ------------------------------------------------------------ yards
    def put(self, x, y, z, state):
        self.G[x - self.gx0, z - self.gz0, y] = self.P(state)

    def plot(self, rect, reg_id):
        """A fenced vegetable plot on a lawn: farmland with ripe crops, a covered water block, a
        composter (the farmer's workstation) and an opening two cells wide (villagers cannot open
        gates). rect: world (x0, z0, x1, z1, y of the lawn). One cat keeps it company."""
        x0, z0, x1, z1, y = rect
        put = self.put
        crops = ("wheat[age=7]", "potatoes[age=7]", "carrots[age=7]", "beetroots[age=3]")
        gate = (x0 + (x1 - x0) // 2, z0)
        gates = (gate, (gate[0] - 1, gate[1]))
        b = lambda v: "true" if v else "false"
        for x in range(x0, x1):
            for z in range(z0, z1):
                for dy in (1, 2, 3):
                    put(x, y + dy, z, "minecraft:air")
                edge = x in (x0, x1 - 1) or z in (z0, z1 - 1)
                if edge:
                    if (x, z) in gates:
                        continue
                    e, w_ = x + 1 < x1 and z in (z0, z1 - 1), x - 1 >= x0 and z in (z0, z1 - 1)
                    n_, s_ = z - 1 >= z0 and x in (x0, x1 - 1), z + 1 < z1 and x in (x0, x1 - 1)
                    if z == z0 and (x + 1, z) in gates:
                        e = False
                    if z == z0 and (x - 1, z) in gates:
                        w_ = False
                    put(x, y + 1, z, f"oak_fence[east={b(e)},north={b(n_)},south={b(s_)},waterlogged=false,west={b(w_)}]")
                elif (x, z) == (x0 + (x1 - x0) // 2, z0 + (z1 - z0) // 2):
                    put(x, y, z, "water[level=0]")
                    put(x, y + 1, z, "oak_slab[type=bottom,waterlogged=false]")   # nobody falls in
                elif (x, z) == (x0 + 1, z0 + 1):
                    put(x, y + 1, z, "composter[level=0]")
                elif (x - gate[0]) in (0, -1) or (x, z) in ((x0 + 2, z0 + 1), (x0 + 1, z0 + 2)):
                    pass                                      # a path from the opening, room at the composter
                else:
                    put(x, y, z, "farmland[moisture=7]")
                    put(x, y + 1, z, crops[(x + 2 * z) % len(crops)])
        kind = ("tabby", "black", "calico", "british_shorthair")[reg_id % 4]
        self.ents.append(self.X.cat(gate[0] + 0.5, y + 1, z0 - 0.5, kind, tags=["living", "living_yard"]))
        return dict(rect=[x0, z0, x1, z1, y], composter=[x0 + 1, y + 1, z0 + 1], host=reg_id)

    def bell(self, x, y, z):
        self.put(x, y, z, "bell[attachment=floor,facing=north,powered=false]")
        self.bes[(x, y, z)] = self.X.block_entity(x, y, z, "bell")


def _ground(G, P, lx, lz, w, d):
    """(height of the top block that is not air or a plant, its palette id, is there one) per column of
    a grid window."""
    L = luts(P)
    band = G[lx:lx + w, lz:lz + d, 55:140]
    hard = ~L["plant"][band]
    gy = band.shape[2] - 1 - np.argmax(hard[:, :, ::-1], axis=2)
    top = np.take_along_axis(band, gy[..., None], axis=2)[..., 0]
    return gy + 55, top, hard.any(axis=2)


def _dilate(m, k):
    out = m.copy()
    for _ in range(k):
        o = out.copy()
        o[1:] |= out[:-1]
        o[:-1] |= out[1:]
        o[:, 1:] |= out[:, :-1]
        o[:, :-1] |= out[:, 1:]
        o[1:, 1:] |= out[:-1, :-1]
        o[:-1, :-1] |= out[1:, 1:]
        o[1:, :-1] |= out[:-1, 1:]
        o[:-1, 1:] |= out[1:, :-1]
        out = o
    return out


def _free_ground(G, P, gx0, gz0, x0, z0, w, d, taken, clear=2):
    """Cells of a world window that no building, other feature or exclusion box claims (with 2 cells of
    clearance to buildings, so nothing a neighbour writes beside its wall matters)."""
    ok = ~_dilate(CP.building_mask(x0, z0, w, d), clear)
    if taken is not None:
        ok &= ~_dilate(taken[x0 - gx0:x0 - gx0 + w, z0 - gz0:z0 - gz0 + d], clear)
    for e in CP.exclusions():                                  # and 3 cells round them (their yard edges)
        a0, b0, a1, b1 = max(e[0] - 3 - x0, 0), max(e[1] - 3 - z0, 0), min(e[2] + 3 - x0, w), min(e[3] + 3 - z0, d)
        if a0 < a1 and b0 < b1:
            ok[a0:a1, b0:b1] = False
    import config as C
    xs = np.arange(w)[:, None] + x0
    zs = np.arange(d)[None, :] + z0
    ok &= (xs >= C.BOX_X0) & (xs < C.BOX_X1) & (zs >= C.BOX_Z0) & (zs < C.BOX_Z1)       # the map box
    return ok


def find_plot(G, P, gx0, gz0, b, taken=None):
    """A flat piece of lawn or bare soil of 7 x 6 (or 6 x 7) round a plot host, nearer to it than to
    any other host, 2 cells clear of buildings: world (x0, z0, x1, z1, y), or None."""
    x0, z0, w, d = CP.window(b, CP.FARM_PAD)
    lx, lz = x0 - gx0, z0 - gz0
    if lx < 0 or lz < 0 or lx + w > G.shape[0] or lz + d > G.shape[1]:
        return None
    gy, top, has = _ground(G, P, lx, lz, w, d)
    lawn = has & luts(P)["grass"][top] & _free_ground(G, P, gx0, gz0, x0, z0, w, d, taken)
    xs = np.arange(w)[:, None] + x0
    zs = np.arange(d)[None, :] + z0
    mine = (xs - b.c[0]) ** 2 + (zs - b.c[1]) ** 2
    for o in CP.plan()["hosts"]:                               # only cells nearer this host than any other
        if o is not b and abs(o.c[0] - b.c[0]) < 400 and abs(o.c[1] - b.c[1]) < 400:
            other = (xs - o.c[0]) ** 2 + (zs - o.c[1]) ** 2
            lawn &= (mine < other) | ((mine == other) & (b.id < o.id))
    ex = np.zeros((w, d), bool)
    ex[:-1] = gy[:-1] == gy[1:]
    ez = np.zeros((w, d), bool)
    ez[:, :-1] = gy[:, :-1] == gy[:, 1:]
    best = None
    for rw, rd in ((7, 6), (6, 7)):
        ok = rect_all(lawn, rw, rd) & rect_all(ex, rw - 1, rd) & rect_all(ez, rw, rd - 1)
        for x, z in zip(*np.nonzero(ok)):
            x, z = int(x), int(z)
            key = ((x + rw / 2 + x0 - b.c[0]) ** 2 + (z + rd / 2 + z0 - b.c[1]) ** 2, x, z, rw)
            if best is None or key < best[0]:
                best = (key, (x + x0, z + z0, x + rw + x0, z + rd + z0, int(gy[x, z])))
    return best[1] if best else None


BELL_R = 24
BELL_MAXB = 125             # homes of longer buildings do not count for bells: a neighbour tile may not hold them whole


def bell_spots(G, P, gx0, gz0, taken=None, core=None):
    """The candidate cells of each planned bell site whose search window lies in the grid:
    [(site, window, [(cell, y, is it a yard, street doors that can walk there)])]. It must run before any
    building is fitted out: it reads the map as the other features left it, so every tile finds the same cells.
    A cell: open ground of a yard, square or path (not a lawn, not asphalt), away from the streets for
    cars, 2 cells clear of buildings, water and rails, level with the cells round it. ring_bells
    then takes the one the most villagers can walk to."""
    import walk
    out = []
    stone = P("stone")
    L = luts(P)
    door_ids = [i for i, st in enumerate(P.states) if name_of(st).endswith("_door") and "half=lower" in st]
    Y0, Y1 = 50, 170
    for bx, bz in CP.plan()["bells"]:
        x0, z0, w = bx - BELL_R - 1, bz - BELL_R - 1, 2 * BELL_R + 3
        lx, lz = x0 - gx0, z0 - gz0
        if lx < 0 or lz < 0 or lx + w > G.shape[0] or lz + w > G.shape[1]:
            continue
        if core is not None and not (core[0] - BELL_R <= bx < core[2] + BELL_R and core[1] - BELL_R <= bz < core[3] + BELL_R):
            continue
        gy, top, has = _ground(G, P, lx, lz, w, w)
        ok = has & L["bell"][top]
        sub = G[lx:lx + w, lz:lz + w]
        ys = np.clip(gy, 3, None)
        below = np.take_along_axis(sub, (ys - 1)[..., None], axis=2)[..., 0]
        below2 = np.take_along_axis(sub, (ys - 2)[..., None], axis=2)[..., 0]
        ok &= ~L["notroof"][below] & ~L["notroof"][below2] & ~L["water"][below]        # ground, not a deck
        wet = L["water"][sub[:, :, 55:140]].any(axis=2) | L["rail"][sub[:, :, 55:140]].any(axis=2)
        ok &= ~_dilate(wet, 2)
        flat = np.ones_like(ok)
        for sx, sz in N8:                                      # level with the eight cells round it
            sh = np.roll(np.roll(gy, sx, axis=0), sz, axis=1)
            flat &= np.abs(sh - gy) <= 1
        ok &= flat
        ok[0] = ok[-1] = False
        ok[:, 0] = ok[:, -1] = False
        yard = ok & _free_ground(G, P, gx0, gz0, x0, z0, w, w, taken) & ~CP.road_mask(x0, z0, w, w)
        # the pavement (one free cell from the walls, off the carriageway): only when no door can
        # walk to any yard cell, as in closed blocks on a slope
        pave = ok & _free_ground(G, P, gx0, gz0, x0, z0, w, w, taken, 1) & ~CP.road_mask(x0, z0, w, w, 0.5) & ~yard
        cand = [(int(x), int(z)) for x, z in zip(*np.nonzero(yard | pave))]
        if not cand:
            continue
        # who can walk there: from the cell outside each door of the window, over open ground only
        # (buildings are closed for this walk: what is inside them changes when they are fitted out)
        bm = CP.building_mask(x0, z0, w, w)
        if taken is not None:
            bm |= taken[lx:lx + w, lz:lz + w]
        crop = sub[:, :, Y0:Y1].copy()
        doors = np.isin(crop, door_ids) & bm[:, :, None]
        crop[bm] = stone
        wk = walk.Walk(crop, P.states)
        score = {c: 0 for c in cand}
        floods = []
        for x, z, y in zip(*np.nonzero(doors)):
            for dx, dz in N4:
                q = (int(x) + dx, int(z) + dz)
                if not (0 <= q[0] < w and 0 <= q[1] < w) or bm[q]:
                    continue
                st = wk.snap((q[0], q[1], int(y)))
                if st is None:
                    continue
                seen = next((f for f in floods if st in f), None)
                if seen is None:
                    seen = wk.flood(st)
                    floods.append(seen)
                for c in cand:
                    if wk.touches(seen, (c[0], c[1], int(gy[c]) + 1 - Y0)):
                        score[c] += 1
        out.append(((bx, bz), (x0, z0, w), [(c, int(gy[c]) + 1, bool(yard[c]), score[c]) for c in cand]))
    return out


def ring_bells(G, P, gx0, gz0, wr, sites, homes):
    """Place the bells, after the buildings are fitted out: at each site the candidate cell that the most
    villagers can walk to from their beds (through their stairs, lobbies and back doors), then the one the
    most street doors reach, a yard before a pavement, the nearest to the site. homes: the villagers'
    standing cells (x, z, y) in buildings every tile holds whole. A site nobody can walk to gets no bell."""
    import walk
    out, none = [], 0
    Y0, Y1 = 50, 170
    for (bx, bz), (x0, z0, w), cand in sites:
        lx, lz = x0 - gx0, z0 - gz0
        near = [(h[0] - x0, h[1] - z0, h[2] - Y0) for h in homes if x0 < h[0] < x0 + w - 1 and z0 < h[1] < z0 + w - 1 and Y0 < h[2] < Y1 - 4]
        reach = dict.fromkeys(range(len(cand)), 0)
        if near:
            wk = walk.Walk(G[lx:lx + w, lz:lz + w, Y0:Y1], P.states)
            floods = []
            for h in near:
                st = wk.snap(h)
                if st is None:
                    continue
                f = next((f for f in floods if st in f[0]), None)
                if f is None:
                    f = [wk.flood(st), 0]
                    floods.append(f)
                f[1] += 1
            for seen, n in floods:
                for i, (c, y, _, _) in enumerate(cand):
                    if wk.touches(seen, (c[0], c[1], y - Y0)):
                        reach[i] += n
        best = max(range(len(cand)), key=lambda i: (reach[i], cand[i][3], cand[i][2],
                   -((cand[i][0][0] + x0 - bx) ** 2 + (cand[i][0][1] + z0 - bz) ** 2), -cand[i][0][0], -cand[i][0][1]))
        c, y, yard, score = cand[best]
        if not reach[best] and not score:
            none += 1
            continue
        pos = [c[0] + x0, y, c[1] + z0]
        if not any(o[:3] == pos for o in out):
            out.append(pos + [score, "yard" if yard else "pavement", reach[best]])
    for o in out:                                              # written last: every site read the same map
        wr.bell(*o[:3])
    return out, none


# ---------------------------------------------------------------- the feature entry
def run(ctx, core=None, only=None):
    """Fit out every candidate building that lies whole in the grid (with its yard) and touches the
    tile core (core=None: every one in the grid), then place the bells. only: register ids to do.
    Returns (plans {id: [Plan]}, writer, notes {id: why not}, yards dict)."""
    import time
    import config as C
    G, P = ctx["G"], ctx["P"]
    gx0, gz0 = C.GX0, C.GZ0
    info = CP.plan()["info"]
    taken, ground = ctx.get("footprint"), ctx.get("tree_skip")
    claimed = taken if ground is None else ground if taken is None else (taken | ground)   # no yards there
    wr = Writer(P, G, gx0, gz0)
    plans, notes, plots = {}, {}, []
    times = dict(read=0.0, plan=0.0, write=0.0)
    t0 = time.time()
    sites = bell_spots(G, P, gx0, gz0, claimed, core)          # first: on the map as the other features left it
    times["bells"] = time.time() - t0
    homes = []
    reach = 2 * BELL_R + 2                                     # a bell window of the core reaches this far out of it
    for b in sorted((b for b in CP.buildings() if b.id is not None), key=lambda b: b.id):
        inf = info[b.id]
        if inf["skip"] or (only is not None and b.id not in only):
            continue
        x0, z0, w, d = CP.window(b, CP.FARM_PAD if inf["farm"] else CP.PAD)
        if x0 < gx0 or z0 < gz0 or x0 + w > gx0 + G.shape[0] or z0 + d > gz0 + G.shape[1]:
            continue                                           # another tile holds it whole
        if core is not None and not (x0 < core[2] + reach and x0 + w > core[0] - reach
                                     and z0 < core[3] + reach and z0 + d > core[1] - reach):
            continue
        t0 = time.time()
        shell, why = Shell.read(G, P, b, gx0, gz0, CP.PAD, taken, ground)
        t1 = time.time()
        times["read"] += t1 - t0
        if shell is None:
            notes[b.id] = why
            continue
        try:
            plot = find_plot(G, P, gx0, gz0, b, claimed) if inf["farm"] else None
            pls, why = plan_building(shell, inf, plot)
        except Exception as ex:                                # nothing is written yet: it stays a shell
            pls, why = [], f"error: {type(ex).__name__}: {ex}"
        t2 = time.time()
        times["plan"] += t2 - t1
        if not pls:
            notes[b.id] = why
            continue
        pr = b.pr
        address = f"{pr.get('katunimi_suomi') or 'Talo'} {pr.get('osoitenumero') or ''}".strip()
        for pl in pls:
            pl.address = address
            n0 = len(wr.ents)
            wr.building(pl, address)
            if max(b.bounds[2] - b.bounds[0], b.bounds[3] - b.bounds[1]) <= BELL_MAXB:
                homes += [(math.floor(e["Pos"][0]), math.floor(e["Pos"][2]), int(e["Pos"][1])) for e in wr.ents[n0:]]
        if pls[0].plot:
            plots.append(wr.plot(pls[0].plot, b.id))
        plans[b.id] = pls
        times["write"] += time.time() - t2
    t0 = time.time()
    bells, silent = ring_bells(G, P, gx0, gz0, wr, sites, homes)
    times["bells"] += time.time() - t0
    wr.flush(ctx)
    return plans, wr, notes, dict(bells=bells, silent=silent, plots=plots, times={k: round(v, 1) for k, v in times.items()})
