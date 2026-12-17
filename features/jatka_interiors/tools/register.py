"""Dev tool: fit a floor-plan wall mask onto a building-register footprint (similarity transform).

Used by trace.py (PyMuPDF venv); needs numpy, scipy, PIL, shapely only.

World frame: world x (east), world z (south), metres = blocks. Plan frame: page pixels (col, row) of the
rendered mask. The fit maps plan pixel p to world w = s * R(theta) @ (p - pc) + wc.
"""
import json
import math

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

E0, N0 = 25494400, 6672500
REG = None


def footprint(rid, raw):
    """World (x, z) outer ring of register building rid (largest part)."""
    global REG
    if REG is None:
        REG = {f["properties"]["id"]: f for f in
               json.load(open(raw / "Rakennukset_alue_rekisteritiedot.json", encoding="utf-8"))["features"]}
    g = REG[rid]["geometry"]
    rings = [p[0] for p in g["coordinates"]] if g["type"] == "MultiPolygon" else [g["coordinates"][0]]
    r = max(rings, key=len)
    a = np.asarray(r, float)[:, :2]
    return np.c_[a[:, 0] - E0, N0 - a[:, 1]], REG[rid]["properties"]


def raster_cells(poly):
    """Same cells as build.rasterize on a grid at world origin: dict bbox + bool mask [x, z]."""
    x0, z0 = int(math.floor(poly[:, 0].min())) - 2, int(math.floor(poly[:, 1].min())) - 2
    x1, z1 = int(math.ceil(poly[:, 0].max())) + 2, int(math.ceil(poly[:, 1].max())) + 2
    img = Image.new("1", (x1 - x0, z1 - z0), 0)
    ImageDraw.Draw(img).polygon([(x - 0.5 - x0, z - 0.5 - z0) for x, z in poly], fill=1)
    return x0, z0, np.array(img, dtype=bool).T


def dominant_angle_poly(poly):
    h = np.zeros(90)
    for p, q in zip(poly[:-1], poly[1:]):
        d = q - p
        L = np.hypot(*d)
        if L < 0.5:
            continue
        a = math.degrees(math.atan2(d[1], d[0])) % 90
        h[int(a) % 90] += L
    h = ndimage.uniform_filter1d(h, 3, mode="wrap")
    return float(np.argmax(h)) + 0.5


def dominant_angle_mask(m):
    gx = ndimage.sobel(m.astype(float), 1)
    gy = ndimage.sobel(m.astype(float), 0)
    mag = np.hypot(gx, gy)
    sel = mag > 0.5
    a = (np.degrees(np.arctan2(gy[sel], gx[sel])) + 90) % 90      # edge direction mod 90
    h, _ = np.histogram(a, bins=90, range=(0, 90), weights=mag[sel])
    h = ndimage.uniform_filter1d(h, 3, mode="wrap")
    return float(np.argmax(h)) + 0.5


def silhouette(mask, px_m, close_m=1.2):
    r = max(1, int(round(close_m / px_m)))
    st = np.zeros((2 * r + 1, 2 * r + 1), bool)
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    st[yy * yy + xx * xx <= r * r] = True
    m = np.pad(mask.astype(bool), r + 2)
    c = ndimage.binary_closing(m, st)
    f = ndimage.binary_fill_holes(c)
    f = ndimage.binary_opening(f, st)
    return f[r + 2:-r - 2, r + 2:-r - 2]


def to_world_img(sil, s, th, res, shape, origin):
    """Resample plan silhouette into a world raster (res m/px, shape (nz, nx), origin world (x0, z0)),
    plan centre at the raster centre; returns float image."""
    pc = np.array(sil.shape[::-1], float) / 2              # (col, row) centre
    c, sn = math.cos(th), math.sin(th)
    # world raster pixel (i=row z, j=col x) -> world (x, z) -> plan p = R^-1 (w - wc) / s + pc
    nz, nx = shape
    wc = np.array([origin[0] + nx * res / 2, origin[1] + nz * res / 2])
    # p = M @ [j, i] + off ; w = origin + res * [j, i]
    Rinv = np.array([[c, sn], [-sn, c]])
    M = Rinv * res / s
    off = Rinv @ (np.array(origin) - wc) / s + pc
    # affine_transform works on (row, col): plan (row, col) = (p_y, p_x)
    A = np.array([[M[1, 1], M[1, 0]], [M[0, 1], M[0, 0]]])
    o = np.array([off[1], off[0]])
    return ndimage.affine_transform(sil.astype(float), A, offset=o, output_shape=shape, order=1)


def fit(mask, poly, px_m_guess=None, angles=None, scales=(0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06), res=0.25,
        fixed=None, close_m=1.5, silmask=None):
    src = mask if silmask is None else silmask
    """Fit plan mask to footprint polygon. Returns dict(s, th, t (world centre offset), iou, sil)."""
    x0, z0 = poly[:, 0].min() - 15, poly[:, 1].min() - 15
    x1, z1 = poly[:, 0].max() + 15, poly[:, 1].max() + 15
    nx, nz = int((x1 - x0) / res), int((z1 - z0) / res)
    img = Image.new("1", (nx, nz), 0)
    ImageDraw.Draw(img).polygon([((x - x0) / res, (z - z0) / res) for x, z in poly], fill=1)
    F = np.array(img, dtype=float)
    fp_area = F.sum() * res * res
    if px_m_guess is None:
        f0 = max(1, max(mask.shape) // 500)
        H0, W0 = (mask.shape[0] // f0) * f0, (mask.shape[1] // f0) * f0
        sm0 = src[:H0, :W0].reshape(H0 // f0, f0, W0 // f0, f0).max(axis=(1, 3))
        sil0 = silhouette(sm0, 1.0, 3)
        px_m_guess = math.sqrt(fp_area / max(sil0.sum(), 1)) / f0
    # work on a coarse copy (~0.2 m per pixel): block maximum of the wall mask
    f = max(1, int(round(0.2 / px_m_guess)))
    H, W = (mask.shape[0] // f) * f, (mask.shape[1] // f) * f
    small = src[:H, :W].reshape(H // f, f, W // f, f).max(axis=(1, 3))
    sil = silhouette(small, px_m_guess * f, close_m)
    px_m = math.sqrt(fp_area / max(sil.sum(), 1)) / f if fixed is None else px_m_guess
    if angles is None:
        base = math.radians(dominant_angle_poly(poly) - dominant_angle_mask(sil))
        angles = [base + k * math.pi / 2 + math.radians(d) for k in range(4) for d in (-2, -1, -0.5, 0, 0.5, 1, 2)]
    Ff = np.fft.rfft2(F)
    best = None
    for th in angles:
        for sc in (scales if fixed is None else (1.0,)):
            s = px_m * sc * f
            P = to_world_img(sil, s, th, res, F.shape, (x0, z0))
            if P.sum() < 1:
                continue
            corr = np.fft.irfft2(Ff * np.conj(np.fft.rfft2(P)), s=F.shape)
            k = np.unravel_index(np.argmax(corr), corr.shape)
            inter = corr[k]
            dz, dx = k
            if dz > F.shape[0] / 2:
                dz -= F.shape[0]
            if dx > F.shape[1] / 2:
                dx -= F.shape[1]
            iou = inter / (F.sum() + P.sum() - inter)
            if best is None or iou > best["iou"]:
                best = dict(s=s, th=th, dx=dx * res, dz=dz * res, iou=float(iou))
    # final mapping: plan pixel p -> world w
    nzF, nxF = F.shape
    wc = np.array([x0 + nxF * res / 2 + best["dx"], z0 + nzF * res / 2 + best["dz"]])
    pc = np.array(sil.shape[::-1], float) / 2 * f
    best["s"] /= f
    best.update(wc=wc.tolist(), pc=pc.tolist(), shape=list(mask.shape))
    best["sil"] = np.kron(sil, np.ones((f, f), bool))[:mask.shape[0], :mask.shape[1]]
    if best["sil"].shape != mask.shape:
        s2 = np.zeros(mask.shape, bool)
        s2[:best["sil"].shape[0], :best["sil"].shape[1]] = best["sil"]
        best["sil"] = s2
    return best


def plan_to_world(T, col, row):
    c, s = math.cos(T["th"]), math.sin(T["th"])
    p = np.stack([np.asarray(col, float) - T["pc"][0], np.asarray(row, float) - T["pc"][1]])
    R = np.array([[c, -s], [s, c]])
    w = (R @ p.reshape(2, -1)).reshape(p.shape) * T["s"]
    return w[0] + T["wc"][0], w[1] + T["wc"][1]


def world_to_plan(T, x, z):
    c, s = math.cos(T["th"]), math.sin(T["th"])
    w = np.stack([np.asarray(x, float) - T["wc"][0], np.asarray(z, float) - T["wc"][1]]) / T["s"]
    Rinv = np.array([[c, s], [-s, c]])
    p = (Rinv @ w.reshape(2, -1)).reshape(w.shape)
    return p[0] + T["pc"][0], p[1] + T["pc"][1]
