"""Dev tool (not part of the build): build the tile that holds the station with only this feature and save the
station's box of the final grid to data/work/rautatieasema_grid.npz for render_compare.py.

    .venv/Scripts/python features/rautatieasema/dev_build.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import numpy as np  # noqa: E402

import build as B  # noqa: E402
import config as C  # noqa: E402
import features as FT  # noqa: E402

AREA = (2253, -851, 2474, -572)
CORE = (2048, -1536, 3072, -512)


def main():
    feats = FT.discover(only=["rautatieasema"])
    out = {}

    def tracker(f, before, ctx):
        if f is None:
            G = ctx["G"]
            x0, z0, x1, z1 = AREA
            gx, gz = x0 - C.GX0, z0 - C.GZ0
            sub = np.asarray(G[gx:gx + (x1 - x0), gz:gz + (z1 - z0)])
            out["G"] = sub
            out["states"] = list(ctx["P"].states)
            out["ytop"] = np.asarray(ctx["ytop"][gx:gx + (x1 - x0), gz:gz + (z1 - z0)])
        elif before is not None and f.id == "rautatieasema":
            out["before"] = np.asarray(before[AREA[0] - C.GX0:AREA[2] - C.GX0, AREA[1] - C.GZ0:AREA[3] - C.GZ0])

    t0 = time.time()
    summary = B.build_tile(CORE, False, feats, tracker=tracker)
    np.savez_compressed(ROOT / "data" / "work" / "rautatieasema_grid.npz", G=out["G"], before=out["before"],
                        ytop=out["ytop"], states=np.array(out["states"]), area=np.array(AREA))
    print("saved", time.time() - t0, "s")


if __name__ == "__main__":
    main()
