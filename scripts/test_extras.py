"""Tests for block entities, build-time mobs and the walk helper (extras.py, mca.py, probe.py, walk.py).

    .venv/Scripts/python scripts/test_extras.py

Writes one small region and its entity file into a temporary folder and reads them back with nbtlib.
"""
import json
import sys
import tempfile
from pathlib import Path

import nbtlib
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C          # noqa: E402
import extras               # noqa: E402
import mca                  # noqa: E402
import probe                # noqa: E402
import walk                 # noqa: E402
from blocks import BLOCK_DTYPE, Palette    # noqa: E402


def test_region_roundtrip():
    P = Palette()
    for s in ("stone", "bedrock"):
        P(s)
    G = np.zeros((512, 512, 96), BLOCK_DTYPE)
    G[:, :, :64] = P("stone")
    rx, rz = 1, 2
    wx, wz = rx * 512 + 37, rz * 512 + 300                 # a spot in the region, world coordinates
    lx, lz = 37, 300
    G[lx, lz, 64] = P("oak_sign[rotation=8,waterlogged=false]")
    G[lx + 1, lz, 64] = P("chest[facing=north,type=single,waterlogged=false]")
    G[lx + 2, lz, 64] = P("lectern[facing=north,has_book=true,powered=false]")
    G[lx + 3, lz, 64] = P("furnace[facing=north,lit=false]")
    G[lx + 20, lz, 64] = P("barrel[facing=up,open=false]")  # next chunk
    bes = [extras.sign(wx, 64, wz, front=["Länsisatamankatu 37", 'A "1"'], back=["takana"]),
           extras.container(wx + 1, 64, wz, "chest", [("bread", 6), ("potato", 12, 5)]),
           extras.lectern(wx + 2, 64, wz, "Asunnot", ["A 1 vapaa\nA 2 varattu", "sivu 2"]),
           extras.furnace(wx + 3, 64, wz, fuel=("coal", 4)),
           extras.container(wx + 20, 64, wz, "barrel", loot_table="minecraft:chests/village/village_plains_house"),
           {"id": "minecraft:bed", "x": wx, "y": 70, "z": wz + 600}]      # outside the tile core below
    ents = [extras.villager(wx + 0.5, 65, wz + 2.5, "farmer", tags=["living", "living_b1"]),
            extras.villager(wx + 1.5, 65, wz + 2.5, "nitwit"),
            extras.cat(wx + 40.5, 65, wz + 2.5, "black", tags=["living"]),
            extras.mob("armor_stand", wx + 0.5, 65, wz + 4.5, Invisible=True),
            {"id": "minecraft:pig", "Pos": [wx + 0.5, 65.0, wz + 5.5], "Rotation": [90, 0]}]   # plain dict
    core = (rx * 512, rz * 512, rx * 512 + 512, rz * 512 + 512)
    kept = extras.in_core(bes, core)
    assert len(kept) == 5, "the block entity outside the core must be dropped"
    b, e = extras.by_region(kept), extras.by_region(extras.in_core(ents, core))
    assert set(b) == {(rx, rz)} and set(e) == {(rx, rz)}
    # the lists survive pickling as strings (they go to writer processes)
    b2 = json.loads(json.dumps(b[(rx, rz)]))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        (out / "region").mkdir()
        (out / "entities").mkdir()
        mca.write_region(out / "region" / f"r.{rx}.{rz}.mca", rx, rz, G, 0, P.states, extras.by_chunk(b2))
        mca.write_entities(out / "entities" / f"r.{rx}.{rz}.mca", rx, rz, extras.by_chunk(e[(rx, rz)]))
        first = (out / "entities" / f"r.{rx}.{rz}.mca").read_bytes()
        mca.write_entities(out / "entities" / f"r.{rx}.{rz}.mca", rx, rz, extras.by_chunk(e[(rx, rz)]))
        assert first == (out / "entities" / f"r.{rx}.{rz}.mca").read_bytes(), "entity file bytes must be stable"
        C.OUT = out
        probe._cache.clear()
        # ---- blocks and block entities
        ch = probe.chunk(wx >> 4, wz >> 4)
        assert int(ch["DataVersion"]) == mca.DATA_VERSION == 3953
        assert len(ch["block_entities"]) == 4
        assert probe.block(wx, 64, wz).startswith("minecraft:oak_sign")
        s = probe.block_entity(wx, 64, wz)
        assert s["id"] == "minecraft:sign" and int(s["is_waxed"]) == 1
        assert isinstance(s["x"], nbtlib.Int) and isinstance(s["is_waxed"], nbtlib.Byte)
        msgs = [json.loads(m) for m in s["front_text"]["messages"]]
        assert len(msgs) == 4 and msgs[0] == {"text": "Länsisatamankatu 37"} and msgs[1] == {"text": 'A "1"'}
        assert msgs[3] == {"text": ""} and s["front_text"]["color"] == "black"
        assert json.loads(s["back_text"]["messages"][0]) == {"text": "takana"}
        c = probe.block_entity(wx + 1, 64, wz)
        assert c["id"] == "minecraft:chest"
        items = {int(i["Slot"]): (str(i["id"]), int(i["count"])) for i in c["Items"]}
        assert items == {0: ("minecraft:bread", 6), 5: ("minecraft:potato", 12)}
        assert isinstance(c["Items"][0]["Slot"], nbtlib.Byte) and isinstance(c["Items"][0]["count"], nbtlib.Int)
        le = probe.block_entity(wx + 2, 64, wz)
        book = le["Book"]
        assert book["id"] == "minecraft:written_book" and int(le["Page"]) == 0
        content = book["components"]["minecraft:written_book_content"]
        assert content["title"]["raw"] == "Asunnot" and len(content["pages"]) == 2
        assert json.loads(content["pages"][0]["raw"])["text"].startswith("A 1 vapaa\n")
        f = probe.block_entity(wx + 3, 64, wz)
        assert int(f["Items"][0]["Slot"]) == 1 and isinstance(f["BurnTime"], nbtlib.Short)
        ba = probe.block_entity(wx + 20, 64, wz)
        assert ba["LootTable"] == "minecraft:chests/village/village_plains_house" and "Items" not in ba
        assert probe.block_entity(wx + 5, 64, wz) is None
        # ---- mobs
        ech = probe.chunk(wx >> 4, wz >> 4, "entities")
        assert int(ech["DataVersion"]) == 3953 and list(ech["Position"]) == [wx >> 4, wz >> 4]
        assert isinstance(ech["Position"], nbtlib.IntArray)
        found = probe.entities(wx, wz, wx + 2, wz + 8)
        assert sorted(str(m["id"]) for m in found) == ["minecraft:armor_stand", "minecraft:pig",
                                                       "minecraft:villager", "minecraft:villager"]
        v = [m for m in found if m["id"] == "minecraft:villager" and "Tags" in m][0]
        assert v["VillagerData"]["profession"] == "minecraft:farmer" and int(v["VillagerData"]["level"]) == 1
        assert int(v["Xp"]) == 1 and int(v["PersistenceRequired"]) == 1
        assert list(v["Tags"]) == ["living", "living_b1"]
        assert isinstance(v["Pos"][0], nbtlib.Double) and isinstance(v["Rotation"][0], nbtlib.Float)
        assert isinstance(v["UUID"], nbtlib.IntArray) and len(v["UUID"]) == 4
        nit = [m for m in found if m["id"] == "minecraft:villager" and "Tags" not in m][0]
        assert int(nit["Xp"]) == 0
        pig = [m for m in found if m["id"] == "minecraft:pig"][0]
        assert isinstance(pig["Rotation"][0], nbtlib.Float) and isinstance(pig["Pos"][1], nbtlib.Double)
        cats = probe.entities(wx + 40, wz, wx + 41, wz + 4)
        assert len(cats) == 1 and cats[0]["variant"] == "minecraft:black"
        assert probe.chunk((wx >> 4) + 5, wz >> 4, "entities") is None      # chunks without mobs are absent
    assert extras.uuid_for("a", 1) == extras.uuid_for("a", 1) != extras.uuid_for("a", 2)
    print("region round trip ok")


def test_walk():
    P = Palette()
    G = np.zeros((20, 8, 16), BLOCK_DTYPE)
    G[:, :, 0] = P("stone")                                  # floor: feet at y 1
    st = "oak_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"
    # a stair flight up to a platform at y 3 (feet 4): x 5, 6, 7 then platform x 8..12
    for i, x in enumerate((5, 6, 7)):
        G[x, 2, 1 + i] = P(st)
        G[x, 2, 1:1 + i] = P("stone")
    G[8:13, 1:4, 3] = P("stone")
    G[12, 2, 4] = P("oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
    # a walled room at x 15..18 with a wooden door at x 14, and one behind an iron door
    G[14, :, 1:4] = P("stone")
    G[14, 5, 1] = P("oak_door[facing=east,half=lower,hinge=left,open=false,powered=false]")
    G[14, 5, 2] = P("oak_door[facing=east,half=upper,hinge=left,open=false,powered=false]")
    G[16, 5, 1] = P("white_bed[facing=east,occupied=false,part=foot]")
    G[17, 5, 1] = P("white_bed[facing=east,occupied=false,part=head]")
    G[2, 6, 1:3] = P("stone")                                # a 2-high step: not climbable
    G[2, 5, 1] = P("smooth_stone_slab[type=bottom,waterlogged=false]")
    w = walk.Walk(G, P.states, step_up=0.5)                  # no jumping
    seen = w.flood((1, 2, 1))
    assert (10, 2, 4) in seen, "stairs lead up to the platform"
    assert (2, 5, 1) in seen and (2, 6, 3) not in seen
    assert (15, 5, 1) in seen, "a wooden door is passable"
    assert (12, 2, 5) not in seen and (13, 2, 1) in seen
    assert w.unreachable((1, 2, 1), [(16, 5, 1)], near=True) == []      # the bed has a free block beside it
    assert w.unreachable((1, 2, 1), [(10, 2, 4), (2, 6, 3)]) == [(2, 6, 3)]
    G2 = G.copy()
    G2[5:8, 2, :] = 0
    G2[5:8, 2, 0] = P("stone")
    G2[7, 1:4, 1] = P("stone")                                # a one-block step instead of stairs
    G2[8:13, 1:4, 1:3] = P("stone")
    assert (10, 2, 4) not in walk.Walk(G2, P.states, step_up=0.5).flood((1, 2, 1))
    # (7,2) top at feet 2, platform feet 4: two blocks up is too much even with a jump
    assert (10, 2, 4) not in walk.Walk(G2, P.states, step_up=1.0).flood((1, 2, 1))
    G2[7, 1:4, 2] = P("stone")
    G2[6, 1:4, 1] = P("stone")                                # steps of one block: a villager jumps them
    assert (10, 2, 4) in walk.Walk(G2, P.states, step_up=1.0).flood((1, 2, 1))
    G3 = G.copy()
    G3[14, 5, 1] = P("iron_door[facing=east,half=lower,hinge=left,open=false,powered=false]")
    G3[14, 5, 2] = P("iron_door[facing=east,half=upper,hinge=left,open=false,powered=false]")
    assert (15, 5, 1) not in walk.Walk(G3, P.states).flood((1, 2, 1)), "an iron door is closed to villagers"
    # world coordinates through origin
    w4 = walk.Walk(G, P.states, origin=(1000, 2000, 60))
    assert (1010, 2002, 64) in w4.flood((1001, 2002, 61))
    print("walk ok")


if __name__ == "__main__":
    test_region_roundtrip()
    test_walk()
    print("all ok")
