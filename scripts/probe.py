"""Read blocks back from the generated region files (out/region), for spot checks.

    python scripts/probe.py x y z [x y z ...]        # block state at each world position
    python scripts/probe.py --column x z             # top non-air block of a column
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


def chunk(cx, cz):
    key = (cx, cz)
    if key not in _cache:
        rx, rz = cx >> 5, cz >> 5
        with open(C.OUT / "region" / f"r.{rx}.{rz}.mca", "rb") as f:
            data = f.read()
        i = (cx & 31) + (cz & 31) * 32
        loc = struct.unpack(">I", data[i * 4:i * 4 + 4])[0]
        off = (loc >> 8) * 4096
        length, comp = struct.unpack(">IB", data[off:off + 5])
        raw = zlib.decompress(data[off + 5:off + 4 + length])
        _cache[key] = nbtlib.File.parse(io.BytesIO(raw))
    return _cache[key]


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
    else:
        v = list(map(int, a))
        for i in range(0, len(v), 3):
            print(*v[i:i + 3], block(*v[i:i + 3]))
