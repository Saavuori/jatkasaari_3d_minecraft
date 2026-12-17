"""Dev tool: trace brochure floor plans into the room grids of features/jatka_interiors/plans/<key>.json.

Run with the PyMuPDF venv (never imported by the feature):
    <helsinki-mc venv>/python -I features/jatka_interiors/tools/trace.py [key ...] [--root <worktree>]

For every building in config.BUILDINGS and every plan page:
  1. walls = the page's dark filled paths (pdfplan.wall_mask), optionally plus strokes of given widths;
  2. the mask is fitted onto the building-register footprint (register.fit: rotation, scale, shift, IoU);
  3. the mask is resampled to a 0.1 m world raster, thinned to centre lines, and every world cell a centre
     line crosses becomes a wall cell; centre lines in the plan's outer-wall band are the facade (the
     register ring keeps the generic facade), gaps in that band are the windows of the ring cell;
  4. non-wall cells are grouped into rooms (1-cell doorways split rooms), rooms take their names from the
     plan's words (OH, KT, MH, KPH, S, PRH, ...), apartments their ids (A12, B46, ...).
Writes plans/<key>.json (derived data, committed) and sources/<key>_<page>.png overlays (not committed).
"""
import json
import math
import re
import sys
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

FEAT = HERE.parent
ROOT = FEAT.parent.parent
RAW = ROOT / "data" / "raw"
RES = 0.1          # m per pixel of the world raster


# ------------------------------------------------------------------ thinning (Zhang-Suen)
def thin(img):
    img = img.astype(np.uint8).copy()
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(img, 1)
            P2, P3, P4 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:]
            P5, P6, P7 = p[2:, 2:], p[2:, 1:-1], p[2:, :-2]
            P8, P9 = p[1:-1, :-2], p[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(int) for n in nb)
            seq = nb + [P2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(int) for i in range(8))
            if step == 0:
                c = (P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0)
            else:
                c = (P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0)
            rm = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if rm.any():
                img[rm] = 0
                changed = True
        if not changed:
            return img.astype(bool)


ROOM_WORDS = [  # (regex on a word, room code); first match wins
    (r"^(PRH|HISSI|PORRASH\.?|PORRASHUONE|PORRASKÄYTÄVÄ|K[ÄA]YT[ÄA]V[ÄA]|K[ÄA]YT\.?|TK|AULA|TUULIK\.?|ETEISAULA)$", "c"),
    (r"^(OH|OH/RT|OH/KT|RT|OLOH\.?|TUPA|ALK|ALK\.?|ALKOVI|RT/OH)$", "o"),
    (r"^(KT|KEITTIÖ|KK|KT/OH|JK/PA|JK/PAK|JK/PK|APK|\(APK\)|\(AP\)|\(JK/PA\)|ASK\.?|JK)$", "k"),
    (r"^(MH|MH\d|AH|AH\d|H|MAKUUH\.?)$", "m"),
    (r"^(KPH|KH|PH|PESUH\.?|KPH/KHH|KHH|PY|PPK/KU|\(PP/|PPK)$", "b"),
    (r"^(S|LH|SAUNA|TALOSAUNA|LÖYLYH\.?|LÖYLYHUONE)$", "s"),
    (r"^(WC|WC/KHH)$", "w"),
    (r"^(ET|ETEINEN|ETEIN\.?)$", "e"),
    (r"^(VH|VAR|VAR\.?|IRT\.?|IRT\.?VAR\.?|IRTAIMISTOVARASTO|TALON\.?VAR|TALOVAR\.?|TALOVARASTO|SIIV\.?|VARASTO)$", "v"),
    (r"^(PESULA|PESUTUPA|KUIV\.?|KUIVAUS|KUIVAUSH\.?|KUIVATUSH\.?|KUIVAUSHUONE)$", "l"),
    (r"^(KERHOH\.?|KERHOTILA|KERHO|YHTEISTILA|ASUKASTILA|SAUNAOSASTO|OLESKELU)$", "y"),
    (r"^(IV|IV-KONEH\.?|IV-KONEHUONE|SPK|LJH|SÄHKÖ|KONEH\.?|TEKN\.?|JAKOK\.?|MPK|VSS|VSS\.?|HISSI|H\.KONEH\.?)$", "t"),
    (r"^(LIIKETILA|LIIKET\.?|LT|TOIMISTO|TOIMITILA|RAVINTOLA|MYYMÄLÄ)$", "r"),
    (r"^(LVV|UVV|PYÖRÄ|PYÖRÄVAR\.?|POLKUPYÖRÄVARASTO|ULKOILUVÄLINEVARASTO|LASTENVAUNUVARASTO|VÄLINEVAR\.?)$", "p"),
    (r"^(AUTOHALLI|PYSÄKÖINTI)$", "g"),
    (r"^(PARVEKE|LASITETTU|VIHERH\.?|VIHERHUONE|TERASSI)$", "q"),
]
APT_RE = re.compile(r"^([A-F])\s?(\d{1,3})[,/]?$")
TYPE_RE = re.compile(r"^\d[hH]\s?\+")


def room_code(word):
    w = word.strip().upper().rstrip(",")
    for rx, code in ROOM_WORDS:
        if re.match(rx, w):
            return code
    return None


# ------------------------------------------------------------------ one page
def trace_page(B, P, poly, fp_x0, fp_z0, fp, ref=None):
    doc = fitz.open(RAW / "jatka_interiors" / B["pdf"])
    page = doc[P["page"] - 1]
    clip = P["clip"]
    ppt = P.get("ppt", B.get("ppt", 4.0))
    mfit = None
    if B.get("walls", "render") == "render":
        mask = pdfplan.render_walls(page, clip, ppt, dark=B.get("dark_px", 110), open_px=B.get("open_px", 1))
        if B.get("open_px", 1) != 0:            # the fit always uses every dark line
            mfit = pdfplan.render_walls(page, clip, ppt, dark=B.get("dark_px", 110), open_px=0)
    else:
        mask, _col = pdfplan.wall_mask(page, clip, ppt, dark=B.get("dark", 0.4))
    if B.get("strokes"):
        smask = stroke_mask(page, clip, ppt, B["strokes"])
        mask = mask | smask
    if P.get("erase"):
        for (a, b, c, d) in P["erase"]:          # pt boxes to blank (legend, neighbour, north arrow)
            mask[int((b - clip[1]) * ppt):int((d - clip[1]) * ppt), int((a - clip[0]) * ppt):int((c - clip[0]) * ppt)] = 0
    if mfit is None:
        mfit = mask
    if P.get("erase"):
        for (a, b, c, d) in P["erase"]:
            mfit[int((b - clip[1]) * ppt):int((d - clip[1]) * ppt), int((a - clip[0]) * ppt):int((c - clip[0]) * ppt)] = 0
    silmask = None
    if B.get("sil_fills"):
        fm, _ = pdfplan.wall_mask(page, clip, ppt, fills=lambda c: 1 if pdfplan.lum(c) < B.get("sil_lum", 0.97) else 0)
        silmask = fm | mfit
        if P.get("erase"):
            for (a, b, c, d) in P["erase"]:
                silmask[int((b - clip[1]) * ppt):int((d - clip[1]) * ppt), int((a - clip[0]) * ppt):int((c - clip[0]) * ppt)] = 0
    pt_m = B.get("pt_per_m")                     # known drawing scale -> px per m
    guess = 1.0 / (pt_m * ppt) if pt_m else None
    if ref is not None and P.get("reuse_angle", True):
        angs = [ref["th"] + math.radians(d) for d in (-1, -0.5, 0, 0.5, 1)]
        T = RG.fit(mfit, poly, px_m_guess=ref["s"], angles=angs, fixed=True, silmask=silmask, close_m=B.get("close_m", 1.5))
    elif guess is not None:
        T = RG.fit(mfit, poly, px_m_guess=guess, fixed=True, silmask=silmask, close_m=B.get("close_m", 1.5))
    else:
        T = RG.fit(mfit, poly, silmask=silmask, close_m=B.get("close_m", 1.5))
    sil = T.pop("sil")
    words = []
    for w in pdfplan.words(page):
        if clip[0] <= w["x"] <= clip[2] and clip[1] <= w["y"] <= clip[3]:
            wx, wz = RG.plan_to_world(T, (w["x"] - clip[0]) * ppt, (w["y"] - clip[1]) * ppt)
            words.append(dict(t=w["t"], x=float(wx), z=float(wz)))
    return mask, sil, T, words, page, ppt


def stroke_mask(page, clip, ppt, widths):
    x0, y0, x1, y1 = clip
    W, H = int((x1 - x0) * ppt) + 1, int((y1 - y0) * ppt) + 1
    m = Image.new("L", (W, H), 0)
    dr = ImageDraw.Draw(m)
    for p in page.get_drawings():
        if p["type"] not in ("s", "fs") or not p.get("color"):
            continue
        w = round(p.get("width") or 0, 2)
        if not any(abs(w - t) < 0.015 for t in widths) or pdfplan.lum(p["color"]) > 0.4:
            continue
        lw = max(1, int(round(w * ppt)))
        for it in p["items"]:
            if it[0] == "l":
                dr.line([((it[1].x - x0) * ppt, (it[1].y - y0) * ppt), ((it[2].x - x0) * ppt, (it[2].y - y0) * ppt)],
                        fill=255, width=lw)
            elif it[0] == "re":
                r = it[1]
                dr.rectangle([((r.x0 - x0) * ppt, (r.y0 - y0) * ppt), ((r.x1 - x0) * ppt, (r.y1 - y0) * ppt)],
                             outline=255, width=lw)
    return np.asarray(m) > 127


def grid_from_page(mask, sil, T, words, fp_x0, fp_z0, fp):
    nxc, nzc = fp.shape
    # world raster at RES covering the footprint grid
    n = int(round(1 / RES))
    xs = fp_x0 + (np.arange(nxc * n) + 0.5) * RES
    zs = fp_z0 + (np.arange(nzc * n) + 0.5) * RES
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    pc, pr = RG.world_to_plan(T, X, Z)
    ci, ri = np.round(pc).astype(int), np.round(pr).astype(int)
    ok = (ci >= 0) & (ri >= 0) & (ci < mask.shape[1]) & (ri < mask.shape[0])
    r = max(1, int(round(0.05 / T["s"])))          # thin walls must survive the 0.1 m sampling
    mask = ndimage.binary_dilation(mask.astype(bool), np.ones((2 * r + 1, 2 * r + 1), bool))
    Wm = np.zeros(X.shape, bool)
    Sm = np.zeros(X.shape, bool)
    Wm[ok] = mask[ri[ok], ci[ok]]
    Sm[ok] = sil[ri[ok], ci[ok]]
    # outer-wall band of the plan (0.9 m inside its silhouette edge)
    band = Sm & ~ndimage.binary_erosion(Sm, iterations=int(0.9 / RES))
    sk = thin(ndimage.binary_closing(Wm, iterations=1))
    sk_in = sk & ~band
    cnt = sk_in.reshape(nxc, n, nzc, n).sum(axis=(1, 3))
    cov = Wm.reshape(nxc, n, nzc, n).mean(axis=(1, 3))
    silc = Sm.reshape(nxc, n, nzc, n).mean(axis=(1, 3))
    wall = (cnt >= 4) & fp
    # ring of the register footprint
    pad = np.pad(fp, 1)
    ring = fp & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])
    # windows: plan band coverage near each ring cell
    bandc = band.reshape(nxc, n, nzc, n).sum(axis=(1, 3))
    wb = (Wm & band).reshape(nxc, n, nzc, n).sum(axis=(1, 3))
    k = np.ones((3, 3))
    bsum = ndimage.convolve(bandc.astype(float), k, mode="constant")
    wsum = ndimage.convolve(wb.astype(float), k, mode="constant")
    with np.errstate(invalid="ignore", divide="ignore"):
        bcov = np.where(bsum > 0, wsum / np.maximum(bsum, 1), 1.0)
    # local band coverage through the cell's own column (thin sampling): direct cell band coverage
    with np.errstate(invalid="ignore", divide="ignore"):
        ccov = np.where(bandc > 5, wb / np.maximum(bandc, 1), bcov)
    window = ring & (ccov < 0.22) & (silc > 0.2)
    # diagonal leaks: two wall cells touching only at a corner get a connecting cell
    wall = close_diagonals(wall & ~ring, cov) | (wall & ring)
    inside = fp & ~ring
    outside_plan = inside & (silc < 0.05) & ~ndimage.binary_dilation(silc > 0.3, iterations=1)
    return dict(wall=wall & inside, ring=ring, window=window, inside=inside, cov=cov, silc=silc,
                outside_plan=outside_plan, Wm=Wm, Sm=Sm, n=n, cnt=cnt)


def segment(g, words, x0, z0):
    """Rooms on the fine world raster (walls dilated by 0.5 m close the door gaps), then per cell.

    Returns lab (cell room labels, 0 = none), wall (cells), doors [(x, z)], connections, codes, apts."""
    n = g["n"]
    nxc, nzc = g["inside"].shape
    inner = np.kron(g["inside"] & ~g["outside_plan"], np.ones((n, n), bool))
    Wm = g["Wm"]
    free = inner & g["Sm"] & ~Wm
    seeds = free & ~ndimage.binary_dilation(Wm | ~inner, iterations=6)
    sl, ns = ndimage.label(seeds)
    sizes = ndimage.sum(np.ones_like(sl), sl, index=np.arange(1, ns + 1))
    for i, sz in enumerate(sizes, start=1):
        if sz < 40:
            sl[sl == i] = 0
    # every free pixel takes the nearest seed
    _, (ix, iz) = ndimage.distance_transform_edt(sl == 0, return_indices=True)
    R = np.where(free, sl[ix, iz], 0)
    # contacts between rooms through free pixels (door gaps and open plans)
    contacts = {}
    for dx, dz in ((1, 0), (0, 1)):
        a = R[:R.shape[0] - dx, :R.shape[1] - dz]
        b = R[dx:, dz:]
        m = (a > 0) & (b > 0) & (a != b)
        for x, z in zip(*np.nonzero(m)):
            k = (min(a[x, z], b[x, z]), max(a[x, z], b[x, z]))
            contacts.setdefault(k, []).append((x, z))
    conns = []
    for (i, j), pts in contacts.items():
        pts = np.array(pts)
        cm = np.zeros(R.shape, bool)
        cm[pts[:, 0], pts[:, 1]] = True
        cl, nc = ndimage.label(ndimage.binary_dilation(cm, iterations=2))
        for c in range(1, nc + 1):
            sel = cl[pts[:, 0], pts[:, 1]] == c
            if sel.sum() < 3:
                continue
            P = pts[sel]
            ext = float(np.hypot(*(P.max(0) - P.min(0)))) * RES
            conns.append(dict(i=int(i), j=int(j), x=float(P[:, 0].mean()) / n, z=float(P[:, 1].mean()) / n,
                              len=ext, pts=P // n))
    # cells
    wall = g["wall"].copy()            # cells a wall centre line crosses (4+ px of 10 x 10)
    lab = np.zeros((nxc, nzc), int)
    Rc = R.reshape(nxc, n, nzc, n).transpose(0, 2, 1, 3).reshape(nxc, nzc, n * n)
    for x, z in zip(*np.nonzero(g["inside"] & ~g["outside_plan"])):
        if wall[x, z]:
            continue
        v = Rc[x, z]
        v = v[v > 0]
        if len(v) < 20:
            wall[x, z] = True
            continue
        lab[x, z] = np.bincount(v).argmax()
    # separate rooms that touch in the grid but not in the plan (or only through a door elsewhere)
    open_pairs = {}
    for c in conns:
        if c["len"] >= 1.6:
            open_pairs.setdefault((c["i"], c["j"]), []).append(c)
    cov = g["cov"]
    for _ in range(4):
        changed = False
        for dx, dz in ((1, 0), (0, 1)):
            for x, z in zip(*np.nonzero(lab[:nxc - dx, :nzc - dz] > 0)):
                a, b = lab[x, z], lab[x + dx, z + dz]
                if b == 0 or a == b:
                    continue
                k = (min(a, b), max(a, b))
                ok = any(np.min(np.abs(c["pts"][:, 0] - x) + np.abs(c["pts"][:, 1] - z)) <= 2
                         for c in open_pairs.get(k, []))
                if ok:
                    continue
                # wall on the cell with more wall ink (ties: the smaller room keeps its cell)
                t = (x, z) if cov[x, z] >= cov[x + dx, z + dz] else (x + dx, z + dz)
                wall[t] = True
                lab[t] = 0
                changed = True
        if not changed:
            break
    # doors: a door cell at each narrow contact, linked to both rooms
    doors = []
    for c in conns:
        if c["len"] >= 1.6:
            continue
        cx, cz = int(c["x"]), int(c["z"])
        if not (0 <= cx < nxc and 0 <= cz < nzc) or not g["inside"][cx, cz]:
            continue
        cell = best_door_cell(lab, wall, g["inside"], cx, cz, c["i"], c["j"])
        if cell is None:
            continue
        x, z = cell
        wall[x, z] = False
        lab[x, z] = 0
        doors.append((x, z, c["i"], c["j"]))
    # words
    codes, apts = {}, {}
    for w in words:
        fx, fz = int((w["x"] - x0) / RES), int((w["z"] - z0) / RES)
        if not (0 <= fx < R.shape[0] and 0 <= fz < R.shape[1]):
            continue
        L = R[fx, fz]
        if L == 0:
            win = R[max(fx - 8, 0):fx + 9, max(fz - 8, 0):fz + 9]
            v = win[win > 0]
            if not len(v):
                continue
            L = np.bincount(v).argmax()
        c = room_code(w["t"])
        if c:
            codes.setdefault(int(L), []).append(c)
        m = APT_RE.match(w["t"].strip())
        if m:
            apts.setdefault(int(L), []).append(w["t"].strip().rstrip(",/"))
    return lab, wall, doors, conns, codes, apts


def best_door_cell(lab, wall, inside, cx, cz, i, j):
    """The cell near (cx, cz) whose 4-neighbours include a cell of room i and one of room j (opposite
    sides preferred); else the nearest wall cell between them."""
    best = None
    for r in range(0, 3):
        for x in range(cx - r, cx + r + 1):
            for z in range(cz - r, cz + r + 1):
                if not (0 <= x < lab.shape[0] and 0 <= z < lab.shape[1]) or not inside[x, z]:
                    continue
                nb = [(x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)]
                L = [lab[p] if 0 <= p[0] < lab.shape[0] and 0 <= p[1] < lab.shape[1] else 0 for p in nb]
                opp = (L[0] == i and L[1] == j) or (L[0] == j and L[1] == i) or \
                      (L[2] == i and L[3] == j) or (L[2] == j and L[3] == i)
                if opp and lab[x, z] == 0:
                    sc = (abs(x - cx) + abs(z - cz))
                    if best is None or sc < best[0]:
                        best = (sc, x, z)
        if best:
            return best[1], best[2]
    return None


def close_diagonals(w, cov):
    w = w.copy()
    for _ in range(2):
        p = np.pad(w, 1)
        for dx, dz in ((1, 1), (1, -1)):
            nb = p[1 + dx:p.shape[0] - 1 + dx, 1 + dz:p.shape[1] - 1 + dz]
            a = p[1 + dx:p.shape[0] - 1 + dx, 1:-1]      # (x+dx, z)
            b = p[1:-1, 1 + dz:p.shape[1] - 1 + dz]      # (x, z+dz)
            need = w & nb & ~a & ~b
            for x, z in zip(*np.nonzero(need)):
                c1 = (x + dx, z)
                c2 = (x, z + dz)
                ok1 = 0 <= c1[0] < w.shape[0]
                ok2 = 0 <= c2[1] < w.shape[1]
                if ok1 and (not ok2 or cov[c1] >= cov[c2]):
                    w[c1] = True
                elif ok2:
                    w[c2] = True
    return w


def doorway_cells(free, wall):
    """1-cell gaps in a wall line: walls on two opposite sides, free on the other two, and the free
    neighbours are not themselves pinched the same way (that would be a 1-wide corridor)."""
    pw = np.pad(wall, 1, constant_values=True)
    pf = np.pad(free, 1)
    wx = pw[2:, 1:-1] & pw[:-2, 1:-1]
    wz = pw[1:-1, 2:] & pw[1:-1, :-2]
    fx = pf[2:, 1:-1] & pf[:-2, 1:-1]
    fz = pf[1:-1, 2:] & pf[1:-1, :-2]
    cand_x = free & wx & fz          # wall runs along x, passage along z
    cand_z = free & wz & fx
    pcx = np.pad(cand_x, 1)
    pcz = np.pad(cand_z, 1)
    # a corridor: the next cell along the passage is pinched in the same way
    cand_x &= ~(pcx[1:-1, 2:] | pcx[1:-1, :-2])
    cand_z &= ~(pcz[2:, 1:-1] | pcz[:-2, 1:-1])
    return cand_x | cand_z


def rooms_of(free, doors):
    lab, n = ndimage.label(free & ~doors)
    return lab, n


def assign_labels(lab, n, words, x0, z0):
    """Room code per component from the words inside it (nearest cell if the word sits on a wall)."""
    codes = {}
    apts = {}
    nx, nz = lab.shape
    for w in words:
        cx, cz = int(math.floor(w["x"])) - x0, int(math.floor(w["z"])) - z0
        best = None
        for r in range(0, 3):
            for dx in range(-r, r + 1):
                for dz in range(-r, r + 1):
                    X, Z = cx + dx, cz + dz
                    if 0 <= X < nx and 0 <= Z < nz and lab[X, Z] > 0:
                        best = lab[X, Z]
                        break
                if best:
                    break
            if best:
                break
        if not best:
            continue
        c = room_code(w["t"])
        if c:
            codes.setdefault(int(best), []).append(c)
        m = APT_RE.match(w["t"].strip())
        if m:
            apts.setdefault(int(best), []).append(w["t"].strip().rstrip(",/"))
    return codes, apts


def trace_building(key):
    B = config.BUILDINGS[key]
    poly, props = RG.footprint(B["rid"], RAW)
    x0, z0, fp = RG.raster_cells(poly)
    out = dict(key=key, rid=B["rid"], name=B["name"], address=B["address"], x0=x0, z0=z0,
               nx=int(fp.shape[0]), nz=int(fp.shape[1]), storeys=int(props.get("i_kerrlkm") or B["storeys"]),
               floors=[], fits=[])
    ref = None
    src = FEAT / "sources"
    src.mkdir(exist_ok=True)
    for P in B["pages"]:
        mask, sil, T, words, page, ppt = trace_page(B, P, poly, x0, z0, fp, ref if P.get("ref", True) else None)
        if ref is None:
            ref = T
            if B.get("cores_pt"):                # stair cores given as points of the reference page
                B["cores"] = [[float(v) for v in RG.plan_to_world(T, (px - P["clip"][0]) * ppt, (py - P["clip"][1]) * ppt)]
                              for px, py in B["cores_pt"]]
        g = grid_from_page(mask, sil, T, words, x0, z0, fp)
        lab, wall, doors, conns, codes, apts = segment(g, words, x0, z0)
        g["wall"] = wall
        dmask = np.zeros(fp.shape, bool)
        for d in doors:
            dmask[d[0], d[1]] = True
        n = len(np.unique(lab)) - 1
        rows, rrows = encode(g, dmask, lab, codes, fp)
        marks, apts_out = word_marks(words)
        fl = dict(page=P["page"], storeys=P["storeys"], rows=rows, marks=marks, apts=apts_out,
                  iou=round(T["iou"], 3))
        out["floors"].append(fl)
        out["fits"].append(dict(page=P["page"], s_m_per_px=T["s"], m_per_pt=T["s"] * ppt,
                                theta_deg=math.degrees(T["th"]), iou=T["iou"]))
        overlay(B, P, key, page, ppt, T, g, dmask, lab, codes, fp, x0, z0, src)
        print(f"{key} p{P['page']} storeys {P['storeys']}: iou {T['iou']:.3f} scale 1:{1000 * T["s"] * ppt / 0.3528:.0f}"
              f" theta {math.degrees(T['th']):.1f} rooms {n} labelled {len(codes)} apts {len(apts)}")
    out["cores"] = find_cores(B, out, fp)
    print(f"{key}: cores {out['cores']}")
    (FEAT / "plans").mkdir(exist_ok=True)
    json.dump(out, open(FEAT / "plans" / f"{key}.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)


CODE_PRI = "csbwkmoe" + "lyrtpgvq"


def word_marks(words):
    """Room-type marks [x, z, code] and apartment labels [x, z, id, type] (world cells) from the words."""
    marks, ids, types = [], [], []
    for w in words:
        t = w["t"].strip()
        x, z = int(math.floor(w["x"])), int(math.floor(w["z"]))
        c = room_code(t)
        if c:
            marks.append([x, z, c, t.upper()[:12]])
        m = APT_RE.match(t)
        if m:
            ids.append((w["x"], w["z"], m.group(1) + m.group(2)))
        if TYPE_RE.match(t):
            types.append((w["x"], w["z"], t.lower()))
    apts = []
    for x, z, i in ids:
        best = min(types, key=lambda q: (q[0] - x) ** 2 + (q[1] - z) ** 2, default=None)
        ty = best[2] if best and (best[0] - x) ** 2 + (best[1] - z) ** 2 < 25 else ""
        apts.append([int(math.floor(x)), int(math.floor(z)), i, ty])
    return marks, apts


def find_cores(B, out, fp):
    """Stair cores: a 4 x 4 block (2 x 2 lift in the middle, stair around it) at each lift (HISSI) or stair
    hall (PRH) label of the reference floor, moved until it lies inside the footprint, off the facade ring.
    Config "cores" (world x, z of the lift centre) overrides."""
    pad = np.pad(fp, 1)
    ring = fp & ~(pad[2:, 1:-1] & pad[:-2, 1:-1] & pad[1:-1, 2:] & pad[1:-1, :-2])
    inner = fp & ~ring
    x0, z0 = out["x0"], out["z0"]
    rows = out["floors"][0]["rows"]
    if B.get("cores"):
        pts = [(x, z) for x, z in B["cores"]]
    else:
        fl = out["floors"][0]
        lifts = [(m[0] + 0.5, m[1] + 0.5) for m in fl["marks"] if m[3] == "HISSI"]
        halls = [(m[0] + 0.5, m[1] + 0.5) for m in fl["marks"] if m[2] == "c" and m[3] != "HISSI"]
        pts = []
        for p in lifts + halls:
            if all((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 > 36 for q in pts):
                pts.append(p)
    cores = []
    for px, pz in pts:
        best = None
        for dx in range(-4, 5):
            for dz in range(-4, 5):
                cx, cz = int(math.floor(px)) - 2 - x0 + dx, int(math.floor(pz)) - 2 - z0 + dz
                if cx < 0 or cz < 0 or cx + 4 > fp.shape[0] or cz + 4 > fp.shape[1]:
                    continue
                if not inner[cx:cx + 4, cz:cz + 4].all():
                    continue
                if any(rows[cz + j][cx + i] == "x" for i in range(4) for j in range(4)):
                    continue
                d = dx * dx + dz * dz
                if best is None or d < best[0]:
                    best = (d, cx + x0, cz + z0)
        if best:
            cores.append([best[1], best[2]])
    return cores


def encode(g, doors, lab, codes, fp):
    nx, nz = fp.shape
    rows, rrows = [], []
    for z in range(nz):
        r, rr = [], []
        for x in range(nx):
            if not fp[x, z]:
                r.append(" "); rr.append(" ")
                continue
            if g["ring"][x, z]:
                r.append("W" if g["window"][x, z] else "R"); rr.append(" ")
                continue
            if g["wall"][x, z]:
                r.append("#"); rr.append(" ")
                continue
            if g["outside_plan"][x, z]:
                r.append("x"); rr.append(" ")
                continue
            r.append("D" if doors[x, z] else ".")
            L = lab[x, z]
            if doors[x, z]:
                rr.append("d")
                continue
            cs = codes.get(int(L), []) if L else []
            if cs:
                c = sorted(cs, key=lambda c: CODE_PRI.index(c))[0]
                if "k" in cs and "o" in cs:
                    c = "o"
            else:
                c = "?"
            rr.append(c)
        rows.append("".join(r)); rrows.append("".join(rr))
    return rows, rrows


def overlay(B, P, key, page, ppt, T, g, doors, lab, codes, fp, x0, z0, src):
    """Plan render with the traced cells on top (sources/, not committed)."""
    img = Image.fromarray(pdfplan.render(page, P["clip"], ppt)).convert("RGB")
    dr = ImageDraw.Draw(img, "RGBA")
    nx, nz = fp.shape
    col = {"#": (255, 0, 0, 110), "W": (0, 120, 255, 140), "R": (0, 0, 0, 60), "D": (0, 200, 0, 150)}
    for x in range(nx):
        for z in range(nz):
            if not fp[x, z]:
                continue
            k = "W" if g["window"][x, z] else "R" if g["ring"][x, z] else "#" if g["wall"][x, z] else \
                "D" if doors[x, z] else None
            if k is None:
                continue
            cs = [(x0 + x + a, z0 + z + b) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]
            pts = [tuple(float(v) for v in RG.world_to_plan(T, cx, cz)) for cx, cz in cs]
            dr.polygon(pts, fill=col[k])
    img.save(src / f"{key}_p{P['page']}.png")


if __name__ == "__main__":
    keys = [a for a in sys.argv[1:] if not a.startswith("-")] or list(config.BUILDINGS)
    for k in keys:
        trace_building(k)
