"""Dev tool (PyMuPDF venv only, never imported by the feature): vector floor plans -> plans/<key>.json.

    <helsinki-mc venv>/python -I features/jatka_interiors/tools/vector_plans.py [key ...]

Second pass of the tracing ("vectorise first, rasterise last"):
  1. scale and placement: the plan page is fitted onto the building-register footprint once
     (trace_plans.trace_page / register.fit; cached in sources/fit_<key>.json);
  2. walls as vectors: the page's dark filled paths (and, where config says so, thick dark strokes) are
     painted in page order into the building frame (the plan rotated to its own wall axes, 5 cm raster);
     straight wall pieces >= 0.8 m are taken out with a long line element along each axis, each piece
     becomes a segment (axis, centre line, from, to); collinear pieces are merged, gaps of 0.6-1.5 m in a
     merged wall are doorways, smaller gaps are closed, wider ones stay open (open-plan kitchens);
  3. the plan is shifted (< 0.5 m) so the wall centre lines fall on 1 m cell centres, the segments are
     snapped to the 1 m grid of the building frame, free-standing stubs are dropped;
  4. rooms = closed regions of the snapped grid (>= 2 m2; < 4 m2 only with a door), named by the plan's
     words (OH, K, MH, KH, S, VH, ET, PARV, ...); flats = the rooms reached from a flat label (A 12) through
     doorways without passing the stair hall / corridor (common rooms); every flat keeps exactly one
     entrance door to a common room, doors between different flats are walled up, a flat without a
     doorway to the corridor gets one where its hall (else any room) shares a wall with the corridor;
  5. the finished storey is turned into the world: every world cell takes the frame cell under its centre
     (whole cells); where two rooms then touch, the smaller keeps its cells and the other gets a wall;
     doorways are re-found on the world grid; the stair core (4 x 4, stair round a 2 x 2 lift) is placed
     where it overlaps the common rooms most.
Writes plans/<key>.json and sources/v_<key>_p<page>.png (plan overlay, not committed).
"""
import json
import math
import sys
from collections import deque
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import config  # noqa: E402
import pdfplan  # noqa: E402
import register as RG  # noqa: E402
import trace_plans as TP  # noqa: E402

FEAT = HERE.parent
RAW = FEAT.parent.parent / "data" / "raw"
SRC = FEAT / "sources"
RES = 0.05                      # m per pixel of the frame raster
NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
COMMON = set("cltrpgy")         # stair hall/corridor, laundry, technical, commercial, bikes, garage, club
HABIT = set("omkey")
MIN_ROOM = 4                    # m2: smaller rooms join a neighbour of the same flat


# ------------------------------------------------------------------ frame
class Frame:
    """Building frame: world rotated by -phi about pivot (metres). Plan geometry is drawn shifted by delta."""

    def __init__(self, phi, pivot):
        self.phi, self.px, self.pz = phi, pivot[0], pivot[1]
        self.c, self.s = math.cos(phi), math.sin(phi)

    def w2f(self, x, z):
        x, z = np.asarray(x, float) - self.px, np.asarray(z, float) - self.pz
        return self.c * x + self.s * z, -self.s * x + self.c * z

    def f2w(self, u, v):
        u, v = np.asarray(u, float), np.asarray(v, float)
        return self.px + self.c * u - self.s * v, self.pz + self.s * u + self.c * v


def fit_page(B, P, poly, x0, z0, fp, ref, key):
    """Plan -> world similarity transform of a page (cached)."""
    cache = SRC / f"fit_{key}.json"
    C = json.loads(cache.read_text()) if cache.exists() else {}
    tag = f"{P['page']}:{P['clip']}"
    if tag not in C:
        _m, _s, T, _w, _p, ppt = TP.trace_page(B, P, poly, x0, z0, fp, ref)
        C[tag] = dict(s=T["s"], th=T["th"], wc=T["wc"], pc=T["pc"], iou=T["iou"], ppt=ppt)
        cache.write_text(json.dumps(C))
    return C[tag]


def page_items(B, P, page):
    """The page's paths in painting order: ('poly', pts, 1 dark / 0 light), ('line', a, b, width) thick dark
    strokes, ('thin', a, b) other dark strokes (partition outlines, furniture), ('flat', pts, rgb) the light
    coloured fills that mark flats."""
    clip = P["clip"]
    er = P.get("erase", [])
    wmin = B.get("stroke_min")
    out = []
    for p in page.get_drawings():
        r = p["rect"]
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        if not (clip[0] <= cx <= clip[2] and clip[1] <= cy <= clip[3]):
            continue
        if any(a <= cx <= c and b <= cy <= d for a, b, c, d in er):
            continue
        f = p.get("fill")
        if f is not None and p["type"] in ("f", "fs"):
            dark = pdfplan.lum(f) < B.get("dark", 0.4) and (max(f) - min(f)) < 0.25
            for poly in pdfplan.path_polys(p):
                out.append(("poly", poly, 1 if dark else 0))
                if not dark and 0.45 < pdfplan.lum(f) < 0.985 and (max(f) - min(f)) >= B.get("flat_sat", 0.03):
                    out.append(("flat", poly, tuple(round(c, 3) for c in f[:3])))
        col = p.get("color")
        w = p.get("width") or 0
        if col is None or p["type"] not in ("s", "fs") or pdfplan.lum(col) >= 0.4:
            continue
        thick = wmin and w >= wmin
        for it in p["items"]:
            segs = []
            if it[0] == "c":
                out.append(("arc", (it[1].x, it[1].y), (it[2].x, it[2].y), (it[3].x, it[3].y), (it[4].x, it[4].y)))
            if it[0] == "l":
                segs = [((it[1].x, it[1].y), (it[2].x, it[2].y))]
            elif it[0] == "re":
                q = it[1]
                cs = [(q.x0, q.y0), (q.x1, q.y0), (q.x1, q.y1), (q.x0, q.y1)]
                segs = [(cs[i], cs[(i + 1) % 4]) for i in range(4)]
            for a, b in segs:
                out.append(("line", a, b, w) if thick else ("thin", a, b))
    return out


def partitions(thin):
    """Light partitions drawn as two parallel lines 7-20 cm apart: [(orient, c0, c1, lo, hi)] (frame m)."""
    H, V = [], []
    for (a, b) in thin:
        du, dv = b[0] - a[0], b[1] - a[1]
        L = math.hypot(du, dv)
        if L < 0.6:
            continue
        if abs(dv) < 0.035 * L:
            H.append(((a[1] + b[1]) / 2, min(a[0], b[0]), max(a[0], b[0])))
        elif abs(du) < 0.035 * L:
            V.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
    out = []
    for arr, o in ((H, "h"), (V, "v")):
        arr.sort()
        for i in range(len(arr)):
            c, a, b = arr[i]
            for j in range(i + 1, len(arr)):
                c2, a2, b2 = arr[j]
                if c2 - c > 0.2:
                    break
                if c2 - c < 0.07:
                    continue
                lo, hi = max(a, a2), min(b, b2)
                # the two faces of one wall: about the same extent (a T-junction may cut one face short)
                if hi - lo >= 0.6 and (abs(a - a2) < 0.3 or abs(b - b2) < 0.3) and \
                        (hi - lo) >= 0.7 * max(b - a, b2 - a2):
                    out.append((o, c, c2, lo, hi))
    return out


def poly_thickness(pts):
    a = np.asarray(pts, float)
    x, y = a[:, 0], a[:, 1]
    area = 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    per = np.hypot(np.diff(np.r_[x, x[0]]), np.diff(np.r_[y, y[0]])).sum()
    return 2 * area / max(per, 1e-6), area


# ------------------------------------------------------------------ vector walls -> segments
def wall_raster(items, to_frame, m_per_pt, bounds, use_thin=True):
    U0, V0, U1, V1 = bounds
    W, H = int((U1 - U0) / RES) + 1, int((V1 - V0) / RES) + 1
    img = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(img)
    thin = []
    px = lambda u, v: ((u - U0) / RES, (v - V0) / RES)   # noqa: E731
    for it in items:
        if it[0] == "poly":
            pts = to_frame(it[1])
            th, area = poly_thickness(pts)
            if it[2] and th > 0.6:                       # a dark area (hatch, legend), not a wall
                continue
            if not it[2] and area < 0.05:
                continue
            dr.polygon([px(u, v) for u, v in pts], fill=255 if it[2] else 0)
        elif it[0] == "line":
            a, b = to_frame([it[1], it[2]])
            wpx = max(1, int(round(it[3] * m_per_pt / RES)))
            dr.line([px(*a), px(*b)], fill=255, width=wpx)
        elif it[0] == "thin":
            thin.append(tuple(to_frame([it[1], it[2]])))
    parts = partitions(thin) if use_thin else []
    for o, c0, c1, lo, hi in parts:
        if o == "h":
            dr.rectangle([px(lo, c0), px(hi, c1)], fill=255)
        else:
            dr.rectangle([px(c0, lo), px(c1, hi)], fill=255)
    return np.asarray(img) > 127, len(parts)


def segments(M, bounds):
    """Straight wall pieces of the raster: [('h'|'v', centre, a, b, thickness)] and solid blocks."""
    U0, V0 = bounds[0], bounds[1]
    L = int(round(0.8 / RES))
    segs, blocks = [], []
    for orient, st in (("h", np.ones((1, L), bool)), ("v", np.ones((L, 1), bool))):
        A = ndimage.binary_opening(M, structure=st)
        lab, n = ndimage.label(A)
        for i, sl in enumerate(ndimage.find_objects(lab)):
            comp = lab[sl] == i + 1
            sv, su = sl
            if orient == "h":
                length = (su.stop - su.start) * RES
                thick = comp.sum() * RES * RES / length
                rows = np.nonzero(comp.any(1))[0]
                cen = V0 + (sv.start + (comp.sum(1) * np.arange(comp.shape[0])).sum() / comp.sum() + 0.5) * RES
                a, b = U0 + su.start * RES, U0 + su.stop * RES
            else:
                length = (sv.stop - sv.start) * RES
                thick = comp.sum() * RES * RES / length
                cen = U0 + (su.start + (comp.sum(0) * np.arange(comp.shape[1])).sum() / comp.sum() + 0.5) * RES
                a, b = V0 + sv.start * RES, V0 + sv.stop * RES
            ext = (sv.stop - sv.start) * RES if orient == "h" else (su.stop - su.start) * RES
            if thick > 0.75 or ext > 1.2:
                blocks.append((U0 + su.start * RES, V0 + sv.start * RES, U0 + su.stop * RES, V0 + sv.stop * RES))
            else:
                segs.append([orient, cen, a, b, thick])
    return segs, blocks


def merge_lines(segs):
    """Collinear pieces (centre within 0.35 m) -> lines: [orient, centre, [[a, b], ...] sorted]."""
    lines = []
    for o in "hv":
        ss = sorted([s for s in segs if s[0] == o], key=lambda s: s[1])
        groups = []
        for s in ss:
            for g in groups:
                if abs(g["c"] - s[1]) < 0.35 and any(s[2] - 1.8 < b and a - 1.8 < s[3] for a, b in g["r"]):
                    g["r"].append((s[2], s[3]))
                    wsum = g["w"] + (s[3] - s[2])
                    g["c"] = (g["c"] * g["w"] + s[1] * (s[3] - s[2])) / wsum
                    g["w"] = wsum
                    break
            else:
                groups.append(dict(c=s[1], r=[(s[2], s[3])], w=s[3] - s[2]))
        for g in groups:
            rs = sorted(g["r"])
            m = [list(rs[0])]
            for a, b in rs[1:]:
                if a <= m[-1][1] + 0.25:
                    m[-1][1] = max(m[-1][1], b)
                else:
                    m.append([a, b])
            lines.append([o, g["c"], m])
    return lines


def grid_offset(lines):
    """Shift (du, dv) of the plan that puts the wall centre lines on 1 m cell centres."""
    out = []
    for o in "vh":          # vertical walls fix u, horizontal walls fix v
        ang = [2 * math.pi * ((l[1] - 0.5) % 1.0) for l in lines if l[0] == o]
        w = [sum(b - a for a, b in l[2]) for l in lines if l[0] == o]
        if not ang:
            out.append(0.0)
            continue
        m = math.atan2(sum(wi * math.sin(a) for wi, a in zip(w, ang)), sum(wi * math.cos(a) for wi, a in zip(w, ang)))
        d = -m / (2 * math.pi)
        out.append(float((d + 0.5) % 1.0 - 0.5))
    return out


def snap(lines, blocks, delta, I0, J0, NI, NJ):
    """1 m grid of the building frame: 0 free, 1 wall, 2 doorway (cell [i, j] = frame [I0+i, J0+j])."""
    g = np.zeros((NI, NJ), np.uint8)
    doors = []
    du, dv = delta

    def put(i, j, val):
        if 0 <= i < NI and 0 <= j < NJ:
            if val == 2 or g[i, j] == 0:
                g[i, j] = val

    for o, c, runs in lines:
        sh_c, sh_r = (dv, du) if o == "h" else (du, dv)
        k = int(math.floor(c + sh_c))
        cells = []
        for a, b in runs:
            lo = int(math.floor(a + sh_r + 0.3))
            hi = max(lo, int(math.floor(b + sh_r - 0.3)))
            cells.append((lo, hi, a + sh_r, b + sh_r))
        for n, (lo, hi, a, b) in enumerate(cells):
            for t in range(lo, hi + 1):
                put(t - I0, k - J0, 1) if o == "h" else put(k - I0, t - J0, 1)
            if n + 1 < len(cells):
                lo2, hi2, a2, b2 = cells[n + 1]
                gap = a2 - b
                if gap < 0.6 or gap <= 1.5:
                    for t in range(hi + 1, lo2):
                        put(t - I0, k - J0, 1) if o == "h" else put(k - I0, t - J0, 1)
                if 0.6 <= gap <= 1.5:
                    t = int(math.floor((a2 + b) / 2))
                    ij = (t - I0, k - J0) if o == "h" else (k - I0, t - J0)
                    doors.append((ij, o))
    for u0, v0, u1, v1 in blocks:
        for i in range(int(math.floor(u0 + du + 0.3)), int(math.floor(u1 + du - 0.3)) + 1):
            for j in range(int(math.floor(v0 + dv + 0.3)), int(math.floor(v1 + dv - 0.3)) + 1):
                put(i - I0, j - J0, 1)
    for (i, j), o in doors:
        if 0 <= i < NI and 0 <= j < NJ:
            g[i, j] = 2
    return g


def prune(g, inside, n=2):
    """Drop free-standing wall stubs (wall cells with one wall neighbour), n cells deep."""
    for _ in range(n):
        solid = (g > 0) | ~inside
        pad = np.pad(solid, 1, constant_values=True)
        nb = pad[2:, 1:-1].astype(int) + pad[:-2, 1:-1] + pad[1:-1, 2:] + pad[1:-1, :-2]
        stub = (g == 1) & (nb <= 1) & inside
        if not stub.any():
            break
        g[stub] = 0
    return g


# ------------------------------------------------------------------ rooms, flats, doors (frame grid)
def label_rooms(free):
    lab, n = ndimage.label(free, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
    return lab, n


def door_sides(lab, i, j):
    """Rooms on the two sides of a doorway cell (straight across), or None."""
    NI, NJ = lab.shape
    for (a, b), (c, d) in (((1, 0), (-1, 0)), ((0, 1), (0, -1))):
        p, q = (i + a, j + b), (i + c, j + d)
        if 0 <= p[0] < NI and 0 <= p[1] < NJ and 0 <= q[0] < NI and 0 <= q[1] < NJ:
            ra, rb = int(lab[p]), int(lab[q])
            if ra and rb and ra != rb:
                return ra, rb
    return None


def plan_floor(B, P, page, Tc, fr, poly_f, key):
    """One plan page -> frame grid, rooms, flats, doors (frame cells)."""
    clip = P["clip"]
    ppt = Tc["ppt"]
    T = dict(s=Tc["s"], th=Tc["th"], wc=Tc["wc"], pc=Tc["pc"])
    m_per_pt = Tc["s"] * ppt

    def to_frame(pts, delta=(0.0, 0.0)):
        a = np.asarray(pts, float)
        wx, wz = RG.plan_to_world(T, (a[:, 0] - clip[0]) * ppt, (a[:, 1] - clip[1]) * ppt)
        u, v = fr.w2f(wx, wz)
        return list(zip((u + delta[0]).tolist(), (v + delta[1]).tolist()))

    U0, V0 = poly_f[:, 0].min() - 3, poly_f[:, 1].min() - 3
    U1, V1 = poly_f[:, 0].max() + 3, poly_f[:, 1].max() + 3
    bounds = (U0, V0, U1, V1)
    items = page_items(B, P, page)
    M, nparts = wall_raster(items, to_frame, m_per_pt, bounds, B.get("partitions", True))
    segs, blocks = segments(M, bounds)
    lines = merge_lines(segs)
    delta = grid_offset(lines) if fr.phi != 0 or B.get("shift", True) else [0.0, 0.0]
    I0, J0 = int(math.floor(U0)), int(math.floor(V0))
    NI, NJ = int(math.ceil(U1)) - I0, int(math.ceil(V1)) - J0
    g = snap(lines, blocks, delta, I0, J0, NI, NJ)
    # footprint cells of the frame grid (cell centres inside the register polygon)
    img = Image.new("1", (NI, NJ), 0)
    ImageDraw.Draw(img).polygon([(u - I0 - 0.5, v - J0 - 0.5) for u, v in poly_f], fill=1)
    inside = np.array(img, dtype=bool).T
    g[~inside] = 0
    g = prune(g, inside)
    # words
    words = []
    for w in pdfplan.words(page):
        if clip[0] <= w["x"] <= clip[2] and clip[1] <= w["y"] <= clip[3] and \
                not any(a <= w["x"] <= c and b <= w["y"] <= d for a, b, c, d in P.get("erase", [])):
            (u, v), = to_frame([(w["x"], w["y"])], delta)
            words.append(dict(t=w["t"], x=u - I0, z=v - J0))
    marks, apts = TP.word_marks(words)
    # door swings: a quarter circle from the closed to the open leaf; the doorway is half a leaf from the
    # hinge along one of its two ends (the one in the wall line is found later)
    hints = []
    for it in items:
        if it[0] != "arc":
            continue
        p0, c1, c2, p3 = [np.array(q) for q in to_frame([it[1], it[2], it[3], it[4]], delta)]
        L = float(np.linalg.norm(p3 - p0))
        if not 0.9 <= L <= 1.6:
            continue
        mid = (p0 + p3) / 2
        nrm = np.array([-(p3 - p0)[1], (p3 - p0)[0]]) / L
        side = 1.0 if np.dot((c1 + c2) / 2 - mid, nrm) > 0 else -1.0
        h = mid - side * nrm * L / 2
        for e in (p0, p3):
            q = h + (e - h) / 2
            hints.append((float(q[0]) - I0, float(q[1]) - J0))
    # flat fills: light coloured areas, one per flat (painting order: later on top)
    fid = np.full((NI, NJ), -1, np.int32)
    regions = []
    k = int(round(1 / RES))
    fine = Image.new("I", (NI * k, NJ * k), 0)
    dr = ImageDraw.Draw(fine)
    for it in items:
        if it[0] != "flat":
            continue
        pts = to_frame(it[1], delta)
        _th, area = poly_thickness(pts)
        if area < B.get("flat_min_area", 12):
            continue
        regions.append(dict(rgb=it[2], area=area))
        dr.polygon([((u - I0) * k, (v - J0) * k) for u, v in pts], fill=len(regions))
    if regions:
        fa = np.asarray(fine, np.int32).T                      # [u, v] fine pixels
        cov = np.zeros((len(regions) + 1, NI, NJ), np.int32)
        for r in range(1, len(regions) + 1):
            cov[r] = (fa == r).reshape(NI, k, NJ, k).sum(axis=(1, 3))
        cov[0] = k * k - cov[1:].sum(axis=0)
        best = cov.argmax(axis=0)
        fid = np.where((best > 0) & (cov.max(axis=0) >= 0.4 * k * k) & inside, best - 1, -1).astype(np.int32)
        keep = [r for r in range(len(regions)) if (fid == r).sum() >= 6]
        remap = np.full(len(regions) + 1, -1, np.int32)
        for n_, r in enumerate(keep):
            remap[r + 1] = n_
        fid = remap[fid + 1]
        regions = [regions[r] for r in keep]
    return dict(g=g, inside=inside, fid=fid, regions=regions, hints=hints, I0=I0, J0=J0, delta=delta, marks=marks, apts=apts, words=words,
                nseg=len(segs), nlines=len(lines))


def rooms_and_flats(F, core_f):
    """Rooms, room types, flats, common rooms and doors of a frame grid F (modified in place)."""
    g, inside = F["g"], F["inside"]
    NI, NJ = g.shape
    fid = F["fid"]
    use_fill = len(F["regions"]) > 0
    if use_fill:
        split_by_fill(g, inside, fid)
    free = inside & (g == 0)
    lab, n = label_rooms(free)
    # rooms that are slivers along the facade (between the plan's outer wall and the register outline)
    pad = np.pad(inside, 1)
    edge = inside & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])
    sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(n + 1))
    edge_n = ndimage.sum(edge, lab, index=np.arange(n + 1))
    doors = [(int(i), int(j)) for i, j in zip(*np.nonzero(g == 2))]
    doored = set()
    for i, j in doors:
        s = door_sides(lab, i, j)
        if s:
            doored |= set(s)
    for r in range(1, n + 1):
        if sizes[r] < 2 or (sizes[r] < 4 and r not in doored) or edge_n[r] >= 0.6 * sizes[r] or \
                (edge_n[r] >= 0.4 * sizes[r] and sizes[r] < 6):
            g[lab == r] = 1
    free = inside & (g == 0)
    lab, n = label_rooms(free)
    sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(n + 1)).astype(int)
    edge_n = ndimage.sum(edge, lab, index=np.arange(n + 1)).astype(int)
    # doors: keep those with a room on each side
    D = {}
    for i, j in [(int(i), int(j)) for i, j in zip(*np.nonzero(g == 2))]:
        s = door_sides(lab, i, j)
        if s:
            D[(i, j)] = s
        else:
            g[i, j] = 1

    # doorways where the plan draws a door swing over a wall between two rooms
    hints = F.get("hints", [])
    if hints:
        hint_cells = {}
        for hx, hz in hints:
            i, j = int(math.floor(hx)), int(math.floor(hz))
            d = (hx - i - 0.5) ** 2 + (hz - j - 0.5) ** 2
            if d < hint_cells.get((i, j), 9):
                hint_cells[(i, j)] = d
        best = {}
        for (i, j), d in hint_cells.items():
            if not (0 <= i < NI and 0 <= j < NJ) or g[i, j] != 1:
                continue
            for (a, b), (c, e) in (((1, 0), (-1, 0)), ((0, 1), (0, -1))):
                p, q = (i + a, j + b), (i + c, j + e)
                if 0 <= p[0] < NI and 0 <= p[1] < NJ and 0 <= q[0] < NI and 0 <= q[1] < NJ:
                    ra, rb = int(lab[p]), int(lab[q])
                    if ra and rb and ra != rb:
                        key = (min(ra, rb), max(ra, rb))
                        if key not in best or d < best[key][0]:
                            best[key] = (d, (i, j))
        have = set((min(a, b), max(a, b)) for a, b in D.values())
        for key, (d, c) in best.items():
            if key in have:
                continue
            g[c] = 2
            D[c] = key
        F["door_hints"] = len(best)

    def room_at(x, z):
        i, j = int(math.floor(x)), int(math.floor(z))
        best, bd = 0, 9.0
        for a in range(-2, 3):
            for b in range(-2, 3):
                p = (i + a, j + b)
                if 0 <= p[0] < NI and 0 <= p[1] < NJ and lab[p]:
                    d = (p[0] + 0.5 - x) ** 2 + (p[1] + 0.5 - z) ** 2
                    if d < bd:
                        best, bd = int(lab[p]), d
        return best

    codes = {}
    for m in F["marks"]:
        r = room_at(m[0] + 0.5, m[1] + 0.5)
        if r:
            codes.setdefault(r, []).append(m[2])
    # flat labels: stacked labels (one per storey of a typical floor) are one flat position
    pos = []
    for a in F["apts"]:
        for p in pos:
            if abs(p["x"] - a[0]) <= 2 and abs(p["z"] - a[1]) <= 3:
                if a[2] not in p["ids"]:
                    p["ids"].append(a[2])
                p["type"] = p["type"] or a[3]
                break
        else:
            pos.append(dict(x=a[0], z=a[1], ids=[a[2]], type=a[3]))
    seeds = {}
    for p in pos:
        r = room_at(p["x"] + 0.5, p["z"] + 0.5)
        if r:
            seeds.setdefault(r, []).append(p)
    adj = {r: set() for r in range(1, n + 1)}
    for (i, j), (a, b) in D.items():
        adj[a].add(b)
        adj[b].add(a)
    if use_fill:
        flats, owner, common = flats_from_fill(F, lab, n, sizes, seeds, pos, codes, adj)
    else:
        flats, owner, common = flats_from_labels(lab, n, sizes, seeds, codes, adj, core_f)
    # rooms nobody reached: storage of the common area, or a room of the flat it shares most wall with
    wall_nb = {}
    for i in range(NI):
        for j in range(NJ):
            if g[i, j] != 1:
                continue
            for (a, b), (c, d) in (((1, 0), (-1, 0)), ((0, 1), (0, -1))):
                p, qq = (i + a, j + b), (i + c, j + d)
                if 0 <= p[0] < NI and 0 <= p[1] < NJ and 0 <= qq[0] < NI and 0 <= qq[1] < NJ:
                    ra, rb = int(lab[p]), int(lab[qq])
                    if ra and rb and ra != rb:
                        wall_nb.setdefault((ra, rb), []).append((i, j))
                        wall_nb.setdefault((rb, ra), []).append((i, j))
    for r in range(1, n + 1):
        if r in owner or r in common:
            continue
        if adj[r] & common and not any(s in owner for s in adj[r]):
            common.add(r)
            codes.setdefault(r, []).append("v")
            continue
        cand = [(len(c), s) for (a, s), c in wall_nb.items() if a == r and s in owner]
        if cand:
            _, s = max(cand)
            fi = owner[s]
            owner[r] = fi
            flats[fi]["rooms"].append(r)
            if not (adj[r] & set(flats[fi]["rooms"])):
                cells = wall_nb[(r, s)]
                cells.sort(key=lambda c: (c[0] - np.mean([x for x, _ in cells])) ** 2 + (c[1] - np.mean([z for _, z in cells])) ** 2)
                c = cells[0]
                g[c] = 2
                D[c] = (r, s)
                adj[r].add(s)
                adj[s].add(r)
        else:
            cc = [(len(c), s) for (a, s), c in wall_nb.items() if a == r and s in common]
            if cc:
                common.add(r)
                codes.setdefault(r, []).append("v")
                _, s = max(cc)
                c = wall_nb[(r, s)][len(wall_nb[(r, s)]) // 2]
                g[c] = 2
                D[c] = (r, s)
                adj[r].add(s)
                adj[s].add(r)
    # minor partitions: a room under 4 m2 joins the neighbour of its own flat (or of the common area) it
    # shares the longest wall with; the wall between them goes
    for _ in range(3):
        changed = False
        for r in range(1, n + 1):
            wet = any(c in "bwk" for c in codes.get(r, []))
            if "s" in codes.get(r, []):
                continue
            if sizes[r] == 0 or sizes[r] >= (2 if wet else MIN_ROOM):
                continue
            grp = owner.get(r, -1 if r in common else -9)
            best = None
            for (a, b), cells in wall_nb.items():
                if a != r or sizes[b] == 0:
                    continue
                gb = owner.get(b, -1 if b in common else -9)
                if gb != grp or grp == -9:
                    continue
                if best is None or len(cells) > len(best[1]):
                    best = (b, cells)
            if best is None:
                continue
            tgt, cells = best
            for c in cells:
                if g[c] == 1:
                    g[c] = 0
                    lab[c] = tgt
            for c in [c for c, ab in D.items() if set(ab) == {r, tgt}]:
                g[c] = 0
                lab[c] = tgt
                del D[c]
            lab[lab == r] = tgt
            sizes[tgt] += sizes[r] + len(cells)
            sizes[r] = 0
            for c, (a, b) in list(D.items()):
                D[c] = (tgt if a == r else a, tgt if b == r else b)
            for key in [k for k in wall_nb if r in k]:
                cs = wall_nb.pop(key)
                nk = (tgt if key[0] == r else key[0], tgt if key[1] == r else key[1])
                if nk[0] != nk[1]:
                    wall_nb.setdefault(nk, []).extend(c for c in cs if g[c] == 1)
            if r in codes:
                codes.setdefault(tgt, []).extend(c for c in codes.pop(r) if c not in "bwsv")
            adj[tgt] |= adj.pop(r, set()) - {tgt, r}
            for x in adj.values():
                if r in x:
                    x.discard(r)
                    x.add(tgt)
            adj[tgt].discard(tgt)
            if r in owner:
                flats[owner[r]]["rooms"].remove(r)
                del owner[r]
            common.discard(r)
            changed = True
        if not changed:
            break
    flat_of = lambda r: owner.get(r, -1 if r in common else -9)   # noqa: E731
    # doors: none between flats; one entrance per flat
    for c, (a, b) in list(D.items()):
        fa, fb = flat_of(a), flat_of(b)
        if (fa >= 0 and fb >= 0 and fa != fb) or fa == -9 or fb == -9:
            g[c] = 1
            del D[c]
    rtype = {}
    for r in range(1, n + 1):
        cs = codes.get(r, [])
        if cs:
            rtype[r] = sorted(cs, key=lambda c: TP.CODE_PRI.index(c) if c in TP.CODE_PRI else 99)[0]
    for r in common:
        rtype.setdefault(r, "c")
    for fi, f in enumerate(flats):
        type_flat(f, rtype, sizes, edge_n, adj)
        rooms = set(f["rooms"])
        ent = [(c, a if flat_of(a) == fi else b, b if flat_of(a) == fi else a) for c, (a, b) in D.items()
               if (flat_of(a) == fi and flat_of(b) == -1) or (flat_of(b) == fi and flat_of(a) == -1)]
        ent.sort(key=lambda e: (rtype.get(e[1]) != "e", -sizes[e[2]]))
        for c, _, _ in ent[1:]:
            g[c] = 1
            del D[c]
        if ent:
            f["entrance"] = ent[0][0]
        else:
            cand = []
            for r in rooms:
                for (a, s), cells in wall_nb.items():
                    if a == r and s in common:
                        for c in cells:
                            if g[c] == 1:
                                cand.append(((rtype.get(r) != "e", rtype.get(r) in "bswv" if rtype.get(r) else False,
                                              -sizes[s]), c, r, s))
            if cand:
                cand.sort()
                _, c, r, s = cand[0]
                g[c] = 2
                D[c] = (r, s)
                f["entrance"] = c
            else:
                f["entrance"] = None
    F.update(lab=lab, n=n, sizes=sizes, rtype=rtype, common=common, owner=owner, flats=flats, D=D, edge_n=edge_n)
    return F


def flats_from_labels(lab, n, sizes, seeds, codes, adj, core_f):
    """Flats without fills: rooms reached from a flat label through doorways, not through common rooms."""
    NI, NJ = lab.shape
    common = set()
    for r, cs in codes.items():
        if r in seeds:
            continue
        top = sorted(cs, key=lambda c: TP.CODE_PRI.index(c) if c in TP.CODE_PRI else 99)[0]
        if top in COMMON:
            common.add(r)
    for ci, cj in core_f:
        for a in range(-1, 5):
            for b in range(-1, 5):
                p = (ci + a, cj + b)
                if 0 <= p[0] < NI and 0 <= p[1] < NJ and lab[p] and lab[p] not in seeds:
                    common.add(int(lab[p]))
    # corridors: unnamed rooms without a flat label next to a common room
    grow = True
    while grow:
        grow = False
        for r in range(1, n + 1):
            if r in common or r in seeds or r in codes:
                continue
            if adj[r] & common and (sizes[r] >= 6 or len(adj[r]) >= 3):
                common.add(r)
                grow = True
    # flats: rooms reached from the label through doorways, not through common rooms
    flats = []
    owner = {}
    q = deque()
    for r, ps in seeds.items():
        if r in common:
            continue
        p = ps[0]
        fi = len(flats)
        flats.append(dict(ids=p["ids"], type=p["type"], x=p["x"], z=p["z"], rooms=[r], extra=[pp["ids"] for pp in ps[1:]]))
        owner[r] = fi
        q.append(r)
    while q:
        r = q.popleft()
        for s in adj[r]:
            if s in owner or s in common or s in seeds:
                continue
            owner[s] = owner[r]
            flats[owner[r]]["rooms"].append(s)
            q.append(s)
    return flats, owner, common


def split_by_fill(g, inside, fid):
    """A room of the snapped grid that spans two flat fills (or a fill and the corridor) gets a wall where
    the fills meet; a fill covering only a few cells of a room is noise."""
    free = inside & (g == 0)
    lab, n = label_rooms(free)
    for r in range(1, n + 1):
        m = lab == r
        vals, cnt = np.unique(fid[m], return_counts=True)
        if len(vals) < 2:
            continue
        tot = cnt.sum()
        big = set(int(v) for v, c in zip(vals, cnt) if c >= 3 and c >= 0.12 * tot)
        if len(big) < 2:
            continue
        cells = list(zip(*np.nonzero(m)))
        for i, j in cells:
            fa = int(fid[i, j])
            if fa not in big or g[i, j] != 0:
                continue
            for di, dj in NB4:
                p = (i + di, j + dj)
                if not (0 <= p[0] < NI_(g) and 0 <= p[1] < NJ_(g)) or not m[p] or g[p] != 0:
                    continue
                fb = int(fid[p])
                if fb in big and fb != fa:
                    # the wall goes on the corridor side, between two flats on the higher fill index
                    w = (i, j) if (fa == -1 or (fb != -1 and fa > fb)) else p
                    g[w] = 1


def NI_(g):
    return g.shape[0]


def NJ_(g):
    return g.shape[1]


def flats_from_fill(F, lab, n, sizes, seeds, pos, codes, adj):
    """Flats from the plan's flat fills: a room belongs to the fill under most of its cells; fills with a
    flat label are flats, a fill without one joins the labelled fill of the same colour it touches."""
    fid = F["fid"]
    reg_of = {}
    for r in range(1, n + 1):
        vals, cnt = np.unique(fid[lab == r], return_counts=True)
        reg_of[r] = int(vals[np.argmax(cnt)])
    # labels -> region
    lab_reg = {}
    for p in pos:
        i, j = int(p["x"]), int(p["z"])
        best = None
        for a in range(-2, 3):
            for b in range(-2, 3):
                q = (i + a, j + b)
                if 0 <= q[0] < fid.shape[0] and 0 <= q[1] < fid.shape[1] and fid[q] >= 0:
                    d = a * a + b * b
                    if best is None or d < best[0]:
                        best = (d, int(fid[q]))
        if best:
            lab_reg.setdefault(best[1], []).append(p)
    regions = sorted(set(v for v in reg_of.values() if v >= 0))
    # unlabelled fills: join a touching labelled fill of the same colour
    touch = {}
    for di, dj in ((1, 0), (0, 1)):
        a, b = fid[:fid.shape[0] - di, :fid.shape[1] - dj], fid[di:, dj:]
        for x, y in zip(a[(a != b) & (a >= 0) & (b >= 0)], b[(a != b) & (a >= 0) & (b >= 0)]):
            touch[(int(x), int(y))] = touch.get((int(x), int(y)), 0) + 1
            touch[(int(y), int(x))] = touch.get((int(y), int(x)), 0) + 1
    merge = {}
    for rg in regions:
        if rg in lab_reg:
            continue
        cand = [(c, o) for (x, o), c in touch.items() if x == rg and o in lab_reg and
                F["regions"][o]["rgb"] == F["regions"][rg]["rgb"]]
        if cand:
            merge[rg] = max(cand)[1]
    flats, owner, common = [], {}, set()
    fl_of_reg = {}
    for rg in regions:
        tgt = merge.get(rg, rg)
        if tgt not in fl_of_reg:
            ps = lab_reg.get(tgt, [])
            p = ps[0] if ps else None
            fl_of_reg[tgt] = len(flats)
            flats.append(dict(ids=p["ids"] if p else ["?"], type=p["type"] if p else "", x=p["x"] if p else 0,
                              z=p["z"] if p else 0, rooms=[], extra=[q["ids"] for q in ps[1:]], region=tgt))
        fl_of_reg[rg] = fl_of_reg[tgt]
    F["reg2flat"] = dict(fl_of_reg)
    for r in range(1, n + 1):
        rg = reg_of[r]
        if rg >= 0:
            fi = fl_of_reg[rg]
            owner[r] = fi
            flats[fi]["rooms"].append(r)
        else:
            common.add(r)
    return flats, owner, common


def type_flat(f, rtype, sizes, edge_n, adj):
    """Room types of a flat's unnamed rooms: windows (facade) and size."""
    rooms = f["rooms"]
    have = set(rtype.get(r) for r in rooms)
    un = [r for r in rooms if r not in rtype]
    win = sorted([r for r in un if edge_n[r] > 0 and sizes[r] >= 6], key=lambda r: -sizes[r])
    dark = sorted([r for r in un if r not in win], key=lambda r: sizes[r])
    for r in win:
        rtype[r] = "o" if "o" not in have else "m"
        have.add(rtype[r])
    sauna = "s" in (f["type"] or "")
    for r in dark:
        if "b" not in have and 3 <= sizes[r] <= 10:
            rtype[r] = "b"
        elif sauna and "s" not in have and 2 <= sizes[r] <= 5:
            rtype[r] = "s"
        elif sizes[r] >= 6 or len(adj[r]) >= 2:
            rtype[r] = "e"
        elif "w" not in have and sizes[r] >= 2 and "b" in have:
            rtype[r] = "w"
        else:
            rtype[r] = "v"
        have.add(rtype[r])
    if "o" not in have and rooms:
        big = max(rooms, key=lambda r: sizes[r])
        rtype[big] = "o"
    f["kitchen_in_living"] = "k" not in set(rtype.get(r) for r in rooms)


# ------------------------------------------------------------------ world
def to_world(F, fr, x0, z0, fp):
    """World grid of a storey: room id per cell (>0), 0 wall, -1 outside, -2 facade ring, -3 doorway."""
    g, lab, D = F["g"], F["lab"], F["D"]
    I0, J0 = F["I0"], F["J0"]
    NI, NJ = g.shape
    nx, nz = fp.shape
    pad = np.pad(fp, 1)
    ring = fp & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])
    X, Z = np.meshgrid(np.arange(nx), np.arange(nz), indexing="ij")
    u, v = fr.w2f(X + x0 + 0.5, Z + z0 + 0.5)
    fi, fj = np.floor(u).astype(int) - I0, np.floor(v).astype(int) - J0
    ok = (fi >= 0) & (fi < NI) & (fj >= 0) & (fj < NJ)
    W = np.full((nx, nz), -1, np.int32)
    sel = fp & ok
    vals = np.where(g == 0, lab, 0)
    W[sel] = vals[fi[sel], fj[sel]]
    W[fp & ~ok] = 0
    W[ring] = -2
    WF = np.full((nx, nz), -1, np.int32)
    r2f = F.get("reg2flat", {})
    fv = np.vectorize(lambda v: r2f.get(int(v), -1))(F["fid"]) if r2f else np.full(g.shape, -1)
    WF[sel] = fv[fi[sel], fj[sel]]
    F["WF"] = WF
    sizes = {int(r): int(c) for r, c in zip(*np.unique(W[W > 0], return_counts=True))}
    # rooms that now touch: the bigger one gives up the cell
    changed = True
    while changed:
        changed = False
        for dx, dz in ((1, 0), (0, 1)):
            a = W[:nx - dx, :nz - dz]
            b = W[dx:, dz:]
            clash = (a > 0) & (b > 0) & (a != b)
            for x, z in zip(*np.nonzero(clash)):
                ra, rb = W[x, z], W[x + dx, z + dz]
                if ra <= 0 or rb <= 0 or ra == rb:
                    continue
                if sizes.get(int(ra), 0) >= sizes.get(int(rb), 0):
                    W[x, z] = 0
                else:
                    W[x + dx, z + dz] = 0
                changed = True
    # one piece per room
    for r in list(sizes):
        m = W == r
        lb, k = ndimage.label(m, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
        if k > 1:
            cnt = np.bincount(lb.ravel())
            cnt[0] = 0
            W[(lb != np.argmax(cnt)) & m] = 0
    # the plan's outer wall drawn inside the register outline: rooms reach the facade ring
    for _ in range(2):
        add = []
        for x, z in zip(*np.nonzero((W == 0) & fp & ~ring)):
            for dx, dz in NB4:
                o, q = (x - dx, z - dz), (x + dx, z + dz)
                if not (0 <= o[0] < nx and 0 <= o[1] < nz and 0 <= q[0] < nx and 0 <= q[1] < nz):
                    continue
                if W[o] == -2 and W[q] > 0:
                    nb = set(int(W[x + a, z + b]) for a, b in NB4 if 0 <= x + a < nx and 0 <= z + b < nz)
                    if set(v for v in nb if v > 0) == {int(W[q])}:
                        add.append((x, z, int(W[q])))
                    break
        for x, z, r in add:
            nb = set(int(W[x + a, z + b]) for a, b in NB4 if 0 <= x + a < nx and 0 <= z + b < nz)
            if set(v for v in nb if v > 0) <= {r}:
                W[x, z] = r
    # doorways on the world grid
    wdoors = {}
    for (i, j), (a, b) in D.items():
        cx, cz = fr.f2w(i + I0 + 0.5, j + J0 + 0.5)
        cx, cz = float(cx) - x0, float(cz) - z0
        best = None
        for x in range(int(cx) - 2, int(cx) + 3):
            for z in range(int(cz) - 2, int(cz) + 3):
                if not (0 <= x < nx and 0 <= z < nz) or W[x, z] != 0 or not fp[x, z]:
                    continue
                nb = [int(W[x + dx, z + dz]) for dx, dz in NB4 if 0 <= x + dx < nx and 0 <= z + dz < nz]
                rs = set(r for r in nb if r > 0)
                if a not in rs or b not in rs or rs - {a, b} or -3 in nb:
                    continue
                straight = any(0 <= x + dx < nx and 0 <= x - dx < nx and 0 <= z + dz < nz and 0 <= z - dz < nz and
                               {int(W[x + dx, z + dz]), int(W[x - dx, z - dz])} == {a, b} for dx, dz in ((1, 0), (0, 1)))
                d = (x + 0.5 - cx) ** 2 + (z + 0.5 - cz) ** 2 + (0 if straight else 3)
                if best is None or d < best[0]:
                    best = (d, x, z)
        if best and best[0] < 6:
            W[best[1], best[2]] = -3
            wdoors[(best[1], best[2])] = (a, b, (i, j))
    return W, ring, wdoors


def place_cores(worlds, old_cores, x0, z0, fp, ring, metas):
    """4 x 4 core positions (local) with the most common-room cells over all storeys, and the landing."""
    inner = fp & ~ring
    nx, nz = fp.shape
    cores = []
    for ox, oz in old_cores:
        best = None
        for cx in range(ox - x0 - 6, ox - x0 + 7):
            for cz in range(oz - z0 - 6, oz - z0 + 7):
                if cx < 0 or cz < 0 or cx + 4 > nx or cz + 4 > nz or not inner[cx:cx + 4, cz:cz + 4].all():
                    continue
                if any(cx < c[0] + 5 and c[0] < cx + 5 and cz < c[1] + 5 and c[1] < cz + 5 for c in cores):
                    continue
                sc = 0.0
                for W, meta in zip(worlds, metas):
                    blk = W[cx:cx + 4, cz:cz + 4]
                    for r in blk.ravel():
                        r = int(r)
                        if r > 0:
                            sc += 2 if meta["flat"].get(r, -9) == -1 else -8
                        elif r == 0:
                            sc += 1
                        elif r == -3:
                            sc -= 60
                sc -= 0.2 * ((cx + x0 - ox) ** 2 + (cz + z0 - oz) ** 2)
                if best is not None and sc <= best[0] and "--cores" not in sys.argv:
                    continue
                # the core must not cut the common area (stair hall, corridor) in two
                cut = 0
                st = [[0, 1, 0], [1, 1, 1], [0, 1, 0]]
                for W, meta in zip(worlds, metas):
                    com = np.isin(W, [r for r, f in meta["flat"].items() if f == -1])
                    before = ndimage.label(com, structure=st)[1]
                    com[cx:cx + 4, cz:cz + 4] = False
                    lb, after = ndimage.label(com, structure=st)
                    extra = after - before
                    if extra > 0:
                        cnt = np.bincount(lb.ravel())
                        cnt[0] = 0
                        main = np.argmax(cnt)
                        for comp in range(1, after + 1):
                            if comp == main:
                                continue
                            m = lb == comp
                            # a piece cut off from the main hall: only harmless if small and no flat door
                            near = ndimage.binary_dilation(m, structure=st)
                            if (W[near] == -3).any():      # the piece leads somewhere: no
                                cut += 100
                            else:
                                cut += 0.5 * cnt[comp]
                if "--cores" in sys.argv:
                    print("core cand", cx + x0, cz + z0, round(sc, 1), cut)
                if cut >= 100:
                    continue
                sc -= cut
                if best is not None and sc <= best[0]:
                    continue
                best = (sc, cx, cz)
        if best:
            cores.append((best[1], best[2]))
    return cores


RING12 = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1)]


def landing(core, worlds, metas, fp):
    cx, cz = core
    nx, nz = fp.shape
    best = None
    for i, (a, b) in enumerate(RING12):
        x, z = cx + a, cz + b
        for dx, dz in NB4:
            ox, oz = x + dx, z + dz
            if 0 <= ox - cx < 4 and 0 <= oz - cz < 4:
                continue
            if not (0 <= ox < nx and 0 <= oz < nz):
                continue
            sc = 0
            for W, meta in zip(worlds, metas):
                r = int(W[ox, oz])
                if r > 0 and meta["flat"].get(r, -9) == -1:
                    sc += 3
                elif r == 0:
                    beyond = (ox + dx, oz + dz)
                    if 0 <= beyond[0] < nx and 0 <= beyond[1] < nz and W[beyond] > 0 and meta["flat"].get(int(W[beyond]), -9) == -1:
                        sc += 1
            if (a, b) in ((0, 0), (3, 0), (3, 3), (0, 3)):
                sc -= 0.5            # corner cells: the landing should face the hall squarely
            if best is None or sc > best[0]:
                best = (sc, i, (ox, oz))
    return best[1], best[2]


def finish_storey(W, meta, cores, lands, fp, ring):
    """Core cells, the landing front, the common area joined up, one reachable entrance per flat."""
    nx, nz = fp.shape
    flat = meta["flat"]
    for cx, cz in cores:
        W[cx:cx + 4, cz:cz + 4] = -4
    doors = meta["doors"]
    for d in list(doors):
        if W[d] != -3:
            del doors[d]
    for (lx, lz) in (lands or []):
        if W[lx, lz] == 0:
            for dx, dz in NB4:
                b = (lx + dx, lz + dz)
                if 0 <= b[0] < nx and 0 <= b[1] < nz and W[b] > 0 and flat.get(int(W[b]), -9) == -1:
                    W[lx, lz] = W[b]
                    break
    # rooms may have lost cells to the core: keep their biggest piece
    for r in set(int(v) for v in W[W > 0].ravel()):
        m = W == r
        lb, k = ndimage.label(m, structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
        if k > 1:
            cnt = np.bincount(lb.ravel())
            cnt[0] = 0
            W[(lb != np.argmax(cnt)) & m] = 0
    for d in list(doors):
        a, b, _ = doors[d]
        nb = set(int(W[d[0] + dx, d[1] + dz]) for dx, dz in NB4 if 0 <= d[0] + dx < nx and 0 <= d[1] + dz < nz)
        if a not in nb or b not in nb:
            W[d] = 0
            del doors[d]

    def straight_walls(ra_set, rb_set):
        out = []
        for x, z in zip(*np.nonzero(W == 0)):
            if ring[x, z]:
                continue
            for dx, dz in ((1, 0), (0, 1)):
                p, q = (x + dx, z + dz), (x - dx, z - dz)
                if not (0 <= p[0] < nx and 0 <= q[0] < nx and 0 <= p[1] < nz and 0 <= q[1] < nz):
                    continue
                a, b = int(W[p]), int(W[q])
                if a in ra_set and b in rb_set:
                    out.append(((x, z), a, b))
                elif b in ra_set and a in rb_set:
                    out.append(((x, z), b, a))
        return out

    com_ids = [r for r, f in flat.items() if f == -1]
    if lands is None:
        # before the cores are placed: the biggest piece of common floor is the stair hall
        lb, k = ndimage.label(np.isin(W, com_ids), structure=[[0, 1, 0], [1, 1, 1], [0, 1, 0]])
        if k:
            cnt = np.bincount(lb.ravel())
            cnt[0] = 0
            seeds0 = [tuple(int(v) for v in c) for c in np.argwhere(lb == np.argmax(cnt))]
        else:
            seeds0 = []
    else:
        seeds0 = list(lands)

    def reached_common():
        seen = set()
        q = deque()
        for l in seeds0:
            if W[l] > 0 and flat.get(int(W[l]), -9) == -1:
                seen.add(l)
                q.append(l)
        while q:
            x, z = q.popleft()
            for dx, dz in NB4:
                c = (x + dx, z + dz)
                if not (0 <= c[0] < nx and 0 <= c[1] < nz) or c in seen:
                    continue
                r = int(W[c])
                if r > 0 and flat.get(r, -9) == -1:
                    seen.add(c)
                    q.append(c)
                elif r == -3 and c in doors:
                    a, b, _ = doors[c]
                    if flat.get(a, -9) == -1 and flat.get(b, -9) == -1:
                        seen.add(c)
                        q.append(c)
        return set(int(W[c]) for c in seen if W[c] > 0)

    def link(src, dst, prefer=(), own=None):
        """Doorway from a src room to a dst room through at most 4 wall cells (a doorway in a thick wall;
        walls inside the flat's own fill do not count): the cell next to dst is the door, the others become
        floor of the src room."""
        path = passage(W, src, dst, ring, prefer, meta["F"].get("WF"), own)
        if not path:
            return None
        cells, a, b = path
        for c in cells[:-1]:
            W[c] = a
        W[cells[-1]] = -3
        doors[cells[-1]] = (a, b, None)
        return cells[-1]

    # join common rooms the landing does not reach (common-common doorways only)
    for _ in range(20):
        rc = reached_common()
        rest = set(r for r, f in flat.items() if f == -1 and (W == r).any()) - rc
        if not rest or not link(rest, rc):
            break
    rc = reached_common()
    meta["reached_common"] = sorted(rc)
    # entrances
    lost = []
    rt = meta["rtype"]
    for fi, f in enumerate(meta["flats"]):
        rooms = set(r for r in f["rooms"] if (W == r).any())
        ent = [d for d, (a, b, _) in doors.items() if (a in rooms and b in rc) or (b in rooms and a in rc)]
        bad = [d for d, (a, b, _) in doors.items() if ((a in rooms) != (b in rooms)) and d not in ent]
        for d in bad:                             # doorways to a common room the landing does not reach
            W[d] = 0
            del doors[d]
        for d in ent[1:]:
            W[d] = 0
            del doors[d]
        if not ent:
            pref = sorted(rooms, key=lambda r: (rt.get(r) != "e", rt.get(r, "o") in "bswv"))
            d = link(rooms, rc, pref, own=fi)
            ent = [d] if d else []
        f["world_entrance"] = [int(ent[0][0]), int(ent[0][1])] if ent else None
        if not ent:
            lost.append(fi)
            continue
        # every room of the flat reachable through the flat's own doorways
        e = ent[0]
        a, b, _ = doors[e]
        start = a if a in rooms else b

        def grow(got):
            q = deque(got)
            while q:
                r = q.popleft()
                for d, (p, s, _) in doors.items():
                    for x, y in ((p, s), (s, p)):
                        if x == r and y in rooms and y not in got:
                            got.add(y)
                            q.append(y)
            return got
        got = grow({start})
        for _ in range(12):
            miss = rooms - got
            if not miss or not link(miss, got, own=fi):
                break
            got = grow(got | set(r for r in miss if any(
                (p in got and s == r) or (s in got and p == r) for p, s, _ in doors.values())))
        for r in rooms - got:                    # a room that cannot be joined to its flat
            flat[r] = -9
            f["rooms"] = [x for x in f["rooms"] if x != r]
    meta["lost"] = lost
    if lands is not None:
        thin_walls(W, ring)
    return W


def thin_walls(W, ring):
    """Wall masses (left where the plan has shafts, fixtures or slivers) go to the one room they border:
    a wall cell whose neighbours (8) hold floor of a single room and no doorway becomes that room's floor.
    Walls between two rooms, round doorways and the stair core stay."""
    nx, nz = W.shape
    for _ in range(30):
        add = []
        for x, z in zip(*np.nonzero(W == 0)):
            if ring[x, z]:
                continue
            rs, bad = set(), False
            n4 = 0
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if dx == dz == 0:
                        continue
                    a, b = x + dx, z + dz
                    if not (0 <= a < nx and 0 <= b < nz):
                        continue
                    v = int(W[a, b])
                    if v > 0:
                        rs.add(v)
                        if dx == 0 or dz == 0:
                            n4 += 1
                    elif v in (-3, -4):
                        bad = True
            if len(rs) == 1 and n4 and not bad:
                add.append((x, z, rs.pop()))
        if not add:
            break
        for x, z, r in add:
            rs = set(int(W[x + dx, z + dz]) for dx in (-1, 0, 1) for dz in (-1, 0, 1)
                     if 0 <= x + dx < nx and 0 <= z + dz < nz and W[x + dx, z + dz] > 0)
            if rs == {r}:
                W[x, z] = r


def passage(W, src, dst, ring, prefer=(), WF=None, own=None):
    """Shortest run of wall cells (<= 4) from a src room to a dst room whose cells touch no other room."""
    nx, nz = W.shape
    allow = set(src) | set(dst)
    order = {r: i for i, r in enumerate(prefer)}

    def clean(c):
        for dx, dz in NB4:
            q = (c[0] + dx, c[1] + dz)
            if 0 <= q[0] < nx and 0 <= q[1] < nz and W[q] > 0 and int(W[q]) not in allow:
                return False
            if 0 <= q[0] < nx and 0 <= q[1] < nz and W[q] == -3:
                return False
        return True

    starts = []
    for x, z in zip(*np.nonzero(W == 0)):
        if ring[x, z]:
            continue
        for dx, dz in NB4:
            q = (x + dx, z + dz)
            if 0 <= q[0] < nx and 0 <= q[1] < nz and int(W[q]) in src and clean((x, z)):
                starts.append((order.get(int(W[q]), len(order)), (int(x), int(z)), int(W[q])))
                break
    starts.sort()
    prev = {}
    q = deque()
    for _, c, r in starts:
        if c not in prev:
            prev[c] = (None, r, 1)
            q.append(c)
    while q:
        c = q.popleft()
        _, a, n = prev[c]
        if WF is not None and own is not None and WF[c] == own:
            n -= 1                       # a wall inside the flat's own fill: a minor partition
        for dx, dz in NB4:
            t = (c[0] + dx, c[1] + dz)
            if 0 <= t[0] < nx and 0 <= t[1] < nz and int(W[t]) in dst and int(W[t]) not in src:
                cells = [c]
                p = prev[c][0]
                while p is not None:
                    cells.append(p)
                    p = prev[p][0]
                cells.reverse()
                return cells, a, int(W[t])
        if n >= 4:
            continue
        for dx, dz in NB4:
            t = (c[0] + dx, c[1] + dz)
            if 0 <= t[0] < nx and 0 <= t[1] < nz and t not in prev and W[t] == 0 and not ring[t] and clean(t):
                prev[t] = (c, a, max(n, 0) + 1 if n > -8 else 4)
                q.append(t)
    return None


# ------------------------------------------------------------------ output
PALETTE = [(230, 159, 0), (86, 180, 233), (0, 158, 115), (240, 228, 66), (0, 114, 178), (213, 94, 0),
           (204, 121, 167), (153, 199, 104), (180, 140, 220), (255, 170, 140), (120, 200, 200), (220, 200, 120)]


def overlay_frame(F, key, page):
    g, lab = F["g"], F["lab"]
    S = 14
    NI, NJ = g.shape
    img = Image.new("RGB", (NI * S, NJ * S), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    for i in range(NI):
        for j in range(NJ):
            r = int(lab[i, j])
            if g[i, j] == 1:
                col = (40, 40, 48)
            elif g[i, j] == 2:
                col = (220, 30, 30)
            elif not F["inside"][i, j]:
                col = (255, 255, 255)
            elif r in F["common"]:
                col = (200, 200, 200)
            elif r in F["owner"]:
                col = PALETTE[F["owner"][r] % len(PALETTE)]
            else:
                col = (250, 240, 240)
            dr.rectangle([i * S, j * S, i * S + S - 1, j * S + S - 1], fill=col)
    for r, t in F["rtype"].items():
        pts = np.argwhere(lab == r)
        if len(pts):
            c = pts[len(pts) // 2]
            dr.text((c[0] * S + 2, c[1] * S + 1), t, fill=(0, 0, 0))
    for f in F["flats"]:
        dr.text((f["x"] * S, f["z"] * S - 10), f["ids"][0], fill=(120, 0, 0))
    img.save(SRC / f"v_{key}_p{page}.png")


def encode_rows(W, fp):
    ch = {-1: " ", -2: "R", 0: "#", -3: "D", -4: "C"}
    nx, nz = W.shape
    return ["".join(ch.get(int(W[x, z]), ".") if fp[x, z] else " " for x in range(nx)) for z in range(nz)]


def build_key(key):
    B = config.BUILDINGS[key]
    old = json.loads((SRC / f"old_{key}.json").read_text(encoding="utf-8"))
    poly, props = RG.footprint(B["rid"], RAW)
    x0, z0, fp = RG.raster_cells(poly)
    doc = fitz.open(RAW / "jatka_interiors" / B["pdf"])
    SRC.mkdir(exist_ok=True)
    ref = None
    frames = []
    for P in B["pages"]:
        Tc = fit_page(B, P, poly, x0, z0, fp, ref, key)
        if B.get("same_fit") and frames:
            Tc = frames[0]              # the pages are drawn at the same place: the best fit for all
        if ref is None:
            ref = dict(s=Tc["s"], th=Tc["th"])
        frames.append(Tc)
    # building frame: the plan's own wall axes (from the reference page), snapped to the world axes if close
    page0 = doc[B["pages"][0]["page"] - 1]
    T0 = frames[0]
    items = page_items(B, B["pages"][0], page0)
    T = dict(s=T0["s"], th=T0["th"], wc=T0["wc"], pc=T0["pc"])
    h = np.zeros(360)
    for it in items:
        if it[0] != "poly" or not it[2]:
            continue
        a = np.asarray(it[1], float)
        wx, wz = RG.plan_to_world(T, (a[:, 0] - B["pages"][0]["clip"][0]) * T0["ppt"], (a[:, 1] - B["pages"][0]["clip"][1]) * T0["ppt"])
        for k in range(len(wx)):
            dx, dz = wx[(k + 1) % len(wx)] - wx[k], wz[(k + 1) % len(wx)] - wz[k]
            L = math.hypot(dx, dz)
            if L > 0.4:
                h[int(round(math.degrees(math.atan2(dz, dx)) % 90 * 4)) % 360] += L
    h = ndimage.uniform_filter1d(h, 3, mode="wrap")
    phi_deg = float(np.argmax(h)) / 4
    if phi_deg > 45:
        phi_deg -= 90
    if abs(phi_deg) < B.get("axis_tol", 2.0):
        fr = Frame(0.0, (0.0, 0.0))
    else:
        c = poly.mean(axis=0)
        fr = Frame(math.radians(phi_deg), (round(float(c[0])), round(float(c[1]))))
    pu, pv = fr.w2f(poly[:, 0], poly[:, 1])
    poly_f = np.c_[pu, pv]
    old_cores = [tuple(c) for c in (B.get("core_xy") or old["cores"])]
    floors, worlds, metas = [], [], []
    for P, Tc in zip(B["pages"], frames):
        page = doc[P["page"] - 1]
        F = plan_floor(B, P, page, Tc, fr, poly_f, key)
        core_f = []
        for ox, oz in old_cores:
            u, v = fr.w2f(ox + 2, oz + 2)
            core_f.append((int(math.floor(u)) - F["I0"] - 2, int(math.floor(v)) - F["J0"] - 2))
        rooms_and_flats(F, core_f)
        overlay_frame(F, key, P["page"])
        W, ring, wdoors = to_world(F, fr, x0, z0, fp)
        flat = {r: F["owner"].get(r, -1 if r in F["common"] else -9) for r in range(1, F["n"] + 1)}
        meta = dict(flat=flat, doors=wdoors, rtype=F["rtype"], flats=F["flats"], P=P, F=F)
        floors.append(P)
        worlds.append(W)
        metas.append(meta)
    pad = np.pad(fp, 1)
    ring = fp & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])
    for W, meta in zip(worlds, metas):
        finish_storey(W, meta, [], None, fp, ring)
    cores = place_cores(worlds, old_cores, x0, z0, fp, ring, metas)
    lands, land_idx = [], []
    for c in cores:
        i, front = landing(c, worlds, metas, fp)
        land_idx.append(i)
        lands.append(front)
    out = dict(key=key, rid=B["rid"], name=B["name"], address=B["address"], x0=x0, z0=z0, nx=int(fp.shape[0]),
               nz=int(fp.shape[1]), storeys=int(props.get("i_kerrlkm") or B["storeys"]), version=2,
               frame=dict(phi_deg=round(math.degrees(fr.phi), 2), pivot=[fr.px, fr.pz]),
               cores=[[int(c[0] + x0), int(c[1] + z0)] for c in cores], landing=land_idx, floors=[], fits=[])
    tot = 0
    for P, Tc, W, meta in zip(floors, frames, worlds, metas):
        F = meta["F"]
        W = finish_storey(W, meta, cores, lands, fp, ring)
        flat = meta["flat"]
        rooms = {}
        for r in sorted(set(int(v) for v in W[W > 0].ravel())):
            rooms[str(r)] = [meta["rtype"].get(r, "x" if flat.get(r, -9) == -9 else "c"), int(flat.get(r, -9)),
                             int((W == r).sum())]
        flats_out = []
        for fi, f in enumerate(meta["flats"]):
            if fi in meta["lost"]:
                continue
            fr_rooms = [r for r in f["rooms"] if str(r) in rooms]
            if not fr_rooms or not f.get("world_entrance"):
                continue
            flats_out.append(dict(i=fi, ids=f["ids"], type=f["type"], rooms=fr_rooms, entrance=f["world_entrance"],
                                  kitchen_in_living=bool(f.get("kitchen_in_living"))))
        doors_out = [[int(d[0]), int(d[1]), int(a), int(b)] for d, (a, b, _) in sorted(meta["doors"].items())]
        rid_rows = [[int(max(W[x, z], 0)) for x in range(W.shape[0])] for z in range(W.shape[1])]
        fl = dict(page=P["page"], storeys=P["storeys"], rows=encode_rows(W, fp), rid=rid_rows, rooms=rooms,
                  flats=flats_out, doors=doors_out, labels_found=len(meta["flats"]),
                  lost=[meta["flats"][i]["ids"][0] for i in meta["lost"]],
                  segments=F["nseg"], lines=F["nlines"], shift=[round(x, 2) for x in F["delta"]])
        out["floors"].append(fl)
        if "--dump" in sys.argv and P is floors[0]:
            for z in range(W.shape[1]):
                row = ""
                for x in range(W.shape[0]):
                    v = int(W[x, z])
                    if v > 0:
                        f = flat.get(v, -9)
                        row += "." if f == -1 else "?" if f < 0 else chr(97 + f % 26)
                    else:
                        row += {-1: " ", -2: "R", 0: "#", -3: "D", -4: "C"}[v]
                print(row)
        out["fits"].append(dict(page=P["page"], m_per_pt=Tc["s"] * Tc["ppt"], theta_deg=math.degrees(Tc["th"]),
                                iou=Tc["iou"]))
        tot += len(flats_out) * len(P["storeys"])
        print(f"{key} p{P['page']} {P['storeys']}: segs {F['nseg']} lines {F['nlines']} rooms {len(rooms)} "
              f"labels {len(meta['flats'])} flats {len(flats_out)} lost {fl['lost']} doors {len(doors_out)}")
    print(f"{key}: frame {out['frame']} cores {out['cores']} landing {land_idx}  flats x storeys {tot}")
    (FEAT / "plans" / f"{key}.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return out


if __name__ == "__main__":
    keys = [a for a in sys.argv[1:] if not a.startswith("-")] or list(config.BUILDINGS)
    for k in keys:
        build_key(k)
