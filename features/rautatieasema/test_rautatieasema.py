"""Checks for the rautatieasema feature.

    .venv/Scripts/python features/rautatieasema/dev_build.py          # builds the station tile, no writes (~1-2 min)
    .venv/Scripts/python features/rautatieasema/test_rautatieasema.py  # runs the checks below (pytest works too)

The frame tests need only footprint.json. The block tests read data/work/rautatieasema_grid.npz from dev_build.py
and are skipped when it is missing.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
import feature as F  # noqa: E402

GRID = ROOT / "data" / "work" / "rautatieasema_grid.npz"
YG = 66                      # hall floor / forecourt block y


def world(u, v):
    p = F.O + F.U * u + F.V * v
    return int(np.floor(p[0])), int(np.floor(p[1]))


def test_frame_is_orthonormal_and_matches_register():
    assert abs(F.U @ F.V) < 1e-6 and abs(np.linalg.norm(F.U) - 1) < 1e-6 and abs(np.linalg.norm(F.V) - 1) < 1e-6
    poly = F.footprint_polygon()
    assert 14500 < poly.area < 15000                      # register footprint 14,775 m2 (courtyard 1,796 m2 excluded)
    pts = np.array(poly.exterior.coords) - F.O
    u, v = pts @ F.U, pts @ F.V
    assert -6 < u.min() < -4 and 166 < u.max() < 169      # west portal pylons .. railway board building east face
    assert -16.5 < v.min() < -15 and 217 < v.max() < 220  # main portal pylons .. Vilhonkatu
    assert len(poly.interiors) == 1                       # courtyard of the railway board building


def _grid():
    if not GRID.exists():
        return None
    d = np.load(GRID)
    return d["G"], list(d["states"]), tuple(int(a) for a in d["area"])


def _at(g, x, y, z):
    G, states, (x0, z0, _, _) = g
    return states[G[x - x0, z - z0, y]].replace("minecraft:", "").split("[")[0]


def test_blocks():
    g = _grid()
    if g is None:
        print("skip block checks: run dev_build.py first")
        return
    G, states, (x0, z0, _, _) = g
    air = np.array([s.split("[")[0] in ("minecraft:air", "minecraft:light") for s in states])
    # tower top 48 m above the square, copper
    tw = ~air[G[2395 - x0:2410 - x0, -640 - z0:-625 - z0]]
    assert np.argwhere(tw)[:, 2].max() == YG + 48
    assert _at(g, 2402, 114, -632) == "oxidized_cut_copper"
    # clock faces at h 33 on the tower
    clock = [_at(g, x, YG + 33, z) for x in range(2395, 2410) for z in range(-640, -624)]
    assert "black_concrete" in clock and "yellow_concrete" in clock
    # main hall: polished floor, open to the vault, vault crest at about y 86-87 (mesh 85-87)
    assert _at(g, 2351, YG, -616) in ("polished_andesite", "polished_granite")
    assert _at(g, 2351, YG + 5, -616) == "air"
    hall = G[2351 - x0, -616 - z0]
    assert YG + 19 <= np.nonzero(~air[hall])[0].max() <= YG + 22
    # main arch: open from the doors to the arch head, portal top about h 24
    assert all(_at(g, 2351, y, -600) == "air" for y in range(YG + 1, YG + 16))
    assert _at(g, 2351, YG + 23, -600) == "oxidized_cut_copper"
    # a Lantern Carrier on the west pylon, with its lamp
    assert _at(g, 2336, YG + 11, -592) == "polished_andesite"
    assert _at(g, 2336, YG + 9, -591) == "sea_lantern"
    # Asematunneli stair and corridor (tunnel level floor y 59, headroom to y 65)
    assert _at(g, 2346, YG - 7, -598) == "polished_andesite"
    assert all(_at(g, 2346, y, -598) in ("air", "light") for y in range(YG - 6, YG))
    # the glass roof over the platforms at y 76
    roof = [_at(g, x, YG + 10, -700) for x in range(2330, 2380)]
    assert roof.count("glass") + roof.count("light_gray_concrete") > 40


if __name__ == "__main__":
    test_frame_is_orthonormal_and_matches_register()
    test_blocks()
    print("ok")
