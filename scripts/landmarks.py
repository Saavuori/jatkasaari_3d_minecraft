"""Hand-researched landmarks that the generic building step can't express.

Called from build.py after buildings and trees:  build_landmarks(ctx) -> list of report dicts.

Kuplahalli (Jätkäsaaren kuplahalli, PPJ, Hyväntoivonkatu 1, built 2020)
- Air-supported dome over a full-size artificial-turf football pitch 100 x 64 m (Lipas 605847 via the
  city service map, unit 64734). A gym area at one end of the pitch, a warm-up area at the other.
- Footprint: the city's building register polygon ("Halli", 8634 m2), which matches the white dome
  segmented from the 2026 orthophoto (117 x 79 m, 8913 m2 convex hull).
- Height 18 m: fitted to the dome's shadow band on its north-east side in the 2026 orthophoto
  (sun 39.9 deg at noon, 14-17 Apr 2026), profile = quarter ellipse from the edge to the ridge.
"""
import json

import numpy as np
import shapely
from scipy import ndimage
from shapely.geometry import Point, shape

from config import RAW, to_mc

KUPLAHALLI = dict(
    name="Kuplahalli",
    match=(25495402, 6671234),       # service-map point of unit 64734 (EPSG:3879)
    height=18,
    pitch=(100, 64),
    entrance_toward=(25495440, 6671270),   # service building (changing rooms) north-east of the dome
)


def _register_footprint(point_en):
    feats = json.load(open(RAW / "Rakennukset_alue_rekisteritiedot.json", encoding="utf-8"))["features"]
    px, pz = to_mc(*point_en)
    best = None
    for f in feats:
        g = shapely.transform(shape(f["geometry"]), lambda c: np.column_stack(to_mc(c[:, 0], c[:, 1])))
        d = g.distance(Point(px, pz))
        if (f["properties"].get("tyyppi") == "Halli" or g.area > 5000) and (best is None or d < best[0]):
            best = (d, g)
    return best[1] if best and best[0] < 30 else None


def build_kuplahalli(ctx, spec=KUPLAHALLI):
    G, P, ytop, rasterize = ctx["G"], ctx["P"], ctx["ytop"], ctx["rasterize"]
    W, D, H = G.shape
    foot_poly = _register_footprint(spec["match"])
    if foot_poly is None:
        return dict(name=spec["name"], notes=["register footprint not found"])
    bx0, bz0, bx1, bz1 = foot_poly.bounds
    if bx0 < 0 or bz0 < 0 or bx1 > W or bz1 > D:
        # tiled build: only a tile whose grid holds the whole hall builds it (core + margin covers it)
        return dict(name=spec["name"], notes=["register footprint not found"])
    foot = rasterize([foot_poly])
    xs, zs = np.nonzero(foot)
    floor = int(np.median(ytop[xs, zs]))
    # dome profile: quarter ellipse from the edge (vertical) to the ridge
    d = ndimage.distance_transform_edt(foot)
    R = d.max()
    h = spec["height"] * np.sqrt(np.clip(1 - (1 - np.minimum(d / R, 1)) ** 2, 0, 1))
    hs = np.where(foot, floor + np.maximum(np.rint(h).astype(int), 1), 0)
    # lowest neighbour height, so the shell has no holes where it steps
    nb = hs.copy()
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        sh = np.roll(np.roll(hs, dx, 0), dz, 1)
        sh = np.where(np.roll(np.roll(foot, dx, 0), dz, 1), sh, floor)
        nb = np.minimum(nb, sh)

    air, shell = 0, P("white_wool")
    turf, line, margin = P("green_concrete"), P("white_concrete"), P("gray_concrete")
    gym, track = P("black_concrete"), P("red_concrete")
    light = P("light[level=15,waterlogged=false]")

    # pitch frame: long axis of the footprint
    c = np.array([xs.mean() + 0.5, zs.mean() + 0.5])
    cov = np.cov(np.vstack([xs + 0.5 - c[0], zs + 0.5 - c[1]]))
    u = np.linalg.eigh(cov)[1][:, 1]
    n = np.array([-u[1], u[0]])
    rel = np.c_[xs + 0.5 - c[0], zs + 0.5 - c[1]]
    a, b = rel @ u, rel @ n                 # along / across the pitch, metres from the centre
    L2, W2 = spec["pitch"][0] / 2, spec["pitch"][1] / 2

    for x, z, al, ac in zip(xs, zs, a, b):
        G[x, z, floor + 1:] = air
        G[x, z, max(floor - 3, 0):floor] = P("stone")
        on_pitch = abs(al) <= L2 and abs(ac) <= W2
        blk = turf if on_pitch else (gym if al > L2 else track if al < -L2 else margin)
        if on_pitch:
            r = np.hypot(al, ac)
            lines = (abs(abs(al) - L2) < 0.5 or abs(abs(ac) - W2) < 0.5 or abs(al) < 0.5
                     or abs(r - 9.15) < 0.5
                     or (abs(abs(al) - (L2 - 16.5)) < 0.5 and abs(ac) <= 20.16)
                     or (abs(ac) - 20.16 < 0.5 and abs(ac) > 19.66 and abs(al) >= L2 - 16.5)
                     or (abs(abs(al) - (L2 - 5.5)) < 0.5 and abs(ac) <= 9.16)
                     or (abs(ac) - 9.16 < 0.5 and abs(ac) > 8.66 and abs(al) >= L2 - 5.5)
                     or (abs(abs(al) - (L2 - 11)) < 0.5 and abs(ac) < 0.5))
            if lines:
                blk = line
        G[x, z, floor] = blk
        top = hs[x, z]
        G[x, z, nb[x, z]:top + 1] = shell
        G[x, z, top + 1:] = air
    # goals: 7.32 m wide, 2.44 m high frames on both goal lines
    for sgn in (-1, 1):
        for t in np.arange(-3.66, 3.67, 0.5):
            for k in (0, 1, 2):
                p = c + u * sgn * (L2 + 0.4) + n * t
                x, z = int(p[0]), int(p[1])
                if abs(abs(t) - 3.66) < 0.5 or k == 2:
                    G[x, z, floor + 1 + k] = line
    # lights under the roof on a 10 m grid (no dark spots for mobs)
    for x, z in zip(xs, zs):
        if x % 10 == 0 and z % 10 == 0 and hs[x, z] - floor > 8:
            G[x, z, floor + 7] = light
    # entrance (airlock box) on the side facing the service building
    ex, ez = to_mc(*spec["entrance_toward"])
    edge = foot & ~ndimage.binary_erosion(foot)
    exs, ezs = np.nonzero(edge)
    i = int(np.argmin((exs - ex) ** 2 + (ezs - ez) ** 2))
    gx, gz = exs[i], ezs[i]
    out = np.array([ex - gx, ez - gz], float)
    out /= np.linalg.norm(out) or 1
    for step in range(-4, 4):
        for side in (-2, -1, 0, 1, 2):
            px = gx + out[0] * step - out[1] * side
            pz = gz + out[1] * step + out[0] * side
            x, z = int(round(px)), int(round(pz))
            if not (0 <= x < W and 0 <= z < D):
                continue
            for y in range(floor + 1, floor + 5):
                if abs(side) == 2 or y == floor + 4:
                    G[x, z, y] = P("white_concrete")
                else:
                    G[x, z, y] = air
            G[x, z, floor] = margin
    return dict(name=spec["name"], footprint_m2=round(foot_poly.area), floor_y=floor,
                ridge_y=int(hs.max()), notes=["dome from register footprint + 2026 photo shadow fit"])


def build_landmarks(ctx):
    from bunkkeri import build_bunkkeri
    from ship_victoria import build_victoria
    from landmark_naurunkatu1 import build_naurunkatu1
    from landmark_skywheel import build_skywheel
    from landmark_hitas_aruba import build_aruba
    from landmark_hitas_atolli import build_atolli
    from landmark_hitas_ahdinlaituri import build_ahdinlaituri
    return [build_kuplahalli(ctx), build_bunkkeri(ctx), build_victoria(ctx), build_naurunkatu1(ctx),
            build_skywheel(ctx), build_aruba(ctx), build_atolli(ctx), build_ahdinlaituri(ctx)]
