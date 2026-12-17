"""Jätkäsaari interiors: real floor-by-floor interiors for blocks of flats whose sales brochures publish
floor plans of every storey (or of a typical storey).

The plans were traced by tools/trace_plans.py (dev tool, PyMuPDF) into plans/<key>.json: per plan page a
1 m grid on the building-register footprint (the same cells build_buildings fills), with
    rows   structure codes per cell: ' ' outside the footprint, 'R' facade wall, 'W' facade window,
           '#' inner wall, 'D' doorway, '.' floor, 'x' not in this storey's plan (setback, lower wing)
    marks  room names and fixture codes of the plan [x, z, code, word]
    apts   apartment labels [x, z, id, type] (B46, "3h+kt+v")
    cores  the stair cores: 4 x 4 cells at the lift / stair hall label (2 x 2 lift, stair winding round it)
Sources, scale fits and what is guessed: research.md.

The feature keeps each building's exterior from build_buildings (facade material, roof, parapet) and
rebuilds the inside: storey slabs every 3 blocks (4 for the lowest storeys when the base roof is higher), the
facade windows where the plan has them, inner walls, doors, rooms by type with furniture, ceiling lights,
a stair round a lift shaft in every stair core and entrance doors from the street. Every room is joined to
its storey's stair hall: where the 1 m grid closed a doorway, the fewest wall blocks are opened.

Entry: build(ctx) (landmark phase, after the base buildings). A building is only built when the tile grid
holds its whole footprint; everything is computed from world coordinates, so every tile gives the same
blocks. Writes only inside the register footprints.
"""
import heapq
import json
from collections import deque
from pathlib import Path

import numpy as np

import config as C

HERE = Path(__file__).resolve().parent
KEYS = ["melkinlaituri4", "atlantinkatu10", "atlantinkatu8", "azorit", "l39_a", "l39_b", "l39_c"]
AIR = 0
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
RING12 = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1)]

INWALL = "white_concrete"
FLOOR = {"o": "birch_planks", "m": "birch_planks", "k": "birch_planks", "e": "birch_planks", "v": "birch_planks",
         "b": "calcite", "w": "calcite", "s": "spruce_planks", "l": "calcite", "c": "polished_andesite",
         "y": "birch_planks", "t": "polished_andesite", "r": "polished_andesite", "p": "polished_andesite",
         "g": "polished_andesite", "q": "smooth_stone", "x": "polished_andesite", "?": "birch_planks"}
COMMON = set("clytrpg")
MAXSIZE = {"s": 8, "b": 12, "w": 5, "v": 12, "e": 16}      # largest room (cells) a name is believed for
PRI = "csbwkqmoelytrpgv"
LAST = {}          # key -> details of the last build (used by the tests)


def load(key):
    return json.loads((HERE / "plans" / f"{key}.json").read_text(encoding="utf-8"))


def build(ctx):
    rep = dict(name="Jätkäsaari interiors", buildings=[])
    claimed = set()                     # world cells already built by an earlier building of this feature
    for key in KEYS:
        r = Building(ctx, load(key), claimed).run()
        rep["buildings"].append(r)
    built = [b for b in rep["buildings"] if b.get("storeys_built")]
    rep["built"] = len(built)
    rep["apartments"] = sum(b["apartments"] for b in built)
    if not built:
        rep["notes"] = ["no building wholly inside this tile grid"]
    return rep


def _ring_of(fp):
    pad = np.pad(fp, 1)
    return fp & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])


class Building:
    def __init__(self, ctx, data, claimed=None):
        self.ctx, self.d = ctx, data
        self.claimed = claimed if claimed is not None else set()
        self.P = ctx["P"]
        self.ids = {}
        self.key = data["key"]
        self.nx, self.nz = data["nx"], data["nz"]
        self.wx0, self.wz0 = data["x0"], data["z0"]                 # world corner of the local grid
        rows = data["floors"][0]["rows"]
        self.fp = np.array([[rows[z][x] != " " for z in range(self.nz)] for x in range(self.nx)])
        self.ring = _ring_of(self.fp)
        self.inner = self.fp & ~self.ring
        self.rep = dict(key=self.key, name=data["name"], address=data["address"], register_id=data["rid"])

    def bid(self, s):
        if s not in self.ids:
            self.ids[s] = self.P(s)
        return self.ids[s]

    def name(self, i):
        return self.P.states[int(i)].split(":")[-1].split("[")[0]

    # -------------------------------------------------------------- set-up
    def run(self):
        G = self.ctx["G"]
        W, D, H = G.shape
        gx0, gz0 = self.wx0 - C.GX0, self.wz0 - C.GZ0
        xs, zs = np.nonzero(self.fp)
        if gx0 + xs.min() < 0 or gz0 + zs.min() < 0 or gx0 + xs.max() >= W or gz0 + zs.max() >= D:
            self.rep["notes"] = ["outside this tile grid"]
            return self.rep
        # cells the base buildings gave to a neighbour (shared edges of register footprints) or that an
        # earlier building of this feature took stay as they are
        lab = self.ctx.get("label")
        if lab is not None:
            v = lab[xs + gx0, zs + gz0]
            if (v > 0).any():
                mine = np.bincount(v[v > 0].astype(np.int64)).argmax()
                drop = (v > 0) & (v != mine)
                self.fp[xs[drop], zs[drop]] = False
        for x, z in zip(xs, zs):
            if (x + self.wx0, z + self.wz0) in self.claimed:
                self.fp[x, z] = False
        self.ring = _ring_of(self.fp)
        self.inner = self.fp & ~self.ring
        xs, zs = np.nonzero(self.fp)
        for x, z in zip(xs, zs):
            self.claimed.add((x + self.wx0, z + self.wz0))
        # the local window of the grid (cells outside the grid are never in the footprint)
        ax0, az0 = max(gx0, 0), max(gz0, 0)
        ax1, az1 = min(gx0 + self.nx, W), min(gz0 + self.nz, D)
        self.sub = G[ax0:ax1, az0:az1]
        self.ox, self.oz = ax0 - gx0, az0 - gz0                    # local index of sub[0, 0]
        self.H = H
        dem = self.ctx.get("dem")
        if dem is not None:
            gb = int(62 + round(float(np.percentile(dem[xs + gx0, zs + gz0], 20))))
        else:
            gb = 63
        self.gb = max(gb, 63)
        # the base building's roof of every column (highest block above the ground floor)
        self.roof = np.zeros(self.fp.shape, np.int32)
        for x, z in zip(xs, zs):
            col = self.col(x, z)
            nzs = np.nonzero(col[self.gb + 1:])[0]
            self.roof[x, z] = self.gb + 1 + nzs.max() if len(nzs) else self.gb
        R = int(np.median(self.roof[self.inner]))
        n = int(self.d["storeys"])
        avail = R - self.gb
        n_eff = min(n, max(avail // 3, 0))
        # storeys share the height under the base roof (3 blocks each, the spare blocks to the lowest storeys)
        hs = [avail // n_eff] * n_eff if n_eff else []
        for i in range(avail - sum(hs)):
            hs[i] += 1
        self.slabs = [self.gb]
        for h in hs:
            self.slabs.append(self.slabs[-1] + h)
        self.slabs[-1] = R                                         # the top storey reaches the roof
        self.n = n_eff
        if n_eff == 0:
            self.rep["notes"] = ["no room for storeys under the base roof"]
            return self.rep
        self.cores = [(cx - self.wx0, cz - self.wz0) for cx, cz in self.d["cores"]]
        self.core_mask = np.zeros(self.fp.shape, bool)
        for cx, cz in self.cores:
            self.core_mask[cx:cx + 4, cz:cz + 4] = True
        self.facade_mat = self.facade_materials()
        self.stats = dict(rooms=0, apartments=set(), apt_units=0, apt_rooms={}, furniture={}, carved=0, fallback_floors=[])
        self.apt_doors = []
        self.apt_cells = {}
        self.spots = {}
        self.i0 = self.landing_index()
        for k in range(self.n):
            self.storey(k)
        self.stairs()
        self.entrances()
        self.rep.update(gb=self.gb, roof=R, storeys_register=n, storeys_built=self.n,
                        slabs=[int(s) for s in self.slabs], cores=[[c[0] + self.wx0, c[1] + self.wz0] for c in self.cores],
                        apartments=self.stats["apt_units"], apartment_labels=len(self.stats["apartments"]),
                        rooms=self.stats["rooms"], room_types=self.stats["apt_rooms"],
                        carved_walls=self.stats["carved"], furniture=self.stats["furniture"],
                        typical_floor_storeys=self.d["floors"][0]["storeys"],
                        guessed_storeys=self.stats["fallback_floors"],
                        box=[int(self.wx0 + xs.min()), int(self.wz0 + zs.min()), int(self.wx0 + xs.max() + 1),
                             int(self.wz0 + zs.max() + 1)], y=[self.gb, R],
                        spot_checks=[f"{x} {y} {z} {b}  # {what}" for what, (x, y, z, b) in self.spots.items()])
        LAST[self.key] = dict(slabs=self.slabs, apt_doors=self.apt_doors, apt_cells=self.apt_cells, entrances=self.entr, cores=self.cores,
                              x0=self.wx0, z0=self.wz0, fp=self.fp, landings=self.landings, rooms=self.room_log)
        return self.rep

    def col(self, x, z):
        return self.sub[x - self.ox, z - self.oz]

    def setb(self, x, z, y, state):
        self.sub[x - self.ox, z - self.oz, y] = self.bid(state) if isinstance(state, str) else state

    def passable(self, b):
        n = self.name(b)
        return b == AIR or n == "light" or "door" in n or "carpet" in n

    def spot(self, what, x, z, y, state):
        if what not in self.spots:
            self.spots[what] = (x + self.wx0, y, z + self.wz0, state.split("[")[0])

    def facade_materials(self):
        """Per facade cell the base building's wall block (most common non-glass, non-door block)."""
        mats = {}
        glass = self.bid("glass")
        for x, z in zip(*np.nonzero(self.ring)):
            col = self.col(x, z)[self.gb + 1:self.roof[x, z]]
            v = [int(b) for b in col if b != AIR and b != glass and "door" not in self.name(b)]
            mats[(x, z)] = max(set(v), key=v.count) if v else self.bid("light_gray_concrete")
        return mats

    def floor_of(self, k):
        fl = [f for f in self.d["floors"] if k in f["storeys"]]
        if fl:
            return fl[0]
        self.stats["fallback_floors"].append(k)
        return min(self.d["floors"], key=lambda f: min(abs(k - s) for s in f["storeys"]))

    # -------------------------------------------------------------- stair landing side
    def landing_index(self):
        """Ring position of the landing (same on every storey): the core cell whose outside neighbour is
        floor of the stair hall on the typical storey, nearest the hall's label."""
        fl = self.d["floors"][0]
        rows = fl["rows"]
        hall_pts = [(m[0] - self.wx0, m[1] - self.wz0) for m in fl["marks"] if m[2] == "c"]
        best = []
        for cx, cz in self.cores:
            sc = []
            for i, (a, b) in enumerate(RING12):
                x, z = cx + a, cz + b
                outs = [(x + dx, z + dz) for dx, dz in NB4
                        if not (0 <= x + dx - cx < 4 and 0 <= z + dz - cz < 4)]
                s = 0.0
                for ox, oz in outs:
                    if 0 <= ox < self.nx and 0 <= oz < self.nz and self.inner[ox, oz]:
                        ch = rows[oz][ox]
                        s += 2.0 if ch in ".D" else 0.5 if ch == "#" else 0
                        if hall_pts:
                            dmin = min((ox - p[0]) ** 2 + (oz - p[1]) ** 2 for p in hall_pts)
                            s += 2.0 / (1.0 + dmin)
                sc.append(s)
            best.append(int(np.argmax(sc)))
        return best

    # -------------------------------------------------------------- one storey
    def storey(self, k):
        fl = self.floor_of(k)
        rows = fl["rows"]
        s, top = self.slabs[k], self.slabs[k + 1]
        nx, nz = self.nx, self.nz
        self.kitchen_in = set()
        st = np.full((nx, nz), " ")
        for z in range(nz):
            r = rows[z]
            for x in range(nx):
                st[x, z] = r[x]
        st[~self.fp] = " "
        st[self.core_mask] = "C"
        # columns where this storey fits under the base roof
        live = self.inner & (self.roof >= top) if k < self.n - 1 else self.inner & (self.roof > s + 2)
        wall = (st == "#") & live
        door = (st == "D") & live
        free = np.isin(st, [".", "x"]) & live
        # landing cells and the floor in front of them
        self.landings = getattr(self, "landings", {})
        front = []
        self.front_groups = []
        for ci, (cx, cz) in enumerate(self.cores):
            a, b = RING12[self.i0[ci]]
            lx, lz = cx + a, cz + b
            self.landings[(ci, k)] = (lx, lz, s)
            grp = []
            for dx, dz in NB4:
                ox, oz = lx + dx, lz + dz
                if 0 <= ox - cx < 4 and 0 <= oz - cz < 4:
                    continue
                if 0 <= ox < nx and 0 <= oz < nz and live[ox, oz]:
                    grp.append((ox, oz))
            front += grp
            self.front_groups.append(grp)
        for ox, oz in front:                     # the cell in front of a landing is floor
            wall[ox, oz] = False
            door[ox, oz] = False
            free[ox, oz] = True
        # ground storey: the base building's entrance doors lead in
        if k == 0:
            for x, z in zip(*np.nonzero(self.ring)):
                if "door" in self.name(self.col(x, z)[s + 1]):
                    for dx, dz in NB4:
                        ox, oz = x + dx, z + dz
                        if 0 <= ox < nx and 0 <= oz < nz and live[ox, oz] and not self.core_mask[ox, oz]:
                            wall[ox, oz] = False
                            free[ox, oz] = True
        # rooms
        rooms, nr = self.label(free)
        marks = {}
        for m in fl["marks"]:
            x, z = m[0] - self.wx0, m[1] - self.wz0
            r = self.room_near(rooms, x, z)
            if r:
                marks.setdefault(r, []).append(m[2])
        apts = {}
        for a in fl["apts"]:
            x, z = a[0] - self.wx0, a[1] - self.wz0
            r = self.room_near(rooms, x, z)
            if r:
                apts.setdefault(r, []).append((a[2], a[3]))
        # halls: the rooms in front of the landings (+ rooms marked as stair hall / corridor)
        hall = set(int(rooms[f]) for f in front if rooms[f])
        hall |= set(r for r, cs in marks.items() if "c" in cs and "o" not in cs and "m" not in cs)
        hall = self.expand_hall(rooms, nr, hall, door, st, apts)
        # join everything to the halls (opens the fewest wall cells)
        door0 = door.copy()
        door, free = self.connect(k, rooms, nr, hall, wall, door, free, front)
        rooms, nr = self.label(free)
        hall = set(int(rooms[f]) for f in front if rooms[f])
        marks2, apts2 = {}, {}
        for m in fl["marks"]:
            r = self.room_near(rooms, m[0] - self.wx0, m[1] - self.wz0)
            if r:
                marks2.setdefault(r, []).append(m[2])
        for a in fl["apts"]:
            r = self.room_near(rooms, a[0] - self.wx0, a[1] - self.wz0)
            if r:
                apts2.setdefault(r, []).append((a[2], a[3]))
        hall |= set(r for r, cs in marks2.items() if "c" in cs and "o" not in cs and "m" not in cs)
        hall = self.expand_hall(rooms, nr, hall, door, st, apts2)
        types, apt_of, ent_doors = self.classify(k, rooms, nr, hall, marks2, apts2, door, st, door0)
        self.blocks(k, st, rooms, types, wall, door, free, live, ent_doors)
        self.furnish(k, rooms, nr, types, door, front)
        self.lights(k, rooms, nr, types)
        self.windows(k, rooms, types)

    def expand_hall(self, rooms, nr, hall, door, st, apts):
        """Corridors: rooms joined to the hall by a doorway that have no apartment label, no window and
        doorways to 3 or more rooms."""
        nx, nz = self.nx, self.nz
        adj = {r: set() for r in range(1, nr + 1)}
        for x, z in zip(*np.nonzero(door)):
            rs = set(int(rooms[x + dx, z + dz]) for dx, dz in NB4
                     if 0 <= x + dx < nx and 0 <= z + dz < nz and rooms[x + dx, z + dz])
            for r in rs:
                adj[r] |= rs - {r}
        win = set()
        for x, z in zip(*np.nonzero(rooms)):
            for dx, dz in NB4:
                a, b = x + dx, z + dz
                if 0 <= a < nx and 0 <= b < nz and st[a, b] == "W":
                    win.add(int(rooms[x, z]))
        hall = set(hall)
        grew = True
        while grew:
            grew = False
            for r in range(1, nr + 1):
                if r in hall or r in apts or r in win or len(adj[r]) < 3 or not (adj[r] & hall):
                    continue
                hall.add(r)
                grew = True
        return hall

    def label(self, free):
        lab = np.zeros(free.shape, np.int32)
        n = 0
        for x, z in zip(*np.nonzero(free)):
            if lab[x, z]:
                continue
            n += 1
            lab[x, z] = n
            q = deque([(x, z)])
            while q:
                a, b = q.popleft()
                for dx, dz in NB4:
                    c, d = a + dx, b + dz
                    if 0 <= c < free.shape[0] and 0 <= d < free.shape[1] and free[c, d] and not lab[c, d]:
                        lab[c, d] = n
                        q.append((c, d))
        return lab, n

    def room_near(self, rooms, x, z):
        for r in range(3):
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    a, b = x + dx, z + dz
                    if 0 <= a < self.nx and 0 <= b < self.nz and rooms[a, b]:
                        return int(rooms[a, b])
        return 0

    # -------------------------------------------------------------- reachability
    def connect(self, k, rooms, nr, hall, wall, door, free, front):
        """Every room of 2+ cells gets a path to a hall through doors; where there is none the cheapest
        line of wall cells (next to the room) is opened as a doorway. With no hall at all, the cells in
        front of the landings are the hall."""
        nx, nz = self.nx, self.nz
        live = wall | door | free
        sizes = np.bincount(rooms.ravel(), minlength=nr + 1)
        hall_set = set(hall) | {0}

        def reached_set(src=None):
            seen = np.zeros((nx, nz), bool)
            q = deque()
            for f in (front if src is None else src):
                if free[f] or door[f]:
                    seen[f] = True
                    q.append(f)
            while q:
                a, b = q.popleft()
                for dx, dz in NB4:
                    c, d = a + dx, b + dz
                    if 0 <= c < nx and 0 <= d < nz and not seen[c, d] and (free[c, d] or door[c, d]):
                        seen[c, d] = True
                        q.append((c, d))
            return seen

        # inside cells next to a facade cell that has the street on its other side
        street = np.zeros((nx, nz), bool)
        if k == 0:
            for x, z in zip(*np.nonzero(self.ring)):
                if any(not (0 <= x + dx < nx and 0 <= z + dz < nz) or not self.fp[x + dx, z + dz] for dx, dz in NB4):
                    for dx, dz in NB4:
                        a, b = x + dx, z + dz
                        if 0 <= a < nx and 0 <= b < nz and live[a, b] and not self.core_mask[a, b]:
                            street[a, b] = True
        for _ in range(80):
            seen = reached_set()
            todo = [r for r in range(1, nr + 1) if sizes[r] >= 2 and not seen[rooms == r].any()]
            if todo:
                target = np.isin(rooms, todo)
            elif k == 0:
                # the ground-floor hall of every stair core needs a street door
                need = None
                for g in self.front_groups:
                    sg = reached_set(g)
                    if g and not (sg & street).any():
                        need = sg
                        break
                if need is None:
                    break
                seen = need
                target = street & (free | door | wall)
            else:
                break
            # Dijkstra from the reached cells through wall/door/free cells; cost = wall cells opened
            dist = np.full((nx, nz), 1 << 30)
            prev = {}
            h = []
            for x, z in zip(*np.nonzero(seen)):
                dist[x, z] = 0
                heapq.heappush(h, (0, x, z))
            hit = None
            while h:
                dd, a, b = heapq.heappop(h)
                if dd > dist[a, b]:
                    continue
                if target[a, b]:
                    hit = (a, b)
                    break
                for dx, dz in NB4:
                    c, e = a + dx, b + dz
                    if not (0 <= c < nx and 0 <= e < nz) or not live[c, e] or self.core_mask[c, e]:
                        continue
                    w = 10 if wall[c, e] else 1 if (door[c, e] or rooms[c, e] in hall_set) else 6
                    if dd + w < dist[c, e]:
                        dist[c, e] = dd + w
                        prev[(c, e)] = (a, b)
                        heapq.heappush(h, (dd + w, c, e))
            if hit is None:
                break
            p = hit
            while p in prev:
                if wall[p]:
                    wall[p] = False
                    door[p] = True
                    self.stats["carved"] += 1
                p = prev[p]
        if k == 0:
            self.entry_cells = list(zip(*np.nonzero(reached_set() & street)))
        return door, free

    # -------------------------------------------------------------- room types
    def door_graph(self, rooms, nr, door):
        nx, nz = self.nx, self.nz
        adj = {r: set() for r in range(1, nr + 1)}
        door_rooms = {}
        for x, z in zip(*np.nonzero(door)):
            rs = set()
            for dx, dz in NB4:
                a, b = x + dx, z + dz
                if 0 <= a < nx and 0 <= b < nz and rooms[a, b]:
                    rs.add(int(rooms[a, b]))
            door_rooms[(x, z)] = rs
            for r in rs:
                adj[r] |= rs - {r}
        # doorway chains (a 2-cell doorway): join door cells next to each other
        for (x, z), rs in list(door_rooms.items()):
            for dx, dz in NB4:
                o = (x + dx, z + dz)
                if o in door_rooms:
                    for r in rs:
                        adj[r] |= door_rooms[o] - {r}
        return adj, door_rooms

    def classify(self, k, rooms, nr, hall, marks, apts, door, st, door0):
        """Apartments: rooms joined by the plan's doorways; parts joined by opened walls only when they do
        not carry different apartment labels."""
        nx, nz = self.nx, self.nz
        sizes = np.bincount(rooms.ravel(), minlength=nr + 1)
        adj0, _ = self.door_graph(rooms, nr, door0)
        adjall, door_rooms = self.door_graph(rooms, nr, door)
        comp0 = {}
        for r in range(1, nr + 1):
            if r in hall or r in comp0:
                continue
            comp0[r] = r
            q = [r]
            while q:
                a = q.pop()
                for b in adj0[a]:
                    if b not in hall and b not in comp0:
                        comp0[b] = r
                        q.append(b)
        lab0 = {}
        for r, c in comp0.items():
            lab0.setdefault(c, set()).update(a[0] for a in apts.get(r, []))
        adj = {r: set(adj0[r]) for r in adj0}
        for r in range(1, nr + 1):
            for b in adjall[r] - adj0[r]:
                if r in hall or b in hall:
                    continue
                la, lb = lab0.get(comp0[r], set()), lab0.get(comp0[b], set())
                if la and lb and not (la & lb):
                    continue
                adj[r].add(b)
                adj[b].add(r)
        windows = np.zeros(nr + 1, int)
        for x, z in zip(*np.nonzero(rooms)):
            for dx, dz in NB4:
                a, b = x + dx, z + dz
                if 0 <= a < nx and 0 <= b < nz and st[a, b] == "W":
                    windows[rooms[x, z]] += 1
        types = {}
        for r in range(1, nr + 1):
            cs = marks.get(r, [])
            if r in hall:
                types[r] = "c"
            elif cs:
                # a wet room's name in a big room means the plan's small room merged into it on the grid
                cs = [c for c in cs if MAXSIZE.get(c, 999) >= sizes[r]]
                if not cs:
                    continue
                c = sorted(cs, key=lambda c: PRI.index(c) if c in PRI else 99)[0]
                if "o" in cs and c in "kc":
                    c = "o"
                types[r] = c
        # apartments: components of non-hall, non-common rooms
        apt_of = {}
        comp = 0
        groups = []
        for r in range(1, nr + 1):
            if r in hall or r in apt_of or sizes[r] < 1:
                continue
            comp += 1
            q = [r]
            apt_of[r] = comp
            g = [r]
            while q:
                a = q.pop()
                for b in adj[a]:
                    if b not in hall and b not in apt_of:
                        apt_of[b] = comp
                        g.append(b)
                        q.append(b)
            groups.append(g)
        ent_doors = []
        self.room_log = getattr(self, "room_log", {})
        for g in groups:
            labels = [a for r in g for a in apts.get(r, [])]
            gmarks = [types.get(r) for r in g if types.get(r)]
            area = sum(int(sizes[r]) for r in g)
            common = not labels and (any(t in COMMON for t in gmarks) or area < 6)
            if common:
                for r in g:
                    if r not in types:
                        types[r] = "v"
                continue
            if area < 8:
                for r in g:
                    types.setdefault(r, "v")
                continue
            ids = sorted(set(a[0] for a in labels)) or [f"{self.key}-{k}-{min(g)}"]
            ty = next((a[1] for a in labels if a[1]), "")
            for i in ids:
                self.stats["apartments"].add(i)
            self.type_rooms(g, types, sizes, windows, ty, adj, hall)
            for r in g:
                self.stats["apt_rooms"][types[r]] = self.stats["apt_rooms"].get(types[r], 0) + 1
            # its entrance doors: door cells between the apartment and a hall
            for (x, z), rs in door_rooms.items():
                if rs & set(g) and rs & hall:
                    ent_doors.append((x, z))
                    self.apt_doors.append((x + self.wx0, self.slabs[k] + 1, z + self.wz0, ids[0]))
            self.room_log[(k, ids[0])] = [types[r] for r in g]
            cells = [(int(x) + self.wx0, self.slabs[k] + 1, int(z) + self.wz0)
                     for r in g for x, z in zip(*np.nonzero(rooms == r))]
            self.apt_cells.setdefault(f"{ids[0]}@{k}", []).extend(cells)
            self.stats["apt_units"] += 1
        for r in range(1, nr + 1):
            types.setdefault(r, "v" if sizes[r] < 6 else "?")
        self.stats["rooms"] += nr
        return types, apt_of, ent_doors

    def type_rooms(self, g, types, sizes, windows, ty, adj, hall):
        """Room types of one apartment: plan names first, then by windows and size."""
        ty = ty.lower()
        sauna = "+s" in ty
        un = [r for r in g if r not in types]
        win = sorted([r for r in un if windows[r] > 0 and sizes[r] >= 5], key=lambda r: -sizes[r])
        dark = sorted([r for r in un if r not in win], key=lambda r: sizes[r])
        have = set(types[r] for r in g if r in types)
        for r in win:
            if "o" not in have:
                types[r] = "o"
                have.add("o")
            else:
                types[r] = "m"
                have.add("m")
        entry = [r for r in g if adj[r] & hall]
        for r in dark:
            if "b" not in have and 3 <= sizes[r] <= 10:
                types[r] = "b"
                have.add("b")
            elif sauna and "s" not in have and 2 <= sizes[r] <= 5 and "b" in have:
                types[r] = "s"
                have.add("s")
            elif r in entry or sizes[r] > 6:
                types[r] = "e"
            elif "w" not in have and sizes[r] >= 2 and "b" in have:
                types[r] = "w"
                have.add("w")
            else:
                types[r] = "v"
        if "o" not in have and g:
            big = max(g, key=lambda r: sizes[r])
            types[big] = "o"
        if "k" not in have:
            o = [r for r in g if types[r] == "o"]
            if o:
                self.kitchen_in = getattr(self, "kitchen_in", set())
                self.kitchen_in.add(o[0])

    # -------------------------------------------------------------- blocks of one storey
    def blocks(self, k, st, rooms, types, wall, door, free, live, ent_doors):
        s, top = self.slabs[k], self.slabs[k + 1]
        wallb = self.bid(INWALL)
        ent = set(ent_doors)
        for x, z in zip(*np.nonzero(live)):
            col = self.col(x, z)
            t = min(top, int(self.roof[x, z]))
            r = rooms[x, z]
            typ = types.get(int(r), "c") if r else None
            if r:
                col[s] = self.bid(FLOOR.get(typ, "birch_planks"))
            elif door[x, z]:
                # doorway floor: that of a room next to it
                nb = [types.get(int(rooms[x + dx, z + dz])) for dx, dz in NB4
                      if 0 <= x + dx < self.nx and 0 <= z + dz < self.nz and rooms[x + dx, z + dz]]
                col[s] = self.bid(FLOOR.get(nb[0] if nb else "c", "birch_planks"))
            else:
                col[s] = self.bid("polished_andesite")
            col[s + 1:t] = AIR
            if wall[x, z]:
                col[s + 1:t] = wallb
            elif door[x, z]:
                col[s + 3:t] = wallb
                if (x, z) in ent:
                    f = self.door_facing(x, z, rooms, types)
                    col[s + 1] = self.bid(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
                    col[s + 2] = self.bid(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")

    def door_facing(self, x, z, rooms, types):
        for dx, dz in NB4:
            a, b = x + dx, z + dz
            if 0 <= a < self.nx and 0 <= b < self.nz and rooms[a, b] and types.get(int(rooms[a, b])) == "c":
                return FACING[(dx, dz)]
        return "north"

    def windows(self, k, rooms, types):
        """The facade of this storey: the base wall block, glass where the plan has a window."""
        s, top = self.slabs[k], self.slabs[k + 1]
        rows = self.floor_of(k)["rows"]
        glass = self.bid("glass")
        bars = self.bid("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
        ringc = [(x, z) for x, z in zip(*np.nonzero(self.ring))]
        nw = sum(rows[z][x] == "W" for x, z in ringc)
        sparse = nw < 0.15 * max(len(ringc), 1)      # the plan's windows were not found: a regular rhythm
        for x, z in ringc:
            t = min(top, int(self.roof[x, z]))
            if t - s < 3:
                continue
            col = self.col(x, z)
            mat = self.facade_mat[(x, z)]
            ch = rows[z][x]
            if sparse and ch != "W":
                ch = "W" if (x + self.wx0 + z + self.wz0) % 3 else "R"
            bal = any(0 <= x + dx < self.nx and 0 <= z + dz < self.nz and rooms[x + dx, z + dz] and
                      types.get(int(rooms[x + dx, z + dz])) == "q" for dx, dz in NB4)
            for y in range(s, t):
                if "door" in self.name(col[y]):
                    continue
                if y == s:
                    col[y] = mat
                elif bal and y == s + 1:
                    col[y] = bars
                    self.spot("glazed balcony railing", x, z, y, "iron_bars")
                elif ch == "W" or bal:
                    col[y] = glass if (y <= s + 2 or bal) else mat
                else:
                    col[y] = mat

    # -------------------------------------------------------------- furniture
    def furnish(self, k, rooms, nr, types, door, front):
        s = self.slabs[k]
        y = s + 1
        nx, nz = self.nx, self.nz
        blocked = np.zeros((nx, nz), bool)
        near_door = np.zeros((nx, nz), bool)
        keep = list(getattr(self, "entry_cells", [])) if k == 0 else []
        for x, z in list(zip(*np.nonzero(door))) + list(front) + keep:
            for dx, dz in ((0, 0),) + NB4:
                a, b = x + dx, z + dz
                if 0 <= a < nx and 0 <= b < nz:
                    near_door[a, b] = True
        solid = ~(rooms > 0) & ~door              # walls, facade, core, outside

        def against(x, z):
            for dx, dz in NB4:
                a, b = x + dx, z + dz
                if not (0 <= a < nx and 0 <= b < nz) or solid[a, b]:
                    return (dx, dz)
            return None

        def ok(cells, r):
            for c in cells:
                if not (0 <= c[0] < nx and 0 <= c[1] < nz) or rooms[c] != r or blocked[c] or near_door[c]:
                    return False
            # the room stays in one piece and every doorway keeps a free cell next to it
            rest = (rooms == r) & ~blocked
            for c in cells:
                rest[c] = False
            pts = list(zip(*np.nonzero(rest)))
            if not pts:
                return False
            seen = {pts[0]}
            q = deque([pts[0]])
            while q:
                a, b = q.popleft()
                for dx, dz in NB4:
                    c = (a + dx, b + dz)
                    if 0 <= c[0] < nx and 0 <= c[1] < nz and rest[c] and c not in seen:
                        seen.add(c)
                        q.append(c)
            return len(seen) == len(pts)

        def put(cells, states, r, what=None):
            for c, stt in zip(cells, states):
                blocked[c] = True
                self.setb(c[0], c[1], y, stt)
                f = stt.split("[")[0]
                self.stats["furniture"][f] = self.stats["furniture"].get(f, 0) + 1
            if what:
                self.spot(what, cells[0][0], cells[0][1], y, states[0])

        def wall_cells(r):
            out = []
            for x, z in zip(*np.nonzero(rooms == r)):
                d = against(x, z)
                if d and not near_door[x, z]:
                    out.append(((x, z), d))
            out.sort(key=lambda c: (self.wx0 + c[0][0]) * 7 + (self.wz0 + c[0][1]) * 13 % 97)
            return out

        kitchen_in = getattr(self, "kitchen_in", set())
        for r in range(1, nr + 1):
            t = types.get(r)
            cells = wall_cells(r)
            n = int((rooms == r).sum())
            if t == "m":
                for (x, z), (dx, dz) in cells:
                    foot = (x - dx, z - dz)
                    if ok([(x, z), foot], r):
                        f = FACING[(dx, dz)]
                        put([(x, z), foot], [f"white_bed[facing={f},occupied=false,part=head]",
                                             f"white_bed[facing={f},occupied=false,part=foot]"], r, "bed")
                        break
                for c, d in cells:
                    if ok([c], r):
                        put([c], ["barrel[facing=up,open=false]"], r, "wardrobe (barrel)")
                        break
            if t == "k" or r in kitchen_in:
                m = 0
                for c, d in cells:
                    if m >= (5 if t == "k" else 4):
                        break
                    if ok([c], r):
                        stt = "iron_block" if m == 0 else "smooth_quartz"
                        put([c], [stt], r, "fridge" if m == 0 else "kitchen counter")
                        m += 1
            if t == "o":
                placed = 0
                for (x, z), (dx, dz) in cells:
                    if placed >= 2:
                        break
                    if ok([(x, z)], r):
                        f = FACING[(-dx, -dz)]
                        put([(x, z)], [f"spruce_stairs[facing={FACING[(dx, dz)]},half=bottom,shape=straight,"
                                       f"waterlogged=false]"], r, "sofa (spruce stairs)")
                        placed += 1
                inner_cells = [c for c in zip(*np.nonzero((rooms == r) & ~blocked)) if not against(*c)]
                for c in inner_cells[:6]:
                    self.setb(c[0], c[1], y, "red_carpet")
                    self.spot("living-room rug", c[0], c[1], y, "red_carpet")
            if t in ("b", "w"):
                for c, d in cells:
                    if ok([c], r):
                        put([c], ["cauldron"], r, "bathroom sink (cauldron)" if t == "b" else "wc (cauldron)")
                        break
            if t == "s":
                m = 0
                for c, d in cells:
                    if ok([c], r):
                        stt = "blackstone" if m == 0 else "spruce_slab[type=bottom,waterlogged=false]"
                        put([c], [stt], r, "sauna stove (blackstone)" if m == 0 else "sauna bench")
                        m += 1
                    if m >= max(2, n // 2):
                        break
            if t in ("v", "p"):
                m = 0
                for c, d in cells:
                    if m >= (2 if t == "v" else 3) or n < 3:
                        break
                    if ok([c], r):
                        put([c], ["barrel[facing=up,open=false]" if t == "v" else
                                  "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"], r,
                            "storage (barrel)" if t == "v" else "bike rack")
                        m += 1
            if t == "l":
                for c, d in cells[:2]:
                    if ok([c], r):
                        put([c], ["cauldron"], r, "laundry tub (cauldron)")
            if t == "y":
                m = 0
                for (x, z), (dx, dz) in cells:
                    if m >= 3:
                        break
                    if ok([(x, z)], r):
                        put([(x, z)], [f"spruce_stairs[facing={FACING[(dx, dz)]},half=bottom,shape=straight,"
                                       f"waterlogged=false]"], r, "club-room chair")
                        m += 1

    def lights(self, k, rooms, nr, types):
        top = self.slabs[k + 1]
        for r in range(1, nr + 1):
            pts = list(zip(*np.nonzero(rooms == r)))
            if not pts:
                continue
            cx = np.mean([p[0] for p in pts])
            cz = np.mean([p[1] for p in pts])
            c = min(pts, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cz) ** 2)
            extra = [p for p in pts if (p[0] + self.wx0) % 5 == 2 and (p[1] + self.wz0) % 5 == 2] if len(pts) > 20 else []
            for x, z in [c] + extra:
                t = min(top, int(self.roof[x, z]))
                col = self.col(x, z)
                if col[t - 1] == AIR and t - 1 >= self.slabs[k] + 2:
                    col[t - 1] = self.bid("light[level=15,waterlogged=false]")

    # -------------------------------------------------------------- stairs and lifts
    def stairs(self):
        """A stair winding round a 2 x 2 lift shaft in each core: from every landing h steps up (h = the
        storey height), then flat to the next landing, which lies at the same ring position one storey up."""
        core = self.bid("polished_andesite")
        shaft = self.bid("iron_block")
        self.core_rep = []
        for ci, (cx, cz) in enumerate(self.cores):
            top = min(int(self.roof[cx + a, cz + b]) for a in range(4) for b in range(4))
            for a in (1, 2):
                for b in (1, 2):
                    self.col(cx + a, cz + b)[self.gb + 1:top] = shaft
            i0 = self.i0[ci]
            order = [RING12[(i0 + j) % 12] for j in range(12)]
            blocks = {}                                  # ring position -> list of (y, state)
            for k in range(self.n):
                s = self.slabs[k]
                if k == self.n - 1:
                    # top storey: its landing ring, open above the last flight
                    hp = s - self.slabs[k - 1] if k else 0
                    for j in range(12):
                        if not (1 <= j <= hp):
                            blocks.setdefault(j, []).append((s, None))
                    break
                h = self.slabs[k + 1] - s
                for j in range(12):
                    if 1 <= j <= h:
                        a, b = order[j]
                        na, nb = order[(j + 1) % 12]
                        f = FACING[(na - a, nb - b)]
                        blocks.setdefault(j, []).append(
                            (s + j, f"stone_brick_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"))
                    else:
                        blocks.setdefault(j, []).append((s if j == 0 else s + h, None))
            for j, lst in blocks.items():
                a, b = order[j]
                x, z = cx + a, cz + b
                col = self.col(x, z)
                t = min(top, int(self.roof[x, z]))
                col[self.gb + 1:t] = AIR
                lst = sorted(lst, key=lambda t: t[0])
                col[self.gb:lst[0][0] + 1] = core
                for y, stt in lst:
                    if y < t:
                        col[y] = core if stt is None else self.bid(stt)
                if j == 2:
                    y, stt = lst[0]
                    self.spot("stair step", x, z, y, stt or "polished_andesite")
            # lights over the landings
            for k in range(self.n):
                a, b = order[6]
                t = min(self.slabs[k + 1], top)
                if self.col(cx + a, cz + b)[t - 1] == AIR and t - 1 >= self.slabs[k] + 2:
                    self.col(cx + a, cz + b)[t - 1] = self.bid("light[level=15,waterlogged=false]")
            self.spot("lift shaft", cx + 1, cz + 1, self.gb + 1, "iron_block")
            self.core_rep.append([cx + self.wx0, cz + self.wz0])

    # -------------------------------------------------------------- street entrances
    def entrances(self):
        """An entrance door in the facade next to each ground-floor stair hall (the facade cell nearest the
        core whose inside neighbour is floor reachable from the landing)."""
        s = self.slabs[0]
        self.entr = []
        top = self.slabs[1]
        for ci, (cx, cz) in enumerate(self.cores):
            lx, lz, _ = self.landings[(ci, 0)]
            # walk the ground storey from the landing through free floor and doorways
            seen = {(lx, lz)}
            q = deque([(lx, lz)])
            reach = []
            while q:
                a, b = q.popleft()
                for dx, dz in NB4:
                    c = (a + dx, b + dz)
                    if not (0 <= c[0] < self.nx and 0 <= c[1] < self.nz) or c in seen:
                        continue
                    if self.ring[c]:
                        reach.append((len(seen), c, (a, b), (dx, dz)))
                        continue
                    if self.core_mask[c] or not self.inner[c]:
                        continue
                    col = self.col(*c)
                    if self.passable(col[s + 1]) and self.passable(col[s + 2]):
                        seen.add(c)
                        q.append(c)
            if not reach:
                continue
            # the facade cell nearest the core, outside it the street (no building)
            reach.sort(key=lambda r: (r[1][0] - cx - 1.5) ** 2 + (r[1][1] - cz - 1.5) ** 2)
            for _, (x, z), inside, (dx, dz) in reach:
                outs = [(ex, ez) for ex, ez in [(dx, dz)] + list(NB4)
                        if not (0 <= x + ex < self.nx and 0 <= z + ez < self.nz) or not self.fp[x + ex, z + ez]]
                if not outs:
                    continue
                dx, dz = outs[0]
                col = self.col(x, z)
                if "door" in self.name(col[s + 1]):
                    self.entr.append((x + self.wx0, s + 1, z + self.wz0))
                    break
                f = FACING[(-dx, -dz)]
                col[s] = self.facade_mat[(x, z)]
                col[s + 1] = self.bid(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
                col[s + 2] = self.bid(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")
                self.entr.append((x + self.wx0, s + 1, z + self.wz0))
                self.spot("street entrance door", x, z, s + 1, "oak_door")
                break
