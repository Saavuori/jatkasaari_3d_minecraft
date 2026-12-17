"""Jätkäsaari interiors: real floor-by-floor interiors for blocks of flats whose sales brochures publish
floor plans of every storey (or of a typical storey).

The plans were traced by tools/vector_plans.py (dev tool, PyMuPDF) into plans/<key>.json: the plan's wall
paths as vectors, snapped to a 1 m grid in the building's own axes, rooms as closed regions, flats from the
plan's flat fills and labels, then turned into the world as whole cells. Per plan page (one or more storeys):
    rows    structure per world cell of the register footprint: ' ' outside, 'R' facade, '#' inner wall,
            'D' doorway, 'C' stair core, '.' room floor
    rid     room id per cell (0 = no room)
    rooms   room id -> [type, flat (index, -1 common, -9 none), cells]; types: o living, k kitchen,
            m bedroom, e hall, b bathroom, w wc, s sauna, v storage, c stair hall / corridor, l laundry,
            t technical, r commercial, p bikes, y club room, q glazed balcony, x left empty
    flats   [{ids (the brochure's flat numbers), rooms, entrance [x, z], kitchen_in_living}]
    doors   [x, z, room a, room b]: every flat has exactly one doorway to the stair hall / corridor, other
            doorways join rooms of one flat or common rooms; none joins two flats
    cores   4 x 4 stair cores (a stair winding round a 2 x 2 lift), landing = ring index of the landing
Sources, scale fits and what is guessed: research.md.

The feature keeps each building's exterior from build_buildings (facade material, roof, parapet) and
rebuilds the inside: storey slabs (3 blocks, the spare height to the lowest storeys), facade windows of the
rooms, inner walls, doors, floors by room type, furniture against the walls, ceiling lights, the stairs and
lifts and an entrance door from the street. No wall is ever opened: the plan's doorways are the only ways
between rooms.

Entry: build(ctx) (landmark phase, after the base buildings). A building is only built when the tile grid
holds its whole footprint; everything is computed from world coordinates, so every tile gives the same
blocks. Writes only inside the register footprints.
"""
import json
from collections import deque
from pathlib import Path

import numpy as np

import config as C

HERE = Path(__file__).resolve().parent
KEYS = ["l39_b"]
AIR = 0
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
FACING = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}
RING12 = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1)]

INWALL = "white_concrete"
FLOOR = {"o": "birch_planks", "m": "birch_planks", "k": "birch_planks", "e": "birch_planks", "v": "birch_planks",
         "b": "calcite", "w": "calcite", "s": "spruce_planks", "l": "calcite", "c": "polished_andesite",
         "y": "birch_planks", "t": "polished_andesite", "r": "polished_andesite", "p": "polished_andesite",
         "g": "polished_andesite", "q": "smooth_stone", "x": "polished_andesite"}
HABIT = set("omkyr")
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
        self.stats = dict(rooms=0, flats=0, labels=set(), room_types={}, furniture={}, fallback_floors=[],
                          doors=0, entrances=0)
        self.apt_cells = {}
        self.door_log = []
        self.room_log = []
        self.grids = {}
        self.spots = {}
        self.landings = {}
        self.i0 = list(self.d["landing"])
        for k in range(self.n):
            self.storey(k)
        self.stairs()
        self.entrances()
        self.rep.update(gb=self.gb, roof=R, storeys_register=n, storeys_built=self.n,
                        slabs=[int(s) for s in self.slabs], cores=[[c[0] + self.wx0, c[1] + self.wz0] for c in self.cores],
                        apartments=self.stats["flats"], apartment_labels=len(self.stats["labels"]),
                        rooms=self.stats["rooms"], room_types=self.stats["room_types"], doors=self.stats["doors"],
                        flat_entrances=self.stats["entrances"], opened_walls=0, furniture=self.stats["furniture"],
                        guessed_storeys=self.stats["fallback_floors"],
                        box=[int(self.wx0 + xs.min()), int(self.wz0 + zs.min()), int(self.wx0 + xs.max() + 1),
                             int(self.wz0 + zs.max() + 1)], y=[self.gb, R],
                        spot_checks=[f"{x} {y} {z} {b}  # {what}" for what, (x, y, z, b) in self.spots.items()])
        LAST[self.key] = dict(slabs=self.slabs, apt_cells=self.apt_cells, entrances=self.entr, cores=self.cores,
                              x0=self.wx0, z0=self.wz0, fp=self.fp, landings=self.landings, rooms=self.room_log,
                              doors=self.door_log, grids=self.grids)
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

    # -------------------------------------------------------------- one storey
    def storey(self, k):
        fl = self.floor_of(k)
        rows, rid = fl["rows"], fl["rid"]
        s, top = self.slabs[k], self.slabs[k + 1]
        nx, nz = self.nx, self.nz
        st = np.array([[rows[z][x] for z in range(nz)] for x in range(nx)])
        R = np.array([[rid[z][x] for z in range(nz)] for x in range(nx)], np.int32)
        st[~self.fp] = " "
        R[~self.fp] = 0
        st[self.core_mask] = "C"
        R[self.core_mask] = 0
        # columns where this storey fits under the base roof
        live = self.inner & ~self.core_mask & ((self.roof >= top) if k < self.n - 1 else (self.roof > s + 2))
        R[~live] = 0
        info = {int(r): v for r, v in fl["rooms"].items()}
        types = {r: v[0] for r, v in info.items()}
        flat_of = {r: v[1] for r, v in info.items()}
        # the landing of each core and the floor in front of it
        front = []
        for ci, (cx, cz) in enumerate(self.cores):
            a, b = RING12[self.i0[ci]]
            lx, lz = cx + a, cz + b
            self.landings[(ci, k)] = (lx, lz, s)
            for dx, dz in NB4:
                ox, oz = lx + dx, lz + dz
                if not (0 <= ox - cx < 4 and 0 <= oz - cz < 4) and 0 <= ox < nx and 0 <= oz < nz and live[ox, oz]:
                    front.append((ox, oz))
        doors = {}
        for x, z, a, b in fl["doors"]:
            if live[x, z] and st[x, z] == "D":
                doors[(x, z)] = (a, b)
        # blocks
        wallb = self.bid(INWALL)
        for x, z in zip(*np.nonzero(live)):
            col = self.col(x, z)
            t = min(top, int(self.roof[x, z]))
            r = int(R[x, z])
            col[s + 1:t] = AIR
            if r:
                col[s] = self.bid(FLOOR.get(types.get(r, "c"), "birch_planks"))
            elif (x, z) in doors:
                a, b = doors[(x, z)]
                col[s] = self.bid(FLOOR.get(types.get(a, "c"), "birch_planks"))
                f = self.door_facing(x, z, R, a, b)
                col[s + 1] = self.bid(f"oak_door[facing={f},half=lower,hinge=left,open=false,powered=false]")
                col[s + 2] = self.bid(f"oak_door[facing={f},half=upper,hinge=left,open=false,powered=false]")
                col[s + 3:t] = wallb
                fa, fb = flat_of.get(a, -9), flat_of.get(b, -9)
                self.door_log.append((k, x + self.wx0, z + self.wz0, fa, fb))
                self.stats["doors"] += 1
                if (fa >= 0) != (fb >= 0):
                    self.spot("flat entrance door", x, z, s + 1, "oak_door")
                    self.stats["entrances"] += 1
                else:
                    self.spot("door inside a flat", x, z, s + 1, "oak_door")
            else:
                col[s] = self.bid("polished_andesite")
                col[s + 1:t] = wallb
                if st[x, z] == "#":
                    self.spot("inner wall", x, z, s + 1, INWALL)
        # rooms and flats of this storey
        for r, (t_, f_, _n) in info.items():
            cells = list(zip(*np.nonzero(R == r)))
            if not cells:
                continue
            self.stats["rooms"] += 1
            self.stats["room_types"][t_] = self.stats["room_types"].get(t_, 0) + 1
            self.room_log.append((k, r, t_, f_, len(cells)))
        for f in fl["flats"]:
            pos = fl["storeys"].index(k) if k in fl["storeys"] else 0
            ids = f["ids"]
            name = ids[pos] if len(ids) == len(fl["storeys"]) else ids[0]
            self.stats["flats"] += 1
            self.stats["labels"].add(f"{name}@{k}" if len(ids) != len(fl["storeys"]) else name)
            for r in f["rooms"]:
                cells = [(int(x) + self.wx0, s + 1, int(z) + self.wz0) for x, z in zip(*np.nonzero(R == r))]
                if cells:
                    self.apt_cells[f"{name}@{k}/{r}"] = cells
        self.grids[k] = dict(R=R.copy(), types=types, flat_of=flat_of, doors=dict(doors),
                             flats=[(f["ids"], f["rooms"], f["entrance"]) for f in fl["flats"]])
        self.furnish(k, R, types, fl["flats"], doors, front)
        self.lights(k, R, types)
        self.windows(k, R, types)

    def door_facing(self, x, z, R, a, b):
        for dx, dz in NB4:
            p = (x + dx, z + dz)
            if 0 <= p[0] < self.nx and 0 <= p[1] < self.nz and R[p] == b:
                return FACING[(dx, dz)]
        return "north"

    def windows(self, k, R, types):
        """The facade of this storey: the base wall block, glass in front of living rooms, bedrooms,
        kitchens and common rooms (two of every three facade cells)."""
        s, top = self.slabs[k], self.slabs[k + 1]
        glass = self.bid("glass")
        for x, z in zip(*np.nonzero(self.ring)):
            t = min(top, int(self.roof[x, z]))
            if t - s < 3:
                continue
            col = self.col(x, z)
            mat = self.facade_mat[(x, z)]
            room = [types.get(int(R[x + dx, z + dz])) for dx, dz in NB4
                    if 0 <= x + dx < self.nx and 0 <= z + dz < self.nz and R[x + dx, z + dz]]
            win = any(t_ in HABIT for t_ in room) and (x + self.wx0 + z + self.wz0) % 3 != 0
            for y in range(s, t):
                if "door" in self.name(col[y]):
                    continue
                col[y] = glass if (win and s + 1 <= y <= s + 2) else mat
            if win:
                self.spot("window", x, z, s + 1, "glass")

    # -------------------------------------------------------------- furniture
    def furnish(self, k, R, types, flats, doors, front):
        """Furniture against the walls: a kitchen line along the longest wall, beds with their head to a
        wall and space on both sides, a sofa with its back to a wall and a rug in front of it, bathroom
        fixtures, sauna bench and stove. Nothing in front of doorways; every room stays in one piece."""
        s = self.slabs[k]
        y = s + 1
        nx, nz = self.nx, self.nz
        blocked = np.zeros((nx, nz), bool)
        near_door = np.zeros((nx, nz), bool)
        for x, z in list(doors) + list(front):
            for dx, dz in ((0, 0),) + NB4:
                a, b = x + dx, z + dz
                if 0 <= a < nx and 0 <= b < nz:
                    near_door[a, b] = True
        solid = (R == 0)
        for d in doors:
            solid[d] = False

        def inside(c):
            return 0 <= c[0] < nx and 0 <= c[1] < nz

        def ok(cells, r):
            for c in cells:
                if not inside(c) or R[c] != r or blocked[c] or near_door[c]:
                    return False
            rest = (R == r) & ~blocked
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
                    if inside(c) and rest[c] and c not in seen:
                        seen.add(c)
                        q.append(c)
            return len(seen) == len(pts)

        def put(cells, states, what=None):
            for c, stt in zip(cells, states):
                blocked[c] = True
                self.setb(c[0], c[1], y, stt)
                f = stt.split("[")[0]
                self.stats["furniture"][f] = self.stats["furniture"].get(f, 0) + 1
            if what:
                self.spot(what, cells[0][0], cells[0][1], y, states[0])

        def runs(r):
            """Straight runs of room cells along a wall: [(cells, wall direction)], longest first."""
            out = []
            cells = set(zip(*np.nonzero(R == r)))
            for d in NB4:
                along = (d[1], d[0]) if d[0] == 0 else (0, 1)
                if d[0] == 0:
                    along = (1, 0)
                hit = sorted(c for c in cells if not inside((c[0] + d[0], c[1] + d[1])) or
                             solid[c[0] + d[0], c[1] + d[1]])
                used = set()
                for c in hit:
                    if c in used:
                        continue
                    run = [c]
                    used.add(c)
                    nxt = (c[0] + along[0], c[1] + along[1])
                    while nxt in cells and nxt in hit and nxt not in used:
                        run.append(nxt)
                        used.add(nxt)
                        nxt = (nxt[0] + along[0], nxt[1] + along[1])
                    out.append((run, d))
            out.sort(key=lambda t: (-len(t[0]), t[0][0]))
            return out

        def corner(r):
            cells = list(zip(*np.nonzero(R == r)))
            cs = []
            for c in cells:
                w = [d for d in NB4 if not inside((c[0] + d[0], c[1] + d[1])) or solid[c[0] + d[0], c[1] + d[1]]]
                if len(w) >= 2:
                    cs.append((c, w))
            return sorted(cs)

        def kitchen(r, n):
            for run, d in runs(r):
                free = [c for c in run if not near_door[c] and not blocked[c]]
                seq = []
                for c in free:                          # the longest contiguous stretch
                    if seq and abs(c[0] - seq[-1][0]) + abs(c[1] - seq[-1][1]) != 1:
                        if len(seq) >= n:
                            break
                        seq = []
                    seq.append(c)
                if len(seq) < 2:
                    continue
                seq = seq[:n]
                states = ["iron_block"] + ["smooth_quartz"] * (len(seq) - 1)
                if len(seq) >= 3:
                    states[len(seq) // 2] = "cauldron"
                if ok(seq, r):
                    put(seq[:1], states[:1], "fridge")
                    put(seq[1:], states[1:], "kitchen counter")
                    return True
            return False

        def bed(r):
            for run, d in runs(r):
                for c in run[1:-1] + run[:1] + run[-1:]:
                    foot = (c[0] - d[0], c[1] - d[1])
                    sides = [(foot[0] + d[1], foot[1] + d[0]), (foot[0] - d[1], foot[1] - d[0])]
                    if not all(inside(q) and R[q] == r and not blocked[q] for q in sides[:1]):
                        continue
                    if ok([c, foot], r):
                        f = FACING[d]
                        put([c, foot], [f"white_bed[facing={f},occupied=false,part=head]",
                                        f"white_bed[facing={f},occupied=false,part=foot]"], "bed")
                        return True
            return False

        def sofa(r):
            for run, d in runs(r):
                if len(run) < 3:
                    continue
                mid = len(run) // 2
                seat = run[max(0, mid - 1):mid + 1]
                rug = [(c[0] - 2 * d[0], c[1] - 2 * d[1]) for c in seat]
                if ok(seat, r):
                    f = FACING[d]
                    put(seat, [f"spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"] * len(seat),
                        "sofa (spruce stairs)")
                    for c in rug:
                        if inside(c) and R[c] == r and not blocked[c]:
                            self.setb(c[0], c[1], y, "red_carpet")
                            self.spot("living-room rug", c[0], c[1], y, "red_carpet")
                    return True
            return False

        def along_wall(r, states, what, n=None):
            m = 0
            for run, d in runs(r):
                for c in run:
                    if m >= len(states):
                        return m
                    if ok([c], r):
                        put([c], [states[m]], what[m] if isinstance(what, list) else what)
                        m += 1
            return m

        kitchen_in = set()
        for f in flats:
            if f.get("kitchen_in_living"):
                o = [r for r in f["rooms"] if types.get(r) == "o"]
                if o:
                    kitchen_in.add(o[0])
        for r in sorted(set(int(v) for v in R[R > 0].ravel())):
            t = types.get(r)
            n = int((R == r).sum())
            if t == "m":
                bed(r)
                along_wall(r, ["barrel[facing=up,open=false]"], "wardrobe (barrel)")
            elif t == "k":
                kitchen(r, 5)
            elif t == "o":
                if r in kitchen_in:
                    kitchen(r, 4)
                sofa(r)
            elif t == "b":
                along_wall(r, ["cauldron", "smooth_quartz"], ["bathroom sink (cauldron)", "wc (smooth quartz)"])
            elif t == "w":
                along_wall(r, ["smooth_quartz"], "wc (smooth quartz)")
            elif t == "s":
                cs = [c for c, w in corner(r) if ok([c], r)]
                if cs:
                    put([cs[0]], ["blackstone"], "sauna stove (blackstone)")
                along_wall(r, ["spruce_slab[type=bottom,waterlogged=false]"] * max(1, min(3, n // 2)), "sauna bench")
            elif t == "v" and n >= 3:
                along_wall(r, ["barrel[facing=up,open=false]"] * 2, "storage (barrel)")
            elif t == "p" and n >= 4:
                along_wall(r, ["iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"] * 3, "bike rack")
            elif t == "l":
                along_wall(r, ["cauldron"] * 2, "laundry tub (cauldron)")
            elif t == "y" and n >= 6:
                sofa(r)

    def lights(self, k, R, types):
        top = self.slabs[k + 1]
        for r in sorted(set(int(v) for v in R[R > 0].ravel())):
            pts = list(zip(*np.nonzero(R == r)))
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
