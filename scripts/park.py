"""Hyväntoivonpuisto and Selkämerenpuisto from the City of Helsinki park register (YLRE) and tree register.

Called from build.py after buildings and before the generic OSM trees:
    park_mask = build_park(ctx)       # ctx needs G, P, ytop, label, deck, rasterize, place_tree
OSM trees are then skipped inside park_mask (the tree register replaces them).

Inputs in data/raw/park/ (fetched for bbox 25494980,6671040,25495540,6672000):
  YLRE_Viheralue_alue (park parcels), YLRE_Viherosat_alue (surfaces, walls, beds),
  YLRE_Viherosat_piste (lights, benches, play equipment ...), YLRE_Viherosat_viiva (fences, rails),
  YLRE_Katu_ja_viherosat_kaikki_alue (lisatieto: "Taidetukimuuri" = black art retaining wall),
  Puurekisteri_piste (trees with species and size class).
Heights come from the terrain (2021 elevation model); the register has none.
Research notes: data/raw/hyvantoivonpuisto_research.md
"""
import json
import re

import numpy as np
import shapely
from shapely.geometry import Point, shape

import config as C
from config import RAW, to_mc

PARK_DIR = RAW / "park"

SURFACE = {   # (alatyyppi, materiaali) or alatyyppi -> top block
    ("Puistokäytävät", "Asfalttibetoni"): "polished_andesite",
    ("Puistokäytävät", "Betonikivi"): "stone_bricks",
    ("Puistokäytävät", "Noppakivi"): "andesite",
    ("Puistokäytävät", "Kivituhka"): "light_gray_concrete_powder",
    ("Puistokäytävät", "Sora"): "gravel",
    ("Puistokäytävät", "Sirotepintaus"): "brown_terracotta",
    ("Puistokäytävät", "Graniittilaatta"): "polished_andesite",
    ("Puistokäytävät", "Kenttäkivi"): "cobblestone",
    "Erotettu pyörätie": "light_blue_concrete",          # the blue cycle route ("Sininen")
    "Erotettu jalkakäytävä": "polished_andesite",
    ("Pelastusreitit", "Asfalttibetoni"): "polished_andesite",
    ("Pelastusreitit", "Sora"): "gravel",
    ("Pelastusreitit", "Nupukivi"): "cobblestone",
    ("Pelastusreitit", "Ei tiedossa"): "gravel",
    "Jalankulkualue": "cobblestone",
    "Kevyt liikenne": "cobblestone",
    "Aukiot": "light_gray_concrete_powder",
    "Polku": "coarse_dirt",
    "Portaat": "polished_blackstone",                    # black granite steps
    "Lämmitettävät portaat": "polished_blackstone",
    "Nurmikko": "grass_block[snowy=false]",
    "Luonnonnurmi/apilanurmi": "grass_block[snowy=false]",
    ("Pelikenttä", "Tekonurmi"): "green_concrete",
    ("Pelikenttä", "Asfalttibetoni"): "gray_concrete",
    ("Pelikenttä", "Novotan - pinnoite"): "red_terracotta",
    ("Pelikenttä", "Kumi"): "red_concrete",
    ("Pelikenttä", "Istutusalue - nurmi"): "grass_block[snowy=false]",
    ("Leikkikenttä", "Kivituhka"): "light_gray_concrete_powder",
    ("Leikkikenttä", "Asfalttibetoni"): "gray_concrete",
    ("Leikkikenttä", "Sora"): "gravel",
    ("Leikkikenttä", "Hiekka"): "sand",
    ("Turva-alustat", "Kumigranulaattavalu"): "red_concrete",
    ("Turva-alustat", "Sora"): "gravel",
    ("Turva-alustat", "Hiekka"): "sand",
    "Turva-alustat": "red_concrete",
    "Koiranulkoilualue": "gravel",
    "Hiekkalaatikko": "sand",
    "Erotusalue": "gravel",
    ("Erotusalue", "Nupukivi"): "cobblestone",
    ("Erotusalue", "Noppakivi"): "andesite",
    ("Erotusalue", "Luonnonkivi"): "cobblestone",
    ("Erotusalue", "Kenttäkivi"): "cobblestone",
    ("Erotusalue", "Betonikivi"): "stone_bricks",
    "Avokallio": "stone",
    "Oja, ojanne": "gravel",
    "Pintavesikourut": "andesite",
    ("Muu alue", "Kivituhka"): "light_gray_concrete_powder",
    ("Muu alue", "Hiekka"): "sand",
    ("Muu alue", "Kuorikate"): "podzol[snowy=false]",
    "Muu katutilan osa": "cobblestone",
}
BEDS = {"Pensasryhmät/massaistutukset", "Pensasaidanne (vapaasti kasv.)"}
FLOWER_BEDS = {"Perennat", "Kesäkukkaryhmät"}
MEADOW = {"Luonnonnurmi/apilanurmi"}
WALLS = {"Tukimuuri", "Koristemuuri", "Melumuuri"}


def _load(name):
    return json.load(open(PARK_DIR / f"{name}.json", encoding="utf-8"))["features"]


def _mc(geom):
    return shapely.transform(geom, lambda c: np.column_stack(to_mc(c[:, 0], c[:, 1])))


def _tree_kind(species):
    s = (species or "").lower()
    if s.startswith(("pinus", "picea", "abies", "larix")):
        return "spruce"
    if s.startswith("betula"):
        return "birch"
    if s.startswith(("malus", "prunus")):
        return "cherry"
    return "oak"


def _h01(wx, wz, salt):
    """Deterministic 0..1 from a world cell, so a park cut by a tile edge matches on both sides."""
    v = (wx * 73856093) ^ (wz * 19349663) ^ (salt * 83492791)
    v = (v ^ (v >> 13)) * 1274126177
    return ((v ^ (v >> 16)) & 0xFFFF) / 0xFFFF


def build_park(ctx):
    G, P, ytop, label, rasterize = ctx["G"], ctx["P"], ctx["ytop"], ctx["label"], ctx["rasterize"]
    deck = ctx.get("deck")
    W, D, H = G.shape
    rng = np.random.default_rng(11)
    free = (label == 0) & (~deck if deck is not None else True)

    parcels = [_mc(shape(f["geometry"])) for f in _load("YLRE_Viheralue_alue")]
    park = rasterize(parcels)

    def put(x, z, y, blk, only_air=True):
        if 0 <= x < W and 0 <= z < D and 0 <= y < H and (not only_air or G[x, z, y] == 0):
            G[x, z, y] = P(blk)

    # ---- surfaces, beds, walls
    art = [_mc(shape(f["geometry"])) for f in _load("YLRE_Katu_ja_viherosat_kaikki_alue")
           if "Taidetukimuuri" in (f["properties"].get("lisatieto") or "")]
    art_mask = rasterize(art) if art else np.zeros((W, D), bool)
    counts = {}
    painted = np.zeros((W, D), bool)
    parts = sorted(_load("YLRE_Viherosat_alue"), key=lambda f: -(f["properties"].get("osan_pinta_ala") or 0))
    wall_cells = []
    for f in parts:        # big areas first, small details painted over them
        p = f["properties"]
        sub, mat = p.get("alatyyppi") or "", p.get("materiaali") or ""
        if p.get("paatyyppi") == "Silta":
            continue
        m = rasterize([_mc(shape(f["geometry"]))]) & free
        if not m.any():
            continue
        xs, zs = np.nonzero(m)
        if sub in WALLS:
            wall_cells.append((xs, zs, mat))
            continue
        blk = SURFACE.get((sub, mat)) or SURFACE.get(sub)
        if sub in BEDS or sub in FLOWER_BEDS:
            blk = "grass_block[snowy=false]"
        if blk is None:
            continue
        G[xs, zs, ytop[xs, zs]] = P(blk)
        painted[xs, zs] = True
        counts[sub] = counts.get(sub, 0) + len(xs)
        for x, z in zip(xs, zs):
            y = ytop[x, z] + 1
            if G[x, z, y] != 0:
                continue
            r = _h01(x + C.GX0, z + C.GZ0, 1)      # by world cell: same in every tile (tiled build)
            if sub in BEDS:
                put(x, z, y, "flowering_azalea_leaves[distance=1,persistent=true,waterlogged=false]"
                    if r < 0.25 else "azalea_leaves[distance=1,persistent=true,waterlogged=false]")
                if _h01(x + C.GX0, z + C.GZ0, 2) < 0.35:
                    put(x, z, y + 1, "azalea_leaves[distance=1,persistent=true,waterlogged=false]")
            elif sub in FLOWER_BEDS:
                put(x, z, y, ["allium", "cornflower", "oxeye_daisy", "azure_bluet", "pink_tulip",
                              "fern"][int(r * 6)])
            elif sub in MEADOW and r < 0.45:
                put(x, z, y, "short_grass" if r < 0.30 else
                    ["dandelion", "poppy", "oxeye_daisy", "cornflower", "azure_bluet"][int(r * 100) % 5])
    # paths the register doesn't break down (south part): OSM ways inside the parks
    osm, osm_line = ctx.get("osm", []), ctx.get("osm_line")
    ortho = ctx["ortho"].transpose(1, 0, 2)          # tiled build: the tile's ortho crop, [x, z] -> [z, x]
    from shapely.geometry import LineString
    for el in osm:
        t = el.get("tags", {})
        hw = t.get("highway")
        if el["type"] != "way" or hw not in ("cycleway", "footway", "path", "pedestrian") or t.get("bridge"):
            continue
        g = LineString(osm_line(el))
        wdt = {"cycleway": 3.0, "pedestrian": 5.0}.get(hw, 3.0 if hw == "footway" else 2.0)
        m = rasterize([g.buffer(wdt / 2, cap_style=2)]) & park & free & ~painted
        if not m.any():
            continue
        surf = t.get("surface", "")
        xs_, zs_ = np.nonzero(m)
        rgbm = ortho[np.clip(zs_, 0, ortho.shape[0] - 1), np.clip(xs_, 0, ortho.shape[1] - 1)].astype(int)
        bluish = np.median(rgbm[:, 2] - rgbm[:, 0]) > 12          # the blue route shows in the 2026 photo
        blk = ("light_blue_concrete" if bluish else
               "polished_andesite" if surf in ("asphalt", "paved", "concrete") else
               "cobblestone" if "sett" in surf or "stone" in surf else "light_gray_concrete_powder")
        xs, zs = np.nonzero(m)
        G[xs, zs, ytop[xs, zs]] = P(blk)
        for x, z in zip(xs, zs):              # clear plants on the path
            if G[x, z, ytop[x, z] + 1] in (P("short_grass"),):
                G[x, z, ytop[x, z] + 1] = 0
        counts["osm_paths"] = counts.get("osm_paths", 0) + len(xs)
    # retaining walls: from the ground up to one block over the highest ground next to them
    for xs, zs, mat in wall_cells:
        black = art_mask[xs, zs].any() or mat != "Betoni - valettu"
        x0, x1, z0, z1 = max(xs.min() - 3, 0), min(xs.max() + 4, W), max(zs.min() - 3, 0), min(zs.max() + 4, D)
        win = ytop[x0:x1, z0:z1]
        ok = free[x0:x1, z0:z1].copy()
        ok[xs - x0, zs - z0] = False                      # open ground next to the wall only
        top = int(win[ok].max() if ok.any() else win.max()) + 1
        for x, z in zip(xs, zs):
            if black:
                b = ["black_concrete", "polished_blackstone", "blackstone", "polished_basalt[axis=y]"][
                    (x // 2 + z // 3 + (x * z) % 3) % 4]
            else:
                b = "light_gray_concrete"
            for y in range(int(ytop[x, z]), top + 1):
                G[x, z, y] = P(b)
            ytop[x, z] = top
        counts["walls"] = counts.get("walls", 0) + len(xs)

    # ---- trees from the tree register (inside the parks)
    place_tree = ctx["place_tree"]
    trees = 0
    for f in _load("Puurekisteri_piste"):
        p = f["properties"]
        x, z = (int(v) for v in to_mc(*f["geometry"]["coordinates"][:2]))
        if not (2 <= x < W - 2 and 2 <= z < D - 2) or not park[x, z] or not free[x, z]:
            continue
        species = " ".join(v for v in (p.get("suku"), p.get("laji")) if v)
        nums = [int(n) for n in re.findall(r"\d+", p.get("kokoluokka") or "")]
        d = nums[-1] if nums else 10
        rng = np.random.default_rng(((x + C.GX0) * 100003 + (z + C.GZ0)) % (1 << 62))   # per tree, by world cell
        hgt = {True: rng.uniform(4.5, 6)}.get(d <= 10) or (rng.uniform(6, 8) if d <= 20 else
                                                         rng.uniform(8, 11) if d <= 30 else rng.uniform(10, 13))
        place_tree(G, x, z, int(ytop[x, z]) + 1, _tree_kind(species), hgt, rng)
        trees += 1

    # ---- furniture points
    fence = {}           # (x, z) -> (y, block base)
    for f in _load("YLRE_Viherosat_piste"):
        p = f["properties"]
        sub, mat = p.get("alatyyppi") or "", p.get("materiaali") or ""
        x, z = (int(v) for v in to_mc(*f["geometry"]["coordinates"][:2]))
        if not (1 <= x < W - 1 and 1 <= z < D - 1) or not free[x, z]:
            continue
        y = int(ytop[x, z]) + 1
        if sub == "Valaisimet":
            if "pollari" in mat:
                put(x, z, y, "andesite_wall[east=none,north=none,south=none,up=true,waterlogged=false,west=none]")
                put(x, z, y + 1, "lantern[hanging=false,waterlogged=false]")
            elif "upotettu" in mat:
                G[x, z, y - 1] = P("sea_lantern")
            else:
                for dy in range(4):
                    put(x, z, y + dy, "andesite_wall[east=none,north=none,south=none,up=true,"
                        "waterlogged=false,west=none]")
                put(x, z, y + 4, "lantern[hanging=false,waterlogged=false]")
        elif sub == "Kiintopenkki":
            put(x, z, y, "smooth_stone_slab[type=bottom,waterlogged=false]" if "paasi" in mat
                else "spruce_slab[type=bottom,waterlogged=false]")
        elif sub == "Jäteastiat":
            put(x, z, y, "barrel[facing=up,open=false]" if ("Syv" in mat or "H2" in mat) else "cauldron")
        elif sub == "Muut kalusteet ja varusteet" and ("Ilmastointi" in mat or "Huolto" in mat):
            put(x, z, y, "polished_andesite")                # ventilation shafts of the garage below
        elif sub == "Kivi":
            put(x, z, y, "andesite")
        elif sub in ("Kiipeilyteline", "Monitoimiteline", "Leikkiväline", "Liukumäki"):
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for dy in range(3 if sub != "Leikkiväline" else 2):
                        put(x + dx, z + dz, y + dy, "scaffolding[bottom=false,distance=0,waterlogged=false]")
        elif sub == "Keinu":
            for dx in (-1, 1):
                for dy in range(3):
                    put(x + dx, z, y + dy, "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            for dx in (-1, 0, 1):
                put(x + dx, z, y + 3, "oak_planks")
            put(x, z, y + 2, "chain[axis=y,waterlogged=false]")
            put(x, z, y + 1, "chain[axis=y,waterlogged=false]")
            put(x, z, y, "spruce_slab[type=top,waterlogged=false]")
        elif sub in ("Jousilelu",):
            put(x, z, y, "lime_terracotta")
        elif sub == "Karuselli":
            put(x, z, y, "oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]")
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if dx or dz:
                        put(x + dx, z + dz, y, "red_carpet")
        elif sub == "Katokset":
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if abs(dx) == 1 and abs(dz) == 1:
                        for dy in range(3):
                            put(x + dx, z + dz, y + dy, "dark_oak_fence[east=false,north=false,south=false,"
                                "waterlogged=false,west=false]")
                    put(x + dx, z + dz, y + 3, "dark_oak_slab[type=bottom,waterlogged=false]")
        elif sub in ("Koripalloteline", "Kuntoilutelineet", "Jalkapallomaali", "Lipputanko"):
            hh = {"Lipputanko": 8, "Koripalloteline": 4}.get(sub, 2)
            for dy in range(hh):
                put(x, z, y + dy, "iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
            if sub == "Koripalloteline":
                put(x, z, y + hh, "white_concrete")
        elif sub == "Palloseinä":
            for dx in (-2, -1, 0, 1, 2):
                for dy in range(3):
                    put(x + dx, z, y + dy, "light_gray_concrete")
        elif sub in ("Pöytä-penkki yhdistelmä", "Pöytä"):
            put(x, z, y, "spruce_slab[type=top,waterlogged=false]")
        elif sub == "Vesipiste":
            put(x, z, y, "polished_andesite")

    # ---- fences and rails
    for f in _load("YLRE_Viherosat_viiva"):
        p = f["properties"]
        sub, mat = p.get("alatyyppi") or "", p.get("materiaali") or ""
        if sub not in ("Verkkoaita", "Aidat", "Kaiteet"):
            continue
        g = _mc(shape(f["geometry"]))
        hh = 2 if sub in ("Verkkoaita", "Aidat") else 1
        wood = "puu" in mat
        for t in np.arange(0, g.length + 0.01, 0.4):
            q = g.interpolate(t)
            x, z = int(q.x), int(q.y)
            if 0 <= x < W and 0 <= z < D and free[x, z]:
                fence[(x, z)] = (int(ytop[x, z]) + 1, hh, wood)
    for (x, z), (y, hh, wood) in fence.items():
        con = {}
        for name, (dx, dz) in (("east", (1, 0)), ("west", (-1, 0)), ("south", (0, 1)), ("north", (0, -1))):
            con[name] = "true" if (x + dx, z + dz) in fence else "false"
        base = "spruce_fence" if wood else "iron_bars"
        for dy in range(hh):
            put(x, z, y + dy, f"{base}[east={con['east']},north={con['north']},south={con['south']},"
                f"waterlogged=false,west={con['west']}]")
    counts["trees"] = trees
    counts["fence_cells"] = len(fence)
    print("park:", counts)
    return park
