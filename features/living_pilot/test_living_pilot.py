"""Tests for the living_pilot feature on the real plain map of its area.

    .venv/Scripts/python features/living_pilot/test_living_pilot.py            # checks
    .venv/Scripts/python features/living_pilot/test_living_pilot.py --images   # also plan slices and a section
    .venv/Scripts/python features/living_pilot/test_living_pilot.py --rebuild  # build the plain map again first

The first run builds the pilot's tile from the tile cache with every reviewed/live feature (several
minutes) and keeps the crop round the pilot in data/work/living_pilot_base.npz; later runs take seconds.
Run with --rebuild after the plain map or another feature in the area changed.

Checks:
    built        every listed building is fitted out
    area         blocks change only on the buildings' footprints, the address signs beside the street
                 doors and the declared yard cells; all inside the feature.toml area
    tiles        another grid origin gives the same blocks, block entities and mobs; a grid that cuts a
                 building leaves that building untouched and the others the same
    walk         from outside each street door a villager reaches every flat door, bed, workstation,
                 chest and the lectern of the building; the stairs need no jump; no open drop of more
                 than 3 blocks beside any reachable place
    beds         two free blocks over every bed and a place to stand beside it
    mobs         no mob in a block, every villager stands beside its bed, jobs have workstations
    yard         bell and composter can be walked to from the street doors round the yard
    counts       flats, beds, villagers by job, workstations, chests, signs
"""
import json
import sys
import tomllib
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(HERE))
import config as C                                    # noqa: E402
import extras                                         # noqa: E402
import livinglib as L                                 # noqa: E402
import walk                                           # noqa: E402
from blocks import BLOCK_DTYPE, Palette, block_rgb    # noqa: E402

TOML = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))
AREA = TOML["area"]
CFG = TOML["pilot"]
PAD = 8
BOX = (AREA[0] - PAD, AREA[1] - PAD, AREA[2] + PAD, AREA[3] + PAD)
BASE = C.WORK / "living_pilot_base.npz"


# ---------------------------------------------------------------- the plain map of the area
def base(rebuild=False):
    """(grid crop [x, z, y] of BOX, its states): the map as it is just before living_pilot runs."""
    if BASE.exists() and not rebuild:
        d = np.load(BASE, allow_pickle=False)
        if tuple(d["box"]) == BOX:
            return d["G"], [str(s) for s in d["states"]]
    import build as B
    import features as FT
    feats = [f for f in FT.discover() if f.id != "living_pilot"]
    B.load_global()
    B.osm_all()
    core = [c for c in C.tiles() if c[0] <= AREA[0] + 100 < c[2] and c[1] <= AREA[1] + 100 < c[3]][0]
    got = {}

    def tracker(f, before, ctx):
        if f is None:
            x0, z0, x1, z1 = BOX
            got["G"] = ctx["G"][x0 - C.GX0:x1 - C.GX0, z0 - C.GZ0:z1 - C.GZ0].copy()
            got["states"] = list(ctx["P"].states)
    B.build_tile(core, False, feats, True, tracker=tracker)
    np.savez_compressed(BASE, G=got["G"], states=np.array(got["states"]), box=np.array(BOX))
    return got["G"], got["states"]


def world(G0, states, box=BOX):
    """A fresh grid for the world box (cut from the base crop) with its palette, like a tile grid."""
    x0, z0, x1, z1 = box
    P = Palette()
    lut = np.array([P(s) for s in states], BLOCK_DTYPE)
    G = lut[G0[x0 - BOX[0]:x1 - BOX[0], z0 - BOX[1]:z1 - BOX[1]]]
    C.set_grid(x0, z0)
    return dict(G=G, P=P, block_entities=[], entities=[]), (x0, z0)


def run(G0, states, box=BOX):
    ctx, origin = world(G0, states, box)
    before = ctx["G"].copy()
    plans, wr, notes = L.run(ctx, CFG["buildings"], CFG.get("yard"))
    return dict(ctx=ctx, before=before, plans=plans, wr=wr, notes=notes, origin=origin, box=box)


def changed_cells(r):
    """{(x, y, z) world: state} of every block the feature changed."""
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    x, z, y = np.nonzero(G != r["before"])
    st = np.array(P.states, object)[G[x, z, y]]
    return {(int(a) + r["origin"][0], int(c), int(b) + r["origin"][1]): s for a, b, c, s in zip(x, z, y, st)}


def name(state):
    return state.split("[")[0].split(":")[-1]


# ---------------------------------------------------------------- checks
def check_area(r):
    allowed = set()
    for rid in CFG["buildings"]:
        x0, z0, F = L.footprint(rid)
        allowed |= {(int(x) + x0, int(z) + z0) for x, z in zip(*np.nonzero(F))}
    yard = CFG.get("yard", {})
    px0, pz0, px1, pz1 = yard["plot"]
    yard_cells = {(x, z) for x in range(px0, px1) for z in range(pz0, pz1)} | {tuple(yard["bell"])}
    bad = []
    signs_out = 0
    for (x, y, z), st in changed_cells(r).items():
        assert AREA[0] <= x < AREA[2] and AREA[1] <= z < AREA[3], f"block outside the area: {x} {y} {z}"
        if (x, z) in allowed or (x, z) in yard_cells:
            continue
        near = any((x + dx, z + dz) in allowed for dx, dz in L.N4)
        if name(st) == "oak_wall_sign" and near:
            signs_out += 1                         # the address sign beside a street door
            continue
        bad.append((x, y, z, st))
    assert not bad, f"{len(bad)} blocks outside footprints and yard: {bad[:5]}"
    for it in r["ctx"]["block_entities"] + r["ctx"]["entities"]:
        x, _, z = extras.position(it)
        assert AREA[0] <= x < AREA[2] and AREA[1] <= z < AREA[3]
    print(f"area ok: {len(changed_cells(r))} blocks, {signs_out} address signs just outside the walls")


def check_tiles(G0, states, r):
    full = changed_cells(r)
    snb = lambda rr: {extras.to_snbt(i) for i in rr["ctx"]["block_entities"] + rr["ctx"]["entities"]}
    full_x = snb(r)
    # 1: another origin, everything inside
    b2 = (BOX[0] + 3, BOX[1] + 5, BOX[2] - 1, BOX[3] - 2)
    r2 = run(G0, states, b2)
    assert changed_cells(r2) == full, "blocks differ with another grid origin"
    assert snb(r2) == full_x, "block entities or mobs differ with another grid origin"
    # 2: a grid that cuts the western buildings and the plot
    cut_x = 800
    b3 = (cut_x, BOX[1], BOX[2], BOX[3])
    r3 = run(G0, states, b3)
    c3 = changed_cells(r3)
    whole = []
    for rid in CFG["buildings"]:
        x0, z0, F = L.footprint(rid)
        if x0 >= cut_x:
            whole.append(rid)
        else:
            assert rid in r3["notes"], f"{rid} is cut by the grid but was built"
    assert whole and len(whole) < len(CFG["buildings"])
    for (x, y, z), st in c3.items():
        assert full.get((x, y, z)) == st, f"cut grid: block {x} {y} {z} differs"
    cols = set()
    for rid in whole:
        x0, z0, F = L.footprint(rid)
        cols |= {(int(x) + x0, int(z) + z0) for x, z in zip(*np.nonzero(F))}
    miss = [k for k in full if (k[0], k[2]) in cols and k not in c3]
    assert not miss, f"cut grid: {len(miss)} blocks of whole buildings missing"
    assert snb(r3) <= full_x, "cut grid: block entities or mobs that the full grid does not have"
    want = {s for s in full_x if (extras.position(extras.from_snbt(s))[0], extras.position(extras.from_snbt(s))[2]) in cols}
    assert want <= snb(r3), "cut grid: block entities or mobs of whole buildings missing"
    print(f"tiles ok: shifted grid equal; cut grid builds {len(whole)} whole buildings the same and leaves "
          f"{len(CFG['buildings']) - len(whole)} cut ones alone")


def building_targets(pl):
    """World cells of what must be reachable in a building."""
    s = pl.shell
    W = lambda c, y: (c[0] + s.x0, c[1] + s.z0, y)
    t = dict(doors=[], beds=[], bedblocks=[], work=[], chests=[], lectern=[], landings=[])
    for rec in pl.rooms:
        f = pl.floors[rec["storey"]]
        t["doors"].append(W(rec["room"]["door"][0], f + 1))
        t["beds"] += [W(acc, f + 1) for _, _, acc in rec["beds"]]      # the place to stand beside each bed
        for c, dy, st, extra in rec["items"]:
            kind = (extra or {}).get("kind")
            if kind == "bed":
                t["bedblocks"].append(W(c, f + dy))
            elif kind == "work":
                t["work"].append(W(c, f + dy))
            elif kind in ("food", "stock"):
                t["chests"].append(W(c, f + dy))
    if pl.lectern:
        t["lectern"].append(W(pl.lectern, s.gb + 1))
    for f in pl.floors:
        t["landings"].append(W(pl.core.cell(0, 2), f + 1))
    out = (2 * pl.door[0] - pl.door_in[0], 2 * pl.door[1] - pl.door_in[1])
    t["street"] = W(out, s.gb + 1)
    t["box"] = (s.x0 - 2, s.z0 - 2, s.x0 + s.F.shape[0] + 2, s.z0 + s.F.shape[1] + 2)
    return t


def check_walk(r):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    o = (r["origin"][0], r["origin"][1], 0)
    villager = walk.Walk(G, P.states, step_up=1.0, origin=o)
    nojump = walk.Walk(G, P.states, step_up=0.5, origin=o)
    tot = Counter()
    for rid, pl in r["plans"].items():
        t = building_targets(pl)
        s0 = pl.shell
        start = villager.snap(t["street"])
        assert start is not None, f"{rid}: nowhere to stand outside the street door {t['street']}"
        seen = villager.flood(start, t["box"])
        for what, near in (("doors", False), ("beds", False), ("work", True), ("chests", True), ("lectern", True),
                           ("landings", False)):
            bad = villager.unreachable(start, t[what], near=near, seen=seen)
            assert not bad, f"{rid}: {len(bad)} of {len(t[what])} {what} not reachable from the street: {bad[:6]}"
            tot[what] += len(t[what])
        assert len(t["lectern"]) == 1, f"{rid}: no lectern in the lobby"
        flats = [rec for rec in pl.rooms if rec["use"] == "flat"]
        tot["flats without a bed"] += sum(1 for rec in flats if not rec["beds"])
        tot["flats without a bath"] += sum(1 for rec in flats if not any((e or {}).get("kind") == "bath" for *_, e in rec["items"]))
        if pl.shop_door:                                   # the shop's own street door leads to its counter
            (wx, wz), d = pl.shop_door
            sdoor = (wx + s0.x0, wz + s0.z0, s0.gb + 1)
            outside = villager.snap((sdoor[0] + d[0], sdoor[1] + d[1], sdoor[2]))
            assert outside is not None, f"{rid}: nowhere to stand outside the shop door"
            assert sdoor in villager.flood(outside, t["box"]) and sdoor in seen
            tot["shop street doors"] += 1
        # the stairs without a jump: from the lobby to every landing
        s = pl.shell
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
            for dx, dz in L.N4:
                lx, lz = x + dx - ox, z + dz - oz
                if villager.free[lx, lz, y - 4:y + 2].all():       # nothing to land on for 4 blocks
                    deep.append((x + dx, y, z + dz))
        assert not deep, f"{rid}: open drops of more than 3 blocks at {deep[:8]}"
        tot["buildings"] += 1
    print("walk ok:", dict(tot))
    return villager


def check_beds(r, villager):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    names = np.array([name(s) for s in P.states])
    ox, oz = r["origin"]
    n = 0
    for rid, pl in r["plans"].items():
        s = pl.shell
        for rec in pl.rooms:
            f = pl.floors[rec["storey"]]
            for foot, head, acc in rec["beds"]:
                for c in (foot, head):
                    x, z = c[0] + s.x0 - ox, c[1] + s.z0 - oz
                    assert names[G[x, z, f + 1]].endswith("_bed"), f"{rid}: no bed at {c}"
                    above = names[G[x, z, f + 2:f + 4]]
                    assert all(a in ("air", "light") for a in above), f"{rid}: bed at {c} storey {rec['storey']} has {above} above"
                assert villager.standing((acc[0] + s.x0, acc[1] + s.z0, f + 1)), f"{rid}: no place beside the bed {foot}"
                n += 1
    print(f"beds ok: {n} beds with two free blocks above and a place to stand beside")


def check_mobs(r, villager):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    ox, oz = r["origin"]
    cls = np.array([walk.classify(s) for s in P.states])
    jobs = Counter()
    beds = {t for pl in r["plans"].values() for t in building_targets(pl)["bedblocks"]}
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
            assert any((x + dx, z + dz, y) in beds for dx, dz in L.N4), f"villager at {x} {y} {z} is not beside a bed"
            assert int(e["Xp"]) == (0 if job in ("nitwit", "none") else 1)
    stations = Counter()
    for pl in r["plans"].values():
        for rec in pl.rooms:
            for c, dy, st, extra in rec["items"]:
                if (extra or {}).get("kind") == "work":
                    stations[extra["job"]] += 1
    yard = r["wr"].report.get("yard", {})
    if yard.get("composter"):
        stations["farmer"] += 1
    for job, n in jobs.items():
        if job not in ("nitwit", "none"):
            assert stations[job] >= n, f"{n} {job}s but {stations[job]} workstations"
            assert job not in ("librarian", "leatherworker"), "lecterns and cauldrons stand in the flats"
    print(f"mobs ok: {sum(jobs.values())} villagers {dict(jobs)}, workstations {dict(stations)}, "
          f"{len(r['ctx']['entities']) - sum(jobs.values())} cats")
    return jobs, stations


def check_yard(r, villager):
    yard = r["wr"].report["yard"]
    assert yard.get("bell") and yard.get("composter") and isinstance(yard.get("plot"), list), yard
    bx, by, bz = yard["bell"]
    box = (bx - 55, bz - 100, bx + 95, bz + 70)          # the block and the streets round it
    n = 0
    for rid, pl in r["plans"].items():
        t = building_targets(pl)
        sx, sz, sy = t["street"]
        if not (box[0] + 2 <= sx < box[2] - 2 and box[1] + 2 <= sz < box[3] - 2):
            continue                                      # the buildings across the park and the street
        start = villager.snap(t["street"])
        seen = villager.flood(start, box)
        assert villager.touches(seen, (bx, bz, by)), f"{rid}: the bell cannot be reached from its street door"
        cx, cy, cz = yard["composter"]
        assert villager.touches(seen, (cx, cz, cy)), f"{rid}: the composter cannot be reached"
        n += 1
    assert n >= 3, f"only {n} buildings near the bell"
    print(f"yard ok: bell and composter reachable from {n} street doors")


def counts(r):
    tot = Counter()
    for rid in r["plans"]:
        for k, v in r["wr"].report[rid].items():
            if isinstance(v, int):
                tot[k] += v
    be = Counter(str(b["id"]).split(":")[1] for b in r["ctx"]["block_entities"])
    print("counts:", dict(tot))
    print("block entities:", dict(be))
    return tot, be


# ---------------------------------------------------------------- images
def ascii_(t):
    return t.replace("ä", "a").replace("ö", "o").replace("Ä", "A").replace("Ö", "O")      # the default font


def images(r):
    G, P = r["ctx"]["G"], r["ctx"]["P"]
    ox, oz = r["origin"]
    cols = np.array([block_rgb(s) for s in P.states], np.uint8)
    out = HERE / "images"
    out.mkdir(exist_ok=True)
    sc = 8
    for rid in CFG["buildings"][:3]:
        pl = r["plans"][rid]
        s = pl.shell
        sub = G[s.x0 - ox:s.x0 - ox + s.F.shape[0], s.z0 - oz:s.z0 - oz + s.F.shape[1]]
        for k, f in enumerate(pl.floors):
            if k not in (0, 1, len(pl.floors) - 1):
                continue
            a, b = sub[:, :, f + 1], sub[:, :, f]              # furniture level over the floor
            c = sub[:, :, f + 2]
            img = np.where((a == 0)[..., None], (cols[b] * 0.8).astype(np.uint8), cols[a])
            img = np.where(((a == 0) & (b == 0))[..., None], (20, 20, 30), img).astype(np.uint8)
            fp = pl.plans[k]
            for cc in fp.corridor:
                if a[cc] == 0:
                    img[cc] = (235, 215, 120)
            im = Image.fromarray(img.transpose(1, 0, 2)).resize((s.F.shape[0] * sc, s.F.shape[1] * sc), Image.NEAREST)
            dr = ImageDraw.Draw(im)
            for rec in pl.rooms:
                if rec["storey"] == k:
                    e = rec["room"]["entry"]
                    label = str(rec["number"]) if rec["use"] == "flat" else rec["use"]
                    dr.text((e[0] * sc + 1, e[1] * sc - 1), label, fill=(200, 0, 0))
            title = Image.new("RGB", (im.width, im.height + 14), (255, 255, 255))
            title.paste(im, (0, 14))
            ImageDraw.Draw(title).text((2, 1), f"{ascii_(pl.address)}  ({rid})  storey {k + 1}  floor y {f}  north up", fill=(0, 0, 0))
            title.save(out / f"{rid}_storey_{k + 1}.png")
    # a section through the stair core of the first building, along the flights
    pl = r["plans"][CFG["buildings"][1]]
    s = pl.shell
    c0, c1 = pl.core.cell(0, 0), pl.core.cell(5, 0)
    y0, y1 = s.gb - 2, int(s.roof.max()) + 3
    if c0[1] == c1[1]:                                         # flights along x: cut at this z
        line = G[s.x0 - ox:s.x0 - ox + s.F.shape[0], c0[1] + s.z0 - oz, y0:y1]
        axis = f"z = {c0[1] + s.z0}, x {s.x0}..{s.x0 + s.F.shape[0]}"
    else:
        line = G[c0[0] + s.x0 - ox, s.z0 - oz:s.z0 - oz + s.F.shape[1], y0:y1]
        axis = f"x = {c0[0] + s.x0}, z {s.z0}..{s.z0 + s.F.shape[1]}"
    img = np.where((line == 0)[..., None], (215, 230, 245), cols[line]).astype(np.uint8).transpose(1, 0, 2)[::-1]
    im = Image.fromarray(img).resize((img.shape[1] * sc, img.shape[0] * sc), Image.NEAREST)
    title = Image.new("RGB", (im.width, im.height + 14), (255, 255, 255))
    title.paste(im, (0, 14))
    ImageDraw.Draw(title).text((2, 1), f"{ascii_(pl.address)} section through the stairs, {axis}, y {y0}..{y1}", fill=(0, 0, 0))
    title.save(out / f"{pl.shell.reg_id}_section.png")
    print("images in", out)


def main():
    G0, states = base("--rebuild" in sys.argv)
    r = run(G0, states)
    assert not r["notes"], f"buildings not fitted out: {r['notes']}"
    print(f"built ok: {len(r['plans'])} buildings")
    check_area(r)
    villager = check_walk(r)
    check_beds(r, villager)
    check_mobs(r, villager)
    check_yard(r, villager)
    counts(r)
    check_tiles(G0, states, r)
    if "--images" in sys.argv:
        images(r)
    print("all ok")


if __name__ == "__main__":
    main()
