"""Test + review images for landmark_hitas_ahdinlaituri.py on the cached generic tile (data/work/hitas/).

    python scripts/test_hitas_ahdinlaituri.py   # needs data/work/hitas/tile_cache.npz (test_hitas_common.py)

Writes data/work/hitas/ahdinlaituri_views.png (top view next to the 2026 orthophoto, the Melkinlaituri,
Länsisatamankatu, park and north-street elevations next to the architects' drawings),
ahdinlaituri_inside.png (A 3rd floor next to its plan, ground floor, section through the tower) and
ahdinlaituri_persp.png; checks the all-or-nothing rule on a grid that cuts the building and the palette budget.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                          # noqa: E402
import landmark_hitas_ahdinlaituri as L     # noqa: E402
import test_hitas_common as T               # noqa: E402

RAW = C.RAW / "hitas" / "ahdinlaituri"


def main():
    G, states, rep, P, G0 = T.run_cached(L)
    assert rep.get("grid_box"), rep
    print(rep)
    new = T.new_states(states)
    print("new block states vs out/palette.json:", len(new))
    for s in new:
        print("   ", s)
    cols = T.colours(states)
    s = 5
    y0, y1 = 62, 118
    top = T.top_view(G, cols, (770, 1280, 910, 1380), 4)
    ortho = Image.open(RAW / "ortho2026_10cm.jpg").convert("RGB")   # bbox 25495140..320 E, 6671090..250 N
    ortho = ortho.crop((300, 300, 1700, 1300)).resize((top.width, top.height))   # x 770..910, z 1280..1380
    south = T.elevation(G, cols, L, ("b", -34, 1, -5, 86, False), s=s, y0=y0, y1=y1, depth=36)
    east = T.elevation(G, cols, L, ("a", 92, -1, -28, 16, True), s=s, y0=y0, y1=y1, depth=30)
    west = T.elevation(G, cols, L, ("a", -14, 1, -2, 78, True), s=s, y0=y0, y1=y1, depth=24)
    north = T.elevation(G, cols, L, ("b", 79, -1, -2, 52, True), s=s, y0=y0, y1=y1, depth=25)
    court = T.elevation(G, cols, L, ("b", 13.5, -1, 30, 84, True), s=s, y0=y0, y1=y1, depth=30)
    W = 900
    views = T.stack([
        T.label(T.side_by_side([top, ortho]), "top view (north up) | orthophoto 2026"),
        T.label(T.side_by_side([T.fit(south, 440), T.reference(RAW / "elev_se_abc.png", 440)]),
                "Melkinlaituri (south-east): model C | link | A  -  drawing"),
        T.label(T.side_by_side([T.fit(east, 440), T.reference(RAW / "elev_ne.png", 440)]),
                "Länsisatamankatu (north-east): model A end | B  -  drawing (left half)"),
        T.label(T.side_by_side([T.fit(west, 440), T.reference(RAW / "elev_w.png", 440)]),
                "park side (west): model C | D | E  -  drawing"),
        T.label(T.side_by_side([T.fit(north, 440), T.reference(RAW / "elev_n.png", 440)]),
                "north street (E north face): model  -  drawing (brochure p. 8, lower)"),
        T.label(T.side_by_side([T.fit(court, 440), T.reference(RAW / "elev_nw_court_ac.png", 440)]),
                "courtyard faces of A and B (from b = 13.5): model  -  drawing A/C court side"),
        T.label(T.side_by_side([T.reference(RAW / "ahdinlaituri_lansisatamankatu_41_01_kari_palsila_small.jpg", 440),
                                T.reference(RAW / "ahdinlaituri_lansisatamankatu_41_03_kari_palsila_small.jpg", 440)]),
                "photos (Kari Palsila): from the south-east | from the park"),
    ])
    T.OUT.mkdir(parents=True, exist_ok=True)
    views.save(T.OUT / "ahdinlaituri_views.png")
    f3 = T.floor_slice(G, cols, L, 76, (40, 84), (-26, -8), 8)
    f0 = T.floor_slice(G, cols, L, 70, (-4, 84), (-26, 76), 4)
    sec = T.section(G, cols, L, "b", -17.0, 36, 84, s=5, y0=y0, y1=y1)
    inside = T.stack([T.label(f3, "tower A 3rd floor (y 76), a up / b right (the plan below has the wedge end at the top)"),
                      T.label(T.reference(RAW / "plan_3krs_a.png", 500), "A 3rd floor plan (A6)"),
                      T.label(f0, "y 70: ground floors of A/B/D, 2nd floor of C"),
                      T.label(T.fit(sec, 700), "section b = -17 through tower A (stairs, corridor)")])
    inside.save(T.OUT / "ahdinlaituri_inside.png")
    p1 = T.perspective(G, cols, L, (110, -75, 30), (50, 0, 18), 60)
    p2 = T.perspective(G, cols, L, (-40, 70, 25), (20, 30, 10), 60)
    p3 = T.perspective(G, cols, L, (22, 40, 14), (60, -5, 14), 75)
    T.stack([T.label(p1, "from Melkinlaituri / Länsisatamankatu (south-east)"),
             T.label(p2, "from the park (north-west)"), T.label(p3, "courtyard towards A and B")]
            ).save(T.OUT / "ahdinlaituri_persp.png")
    print("wrote", T.OUT / "ahdinlaituri_views.png", T.OUT / "ahdinlaituri_inside.png",
          T.OUT / "ahdinlaituri_persp.png")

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
