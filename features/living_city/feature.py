"""living_city: lived-in interiors, villagers, bells and vegetable plots for the whole map.

A thin feature over citylib.py (the rule-based generator) and cityplan.py (what is decided for the whole
map from the register and OSM). See research.md.
"""
import config as C
import extras

import citylib as L


def build(ctx):
    G = ctx["G"]
    core = ctx.get("living_core", "tile")
    if core == "tile":                                        # the tile's own regions (build.build_tile)
        core = (C.GX0 + C.MARGIN, C.GZ0 + C.MARGIN, C.GX0 + G.shape[0] - C.MARGIN, C.GZ0 + G.shape[1] - C.MARGIN)
    n_be, n_ent = len(ctx["block_entities"]), len(ctx["entities"])
    plans, wr, notes, yards = L.run(ctx, core)
    # what this tile writes (the items inside its core): exact numbers for totals.py
    inside = lambda it: core is None or (core[0] <= extras.position(it)[0] < core[2] and core[1] <= extras.position(it)[2] < core[3])
    written = dict(block_entities={}, mobs={}, villagers=[])
    for be in ctx["block_entities"][n_be:]:
        if inside(be):
            k = str(be["id"]).split(":")[-1]
            written["block_entities"][k] = written["block_entities"].get(k, 0) + 1
    for e in ctx["entities"][n_ent:]:
        if inside(e):
            k = str(e["id"]).split(":")[-1]
            written["mobs"][k] = written["mobs"].get(k, 0) + 1
            if k == "villager":
                x, y, z = extras.position(e)
                written["villagers"].append([x, y, z, str(e["VillagerData"]["profession"]).split(":")[-1]])
    return dict(buildings={str(r): wr.report[r] for r in plans}, skipped={str(r): w for r, w in notes.items()},
                bells=yards["bells"], plots=yards["plots"], times=yards["times"], core_items=written)
