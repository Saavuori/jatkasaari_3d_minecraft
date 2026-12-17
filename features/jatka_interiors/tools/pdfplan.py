"""Dev tool (PyMuPDF venv only, never imported by the feature): read a floor-plan page of a PDF as vectors.

wall_mask(page, clip, px_per_pt): the page's filled paths painted in order, dark fills = 1, light = 0,
strokes ignored; this keeps walls and pillars (drawn as dark fills) and drops furniture lines and text.
words(page): text words with their centre (pt).
"""
import fitz
import numpy as np
from PIL import Image, ImageDraw


def _bez(p0, p1, p2, p3, n=6):
    t = np.linspace(0, 1, n)[:, None]
    P = [np.array([p.x, p.y]) for p in (p0, p1, p2, p3)]
    return ((1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]).tolist()


def path_polys(path):
    """Sub-paths of a drawing as point lists (pt)."""
    polys, cur = [], []
    last = None
    for it in path["items"]:
        op = it[0]
        if op == "re":
            r = it[1]
            polys.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
            last = None
            continue
        if op == "qu":
            q = it[1]
            polys.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
            last = None
            continue
        p0 = it[1]
        if last is None or abs(p0.x - last.x) > 1e-3 or abs(p0.y - last.y) > 1e-3:
            if len(cur) >= 3:
                polys.append(cur)
            cur = [(p0.x, p0.y)]
        if op == "l":
            cur.append((it[2].x, it[2].y)); last = it[2]
        elif op == "c":
            cur += [tuple(p) for p in _bez(it[1], it[2], it[3], it[4])[1:]]; last = it[4]
    if len(cur) >= 3:
        polys.append(cur)
    return polys


def lum(c):
    return 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]


def wall_mask(page, clip, ppt, dark=0.4, fills=None):
    """clip = (x0, y0, x1, y1) pt. Returns uint8 array [row=y, col=x] (1 = wall) and the fill-colour image.
    fills: optional callback(colour) -> 0/1/None to override the dark test (None: ignore the path)."""
    x0, y0, x1, y1 = clip
    W, H = int((x1 - x0) * ppt) + 1, int((y1 - y0) * ppt) + 1
    m = Image.new("L", (W, H), 0)
    col = Image.new("RGB", (W, H), (255, 255, 255))
    dm, dc = ImageDraw.Draw(m), ImageDraw.Draw(col)
    for p in page.get_drawings():
        f = p.get("fill")
        if not f:
            continue
        r = p.get("rect")
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        v = fills(f) if fills else (1 if lum(f) < dark else 0)
        if v is None:
            continue
        rgb = tuple(int(255 * c) for c in f[:3])
        for poly in path_polys(p):
            pts = [((x - x0) * ppt, (y - y0) * ppt) for x, y in poly]
            dm.polygon(pts, fill=255 if v else 0)
            dc.polygon(pts, fill=rgb)
    return (np.asarray(m) > 127).astype(np.uint8), np.asarray(col)


def words(page):
    out = []
    for w in page.get_text("words"):
        out.append(dict(t=w[4], x=(w[0] + w[2]) / 2, y=(w[1] + w[3]) / 2, h=w[3] - w[1]))
    return out


def render(page, clip, ppt):
    x0, y0, x1, y1 = clip
    pix = page.get_pixmap(matrix=fitz.Matrix(ppt, ppt), clip=fitz.Rect(x0, y0, x1, y1))
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]


def render_walls(page, clip, ppt, dark=110, open_px=1, keep_fills=True):
    """Pixel walls: the page rendered without its text, dark pixels, opened by open_px (drops hairlines,
    door swings, furniture and hatch lines). Works on a copy of the document."""
    from scipy import ndimage
    doc = fitz.open()
    doc.insert_pdf(page.parent, from_page=page.number, to_page=page.number)
    p = doc[0]
    for w in p.get_text("words"):
        p.add_redact_annot(fitz.Rect(w[:4]))
    p.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE, graphics=fitz.PDF_REDACT_LINE_ART_NONE,
                       text=fitz.PDF_REDACT_TEXT_REMOVE)
    img = render(p, clip, ppt).astype(float)
    lumv = 0.3 * img[:, :, 0] + 0.59 * img[:, :, 1] + 0.11 * img[:, :, 2]
    sat = img.max(axis=2) - img.min(axis=2)
    m = (lumv < dark) & (sat < 70)          # black/grey walls, not blue plot lines or coloured symbols
    if open_px:
        st = np.ones((2 * open_px + 1, 2 * open_px + 1), bool)
        m = ndimage.binary_opening(m, st)
    x0, y0, x1, y1 = clip
    W, H = int((x1 - x0) * ppt) + 1, int((y1 - y0) * ppt) + 1
    out = np.zeros((H, W), np.uint8)
    h, w = min(H, m.shape[0]), min(W, m.shape[1])
    out[:h, :w] = m[:h, :w]
    return out
