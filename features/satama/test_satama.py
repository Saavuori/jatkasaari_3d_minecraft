"""Tests for the satama feature (no data files needed; runs in seconds).

    .venv/Scripts/python features/satama/test_satama.py        # or: python -m pytest features/satama

1. Tile consistency: the whole feature built on two synthetic grids with different origins (as two tiles would)
   writes the same block in every cell both of them write, and writes nothing outside its area.
2. Megastar: no satama structure lies in Megastar's hull; the gangway ends and the linkspan face meet the door
   coordinates the megastar feature gives; nothing is built in the water in front of LJ7 except the quay structures.
3. Victoria: nothing is written in Victoria's hull.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import config as C                 # noqa: E402
from blocks import Palette         # noqa: E402
import satama_kit as K             # noqa: E402
import satama_west as W            # noqa: E402

H = 128


def synthetic_ctx(gx0, gz0, w, d, P):
    """Flat quay at y 65 with the LJ7 sea (t > 0 of the quay line E7) and sea east of x 1100."""
    C.GX0, C.GZ0 = gx0, gz0
    xs = np.arange(w)[:, None] + gx0 + 0.5
    zs = np.arange(d)[None, :] + gz0 + 0.5
    t = (xs - W.E7.o[0]) * W.E7.v[0] + (zs - W.E7.o[1]) * W.E7.v[1]
    sea = (t > 0) | (xs > 1100)
    ytop = np.where(sea, 62, 65).astype(np.int32)
    G = np.zeros((w, d, H), np.uint16)
    G[:, :, :52] = P("stone")
    G[sea, 52:63] = P("water[level=0]")
    G[~sea, 52:66] = P("gray_concrete")
    label = np.zeros((w, d), np.int64)
    mesh = {"top": np.full((w, d), -999, np.int32)}
    return dict(G=G, P=P, ytop=ytop, sea=sea, label=label, mesh=mesh, ortho=np.zeros((w, d, 3), np.uint8),
                footprint=np.zeros((w, d), bool), tree_skip=np.zeros((w, d), bool))


def build_west(gx0, gz0, w=640, d=640):
    P = Palette()
    ctx = synthetic_ctx(gx0, gz0, w, d, P)
    wr = K.Writer(ctx, exclude_polys=[W.VICTORIA, W.MEGASTAR], core_only=False)
    before = ctx["G"].copy()
    notes = []
    info = W.build(wr, notes)
    changed = ctx["G"] != before
    return ctx, P, changed, info, wr


def test_tile_consistency():
    a, Pa, ca, _, wa = build_west(512, 1472)
    b, Pb, cb, _, wb = build_west(640, 1600)
    # overlap of the two grids in world coordinates
    x0, z0, x1, z1 = 640, 1600, 512 + 640, 1472 + 640
    sa = a["G"][x0 - 512:x1 - 512, z0 - 1472:z1 - 1472]
    sb = b["G"][x0 - 640:x1 - 640, z0 - 1600:z1 - 1600]
    wa_ = ca[x0 - 512:x1 - 512, z0 - 1472:z1 - 1472]
    wb_ = cb[x0 - 640:x1 - 640, z0 - 1600:z1 - 1600]
    both = wa_ & wb_
    na = np.array(Pa.states)[sa[both]]
    nb = np.array(Pb.states)[sb[both]]
    assert both.sum() > 10000, both.sum()
    bad = int((na != nb).sum())
    assert bad == 0, f"{bad} blocks differ between the two tile origins"
    # a cell one grid writes and the other also holds in an allowed square must be written by both
    ok_both = wa.allowed[x0 - 512:x1 - 512, z0 - 1472:z1 - 1472] & wb.allowed[x0 - 640:x1 - 640, z0 - 1600:z1 - 1600]
    only = (wa_.any(axis=2) ^ wb_.any(axis=2)) & ok_both
    assert only.sum() == 0, f"{only.sum()} columns written by only one of the tiles"


def test_megastar_joints():
    ctx, P, changed, info, wr = build_west(640, 1600)
    hull = W.Polygon(W.MEGASTAR)
    cols = np.argwhere(changed.any(axis=2))
    import shapely
    inside = shapely.contains_xy(hull.buffer(-0.5), cols[:, 0] + 640 + 0.5, cols[:, 1] + 1600 + 0.5)
    assert inside.sum() == 0, f"{inside.sum()} columns written inside Megastar's hull"
    # gangway ends at the hull faces of the passenger doors (megastar: deck 7 (919.0, 1804.4) floor 80,
    # deck 8 (870.2, 1895.8) floor 86)
    gw = {g["floor_y"]: g for g in info["lj7_gangways"]}
    for fy, (hx, hz) in ((80, (919.0, 1804.4)), (86, (870.2, 1895.8))):
        g = gw[fy]
        cx = np.mean([c[0] + 0.5 for c in g["end_cells_xz"]])
        cz = np.mean([c[1] + 0.5 for c in g["end_cells_xz"]])
        assert np.hypot(cx - hx, cz - hz) < 2.0, (fy, cx, cz)
    # linkspan face on the stern doors' line (deck 3 from (963.3, 1770.9) to (945.6, 1761.5))
    sp = info["lj7_linkspan"]
    a, b = np.array(sp["face_from_xz"]), np.array(sp["face_to_xz"])
    for p in ((963.3, 1770.9), (945.6, 1761.5)):
        e, q = b - a, np.array(p) - a
        d = abs(e[0] * q[1] - e[1] * q[0]) / np.hypot(*e)
        assert d < 1.0, d
    assert sp["deck_top_y"] == 65 and sp["upper_deck_top_y"] == 72


def test_lj7_water_free():
    """In front of the linkspan face (toward the ship) nothing is written over the water above the sea top."""
    ctx, P, changed, info, wr = build_west(640, 1600)
    f = W.LJ7_SPAN
    n = 0
    for x, z in K.cells_in(f.rect(-60.0, -3.5, -12.0, 12.0)):
        lx, lz = x - 640, z - 1600
        if 0 <= lx < changed.shape[0] and 0 <= lz < changed.shape[1]:
            n += int(changed[lx, lz, 63:].sum())
    assert n == 0, n


def test_victoria():
    ctx, P, changed, info, wr = build_west(512, 1472)
    import shapely
    cols = np.argwhere(changed.any(axis=2))
    inside = shapely.contains_xy(W.Polygon(W.VICTORIA).buffer(-0.5), cols[:, 0] + 512 + 0.5,
                                 cols[:, 1] + 1472 + 0.5)
    assert inside.sum() == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
