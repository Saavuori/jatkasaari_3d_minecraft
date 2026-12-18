"""Minimal Anvil region writer (chunk format of Minecraft 1.21, DataVersion 3953).

Paper upgrades the chunks to the running version when it first loads them.
Grid layout: grid[x, z, y] (uint16 palette indices) for one 512x512 region, y index 0 = world y Y0.
Everything below Y0 is filled with stone (bedrock at -64).

Block entities (sign texts, chest contents ...) go into the chunk's "block_entities" list and mobs into a
second region file, entities/r.X.Z.mca, whose chunks are {DataVersion, Position, Entities}. Both are
written in the formats of DATA_VERSION (see scripts/extras.py for the fields), so the server's
data fixer upgrades them together with the blocks.
"""
import io
import math
import struct
import zlib

import nbtlib
import numpy as np
from nbtlib import Byte, Compound, Int, IntArray, List, Long, LongArray, String

DATA_VERSION = 3953
MIN_SECTION, MAX_SECTION = -4, 19  # y -64 .. 319


def parse_state(state):
    if "[" in state:
        name, props = state[:-1].split("[", 1)
        props = dict(p.split("=") for p in props.split(","))
    else:
        name, props = state, {}
    c = Compound({"Name": String(name)})
    if props:
        c["Properties"] = Compound({k: String(v) for k, v in props.items()})
    return c


def pack(indices, bits):
    """Pack 4096 indices into longs (no spanning across longs)."""
    per = 64 // bits
    n = math.ceil(4096 / per)
    vals = np.zeros(n * per, dtype=np.uint64)
    vals[:4096] = indices.astype(np.uint64)
    vals = vals.reshape(n, per)
    shifts = (np.arange(per, dtype=np.uint64) * np.uint64(bits))
    longs = np.bitwise_or.reduce(vals << shifts, axis=1)
    return longs.view(np.int64)


def section_nbt(y, block_ids, states_nbt, names, biome="minecraft:plains"):
    """block_ids: (16,16,16) array indexed [y, z, x] of global palette ids.
    The section palette is sorted by state name, so a region file's bytes depend only on its blocks,
    not on the order in which a run happened to meet the states (makes changed regions detectable)."""
    flat = block_ids.reshape(-1)
    uniq, inv = np.unique(flat, return_inverse=True)
    perm = sorted(range(len(uniq)), key=lambda i: names[uniq[i]])
    rank = np.empty(len(uniq), np.int64)
    rank[perm] = np.arange(len(uniq))
    inv = rank[inv.reshape(-1)]
    uniq = uniq[perm]
    bs = Compound({"palette": List[Compound]([states_nbt[u] for u in uniq])})
    if len(uniq) > 1:
        bits = max(4, math.ceil(math.log2(len(uniq))))
        bs["data"] = LongArray(pack(inv, bits))
    return Compound({
        "Y": Byte(y),
        "block_states": bs,
        "biomes": Compound({"palette": List[String]([String(biome)])}),
    })


def chunk_nbt(cx, cz, column, y0, states_nbt, stone_id, bedrock_id, names):
    """column: (16,16,H) indexed [x, z, y-y0]."""
    H = column.shape[2]
    sections = []
    for sy in range(MIN_SECTION, MAX_SECTION + 1):
        ylo = sy * 16
        sec = np.zeros((16, 16, 16), dtype=np.uint16)  # [y, z, x]
        for dy in range(16):
            wy = ylo + dy
            if wy < y0:
                sec[dy] = bedrock_id if wy == -64 else stone_id
            elif wy - y0 < H:
                sec[dy] = column[:, :, wy - y0].T
        sections.append(section_nbt(sy, sec, states_nbt, names))
    return Compound({
        "DataVersion": Int(DATA_VERSION), "xPos": Int(cx), "zPos": Int(cz), "yPos": Int(MIN_SECTION),
        "Status": String("minecraft:full"), "LastUpdate": Long(0), "InhabitedTime": Long(0),
        "isLightOn": Byte(0), "sections": List[Compound](sections),
        "block_entities": List[Compound]([]), "block_ticks": List[Compound]([]),
        "fluid_ticks": List[Compound]([]),
        "structures": Compound({"References": Compound({}), "starts": Compound({})}),
        "Heightmaps": Compound({}),
    })


def _region_file(path, chunks):
    """Write an Anvil region file. chunks: {(local x, local z): NBT compound}; other chunks stay absent."""
    locations = bytearray(4096)
    timestamps = bytearray(4096)
    body = bytearray()
    sector = 2
    for lz in range(32):
        for lx in range(32):
            nb = chunks.get((lx, lz))
            if nb is None:
                continue
            buf = io.BytesIO()
            nbtlib.File(nb).write(buf)
            data = zlib.compress(buf.getvalue())
            payload = struct.pack(">IB", len(data) + 1, 2) + data
            payload += b"\0" * ((-len(payload)) % 4096)
            n_sectors = len(payload) // 4096
            i = lx + lz * 32
            locations[i * 4:i * 4 + 4] = struct.pack(">I", (sector << 8) | n_sectors)
            body += payload
            sector += n_sectors
    with open(path, "wb") as f:
        f.write(locations)
        f.write(timestamps)
        f.write(body)


def write_entities(path, rx, rz, entities):
    """Entity region file for region (rx, rz). entities: {(cx, cz): [entity compound, ...]} (world chunk
    coordinates, each entity already complete: id, Pos, UUID ...). Chunks without mobs are left out."""
    chunks = {}
    for (cx, cz), ents in entities.items():
        if not ents:
            continue
        if (cx >> 5, cz >> 5) != (rx, rz):
            raise ValueError(f"entity chunk {cx},{cz} is not in region {rx},{rz}")
        chunks[(cx & 31, cz & 31)] = Compound({
            "DataVersion": Int(DATA_VERSION), "Position": IntArray([cx, cz]),
            "Entities": List[Compound](ents)})
    _region_file(path, chunks)


def write_region(path, rx, rz, grid, y0, states, block_entities=None):
    """grid: (512,512,H) uint16 indexed [x, z, y-y0] for region (rx, rz).
    block_entities: {(cx, cz): [block entity compound with id, x, y, z (world) ...]}."""
    states_nbt = [parse_state(s) for s in states]
    stone_id = states.index("minecraft:stone")
    bedrock_id = states.index("minecraft:bedrock")
    block_entities = block_entities or {}
    locations = bytearray(4096)
    timestamps = bytearray(4096)
    body = bytearray()
    sector = 2
    for lz in range(32):
        for lx in range(32):
            cx, cz = rx * 32 + lx, rz * 32 + lz
            col = grid[lx * 16:(lx + 1) * 16, lz * 16:(lz + 1) * 16, :]
            nb = chunk_nbt(cx, cz, col, y0, states_nbt, stone_id, bedrock_id, states)
            if (cx, cz) in block_entities:
                nb["block_entities"] = List[Compound](block_entities[(cx, cz)])
            buf = io.BytesIO()
            nbtlib.File(nb).write(buf)
            data = zlib.compress(buf.getvalue())
            payload = struct.pack(">IB", len(data) + 1, 2) + data
            pad = (-len(payload)) % 4096
            payload += b"\0" * pad
            n_sectors = len(payload) // 4096
            i = lx + lz * 32
            locations[i * 4:i * 4 + 4] = struct.pack(">I", (sector << 8) | n_sectors)
            body += payload
            sector += n_sectors
    with open(path, "wb") as f:
        f.write(locations)
        f.write(timestamps)
        f.write(body)
