"""Lived-in interiors for generic register buildings: a rule-based generator.

The plain map builds every register building as a shell (walls, windows, one floor per storey, light
blocks, a street door, a ladder). This library fits such a shell out for villagers and players:

    b = Shell.read(G, P, register_feature, others)   # what the plain map built, read back from the grid
    plan = plan_building(b, ...)                     # storeys, stair core, corridors, flats, rooms
    blocks, block_entities, entities = interior(...) # written by Writer into the grid and the ctx lists

Everything is decided from the register (footprint, use, number of flats), the grid (height, walls,
windows, door) and OSM (entrances, shops), with randomness seeded by the building id and world cells, so
every tile gives the same result. The outside of the building is kept, except that windows move up or
down with the new storey heights. See research.md for the rules and what is guessed.
"""
import functools
import json
import zlib
from collections import deque

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import shape

import config as C

GALLERY_DEPTH = 6            # wings up to 12 blocks wide inside get a corridor along one wall
PITCH = 4                    # floor to floor: 3 blocks of air (the plain map often has 3 = 2 of air)
FLOOR_BLOCKS = ("birch_planks", "polished_andesite")      # what build.build_buildings lays as floors
SOFT = ("air", "light", "ladder")                          # shell interior besides the floors
NOT_ROOF = ("air", "light", "oak_leaves", "birch_leaves", "spruce_leaves", "oak_log", "birch_log",
            "spruce_log", "snow")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (1, -1), (-1, 1), (-1, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}


def h01(*a):
    """Stable pseudo-random number in [0, 1) from any key (world cell, building id ...)."""
    return (zlib.crc32(repr(a).encode()) & 0xFFFFFF) / 0x1000000


# ---------------------------------------------------------------- register
@functools.lru_cache(maxsize=1)
def register():
    """The building register: list of (world polygon, properties), biggest first (the plain map's order:
    where footprints overlap, the bigger building owns the cells)."""
    feats = json.load(open(C.RAW / "Rakennukset_alue_rekisteritiedot.json", encoding="utf-8"))["features"]
    out = []
    for f in feats:
        g = shape(f["geometry"])
        if g.is_empty or g.area < 6:
            continue
        out.append((g, f["properties"]))
    out.sort(key=lambda b: (-round(b[0].area, 3), b[1].get("id") or 0))
    return out


def world_poly(g):
    """Register polygon (EPSG:3879) -> list of rings in world block coordinates."""
    def ring(r):
        return [(e - C.WORLD_E0, C.WORLD_N0 - n) for e, n, *_ in r.coords]
    polys = g.geoms if g.geom_type == "MultiPolygon" else [g]
    return [(ring(p.exterior), [ring(h) for h in p.interiors]) for p in polys]


def raster(g, x0, z0, w, d):
    """Cells [x, z] of a register polygon in the window (x0, z0, w, d) of world blocks: the same cells
    as build.rasterize gives (cell (x, z) covers [x, x+1) x [z, z+1))."""
    img = Image.new("1", (w, d), 0)
    dr = ImageDraw.Draw(img)
    for ext, holes in world_poly(g):
        dr.polygon([(x - 0.5 - x0, z - 0.5 - z0) for x, z in ext], fill=1)
        for h in holes:
            dr.polygon([(x - 0.5 - x0, z - 0.5 - z0) for x, z in h], fill=0)
    return np.array(img, dtype=bool).T


def find(reg_id):
    for i, (g, pr) in enumerate(register()):
        if pr.get("id") == reg_id:
            return i, g, pr
    raise KeyError(reg_id)


def footprint(reg_id):
    """(x0, z0, mask[x, z]) of a building in world blocks: its polygon minus the cells of bigger
    buildings that overlap it. One spare cell on every side."""
    i, g, pr = find(reg_id)
    bx0, bz0, bx1, bz1 = _wbounds(g)
    x0, z0 = int(np.floor(bx0)) - 2, int(np.floor(bz0)) - 2
    w, d = int(np.ceil(bx1)) + 3 - x0, int(np.ceil(bz1)) + 3 - z0
    m = raster(g, x0, z0, w, d)
    for g2, _ in register()[:i]:
        if g2.intersects(g):
            m &= ~raster(g2, x0, z0, w, d)
    return x0, z0, m


def _wbounds(g):
    e0, n0, e1, n1 = g.bounds
    return e0 - C.WORLD_E0, C.WORLD_N0 - n1, e1 - C.WORLD_E0, C.WORLD_N0 - n0


# ---------------------------------------------------------------- the shell, read from the grid
class Shell:
    """A register building as the plain map built it. Arrays are [x, z] over the footprint window
    (world origin x0, z0); y values are world y."""

    @classmethod
    def read(cls, G, P, reg_id, gx0, gz0):
        """None-safe: returns (shell, None) or (None, reason)."""
        s = cls()
        s.reg_id = reg_id
        _, g, s.pr = find(reg_id)
        s.x0, s.z0, s.F = footprint(reg_id)
        w, d = s.F.shape
        lx, lz = s.x0 - gx0, s.z0 - gz0
        if lx < 0 or lz < 0 or lx + w > G.shape[0] or lz + d > G.shape[1]:
            return None, "outside this tile grid"
        if s.F.sum() < 60:
            return None, "footprint too small"
        s.sub = G[lx:lx + w, lz:lz + d]                      # a view: writes go to the tile grid
        names = np.array([st.split("[")[0].split(":")[-1] for st in P.states])
        N = names[s.sub]
        s.names = names
        solid = ~np.isin(N, NOT_ROOF)
        H = N.shape[2]
        s.roof = np.where(s.F, H - 1 - np.argmax(solid[:, :, ::-1], axis=2), 0)      # top block per column
        # ground floor: the lowest floor block with air above, most common level over the footprint
        isfloor = np.isin(N, FLOOR_BLOCKS)
        soft = np.isin(N, SOFT)
        cand = isfloor[:, :, :-1] & soft[:, :, 1:] & s.F[:, :, None]
        cand[:, :, :55] = False
        has = cand.any(axis=2)
        if has.sum() < 0.3 * s.F.sum():
            return None, "no generic floors found (not a plain-map shell)"
        first = np.argmax(cand, axis=2)
        vals, cnt = np.unique(first[has], return_counts=True)
        s.gb = int(vals[np.argmax(cnt)])
        # inside = columns with a floor at gb and room above; wall = the rest of the footprint
        s.inside = s.F & isfloor[:, :, s.gb] & soft[:, :, s.gb + 1] & (s.roof >= s.gb + PITCH)
        s.wall = s.F & ~s.inside
        if s.inside.sum() < 40:
            return None, "no room inside"
        # is it still the plain shell? anything but floors, air, light and the ladder means another
        # feature (or a player) has built in it: leave it alone
        ys = np.arange(H)[None, None, :]
        body = s.inside[:, :, None] & (ys > s.gb) & (ys < s.roof[:, :, None])
        s.floor_name = str(N[:, :, s.gb][s.inside][0])
        # a floor is one block of the floor material with air on both sides; the same material in a
        # run is a wall (the plain map takes wall colours from the 3D mesh, polished andesite included)
        isfloor = N == s.floor_name
        isfloor[:, :, 1:-1] &= soft[:, :, 2:] & soft[:, :, :-2]
        isfloor[:, :, s.gb] = N[:, :, s.gb] == s.floor_name
        # Inner walls under roof steps are legitimate: a solid run from somewhere up to the roof.
        # top[x, z] = the first block over the ground floor that is not air or a floor: the roof, or the
        # foot of such a wall. Anything soft above it, or a hard block that is not part of that run,
        # is foreign. A storey fits where its ceiling is at or below top.
        hard = ((~soft & ~isfloor) | (ys >= s.roof[:, :, None])) & (ys > s.gb)
        s.top = np.where(s.inside, np.argmax(hard, axis=2), 0)
        foreign = body & (ys > s.top[:, :, None]) & ~hard
        s.foreign = int((foreign.any(axis=2) & s.inside).sum())
        if s.foreign > 0.01 * s.inside.sum():
            return None, f"not a plain shell: {s.foreign} inside columns hold other blocks"
        # existing storey floors (most common set of floor levels)
        lv = isfloor & s.inside[:, :, None]
        per_y = lv.sum(axis=(0, 1))
        s.old_slabs = [int(y) for y in np.nonzero(per_y > 0.5 * s.inside.sum())[0] if y >= s.gb]
        s.N = N
        return s, None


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


def place_core(shell, masks, keep_free):
    """Find the stair core: inside every storey, tucked against the outer wall, near the street door,
    and leaving each storey in one piece. Returns (core, opening cells in the ring) or (None, None)."""
    all_k = set.intersection(*masks)
    walls = cells(shell.wall)
    door = keep_free[0]
    cands = []
    xs = [c[0] for c in all_k]
    zs = [c[1] for c in all_k]
    for rot in range(4):
        for ox in range(min(xs), max(xs) + 1):
            for oz in range(min(zs), max(zs) + 1):
                core = Core(ox, oz, rot)
                inn = core.inner()
                if not inn <= all_k:
                    continue
                ring = core.ring()
                if not ring <= (all_k | walls):
                    continue
                block = inn | ring
                if any(max(abs(k[0] - c[0]), abs(k[1] - c[1])) < 3 for k in keep_free for c in block):
                    continue
                onwall = len(ring & walls)
                cx, cz = core.cell(2, 2)
                d = abs(cx - door[0]) + abs(cz - door[1])
                cands.append((-onwall * 3 + d, rot, ox, oz))
    cands.sort()
    for _, rot, ox, oz in cands[:400]:
        core = Core(ox, oz, rot)
        block = core.inner() | core.ring()
        # opening: two ring cells side by side next to the landing, open to the floor on every storey
        opening = None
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
        for m in masks:
            free = m - block
            comp = bfs([(r[0] + dirn[0], r[1] + dirn[1])], free)
            # the ground floor stays in one piece with the street door; an upper storey may be cut in
            # two by a lower roof: the stairs must serve its bigger part
            if (m is masks[0] and (len(comp) < 0.92 * len(free) or keep_free[0] not in comp)) or \
                    len(comp) < 0.5 * len(free):
                ok = False
                break
        if ok:
            return core, (r, r2, dirn)
    return None, None


# ---------------------------------------------------------------- one storey: corridor and rooms
class Floor:
    """The plan of one storey shape: corridor cells, rooms (each a dict), walls."""


def plan_floor(mask, core, opening, n_rooms, door_in=None, seed=0):
    """mask: the storey's inside cells. Returns a Floor with
         corridor   cells of the corridor (the lobby on the ground floor)
         rooms      [dict(cells=room cells, door=(wall cell, direction into the room), seed=...)]
         walls      cells that become partition walls
       door_in: the cell just inside the street door (ground floor): the corridor reaches it."""
    block = core.inner() | core.ring()
    r, r2, dirn = opening
    o1 = (r[0] + dirn[0], r[1] + dirn[1])
    o2 = (r2[0] + dirn[0], r2[1] + dirn[1])
    free = set(bfs([o1], mask - block))                       # what can be reached from the stairs
    wd = wall_distance(free)
    deep = max(wd.values())

    gallery = deep <= GALLERY_DEPTH

    def cost(c):
        if gallery:        # a narrow wing: the corridor runs along one outer wall, rooms take the rest
            return 1.0 + 3.0 * (wd[c] - 1) + 0.01 * h01(seed, c)
        # a deep plan: the corridor keeps to the middle, rooms on both sides get the windows
        return 1.0 + 3.0 * (deep - wd[c]) + 0.01 * h01(seed, c)
    path = {o1, o2}
    if door_in is not None and door_in in free:
        path |= set(cheap_path(path, door_in, free, cost))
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
    fl = Floor()
    fl.free, fl.corridor, fl.opening = free, corridor, (r, r2, dirn)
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
BED_COLOURS = ("white", "light_blue", "red", "lime", "yellow")
CARPETS = ("red", "blue", "green", "light_gray", "cyan", "yellow", "brown")
STARTER_FOOD = (("bread", 6), ("baked_potato", 4), ("potato", 8), ("carrot", 6), ("apple", 3))
# job -> (workstation block state with {f} = facing, what the shop keeps in its chest)
WORK = {"armorer": "blast_furnace[facing={f},lit=false]", "butcher": "smoker[facing={f},lit=false]",
        "cartographer": "cartography_table", "cleric": "brewing_stand[has_bottle_0=false,has_bottle_1=false,has_bottle_2=false]",
        "farmer": "composter[level=0]", "fisherman": "barrel[facing=up,open=false]",
        "fletcher": "fletching_table", "mason": "stonecutter[facing={f}]", "shepherd": "loom[facing={f}]",
        "toolsmith": "smithing_table", "weaponsmith": "grindstone[face=floor,facing={f}]"}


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
                    return c, front
        return None, None


def furnish_flat(room, entry, key):
    """A flat: bathroom, beds, kitchen, table. Returns (items, beds) with beds = [(foot cell, head cell,
    cell to stand beside it)]."""
    ft = Fit(room, entry)
    beds = []
    near_door = {(entry[0] + dx, entry[1] + dz) for dx, dz in N8} | {entry}
    # ---- bathroom: a walled 2 x 2 with its own door in bigger flats, else a tiled corner
    done = False
    if len(room) >= 40:
        opts = []
        for (x, z) in sorted(ft.free):
            B = {(x, z), (x + 1, z), (x, z + 1), (x + 1, z + 1)}
            around = {(c[0] + dx, c[1] + dz) for c in B for dx, dz in N8} - B
            ring = around & ft.room
            if not B <= ft.free or (B | ring) & near_door:
                continue
            opts.append((len(ring), ft.dist.get((x, z), 99), (x, z), B, ring))
        for _, _, _, B, ring in sorted(opts, key=lambda o: o[:3])[:40]:
            doors = []
            for w in sorted(ring):
                for dx, dz in N4:
                    if (w[0] + dx, w[1] + dz) in B and (w[0] - dx, w[1] - dz) in ft.free - ring - B:
                        doors.append((w, (dx, dz)))
            if not doors:
                continue
            w, d = doors[0]
            out = (w[0] - d[0], w[1] - d[1])
            if ft.put(B | ring, [out]):
                for c in sorted(ring):
                    if c == w:
                        ft.add(c, 1, f"oak_door[facing={FACING[d]},half=lower,hinge=left,open=false,powered=false]")
                        ft.add(c, 2, f"oak_door[facing={FACING[d]},half=upper,hinge=left,open=false,powered=false]")
                        ft.add(c, 3, "calcite")
                    else:
                        for dy in (1, 2, 3):
                            ft.add(c, dy, "calcite")
                inside = (w[0] + d[0], w[1] + d[1])
                tub = max(B, key=lambda c: (abs(c[0] - inside[0]) + abs(c[1] - inside[1]), c))
                ft.add(tub, 1, "water_cauldron[level=3]", kind="bath")
                for c in B:
                    ft.add(c, 0, "polished_diorite")
                done = True
                break
    if not done:
        c, front = ft.thing("water_cauldron[level=3]", kind="bath")
        if c:
            ft.add(c, 0, "polished_diorite")
            ft.add(front, 0, "polished_diorite")
    # ---- beds: head against a wall, as far from the door as it goes
    colour = BED_COLOURS[int(h01(key, "bed") * len(BED_COLOURS))]
    for _ in range(2 if len(room) >= 60 else 1):
        placed = False
        for hcell in ft.wall_cells(near_entry=False):
            for w in ft.walls_of(hcell):
                foot = (hcell[0] - w[0], hcell[1] - w[1])
                sides = [(foot[0] + s[0], foot[1] + s[1]) for s in ((-w[1], w[0]), (w[1], -w[0]))]
                sides += [(foot[0] - w[0], foot[1] - w[1])]
                for acc in sides:
                    if acc in ft.free and acc not in (hcell, foot) and ft.put([hcell, foot], [acc]):
                        f = FACING[w]                          # the bed points its head at the wall
                        ft.add(foot, 1, f"{colour}_bed[facing={f},occupied=false,part=foot]", kind="bed")
                        ft.add(hcell, 1, f"{colour}_bed[facing={f},occupied=false,part=head]", kind="bed")
                        beds.append((foot, hcell, acc))
                        placed = True
                        break
                if placed:
                    break
            if placed:
                break
    # ---- kitchen corner: furnace, worktop, food chest (no smoker or barrel: those are villager
    # workstations, a villager would take a job in somebody's kitchen)
    ft.thing("furnace[facing={f},lit=false]", kind="furnace")
    ft.thing("crafting_table")
    ft.thing("chest[facing={f},type=single,waterlogged=false]", kind="food")
    # ---- living corner: a table against the wall with seats beside it
    t, _ = ft.thing("spruce_slab[type=top,waterlogged=false]", near_entry=False)
    if t:
        n = 0
        for dx, dz in N4:
            s = (t[0] + dx, t[1] + dz)
            if n < 2 and s in ft.free and s not in ft.must and ft.put([s]):
                ft.add(s, 1, f"spruce_stairs[facing={FACING[(-dx, -dz)]},half=bottom,shape=straight,waterlogged=false]")
                n += 1
    carpet = CARPETS[int(h01(key, "carpet") * len(CARPETS))]
    mid = sorted(ft.free, key=lambda c: (-min(4, len([1 for d in N8 if (c[0] + d[0], c[1] + d[1]) in ft.free])), c))
    for c in mid[:1]:
        for dx, dz in ((0, 0), (1, 0), (0, 1), (1, 1)):
            if (c[0] + dx, c[1] + dz) in ft.free:
                ft.add((c[0] + dx, c[1] + dz), 1, f"{carpet}_carpet")
        ft.add(c, 3, "light[level=14,waterlogged=false]")
    return ft.items, beds


def furnish_common(room, entry, use, jobs=()):
    """Shared rooms and shops. use: shop | club | bike | laundry | bins. jobs: the jobs whose
    workstations stand here. Returns (items, {job index: workstation cell})."""
    ft = Fit(room, entry)
    stations = {}
    if use in ("shop", "club"):
        for i, job in enumerate(jobs):
            c, _ = ft.thing(WORK[job], near_entry=False, kind="work", job=job)
            if c:
                stations[i] = c
        if use == "shop":                                     # a counter between the door and the back
            n = 0
            for c in sorted(ft.free, key=lambda c: (abs(ft.dist.get(c, 99) - 3), c)):
                if n >= 3:
                    break
                if c != entry and c not in ft.must and ft.put([c]):
                    ft.add(c, 1, "smooth_stone_slab[type=top,waterlogged=false]")
                    n += 1
            ft.thing("chest[facing={f},type=single,waterlogged=false]", kind="stock")
        else:
            t, _ = ft.thing("spruce_slab[type=top,waterlogged=false]")
            ft.thing("crafting_table")
    elif use == "bike":
        for k in range(max(2, len(room) // 8)):                # rows of posts as bike stands
            ft.thing("oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]", near_entry=bool(k % 2))
    elif use == "laundry":
        for k in range(3):
            ft.thing("dropper[facing={f},triggered=false]")
        ft.thing("smooth_stone_slab[type=top,waterlogged=false]", near_entry=False)
    elif use == "bins":
        for col in ("green", "blue", "brown", "gray")[:max(2, len(room) // 6)]:
            ft.thing(f"{col}_concrete")
    c = sorted(ft.free)[len(ft.free) // 2] if ft.free else entry
    ft.add(c, 3, "light[level=14,waterlogged=false]")
    return ft.items, stations


# ---------------------------------------------------------------- OSM: entrances, shops, streets
SHOP_AMENITIES = ("cafe", "restaurant", "bar", "pub", "fast_food", "pharmacy", "bank", "library", "dentist",
                  "doctors", "clinic", "post_office", "kindergarten", "veterinary")
STREETS = ("primary", "secondary", "tertiary")
# what an OSM shop employs (villager jobs; no librarian or leatherworker: lecterns and cauldrons stand
# in every stairwell and bathroom, such a villager would work there instead)
JOBS_BY_TAG = (
    (("supermarket", "convenience", "bakery", "greengrocer", "butcher", "seafood", "deli", "kiosk"),
     ("butcher", "fisherman", "farmer")),
    (("cafe", "restaurant", "bar", "pub", "fast_food"), ("butcher", "farmer")),
    (("pharmacy", "doctors", "dentist", "clinic", "chemist", "veterinary"), ("cleric",)),
    (("clothes", "shoes", "tailor", "fabric", "second_hand"), ("shepherd", "fletcher")),
    (("books", "library", "stationery", "travel_agency", "post_office"), ("cartographer",)),
    (("hardware", "doityourself", "bicycle", "car_repair", "locksmith"), ("toolsmith", "weaponsmith", "armorer", "mason")),
)
# shops the rules invent where the register or the street says "shop" but OSM names none
GENERIC_SHOPS = (("Lähikauppa", ("butcher", "fisherman", "farmer")),
                 ("Paja", ("toolsmith", "mason", "weaponsmith", "armorer")),
                 ("Käsityöpuoti", ("shepherd", "fletcher", "cartographer")),
                 ("Apteekki", ("cleric", "cartographer")))
CLUB_JOBS = ("fletcher", "mason", "shepherd", "cartographer")


@functools.lru_cache(maxsize=1)
def osm():
    """(entrances [(x, z)], shops [(x, z, tags)], street lines [[(x, z) ...]]) in world blocks."""
    import os
    from pyproj import Transformer
    t = Transformer.from_crs(4326, 3879, always_xy=True)
    els = json.load(open(os.environ.get("HMC_OSM", C.RAW / "osm.json"), encoding="utf-8"))["elements"]

    def w(lon, lat):
        e, n = t.transform(lon, lat)
        return e - C.WORLD_E0, C.WORLD_N0 - n
    ents, shops, streets = [], [], []
    for el in els:
        tg = el.get("tags") or {}
        if el["type"] == "node" and "lon" in el:
            if "entrance" in tg:
                ents.append(w(el["lon"], el["lat"]))
            if "shop" in tg or "office" in tg or "craft" in tg or tg.get("amenity") in SHOP_AMENITIES:
                shops.append(w(el["lon"], el["lat"]) + (tg,))
        elif el["type"] == "way" and tg.get("highway") in STREETS and el.get("geometry"):
            streets.append([w(p["lon"], p["lat"]) for p in el["geometry"] if p])
    return ents, shops, streets


def shop_of(reg_id):
    """None, or (name, jobs, source) for the ground-floor shop of a building: an OSM shop in it, or the
    register calls it residential + commercial, or it stands on a main street (primary..tertiary)."""
    from shapely.geometry import LineString, Point, Polygon
    _, g, pr = find(reg_id)
    poly = Polygon(world_poly(g)[0][0])
    ents, shops, streets = osm()
    for x, z, tg in shops:
        if poly.buffer(1.5).contains(Point(x, z)):
            kind = tg.get("shop") or tg.get("amenity") or tg.get("craft") or "office"
            jobs = next((j for keys, j in JOBS_BY_TAG if kind in keys), ("cartographer", "fletcher"))
            return tg.get("name") or kind.capitalize(), jobs, "OSM"
    pick = GENERIC_SHOPS[sum(int(ch) for ch in str(reg_id)) % len(GENERIC_SHOPS)]
    if "liike" in (pr.get("tyyppi") or "").lower():
        return pick[0], pick[1], "register"
    if any(LineString(s).distance(poly) <= 14 for s in streets if len(s) > 1):
        return pick[0], pick[1], "street"
    return None


def n_villagers(pr, per=30, most=3):
    flats = pr.get("i_asuinhuoneistojen_lkm") or pr.get("i_huoneistojen_lkm") or 0
    return int(min(most, max(1, -(-int(flats) // per)))) if flats else 1


def assign_jobs(reg_ids, farm_at=None, reach=40):
    """Who works where, from the register alone (so every tile agrees). Returns {reg_id: dict(
    villagers=[job or "nitwit" ...], stations=[(job, home reg_id, villager index) ...] to stand in this
    building, shop=(name, jobs, source) or None)}. A villager works in its building's shop, else in a
    shop within `reach` blocks, else in its building's club room. The first villager of the building
    nearest farm_at is the farmer of the yard plot."""
    from shapely.geometry import Point, Polygon
    polys = {r: Polygon(world_poly(find(r)[1])[0][0]) for r in reg_ids}
    shops = {r: shop_of(r) for r in reg_ids}
    out = {r: dict(villagers=[], stations=[], shop=shops[r]) for r in reg_ids}
    farm_home = min(reg_ids, key=lambda r: (polys[r].distance(Point(farm_at)), r)) if farm_at else None
    count = 0
    for r in sorted(reg_ids):
        for i in range(n_villagers(find(r)[2])):
            count += 1
            if r == farm_home and i == 0:
                out[r]["villagers"].append("farmer")           # workstation: the composter in the yard
                continue
            if count % 9 == 0:
                out[r]["villagers"].append("nitwit")
                continue
            work = r if shops[r] else None
            if work is None:
                near = sorted((polys[r].distance(polys[s]), s) for s in reg_ids
                              if shops[s] and len(out[s]["stations"]) < 6)
                if near and near[0][0] <= reach:
                    work = near[0][1]
            if work is None:
                work, jobs = r, CLUB_JOBS
            else:
                jobs = shops[work][1]
            job = jobs[len(out[work]["stations"]) % len(jobs)]
            out[work]["stations"].append((job, r, i))
            out[r]["villagers"].append(job)
    return out


# ---------------------------------------------------------------- a whole building
class Plan:
    """Everything decided for one building, in window cells; write() puts it into the grid."""


def street_doors(shell):
    """[(door cell, cell just inside)] of the street doors the plain map made (ground floor)."""
    out = []
    y = shell.gb + 1
    inside = cells(shell.inside)
    for x, z in zip(*np.nonzero(shell.F)):
        if shell.N[x, z, y] == "oak_door" and not shell.inside[x, z]:
            inn = [(int(x) + dx, int(z) + dz) for dx, dz in N4 if (int(x) + dx, int(z) + dz) in inside]
            if inn:
                out.append(((int(x), int(z)), inn[0]))
    return sorted(out)


def door_spots(shell, room):
    """Wall cells where a new street door fits into `room`: [(wall cell, (dx, dz) pointing out)].
    The cell outside must be open and its ground at floor level or one step below."""
    out = []
    w, d = shell.F.shape
    g = shell.gb
    for c in sorted(room):
        for dx, dz in N4:
            wc = (c[0] + dx, c[1] + dz)
            oc = (c[0] + 2 * dx, c[1] + 2 * dz)
            if not (0 <= oc[0] < w and 0 <= oc[1] < d) or not shell.wall[wc] or shell.F[oc]:
                continue
            col = shell.N[oc[0], oc[1]]
            open_air = all(col[y] in ("air", "light", "short_grass") for y in (g + 1, g + 2))
            ground = col[g] not in NOT_ROOF or (col[g] in ("air", "light") and col[g - 1] not in NOT_ROOF)
            if open_air and ground and shell.roof[wc] >= g + 3:
                out.append((wc, (dx, dz)))
    return out


def plan_building(shell, spec):
    """spec: dict(villagers=[jobs], stations=[(job, home, index)], shop=(name, jobs, source) or None).
    Returns (plan, None) or (None, reason)."""
    s = shell
    pl = Plan()
    pl.shell, pl.spec = s, spec
    pr = s.pr
    # ---- storeys
    floors, masks = [], []
    k = 0
    while True:
        f = s.gb + PITCH * k
        m = cells(s.inside & (s.top >= f + PITCH))
        if len(m) < max(60, 0.2 * s.inside.sum()):
            break
        floors.append(f)
        masks.append(m)
        k += 1
    if len(floors) < 2:
        return None, "one storey: not handled yet"
    # ---- street door
    doors = street_doors(s)
    ents = [(x - s.x0, z - s.z0) for x, z in osm()[0]]
    doors = [d for d in doors if d[1] in masks[0]]
    if not doors:
        return None, "no street door"
    doors.sort(key=lambda d: (min([abs(d[0][0] - e[0]) + abs(d[0][1] - e[1]) for e in ents] or [0]), d))
    pl.door, pl.door_in = doors[0]
    # a footprint in several separate parts: only the part behind the street door is fitted out
    pl.part = set(bfs([pl.door_in], masks[0]))
    keep = [k for k, m in enumerate(masks) if len(m & pl.part) >= 60]
    floors, masks = [floors[k] for k in keep], [masks[k] & pl.part for k in keep]
    pl.other_doors = [d for d in doors[1:] if d[1] in pl.part]
    if len(floors) < 2:
        return None, "one storey: not handled yet"
    # ---- stair core (drop top storeys it cannot reach)
    core = None
    while len(floors) >= 2:
        core, opening = place_core(s, masks, [pl.door_in])
        if core:
            break
        floors.pop()
        masks.pop()
    if not core:
        return None, "no place for a stair core"
    pl.floors, pl.masks, pl.core, pl.opening = floors, masks, core, opening
    # ---- floor plans (one per storey shape)
    flats_reg = int(pr.get("i_asuinhuoneistojen_lkm") or pr.get("i_huoneistojen_lkm") or 2 * len(floors))
    per_storey = int(min(12, max(2, round(flats_reg / len(floors)))))
    cache = {}
    pl.plans = []
    for k, m in enumerate(masks):
        key = (frozenset(m), k == 0)
        if key not in cache:
            cache[key] = plan_floor(m, core, opening, per_storey + (2 if k == 0 else 0),
                                    pl.door_in if k == 0 else None, seed=s.reg_id)
        pl.plans.append(cache[key])
    # ---- what each room is
    ground = pl.plans[0]
    by_size = sorted(ground.rooms, key=lambda r: (-len(r["cells"]), r["index"]))
    uses = {}
    rest = list(by_size)
    if (spec.get("shop") or spec.get("stations")) and rest:
        uses[rest.pop(0)["index"]] = "shop" if spec.get("shop") else "club"
    small = sorted(rest, key=lambda r: (len(r["cells"]), r["index"]))
    take = ["bins", "laundry", "bike"] if len(rest) >= 4 else ["bins", "bike"] if len(rest) == 3 else \
        ["bike"] if len(rest) == 2 else []
    for u, r in zip(take, small):
        uses[r["index"]] = u
    pl.ground_use = {r["index"]: uses.get(r["index"], "flat") for r in ground.rooms}
    # ---- furniture (the same room shape is furnished the same on every storey)
    fcache = {}
    pl.rooms = []                    # one entry per room of every storey
    pl.stations = {}
    no = 0
    for k, fp in enumerate(pl.plans):
        for r in fp.rooms:
            use = pl.ground_use[r["index"]] if k == 0 else "flat"
            key = (frozenset(r["cells"]), r["entry"], use)
            if key not in fcache:
                if use == "flat":
                    fcache[key] = furnish_flat(r["cells"], r["entry"], (s.reg_id, r["index"]))
                else:
                    jobs = [j for j, _, _ in spec.get("stations", [])] if use in ("shop", "club") else []
                    fcache[key] = furnish_common(r["cells"], r["entry"], use, jobs)
            items, extra = fcache[key]
            rec = dict(storey=k, room=r, use=use, items=items, number=None, beds=[], villager=None)
            if use == "flat":
                no += 1
                rec["number"] = no
                rec["beds"] = extra
            elif use in ("shop", "club"):
                pl.stations = extra
            pl.rooms.append(rec)
    # ---- homes: a flat with a bed per villager, lowest storeys first, nearest the stairs first
    o = opening[0]
    homes = sorted((r for r in pl.rooms if r["use"] == "flat" and r["beds"]),
                   key=lambda r: (r["storey"], abs(r["room"]["entry"][0] - o[0]) + abs(r["room"]["entry"][1] - o[1]),
                                  r["number"]))
    for i, (job, home) in enumerate(zip(spec.get("villagers", []), homes)):
        home["villager"] = (i, job)
    pl.n_flats = no
    return pl, None


# ---------------------------------------------------------------- writing
BE_ID = {"chest": "chest", "furnace": "furnace", "smoker": "smoker", "blast_furnace": "blast_furnace",
         "barrel": "barrel", "dropper": "dropper", "brewing_stand": "brewing_stand", "bell": "bell",
         "lectern": "lectern"}
ROOM_SIGN = {"bike": "Pyörävarasto", "laundry": "Pesula", "bins": "Jätehuone", "club": "Kerhohuone"}
VILLAGER_TYPES = ("plains", "taiga", "plains", "snow")


class Writer:
    """Writes plans into the tile grid and collects block entities and mobs (world coordinates)."""

    def __init__(self, P):
        import extras
        self.X = extras
        self.P = P
        self.bes = {}                     # (x, y, z) world -> block entity dict
        self.ents = []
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

    def building(self, pl, address):
        s, P = pl.shell, self.P
        X = self.X
        AIR = 0
        floor_id = P(s.floor_name)
        n = len(pl.floors)
        f_top = pl.floors[-1]
        inside = pl.part
        ceil = lambda k, c: (pl.floors[k + 1] if k + 1 < n else int(s.top[c]))      # first block over storey k
        # ---- 1. empty the shell and lay the new floors
        for c in sorted(inside):
            top = int(s.top[c])
            col = s.sub[c[0], c[1]]
            col[s.gb + 1:top] = AIR
            for k in range(1, n):
                if pl.floors[k] < top:
                    col[pl.floors[k]] = floor_id
            for k in range(n):                                # where a storey does not fit: solid
                if c not in pl.masks[k] and pl.floors[k] + 1 < top:
                    col[pl.floors[k] + 1:min(ceil(k, c), top)] = P("calcite")
        # ---- 2. windows follow the new storeys (same columns as before, two blocks high)
        if s.old_slabs[:n] != pl.floors or len(s.old_slabs) != n:
            glass = P("glass")
            rows = {f + dy for f in pl.floors for dy in (2, 3)}
            for x, z in zip(*np.nonzero(s.wall)):
                if not any((x + dx, z + dz) in inside for dx, dz in N8):
                    continue
                col = s.sub[x, z]
                r = int(s.roof[x, z])
                names = s.N[x, z, s.gb + 1:r - 1]
                if "glass" not in names:
                    continue
                solid = [int(v) for v, nm in zip(col[s.gb + 1:r - 1], names) if nm not in ("glass", "air", "oak_door", "light")]
                if not solid:
                    continue
                wall_id = max(sorted(set(solid)), key=solid.count)
                for y in range(s.gb + 1, r - 1):
                    if s.N[x, z, y] in ("oak_door",):
                        continue
                    if y in rows:
                        col[y] = glass
                    elif s.N[x, z, y] == "glass":
                        col[y] = wall_id
        # ---- 3. the stair core
        core = pl.core
        ring = core.ring()
        r1, r2, dirn = pl.opening
        up = FACING[core.du]
        down = FACING[(-core.du[0], -core.du[1])]
        st = "stone_brick_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
        lights = []
        for k, f in enumerate(pl.floors):
            last = k == n - 1
            for c in ring:
                if c in inside:
                    hi = ceil(k, c)
                    for y in range(f + 1, hi):
                        self.set(s, c, y, "stone_bricks")
            for c in (r1, r2):                                 # the way in: two wide, three high
                for y in range(f + 1, f + 4):
                    self.set(s, c, y, "minecraft:air")
            for u in range(CORE_U):
                for v in range(CORE_V):
                    c = core.cell(u, v)
                    if k > 0:                                  # the floor is open over the flights
                        # open over both flights and the half landing: a walker 1.95 high stepping up
                        # needs 2.5 blocks of air; kept: the landing, the last step, the middle wall
                        keep = u <= 1 or (u == 2 and v >= 2) or (u == 3 and v == 2)
                        if not keep:
                            self.set(s, c, f, "minecraft:air")
                    if u in (2, 3) and v == 2:                 # wall between the flights
                        for y in range(f, ceil(k, c)):
                            self.set(s, c, y, "stone_bricks")
            if last:                                           # no flight up: a railing at the edge
                for v in (0, 1, 0):                             # twice: the posts join each other
                    self.set(s, core.cell(1, v), f + 1, self.fence(s, core.cell(1, v), f + 1))
            else:
                for v in (0, 1):
                    self.set(s, core.cell(2, v), f + 1, st.format(f=up))
                    self.set(s, core.cell(3, v), f + 1, "stone_bricks")
                    self.set(s, core.cell(3, v), f + 2, st.format(f=up))
                for u in (4, 5):                               # the half landing: one layer
                    for v in range(CORE_V):
                        self.set(s, core.cell(u, v), f + 2, "stone_bricks")
                for v in (3, 4):
                    self.set(s, core.cell(3, v), f + 3, st.format(f=down))
                    self.set(s, core.cell(2, v), f + 4, st.format(f=down))
            lights.append((core.cell(0, 2), f + 3))
            if not last:
                lights.append((core.cell(5, 2), f + 4))
        for c, y in lights:                                    # after the flights: nothing overwrites them
            self.set(s, c, y, "light[level=14,waterlogged=false]")
        # ---- 4. storeys: partitions, doors, furniture, signs
        counts = dict(flats=0, beds=0, chests=0, signs=0, doors=0, workstations=0, villagers=0, lecterns=0)
        for k, (f, fp) in enumerate(zip(pl.floors, pl.plans)):
            for c in sorted(fp.walls):
                for y in range(f + 1, ceil(k, c)):
                    self.set(s, c, y, "calcite")
            for c in sorted(fp.corridor):                      # corridor lights
                if (c[0] + s.x0 + c[1] + s.z0) % 5 == 0:
                    self.set(s, c, f + 3, "light[level=13,waterlogged=false]")
        for rec in pl.rooms:
            k, r = rec["storey"], rec["room"]
            f = pl.floors[k]
            w, d = r["door"]
            face = FACING[d]
            self.set(s, w, f + 1, f"oak_door[facing={face},half=lower,hinge=left,open=false,powered=false]")
            self.set(s, w, f + 2, f"oak_door[facing={face},half=upper,hinge=left,open=false,powered=false]")
            for y in range(f + 3, ceil(k, w)):
                self.set(s, w, y, "calcite")
            counts["doors"] += 1
            for c, dy, state, extra in rec["items"]:
                if state == "calcite" and dy == 3:
                    for y in range(f + 3, ceil(k, c)):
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
                elif kind == "furnace":
                    self.bes[wpos] = X.furnace(wpos[0], wpos[1], wpos[2], fuel=("charcoal", 4))
                elif kind == "work":
                    counts["workstations"] += 1
                elif kind == "bed" and "part=head" in state:
                    counts["beds"] += 1
            # the sign over the door, on the corridor side
            sc = (w[0] - d[0], w[1] - d[1])
            if rec["use"] == "flat":
                counts["flats"] += 1
                lines = ["Asunto", str(rec["number"])]
            elif rec["use"] == "shop":
                lines = [pl.spec["shop"][0]]
            else:
                lines = [ROOM_SIGN[rec["use"]]]
            back = FACING[(-d[0], -d[1])]
            wpos = self.set(s, sc, f + 3, f"oak_wall_sign[facing={back},waterlogged=false]")
            self.bes[wpos] = X.sign(*wpos, front=lines)
            counts["signs"] += 1
            if rec["villager"] is not None and rec["beds"]:
                i, job = rec["villager"]
                acc = rec["beds"][0][2]
                x, z = acc[0] + s.x0, acc[1] + s.z0
                self.ents.append(X.villager(x + 0.5, f + 1, z + 0.5, job,
                                            vtype=VILLAGER_TYPES[int(h01(s.reg_id, i) * len(VILLAGER_TYPES))],
                                            yaw=round(h01(s.reg_id, i, "yaw") * 360 - 180, 1),
                                            tags=["living", f"living_b{s.reg_id}", f"living_flat{rec['number']}"]))
                counts["villagers"] += 1
        # ---- 5. lobby: the book of flats on a lectern, the address beside the street door
        ground = pl.plans[0]
        key_cells = {pl.door_in, (r1[0] + dirn[0], r1[1] + dirn[1]), (r2[0] + dirn[0], r2[1] + dirn[1])}
        key_cells |= {(r["door"][0][0] - r["door"][1][0], r["door"][0][1] - r["door"][1][1]) for r in ground.rooms}
        dist = bfs([pl.door_in], ground.corridor)
        spots = [(clear, c) for clear in (1, 0)               # first try: not right beside a doorway
                 for c in sorted(ground.corridor, key=lambda c: (abs(dist.get(c, 99) - 3), c))]
        pl.lectern = None
        for clear, c in spots:
            wl = [dd for dd in N4 if (c[0] + dd[0], c[1] + dd[1]) not in ground.free]
            if not wl or any(max(abs(c[0] - q[0]), abs(c[1] - q[1])) <= clear for q in key_cells):
                continue
            if not connected(ground.corridor - {c}, key_cells & ground.corridor) or \
                    len(bfs([pl.door_in], ground.corridor - {c})) != len(ground.corridor) - 1:
                continue
            face = FACING[(-wl[0][0], -wl[0][1])]
            wpos = self.set(s, c, s.gb + 1, f"lectern[facing={face},has_book=true,powered=false]")
            self.bes[wpos] = X.lectern(*wpos, title=address[:32], pages=self.book(pl, address))
            counts["lecterns"] += 1
            pl.lectern = c
            break
        dx, dz = pl.door[0] - pl.door_in[0], pl.door[1] - pl.door_in[1]          # pointing out
        for side in ((-dz, dx), (dz, -dx)):
            wc = (pl.door[0] + side[0], pl.door[1] + side[1])
            oc = (wc[0] + dx, wc[1] + dz)
            if s.wall[wc] and not s.F[oc] and s.N[oc[0], oc[1], s.gb + 2] in ("air", "light") \
                    and s.N[wc[0], wc[1], s.gb + 2] not in ("air", "light", "glass", "oak_door"):
                wpos = self.set(s, oc, s.gb + 2, f"oak_wall_sign[facing={FACING[(dx, dz)]},waterlogged=false]")
                street, _, num = address.rpartition(" ")
                shop = pl.spec.get("shop")
                self.bes[wpos] = X.sign(*wpos, front=[street, num, "", shop[0] if shop else ""])
                counts["signs"] += 1
                pl.address_sign = oc
                break
        # ---- 6. the shop gets its own street door where the pavement is level with its floor
        pl.shop_door = None
        for rec in pl.rooms:
            if rec["storey"] == 0 and rec["use"] == "shop":
                taken = {c for c, dy, st, _ in rec["items"] if dy == 1 and not st.endswith("_carpet")}
                spots = [(wc, d) for wc, d in door_spots(s, rec["room"]["cells"] - taken)
                         if all(max(abs(wc[0] - o[0][0]), abs(wc[1] - o[0][1])) > 2 for o in [(pl.door,)] + [(q[0],) for q in pl.other_doors])]
                if spots:
                    wc, d = min(spots, key=lambda sp: (abs(sp[0][0] - pl.door[0]) + abs(sp[0][1] - pl.door[1]), sp))
                    face = FACING[d]
                    self.set(s, wc, s.gb + 1, f"oak_door[facing={face},half=lower,hinge=left,open=false,powered=false]")
                    self.set(s, wc, s.gb + 2, f"oak_door[facing={face},half=upper,hinge=left,open=false,powered=false]")
                    pl.shop_door = (wc, d)
                    counts["doors"] += 1
        # other street doors of the plain map: fine if they lead into a room, else closed with glass
        for dc, inn in pl.other_doors:
            if inn not in ground.corridor and not any(inn in r["cells"] for r in ground.rooms):
                self.set(s, dc, s.gb + 1, "glass")
                self.set(s, dc, s.gb + 2, "glass")
        counts["storeys"] = n
        counts["shop"] = pl.spec["shop"][0] if pl.spec.get("shop") else None
        self.report[s.reg_id] = counts
        return counts

    def fence(self, s, c, y):
        """A fence post state joined to the fences and walls beside it (cells set before this call
        count, so place the neighbours first or call again)."""
        import walk
        props = {}
        for (dx, dz), name in FACING.items():
            n = (c[0] + dx, c[1] + dz)
            st = self.P.states[s.sub[n[0], n[1], y]]
            props[name] = st.split(":")[-1].startswith("oak_fence") or walk.classify(st) == walk.FULL
        # the pair of railing posts join each other: the second call sees the first
        return "oak_fence[" + ",".join(f"{k}={'true' if props[k] else 'false'}" for k in ("east", "north", "south")) + \
            f",waterlogged=false,west={'true' if props['west'] else 'false'}]"

    def book(self, pl, address):
        """Pages of the stairwell book: which flats are free for players."""
        taken = {r["number"] for r in pl.rooms if r["villager"] is not None}
        free = pl.n_flats - len(taken)
        pages = [f"{address}\n\nAsunnot / Flats\n{pl.n_flats} asuntoa\n{free} vapaana\n\n"
                 "vapaa = free:\nmove in, the bed\nis yours\n\nvarattu = a\nvillager lives\nthere"]
        lines = []
        for k in range(len(pl.floors)):
            lines.append(f"{k + 1}. kerros")
            for r in pl.rooms:
                if r["storey"] == k and r["use"] == "flat":
                    lines.append(f" As {r['number']}  {'varattu' if r['number'] in taken else 'vapaa'}")
        for i in range(0, len(lines), 13):
            pages.append("\n".join(lines[i:i + 13]))
        return pages

    def flush(self, ctx):
        ctx["block_entities"].extend(self.bes[k] for k in sorted(self.bes))
        ctx["entities"].extend(self.ents)

    # ------------------------------------------------------------ the yard
    def yard(self, G, gx0, gz0, cfg):
        """Bell, vegetable plot with a composter, cats: on open ground at declared world cells.
        cfg: dict(bell=[x, z], plot=[x0, z0, x1, z1], cats=[[x, z], ...]). Each part is built only when
        its ground is flat, open and inside the grid; the report says what was built."""
        P, X = self.P, self.X
        names = np.array([st.split("[")[0].split(":")[-1] for st in P.states])
        soft = ("air", "light", "short_grass", "tall_grass", "fern", "dandelion", "poppy", "oxeye_daisy",
                "cornflower", "azure_bluet", "allium", "pink_tulip")
        rep = {}

        def ground(x, z):
            """World y of the top block of the ground at a cell, None if not open ground in the grid."""
            lx, lz = x - gx0, z - gz0
            if not (0 <= lx < G.shape[0] and 0 <= lz < G.shape[1]):
                return None
            col = names[G[lx, lz, 55:110]]
            hard = np.nonzero(~np.isin(col, soft))[0]
            return int(hard[-1]) + 55 if len(hard) and hard[-1] < 50 else None

        def put(x, y, z, state):
            G[x - gx0, z - gz0, y] = P(state)

        bell = cfg.get("bell")
        if bell:
            y = ground(*bell)
            if y is not None:
                put(bell[0], y + 1, bell[1], "bell[attachment=floor,facing=north,powered=false]")
                for dy in (2, 3):
                    put(bell[0], y + dy, bell[1], "minecraft:air")
                self.bes[(bell[0], y + 1, bell[1])] = X.block_entity(bell[0], y + 1, bell[1], "bell")
                rep["bell"] = [bell[0], y + 1, bell[1]]
        plot = cfg.get("plot")
        if plot:
            x0, z0, x1, z1 = plot
            ys = {ground(x, z) for x in range(x0, x1) for z in range(z0, z1)}
            if len(ys) == 1 and None not in ys:
                y = ys.pop()
                crops = ("wheat[age=7]", "potatoes[age=7]", "carrots[age=7]", "beetroots[age=3]")
                gate = (x0 + (x1 - x0) // 2, z0)                 # an opening two cells wide (no gate:
                for x in range(x0, x1):                           # villagers cannot open fence gates)
                    for z in range(z0, z1):
                        for dy in (1, 2, 3):
                            put(x, y + dy, z, "minecraft:air")
                        edge = x in (x0, x1 - 1) or z in (z0, z1 - 1)
                        if edge:
                            if (x, z) in (gate, (gate[0] - 1, gate[1])):
                                continue
                            e, w_ = x + 1 < x1 and z in (z0, z1 - 1), x - 1 >= x0 and z in (z0, z1 - 1)
                            n_, s_ = z - 1 >= z0 and x in (x0, x1 - 1), z + 1 < z1 and x in (x0, x1 - 1)
                            if z == z0 and (x + 1, z) in (gate, (gate[0] - 1, gate[1])):
                                e = False
                            if z == z0 and (x - 1, z) in (gate, (gate[0] - 1, gate[1])):
                                w_ = False
                            b = lambda v: "true" if v else "false"
                            put(x, y + 1, z, f"oak_fence[east={b(e)},north={b(n_)},south={b(s_)},waterlogged=false,west={b(w_)}]")
                        elif (x, z) == (x0 + (x1 - x0) // 2, z0 + (z1 - z0) // 2):
                            put(x, y, z, "water[level=0]")
                            put(x, y + 1, z, "oak_slab[type=bottom,waterlogged=false]")   # nobody falls in
                        elif (x, z) == (x0 + 1, z0 + 1):
                            put(x, y + 1, z, "composter[level=0]")
                            rep["composter"] = [x, y + 1, z]
                        elif (x - gate[0]) in (0, -1) or (x, z) in ((x0 + 2, z0 + 1), (x0 + 1, z0 + 2)):
                            pass                                  # a path from the opening, room at the composter
                        else:
                            put(x, y, z, "farmland[moisture=7]")
                            put(x, y + 1, z, crops[(x + 2 * z) % len(crops)])
                rep["plot"] = [x0, z0, x1, z1, y]
            else:
                rep["plot"] = "ground not flat or not open: not built"
        cats = []
        for i, (x, z) in enumerate(cfg.get("cats", [])):
            y = ground(x, z)
            if y is not None:
                kind = ("tabby", "black", "calico", "british_shorthair")[i % 4]
                self.ents.append(X.cat(x + 0.5, y + 1, z + 0.5, kind, tags=["living", "living_yard"]))
                cats.append([x, y + 1, z])
        rep["cats"] = cats
        self.report["yard"] = rep
        return rep


# ---------------------------------------------------------------- the feature entry
def interior(G, P, gx0, gz0, reg_id, spec, writer):
    """Fit out one register building in the grid. Returns (plan, None) or (None, reason)."""
    shell, why = Shell.read(G, P, reg_id, gx0, gz0)
    if shell is None:
        return None, why
    plan, why = plan_building(shell, spec)
    if plan is None:
        return None, why
    pr = shell.pr
    address = f"{pr.get('katunimi_suomi') or 'Talo'} {pr.get('osoitenumero') or ''}".strip()
    plan.address = address
    writer.building(plan, address)
    return plan, None


def run(ctx, reg_ids, yard=None):
    """Fit out the listed register buildings (and the yard). The feature's build(ctx) calls this."""
    G, P = ctx["G"], ctx["P"]
    jobs = assign_jobs(reg_ids, farm_at=(yard or {}).get("plot", [None, None])[:2] if yard and yard.get("plot") else None)
    wr = Writer(P)
    plans, notes = {}, {}
    for r in reg_ids:
        plan, why = interior(G, P, C.GX0, C.GZ0, r, jobs[r], wr)
        if plan is None:
            notes[r] = why
        else:
            plans[r] = plan
    if yard:
        wr.yard(G, C.GX0, C.GZ0, yard)
    wr.flush(ctx)
    return plans, wr, notes
