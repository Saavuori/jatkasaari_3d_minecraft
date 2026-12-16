"""Read back region files written by mca.py and compare them block by block.

    python scripts/region_tool.py diff A.mca B.mca          # count differing blocks (by state name)
    python scripts/region_tool.py diffdir DIR_A DIR_B       # every r.*.mca present in both
    python scripts/region_tool.py block FILE.mca X Y Z      # the state at world X, Y, Z

Only understands what mca.py writes (sections with a palette and non-spanning packed longs).
"""
import io
import math
import struct
import sys
import zlib
from pathlib import Path

import nbtlib
import numpy as np


def _state_name(c):
    name = str(c["Name"])
    props = c.get("Properties")
    if props:
        name += "[" + ",".join(f"{k}={v}" for k, v in sorted(props.items())) + "]"
    return name


def _unpack(longs, bits, n=4096):
    per = 64 // bits
    vals = np.asarray(longs, dtype=np.int64).view(np.uint64)
    shifts = np.arange(per, dtype=np.uint64) * np.uint64(bits)
    mask = np.uint64((1 << bits) - 1)
    out = ((vals[:, None] >> shifts[None, :]) & mask).reshape(-1)[:n]
    return out.astype(np.int64)


def read_chunks(path, want=None):
    """Yield (cx, cz, {section_y: (names list, ids[4096] indexed y*256 + z*16 + x)}).

    want(cx, cz) -> bool, if given, skips other chunks before they are unpacked (cx, cz from the file name)."""
    data = Path(path).read_bytes()
    rx, rz = (int(v) for v in Path(path).name.split(".")[1:3])
    for i in range(1024):
        if want is not None and not want(rx * 32 + i % 32, rz * 32 + i // 32):
            continue
        loc = struct.unpack(">I", data[i * 4:i * 4 + 4])[0]
        off, cnt = loc >> 8, loc & 0xFF
        if not off:
            continue
        length, comp = struct.unpack(">IB", data[off * 4096:off * 4096 + 5])
        raw = zlib.decompress(data[off * 4096 + 5:off * 4096 + 4 + length])
        nb = nbtlib.File.parse(io.BytesIO(raw))
        secs = {}
        for s in nb["sections"]:
            bs = s["block_states"]
            names = [_state_name(c) for c in bs["palette"]]
            if "data" in bs:
                bits = max(4, math.ceil(math.log2(len(names))))
                ids = _unpack(bs["data"], bits)
            else:
                ids = np.zeros(4096, np.int64)
            secs[int(s["Y"])] = (names, ids)
        yield int(nb["xPos"]), int(nb["zPos"]), secs


def diff(a, b, show=5):
    ca = {(x, z): s for x, z, s in read_chunks(a)}
    cb = {(x, z): s for x, z, s in read_chunks(b)}
    n_diff, examples = 0, []
    for key in sorted(set(ca) | set(cb)):
        sa, sb = ca.get(key, {}), cb.get(key, {})
        for y in sorted(set(sa) | set(sb)):
            na = np.array(sa[y][0], object)[sa[y][1]] if y in sa else np.full(4096, "minecraft:air", object)
            nbb = np.array(sb[y][0], object)[sb[y][1]] if y in sb else np.full(4096, "minecraft:air", object)
            d = np.nonzero(na != nbb)[0]
            n_diff += len(d)
            for k in d[:max(0, show - len(examples))]:
                yy, zz, xx = k // 256, (k // 16) % 16, k % 16
                examples.append(((key[0] * 16 + xx, y * 16 + yy, key[1] * 16 + zz), na[k], nbb[k]))
    return n_diff, examples


def main():
    cmd = sys.argv[1]
    if cmd == "diff":
        n, ex = diff(sys.argv[2], sys.argv[3])
        print(n, "blocks differ", *ex, sep="\n  ")
    elif cmd == "diffdir":
        A, B = Path(sys.argv[2]), Path(sys.argv[3])
        total = 0
        for fa in sorted(A.glob("r.*.mca")):
            fb = B / fa.name
            if fb.exists():
                n, ex = diff(fa, fb)
                total += n
                print(fa.name, n, "blocks differ", *ex[:3], sep="  ")
        print("total", total)
    elif cmd == "block":
        x, y, z = (int(v) for v in sys.argv[3:6])
        for cx, cz, secs in read_chunks(sys.argv[2]):
            if cx == x // 16 and cz == z // 16:
                names, ids = secs[y // 16]
                print(names[ids[(y % 16) * 256 + (z % 16) * 16 + (x % 16)]])


if __name__ == "__main__":
    main()
