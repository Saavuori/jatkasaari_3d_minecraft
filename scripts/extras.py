"""Block entities and mobs that a feature hands to the build (sign texts, chest contents, villagers).

A feature appends to two lists in its ctx; build.py writes them with the blocks:

    ctx["block_entities"].append(extras.sign(x, y, z, front=["Länsisatamankatu 37", "A"]))
    ctx["entities"].append(extras.villager(x + 0.5, y, z + 0.5, "farmer", tags=["living"]))

Coordinates are WORLD coordinates (grid cell + config.GX0 / GZ0), not grid cells. Every item is a plain
dict; values may be Python values or nbtlib tags (see to_nbt for how Python values are typed). The helpers
below give the common ones with the right types.

Format: the region writer (mca.py) writes chunks of Minecraft 1.21 (DataVersion 3953) and the server
upgrades them when it first loads them. So everything here is the 1.21.0 format, not the newest one:
  - text (sign lines, book pages, CustomName) is a JSON string such as '{"text":"Hello"}'
    (from 1.21.5 on it is an NBT compound: the data fixer converts it);
  - items are {id, count} with an int count, containers add Slot;
  - furnaces use BurnTime / CookTime / CookTimeTotal;
  - a villager's job is VillagerData {profession, type, level}.

Tiles: a feature runs in every tile whose grid holds it and must give the same items in each (like its
blocks). build.py keeps an item only in the tile whose core holds its position, so nothing is written twice.
"""
import hashlib
import json

import nbtlib
from nbtlib import Byte, Compound, Double, Float, Int, IntArray, List, Short, String

import mca

# ---------------------------------------------------------------- Python values -> NBT
_FLOAT_LISTS = {"Rotation"}                  # lists of floats (everything else with floats: doubles)


def to_nbt(v, key=None):
    """Python value -> nbtlib tag. bool -> Byte, int -> Int, float -> Double, str -> String, dict ->
    Compound, list -> List (of one type). nbtlib tags pass through, so a helper or a feature can force
    another type (Short(200), Long(...), IntArray([...]))."""
    if isinstance(v, nbtlib.tag.Base):
        if isinstance(v, Compound):
            return Compound({k: to_nbt(x, k) for k, x in v.items()})
        return v
    if isinstance(v, bool):
        return Byte(int(v))
    if isinstance(v, int):
        return Int(v)
    if isinstance(v, float):
        return Double(v)
    if isinstance(v, str):
        return String(v)
    if isinstance(v, dict):
        return Compound({str(k): to_nbt(x, k) for k, x in v.items()})
    if isinstance(v, (list, tuple)):
        items = [to_nbt(x) for x in v]
        if key in _FLOAT_LISTS:
            return List[Float]([Float(float(x)) for x in v])
        if not items:
            return List([])
        return List[type(items[0])](items)
    raise TypeError(f"cannot write {type(v).__name__} as NBT: {v!r}")


def to_snbt(item):
    """One item as a string (what build.py passes to its writer processes and check.py compares)."""
    return nbtlib.serialize_tag(to_nbt(item), compact=True)


def from_snbt(s):
    return nbtlib.parse_nbt(s)


def text(s, **style):
    """A text component in the 1.21.0 form: a JSON string."""
    return json.dumps({"text": str(s), **style}, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- block entities
def block_entity(x, y, z, bid, **fields):
    """Any block entity. bid like "bed" or "minecraft:bell"; fields are its NBT fields."""
    bid = bid if ":" in bid else "minecraft:" + bid
    return {"id": bid, "x": int(x), "y": int(y), "z": int(z), "keepPacked": False, **fields}


def _side(lines, color, glowing):
    lines = [str(l) for l in (list(lines or []) + [""] * 4)[:4]]
    return {"messages": List[String]([String(text(l)) for l in lines]), "color": color,
            "has_glowing_text": bool(glowing)}


def sign(x, y, z, front=(), back=(), color="black", glowing=False, waxed=True, hanging=False):
    """Text of a sign block at x, y, z (place the oak_sign / oak_wall_sign block yourself). Up to 4 lines
    a side, about 15 characters each. waxed: players cannot edit it."""
    return block_entity(x, y, z, "hanging_sign" if hanging else "sign", front_text=_side(front, color, glowing),
                        back_text=_side(back, color, glowing), is_waxed=bool(waxed))


def item(iid, count=1, slot=None, components=None):
    """An item stack: {id, count} (+ Slot inside a container, + components)."""
    it = {"id": iid if ":" in iid else "minecraft:" + iid, "count": int(count)}
    if slot is not None:
        it["Slot"] = Byte(slot)
    if components:
        it["components"] = components
    return it


def container(x, y, z, bid="chest", items=(), loot_table=None, seed=None, name=None):
    """Chest, barrel, dispenser, hopper ...: items is a list of (id, count) filling the slots in order, or
    of (id, count, slot). loot_table (e.g. "minecraft:chests/village/village_plains_house") fills it when a
    player first opens it instead (then leave items empty)."""
    f = {}
    if loot_table:
        f["LootTable"] = loot_table
        if seed is not None:
            f["LootTableSeed"] = nbtlib.Long(seed)
    else:
        f["Items"] = List[Compound]([to_nbt(item(i[0], i[1], i[2] if len(i) > 2 else k))
                                     for k, i in enumerate(items)])
    if name:
        f["CustomName"] = text(name)
    return block_entity(x, y, z, bid, **f)


def furnace(x, y, z, bid="furnace", input=None, fuel=None, output=None):
    """Furnace, smoker or blast furnace. input / fuel / output: (id, count) or None. Not lit."""
    items = [to_nbt(item(s[0], s[1], k)) for k, s in enumerate((input, fuel, output)) if s]
    return block_entity(x, y, z, bid, Items=List[Compound](items), BurnTime=Short(0), CookTime=Short(0),
                        CookTimeTotal=Short(200 if bid.endswith("furnace") and "blast" not in bid else 100))


def book(title, pages, author="Taloyhtiö"):
    """A written book item. pages: list of strings (about 14 lines of 19 characters each)."""
    content = {"title": {"raw": str(title)[:32]}, "author": author, "generation": 0, "resolved": True,
               "pages": List[Compound]([Compound({"raw": String(text(p))}) for p in pages])}
    return item("written_book", 1, components={"minecraft:written_book_content": content})


def lectern(x, y, z, title, pages, author="Taloyhtiö"):
    """A lectern holding a written book (the lectern block needs has_book=true)."""
    return block_entity(x, y, z, "lectern", Book=book(title, pages, author), Page=0)


# ---------------------------------------------------------------- mobs
def uuid_for(*key):
    """A stable UUID (4 ints) from a key, so a rebuild writes the same bytes and never duplicates a mob."""
    h = hashlib.sha256(repr(key).encode()).digest()
    v = [int.from_bytes(h[i * 4:i * 4 + 4], "big", signed=True) for i in range(4)]
    return IntArray(v)


def mob(eid, x, y, z, yaw=0.0, tags=(), persistent=True, **fields):
    """Any mob. x, y, z: feet position in world blocks (x + 0.5, z + 0.5 = middle of a block)."""
    eid = eid if ":" in eid else "minecraft:" + eid
    e = {"id": eid, "Pos": [float(x), float(y), float(z)], "Motion": [0.0, 0.0, 0.0],
         "Rotation": [float(yaw), 0.0], "OnGround": True, "PersistenceRequired": bool(persistent),
         "UUID": uuid_for(eid, round(float(x), 3), round(float(y), 3), round(float(z), 3), tuple(tags))}
    if tags:
        e["Tags"] = List[String]([String(t) for t in tags])
    e.update(fields)
    return e


PROFESSIONS = ("none", "armorer", "butcher", "cartographer", "cleric", "farmer", "fisherman", "fletcher",
               "leatherworker", "librarian", "mason", "nitwit", "shepherd", "toolsmith", "weaponsmith")
# the workstation block that gives (and keeps) each job
WORKSTATIONS = {"armorer": "blast_furnace", "butcher": "smoker", "cartographer": "cartography_table",
                "cleric": "brewing_stand", "farmer": "composter", "fisherman": "barrel",
                "fletcher": "fletching_table", "leatherworker": "cauldron", "librarian": "lectern",
                "mason": "stonecutter", "shepherd": "loom", "toolsmith": "smithing_table",
                "weaponsmith": "grindstone"}


def villager(x, y, z, profession="none", vtype="plains", level=1, xp=1, yaw=0.0, tags=(), **fields):
    """A villager with a job. A villager with a job but no workstation in mind loses the job only while
    its Xp is 0 and its level is 1, so the default Xp of 1 keeps the job until it has found the
    workstation. It then offers its level's trades (level 1 = the full novice set, and it can level up)."""
    if profession not in PROFESSIONS:
        raise ValueError(f"unknown villager profession {profession!r}")
    return mob("villager", x, y, z, yaw, tags,
               VillagerData={"profession": "minecraft:" + profession, "type": "minecraft:" + vtype,
                             "level": int(level)},
               Xp=int(xp if profession not in ("none", "nitwit") else 0), **fields)


def cat(x, y, z, variant="tabby", yaw=0.0, tags=(), **fields):
    """A stray cat that stays (PersistenceRequired). variant: tabby, black, red, siamese, british_shorthair,
    calico, persian, ragdoll, white, jellie, all_black."""
    return mob("cat", x, y, z, yaw, tags, variant="minecraft:" + variant, **fields)


# ---------------------------------------------------------------- build.py side
def position(item):
    """World block (x, y, z) an item belongs to: a block entity's block, a mob's feet block."""
    if "Pos" in item:
        import math
        return tuple(int(math.floor(float(v))) for v in item["Pos"])
    return int(item["x"]), int(item["y"]), int(item["z"])


def in_core(items, core):
    """The items whose block lies in the tile core (x0, z0, x1, z1): the tile that writes them."""
    x0, z0, x1, z1 = core
    return [it for it in items if x0 <= position(it)[0] < x1 and z0 <= position(it)[2] < z1]


def by_region(items):
    """{(rx, rz): [SNBT, ...]} in a stable order (y, z, x, then text), ready for the writer processes."""
    out = {}
    for it in items:
        x, y, z = position(it)
        out.setdefault((x >> 9, z >> 9), []).append(((y, z, x), to_snbt(it)))
    return {r: [s for _, s in sorted(v)] for r, v in out.items()}


def by_chunk(snbt_list):
    """SNBT strings of one region -> {(cx, cz): [Compound, ...]} for mca.write_region / write_entities."""
    out = {}
    for s in snbt_list:
        tag = from_snbt(s)
        x, _, z = position(tag)
        out.setdefault((x >> 4, z >> 4), []).append(tag)
    return out


assert mca.DATA_VERSION == 3953, "extras.py writes the 1.21.0 formats: review every helper before changing DATA_VERSION"
