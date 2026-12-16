"""Test + review images for landmark_hitas_aruba.py on the cached generic tile (data/work/hitas/).

    python scripts/test_hitas_aruba.py          # needs data/work/hitas/tile_cache.npz (test_hitas_common.py)

Writes data/work/hitas/aruba_views.png (top view, both street elevations and the courtyard elevation next to
the architect's drawings), aruba_inside.png (2nd floor slice, ground floor slice, sections) and
aruba_persp.png. Also checks the all-or-nothing rule on a shifted grid and the palette budget.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                          # noqa: E402
import landmark_hitas_aruba as L            # noqa: E402
import test_hitas_common as T               # noqa: E402

RAW = C.RAW / "hitas" / "aruba"


def main():
    G, states, rep, P, G0 = T.run_cached(L)
    assert rep.get("grid_box"), rep
    new = T.new_states(states)
    print("new block states vs out/palette.json:", len(new))
    for s in new:
        print("   ", s)
    cols = T.colours(states)
    s = 6
    top = T.top_view(G, cols, (360, 1370, 460, 1480), 4)
    sw = T.elevation(G, cols, L, ("a", -12, 1, -2, 56, False), s=s, y0=L.GB - 2, y1=L.GB + 23)
    nw = T.elevation(G, cols, L, ("b", -12, 1, -2, 28, True), s=s, y0=L.GB - 2, y1=L.GB + 23)
    ne = T.elevation(G, cols, L, ("a", 40, -1, 12, 56, True), s=s, y0=L.GB - 2, y1=L.GB + 23, depth=30)
    se = T.elevation(G, cols, L, ("b", 70, -1, -2, 28, False), s=s, y0=L.GB - 2, y1=L.GB + 23, depth=60)
    W = 900
    views = T.stack([
        T.label(T.side_by_side([T.fit(top, 420), T.reference(RAW / "kadulta_small.jpg", 470)]),
                "top view (north up) | brochure street view"),
        T.label(T.fit(sw, W), "Barbadoksenkatu (south-west) elevation, model"),
        T.label(T.reference(RAW / "elev_sw.png", W), "LMA elevation, Barbadoksenkatu"),
        T.label(T.side_by_side([T.fit(nw, 440), T.reference(RAW / "elev_nw.png", 440)]),
                "Kanariankatu (north-west): model | LMA"),
        T.label(T.side_by_side([T.fit(ne, 440), T.reference(RAW / "elev_ne.png", 440)]),
                "courtyard face of the Barbadoksenkatu wing: model | LMA"),
        T.label(T.side_by_side([T.fit(se, 440), T.reference(RAW / "elev_se.png", 440)]),
                "south-east: gable + courtyard face of the Kanariankatu wing: model | LMA"),
    ])
    T.OUT.mkdir(parents=True, exist_ok=True)
    views.save(T.OUT / "aruba_views.png")
    # inside
    f1 = T.floor_slice(G, cols, L, L.GB + 5, (-2, 28), (-2, 56), 6)
    f0 = T.floor_slice(G, cols, L, L.GB + 2, (-2, 28), (-2, 56), 6)
    f5 = T.floor_slice(G, cols, L, L.GB + 17, (-2, 28), (-2, 56), 6)
    sec = T.section(G, cols, L, "a", 10.0, -2, 56, s=6, y0=L.GB - 2, y1=L.GB + 23)
    secb = T.section(G, cols, L, "b", 10.6, -14, 28, s=6, y0=L.GB - 2, y1=L.GB + 23)
    inside = T.stack([T.label(f1, "2nd floor (y GB+5), a up / b right"),
                      T.label(T.reference(RAW / "plan_2krs.png", 700), "LMA 2nd floor plan (b down)"),
                      T.label(f0, "ground floor (y GB+2)"), T.label(f5, "6th floor (y GB+17): sauna"),
                      T.label(T.fit(sec, 900), "section a = 10 (stairs A and B)"),
                      T.label(T.fit(secb, 600), "section b = 10.6 (stair A)")])
    inside.save(T.OUT / "aruba_inside.png")
    p1 = T.perspective(G, cols, L, (-40, -30, 25), (10, 25, 8), 60)
    p2 = T.perspective(G, cols, L, (55, 70, 30), (10, 25, 8), 60)
    T.stack([T.label(p1, "from Kanariankatu x Barbadoksenkatu"), T.label(p2, "from the courtyard (south-east)")]
            ).save(T.OUT / "aruba_persp.png")
    print("wrote", T.OUT / "aruba_views.png", T.OUT / "aruba_inside.png", T.OUT / "aruba_persp.png")

    # all or nothing: a grid that cuts the building must leave everything untouched
    d = np.load(T.CACHE)
    ox, oz = (int(v) for v in d["origin"])
    gx0 = int(rep["world_box"][0]) + 20                     # grid starts inside the building
    C.set_grid(gx0, oz)
    part = d["G"][gx0 - ox:].copy()
    before = part.copy()
    r2 = L.build(part, P, d["ytop"][gx0 - ox:])
    assert "outside" in r2["notes"][0] and (part == before).all(), r2
    print("partial grid -> untouched:", r2)
    C.set_grid(ox, oz)


if __name__ == "__main__":
    main()
