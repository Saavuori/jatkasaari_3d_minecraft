"""Test + review images for landmark_hitas_atolli.py on the cached generic tile (data/work/hitas/).

    python scripts/test_hitas_atolli.py         # needs data/work/hitas/tile_cache.npz (test_hitas_common.py)

Writes data/work/hitas/atolli_views.png (top view next to the 2026 orthophoto, Kiribatinkatu and
Kanariankatu elevations and the courtyard faces next to the architects' drawings), atolli_inside.png and
atolli_persp.png; checks the all-or-nothing rule on a grid that cuts the building and the palette budget.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                          # noqa: E402
import landmark_hitas_atolli as L           # noqa: E402
import test_hitas_common as T               # noqa: E402

RAW = C.RAW / "hitas" / "atolli"


def main():
    G, states, rep, P, G0 = T.run_cached(L)
    assert rep.get("grid_box"), rep
    new = T.new_states(states)
    print("new block states vs out/palette.json:", len(new))
    for s in new:
        print("   ", s)
    cols = T.colours(states)
    s = 6
    y0, y1 = L.GB - 2, L.GB + 23
    top = T.top_view(G, cols, (430, 1330, 540, 1450), 4)
    ortho = Image.open(RAW / "ortho2026_10cm.jpg").convert("RGB")   # bbox 25494820..940 E, 6671050..170 N
    ortho = ortho.crop((100, 0, 1200, 1200)).resize((top.width, top.height))  # x 430..540 = E +10..+120
    west = T.elevation(G, cols, L, ("b", -16, 1, -2, 82, False), s=s, y0=y0, y1=y1)
    north = T.elevation(G, cols, L, ("a", -12, 1, -4, 26, True), s=s, y0=y0, y1=y1)
    east = T.elevation(G, cols, L, ("b", 23.8, -1, 10, 82, True), s=s, y0=y0, y1=y1, depth=26)
    cnorth = T.elevation(G, cols, L, ("a", 46, 1, -12, 23, True), s=s, y0=y0, y1=y1, depth=10)
    W = 900
    views = T.stack([
        T.label(T.side_by_side([top, ortho]), "top view (north up) | orthophoto 2026"),
        T.label(T.fit(west, W), "Kiribatinkatu (west) elevation, model: AB left, C right"),
        T.label(T.reference(RAW / "elev_w.png", W), "Korhonen & Penttinen, west elevation"),
        T.label(T.side_by_side([T.fit(north, 440), T.reference(RAW / "elev_n.png", 440)]),
                "Kanariankatu (north): model | drawing"),
        T.label(T.fit(east, W), "courtyard faces seen from the plot edge (b = 23.8, Heka in front cut away), model: C left, B and A right"),
        T.label(T.side_by_side([T.reference(RAW / "elev_e_c.png", 440), T.reference(RAW / "elev_e_ab.png", 440)]),
                "drawings: C east face | AB east face"),
        T.label(T.side_by_side([T.fit(cnorth, 440), T.reference(RAW / "elev_c_north.png", 440)]),
                "C north face with the gallery: model | drawing"),
    ])
    T.OUT.mkdir(parents=True, exist_ok=True)
    views.save(T.OUT / "atolli_views.png")
    f1 = T.floor_slice(G, cols, L, L.GB + 5, (-4, 82), (-13, 26), 6)
    f0 = T.floor_slice(G, cols, L, L.GB + 1, (-4, 82), (-13, 26), 6)
    sec = T.section(G, cols, L, "b", 7.0, -2, 82, s=6, y0=y0, y1=y1)
    inside = T.stack([T.label(f1, "2nd floor of AB (y GB+5), a up / b right"),
                      T.label(T.reference(RAW / "plan_2krs_ab.png", 600), "AB 2nd floor plan"),
                      T.label(f0, "ground floor (y GB+1)"), T.label(T.fit(sec, 900), "section b = 7 (stairs B, C)")])
    inside.save(T.OUT / "atolli_inside.png")
    p1 = T.perspective(G, cols, L, (-30, -45, 22), (30, 5, 6), 60)
    p2 = T.perspective(G, cols, L, (50, 23, 14), (18, 8, 7), 70)
    T.stack([T.label(p1, "from Kanariankatu x Kiribatinkatu"), T.label(p2, "from the courtyard (south-east)")]
            ).save(T.OUT / "atolli_persp.png")
    print("wrote", T.OUT / "atolli_views.png", T.OUT / "atolli_inside.png", T.OUT / "atolli_persp.png")

    d = np.load(T.CACHE)
    ox, oz = (int(v) for v in d["origin"])
    gz0 = int(rep["world_box"][1]) + 30                     # grid starts inside the buildings
    C.set_grid(ox, gz0)
    part = d["G"][:, gz0 - oz:].copy()
    before = part.copy()
    r2 = L.build(part, P, d["ytop"][:, gz0 - oz:])
    assert "outside" in r2["notes"][0] and (part == before).all(), r2
    print("partial grid -> untouched:", r2)
    C.set_grid(ox, oz)


if __name__ == "__main__":
    main()
