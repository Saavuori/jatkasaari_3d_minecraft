"""Tests for the living_city feature on the real map of three areas.

    .venv/Scripts/python features/living_city/test_living_city.py            # checks
    .venv/Scripts/python features/living_city/test_living_city.py --images   # also plan slices of some buildings
    .venv/Scripts/python features/living_city/test_living_city.py --rebuild  # build the map of the areas again first
    .venv/Scripts/python features/living_city/test_living_city.py jatka      # one area only
    .venv/Scripts/python features/living_city/test_living_city.py kruunu --part=checks|shifted|cut|core
                                                                              # a quarter of an area's checks: run
                                                                              # the four at the same time to save time
    .venv/Scripts/python features/living_city/test_living_city.py --totals   # numbers of the last whole build
                                                                              # (data/work/tiles/*/reports.json)
                                                                              # and images/villager_density.png

The first run builds each area's tile from the tile cache with every reviewed/live feature (about a
minute each) and keeps the crop in data/work/living_city_<area>.npz; later runs take under a minute.
Run with --rebuild after the plain map or another feature in an area changed.

Areas: jatka (the pilot block round Länsisatamankatu 37-39, Jätkäsaari), kruunu (old blocks of flats,
schools and offices in Kruununhaka), lautta (detached houses and small blocks of flats in Lauttasaari).

Checks, per area:
    fitted       the plain candidates are fitted out; why the others are not
    area         blocks change only on the footprints of fitted buildings, the address signs beside
                 street doors, the vegetable plots and the bells; all inside the feature area
    walk         from outside each street door a villager reaches every room door, bed, workstation,
                 chest and stair landing of that part; the stairs need no jump; no open drop of more
                 than 3 blocks beside any reachable place inside
    beds         two free blocks over every bed and a place to stand beside it; one bed per villager
    mobs         no mob in a block; every villager stands beside its own bed; each working villager has
                 its workstation in its own building on the ground floor (the plot farmer: the plot's
                 composter) within STEPS walking steps of its bed; no workstation without a villager
    bells        how far the street doors of villager buildings are from a bell on foot
    tiles        another grid origin, a grid that cuts buildings, and a tile core that holds only part
                 of the area give the same blocks, block entities and mobs for everything they build
and once:
    plan         the density cap holds for the planned villagers; every compact area another feature
                 declares is in the exclusion list
"""
import sys
import tomllib
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))
import config as C                                    # noqa: E402
import extras                                         # noqa: E402
import walk                                           # noqa: E402
from blocks import BLOCK_DTYPE, Palette, block_rgb    # noqa: E402

TOML = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))
AREA = TOML["area"]
AREAS = {"jatka": (626, 1093, 973, 1373), "kruunu": (3030, -1130, 3370, -790), "lautta": (-2180, 880, -1860, 1200)}
PART = next((a.split("=")[1] for a in sys.argv if a.startswith("--part=")), None)
STEPS = 80                                            # bed to workstation, walking steps


def libs():
    import build as B
    B.osm_all()
    import cityplan as CP
    import citylib as L
    return CP, L


# ---------------------------------------------------------------- the map of an area
def base(name, rebuild=False):
    """(grid crop [x, z, y] of the area box, its states, cells of other features' buildings): the map as
    it is just before living_city runs."""
    box = AREAS[name]
    path = C.WORK / f"living_city_{name}.npz"
    if path.exists() and not rebuild:
        d = np.load(path, allow_pickle=False)
        if tuple(d["box"]) == box:
            return d["G"], [str(s) for s in d["states"]], d["taken"], d["ground"]
    import build as B
    import features as FT
    feats = [f for f in FT.discover() if f.id != "living_city"]
    B.load_global()
    B.osm_all()
    core = [c for c in C.tiles() if c[0] <= (box[0] + box[2]) // 2 < c[2] and c[1] <= (box[1] + box[3]) // 2 < c[3]][0]
    got = {}

    def tracker(f, before, ctx):
        if f is None:
            sl = (slice(box[0] - C.GX0, box[2] - C.GX0), slice(box[1] - C.GZ0, box[3] - C.GZ0))
            got.update(G=ctx["G"][sl].copy(), states=list(ctx["P"].states), taken=ctx["footprint"][sl].copy(),
                       ground=ctx["tree_skip"][sl].copy())
    B.build_tile(core, False, feats, True, tracker=tracker)
    np.savez_compressed(path, G=got["G"], states=np.array(got["states"]), box=np.array(box), taken=got["taken"],
                        ground=got["ground"])
    return got["G"], got["states"], got["taken"], got["ground"]


def run(name, data, box=None, core=None):
    """Run the feature on a fresh grid cut from the area's crop (box: a smaller world box)."""
    CP, L = libs()
    G0, states, taken, ground = data
    box0 = AREAS[name]
    box = box or box0
    P = Palette()
    lut = np.array([P(s) for s in states], BLOCK_DTYPE)
    sl = (slice(box[0] - box0[0], box[2] - box0[0]), slice(box[1] - box0[1], box[3] - box0[1]))
    C.set_grid(box[0], box[1])
    ctx = dict(G=lut[G0[sl]], P=P, block_entities=[], entities=[], footprint=taken[sl].copy(), tree_skip=ground[sl].copy())
    before = ctx["G"].copy()
    plans, wr, notes, yards = L.run(ctx, core)
    return dict(ctx=ctx, before=before, plans=plans, wr=wr, notes=notes, yards=yards, origin=(box[0], box[1]), box=box)


def changed_cells(r):
    """{(x, y, z) world: state} of every block the feature changed."""
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    x, z, y = np.nonzero(G != r["before"])
    st = np.array(P.states, object)[G[x, z, y]]
    return {(int(a) + r["origin"][0], int(c), int(b) + r["origin"][1]): s for a, b, c, s in zip(x, z, y, st)}


def name(state):
    return state.split("[")[0].split(":")[-1]


def columns(r, rid):
    """World columns a fitted building owns: its footprint and its vegetable plot."""
    CP, _ = libs()
    x0, z0, F = CP.footprint(rid)
    cols = {(int(x) + x0, int(z) + z0) for x, z in zip(*np.nonzero(F))}
    for p in r["yards"]["plots"]:
        if p["host"] == rid:
            a, b, c, d, _ = p["rect"]
            cols |= {(x, z) for x in range(a, c) for z in range(b, d)}
    return cols


# ---------------------------------------------------------------- checks
def check_area(r):
    allowed = set()
    for rid in r["plans"]:
        allowed |= columns(r, rid)
    yard = {(b[0], b[2]) for b in r["yards"]["bells"]}
    bad, signs_out = [], 0
    ch = changed_cells(r)
    for (x, y, z), st in ch.items():
        assert AREA[0] <= x < AREA[2] and AREA[1] <= z < AREA[3], f"block outside the area: {x} {y} {z}"
        if (x, z) in allowed or (x, z) in yard:
            continue
        if name(st) == "oak_wall_sign" and any((x + dx, z + dz) in allowed for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            signs_out += 1                         # the address sign beside a street door
            continue
        bad.append((x, y, z, st))
    assert not bad, f"{len(bad)} blocks outside footprints and yards: {bad[:5]}"
    for it in r["ctx"]["block_entities"] + r["ctx"]["entities"]:
        x, _, z = extras.position(it)
        assert AREA[0] <= x < AREA[2] and AREA[1] <= z < AREA[3]
    print(f"  area ok: {len(ch)} blocks, {signs_out} address signs just outside the walls, "
          f"{len(r['yards']['bells'])} bells, {len(r['yards']['plots'])} plots")


def targets(pl):
    """World cells of what must be reachable in one part of a building."""
    s = pl.shell
    W = lambda c, y: (c[0] + s.x0, c[1] + s.z0, y)
    t = dict(doors=[], beds=[], bedblocks=[], work=[], chests=[], landings=[])
    for rec in pl.rooms:
        f = pl.floors[rec["storey"]]
        t["doors"].append(W(rec["room"]["door"][0] if rec["room"]["door"] else rec["room"]["entry"], f + 1))
        t["beds"] += [W(acc, f + 1) for _, _, acc in rec["beds"]]      # the place to stand beside each bed
        for c, dy, st, extra in rec["items"]:
            kind = (extra or {}).get("kind")
            if kind == "bed":
                t["bedblocks"].append(W(c, f + dy))
            elif kind == "work":
                t["work"].append(W(c, f + dy))
            elif kind in ("food", "stock"):
                t["chests"].append(W(c, f + dy))
    for core in pl.cores:
        for k, f in enumerate(pl.floors):
            if core.top_k is None or k <= core.top_k:
                t["landings"].append(W(core.landing_cell(), f + 1))
    out = (2 * pl.door[0] - pl.door_in[0], 2 * pl.door[1] - pl.door_in[1])
    t["street"] = W(out, s.gb + 1)
    t["box"] = (s.x0, s.z0, s.x0 + s.F.shape[0], s.z0 + s.F.shape[1])
    return t


def steps(seen, start, goal, limit=400):
    """Walking steps from a standing cell to a cell beside the goal block, through reached cells."""
    dist = {start: 0}
    todo = deque([start])
    while todo:
        c = todo.popleft()
        if abs(c[0] - goal[0]) + abs(c[1] - goal[1]) == 1 and abs(c[2] - goal[2]) <= 1:
            return dist[c]
        if dist[c] >= limit:
            continue
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            for dy in (0, 1, -1, -2, -3):
                n = (c[0] + dx, c[1] + dz, c[2] + dy)
                if n in seen and n not in dist:
                    dist[n] = dist[c] + 1
                    todo.append(n)
    return None


def check_walk(r):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    o = (r["origin"][0], r["origin"][1], 0)
    villager = walk.Walk(G, P.states, step_up=1.0, origin=o)
    nojump = walk.Walk(G, P.states, step_up=0.5, origin=o)
    tot = Counter()
    far = []
    for rid, pls in r["plans"].items():
        for pl in pls:
            t = targets(pl)
            s = pl.shell
            start = villager.snap(t["street"])
            assert start is not None, f"{rid}: nowhere to stand outside the street door {t['street']}"
            seen = villager.flood(start, t["box"])
            pl.seen = seen
            for what, near in (("doors", False), ("beds", False), ("work", True), ("chests", True), ("landings", False)):
                bad = villager.unreachable(start, t[what], near=near, seen=seen)
                assert not bad, f"{rid} ({pl.kind}): {len(bad)} of {len(t[what])} {what} not reachable from the street: {bad[:6]}"
                tot[what] += len(t[what])
            for wc, d in pl.shop_doors:                        # a shop's own street door leads to its counter
                sdoor = (wc[0] + s.x0, wc[1] + s.z0, s.gb + 1)
                assert sdoor in seen, f"{rid}: shop street door {sdoor} not reachable from inside"
                tot["shop street doors"] += 1
            inside = (pl.door_in[0] + s.x0, pl.door_in[1] + s.z0, s.gb + 1)
            bad = nojump.unreachable(inside, t["landings"], box=t["box"])
            assert not bad, f"{rid}: landings not reachable without jumping: {bad}"
            # no open drop of more than 3 blocks beside any place a villager can reach inside the building
            ox, oz = r["origin"]
            inner = {(c[0] + s.x0, c[1] + s.z0) for c in pl.part}
            deep = []
            for (x, z, y) in seen:
                if (x, z) not in inner:
                    continue
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    lx, lz = x + dx - ox, z + dz - oz
                    if villager.free[lx, lz, y - 4:y + 2].all():       # nothing to land on for 4 blocks
                        deep.append((x + dx, y, z + dz))
            assert not deep, f"{rid}: open drops of more than 3 blocks at {deep[:8]}"
            # each working villager: from its bed to its workstation
            for i, job, rec, slot in pl.villagers:
                if job == "nitwit":
                    continue
                f = pl.floors[rec["storey"]]
                acc = rec["beds"][slot][2]
                a = (acc[0] + s.x0, acc[1] + s.z0, f + 1)
                if job == "farmer" and pl.plot:
                    continue                                   # checked with the yards
                assert i in pl.stations, f"{rid}: villager {i} ({job}) has no workstation"
                wc = pl.stations[i]
                n = steps(seen, a, (wc[0] + s.x0, wc[1] + s.z0, s.gb + 1))
                assert n is not None and n <= STEPS, f"{rid}: {job} {i} walks {n} steps from bed to workstation"
                far.append(n)
                tot["bed-to-work walks"] += 1
            tot["parts"] += 1
    if far:
        print(f"  walk ok: {dict(tot)}; bed to workstation {int(np.median(far))} steps median, {max(far)} at most")
    else:
        print(f"  walk ok: {dict(tot)}")
    return villager


def check_beds(r, villager):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    names = np.array([name(s) for s in P.states])
    ox, oz = r["origin"]
    n = 0
    for rid, pls in r["plans"].items():
        for pl in pls:
            s = pl.shell
            for rec in pl.rooms:
                f = pl.floors[rec["storey"]]
                for foot, head, acc in rec["beds"]:
                    for c in (foot, head):
                        x, z = c[0] + s.x0 - ox, c[1] + s.z0 - oz
                        assert names[G[x, z, f + 1]].endswith("_bed"), f"{rid}: no bed at {c}"
                        above = names[G[x, z, f + 2:f + 4]]
                        assert above[0] in ("air", "light"), f"{rid}: bed at {c} storey {rec['storey']} has {above} above"
                    assert villager.standing((acc[0] + s.x0, acc[1] + s.z0, f + 1)), f"{rid}: no place beside the bed {foot}"
                    n += 1
    beds = sum(1 for st in changed_cells(r).values() if name(st).endswith("_bed")) // 2
    mobs = sum(1 for e in r["ctx"]["entities"] if e["id"] == "minecraft:villager")
    assert beds == n == mobs, f"{beds} beds in the grid, {n} planned, {mobs} villagers: a spare bed lets villagers breed"
    print(f"  beds ok: {n} beds, one per villager, free above, a place to stand beside")


def check_mobs(r, villager):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    ox, oz = r["origin"]
    cls = np.array([walk.classify(s) for s in P.states])
    names = np.array([name(s) for s in P.states])
    jobs = Counter()
    bedblocks = {t for pls in r["plans"].values() for pl in pls for t in targets(pl)["bedblocks"]}
    ids = set()
    for e in r["ctx"]["entities"]:
        x, y, z = extras.position(e)
        for dy in (0, 1):
            assert cls[G[x - ox, z - oz, y + dy]] == walk.PASS, f"mob {e['id']} at {x} {y} {z} is in a block"
        assert villager.standing((x, z, y)), f"mob {e['id']} at {x} {y} {z} has no floor"
        assert "living" in [str(t) for t in e["Tags"]]
        assert tuple(e["UUID"]) not in ids
        ids.add(tuple(e["UUID"]))
        if e["id"] == "minecraft:villager":
            job = e["VillagerData"]["profession"].split(":")[1]
            jobs[job] += 1
            assert any(str(t).startswith("living_b") for t in e["Tags"])
            assert any((x + dx, z + dz, y) in bedblocks for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1))), \
                f"villager at {x} {y} {z} is not beside a bed"
            assert int(e["Xp"]) == (0 if job in ("nitwit", "none") else 1)
    # workstations: exactly one per working villager, of its job, in its own building, on the ground floor
    stations = Counter()
    for rid, pls in r["plans"].items():
        want = Counter(job for pl in pls for _, job, _, _ in pl.villagers if job != "nitwit" and not (job == "farmer" and pl.plot))
        have = Counter()
        for pl in pls:
            for rec in pl.rooms:
                for c, dy, st, extra in rec["items"]:
                    if (extra or {}).get("kind") == "work":
                        assert rec["storey"] == 0, f"{rid}: a workstation above the ground floor"
                        have[extra["job"]] += 1
        assert want == have, f"{rid}: villagers {dict(want)} but workstations {dict(have)}"
        stations.update(have)
    stations["farmer"] += len(r["yards"]["plots"])
    for job, n in jobs.items():
        if job not in ("nitwit", "none"):
            assert stations[job] == n, f"{n} {job}s but {stations[job]} workstations"
    # no job-site block anywhere else in what the feature built
    site = {"smoker", "blast_furnace", "cartography_table", "brewing_stand", "composter", "barrel", "fletching_table",
            "stonecutter", "loom", "smithing_table", "grindstone", "lectern", "cauldron", "water_cauldron"}
    built = Counter(name(s) for s in changed_cells(r).values() if name(s) in site)
    assert sum(built.values()) == sum(stations.values()), f"job-site blocks {dict(built)} but workstations {dict(stations)}"
    print(f"  mobs ok: {sum(jobs.values())} villagers {dict(jobs)}; a workstation for each working one and no other; "
          f"{len(r['ctx']['entities']) - sum(jobs.values())} cats")
    return jobs


def check_yards(r, villager):
    """Bells: walking steps from the street doors of the villager buildings. Plots: the farmer's way."""
    bells = [tuple(b[:3]) for b in r["yards"]["bells"]]
    box = r["box"]
    got = []
    for rid, pls in r["plans"].items():
        pl = pls[0]
        if not pl.villagers:
            continue
        t = targets(pl)
        sx, sz, sy = t["street"]
        if not (box[0] + 70 <= sx < box[2] - 70 and box[1] + 70 <= sz < box[3] - 70):
            continue                                           # too near the edge of the crop to say
        start = villager.snap(t["street"])
        seen = villager.flood(start, (sx - 70, sz - 70, sx + 71, sz + 71))
        best = None
        for bx, by, bz in bells:
            if abs(bx - sx) <= 70 and abs(bz - sz) <= 70:
                n = steps(seen, start, (bx, bz, by), limit=140)
                if n is not None and (best is None or n < best):
                    best = n
        got.append(best)
        for p in r["yards"]["plots"]:
            if p["host"] == rid:
                cx, cy, cz = p["composter"]
                n = steps(seen, start, (cx, cz, cy), limit=140)
                assert n is not None, f"{rid}: the plot's composter cannot be reached from the street door"
    if got:
        n40 = sum(1 for g in got if g is not None and g <= 40)
        n64 = sum(1 for g in got if g is not None and g <= 64)
        n100 = sum(1 for g in got if g is not None and g <= 100)
        print(f"  bells: of {len(got)} villager buildings away from the crop edge, {n40} have a bell within 40 walking "
              f"steps of the street door, {n64} within 64, {n100} within 100, {sum(1 for g in got if g is None)} none within 140")
        assert n100 >= 0.7 * len(got), "fewer than 70 % of the villager buildings have a bell within 100 steps"
    b6 = r["yards"]["bells"]
    print(f"  {len(b6)} bells, {sum(1 for b in b6 if b[5])} reached from the beds of {sum(b[5] for b in b6)} villagers near them; "
          f"{r['yards']['silent']} sites without a reachable cell")
    for b in bells:
        assert villager.snap((b[0] + 1, b[2], b[1])) or villager.snap((b[0] - 1, b[2], b[1])) or \
            villager.snap((b[0], b[2] + 1, b[1])) or villager.snap((b[0], b[2] - 1, b[1])), f"bell {b}: nowhere to stand beside it"


def consistent(full, part, what, bells=True):
    """Everything `part` (a smaller or cut grid) built must be what `full` built there, and complete for
    each building it fitted. bells=False: a grid without the tile margin lacks some of the homes that
    choose a bell's cell, so bells are left out (a real tile always has the margin: see "tile core")."""
    cf, cp = changed_cells(full), changed_cells(part)
    if not bells:
        cf, cp = ({k: st for k, st in c.items() if name(st) != "bell"} for c in (cf, cp))
    for k, st in cp.items():
        assert cf.get(k) == st, f"{what}: block {k} is {st} but {cf.get(k)} in the full grid"
    snb = lambda rr: {extras.to_snbt(i): extras.position(i) for i in rr["ctx"]["block_entities"] + rr["ctx"]["entities"]
                      if bells or str(i["id"]) != "minecraft:bell"}
    xf, xp = snb(full), snb(part)
    assert set(xp) <= set(xf), f"{what}: block entities or mobs that the full grid does not have"
    cols = set()
    for rid in part["plans"]:
        assert rid in full["plans"], f"{what}: {rid} is fitted out here but not in the full grid"
        cols |= columns(full, rid)
    miss = [k for k in cf if (k[0], k[2]) in cols and k not in cp]
    assert not miss, f"{what}: {len(miss)} blocks of whole buildings missing, e.g. {miss[:4]}"
    lost = [s for s, p in xf.items() if (p[0], p[2]) in cols and s not in xp]
    assert not lost, f"{what}: {len(lost)} block entities or mobs of whole buildings missing"
    return len(part["plans"])


def check_tiles(name_, data, r):
    box = r["box"]
    n_all = len(r["plans"])
    part = PART or "all"
    n2 = n3 = n4 = "-"
    cut = (box[0] + box[2]) // 2 + 7
    # 1: another origin
    if part in ("all", "shifted"):
        r2 = run(name_, data, (box[0] + 3, box[1] + 5, box[2] - 1, box[3] - 2))
        n2 = consistent(r, r2, "shifted grid", bells=False)
    # 2: a grid that cuts the area in two (buildings on the cut are left alone)
    if part in ("all", "cut"):
        r3 = run(name_, data, (cut, box[1], box[2], box[3]))
        n3 = consistent(r, r3, "cut grid", bells=False)
        assert 0 < n3 < n_all, f"the cut grid fitted {n3} of {n_all}"
    # 3: a tile core that holds the western part: only what touches it is built, and all of that
    if part in ("all", "core"):
        core = (box[0], box[1], cut, box[3])
        r4 = run(name_, data, core=core)
        n4 = consistent(r, r4, "tile core")
        for rid in r["plans"]:
            cols = columns(r, rid)
            if any(core[0] <= x < core[2] for x, _ in cols):
                assert rid in r4["plans"], f"{rid} has cells in the tile core but was not built there"
        core_bells = [b for b in r["yards"]["bells"] if b[0] < cut - 30]
        assert all(b in r4["yards"]["bells"] for b in core_bells), "a bell of the tile core is missing"
    print(f"  tiles ok: shifted grid builds {n2} of {n_all} the same, a cut grid {n3}, a western tile core {n4}; "
          f"none differs or is cut")


def check_plan():
    CP, L = libs()
    plan = CP.plan()
    pts = np.array([b.c for b in CP.buildings() if b.id is not None and plan["info"][b.id]["n"]])
    w = np.array([plan["info"][b.id]["n"] for b in CP.buildings() if b.id is not None and plan["info"][b.id]["n"]])
    worst = 0
    for x in range(C.BOX_X0, C.BOX_X1, 20):
        d2 = (pts[:, 0] - x) ** 2
        cand = d2 <= CP.CAP_R ** 2
        for z in range(C.BOX_Z0, C.BOX_Z1, 20):
            m = cand & (d2 + (pts[:, 1] - z) ** 2 <= CP.CAP_R ** 2)
            worst = max(worst, int(w[m].sum()))
    assert worst <= CP.CAP, f"{worst} villagers planned in one circle of {CP.CAP_R} blocks (cap {CP.CAP})"
    import features as FT
    boxes = CP.exclusions()
    for f in FT.discover(include_drafts=True):
        if f.id in ("living_city", "underground") or f.phase != "landmark":
            continue                                           # parks and quarters mark their own cells
        if f.area is None:
            assert any(e[4] == f.id for e in TOML["city"]["exclude"]), \
                f"{f.id} declares no area: add the box its build measured to feature.toml [city] exclude"
            continue
        assert any(e[0] <= f.area[0] and e[1] <= f.area[1] and e[2] >= f.area[2] and e[3] >= f.area[3] for e in boxes), \
            f"the area of {f.id} {f.area} is not in feature.toml [city] exclude"
    print(f"plan ok: {int(w.sum())} villagers planned in {len(w)} buildings, at most {worst} in a circle of "
          f"{CP.CAP_R} blocks (cap {CP.CAP}); {len(plan['bells'])} bell sites; {len(boxes)} exclusion boxes cover "
          f"the other features")


def counts(r):
    tot, kinds, jobs = Counter(), Counter(), Counter()
    for rid in r["plans"]:
        c = r["wr"].report[rid]
        kinds[f"{c['kind']}/{c['mode']}"] += 1
        for k, v in c.items():
            if isinstance(v, int):
                tot[k] += v
    be = Counter(str(b["id"]).split(":")[1] for b in r["ctx"]["block_entities"])
    print(f"  fitted {len(r['plans'])}: {dict(kinds)}; not fitted {dict(Counter(r['notes'].values()))}")
    print("  counts:", dict(tot))
    print("  block entities:", dict(be), " mobs:", len(r["ctx"]["entities"]))


# ---------------------------------------------------------------- images
def ascii_(t):
    return t.replace("ä", "a").replace("ö", "o").replace("Ä", "A").replace("Ö", "O").replace("å", "a")


def images(r, picks):
    """Plan slices of chosen buildings: picks = [(register id, [storeys])]."""
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    ox, oz = r["origin"]
    cols = np.array([block_rgb(s) for s in P.states], np.uint8)
    out = HERE / "images"
    out.mkdir(exist_ok=True)
    for rid, storeys in picks:
        if rid not in r["plans"]:
            continue
        pl = r["plans"][rid][0]
        s = pl.shell
        xs, zs = np.nonzero(s.F)
        a0, a1, b0, b1 = xs.min() - 1, xs.max() + 2, zs.min() - 1, zs.max() + 2
        sc = max(4, min(12, 900 // max(a1 - a0, b1 - b0)))
        sub = G[s.x0 - ox + a0:s.x0 - ox + a1, s.z0 - oz + b0:s.z0 - oz + b1]
        for k in storeys:
            k = k if k >= 0 else len(pl.floors) + k
            if not 0 <= k < len(pl.floors):
                continue
            f = pl.floors[k]
            a, b = sub[:, :, f + 1], sub[:, :, f]              # furniture level over the floor
            img = np.where((a == 0)[..., None], (cols[b] * 0.8).astype(np.uint8), cols[a])
            img = np.where(((a == 0) & (b == 0))[..., None], (20, 20, 30), img).astype(np.uint8)
            for cc in pl.plans[k].corridor:
                c2 = (cc[0] - a0, cc[1] - b0)
                if a[c2] == 0:
                    img[c2] = (235, 215, 120)
            im = Image.fromarray(img.transpose(1, 0, 2)).resize(((a1 - a0) * sc, (b1 - b0) * sc), Image.NEAREST)
            dr = ImageDraw.Draw(im)
            for rec in pl.rooms:
                if rec["storey"] == k:
                    e = rec["room"]["entry"]
                    label = str(rec["number"]) if rec["number"] else rec["use"]
                    dr.text(((e[0] - a0) * sc + 1, (e[1] - b0) * sc - 1), label, fill=(200, 0, 0))
            for i, job, rec, slot in pl.villagers:
                if rec["storey"] == k:
                    acc = rec["beds"][slot][2]
                    dr.ellipse(((acc[0] - a0) * sc + 1, (acc[1] - b0) * sc + 1, (acc[0] - a0 + 1) * sc - 2, (acc[1] - b0 + 1) * sc - 2),
                               fill=(120, 60, 20), outline=(255, 255, 255))
            title = Image.new("RGB", (max(im.width, 420), im.height + 14), (255, 255, 255))
            title.paste(im, (0, 14))
            ImageDraw.Draw(title).text((2, 1), f"{ascii_(pl.address)} ({rid}) {pl.kind}, storey {k + 1} of {len(pl.floors)}, "
                                               f"floor y {f}, north up; brown dot = villager", fill=(0, 0, 0))
            title.save(out / f"{pl.kind}_{rid}_storey_{k + 1}.png")
    print("  images in", out)


def totals():
    """Numbers for the whole map from the per-tile reports of the last build (build.py --drafts)."""
    import json
    CP, L = libs()
    plan = CP.plan()
    info = plan["info"]
    built, noted, bells, plots = {}, {}, {}, {}
    be, mobs, vill, secs = Counter(), Counter(), [], []
    for p in sorted((C.WORK / "tiles").glob("*/reports.json")):
        r = json.loads(p.read_text(encoding="utf-8"))["features"].get("living_city")
        if not r:
            continue
        secs.append((r["seconds"], p.parent.name, r["times"]))
        for rid, c in r["buildings"].items():
            built.setdefault(int(rid), c)
        for rid, w in r["skipped"].items():
            noted.setdefault(int(rid), w)
        for b in r["bells"]:
            bells[tuple(b[:3])] = b
        for q in r["plots"]:
            plots[q["host"]] = q
        be.update(r["core_items"]["block_entities"])
        mobs.update(r["core_items"]["mobs"])
        vill += r["core_items"]["villagers"]
    print(f"tiles with a report: {len(secs)}")
    reg = [b for b in CP.buildings() if b.id is not None and (info[b.id]["skip"] or "") != "outside the map box"]
    print(f"register buildings in the box: {len(reg)}; fitted out: {len(built)}")
    kinds = Counter(f"{c['kind']} ({c['mode']})" for c in built.values())
    print("  by kind:", ", ".join(f"{k} {v}" for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])))
    why = Counter(info[b.id]["skip"] for b in reg if info[b.id]["skip"])
    why.update(w.split(":")[0] + (":" + w.split(":")[1] if w.startswith("not a plain") else "") if w.startswith(("not a plain", "error"))
               else w for rid, w in noted.items() if rid not in built)
    unseen = [b.id for b in reg if not info[b.id]["skip"] and b.id not in built and b.id not in noted]
    why["never whole in a tile that owns it"] += len(unseen)
    grouped = Counter()
    for k, v in why.items():
        grouped["shell by type or use (outbuildings, storage, industry, parking, kiosks ...)" if k.startswith("shell") else k] += v
    print("  not fitted out:")
    for k, v in sorted(grouped.items(), key=lambda kv: -kv[1]):
        if v:
            print(f"    {v:5d}  {k}")
    tot = Counter()
    jobs = Counter()
    for c in built.values():
        for k, v in c.items():
            if isinstance(v, int):
                tot[k] += v
        jobs.update(c["jobs"])
    shops = [s_ for c in built.values() for s_ in c["shops"]]
    print(f"  storeys {tot['storeys']}, flats {tot['flats']}, rooms {tot['rooms']}, inner doors and new street doors {tot['doors']}, "
          f"stairs {tot['stairs']}, signs {tot['signs']}, chests {tot['chests']}")
    print(f"  beds {tot['beds']}, villagers {tot['villagers']}: " + ", ".join(f"{k} {v}" for k, v in sorted(jobs.items(), key=lambda kv: -kv[1])))
    print(f"  workstations {tot['workstations']} (of them ticking block entities: {tot['ticking']}); buildings with villagers "
          f"{sum(1 for c in built.values() if c['villagers'])}")
    print(f"  shops {len(shops)}: {sum(1 for s_ in shops if s_.endswith('(OSM)'))} with an OSM name, the rest invented or by kind")
    bl = list(bells.values())
    print(f"  bells {len(bl)} of {len(plan['bells'])} sites: {sum(1 for b in bl if b[4] == 'yard')} in yards, squares and on paths, "
          f"{sum(1 for b in bl if b[4] == 'pavement')} on pavements; {sum(1 for b in bl if not b[5])} that no villager's bed in the search window reaches on foot")
    print(f"  vegetable plots {len(plots)} of {len(plan['hosts'])} hosts")
    print(f"  written block entities {sum(be.values())}: {dict(be)}")
    print(f"  written mobs {sum(mobs.values())}: {dict(mobs)}")
    # the densest circle of 160 blocks, from where the villagers really stand
    from scipy import ndimage
    step = 8
    nx, nz = (C.BOX_X1 - C.BOX_X0) // step + 1, (C.BOX_Z1 - C.BOX_Z0) // step + 1
    H = np.zeros((nx, nz))
    for x, y, z, job in vill:
        H[(x - C.BOX_X0) // step, (z - C.BOX_Z0) // step] += 1
    k = int(np.ceil(160 / step))
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    disk = ((xx * step) ** 2 + (yy * step) ** 2 <= (160 + step * 0.71) ** 2).astype(float)
    D = ndimage.convolve(H, disk, mode="constant")
    ix, iz = np.unravel_index(int(np.argmax(D)), D.shape)
    cx, cz = ix * step + C.BOX_X0, iz * step + C.BOX_Z0
    exact = sum(1 for x, y, z, j in vill if (x - cx) ** 2 + (z - cz) ** 2 <= 160 ** 2)
    near = [c for rid, c in built.items() if (CP.find(rid).c[0] - cx) ** 2 + (CP.find(rid).c[1] - cz) ** 2 <= 160 ** 2]
    bes = sum(2 * c["beds"] + c["chests"] + c["signs"] for c in near)
    print(f"  densest circle of 160 blocks: {exact} villagers round x {cx}, z {cz} (upper bound over all centres: {int(D.max())}); "
          f"its {len(near)} fitted buildings hold {sum(c['flats'] for c in near)} flats, {sum(c['chests'] for c in near)} chests, "
          f"{sum(c['signs'] for c in near)} signs, {sum(c['ticking'] for c in near)} ticking workstations, about {bes} block entities")
    secs.sort()
    print(f"  feature time per tile: median {secs[len(secs) // 2][0]} s, most {secs[-1][0]} s ({secs[-1][1]}: {secs[-1][2]}), "
          f"all tiles {sum(s_[0] for s_ in secs):.0f} s")
    # the density map: villagers within 160 blocks of each place
    out = HERE / "images"
    out.mkdir(exist_ok=True)
    sc = 2
    m = D / max(200.0, D.max())
    rgb = np.stack([np.clip(m * 3, 0, 1), np.clip(m * 3 - 1, 0, 1), np.clip(m * 3 - 2, 0, 1)], axis=-1)
    rgb = (255 * (0.12 + 0.88 * rgb)).astype(np.uint8)
    rgb[H > 0] = (90, 200, 255)                                # cells with villagers
    im = Image.fromarray(rgb.transpose(1, 0, 2)).resize((nx * sc, nz * sc), Image.NEAREST)
    canvas = Image.new("RGB", (im.width, im.height + 30), (255, 255, 255))
    canvas.paste(im, (0, 30))
    dr = ImageDraw.Draw(canvas)
    dr.text((4, 2), f"living_city: villagers within 160 blocks of each place ({len(vill)} villagers, most {exact}). "
                    f"Whole map box x {C.BOX_X0}..{C.BOX_X1}, z {C.BOX_Z0}..{C.BOX_Z1}, north up.", fill=(0, 0, 0))
    for i, v in enumerate((0, 50, 100, 150, 200)):
        t = v / max(200.0, D.max())
        col = tuple(int(255 * (0.12 + 0.88 * min(max(t * 3 - j, 0), 1))) for j in range(3))
        dr.rectangle((4 + i * 70, 16, 18 + i * 70, 27), fill=col, outline=(0, 0, 0))
        dr.text((22 + i * 70, 16), str(v), fill=(0, 0, 0))
    dr.rectangle((4 + 5 * 70, 16, 18 + 5 * 70, 27), fill=(90, 200, 255), outline=(0, 0, 0))
    dr.text((22 + 5 * 70, 16), "a villager's home", fill=(0, 0, 0))
    canvas.save(out / "villager_density.png")
    print("  map:", out / "villager_density.png")


PICKS = {"jatka": [(874597, [0, 1]), (874596, [0])],
         "kruunu": [],
         "lautta": []}


def main():
    if "--totals" in sys.argv:
        return totals()
    names = [a for a in sys.argv[1:] if a in AREAS] or list(AREAS)
    check_plan()
    for nm in names:
        data = base(nm, "--rebuild" in sys.argv)
        r = run(nm, data)
        print(f"== {nm} {AREAS[nm]}")
        assert r["plans"], "nothing fitted out"
        if PART in (None, "checks"):
            counts(r)
            check_area(r)
            villager = check_walk(r)
            check_beds(r, villager)
            check_mobs(r, villager)
            check_yards(r, villager)
        if PART != "checks":
            check_tiles(nm, data, r)
        if "--images" in sys.argv:
            picks = list(PICKS[nm])
            seen = {p[0] for p in picks}
            for rid, pls in sorted(r["plans"].items()):        # plus one of each other kind
                if pls[0].kind not in {r["plans"][p][0].kind for p in seen if p in r["plans"]} and len(picks) < 6:
                    picks.append((rid, [0, 1] if len(pls[0].floors) > 1 else [0]))
                    seen.add(rid)
            images(r, picks)
    print("all ok")


if __name__ == "__main__":
    main()
