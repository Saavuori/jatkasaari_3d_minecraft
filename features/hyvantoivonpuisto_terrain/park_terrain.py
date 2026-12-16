"""Finished-park terrain for Hyväntoivonpuisto's south part (park register parcel 9622).

The 2021 elevation model was taken while the south part was a building site. Its shape is already close to
the plan, but it is about 0.7 m low (no topsoil or surfacing yet) and up to 5 m low at the Rööriporkkana landing.
Spot heights and contour points read off plan VIO 5806/1 (data/raw/park/vio5806_heights.json) correct it:
residual = plan height - DEM at each point, spread with Gaussian weights (sigma SIGMA m) that fade to no
change away from the points, tapered to zero over EDGE m at the parcel edge, and added to the DEM inside the parcel only.
"""
import json

import numpy as np
import shapely
from shapely.geometry import shape

from config import RAW, to_mc

SIGMA = 9.0        # m, spread of each correction point
FADE = 0.08        # weight of "no change" (a lone point's correction fades out over ~2 sigma)
EDGE = 4.0         # m: the correction tapers to zero at the parcel edge, so the park meets the streets smoothly
PARCEL = 9622


def apply_plan_terrain(dem, rasterize):
    pts = json.load(open(RAW / "park" / "vio5806_heights.json", encoding="utf-8"))["points"]
    feats = json.load(open(RAW / "park" / "YLRE_Viheralue_alue.json", encoding="utf-8"))["features"]
    poly = next(shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(to_mc(c[:, 0], c[:, 1])))
                for f in feats if f["properties"].get("puistonumero") == PARCEL)
    mask = rasterize([poly])
    xs, zs = np.nonzero(mask)
    # plan points are in world blocks (the pilot grid); the tiled build shifts them into the tile grid
    import config as C
    px = np.array([p["x"] for p in pts]) - C.GX0; pz = np.array([p["z"] for p in pts]) - C.GZ0
    hs = np.array([p["h"] for p in pts])
    ok = (px >= 0) & (px < dem.shape[0]) & (pz >= 0) & (pz < dem.shape[1])
    if not len(xs) or not ok.any():
        return None
    px, pz, hs = px[ok], pz[ok], hs[ok]
    res = hs - dem[px.astype(int), pz.astype(int)]
    d2 = (xs[:, None] + 0.5 - px[None]) ** 2 + (zs[:, None] + 0.5 - pz[None]) ** 2
    w = np.exp(-d2 / (2 * SIGMA ** 2))
    corr = (w * res[None]).sum(1) / (w.sum(1) + FADE)
    from scipy.ndimage import distance_transform_edt
    dist = distance_transform_edt(mask)[xs, zs]
    corr *= np.clip((dist - 0.5) / EDGE, 0, 1)
    dem[xs, zs] += corr.astype(dem.dtype)
    after = hs - dem[px.astype(int), pz.astype(int)]
    inside = mask[px.astype(int), pz.astype(int)]
    rep = dict(cells=int(len(xs)), mean_raise=round(float(corr.mean()), 2), max_raise=round(float(corr.max()), 2),
               min_raise=round(float(corr.min()), 2),
               plan_error_before=round(float(np.abs(res[inside]).mean()), 2),
               plan_error_after=round(float(np.abs(after[inside]).mean()), 2))
    print("park terrain:", rep)
    return rep
