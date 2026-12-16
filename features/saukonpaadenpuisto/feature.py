"""Saukonpaadenpuisto (WSP, finished August 2021), from the City of Helsinki park register. See research.md.

Hook (phase pre_trees, order 25): build(ctx) -> report dict.

Inputs, all in features/saukonpaadenpuisto/data/ (kartta.hel.fi WFS avoindata, fetched 2026-12-16, EPSG:3879,
bbox E 25494600..25495040, N 6671480..6671820):
  YLRE_Viheralue_alue   park parcels (9601 main park, 9621 playground, 254541 exercise/play area)
  YLRE_Viherosat_alue   surfaces, beds, shore revetment, steps, walls (by alatyyppi + materiaali)
  YLRE_Viherosat_piste  lamps, benches, loungers, tables, grills, play equipment, bins
  YLRE_Viherosat_viiva  fences, railings, granite kerbs
  Puurekisteri_piste    park trees with planting year
Heights: the ground stays at the generic terrain (2021 elevation model, which already holds the lawn's landform
and the revetment slope). The revetment, the seating steps and the winter-swimming steps are shaped here.

Tiled build: the park is built only in a grid that holds all of it; randomness is seeded per world cell.
"""
import json
from pathlib import Path

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import shape

import config as C

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PARK_IDS = (9601, 9621, 254541)
PAD = 6                      # window margin around the park geometry
SEA_TOP = 62
AIR = 0

GRASS = "grass_block[snowy=false]"
WATER = "water[level=0]"
LEAVES = "{}[distance=1,persistent=true,waterlogged=false]"
POST = "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]"
LANTERN = "lantern[hanging=false,waterlogged=false]"
SLAB = "{}[type=bottom,waterlogged=false]"
STAIR = "spruce_stairs[facing={},half=bottom,shape=straight,waterlogged=false]"
BARS = "iron_bars[east={e},north={n},south={s},waterlogged=false,west={w}]"
OAK_FENCE = "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]"
SCAFF = "scaffolding[bottom=false,distance=0,waterlogged=false]"

# ground surface by (alatyyppi, materiaali) or materiaali
SURFACE = {
    "Asfalttibetoni": "gray_concrete",               # dark asphalt
    "Noppakivi": "andesite",                         # small granite setts
    "Nupukivi": "cobblestone",                       # cobbles
    "Graniittilaatta": "polished_andesite",          # granite slabs
    "Graniittikivi": "polished_andesite",
    "Betonikivi": "smooth_stone",
    "Kivituhka": "light_gray_concrete_powder",       # stone dust
    "Sora": "gravel",
    "Hiekka": "sand",
    "Hiekkatekonurmi": "sand",                       # sand-filled artificial turf: reads as sand (ortho)
    "Kenttäkivi": "cobblestone",
    "Kumi": "smooth_sandstone",                     # rubber safety surface: sand-coloured in the 2026 ortho
    "Puu": "spruce_planks",                          # timber decks and boardwalk
    "Betoni - valettu": "smooth_stone",
    "Kuorikate": "podzol[snowy=false]",
}
LAWN = {"Nurmikko"}
SHRUBS = "Pensasryhmät/massaistutukset"
PERENNIALS = "Perennat"
GRASSES = ("Calamagrostis", "Deschampsia", "Molinia", "Miscanthus", "Sporobolus")
FLOWER_OF = {"Sanguisorba": "poppy", "Veronica": "azure_bluet", "Salvia": "allium", "Lythrum": "allium",
             "Ligularia": "dandelion", "Doronicum": "dandelion", "Eupatorium": "pink_tulip",
             "Sedum": "pink_tulip"}
RED_SHRUBS = ("Berberis", "Physocarpus", "Aronia", "Cotoneaster")        # red-purple / autumn-red foliage
AUTUMN_SHRUBS = ("Stephanandra", "Spiraea japonica", "Diervilla", "Amelanchier", "Sorbaria")
CONIFERS = ("Pinus", "Juniperus", "Taxus")
FLOWERING = ("Rosa", "Syringa", "Hydrangea", "Spiraea beauverdiana", "Spiraea chamaedryfolia", "Forsythia",
             "Malus", "Dasiphora")
TALL_SHRUBS = ("Salix purpurea", "Syringa", "Hydrangea", "Sorbaria", "Amelanchier", "Malus", "Forsythia",
               "Cotoneaster", "Physocarpus", "Ribes alpinum")

CLUTTER = ("leaves", "log", "fence", "rail", "lantern", "wall", "slab", "stairs", "short_grass", "fern",
           "allium", "azure_bluet", "cornflower", "dandelion", "oxeye_daisy", "pink_tulip", "poppy", "planks",
           "scaffolding", "iron_bars", "chain", "carpet", "cauldron", "barrel")

_DATA = {}


def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell (same hash as scripts/park.py)."""
    v = (int(wx) * 73856093) ^ (int(wz) * 19349663) ^ (salt * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def _load():
    """Register data in world block coordinates (x = E - WORLD_E0, z = WORLD_N0 - N)."""
    if _DATA:
        return _DATA

    def feats(name):
        return json.load(open(DATA / f"{name}.json", encoding="utf-8"))["features"]

    def world(g):
        return shapely.transform(g, lambda c: np.column_stack([c[:, 0] - C.WORLD_E0, C.WORLD_N0 - c[:, 1]]))

    parcels = [world(shape(f["geometry"])) for f in feats("YLRE_Viheralue_alue")
               if f["properties"]["viheralue_id"] in PARK_IDS]
    polys = []
    for f in feats("YLRE_Viherosat_alue"):
        p = f["properties"]
        if p.get("viheralueen_id") in PARK_IDS:
            polys.append((world(shape(f["geometry"])), p.get("paatyyppi") or "", p.get("alatyyppi") or "",
                          p.get("materiaali") or ""))
    polys.sort(key=lambda t: -t[0].area)                     # big areas first, details painted over them
    points = []
    for f in feats("YLRE_Viherosat_piste"):
        p = f["properties"]
        if p.get("viheralueen_id") in PARK_IDS:
            e, n = f["geometry"]["coordinates"][:2]
            points.append((e - C.WORLD_E0, C.WORLD_N0 - n, p.get("alatyyppi") or "", p.get("materiaali") or "",
                           p.get("viheralueen_id")))
    lines = []
    for f in feats("YLRE_Viherosat_viiva"):
        p = f["properties"]
        if p.get("viheralueen_id") in PARK_IDS:
            lines.append((world(shape(f["geometry"])), p.get("alatyyppi") or "", p.get("materiaali") or ""))
    park_union = shapely.union_all(parcels)
    trees = []
    for f in feats("Puurekisteri_piste"):
        p = f["properties"]
        e, n = f["geometry"]["coordinates"][:2]
        x, z = e - C.WORLD_E0, C.WORLD_N0 - n
        if p.get("paatyyppi") == "Puisto" and park_union.contains(shapely.Point(x, z)):
            trees.append((x, z, " ".join(v for v in (p.get("suku"), p.get("laji")) if v), p.get("istutusvuosi")))
    # tree points of the park register that the tree register lacks (more than 2.5 m from any of its trees)
    tx = np.array([(t[0], t[1]) for t in trees]) if trees else np.zeros((0, 2))
    for x, z, sub, mat, pid in points:
        if sub in ("Lehtipuu", "Havupuu"):
            if not len(tx) or np.hypot(tx[:, 0] - x, tx[:, 1] - z).min() > 2.5:
                trees.append((x, z, mat, None))
    geoms = parcels + [g for g, *_ in polys]
    b = np.array([g.bounds for g in geoms])
    bbox = (int(np.floor(b[:, 0].min())) - PAD, int(np.floor(b[:, 1].min())) - PAD,
            int(np.ceil(b[:, 2].max())) + PAD, int(np.ceil(b[:, 3].max())) + PAD)
    _DATA.update(parcels=parcels, polys=polys, points=points, lines=lines, trees=trees, bbox=bbox)
    return _DATA


def _tree_kind(species):
    s = (species or "").lower()
    if s.startswith("juniperus"):
        return "juniper"
    if s.startswith(("pinus", "picea")):
        return "spruce"
    if s.startswith("betula"):
        return "birch"
    if s.startswith(("malus", "prunus")):
        return "cherry"
    return "oak"


def build(ctx):
    G, P, ytop, rasterize = ctx["G"], ctx["P"], ctx["ytop"], ctx["rasterize"]
    W, D, H = G.shape
    d = _load()
    bx0, bz0, bx1, bz1 = d["bbox"]
    # window in grid coordinates; build only when the grid holds the whole park
    x0, z0, x1, z1 = bx0 - C.GX0, bz0 - C.GZ0, bx1 - C.GX0, bz1 - C.GZ0
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:
        return {"name": "Saukonpaadenpuisto", "blocks": 0, "notes": ["outside this tile grid"]}
    w, dd = x1 - x0, z1 - z0
    ox, oz = C.GX0 + x0, C.GZ0 + z0                       # world coords of window cell (0, 0)

    def loc(g):                                            # world -> window coordinates
        return shapely.transform(g, lambda c: np.column_stack([c[:, 0] - ox, c[:, 1] - oz]))

    def ras(geoms):
        return rasterize([loc(g) for g in geoms], w, dd)

    Gw = G[x0:x1, z0:z1]                                   # views: writes go to G
    yt = ytop[x0:x1, z0:z1]
    sea = ctx["sea"][x0:x1, z0:z1]
    label = ctx["label"][x0:x1, z0:z1]
    deck = ctx.get("deck")
    deck = deck[x0:x1, z0:z1] if deck is not None else np.zeros((w, dd), bool)
    foot = ctx["footprint"][x0:x1, z0:z1]
    WX, WZ = np.meshgrid(np.arange(w) + ox, np.arange(dd) + oz, indexing="ij")
    hv = np.vectorize(_h01, otypes=[float])

    def h(salt):
        return hv(WX, WZ, salt)

    r1, r2, r3 = h(1), h(2), h(3)

    # ------------------------------------------------------------ masks
    parcel = ras(d["parcels"])
    by = []                                                # (mask, paa, sub, mat)
    for g, paa, sub, mat in d["polys"]:
        m = ras([g])
        if m.any():
            by.append((m, paa, sub, mat))
    anypoly = np.zeros((w, dd), bool)
    for m, *_ in by:
        anypoly |= m
    blocked = (label != 0) | deck | foot
    work = (parcel | anypoly) & ~blocked
    revet = np.zeros((w, dd), bool)
    steps = np.zeros((w, dd), bool)
    swim_steps = np.zeros((w, dd), bool)
    hole = np.zeros((w, dd), bool)
    for m, paa, sub, mat in by:
        if sub == "Rantakiveys":
            revet |= m
        elif sub == "Portaat" and mat in ("Ei tiedossa", "Noppakivi", "Graniittilaatta") and (m & (WX < 300) & (WZ > 900)).any():
            steps |= m                                     # seating steps on the west shore
        elif sub == "Portaat" and mat in ("Graniittikivi", "Betonikivi"):
            swim_steps |= m                                # winter-swimming steps at the north-west corner
        elif sub == "Merivesi-alue":
            hole |= m
    revet &= work
    steps &= work
    swim_steps &= work
    hole &= work
    revet &= ~steps & ~swim_steps & ~hole

    # ------------------------------------------------------------ heights
    old = yt.copy()
    ny = yt.copy()
    land = work & ~sea & ~revet & ~steps & ~swim_steps & ~hole          # ordinary park ground: DEM level
    # smooth the lawn and path ground a little (1-cell spikes), but never at the park edge
    inner = ndimage.binary_erosion(land, iterations=2)
    med = ndimage.median_filter(np.where(land, yt, 0), size=3)
    ny[inner] = med[inner]
    # revetment: slope from the park edge down to y 61 at the waterline, then an underwater toe
    landref = land | (work & ~sea & ~revet & ~steps & ~swim_steps & ~hole)
    d_in, (ix, iz) = ndimage.distance_transform_edt(~landref, return_indices=True)
    water_out = sea & ~revet & ~steps & ~swim_steps
    d_out = ndimage.distance_transform_edt(~water_out)
    y_in = ny[ix, iz].astype(float)
    t = d_in / np.maximum(d_in + d_out, 1e-6)
    slope = np.rint(y_in + 0.4 - (y_in + 0.4 - 60.6) * t).astype(np.int32)
    rough = (r1 < 0.28).astype(np.int32) - (r1 > 0.88).astype(np.int32)
    ry = np.minimum(slope + rough, y_in.astype(np.int32))
    ny[revet] = ry[revet]
    toe = ndimage.binary_dilation(revet | steps, iterations=3) & water_out & ~work & (d_out < 4)
    toe_y = np.where(toe, 60 - np.rint(ndimage.distance_transform_edt(~(revet | steps))).astype(np.int32), 0)
    # seating steps: 0.5 m rise per 1 m tread from the promenade down into the sea
    top_ref = landref | revet
    ds, (sx, sz) = ndimage.distance_transform_edt(~(work & ~sea & ~steps & ~revet), return_indices=True)
    step_top = ny[sx, sz] + 1.0                             # walking surface of the promenade (block top)
    step_surf = step_top - 0.5 * np.ceil(ds)
    step_surf = np.maximum(step_surf, 59.5)
    # winter-swimming steps: 1 m per 1 m down to the swimming hole
    dw, (wx_, wz_) = ndimage.distance_transform_edt(~(work & ~sea & ~swim_steps & ~hole & ~revet),
                                                    return_indices=True)
    swim_surf = np.maximum(ny[wx_, wz_] + 1.0 - np.ceil(dw), 60.0)
    ny[steps] = (np.floor(step_surf[steps]) - 1).astype(np.int32)     # full block; a slab above on half rises
    ny[swim_steps] = (swim_surf[swim_steps] - 1).astype(np.int32)
    ny[hole] = 58

    # ------------------------------------------------------------ columns
    stone, dirt, water = P("stone"), P("dirt"), P(WATER)
    granite, pgranite, terra, andesite = P("granite"), P("polished_granite"), P("terracotta"), P("andesite")
    yy = np.arange(H)[None, None, :]
    cols = work | toe
    cut = np.zeros((w, dd), bool)
    for x, z in zip(*np.nonzero(cols)):
        y_new = int(toe_y[x, z]) if toe[x, z] else int(ny[x, z])
        col = Gw[x, z]
        hi = max(int(old[x, z]), y_new, SEA_TOP) + 12
        # clear clutter and low objects above the new ground
        for y in range(y_new + 1, min(hi, H)):
            b = col[y]
            if b == AIR:
                continue
            name = P.states[b]
            if y <= max(int(old[x, z]), y_new) + 3 or any(k in name for k in CLUTTER) or y <= SEA_TOP:
                col[y] = AIR
        # fill below the new ground (only where it is air or water now)
        shore = revet[x, z] or toe[x, z] or steps[x, z] or swim_steps[x, z] or hole[x, z]
        for y in range(52, y_new + 1):
            if col[y] == AIR or col[y] == water:
                col[y] = stone if (y < y_new - 3 or shore) else dirt
        if y_new < SEA_TOP:
            col[y_new + 1:SEA_TOP + 1] = water
        cut[x, z] = True
    # ------------------------------------------------------------ ground surfaces
    surf = np.zeros((w, dd), np.int32)                     # palette id of the top block, 0 = keep
    kind = np.zeros((w, dd), np.int8)                      # 1 lawn 2 shrubs 3 perennials 4 stone field 5 boulders
    species = {}
    for m, paa, sub, mat in by:
        m = m & work & ~revet & ~steps & ~swim_steps & ~hole
        if not m.any():
            continue
        if sub in LAWN:
            surf[m] = P(GRASS)
            kind[m] = 1
        elif sub == SHRUBS:
            surf[m] = P("podzol[snowy=false]")
            kind[m] = 2
            species.update({c: mat for c in zip(*np.nonzero(m))})
        elif sub == PERENNIALS:
            surf[m] = P(GRASS)
            kind[m] = 3
            species.update({c: mat for c in zip(*np.nonzero(m))})
        elif sub == "Erotusalue" and mat == "Luonnonkivi":
            kind[m] = 5                                    # boulder slope between the deck and the lawn
        elif sub == "Erotusalue" and mat == "Seulanpääkivi":
            kind[m] = 4                                    # field of loose granite stones
        elif sub in ("Tukimuuri", "Melumuuri"):
            kind[m] = 6 if sub == "Melumuuri" else 7
        elif sub == "Juuristoritilä":
            continue
        elif mat in SURFACE:
            surf[m] = P(SURFACE[mat])
            kind[m] = 0
        elif sub == "Tonttiliittymä":
            surf[m] = P("andesite")
            kind[m] = 0
    # cells of the parcel that no register polygon covers (slivers at polygon seams): nearest surface
    special = revet | steps | swim_steps | hole | (kind > 0)
    gap = work & (surf == 0) & ~special
    if gap.any() and (surf > 0).any():
        dist, (gx, gz) = ndimage.distance_transform_edt(surf == 0, return_indices=True)
        fill = gap & (dist <= 3)
        surf[fill] = surf[gx[fill], gz[fill]]
        kind[fill] = np.where(kind[gx[fill], gz[fill]] == 1, 1, 0)
        rest = gap & ~fill
        surf[rest] = P(GRASS)
    # light granite kerbs where planting beds meet the asphalt or the decks (WSP photos)
    hard = (surf == P("gray_concrete")) | (surf == P("spruce_planks"))
    near_hard = ndimage.binary_dilation(hard, structure=ndimage.generate_binary_structure(2, 1))
    kerb = work & np.isin(kind, (2, 3)) & near_hard
    surf[kerb] = P("smooth_stone")
    kind[kerb] = 0
    # paint
    xs, zs = np.nonzero(work & (surf > 0) & ~revet & ~steps & ~swim_steps & ~hole)
    Gw[xs, zs, ny[xs, zs]] = surf[xs, zs]
    # stone field: gravel with granite and diorite stones, some boulders
    xs, zs = np.nonzero(work & (kind == 4))
    for x, z in zip(xs, zs):
        r = r1[x, z]
        Gw[x, z, ny[x, z]] = P("gravel" if r < 0.5 else "granite" if r < 0.7 else "andesite" if r < 0.85
                               else "diorite")
        if r2[x, z] < 0.10:
            Gw[x, z, ny[x, z] + 1] = P("granite" if r3[x, z] < 0.5 else "diorite")
    # boulder slope: big pink granite boulders, 1-2 high
    xs, zs = np.nonzero(work & (kind == 5))
    for x, z in zip(xs, zs):
        r = r1[x, z]
        Gw[x, z, ny[x, z]] = P("granite" if r < 0.55 else "polished_granite" if r < 0.8 else "terracotta")
        if r2[x, z] < 0.55:
            Gw[x, z, ny[x, z] + 1] = P("granite" if r3[x, z] < 0.6 else "polished_granite")
    # shore revetment: pink-red granite boulders
    xs, zs = np.nonzero(revet | toe)
    for x, z in zip(xs, zs):
        y = int(toe_y[x, z]) if toe[x, z] else int(ny[x, z])
        r = r2[x, z]
        b = granite if r < 0.5 else pgranite if r < 0.72 else terra if r < 0.86 else andesite
        Gw[x, z, y] = b
        if y > 54:
            Gw[x, z, y - 1] = granite if r3[x, z] < 0.6 else terra
    # seating steps (smooth concrete: slabs on the half rises)
    for x, z in zip(*np.nonzero(steps)):
        s = step_surf[x, z]
        y = int(ny[x, z])
        if s - np.floor(s) > 0.25:                         # half step: slab on top of a full block
            Gw[x, z, y] = P("smooth_stone")
            Gw[x, z, y + 1] = P(SLAB.format("smooth_stone_slab"))
            if y + 1 <= SEA_TOP:
                Gw[x, z, y + 1] = P("smooth_stone")        # under water: no waterlogging states
        else:
            Gw[x, z, y] = P("smooth_stone")
    for x, z in zip(*np.nonzero(swim_steps)):
        Gw[x, z, ny[x, z]] = P("polished_andesite")
    for x, z in zip(*np.nonzero(hole)):
        Gw[x, z, ny[x, z]] = P("gravel")
    # retaining and street walls
    for code, blk in ((6, "polished_blackstone"), (7, "smooth_stone")):
        xs, zs = np.nonzero(work & (kind == code))
        for x, z in zip(xs, zs):
            win = (slice(max(x - 2, 0), x + 3), slice(max(z - 2, 0), z + 3))
            ok = land[win]
            top = int(ny[win][ok].max() if ok.any() else ny[x, z]) + 1
            for y in range(int(ny[x, z]), top + 1):
                Gw[x, z, y] = P(blk)
            ny[x, z] = top

    def put(x, z, y, blk, force=False):
        if 0 <= x < w and 0 <= z < dd and 0 <= y < H and (force or Gw[x, z, y] == AIR):
            Gw[x, z, y] = P(blk)

    # ------------------------------------------------------------ planting
    counts = {"shrub": 0, "perennial": 0}
    for (x, z), mat in species.items():
        if not work[x, z]:
            continue
        y = int(ny[x, z]) + 1
        r, q = r1[x, z], r2[x, z]
        if kind[x, z] == 2:
            if mat.startswith(CONIFERS):
                blk = LEAVES.format("spruce_leaves")
            elif mat.startswith(RED_SHRUBS):
                blk = "nether_wart_block" if r < 0.85 else LEAVES.format("azalea_leaves")
            elif mat.startswith(AUTUMN_SHRUBS):
                blk = "nether_wart_block" if r < 0.5 else LEAVES.format("azalea_leaves")
            elif mat.startswith(FLOWERING):
                blk = LEAVES.format("flowering_azalea_leaves" if r < 0.6 else "azalea_leaves")
            else:
                blk = LEAVES.format("azalea_leaves")
            put(x, z, y, blk)
            if mat.startswith(TALL_SHRUBS) and q < 0.5:
                put(x, z, y + 1, blk)
            counts["shrub"] += 1
        elif kind[x, z] == 3:
            if mat.startswith(GRASSES):
                put(x, z, y, "tall_grass[half=lower]" if r < 0.7 else "short_grass")
                if r < 0.7:
                    put(x, z, y + 1, "tall_grass[half=upper]")
            else:
                f = next((v for k, v in FLOWER_OF.items() if mat.startswith(k)), "oxeye_daisy")
                put(x, z, y, f if r < 0.65 else "short_grass")
            counts["perennial"] += 1
    # lawn: a few tufts on the meadow-like west part
    xs, zs = np.nonzero(work & (kind == 1) & (WX < 380) & (r3 < 0.04))
    for x, z in zip(xs, zs):
        put(x, z, int(ny[x, z]) + 1, "short_grass")

    # ------------------------------------------------------------ kerbs, fences, railings
    def line_cells(g, step=0.4):
        out = []
        g = loc(g)
        for tt in np.arange(0, g.length + 0.01, step):
            q = g.interpolate(tt)
            c = (int(np.floor(q.x)), int(np.floor(q.y)))
            if (not out or out[-1] != c) and 0 <= c[0] < w and 0 <= c[1] < dd:
                out.append(c)
        return out

    fence = {}
    for g, sub, mat in d["lines"]:
        if sub == "Reunatuet" and "Graniitti" in mat:
            for x, z in line_cells(g):
                if work[x, z] and kind[x, z] in (0, 2, 3) and not (steps[x, z] or revet[x, z]):
                    Gw[x, z, ny[x, z]] = P("smooth_stone")
        elif sub in ("Aidat", "Kaiteet") and mat != "Juoksueste":
            for x, z in line_cells(g):
                if work[x, z] or steps[x, z]:
                    fence[(x, z)] = int(ny[x, z]) + 1
    for (x, z), y in fence.items():
        if steps[x, z]:
            y = int(np.floor(step_surf[x, z] + 0.5))
        con = {k: "true" if (x + dx, z + dz) in fence else "false"
               for k, (dx, dz) in (("e", (1, 0)), ("w", (-1, 0)), ("s", (0, 1)), ("n", (0, -1)))}
        put(x, z, y, BARS.format(**con))

    # ------------------------------------------------------------ furniture
    seaw = sea & ~work
    _, (qx, qz) = ndimage.distance_transform_edt(~seaw, return_indices=True)

    def toward_sea(x, z):
        dx, dz = qx[x, z] - x, qz[x, z] - z
        if abs(dx) >= abs(dz):
            return ("east", 1, 0) if dx > 0 else ("west", -1, 0)
        return ("south", 0, 1) if dz > 0 else ("north", 0, -1)

    opposite = {"east": "west", "west": "east", "north": "south", "south": "north"}
    furn = {}
    for wx, wz, sub, mat, pid in d["points"]:
        x, z = int(np.floor(wx)) - ox, int(np.floor(wz)) - oz
        if not (1 <= x < w - 1 and 1 <= z < dd - 1) or not work[x, z] or blocked[x, z]:
            continue
        y = int(ny[x, z]) + 1
        furn[sub] = furn.get(sub, 0) + 1
        if sub == "Valaisimet":
            n = 4 if "pylv" in mat else 3
            for dy in range(n):
                put(x, z, y + dy, POST)
            put(x, z, y + n, LANTERN)
        elif sub == "Kiintopenkki":
            if mat == "Muu penkki":                        # WSP sun loungers on the timber decks
                f, dx, dz = toward_sea(x, z)
                put(x, z, y, STAIR.format(opposite[f]))    # back rest toward land, feet toward the sea
                put(x + dx, z + dz, y, SLAB.format("dark_oak_slab"))
            elif "paasi" in mat:
                put(x, z, y, SLAB.format("smooth_stone_slab"))
            else:
                put(x, z, y, SLAB.format("spruce_slab"))
        elif sub == "Pöytä-penkki yhdistelmä":            # dark grey block table with block benches
            put(x, z, y, "polished_deepslate")
            ax = (1, 0) if (work[x + 1, z] and work[x - 1, z]) else (0, 1)
            put(x + ax[0], z + ax[1], y, SLAB.format("polished_deepslate_slab"))
            put(x - ax[0], z - ax[1], y, SLAB.format("polished_deepslate_slab"))
        elif sub == "Muut kalusteet ja varusteet" and mat == "Grilli":
            put(x, z, y, "cauldron")                       # round fire pit
        elif sub == "Muut kalusteet ja varusteet" and "Ilmastointi" in mat:
            put(x, z, y, "polished_andesite")
        elif sub == "Muut kalusteet ja varusteet" and pid == 254541:
            for dx in (-1, 1):                             # outdoor gym: pull-up bar frame
                for dy in range(3):
                    put(x + dx, z, y + dy, BARS.format(e="false", n="false", s="false", w="false"))
            put(x - 1, z, y + 3, BARS.format(e="true", n="false", s="false", w="false"))
            put(x, z, y + 3, BARS.format(e="true", n="false", s="false", w="true"))
            put(x + 1, z, y + 3, BARS.format(e="false", n="false", s="false", w="true"))
        elif sub == "Jäteastiat":
            put(x, z, y, "barrel[facing=up,open=false]" if "Syv" in mat else "cauldron")
        elif sub == "Leikkiväline" and pid == 254541:
            if mat == "Leikkielementti":                   # stepping stones and boulders to climb
                put(x, z, y, "granite" if _h01(wx, wz, 5) < 0.6 else "polished_granite")
            elif mat == "Tasapainoilu":                    # balance beam
                for dx in (-2, -1, 0, 1, 2):
                    put(x + dx, z, y, SLAB.format("spruce_slab"))
            else:                                          # see-saw
                put(x, z, y, OAK_FENCE)
                for dz in (-1, 0, 1):
                    put(x, z + dz, y + 1, SLAB.format("spruce_slab"))
        elif sub in ("Monitoimiteline", "Liukumäki"):
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for dy in range(3):
                        put(x + dx, z + dz, y + dy, SCAFF)
        elif sub == "Leikkiväline":
            put(x, z, y, "lime_terracotta")
        elif sub == "Keinu":
            for dx in (-1, 1):
                for dy in range(3):
                    put(x + dx, z, y + dy, OAK_FENCE)
            for dx in (-1, 0, 1):
                put(x + dx, z, y + 3, "oak_planks")
            put(x, z, y + 2, "chain[axis=y,waterlogged=false]")
            put(x, z, y + 1, "chain[axis=y,waterlogged=false]")
            put(x, z, y, "spruce_slab[type=top,waterlogged=false]")
        elif sub == "Jousilelu":
            put(x, z, y, "lime_terracotta")
        elif sub == "Karuselli":
            put(x, z, y, OAK_FENCE)
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if dx or dz:
                        put(x + dx, z + dz, y, "red_carpet")
        elif sub == "Kulkuesteet (pollarit, puomit)":
            put(x, z, y, POST)
        elif sub == "Vesipiste":
            put(x, z, y, "polished_andesite")
        elif sub == "Yksittäispensaat":                    # columnar junipers
            for dy in range(3):
                put(x, z, y + dy, LEAVES.format("spruce_leaves"))

    # ------------------------------------------------------------ trees (register; sized by planting year)
    place_tree = ctx["place_tree"]
    ntrees = 0
    for wx, wz, spec, year in d["trees"]:
        x, z = int(np.floor(wx)) - ox, int(np.floor(wz)) - oz
        if not (2 <= x < w - 2 and 2 <= z < dd - 2) or not work[x, z] or revet[x, z] or steps[x, z]:
            continue
        rng = np.random.default_rng((int(np.floor(wx)) * 100003 + int(np.floor(wz))) % (1 << 62))
        age = 2026 - (year or 2021)
        hgt = float(np.clip(3.8 + 0.32 * age + rng.uniform(-0.6, 0.8), 4.0, 9.5))
        k = _tree_kind(spec)
        y = int(ny[x, z]) + 1
        if k == "juniper":
            for dy in range(int(hgt * 0.6)):
                put(x, z, y + dy, LEAVES.format("spruce_leaves"))
        else:
            place_tree(G, x + x0, z + z0, y, k, hgt, rng)
        ntrees += 1

    # ------------------------------------------------------------ hand over
    yt[cut] = np.where(toe[cut], toe_y[cut], ny[cut])
    sea[cut] = yt[cut] < SEA_TOP + 1
    ts = ctx["tree_skip"][x0:x1, z0:z1]
    ts |= ndimage.binary_dilation(work | toe, iterations=2)
    return {"name": "Saukonpaadenpuisto (WSP, finished 2021)", "cells": int(cols.sum()),
            "revetment": int(revet.sum()), "seating_steps": int(steps.sum()), "swim_steps": int(swim_steps.sum()),
            "trees": ntrees, "furniture": furn, **counts}
