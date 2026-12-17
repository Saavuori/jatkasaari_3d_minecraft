"""Shared settings for the growing Helsinki city world.

Coordinates: ETRS-GK25 (EPSG:3879), metres. 1 block = 1 m.
World:  Minecraft X = E - WORLD_E0, Z = WORLD_N0 - N (north is -Z), Y = round(height N2000) + 62 (+1 above).
The world origin is the same as in the Jätkäsaari pilot world, so x/z match between `jatkasaari`
and this world. New areas to the west/north simply get negative x/z.

The build runs tile by tile. Each tile builds a grid that covers its own regions plus MARGIN blocks
on every side, so objects that cross a tile edge (buildings, bridges, trees) come out the same in
both tiles. Inside a tile the scripts work in *grid* coordinates: set_grid() moves E0/N0 (and so
to_mc) to the grid's NW corner. Region files are written in world coordinates.
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
WORK = ROOT / "data" / "work"
# reality-mesh voxels for building shapes, wall colours and tree canopies: the city's 2024 mesh
# (scripts/mesh2024.py); mesh_vox.npz is the older 2017 mesh (mesh_voxels.py). HMC_MESH_VOX overrides.
MESH_VOX = Path(os.environ["HMC_MESH_VOX"]) if os.environ.get("HMC_MESH_VOX") else WORK / "mesh2024_vox.npz"
OUT = Path(os.environ["HMC_OUT"]) if os.environ.get("HMC_OUT") else ROOT / "out"   # HMC_OUT: pilot builds elsewhere

WORLD = "jatkasaari"                    # Multiverse world (dimension) name (was helsinki_city until 2026-12-16)
WORLD_ALIAS = "Jatkasaari"

# Fixed world origin (never change it once the world is deployed: regions would move)
WORLD_E0, WORLD_N0 = 25494400, 6672500

# Data box in EPSG:3879 (multiples of 100 m). Grow the world by widening this box and re-running
# fetch_data.py, preview.py, mesh_voxels.py and build.py.
#   Jätkäsaari + Ruoholahti (pilot):           E 25494400-25496000, N 6670700-6672500
#   + Hietalahti, Punavuori, Eira, Ullanlinna, Hernesaari, Kaartinkaupunki south:
#                                              E 25496000-25497600, N 6670200-6672500
#   + city centre: Kamppi, Kluuvi, Kaartinkaupunki, Kruununhaka, Katajanokka, Etu-Töölö south
#     (2026-12-16, second growth step):        E 25494400-25499000, N 6670200-6674000
#   + Lauttasaari, Salmisaari west, Kotkavuori (2026-12-17, third step):
#                                              E 25491200-25499000, N 6669800-6674000
E_MIN, E_MAX = 25491200, 25499000
N_MIN, N_MAX = 6669800, 6674000

SIZE_X = E_MAX - E_MIN  # 7800
SIZE_Z = N_MAX - N_MIN  # 4200
# data box in world block coordinates (inclusive-exclusive)
BOX_X0, BOX_X1 = E_MIN - WORLD_E0, E_MAX - WORLD_E0
BOX_Z0, BOX_Z1 = WORLD_N0 - N_MAX, WORLD_N0 - N_MIN

TILE = 1024        # tile core: 2 x 2 regions
MARGIN = 192       # extra blocks around the core (multiple of 64 and 6, keeps x%6 patterns aligned)

SEA_Y = 63          # N2000 height 0 m -> y=63 (water surface block at y=62)
MIN_Y = -64
MAX_Y = 320

# Grid origin (EPSG:3879 of grid cell (0, 0)); set_grid() moves it per tile.
E0, N0 = WORLD_E0, WORLD_N0
GX0, GZ0 = 0, 0      # world block coords of grid cell (0, 0)


def set_grid(gx0, gz0):
    """Make grid cell (0, 0) = world block (gx0, gz0)."""
    global E0, N0, GX0, GZ0
    GX0, GZ0 = gx0, gz0
    E0, N0 = WORLD_E0 + gx0, WORLD_N0 - gz0


def to_mc(e, n):
    """EPSG:3879 -> current grid coordinates (= world coordinates when the grid starts at 0, 0)."""
    return e - E0, N0 - n


def to_world(e, n):
    return e - WORLD_E0, WORLD_N0 - n


def regions():
    """(rx, rz) of every region that overlaps the data box."""
    return [(rx, rz) for rx in range(BOX_X0 // 512, (BOX_X1 - 1) // 512 + 1)
            for rz in range(BOX_Z0 // 512, (BOX_Z1 - 1) // 512 + 1)]


def tiles():
    """Tile cores (x0, z0, x1, z1) in world blocks, region-aligned, clipped to the regions in use."""
    rs = regions()
    rx0, rx1 = min(r[0] for r in rs), max(r[0] for r in rs) + 1
    rz0, rz1 = min(r[1] for r in rs), max(r[1] for r in rs) + 1
    step = TILE // 512
    out = []
    for tx in range(rx0, rx1, step):
        for tz in range(rz0, rz1, step):
            out.append((tx * 512, tz * 512, min(tx + step, rx1) * 512, min(tz + step, rz1) * 512))
    return out
