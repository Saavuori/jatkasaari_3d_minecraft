"""Read blocks back from the generated region files (out/region), for spot checks.

    python scripts/probe.py x y z [x y z ...]        # block state at each world position
    python scripts/probe.py --column x z             # top non-air block of a column
    python scripts/probe.py --be x y z [x y z ...]   # block state and block entity (sign text, chest ...) there
    python scripts/probe.py --entities x0 z0 x1 z1   # mobs written at build time in the box (out/entities)

HMC_OUT=DIR reads DIR/region and DIR/entities instead of out/ (a scratch build).
"""
import io
import math
import struct
import sys
import zlib

import nbtlib
import numpy as np

import config as C

_cache = {}


def chunk(cx, cz, kind="region"):
    """The chunk's NBT from out/<kind>/r.X.Z.mca (kind: region or entities), None if it is not there."""
    key = (cx, cz, kind)
    if key not in _cache:
        rx, rz = cx >> 5, cz >> 5
        path = C.OUT / kind / f"r.{rx}.{rz}.mca"
        if kind != "region" and not path.exists():
            return None
        with open(path, "rb") as f:
            data = f.read()
        i = (cx & 31) + (cz & 31) * 32
        loc = struct.unpack(">I", data[i * 4:i * 4 + 4])[0]
        if loc == 0:
            _cache[key] = None
            return None
        off = (loc >> 8) * 4096
        length, comp = struct.unpack(">IB", data[off:off + 5])
        raw = zlib.decompress(data[off + 5:off + 4 + length])
        _cache[key] = nbtlib.File.parse(io.BytesIO(raw))
    return _cache[key]


def block_entity(x, y, z):
    """The block entity compound at a world position, or None."""
    for be in chunk(x >> 4, z >> 4)["block_entities"]:
        if (int(be["x"]), int(be["y"]), int(be["z"])) == (x, y, z):
            return be
    return None


def entities(x0, z0, x1, z1):
    """Mobs whose position lies in the world box x0..x1, z0..z1 (inclusive), from out/entities."""
    out = []
    for cx in range(x0 >> 4, (x1 >> 4) + 1):
        for cz in range(z0 >> 4, (z1 >> 4) + 1):
            ch = chunk(cx, cz, "entities")
            for e in (ch["Entities"] if ch is not None else []):
                px, _, pz = (float(v) for v in e["Pos"])
                if x0 <= px <= x1 + 1 and z0 <= pz <= z1 + 1:
                    out.append(e)
    return out


def block(x, y, z):
    ch = chunk(x >> 4, z >> 4)
    for sec in ch["sections"]:
        if int(sec["Y"]) == y >> 4:
            bs = sec["block_states"]
            pal = bs["palette"]
            if "data" not in bs:
                idx = 0
            else:
                bits = max(4, math.ceil(math.log2(len(pal))))
                per = 64 // bits
                n = ((y & 15) * 16 + (z & 15)) * 16 + (x & 15)
                word = int(bs["data"][n // per]) & ((1 << 64) - 1)
                idx = (word >> ((n % per) * bits)) & ((1 << bits) - 1)
            p = pal[idx]
            props = p.get("Properties")
            s = str(p["Name"])
            if props:
                s += "[" + ",".join(f"{k}={v}" for k, v in sorted(props.items())) + "]"
            return s
    return "minecraft:air"


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--column":
        x, z = int(a[1]), int(a[2])
        for y in range(255, -1, -1):
            b = block(x, y, z)
            if b != "minecraft:air":
                print(x, y, z, b)
                break
    elif a and a[0] == "--be":
        v = list(map(int, a[1:]))
        for i in range(0, len(v), 3):
            be = block_entity(*v[i:i + 3])
            print(*v[i:i + 3], block(*v[i:i + 3]))
            print("   ", nbtlib.serialize_tag(be, compact=True) if be is not None else "(no block entity)")
    elif a and a[0] == "--entities":
        found = entities(*map(int, a[1:5]))
        for e in found:
            print(" ".join(f"{float(v):.2f}" for v in e["Pos"]), str(e["id"]))
            print("   ", nbtlib.serialize_tag(e, compact=True))
        print(len(found), "mob(s)")
    else:
        v = list(map(int, a))
        for i in range(0, len(v), 3):
            print(*v[i:i + 3], block(*v[i:i + 3]))
