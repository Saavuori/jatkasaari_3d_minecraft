"""Trace the Saukonnokanallas public-areas plan (VIO6485/1) into plan_data.json, in world coordinates.

Run with any Python that has PyMuPDF (fitz) and numpy, for example:
    python -I   (any Python with PyMuPDF; it is not in requirements.txt) features/saukonnokanallas/extract_plan.py

The PDF keeps the CAD layers as optional content, so every outline is read from its own layer:
- Georeferencing: the three coordinate crosses (layer A47_koord_500) and their labels, read by eye:
  E 25494569 / N 6671119, E 25494790 / N 6671040, E 25494711 / N 6671210. A similarity transform
  (scale, rotation, shift) is fitted to them by least squares; the residuals go into the JSON.
- Fills ("..._taytto" layers of Saukonnokanallas_PS_ras): surfaces, in drawing order (later on top).
- Lines: fences, gates, railings, walls, steps, kerbs, parking lines, boat booms.
- Points: trees (deduplicated circles), lamp posts, benches and other furniture.
World coordinates: x = E - 25494400, z = 6672500 - N (1 block = 1 m).
"""
import json
import sys
from pathlib import Path

import fitz
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PDF = ROOT / "data/raw/future/saukonnokka_park/puistosuunnitelma.pdf"
OUT = HERE / "plan_data.json"

TICKS = [(25494569, 6671119), (25494790, 6671040), (25494711, 6671210)]   # in the drawing order of the crosses
WE0, WN0 = 25494400, 6672500

PS = "Saukonnokanallas_PS|"
PSR = "Saukonnokanallas_PS_ras|"
FILLS = {   # layer -> class name (surfaces, see the legend "Uudet päällysteet" / "Istutettava kasvillisuus")
    PSR + "A55_ras_vesialue_taytto": "water",
    PSR + "A50_ras_kiviheitoke_taytto": "riprap",          # louhekiviverhous / järjestetty kiviheitoke
    PSR + "A50_ras_glaatta_harm_taytto": "slab",           # luonnonkivilaatta, vaalea
    PSR + "A49_ras_nurmikivi_taytto": "grass_setts",       # graniittinen isonoppakivi, nurmisaumalla (parking)
    PSR + "A50_ras_noppak_harm_taytto": "setts",           # graniittinen pikkunoppakivi, harmaa
    PSR + "A49_ras_puupinta_taytto": "timber",             # puupinta
    PSR + "A50_ras_hiekka_taytto": "dog_gravel",           # koira-aitauksen sorapäällyste
    PSR + "A50_ras_kivituhka_taytto": "stone_dust",        # kivituhka
    PSR + "A51_ras_nurmi_taytto": "lawn",                  # nurmi
    PSR + "A51_ras_niitty_taytto": "meadow",               # niitty
    PSR + "A51_ras_lpensas_matala_taytto": "shrubs",       # istutettava matala lehtipensas
    PSR + "A48_muu_betoniportaat": "swim_steps",           # talviuintipaikan betoniportaat ja tasanne
    PSR + "A11_ras_rakennus_uusi_taytto": "building",      # huoltorakennus, City WC
    PSR + "A46_muu_luonnonkivi": "stone_slabs",            # luonnonkivitaso (stepping stones)
}
OUTLINES = {   # outline-only areas (hatch without a fill)
    PSR + "A50_raja_kenttakivi": "field_stone",
    PSR + "A51_raja_lpensas_korkea": "tall_shrubs",
    PS + "A49_ras_puupinta_taytto": "pier",                # the three pontoon piers (LV), outlined only
}
LINES = {
    PS + "A05_aita": "dog_fence",               # koira-aitauksen aita, 1.8 m, tummanharmaa
    PS + "A05_portti": "gate",
    PS + "A05_suojakaide": "railing",           # matala 2-putkikaide ja suojakaide / kasvillisuuden suoja-aita
    PS + "A05_putkikaide": "pipe_rail",         # vaijeriverkko / putkikaide, 1.1 m
    PS + "A06_tukimuuri_etureuna": "wall",      # natural stone and concrete walls (front edge)
    PS + "A06_portaat": "steps",
    PS + "A01_reunakivi": "kerb",
    PS + "A04_maaliviiva_reunaviiva": "parking_line",
    PS + "xx Venepuomi L10.5m B Pohja": "boom",
    PS + "xx Venepuomi L7.5m B Pohja": "boom",
}
POINTS = {
    PS + "A60_lehtip_tayttoraja": "tree_deciduous",
    PS + "A60_havup_tayttoraja": "tree_conifer",
    PS + "PYLVAS": "lamp",
    PS + "A11_penkki_ja_poyta_taytto": "bench",
    PS + "A46_muu_aurinkotuoli": "lounger",
    PS + "A11_roska-astia_taytto": "bin",
    PS + "A48_muu_Istuskelukivi": "seat_stone",
    PS + "A50_kivi_taytto": "rock",
    PS + "A11_pyorateline": "bike_rack",
}


def bez(p0, p1, p2, p3, n=8):
    t = np.linspace(0, 1, n)[:, None]
    P = [np.array(p, float) for p in (p0, p1, p2, p3)]
    return ((1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]).tolist()


def subpaths(d):
    """Page-coordinate polylines of one drawing (lines, curves, rectangles, quads; joined where they touch)."""
    out, cur = [], []
    for it in d["items"]:
        op = it[0]
        if op == "l":
            pts = [(it[1].x, it[1].y), (it[2].x, it[2].y)]
        elif op == "c":
            pts = bez(*[(p.x, p.y) for p in it[1:5]])
        elif op == "re":
            r = it[1]
            pts = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1), (r.x0, r.y0)]
        elif op == "qu":
            q = it[1]
            pts = [(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y), (q.ul.x, q.ul.y)]
        else:
            continue
        if cur and abs(cur[-1][0] - pts[0][0]) < 1e-3 and abs(cur[-1][1] - pts[0][1]) < 1e-3:
            cur += [tuple(p) for p in pts[1:]]
        else:
            if cur:
                out.append(cur)
            cur = [tuple(p) for p in pts]
    if cur:
        out.append(cur)
    return out


def main():
    doc = fitz.open(PDF)
    page = doc[0]
    drawings = page.get_drawings()
    by_layer = {}
    for d in drawings:
        by_layer.setdefault(d.get("layer") or "", []).append(d)
    for v in by_layer.values():
        v.sort(key=lambda d: d["seqno"])

    # ---- georeferencing: crossing point of each tick's two strokes
    ticks = by_layer["A47_koord_500"]
    cs = []
    for i in range(0, len(ticks), 2):
        (a1, a2), (b1, b2) = [(np.array([it[1].x, it[1].y]), np.array([it[2].x, it[2].y]))
                              for it in (ticks[i]["items"][0], ticks[i + 1]["items"][0])]
        t = np.linalg.solve(np.array([a2 - a1, b1 - b2]).T, b1 - a1)
        cs.append(a1 + t[0] * (a2 - a1))
    cs = np.array(cs)
    # similarity in complex form: (E + iN) = a * (u - iv) + c   (page v points down)
    zp = cs[:, 0] - 1j * cs[:, 1]
    w = np.array([complex(e - 25494000, n - 6671000) for e, n in TICKS])
    A = np.column_stack([zp, np.ones(len(zp))])
    (a, c), *_ = np.linalg.lstsq(A, w, rcond=None)
    res = A @ np.array([a, c]) - w
    arrow = by_layer["A47_pohjoisnuoli"][0]["items"]
    tail, tip = arrow[0][1], arrow[2][2]
    arrow_deg = float(np.degrees(np.arctan2(-(tip.y - tail.y), tip.x - tail.x)))
    transform = dict(
        ticks_page=[[round(float(u), 3), round(float(v), 3)] for u, v in cs],
        ticks_epsg3879=TICKS,
        scale_pt_per_m=round(float(1 / abs(a)), 4), nominal_pt_per_m_1_500=round(72 / 25.4 * 2, 4),
        rotation_deg=round(float(np.degrees(np.angle(a))), 4),
        north_on_page_deg=round(float(np.degrees(np.angle(1j / a))), 3), north_arrow_deg=round(arrow_deg, 3),
        residuals_m=[[round(float(r.real), 3), round(float(r.imag), 3)] for r in res],
        rms_m=round(float(np.sqrt(np.mean(np.abs(res) ** 2))), 3),
        a=[float(a.real), float(a.imag)], c=[float(c.real), float(c.imag)])

    def to_w(p):
        q = a * complex(p[0], -p[1]) + c
        return [round(q.real + 25494000 - WE0, 2), round(WN0 - (q.imag + 6671000), 2)]

    def wl(pl):
        return [to_w(p) for p in pl]

    # ---- plan boundary: the dash-dot pieces in drawing order form one ring
    pts = []
    for d in by_layer["A45_suunnitelmanraja"]:
        for pl in subpaths(d):
            pts += pl
    gaps = [np.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    cut = int(np.argmax(gaps)) + 1 if max(gaps) > 50 else len(pts)     # a separate piece follows the ring
    boundary = wl(pts[:cut])

    fills = []
    for lay, cls in FILLS.items():
        for d in by_layer.get(lay, []):
            if d.get("fill") is None:
                continue
            rings = [wl(pl) for pl in subpaths(d) if len(pl) >= 3]
            if rings:
                fills.append(dict(seq=d["seqno"], cls=cls, rings=rings))
    for lay, cls in OUTLINES.items():
        for d in by_layer.get(lay, []):
            rings = [wl(pl) for pl in subpaths(d) if len(pl) >= 3]
            if rings:
                fills.append(dict(seq=d["seqno"], cls=cls, rings=rings))
    fills.sort(key=lambda f: f["seq"])

    lines = {}
    for lay, cls in LINES.items():
        for d in by_layer.get(lay, []):
            for pl in subpaths(d):
                if len(pl) < 2:
                    continue
                q = wl(pl)
                if cls == "boom" and np.hypot(q[-1][0] - q[0][0], q[-1][1] - q[0][1]) < 6.5:
                    continue                    # keep the long edges of the finger booms, not their hatching
                lines.setdefault(cls, []).append(q)

    points = {}
    for lay, cls in POINTS.items():
        items = []
        for d in by_layer.get(lay, []):
            pl = [p for s in subpaths(d) for p in s]
            if not pl:
                continue
            P = np.array([to_w(p) for p in pl])
            lo, hi = P.min(0), P.max(0)
            cen = (lo + hi) / 2
            # long axis of the symbol (benches): principal direction of its outline points
            v = P - P.mean(0)
            ev, evec = np.linalg.eigh(v.T @ v)
            ax = evec[:, 1]
            size = float(max(hi - lo))
            items.append([round(float(cen[0]), 2), round(float(cen[1]), 2), round(size, 2),
                          round(float(np.degrees(np.arctan2(ax[1], ax[0]))) % 180, 1)])
        # deduplicate: trees and posts are drawn more than once (fill border + outline)
        keep = []
        for it in items:
            if all(np.hypot(it[0] - k[0], it[1] - k[1]) > 0.8 for k in keep):
                keep.append(it)
        points[cls] = keep

    data = dict(source=str(PDF.relative_to(ROOT)).replace("\\", "/"),
                drawing="VIO6485/1 Saukonnokanallas, yleisten alueiden suunnitelma, Ramboll 28.10.2025, 1:500",
                coords="world x = E - 25494400, z = 6672500 - N", transform=transform, boundary=boundary,
                fills=fills, lines=lines, points=points)
    OUT.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print("transform", {k: v for k, v in transform.items() if k not in ("a", "c")})
    print("boundary", len(boundary), "fills", len(fills), {k: len(v) for k, v in lines.items()},
          {k: len(v) for k, v in points.items()}, f"{OUT.stat().st_size // 1024} kB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
