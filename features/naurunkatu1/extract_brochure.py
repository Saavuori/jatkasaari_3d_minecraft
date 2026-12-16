"""Read the sales brochure's vector floor plans into plans.json (a development tool, not part of the build).

    <venv with PyMuPDF>/python -I features/naurunkatu1/extract_brochure.py data/raw/hitas/merenranta_brochure/myyntiesite.pdf

Needs PyMuPDF (fitz), numpy, scipy, shapely and Pillow. The project venv has no PyMuPDF; run it from another
venv. It only reads the PDF and writes plans.json (--out), the crops in sources/ next to it, and a few check
images in the scratch folder given by --scratch.

Frame: the plans (pages 15-20, 1:400) are drawn with Melkinlaituri at the bottom and Naurunkatu on the left,
so page x grows with b (metres along Melkinlaituri from the south corner) and page y falls with a (metres
along Naurunkatu from the south corner). For each page:
    b = (x - x0) / K,   a = (y0 - y) / K,   K = 72 / 25.4 * 2.5 pt per metre (1:400)
x0 and y0 are fitted to the register footprint (building 104141663F) by least squares over the measured
facade lines; the residuals go into plans.json and research.md.

What it extracts per floor:
    walls     interior wall centre lines [a0, b0, a1, b1, thickness] (from the black wall fills)
    ext       exterior wall openings per footprint edge [edge, t0, t1, kind] (gaps in the black poche)
    doors     door swings [hinge_a, hinge_b, end_a, end_b] (quarter arcs, end = closed leaf tip)
    cls       0.25 m class raster in the local frame, run-length coded (see CLASSES)
    labels    words (flat ids, room names, fixture codes) at local positions
    balconies balcony slabs drawn outside the facade [edge, t0, t1, depth]
    lifts     lift shafts (boxes with a cross) [a0, b0, a1, b1]
    flights   stair flights (runs of parallel tread lines) [a0, b0, a1, b1, axis]
and from the 1:100 flat pages (22-59), fitted onto the 1:400 plan of every flat they list:
    rooms     room codes (AH, OH, KT, K, KPH, S, WC, ET, VH, VIHERH., KHH, VAR, TK) at local positions
    fixtures  fixture codes (JK, PA, JK/PA, APK, APKV, MUV, PY, PP/KR, SK, JT) at local positions
from the courtyard plan (page 8, 1:400, drawn turned: x = X8 - K a, y = Y8 - K b; X8, Y8 fitted the same way):
    court     surface class per 0.5 m cell (lawn, plant, path, sand, deck, paving, gravel; by rendered colour),
              tree discs [a, b, diameter, kind], raised beds, the waste shelter outline
from the floor-5 and floor-6 plans (pages 19-20):
    roof      boxes drawn on the lower roofs [a, b, da, db, kind, floor] (vents, hatches, skylights)
and the crops for compare_plans.png into features/naurunkatu1/sources/ (floor plans 1, 3, 6 in the local
frame at 10 px/m, and the Naurunkatu elevation of page 9 at 10 px/m).
"""
import argparse
import base64
import json
import math
import re
import sys
import zlib
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
K = 72 / 25.4 * 2.5            # pt per metre at 1:400
K100 = 72 / 25.4 * 10          # pt per metre at 1:100
RES = 0.05                     # fine raster (m)
CRES = 0.25                    # stored class raster (m)
A_MIN, A_MAX, B_MIN, B_MAX = -4.0, 70.0, -4.0, 56.0
FLOOR_PAGES = {1: 15, 2: 16, 3: 17, 4: 18, 5: 19, 6: 20}
CLASSES = {"none": 0, "flat": 1, "wet": 2, "grey": 3, "fixture": 5}

# register footprint of 104141663F in the local frame (a, b), from landmark_naurunkatu1._O/_NW
FOOT = [(62.83, 37.18), (62.83, 15.03), (66.73, 15.03), (66.73, 0.0), (39.21, 0.0), (0.0, 0.0), (0.0, 51.99),
        (15.07, 52.0), (15.07, 15.03), (39.21, 15.03), (51.61, 15.03), (51.6, 37.15), (49.19, 37.15),
        (49.19, 39.58), (54.43, 39.58), (54.43, 37.18)]


def col(c):
    return tuple(round(v, 2) for v in c) if c else None


def polys(x):
    """Sub-paths of a drawing as point lists (pt)."""
    out, cur = [], []
    for it in x["items"]:
        if it[0] == "l":
            if cur and (abs(cur[-1][0] - it[1].x) > 1e-3 or abs(cur[-1][1] - it[1].y) > 1e-3):
                out.append(cur)
                cur = []
            if not cur:
                cur = [(it[1].x, it[1].y)]
            cur.append((it[2].x, it[2].y))
        elif it[0] == "re":
            if cur:
                out.append(cur)
                cur = []
            r = it[1]
            out.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
        elif it[0] == "qu":
            if cur:
                out.append(cur)
                cur = []
            q = it[1]
            out.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
        elif it[0] == "c":
            if not cur:
                cur = [(it[1].x, it[1].y)]
            for t in (0.25, 0.5, 0.75, 1.0):
                p = bez(it[1:5], t)
                cur.append(p)
    if cur:
        out.append(cur)
    return out


def bez(P, t):
    p0, p1, p2, p3 = P
    u = 1 - t
    return (u ** 3 * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t ** 3 * p3.x,
            u ** 3 * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t ** 3 * p3.y)


# ------------------------------------------------------------------ page frame
class Frame:
    def __init__(self, x0, y0, k=K):
        self.x0, self.y0, self.k = x0, y0, k

    def ab(self, x, y):
        return (self.y0 - y) / self.k, (x - self.x0) / self.k

    def xy(self, a, b):
        return self.x0 + b * self.k, self.y0 - a * self.k


def page_black(d, S=10):
    im = Image.new("L", (int(595 * S), int(842 * S)), 0)
    dr = ImageDraw.Draw(im)
    for x in d:
        if x["type"] in ("f", "fs") and x.get("fill") and max(x["fill"]) < 0.05:
            for p in polys(x):
                if len(p) >= 3:
                    dr.polygon([(u * S, v * S) for u, v in p], fill=255)
    return np.asarray(im) > 0


def edge_line(B, S, axis, side, lo, hi, w0, w1):
    """Outer face of a facade: per scan line in [lo, hi] (pt) the first black pixel inside the window
    [w0, w1] scanning from `side` ('min' or 'max'); median over scan lines that hit."""
    hits = []
    for s in np.arange(lo, hi, 1 / S):
        if axis == "x":                       # facade is a vertical page line: scan rows
            row = B[int(s * S), int(w0 * S):int(w1 * S)]
        else:
            row = B[int(w0 * S):int(w1 * S), int(s * S)]
        nz = np.nonzero(row)[0]
        if len(nz):
            i = nz[0] if side == "min" else nz[-1] + 1
            hits.append(w0 + i / S)
    if len(hits) < 20:
        return None, 0
    return float(np.median(hits)), len(hits)


# facade lines: (name, local value, axis, page scan side, scan range, window), floors where present
LINES = [
    ("Naurunkatu face b=0", ("b", 0.0), "x", "min", (250, 700), (60, 95), range(1, 7)),
    ("Naurunkatu wing courtyard face b=15.03", ("b", 15.03), "x", "max", (360, 590), (165, 195), range(1, 6)),
    ("Melkinlaituri face a=0", ("a", 0.0), "y", "max", (80, 440), (690, 725), range(1, 7)),
    ("Melkinlaituri wing courtyard face a=15.07", ("a", 15.07), "y", "min", (190, 435), (585, 615), range(1, 6)),
    ("Naurunkatu wing NW end a=66.73", ("a", 66.73), "y", "min", (80, 170), (225, 250), range(1, 6)),
    ("Tongankuja wing street face a=62.83", ("a", 62.83), "y", "min", (190, 330), (252, 275), range(1, 5)),
    ("Tongankuja wing end b=37.18", ("b", 37.18), "x", "max", (270, 340), (325, 345), range(1, 5)),
    ("corner block courtyard face a=15.07 (b 1-18)", ("a", 15.07), "y", "min", (80, 200), (585, 615), (6,)),
    ("A part courtyard face a=15.07 (b 31-51)", ("a", 15.07), "y", "min", (295, 435), (585, 615), (6,)),
]


def fit_frame(B, S, floor):
    meas = []
    for name, (ax, val), axis, side, rng, win, floors in LINES:
        if floor not in floors:
            continue
        v, n = edge_line(B, S, axis, side, rng[0], rng[1], win[0], win[1])
        if v is not None:
            meas.append((name, ax, val, v, n))
    # b-lines give x0 (x = x0 + K b), a-lines give y0 (y = y0 - K a)
    xs = [(v - K * val) for _, ax, val, v, _ in meas if ax == "b"]
    ys = [(v + K * val) for _, ax, val, v, _ in meas if ax == "a"]
    x0, y0 = float(np.mean(xs)), float(np.mean(ys))
    res = []
    for name, ax, val, v, n in meas:
        got = (v - x0) / K if ax == "b" else (y0 - v) / K
        res.append((name, val, round(got, 3), round(got - val, 3)))
    # free-scale check
    bl = [(val, v) for _, ax, val, v, _ in meas if ax == "b"]
    al = [(val, v) for _, ax, val, v, _ in meas if ax == "a"]
    kb = np.polyfit([p[0] for p in bl], [p[1] for p in bl], 1)[0] if len(bl) > 1 else K
    ka = -np.polyfit([p[0] for p in al], [p[1] for p in al], 1)[0] if len(al) > 1 else K
    return Frame(x0, y0), res, (float(kb), float(ka))


# ------------------------------------------------------------------ local rasters
def local_canvas(res=RES):
    W = int(round((B_MAX - B_MIN) / res))
    H = int(round((A_MAX - A_MIN) / res))
    return W, H


def to_px(fr, p, res=RES):
    a, b = fr.ab(*p)
    return ((b - B_MIN) / res, (A_MAX - a) / res)        # image x = b, image y = -a


def raster_fills(d, fr, pred, res=RES):
    W, H = local_canvas(res)
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for x in d:
        if pred(x):
            for p in polys(x):
                if len(p) >= 3:
                    dr.polygon([to_px(fr, q, res) for q in p], fill=255)
    return np.asarray(im) > 0


def class_raster(d, fr, res=RES):
    W, H = local_canvas(res)
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    base = Image.new("L", (W, H), 0)
    db = ImageDraw.Draw(base)
    code = {(0.9, 0.87, 0.8): 1, (0.82, 0.88, 0.88): 2, (0.9, 0.9, 0.9): 3, (1.0, 1.0, 1.0): 5}
    for x in d:
        if x["type"] not in ("f", "fs"):
            continue
        c = code.get(col(x.get("fill")))
        if c is None:
            continue
        for p in polys(x):
            if len(p) < 3:
                continue
            pts = [to_px(fr, q, res) for q in p]
            if c == 5:
                dr.polygon(pts, fill=5)
            else:
                dr.polygon(pts, fill=c)
                db.polygon(pts, fill=c)
    arr = np.asarray(im).copy()
    basea = np.asarray(base)
    # white only counts as a fixture (built-in cabinet) where it lies on a flat/wet/grey floor
    arr[(arr == 5) & (basea == 0)] = 0
    return arr


def rle(arr):
    flat = arr.ravel()
    return base64.b64encode(zlib.compress(flat.astype(np.uint8).tobytes(), 9)).decode()


# ------------------------------------------------------------------ walls -> centre-line segments
def wall_segments(Wl, res=RES, min_len=0.25):
    """Decompose a binary wall raster (rows = -a, cols = b) into axis-aligned bars and return their centre
    lines in local metres [a0, b0, a1, b1, thickness]."""
    H, W = Wl.shape
    # run lengths along rows (b direction) and columns (a direction)
    def runs(m):
        out = np.zeros(m.shape, np.int32)
        for i in range(m.shape[0]):
            r = m[i]
            if not r.any():
                continue
            d = np.diff(np.concatenate([[0], r.astype(np.int8), [0]]))
            st, en = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
            for s, e in zip(st, en):
                out[i, s:e] = e - s
        return out
    hb = runs(Wl)              # length along b
    va = runs(Wl.T).T          # length along a
    horiz = Wl & (hb >= va)    # bars running along b
    vert = Wl & (va > hb)
    segs = []
    for mask, along in ((horiz, "b"), (vert, "a")):
        lab, n = ndimage.label(mask)
        for sl in ndimage.find_objects(lab):
            r0, r1, c0, c1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            if along == "b":
                L, T = (c1 - c0) * res, (r1 - r0) * res
                if L < min_len:
                    continue
                a = A_MAX - (r0 + r1) / 2 * res
                b0, b1 = B_MIN + c0 * res, B_MIN + c1 * res
                segs.append([a, b0, a, b1, T])
            else:
                L, T = (r1 - r0) * res, (c1 - c0) * res
                if L < min_len:
                    continue
                b = B_MIN + (c0 + c1) / 2 * res
                a0, a1 = A_MAX - r1 * res, A_MAX - r0 * res
                segs.append([a0, b, a1, b, T])
    return segs


def foot_poly():
    return Polygon([(b, a) for a, b in FOOT])          # shapely in (b, a) = (x, y)


def edges_of_foot():
    """Footprint edges as (p, q) in (a, b) with the outward normal."""
    n = len(FOOT)
    out = []
    P = foot_poly()
    for i in range(n):
        p, q = FOOT[i], FOOT[(i + 1) % n]
        da, db = q[0] - p[0], q[1] - p[1]
        L = math.hypot(da, db)
        na, nb = db / L, -da / L
        mid = ((p[0] + q[0]) / 2 + na * 0.05, (p[1] + q[1]) / 2 + nb * 0.05)
        from shapely.geometry import Point
        if P.contains(Point(mid[1], mid[0])):
            na, nb = -na, -nb
        out.append(dict(i=i, p=p, q=q, L=L, n=(na, nb)))
    return out


def exterior_openings(Wl, cls, res=RES, depth=0.22):
    """Gaps in the exterior wall poche along every footprint edge: runs where the line `depth` m inside the
    outer face is not black. kind: 'wg' if the room inside is grey (winter garden), else 'win'."""
    H, W = Wl.shape
    out = []
    for e in edges_of_foot():
        p, q, L, (na, nb) = e["p"], e["q"], e["L"], e["n"]
        ua, ub = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        ts = np.arange(0.05, L - 0.05, 0.05)
        state = []
        for t in ts:
            a = p[0] + ua * t - na * depth
            b = p[1] + ub * t - nb * depth
            r, c = int((A_MAX - a) / res), int((b - B_MIN) / res)
            blk = Wl[r, c] if (0 <= r < H and 0 <= c < W) else False
            a2 = p[0] + ua * t - na * 1.2
            b2 = p[1] + ub * t - nb * 1.2
            r2, c2 = int((A_MAX - a2) / res), int((b2 - B_MIN) / res)
            inside = int(cls[r2, c2]) if (0 <= r2 < H and 0 <= c2 < W) else 0
            state.append((blk, inside))
        i = 0
        while i < len(ts):
            if state[i][0]:
                i += 1
                continue
            j = i
            while j < len(ts) and not state[j][0]:
                j += 1
            t0, t1 = float(ts[i] - 0.025), float(ts[j - 1] + 0.025)
            if t1 - t0 >= 0.3:
                ins = [state[k][1] for k in range(i, j)]
                kind = "wg" if ins.count(3) > len(ins) / 2 else "win"
                out.append([e["i"], round(t0, 2), round(t1, 2), kind])
            i = j
    return out


# ------------------------------------------------------------------ doors, balconies, lifts, flights
def door_arcs(d, fr, Wl, res=RES):
    out = []
    for x in d:
        if x["type"] != "s" or not x.get("color") or max(x["color"]) > 0.2:
            continue
        for it in x["items"]:
            if it[0] != "c":
                continue
            P0, P1, P2, P3 = it[1:5]
            # centre: intersection of the normals at P0 (to P1-P0) and at P3 (to P2-P3)
            t0 = np.array([P1.x - P0.x, P1.y - P0.y])
            t3 = np.array([P2.x - P3.x, P2.y - P3.y])
            if np.linalg.norm(t0) < 1e-6 or np.linalg.norm(t3) < 1e-6:
                continue
            M = np.array([t0, t3])
            rhs = np.array([t0 @ [P0.x, P0.y], t3 @ [P3.x, P3.y]])
            if abs(np.linalg.det(M)) < 1e-9:
                continue
            c = np.linalg.solve(M, rhs)
            r0 = math.hypot(P0.x - c[0], P0.y - c[1])
            r3 = math.hypot(P3.x - c[0], P3.y - c[1])
            if abs(r0 - r3) > 0.15 * max(r0, r3):
                continue
            r = (r0 + r3) / 2 / fr.k
            if not 0.55 <= r <= 1.25:
                continue
            # quarter arcs only (end radii perpendicular)
            v0 = np.array([P0.x - c[0], P0.y - c[1]]) / r0
            v3 = np.array([P3.x - c[0], P3.y - c[1]]) / r3
            if abs(v0 @ v3) > 0.2:
                continue
            ha, hb = fr.ab(*c)
            ends = [fr.ab(P0.x, P0.y), fr.ab(P3.x, P3.y)]

            def jamb(e):
                # closed leaf: past its tip (along the radius) the wall continues
                da, db = e[0] - ha, e[1] - hb
                L = math.hypot(da, db)
                hits = 0
                for s in (0.08, 0.15, 0.25):
                    a, b = e[0] + da / L * s, e[1] + db / L * s
                    rr, cc = int((A_MAX - a) / res), int((b - B_MIN) / res)
                    if 0 <= rr < Wl.shape[0] and 0 <= cc < Wl.shape[1] and Wl[rr, cc]:
                        hits += 1
                return hits
            j = [jamb(e) for e in ends]
            e = ends[0] if j[0] >= j[1] else ends[1]
            out.append([round(ha, 2), round(hb, 2), round(e[0], 2), round(e[1], 2), max(j)])
    # dedupe (some arcs are drawn twice)
    ded = []
    for o in out:
        if not any(abs(o[0] - q[0]) < 0.1 and abs(o[1] - q[1]) < 0.1 and abs(o[2] - q[2]) < 0.1 and
                   abs(o[3] - q[3]) < 0.1 for q in ded):
            ded.append(o)
    return ded


def stroke_lines(d, fr, maxc=0.2):
    out = []
    for x in d:
        if x["type"] not in ("s", "fs") or not x.get("color") or max(x["color"]) > maxc:
            continue
        for it in x["items"]:
            if it[0] == "l":
                out.append((fr.ab(it[1].x, it[1].y), fr.ab(it[2].x, it[2].y)))
            elif it[0] == "re":
                r = it[1]
                c = [fr.ab(r.x0, r.y0), fr.ab(r.x1, r.y0), fr.ab(r.x1, r.y1), fr.ab(r.x0, r.y1)]
                out += [(c[i], c[(i + 1) % 4]) for i in range(4)]
    return out


def balconies(lines):
    """Balcony slabs: stroke lines parallel to a footprint edge, 0.3-2.2 m outside it; merged along the edge
    into [edge, t0, t1, depth] (t along the edge from its first vertex, depth = outer edge distance)."""
    groups = []
    for e in edges_of_foot():
        p, q, L, (na, nb) = e["p"], e["q"], e["L"], e["n"]
        ua, ub = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        iv = []
        for u, v in lines:
            ts, ss = [], []
            for w in (u, v):
                da, db = w[0] - p[0], w[1] - p[1]
                ts.append(da * ua + db * ub)
                ss.append(da * na + db * nb)
            if not (0.3 <= ss[0] <= 2.2 and 0.3 <= ss[1] <= 2.2 and abs(ss[0] - ss[1]) < 0.05):
                continue
            t0, t1 = min(ts), max(ts)
            if t1 < -0.5 or t0 > L + 0.5 or t1 - t0 < 0.04:
                continue
            iv.append([t0, t1, max(ss)])
        iv.sort()
        cur = None
        for t0, t1, s_ in iv:
            if cur and t0 <= cur[1] + 0.6:
                cur[1] = max(cur[1], t1)
                cur[2] = max(cur[2], s_)
            else:
                if cur:
                    groups.append([e["i"]] + cur)
                cur = [t0, t1, s_]
        if cur:
            groups.append([e["i"]] + cur)
    return [[g[0], round(g[1], 2), round(g[2], 2), round(g[3], 2)] for g in groups if g[2] - g[1] >= 1.0]


def lifts(lines):
    """Lift shafts: two crossing diagonals spanning the same 1.3-2.6 m box."""
    diag = []
    for p, q in lines:
        da, db = q[0] - p[0], q[1] - p[1]
        L = math.hypot(da, db)
        if 1.6 < L < 3.6 and 0.35 < abs(da) / L < 0.94:
            diag.append((min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]),
                         np.sign(da * db)))
    out = []
    for i, u in enumerate(diag):
        for v in diag[i + 1:]:
            if u[4] != v[4] and all(abs(u[k] - v[k]) < 0.12 for k in range(4)):
                box = [round(x, 2) for x in u[:4]]
                if not any(all(abs(box[k] - o[k]) < 0.3 for k in range(4)) for o in out):
                    out.append(box)
    return out


def flights(lines):
    """Stair flights: groups of >= 5 parallel axis-aligned tread lines 0.9-1.6 m long, 0.22-0.34 m apart."""
    out = []
    for ax in ("a", "b"):          # ax: direction the treads run along
        tr = []
        for p, q in lines:
            da, db = abs(q[0] - p[0]), abs(q[1] - p[1])
            L = max(da, db)
            if not 0.85 <= L <= 1.7:
                continue
            if ax == "b" and da < 0.02:
                tr.append((p[0], min(p[1], q[1]), max(p[1], q[1])))      # constant a
            if ax == "a" and db < 0.02:
                tr.append((p[1], min(p[0], q[0]), max(p[0], q[0])))      # constant b
        tr.sort()
        used = [False] * len(tr)
        for i in range(len(tr)):
            if used[i]:
                continue
            grp = [tr[i]]
            for j in range(i + 1, len(tr)):
                if used[j]:
                    continue
                g = grp[-1]
                s = tr[j][0] - g[0]
                if s > 0.4:
                    break
                if 0.2 <= s <= 0.36 and abs(tr[j][1] - g[1]) < 0.1 and abs(tr[j][2] - g[2]) < 0.1:
                    grp.append(tr[j])
                    used[j] = True
            if len(grp) >= 5:
                c0, c1 = grp[0][0], grp[-1][0]
                lo, hi = np.mean([g[1] for g in grp]), np.mean([g[2] for g in grp])
                if ax == "b":
                    out.append([round(c0, 2), round(lo, 2), round(c1, 2), round(hi, 2), "a", len(grp)])
                else:
                    out.append([round(lo, 2), round(c0, 2), round(hi, 2), round(c1, 2), "b", len(grp)])
    return out


def page_words(page, fr, cls=None):
    out = []
    for w in page.get_text("words"):
        x0, y0, x1, y1, t = w[:5]
        if y0 < 130 or y1 > 785:
            continue
        a, b = fr.ab((x0 + x1) / 2, (y0 + y1) / 2)
        if A_MIN < a < A_MAX and B_MIN < b < B_MAX:
            c = 0
            if cls is not None:
                c = int(cls[int((A_MAX - a) / RES), int((b - B_MIN) / RES)])
            out.append([t, round(a, 2), round(b, 2), round((y1 - y0) / fr.k, 2), c])
    return out


# ------------------------------------------------------------------ 1:100 flat plans -> rooms
ROOM_CODES = {"AH", "OH", "KT", "K", "ET", "KPH", "KHH", "S", "VH", "VAR", "TK", "WC", "WC/", "VIHERH.",
              "VIHERH", "RT", "DH", "VIHERH.."}
FIX_CODES = {"JK", "PA", "JK/PA", "APK", "APKV", "MUV", "PY", "PP/KR", "SK", "JT", "LASITETTU", "PARVEKE",
             "TERASSI", "ASUNTOPIHA", "Avoparveke"}
ORIENT_OK = (1,)          # every 1:100 sheet is turned the same way against the 1:400 plans
ORIENTS = [np.array(m) for m in ([[1, 0], [0, 1]], [[0, -1], [1, 0]], [[-1, 0], [0, -1]], [[0, 1], [-1, 0]],
                                 [[-1, 0], [0, 1]], [[0, 1], [1, 0]], [[1, 0], [0, -1]], [[0, -1], [-1, 0]])]


def flat_list(words):
    """[(flat id, [floors])] from the HUONEISTOT block (left column, under the title)."""
    toks = [w for w in words if w[0] < 140 and 165 < w[1] < 260]
    toks.sort(key=lambda w: (round(w[1]), w[0]))
    out = []
    for i, w in enumerate(toks):
        if re.fullmatch(r"[A-G]\d{1,2}", w[4]) and i + 1 < len(toks):
            fl = re.findall(r"\d+", toks[i + 1][4])
            fl = list(range(int(fl[0]), int(fl[-1]) + 1)) if fl else []
            out.append((w[4], fl))
    return out


def drawings_of(page, d):
    """The flat drawing(s) of a 1:100 sheet: black wall fills in the drawing area (y 195-735 pt, below the key
    plan). Maisonette sheets hold two drawings, each above its caption (Alakerta / Yläkerta, N. krs)."""
    words = page.get_text("words")
    caps = []
    for j, w in enumerate(words):
        if w[4] in ("Alakerta,", "Yläkerta,"):
            nums = re.findall(r"\d+", " ".join(q[4] for q in words[j + 1:j + 3]))
            caps.append((w[1], w[4][:-1], int(nums[0]) if nums else None))
    caps.sort()
    bands = []
    if caps:
        y = 195
        for cy, kind, fl in caps:
            bands.append((y, cy + 2, (kind, fl)))
            y = cy + 9
    else:
        bands = [(195, 735, None)]
    comps = []
    for y0, y1, cap in bands:
        fills = [x for x in d if x["type"] in ("f", "fs") and x.get("fill") and max(x["fill"]) < 0.05
                 and x["rect"].y0 >= y0 and x["rect"].y1 <= y1 and x["rect"].y0 > 195]
        if not fills:
            continue
        ws = [w for w in words if y0 <= (w[1] + w[3]) / 2 <= y1 and (w[4] in ROOM_CODES or w[4] in FIX_CODES)]
        comps.append(dict(box=(0, y0, 595, y1), caption=cap, fills=fills, words=ws))
    return comps


def template(comp, R, res=0.1):
    """Rasterise a 1:100 drawing's walls turned by R (metres, image col/row); returns T and the min corner."""
    pts_all = []
    pl = []
    for x in comp["fills"]:
        for p in polys(x):
            if len(p) >= 3:
                q = [R @ np.array([u / K100, v / K100]) for u, v in p]
                pl.append(q)
                pts_all += q
    P = np.array(pts_all)
    lo = P.min(0) - 0.3
    hi = P.max(0) + 0.3
    W, H = int((hi[0] - lo[0]) / res) + 1, int((hi[1] - lo[1]) / res) + 1
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for q in pl:
        dr.polygon([((v[0] - lo[0]) / res, (v[1] - lo[1]) / res) for v in q], fill=255)
    return np.asarray(im) > 0, lo


def match_flat(comp, Wl10, la, lb, res=0.1, reach=7.0):
    """Best orientation + offset of a 1:100 drawing on the 1:400 wall raster (0.1 m, rows -a, cols b) with its
    centre within `reach` m of the flat label (la, lb)."""
    from scipy.signal import fftconvolve
    best = None
    Wd = ndimage.binary_dilation(Wl10, iterations=1).astype(np.float32)
    for oi, R in enumerate(ORIENTS):
        if oi not in ORIENT_OK:
            continue
        T, lo = template(comp, R, res)
        h, w = T.shape
        rc, cc = (A_MAX - la) / res, (lb - B_MIN) / res
        r0 = int(rc - h / 2 - reach / res)
        c0 = int(cc - w / 2 - reach / res)
        r1, c1 = r0 + h + int(2 * reach / res), c0 + w + int(2 * reach / res)
        if r0 < 0 or c0 < 0 or r1 > Wd.shape[0] or c1 > Wd.shape[1]:
            pad = 200
            Wp = np.pad(Wd, pad)
            r0p, c0p = r0 + pad, c0 + pad
            win = Wp[r0p:r1 + pad, c0p:c1 + pad]
        else:
            win = Wd[r0:r1, c0:c1]
        score = fftconvolve(win, T[::-1, ::-1].astype(np.float32), mode="valid") / T.sum()
        i = np.unravel_index(np.argmax(score), score.shape)
        sc = float(score[i])
        if best is None or sc > best[0]:
            best = (sc, oi, r0 + i[0], c0 + i[1], lo)
    sc, oi, r, c, lo = best
    R = ORIENTS[oi]

    def to_local(x, y):
        v = R @ np.array([x / K100, y / K100])
        col_ = (v[0] - lo[0]) / res + c
        row_ = (v[1] - lo[1]) / res + r
        return A_MAX - row_ * res, B_MIN + col_ * res
    return sc, oi, to_local


def flat_rooms(doc, walls10, floor_labels):
    """Room and fixture codes of every flat, from the 1:100 pages, in the local frame."""
    rooms = {}
    report = []
    for pn in range(22, 60):
        page = doc[pn - 1]
        words = page.get_text("words")
        title = " ".join(w[4] for w in words if 105 < w[1] < 128)
        flats = flat_list(words)
        comps = drawings_of(page, page.get_drawings())
        if not comps:
            continue
        if any(c["caption"] for c in comps):
            comps = [c for c in comps if c["caption"]]
        else:
            comps = comps[:1]
        for fid, floors in flats:
            for c in comps:
                if c["caption"] and c["caption"][1]:
                    fl = c["caption"][1]
                elif floors:
                    fl = floors[0]
                else:
                    continue
                lab = [l for l in floor_labels.get(fl, []) if l[0] == fid]
                lab.sort(key=lambda l: (l[4] != 1, -l[3]))   # the flat's own label lies on its floor fill
                if not lab:
                    # upper storey of a maisonette: its label is on the lower floor's plan
                    lab = [l for f2 in (fl - 1, fl + 1) for l in floor_labels.get(f2, []) if l[0] == fid]
                if not lab:
                    report.append((pn, fid, fl, "label not found"))
                    continue
                la, lb = lab[0][1], lab[0][2]
                sc, oi, to_local = match_flat(c, walls10[fl], la, lb)
                items = []
                for w in c["words"]:
                    a, b = to_local((w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
                    items.append([w[4], round(float(a), 2), round(float(b), 2)])
                rooms.setdefault(fl, {})[fid] = dict(page=pn, type=title, score=round(sc, 3), orient=oi,
                                                     items=items)
                report.append((pn, fid, fl, f"score {sc:.2f} orient {oi}", len(items)))
    return rooms, report

# ------------------------------------------------------------------ main

# ------------------------------------------------------------------ courtyard plan (page 8)
# Page 8 ("Pihasuunnitelma", 1:400) is turned against the floor plans: Naurunkatu at the bottom, Melkinlaituri
# on the right, so  x = X8 - K a,  y = Y8 - K b.  X8, Y8 come from the thick outer wall lines (fit_court).
COURT_PAGE = 8
COURT_RES = 0.5
COURT_BOX = (14.0, 66.0, 14.0, 84.0)          # a0, a1, b0, b1 of the stored courtyard raster
COURT_CLASSES = ["lawn", "plant", "path", "sand", "deck", "paving", "gravel"]
# yard outline read from page 8: our two wings, the Tongankuja wing with its courtyard band and stair, the
# open side towards Tongankuja along the dashed plot line, and the planting strip of the neighbour block
COURT_POLY = [(15.07, 15.03), (49.4, 15.03), (49.4, 37.15), (49.19, 37.15), (49.19, 39.58), (54.43, 39.58),
              (54.43, 37.18), (58.0, 38.6), (46.6, 78.0), (44.8, 80.6), (15.07, 76.6)]


class Frame8:
    def __init__(self, x0, y0, k=K):
        self.x0, self.y0, self.k = x0, y0, k

    def ab(self, x, y):
        return (self.x0 - x) / self.k, (self.y0 - y) / self.k

    def xy(self, a, b):
        return self.x0 - a * self.k, self.y0 - b * self.k


def fit_court(d):
    """X8, Y8 from the thick (0.5 pt) black outer wall lines: a = 0, 15.07, 66.73 and b = 0, 15.03, 52.0."""
    V, H = [], []
    for x in d:
        c = x.get("color")
        if not c or max(c) > 0.05 or (x.get("width") or 0) < 0.4:
            continue
        for it in x["items"]:
            if it[0] != "l":
                continue
            p, q = it[1], it[2]
            if abs(p.x - q.x) < 0.05 and abs(p.y - q.y) > 15:
                V.append((p.x + q.x) / 2)
            if abs(p.y - q.y) < 0.05 and abs(p.x - q.x) > 15:
                H.append((p.y + q.y) / 2)
    V, H = np.array(V), np.array(H)
    ax = [(0.0, 533.8), (15.07, 427.5), (66.73, 61.0)]           # (a, rough page x)
    by = [(0.0, 772.95), (15.03, 666.7), (52.0, 404.3)]          # (b, rough page y)
    ma = [(a, float(np.median(V[np.abs(V - x) < 1.0]))) for a, x in ax]
    mb = [(b, float(np.median(H[np.abs(H - y) < 1.0]))) for b, y in by]
    x0 = float(np.mean([x + K * a for a, x in ma]))
    y0 = float(np.mean([y + K * b for b, y in mb]))
    res = [(f"a={a}", a, round((x0 - x) / K, 3), round((x0 - x) / K - a, 3)) for a, x in ma] + \
          [(f"b={b}", b, round((y0 - y) / K, 3), round((y0 - y) / K - b, 3)) for b, y in mb]
    return Frame8(x0, y0), res


def court_classes(page, fr, S=4):
    """0.5 m class raster of the courtyard surfaces from the rendered page (tree discs count as planting).
    Returned as [i, j] with a = a0 + (i + 0.5) res, b = b0 + (j + 0.5) res."""
    a0, a1, b0, b1 = COURT_BOX
    x0, y0 = fr.xy(a1, b1)
    x1, y1 = fr.xy(a0, b0)
    pm = page.get_pixmap(matrix=fitz.Matrix(S, S), clip=fitz.Rect(x0, y0, x1, y1), alpha=False)
    im = np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w, 3).astype(np.int32)
    refs = {  # colour -> class
        (255, 255, 255): 0, (204, 230, 194): 1, (181, 212, 163): 1, (232, 245, 235): 1, (209, 237, 212): 1,
        (196, 225, 192): 1, (171, 213, 162): 1, (160, 200, 160): 1, (230, 194, 204): 1, (242, 224, 229): 1,
        (205, 180, 185): 1, (227, 227, 227): 2, (242, 242, 242): 2, (214, 214, 214): 2, (227, 209, 181): 3,
        (245, 237, 212): 4, (255, 240, 227): 5, (186, 186, 186): 6}
    rc = np.array(list(refs), np.int32)
    rk = np.array(list(refs.values()))
    k = np.zeros(im.shape[:2], np.int64)
    best = np.full(im.shape[:2], 1 << 30, np.int64)
    for c, v in zip(rc, rk):
        dd = ((im - c) ** 2).sum(-1)
        m = dd < best
        best[m] = dd[m]
        k[m] = v
    dark = im.max(-1) < 150
    na, nb = int(round((a1 - a0) / COURT_RES)), int(round((b1 - b0) / COURT_RES))
    out = np.zeros((na, nb), np.uint8)
    step = K * S * COURT_RES
    for i in range(na):                 # page x grows as a falls: column window i holds a = a1 - (i+0.5) res
        for j in range(nb):             # page y grows as b falls
            xs, ys = int(i * step), int(j * step)
            win = k[ys:int(ys + step), xs:int(xs + step)]
            dk = dark[ys:int(ys + step), xs:int(xs + step)]
            v = win[~dk]
            if not len(v):
                continue
            f = np.bincount(v, minlength=7) / len(v)
            if f[1] >= 0.4:
                c = 1
            elif f[2] >= 0.4:
                c = 2
            elif f[4] >= 0.3:
                c = 4
            elif f[3] >= 0.25:
                c = 3
            elif f[5] >= 0.1:
                c = 5
            elif f[3] >= 0.03:
                c = 3
            elif f[6] >= 0.05:
                c = 6
            else:
                c = 0
            out[i, j] = c
    return out[::-1, ::-1].copy()


def court_trees(d, fr):
    """Tree and shrub discs: [a, b, diameter, kind] (kind: leaf, conifer, blossom)."""
    kinds = {(0.54, 0.77, 0.51): "leaf", (0.22, 0.47, 0.31): "conifer", (0.9, 0.76, 0.8): "blossom"}
    out = []
    for x in d:
        kd = kinds.get(col(x.get("fill")))
        if kd is None or x["type"] not in ("f", "fs"):
            continue
        r = x["rect"]
        a, b = fr.ab((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
        dia = (r.width + r.height) / 2 / K
        if not any(abs(a - t[0]) < 0.2 and abs(b - t[1]) < 0.2 for t in out):
            out.append([round(a, 2), round(b, 2), round(dia, 2), kd])
    return out


def court_items(page, d, fr):
    """Waste shelter outline and raised beds (1.1 m boxes) from page 8."""
    from shapely.geometry import Point
    beds = []
    for x in d:
        if col(x.get("fill")) == (0.91, 0.96, 0.92) and x["type"] in ("f", "fs"):
            r = x["rect"]
            a, b = fr.ab((r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2)
            if not any(abs(a - t[0]) < 0.2 and abs(b - t[1]) < 0.2 for t in beds):
                beds.append([round(a, 2), round(b, 2)])
    lab = [w for w in page.get_text("words") if "tekatos" in w[4]]
    shelter = None
    if lab:
        la, lb = fr.ab((lab[0][0] + lab[0][2]) / 2, (lab[0][1] + lab[0][3]) / 2)
        from shapely.geometry import box as sbox, MultiPoint
        best = None
        for pts, share in enclosed_shapes(d, fr, sbox(lb - 12, la - 12, lb + 12, la + 12), maxc=0.25, max_free=200):
            if np.min(np.hypot(pts[:, 0] - la, pts[:, 1] - lb)) < 0.3:
                area = len(pts) * 0.0025
                if 20 < area < 150 and (best is None or area < best[0]):
                    best = (area, pts)
        if best:
            rr = MultiPoint([(b, a) for a, b in best[1][::7]]).minimum_rotated_rectangle
            c = np.array([[q[1], q[0]] for q in list(rr.exterior.coords)[:4]])     # (a, b)
            # the outline found closes through the planting south of the shelter; the drawn frame is
            # 11.6 m long (b 63.7-75.3 on page 8): keep the two corners with the larger b and cut the long
            # sides to that length
            top = c[np.argsort(-c[:, 1])[:2]]
            low = c[np.argsort(-c[:, 1])[2:]]
            out4 = []
            for t in top:
                lw = low[np.argmin(np.hypot(*(low - t).T))]
                v = (lw - t) / np.hypot(*(lw - t))
                out4.append((t, t + v * min(11.6, np.hypot(*(lw - t)))))
            shelter = [[round(float(v), 2) for v in q] for q in (out4[0][0], out4[0][1], out4[1][1], out4[1][0])]
    return dict(beds=beds, shelter=shelter)


# ------------------------------------------------------------------ roof elements (pages 19, 20)
def enclosed_shapes(d, fr, region, res=0.05, maxc=0.5, max_free=25):
    """Closed outlines drawn with single stroke lines inside `region` (shapely, (b, a)): each one as the
    array of local (a, b) points of its filled area, plus the stroke share of its box (crosses are high)."""
    from shapely.geometry import Point
    b0, a0, b1, a1 = region.bounds
    W, H = int((b1 - b0) / res) + 2, int((a1 - a0) / res) + 2
    im = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(im)
    for x in d:
        c = x.get("color")
        if not c or max(c) > maxc or x["type"] not in ("s", "fs"):
            continue
        for p in polys(x):
            pts = [fr.ab(*q) for q in p]
            if not all(region.contains(Point(b, a)) for a, b in pts):
                continue
            dr.line([((b - b0) / res, (a1 - a) / res) for a, b in pts], fill=255, width=1)
    st = np.asarray(im) > 0
    # free space = open areas touching the border or larger than max_free m2; the rest is closed shapes
    free, _ = ndimage.label(~st)
    big = np.zeros(free.max() + 1, bool)
    big[np.unique(np.concatenate([free[0], free[-1], free[:, 0], free[:, -1]]))] = True
    big[np.bincount(free.ravel()) > max_free / res / res] = True
    big[0] = False
    filled = ~big[free]
    lab, n = ndimage.label(filled)
    out = []
    for k, sl in enumerate(ndimage.find_objects(lab), 1):
        m = lab[sl] == k
        ys, xs = np.nonzero(m)
        aa = a1 - (ys + sl[0].start + 0.5) * res
        bb = b0 + (xs + sl[1].start + 0.5) * res
        share = st[sl][m].mean()
        out.append((np.stack([aa, bb], 1), float(share)))
    return out


def roof_elements(d, fr, region):
    """Boxes drawn on the lower roofs: [a, b, da, db, kind] (kind 'x' = box with a cross, else 'box')."""
    out = []
    for pts, share in enclosed_shapes(d, fr, region):
        da, db = np.ptp(pts[:, 0]), np.ptp(pts[:, 1])
        if not (0.35 < da < 4.5 and 0.35 < db < 4.5) or len(pts) < 0.6 * (da * db) / 0.0025:
            continue                          # too small / large, or not a filled box (an open line)
        a, b = pts.mean(0)
        out.append([round(float(a), 2), round(float(b), 2), round(float(da), 2), round(float(db), 2),
                    "x" if share > 1.6 * 2 * (da + db) * 0.05 / (da * db) else "box"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--scratch", default=None)
    ap.add_argument("--out", default=str(HERE / "plans.json"))
    args = ap.parse_args()
    doc = fitz.open(args.pdf)
    scratch = Path(args.scratch) if args.scratch else None
    out = dict(source=Path(args.pdf).name, date="18.9.2024", frame="local a, b (m) of landmark_naurunkatu1",
               res_cls=CRES, extent=[A_MIN, A_MAX, B_MIN, B_MAX], floors={}, transforms={},
               edges=[[e["p"][0], e["p"][1], e["q"][0], e["q"][1]] for e in edges_of_foot()])
    walls10 = {}
    for floor, pn in FLOOR_PAGES.items():
        page = doc[pn - 1]
        d = page.get_drawings()
        B = page_black(d)
        fr, resid, kk = fit_frame(B, 10, floor)
        out["transforms"][floor] = dict(page=pn, x0=round(fr.x0, 3), y0=round(fr.y0, 3), k=round(K, 5),
                                        free_scale_b=round(kk[0] / K, 5), free_scale_a=round(kk[1] / K, 5),
                                        residuals=resid)
        print(f"floor {floor} page {pn}: x0 {fr.x0:.2f} y0 {fr.y0:.2f}  scale/K b {kk[0]/K:.4f} a {kk[1]/K:.4f}")
        for r in resid:
            print("   ", r)
        Wl = raster_fills(d, fr, lambda x: x["type"] in ("f", "fs") and x.get("fill") and max(x["fill"]) < 0.05)
        cls = class_raster(d, fr)
        H_, W_ = Wl.shape
        walls10[floor] = Wl[:H_ // 2 * 2, :W_ // 2 * 2].reshape(H_ // 2, 2, W_ // 2, 2).any(axis=(1, 3))
        segs = wall_segments(Wl)
        ext = exterior_openings(Wl, cls)
        lines = stroke_lines(d, fr)
        fl = dict(
            walls=[[round(v, 2) for v in s] for s in segs],
            ext=ext,
            doors=door_arcs(d, fr, Wl),
            balconies=balconies(lines) if floor >= 2 else [],
            lifts=lifts(lines),
            flights=flights(lines),
            labels=page_words(page, fr, cls),
        )
        # stored class raster at CRES: majority of fine pixels
        f = int(round(CRES / RES))
        H, W = cls.shape
        c2 = cls[:H // f * f, :W // f * f].reshape(H // f, f, W // f, f).transpose(0, 2, 1, 3).reshape(H // f, W // f, -1)
        cnt = np.stack([(c2 == v).sum(-1) for v in range(6)], -1)
        cc = cnt.argmax(-1).astype(np.uint8)
        wl2 = Wl[:H // f * f, :W // f * f].reshape(H // f, f, W // f, f).mean(axis=(1, 3))
        fl["cls_shape"] = list(cc.shape)
        fl["cls"] = rle(cc)
        fl["wall_frac"] = rle((wl2 * 255).astype(np.uint8))
        out["floors"][floor] = fl
        print(f"   walls {len(segs)}  ext {len(ext)}  doors {len(fl['doors'])}  balconies {len(fl['balconies'])}"
              f"  lifts {len(fl['lifts'])}  flights {len(fl['flights'])}  labels {len(fl['labels'])}")
        if scratch:
            np.save(scratch / f"wl{floor}.npy", Wl)
            np.save(scratch / f"cls{floor}.npy", cls)
    rooms, rep = flat_rooms(doc, walls10, {f: out["floors"][f]["labels"] for f in out["floors"]})
    for r in rep:
        print("   1:100", r)
    for f, fr_ in rooms.items():
        out["floors"][f]["flats"] = fr_
    # courtyard (page 8)
    page8 = doc[COURT_PAGE - 1]
    d8 = page8.get_drawings()
    fr8, res8 = fit_court(d8)
    print(f"courtyard page {COURT_PAGE}: x0 {fr8.x0:.2f} y0 {fr8.y0:.2f}")
    for r in res8:
        print("   ", r)
    cc = court_classes(page8, fr8)
    out["court"] = dict(page=COURT_PAGE, x0=round(fr8.x0, 3), y0=round(fr8.y0, 3), residuals=res8,
                        box=list(COURT_BOX), res=COURT_RES, shape=list(cc.shape), classes=COURT_CLASSES,
                        cls=rle(cc), poly=COURT_POLY, trees=court_trees(d8, fr8), **court_items(page8, d8, fr8))
    print(f"   trees {len(out['court']['trees'])}  beds {len(out['court']['beds'])}  shelter {out['court']['shelter']}")
    if scratch:
        pal = np.array([(120, 190, 90), (40, 110, 40), (200, 200, 200), (230, 210, 150), (140, 100, 60),
                        (230, 190, 170), (120, 120, 120)], np.uint8)
        Image.fromarray(pal[cc]).resize((cc.shape[1] * 4, cc.shape[0] * 4), Image.NEAREST).save(scratch / "court_cls.png")
    # roof elements: the floor-5 plan shows the roofs of the 4-storey parts, the floor-6 plan those of the
    # 5-storey parts
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
    foot = foot_poly()
    f5 = foot.difference(unary_union([sbox(0, 34.0, 15.03, 39.21), sbox(15.03, 51.6, 37.18, 62.83)]))
    f6 = unary_union([sbox(0, 0, 19.2, 15.07), sbox(29.0, 0, 52.0, 15.07)])
    roofs = []
    for pn, region, fl in ((19, foot.difference(f5), 4), (20, f5.difference(f6), 5)):
        page = doc[pn - 1]
        dd = page.get_drawings()
        tr = out["transforms"][pn - 14]
        els = roof_elements(dd, Frame(tr["x0"], tr["y0"]), region.buffer(-0.3))
        roofs += [e + [fl] for e in els]
        print(f"   roof elements on page {pn}: {len(els)}")
    out["roof"] = roofs

    # brochure crops for compare_plans.png (made by test_naurunkatu1.py): floor plans 1, 3 and 6 in the
    # local frame (b to the right, a up, 10 px/m) and the Naurunkatu elevation (page 9, 1:600; a falls to the
    # right, 10 px/m, from 26 m above to 1 m below the street)
    src = Path(args.out).parent / "sources"
    src.mkdir(exist_ok=True)
    imgs = {}
    for f in (1, 3, 6):
        tr = out["transforms"][f]
        x0, y0 = tr["x0"], tr["y0"]
        clip = fitz.Rect(x0 + K * B_MIN, y0 - K * A_MAX, x0 + K * B_MAX, y0 - K * A_MIN)
        doc[tr["page"] - 1].get_pixmap(matrix=fitz.Matrix(10 / K, 10 / K), clip=clip, alpha=False).save(src / f"plan_f{f}.png")
        imgs[f"plan_f{f}"] = dict(page=tr["page"], a=[A_MIN, A_MAX], b=[B_MIN, B_MAX], px_per_m=10)
    ke, xa0, yg = 4.741, 418.2, 611.0          # pt per metre, page x of a = 0 and of the street line (measured)
    clip = fitz.Rect(xa0 - ke * 70, yg - ke * 26, xa0 + ke * 3, yg + ke * 1)
    doc[8].get_pixmap(matrix=fitz.Matrix(10 / ke, 10 / ke), clip=clip, alpha=False).save(src / "elev_naurunkatu.png")
    imgs["elev_naurunkatu"] = dict(page=9, a=[70, -3], height=[26, -1], px_per_m=10, scale_pt_per_m=ke)
    out["images"] = imgs
    json.dump(out, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("wrote", args.out)


if __name__ == "__main__":
    main()
