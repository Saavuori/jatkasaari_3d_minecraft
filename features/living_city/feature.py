"""living_city: lived-in interiors, villagers, bells and vegetable plots for the whole map.

A thin feature over citylib.py (the rule-based generator) and cityplan.py (what is decided for the whole
map from the register and OSM). See research.md.
"""
import config as C

import citylib as L


def build(ctx):
    G = ctx["G"]
    core = ctx.get("living_core", "tile")
    if core == "tile":                                        # the tile's own regions (build.build_tile)
        core = (C.GX0 + C.MARGIN, C.GZ0 + C.MARGIN, C.GX0 + G.shape[0] - C.MARGIN, C.GZ0 + G.shape[1] - C.MARGIN)
    plans, wr, notes, yards = L.run(ctx, core)
    tot = {}
    for r, c in wr.report.items():
        for k, v in c.items():
            if isinstance(v, int) and not isinstance(v, bool):
                tot[k] = tot.get(k, 0) + v
    return dict(buildings={str(r): wr.report[r] for r in plans}, skipped={str(r): w for r, w in notes.items()},
                bells=yards["bells"], plots=yards["plots"], times=yards["times"], totals=tot)
