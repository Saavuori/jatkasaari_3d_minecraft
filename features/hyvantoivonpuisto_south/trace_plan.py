"""Trace the Hyväntoivonpuisto park plan (VIO 5806/1, south part) into plan.json.

Run once, by hand, with a Python that has PyMuPDF (the build itself only reads plan.json):

    C:/projects/Minecraft/helsinki-mc/.venv/Scripts/python.exe -I features/hyvantoivonpuisto_south/trace_plan.py

The PDF (data/raw/future/hyvantoivonpuisto_south/puistosuunnitelma.pdf, not in git) is one A4 page, a plan drawn at
1:500 and printed reduced: 1.4112 pt per metre, north up. It has no text layer: the drawing was flattened, every
line is a chain of 0.24 pt steps and the tree crowns, sand and labels are thousands of small image fragments. So
it is read as a raster:

1. Georeference: the three ETRS-GK25 grid crosses on the page (found as 7 pt grey crosses, labelled by hand from
   the drawing's coordinate texts) give page pt -> EPSG:3879 -> world blocks (similarity fit, residuals stored).
2. Render the map at 10 px per metre twice: once with every image removed from the content stream (the vector
   surfaces only: lawns, beds, paths, walls), once whole (adds the tree crowns and the brown safety surface "TH").
3. Every pixel is matched to the nearest legend colour; every 1 m world cell gets the surface class that most
   of its pixels show (ink: text, contours, symbol lines is ignored; textures: natural-stone paving, stone dust,
   black setts are told apart by the share of their pattern colour).
4. Tree crowns: pixels the image layer adds in crown colours. Their distance transform peaks are the trees
   (radius = crown radius), deciduous or conifer by the crown colour.

Output: features/hyvantoivonpuisto_south/plan.json, world coordinates (x = E - 25494400, z = 6672500 - N).
Debug images go to data/work/hyvantoivonpuisto_south/ (not in git).
"""
import json
import math
import re
import sys
from pathlib import Path

import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PDF = ROOT / "data" / "raw" / "future" / "hyvantoivonpuisto_south" / "puistosuunnitelma.pdf"
OUT = HERE / "plan.json"
DBG = ROOT / "data" / "work" / "hyvantoivonpuisto_south"

# grid crosses (page pt, centre of the 7 pt cross) and their labels on the drawing (X = N, Y = E)
CROSSES = [((106.80, 220.56), (25495050, 6671400)),
           ((318.478, 361.68), (25495200, 6671300)),
           ((177.36, 643.92), (25495100, 6671100))]
PX = 10                                    # raster pixels per metre
BOX = (560, 990, 860, 1460)                # world box traced (x0, z0, x1, z1)

# legend colours (sRGB of the vector fills) -> pixel class
PAL = {
    "white": (255, 255, 255), "white2": (240, 240, 240), "bldg": (221, 221, 221),
    "lawn": (208, 228, 174), "shrub": (168, 216, 166), "perennial": (148, 191, 164),
    "grass": (182, 218, 140), "grass_ink": (114, 136, 98),
    "cream": (242, 239, 207), "blue": (62, 139, 182), "mint": (165, 216, 226),
    "lh": (192, 192, 160), "th": (224, 208, 160),
    "ink_green": (0, 145, 61), "stone_line": (169, 169, 168), "speck": (113, 111, 110),
    "dark": (80, 77, 75), "setts": (111, 94, 89), "black": (0, 0, 0),
    "orange": (238, 154, 69), "teal": (16, 144, 128), "art": (115, 196, 241),
    "seat": (151, 154, 156), "ink_grey": (60, 60, 60),
}
NAMES = list(PAL)
IDX = {n: i for i, n in enumerate(NAMES)}

# cell classes (one char each in plan.json "grid")
CLASSES = {
    ".": "nothing (outside the park, buildings, streets)",
    "L": "lawn (Nurmikko A2)", "S": "shrub bed (Pensas)", "P": "perennials / ground cover",
    "H": "ornamental grass (Koristeheinä)", "M": "meadow with bulbs (Niittynurmi)",
    "V": "transplanted heath (Siirretty varvikkokasvillisuus)",
    "C": "brown chip-sealed path (Sirotepinta)", "K": "grey stone dust (Kivituhka)",
    "N": "mixed natural-stone paving (Luonnonkiveys)", "X": "black setts (Noppakivi)",
    "B": "blue cycle route", "W": "black concrete retaining wall",
    "T": "brown safety surface (Turvakate)", "D": "play sand (Leikkihiekka)",
    "U": "blue safety surface", "E": "wetland / stormwater planting (Kosteikko)",
    "A": "art work (Taideteos)", "Q": "concrete seating platform",
}


def fit_transform():
    """Similarity (scale, rotation, shift) from page pt to EPSG:3879, least squares over the grid crosses."""
    P = np.array([c[0] for c in CROSSES])
    Q = np.array([c[1] for c in CROSSES], float)
    Q[:, 1] *= -1                                      # N grows up the page: work in (E, -N)
    pm, qm = P.mean(0), Q.mean(0)
    Pc, Qc = P - pm, Q - qm
    a = (Pc * Qc).sum() / (Pc ** 2).sum()
    b = (Pc[:, 0] * Qc[:, 1] - Pc[:, 1] * Qc[:, 0]).sum() / (Pc ** 2).sum()
    R = np.array([[a, -b], [b, a]])
    fit = Pc @ R.T + qm
    res = np.hypot(*(fit - Q).T)
    info = dict(points=len(P), m_per_pt=float(math.hypot(a, b)), pt_per_m=float(1 / math.hypot(a, b)),
                rotation_deg=float(math.degrees(math.atan2(b, a))),
                residuals_m=[round(float(r), 3) for r in res],
                residual_rms_m=round(float(np.sqrt((res ** 2).mean())), 3))
    return R, pm, qm, info


def main():
    R, pm, qm, tinfo = fit_transform()
    print("transform:", tinfo)
    Rinv = np.linalg.inv(R)

    def world_to_pt(x, z):
        q = np.array([x + 25494400, -(6672500 - z)], float)
        return (q - qm) @ Rinv.T + pm

    x0, z0, x1, z1 = BOX
    p0, p1 = world_to_pt(x0, z0), world_to_pt(x1, z1)
    zoom = PX / tinfo["pt_per_m"]          # device px per pt
    clip = fitz.Rect(p0[0], p0[1], p1[0], p1[1])

    def render(no_images):
        doc = fitz.open(PDF)
        page = doc[0]
        if no_images:
            xr = page.get_contents()[0]
            doc.update_stream(xr, re.sub(rb"/I[0-9]+\s+Do", b"", doc.xref_stream(xr)))
        pm_ = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip, alpha=False)
        a = np.frombuffer(pm_.samples, np.uint8).reshape(pm_.height, pm_.width, pm_.n)[:, :, :3].copy()
        return a, pm_.x, pm_.y

    vec, ox, oy = render(True)
    full, ox2, oy2 = render(False)
    assert (ox, oy) == (ox2, oy2) and vec.shape == full.shape
    # world position of each pixel centre (rotation is ~0: separable)
    hgt, wid = vec.shape[:2]
    cols = (np.arange(wid) + ox + 0.5) / zoom
    rows = (np.arange(hgt) + oy + 0.5) / zoom
    wx = np.array([_pt_to_world(R, pm, qm, c, rows[hgt // 2])[0] for c in cols])
    wz = np.array([_pt_to_world(R, pm, qm, cols[wid // 2], r)[1] for r in rows])
    cx = np.floor(wx).astype(int) - x0
    cz = np.floor(wz).astype(int) - z0
    W, D = x1 - x0, z1 - z0

    # ---------------------------------------------------------------- pixel classes
    pal = np.array([PAL[n] for n in NAMES], float)

    def classify(img):
        flat = img.reshape(-1, 3).astype(float)
        out = np.empty(len(flat), np.int16)
        for i in range(0, len(flat), 300_000):
            d = ((flat[i:i + 300_000, None, :] - pal[None]) ** 2).sum(2)
            out[i:i + 300_000] = d.argmin(1)
        return out.reshape(img.shape[:2])

    pv = classify(vec)
    # the image layer: TH (brown safety surface) where the vector layer is white; tree crowns anywhere
    diff = np.abs(full.astype(int) - vec.astype(int)).sum(2) > 45
    f = full.astype(int)
    lum = f.mean(2)
    flat_img = np.sqrt(np.maximum(ndimage.uniform_filter(lum ** 2, 7) - ndimage.uniform_filter(lum, 7) ** 2, 0)) < 7
    under = np.isin(pv, [IDX["white"], IDX["white2"], IDX["bldg"], IDX["cream"]])
    diff_soft = np.abs(f - vec.astype(int)).sum(2) > 30         # TH is a semi-transparent sand texture
    th = diff_soft & under & (np.abs(f - (213, 201, 162)).sum(2) < 45)
    play = diff & flat_img & under & (np.abs(f - (187, 221, 187)).sum(2) < 40)
    pv[th] = IDX["th"]
    pv[play] = IDX["lawn"]                     # the sunken play lawn / snow storage (Lumenkasaus, Pelailu)
    r_, g_, b_ = f[..., 0], f[..., 1], f[..., 2]
    crown = diff & (g_ > r_ + 8) & (g_ > b_ - 5) & ~th & ~play
    Image.fromarray((crown * 255).astype(np.uint8)).save(DBG / "crown_mask.png")

    # ---------------------------------------------------------------- per-cell shares
    ncls = len(NAMES)
    cell = (np.clip(cz, 0, D - 1)[:, None] * W + np.clip(cx, 0, W - 1)[None, :])
    valid = ((cz >= 0) & (cz < D))[:, None] & ((cx >= 0) & (cx < W))[None, :]
    counts = np.zeros((W * D, ncls))
    np.add.at(counts, (cell[valid], pv[valid]), 1)
    tot = counts.sum(1, keepdims=True).clip(1)
    share = (counts / tot).reshape(D, W, ncls)
    # textures need a wider look: 3 x 3 m window
    share3 = ndimage.uniform_filter(share, size=(3, 3, 1), mode="nearest")
    s = lambda n: share[..., IDX[n]]                   # noqa: E731
    s3 = lambda n: share3[..., IDX[n]]                 # noqa: E731

    grid = np.full((D, W), ".", "<U1")
    flat_cls = {"lawn": "L", "shrub": "S", "perennial": "P", "grass": "H", "cream": "C", "blue": "B",
                "mint": "U", "lh": "D", "th": "T", "teal": "E", "art": "A", "orange": "."}
    keys = list(flat_cls)
    fs = np.stack([s(k) for k in keys], -1)
    best = fs.argmax(-1)
    bestv = fs.max(-1)
    for i, k in enumerate(keys):
        grid[(best == i) & (bestv >= 0.30)] = flat_cls[k]
    whiteish = s("white") + s("white2")
    # textures on a white ground: natural stone (grey outlines), stone dust (dark specks), black setts (hatch)
    tex = (grid == ".") & (whiteish + s("stone_line") + s("speck") + s("setts") + s("seat") + s("dark") > 0.6) \
        & (s("bldg") < 0.3)
    stone = s3("stone_line") + 0.5 * s3("seat")
    dust = s3("speck")
    setts = s3("setts")
    grid[tex & (stone >= dust) & (stone >= setts) & (stone > 0.12)] = "N"
    grid[tex & (dust > stone) & (dust >= setts) & (dust > 0.06)] = "K"
    grid[tex & (setts > stone) & (setts > dust) & (setts > 0.12)] = "X"
    lab, n = ndimage.label(grid == "X", structure=np.ones((3, 3)))
    if n:
        # conifer star centres make small dark blobs (inside the parcel only one, 31 m2, at the west playground's
        # conifer row): left unclassified, the build fills them from the neighbours. The one big dark hatched mass
        # inside the park is the black triangulated retaining wall at the Rööriporkkana landing (148 m2); the
        # black setts proper lie in Länsisatamankatu, outside the parcel.
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        grid[np.isin(lab, 1 + np.nonzero(sizes < 20)[0])] = "N"
        grid[np.isin(lab, 1 + np.nonzero((sizes >= 20) & (sizes < 100))[0])] = "."
        grid[np.isin(lab, 1 + np.nonzero((sizes >= 100) & (sizes < 400))[0])] = "W"
    # play sand (LH) is one big area per playground; small "sand" blobs are grey symbol fills (seating triangles,
    # seat stones) that sit near the LH colour: leave them to the neighbours
    lab, n = ndimage.label(grid == "D", structure=np.ones((3, 3)))
    if n:
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        grid[np.isin(lab, 1 + np.nonzero(sizes < 40)[0])] = "."
    # walls: dark masses (ink lines are thin: an opening of 0.7 m removes them)
    dark_px = np.isin(pv, [IDX["dark"], IDX["ink_grey"]])
    solid = ndimage.binary_opening(dark_px, structure=np.ones((7, 7)))
    dcount = np.zeros(W * D)
    np.add.at(dcount, cell[valid], solid[valid])
    wall = (dcount / tot[:, 0]).reshape(D, W) > 0.35
    lab, n = ndimage.label(wall, structure=np.ones((3, 3)))
    if n:                                   # conifer symbols (dense dark star lines) make small blobs: drop them
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        wall = np.isin(lab, 1 + np.nonzero(sizes >= 25)[0])
    grid[wall] = "W"
    # concrete seating platforms: grey filled masses
    seat_px = ndimage.binary_opening(pv == IDX["seat"], structure=np.ones((9, 9)))
    scount = np.zeros(W * D)
    np.add.at(scount, cell[valid], seat_px[valid])
    grid[(scount / tot[:, 0]).reshape(D, W) > 0.5] = "Q"
    # lawn with green ink: meadow (thin lines) or transplanted heath (dots)
    ink = s3("ink_green")
    lawnish = np.isin(grid, ["L"])
    grid[lawnish & (ink > 0.02)] = "M"
    grid[lawnish & (ink > 0.075)] = "V"
    # the big mint area is the sunken play lawn / snow storage (Lumenkasaus, Pelailu): lawn
    lab, n = ndimage.label(grid == "U")
    if n:
        sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
        for i, sz in enumerate(sizes, 1):
            if sz > 250:
                grid[lab == i] = "L"

    # ---------------------------------------------------------------- trees
    crown_s = ndimage.uniform_filter(crown.astype(float), 9) > 0.35      # mottled crowns -> solid discs
    crown_s = ndimage.binary_fill_holes(ndimage.binary_opening(crown_s, structure=np.ones((5, 5))))
    dt = ndimage.distance_transform_edt(crown_s) / PX
    mx = ndimage.maximum_filter(dt, size=int(2.6 * PX))
    peaks = (dt == mx) & (dt >= 1.2) & (dt <= 4.5)
    lab, n = ndimage.label(peaks)
    cent = ndimage.center_of_mass(peaks, lab, range(1, n + 1))
    trees = []
    for (py, px) in cent:
        py, px = int(round(py)), int(round(px))
        rad = float(dt[py, px])
        wx_, wz_ = float(wx[px]), float(wz[py])
        rr = max(4, int(rad * PX * 0.7))
        win = f[max(0, py - rr):py + rr, max(0, px - rr):px + rr][crown[max(0, py - rr):py + rr, max(0, px - rr):px + rr]]
        if not len(win):
            continue
        mr, mg, mb = win.mean(0)
        kind = "conifer" if (mb > mr + 10) else "leaf"
        if all(math.hypot(wx_ - t["x"], wz_ - t["z"]) > 2.2 for t in trees):
            trees.append(dict(x=round(wx_, 2), z=round(wz_, 2), r=round(rad, 2), kind=kind,
                              rgb=[int(mr), int(mg), int(mb)]))

    out = dict(source="data/raw/future/hyvantoivonpuisto_south/puistosuunnitelma.pdf",
               drawing="Hyväntoivonpuisto välillä Länsisatamankatu - Melkinlaituri, puistosuunnitelma VIO 5806/1, 1:500",
               transform=tinfo, px_per_m=PX, box=list(BOX), classes=CLASSES,
               grid=["".join(r) for r in grid.T.tolist()],     # grid[x - x0][z - z0]
               trees=trees)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    # debug pictures
    col = {".": (255, 255, 255), "L": (200, 230, 160), "S": (150, 210, 150), "P": (120, 170, 140),
           "H": (170, 200, 90), "M": (120, 200, 90), "V": (40, 140, 60), "C": (235, 220, 180),
           "K": (180, 180, 180), "N": (130, 130, 130), "X": (40, 40, 40), "B": (40, 120, 200),
           "W": (0, 0, 0), "T": (220, 190, 120), "D": (200, 200, 150), "U": (150, 220, 240),
           "E": (0, 140, 120), "A": (0, 100, 255), "Q": (255, 0, 255)}
    img = np.array([[col[c] for c in row] for row in grid], np.uint8)
    for t in trees:
        x, z = int(t["x"]) - x0, int(t["z"]) - z0
        if 0 <= x < W and 0 <= z < D:
            img[z, x] = (200, 0, 0) if t["kind"] == "leaf" else (0, 0, 200)
    Image.fromarray(img).resize((W * 3, D * 3), Image.NEAREST).save(DBG / "classes.png")
    # the plan in world position at 3 px per m (the page edge may cut the render: sample it by world position)
    ox_ = np.clip(np.searchsorted(wx, x0 + (np.arange(W * 3) + 0.5) / 3), 0, wid - 1)
    oz_ = np.clip(np.searchsorted(wz, z0 + (np.arange(D * 3) + 0.5) / 3), 0, hgt - 1)
    pw = full[oz_][:, ox_].copy()
    pw[(z0 + (np.arange(D * 3) + 0.5) / 3 < wz[0]) | (z0 + (np.arange(D * 3) + 0.5) / 3 > wz[-1])] = 255
    pw[:, (x0 + (np.arange(W * 3) + 0.5) / 3 < wx[0]) | (x0 + (np.arange(W * 3) + 0.5) / 3 > wx[-1])] = 255
    Image.fromarray(pw).save(DBG / "plan_world.png")
    from collections import Counter
    print(Counter("".join(out["grid"])).most_common(), "trees", len(trees),
          Counter(t["kind"] for t in trees))


def _pt_to_world(R, pm, qm, x, y):
    q = (np.array([x, y]) - pm) @ R.T + qm
    return q[0] - 25494400, 6672500 + q[1]


if __name__ == "__main__":
    sys.exit(main())
