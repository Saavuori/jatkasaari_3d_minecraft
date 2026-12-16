"""Trace the Ahdinranta street and park plan (drawing 32037/2, Ramboll 28.1.2025) into plan.json.

Run once, by hand, with a Python that has PyMuPDF (the build itself only reads plan.json):

    python -I   (any Python with PyMuPDF; it is not in requirements.txt) features/ahdinranta/trace_plan.py

The PDF is one vector page, 3572 x 2105 pt, scale 1:500 (1 m = 5.6693 pt), north up. The 50 m coordinate
grid crosses (ETRS-GK25) on the page give the transform page pt -> EPSG:3879 -> world blocks (fitted here,
residuals printed and stored). Each filled area of the plan map is sorted by its fill colour into the legend's
surface classes; tree crowns, benches, bins, fitness equipment and handrails are taken from their symbols.
Output: world coordinates (x = E - 25494400, z = 6672500 - N), floats.
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np
import shapely
from shapely.geometry import Polygon, LineString

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PDF = ROOT / "data" / "raw" / "future" / "ahdinallas_park" / "puistosuunnitelma.pdf"
OUT = HERE / "plan.json"
MAP = (0, 420, 1420, 2100)          # the plan map on the page (pt); the sections and legend lie outside

# fill colour (rounded to 2 decimals) -> surface class (legend "PIIRUSTUSMERKINNÄT")
FILLS = {
    (0.92, 1.0, 1.0): "water",           # Vesialue
    (0.84, 0.86, 1.0): "building",       # Uusi rakennus (plots, service building)
    (0.87, 0.87, 0.87): "concrete",      # Valettu betonipinta (alpha 0.5); alpha 1: Huomiokiveys, luonnonkivi
    (0.58, 0.58, 0.58): "asphalt",       # Asfaltti
    (0.64, 0.62, 0.53): "setts",         # Nupukiveys, monivärinen
    (0.78, 0.77, 0.22): "planting",      # Monilajinen istutus
    (0.941, 0.824, 0.745): "sand",          # Hiekka
    (0.94, 0.88, 0.84): "pavers",        # pinkish pavers (not in the legend): the upper walks and the plaza
    (0.76, 0.76, 0.75): "stone_paving",  # Luonnonkivilaatoitus / Betoniportaat
    (0.776, 0.725, 0.663): "timber",        # Puuterassi / Istuskeluportaat, puupinta
    (0.63, 0.78, 0.43): "lawn",          # Nurmi
}
TREE_LEAF = (0.61, 0.8, 0.29)            # lehtipuu crown
TREE_CONIFER = (0.12, 0.51, 0.33)        # havupuu crown
SHRUB = (0.71, 0.85, 0.55)               # yksittäispensas
BENCH = (0.92, 0.53, 0.38)               # penkki / pöytä / tuoli
BIN = (0.855, 0.129, 0.275)                 # jäteastia
MAGENTA = (0.86, 0.06, 0.48)             # kuntoiluvälineet (fill), käsijohde / suojakaide (stroke)
STONE = (0.66, 0.66, 0.66)               # maakivi / small grey objects
KNOWN = list(FILLS) + [TREE_LEAF, TREE_CONIFER, SHRUB, BENCH, BIN, MAGENTA, STONE, (0.0, 0.0, 0.0)]


def rnd(c):
    """Snap a colour to the nearest known one (within 0.015 per channel), else round it."""
    if not c:
        return None
    for k in KNOWN:
        if all(abs(a - b) < 0.015 for a, b in zip(c, k)):
            return k
    return tuple(round(v, 2) for v in c)


def fit_transform(drawings):
    """The 50 m grid crosses: a horizontal and a vertical 14.17 pt black line crossing at their midpoints."""
    H, V = [], []
    for d in drawings:
        if rnd(d.get("color")) != (0.0, 0.0, 0.0):
            continue
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if abs(a.y - b.y) < 0.01 and abs(abs(a.x - b.x) - 14.17) < 0.3:
                H.append(((a.x + b.x) / 2, a.y))
            if abs(a.x - b.x) < 0.01 and abs(abs(a.y - b.y) - 14.17) < 0.3:
                V.append((a.x, (a.y + b.y) / 2))
    pts = [h for h in H for v in V if abs(h[0] - v[0]) < 0.05 and abs(h[1] - v[1]) < 0.05]
    pts = np.array(pts)
    # the labelled crosses: E 25495100 at x 162.2 pt, N 6671000 at y 1300.7 pt; the grid step is 50 m
    s0 = 1000 / 500 * 72 / 25.4                       # 1:500 -> 5.6693 pt per m
    E = 25495100 + np.round((pts[:, 0] - 162.22) / s0 / 50) * 50
    N = 6671000 - np.round((pts[:, 1] - 1300.66) / s0 / 50) * 50
    on_grid = (np.abs((pts[:, 0] - 162.22) / s0 - (E - 25495100)) < 1) & \
              (np.abs((pts[:, 1] - 1300.66) / s0 - (6671000 - N)) < 1)
    pts, E, N = pts[on_grid], E[on_grid], N[on_grid]
    # 6-parameter affine, least squares: [E, N] = A @ [px, py, 1]
    M = np.column_stack([pts, np.ones(len(pts))])
    ae, *_ = np.linalg.lstsq(M, E, rcond=None)
    an, *_ = np.linalg.lstsq(M, N, rcond=None)
    res = np.hypot(M @ ae - E, M @ an - N)
    info = dict(points=int(len(pts)), affine_E=ae.tolist(), affine_N=an.tolist(),
                scale_pt_per_m=float(1 / math.hypot(ae[0], an[0])),
                rotation_deg=float(math.degrees(math.atan2(an[0], ae[0]))),
                residual_rms_m=float(np.sqrt((res ** 2).mean())), residual_max_m=float(res.max()))
    return ae, an, info


def main():
    doc = fitz.open(PDF)
    page = doc[0]
    drawings = page.get_drawings()
    ae, an, tinfo = fit_transform(drawings)
    print("transform:", tinfo)

    def to_world(x, y):
        e = ae[0] * x + ae[1] * y + ae[2]
        n = an[0] * x + an[1] * y + an[2]
        return (round(e - 25494400, 3), round(6672500 - n, 3))

    def rings(d):
        """Subpaths of a drawing as lists of page points (bezier curves sampled)."""
        out, cur = [], []
        for it in d["items"]:
            kind = it[0]
            if kind == "re":
                r = it[1]
                out.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
                continue
            if kind == "qu":
                q = it[1]
                out.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
                continue
            p0 = (it[1].x, it[1].y)
            if cur and math.dist(cur[-1], p0) > 0.05:
                out.append(cur)
                cur = []
            if not cur:
                cur.append(p0)
            if kind == "l":
                cur.append((it[2].x, it[2].y))
            elif kind == "c":
                a, b, c, e = (np.array([q.x, q.y]) for q in it[1:5])
                for t in np.linspace(0, 1, 9)[1:]:
                    p = (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * c + t ** 3 * e
                    cur.append((float(p[0]), float(p[1])))
        if cur:
            out.append(cur)
        return out

    def poly_of(d):
        ps = []
        for r in rings(d):
            if len(r) >= 3:
                p = shapely.make_valid(Polygon([to_world(*q) for q in r]))
                if not p.is_empty and p.area > 0.01:
                    ps.append(p)
        if not ps:
            return None
        g = ps[0]
        for p in ps[1:]:                      # even-odd fill
            g = g.symmetric_difference(p)
        return shapely.make_valid(g)

    def inside_map(r):
        return r.x0 >= MAP[0] and r.y0 >= MAP[1] and r.x1 <= MAP[2] and r.y1 <= MAP[3]

    areas = []                                   # [class, exterior, holes] in painting order
    trees, shrubs, benches, bins, fitness, stones, rails, bollards, lamps = [], [], [], [], [], [], [], [], []
    m_per_pt = 1 / tinfo["scale_pt_per_m"]
    for d in drawings:
        r = d["rect"]
        if not inside_map(r):
            continue
        fill = rnd(d.get("fill"))
        col = rnd(d.get("color"))
        alpha = round(d.get("fill_opacity") or 1.0, 2)
        cx, cz = to_world((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        size = max(r.width, r.height) * m_per_pt
        kinds = [it[0] for it in d["items"]]
        if fill in FILLS and size > 0.8:
            cls = FILLS[fill]
            if cls == "concrete" and alpha > 0.9:
                cls = "warning_strip"            # Huomiokiveys, luonnonkivi (opaque light grey)
            g = poly_of(d)
            if g is None:
                continue
            for p in ([g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", [])
                                                             if q.geom_type == "Polygon"]):
                if p.area > 0.2:
                    areas.append([cls, [(round(x, 2), round(z, 2)) for x, z in p.exterior.coords],
                                  [[(round(x, 2), round(z, 2)) for x, z in h.coords] for h in p.interiors]])
        elif fill in (TREE_LEAF, TREE_CONIFER) and 2 < size < 12:
            trees.append(dict(x=cx, z=cz, d=round(size, 2), kind="conifer" if fill == TREE_CONIFER else "leaf"))
        elif fill == SHRUB and size < 3:
            shrubs.append((cx, cz))
        elif fill == BENCH and size < 6:
            g = poly_of(d)
            if g is not None:
                benches.append(dict(x=cx, z=cz, len=round(_long_side(g), 2), angle=_angle(g)))
        elif fill == BIN and size < 2:
            bins.append((cx, cz))
        elif fill == MAGENTA and 0.3 < size < 4:
            fitness.append((cx, cz, round(size, 2)))
        elif fill == STONE and size < 3:
            stones.append((cx, cz, round(size, 2)))
        elif fill is None and col == MAGENTA and size > 2.5:
            for rr in rings(d):
                if len(rr) >= 2:
                    rails.append([to_world(*q) for q in rr])
        # Valaisin: bollard light (black circle, 1.2 m symbol), pole lamps (grey square 1.1-1.8 m; black crossed square)
        elif fill is None and col == (0.0, 0.0, 0.0) and kinds == ["c"] * 4 and abs(d["width"] - 0.28) < 0.02 \
                and 6 < r.width < 7.5 and 6 < r.height < 7.5:
            bollards.append((cx, cz))
        elif fill is None and col == (0.51, 0.51, 0.51) and kinds == ["qu"] and abs(d["width"] - 0.43) < 0.02 \
                and 6 < r.width < 10 and 6 < r.height < 10:
            lamps.append((cx, cz))
        elif fill is None and col == (0.0, 0.0, 0.0) and kinds == ["qu"] and abs(d["width"] - 0.28) < 0.02 \
                and 7 < r.width < 14 and 7 < r.height < 14:
            lamps.append((cx, cz))               # the crossed square of a pole lamp

    def merge(pts, dmin):
        out = []
        for p in pts:
            if all(math.dist(p[:2], q[:2]) > dmin for q in out):
                out.append(p)
        return out

    # one tree symbol is drawn by several filled paths (crown + highlight): merge centres closer than 1 m
    merged = []
    for t in sorted(trees, key=lambda t: -t["d"]):
        if all(math.dist((t["x"], t["z"]), (m["x"], m["z"])) > 1.0 for m in merged):
            merged.append(t)
    out = dict(source=str(PDF.relative_to(ROOT)).replace("\\", "/"),
               drawing="32037/2 AHDINRANTA, Ramboll Finland Oy, 28.1.2025, 1:500, ETRS-GK25 / N2000",
               transform=tinfo, areas=areas,
               trees=merged, shrubs=merge(shrubs, 0.3), benches=benches, bins=merge(bins, 0.5),
               fitness=merge(sorted(fitness, key=lambda f: -f[2]), 1.0), stones=merge(stones, 0.8),
               rails=[r for r in rails if LineString(r).length > 2.5],
               bollards=merge(bollards, 0.5), lamps=merge(lamps, 0.5))
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    cnt = defaultdict(int)
    for a in areas:
        cnt[a[0]] += 1
    print(dict(cnt), {k: len(v) for k, v in out.items() if isinstance(v, list) and k != "areas"})


def _long_side(g):
    r = g.minimum_rotated_rectangle
    c = list(r.exterior.coords)
    return max(math.dist(c[0], c[1]), math.dist(c[1], c[2]))


def _angle(g):
    """Direction of the long side of the minimum rotated rectangle, degrees (world x/z)."""
    try:
        r = g.minimum_rotated_rectangle
        c = list(r.exterior.coords)
        e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
        e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
        e = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
        return round(math.degrees(math.atan2(e[1], e[0])), 1)
    except Exception:
        return 0.0


if __name__ == "__main__":
    sys.exit(main())
