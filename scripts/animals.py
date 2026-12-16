"""Animals for Hyväntoivonpuisto, summoned on the server after a deploy (the world files carry no entities).

    python scripts/animals.py        -> writes out/animals.txt: one "x z summon-command" line per animal

Spots come from the city park register (data/raw/park/) and the last build (data/work/grid.npy, out/palette.json):
  - rabbits on the lawns and meadows: Jätkäsaari's feral rabbits come in mixed colours
  - dogs (tame wolves owned by the player in server.env DOG_OWNER_UUID, sitting, with collars) in the two
    fenced dog parks; without an owner there are no dogs (wild wolves would hunt the rabbits)
  - bees over the perennial and shrub beds
No foxes, cats or untamed wolves: they would hunt the rabbits. Every animal is tagged "park_animal" and persistent.
deploy.sh runs this and summons the list (forceloading each spot first).
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).parent))
import config as C  # noqa: E402
from config import RAW, to_mc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
def _dog_owner():
    """DOG_OWNER_UUID from the environment or ../server.env (an int-array UUID); empty = wild wolves."""
    v = os.environ.get("DOG_OWNER_UUID")
    f = Path(__file__).resolve().parent.parent / "server.env"
    if v is None and f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("DOG_OWNER_UUID="):
                v = line.split("=", 1)[1].split("#", 1)[0].strip().strip("'\"")
    return v or None


OWNER = _dog_owner()
COUNTS = dict(rabbit=16, dog=6, bee=10)
MIN_GAP = 6


def main():
    import build
    # tiled build: build.py keeps the grid of the tile holding most of the park, with its world offset
    G = np.load(ROOT / "data" / "work" / "grid_park.npy", mmap_mode="r")
    meta = json.load(open(ROOT / "data" / "work" / "grid_park.json"))
    states, gx0, gz0 = meta["states"], meta["gx0"], meta["gz0"]
    C.set_grid(gx0, gz0)                     # to_mc now gives indices into this grid
    rasterize = lambda geoms: build.rasterize(geoms, G.shape[0], G.shape[1])
    name = np.array([s.split("[")[0].split(":")[1] for s in states])
    T = lambda g: shapely.transform(g, lambda c: np.column_stack(to_mc(c[:, 0], c[:, 1])))
    parcels = [T(shape(f["geometry"])) for f in json.load(open(RAW / "park" / "YLRE_Viheralue_alue.json",
                                                                   encoding="utf-8"))["features"]
               if f["properties"].get("puistonumero") in (7103, 9622)]
    park = rasterize(parcels)
    parts = json.load(open(RAW / "park" / "YLRE_Viherosat_alue.json", encoding="utf-8"))["features"]
    def mask(subs, only_park=True):
        g = [T(shape(f["geometry"])) for f in parts if f["properties"].get("alatyyppi") in subs]
        m = rasterize(g) if g else np.zeros_like(park)
        return m & park if only_park else m
    zones = dict(rabbit=mask({"Nurmikko", "Luonnonnurmi/apilanurmi"}),
                 dog=mask({"Koiranulkoilualue"}, only_park=False),     # the dog parks sit next to the parcels
                 bee=mask({"Perennat", "Kesäkukkaryhmät", "Pensasryhmät/massaistutukset"}))
    rng = np.random.default_rng(42)
    soft = {"air", "light", "short_grass", "dandelion", "poppy", "oxeye_daisy", "cornflower", "azure_bluet",
            "allium", "pink_tulip", "fern"}
    taken, lines = [], []
    for kind, n in COUNTS.items():
        xs, zs = np.nonzero(zones[kind])
        order = rng.permutation(len(xs))
        got = 0
        for i in order:
            if got >= n:
                break
            x, z = int(xs[i]), int(zs[i])
            gap = 3 if kind == "dog" else MIN_GAP
            if any((x - a) ** 2 + (z - b) ** 2 < gap ** 2 for a, b in taken):
                continue
            col = np.asarray(G[x, z, 60:120])
            solid = [k for k in range(len(col)) if name[col[k]] not in soft]
            if not solid:
                continue
            y = 60 + solid[-1] + 1                     # first free block above the ground
            if name[col[y - 60]] not in soft or name[col[y - 59]] not in soft:
                continue
            ground = name[col[y - 61]]
            wx, wz = x + gx0, z + gz0               # world coordinates for the commands
            if kind in ("rabbit", "dog") and ground not in ("grass_block", "gravel", "dirt", "coarse_dirt"):
                continue
            if kind == "rabbit":
                nbt = f'{{RabbitType:{int(rng.choice([0, 0, 1, 2, 3, 3, 4, 5]))},PersistenceRequired:1b,Tags:["park_animal"]}}'
                cmd = f"summon minecraft:rabbit {wx}.5 {y} {wz}.5 {nbt}"
            elif kind == "dog" and OWNER is None:
                continue
            elif kind == "dog":
                var = rng.choice(["pale", "woods", "ashen", "black", "chestnut", "rusty", "spotted", "striped", "snowy"])
                nbt = (f'{{Owner:{OWNER},Sitting:1b,CollarColor:{int(rng.integers(0, 16))}b,variant:"minecraft:{var}",'
                       f'PersistenceRequired:1b,Tags:["park_animal"]}}')
                cmd = f"summon minecraft:wolf {wx}.5 {y} {wz}.5 {nbt}"
            else:
                cmd = f'summon minecraft:bee {wx}.5 {y + 1} {wz}.5 {{PersistenceRequired:1b,Tags:["park_animal"]}}'
            lines.append(f"{wx} {wz} {cmd}")
            taken.append((x, z))
            got += 1
        print(f"{kind}: {got} (zone {int(zones[kind].sum())} m²)")
    out = ROOT / "out" / "animals.txt"
    out.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))      # LF only: the shell reads it
    print("wrote", out)


if __name__ == "__main__":
    main()
