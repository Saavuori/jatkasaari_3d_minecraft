"""Comparison images for the underground feature (dev tool, not part of the build).

    .venv/Scripts/python features/underground/make_images.py

Writes into this folder:
  map_tunnels.png        the traced tunnels over the 2026 orthophoto (data/work/ortho_1m.png, half scale)
  metro_profile.png      the metro line from the box edge in the west to Hakaniemi: ground, sea level,
                         track bed and platforms (heights x 5)
  section_stations.png   block sections (synthetic world on the real ground, no buildings) through
                         Rautatientori (across and along), Kamppi (along, with the escalator shaft)
                         and the metro under Pitkäsilta (along, with the sea above)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
import config as C                       # noqa: E402
from blocks import block_rgb             # noqa: E402
import feature as U                      # noqa: E402
import test_underground as T             # noqa: E402

KIND_RGB = {"track": (255, 60, 40), "station": (255, 220, 0), "shaft": (0, 255, 120), "road": (60, 170, 255),
            "utility": (255, 120, 255), "walk": (0, 255, 255), "hall": (255, 160, 0), "parking": (180, 120, 255)}


def map_image():
    ortho = Image.open(C.WORK / "ortho_1m.png").convert("RGB")
    sc = 0.5
    img = ortho.resize((int(ortho.width * sc), int(ortho.height * sc)), Image.BILINEAR)
    img = Image.blend(img, Image.new("RGB", img.size, (0, 0, 0)), 0.35)
    dr = ImageDraw.Draw(img)

    def P(x, z):
        return ((x - C.BOX_X0) * sc, (z - C.BOX_Z0) * sc)

    for o in U.data():
        col = KIND_RGB[o["kind"]]
        if "line" in o:
            pts = [P(x, z) for x, z, _ in o["line"]]
            dr.line(pts, fill=col, width=max(2, int(o["r"] * 2 * sc)))
        for key in ("cavern", "poly"):
            for poly in o.get(key, []):
                dr.polygon([P(x, z) for x, z in poly], outline=col, fill=tuple(int(c * 0.6) for c in col))
        if o["kind"] == "shaft":
            x, z, _ = o["line"][0]
            cx, cz = P(x, z)
            dr.ellipse((cx - 5, cz - 5, cx + 5, cz + 5), outline=(255, 255, 255), width=2)
    y = 10
    for k, col in KIND_RGB.items():
        dr.rectangle((10, y, 30, y + 12), fill=col)
        dr.text((36, y), k, fill=(255, 255, 255))
        y += 18
    dr.text((10, y + 4), "white rings: entrances with stairs from the street", fill=(255, 255, 255))
    dr.text((10, y + 22), "box x 0..4599, z -1500..2299, half scale, north up", fill=(255, 255, 255))
    img.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(HERE / "map_tunnels.png", optimize=True)


def metro_profile():
    import make_data as M
    objs = {o["id"]: o for o in U.data()}
    chain = []
    for oid in ("metro_384381070", "metro_320761265", "metro_1302542786", "metro_35744552"):
        pts = [p for p in objs[oid]["line"] if 0 <= p[0] < 4600 and -1500 <= p[1] < 2300]
        if chain and np.hypot(pts[0][0] - chain[-1][0], pts[0][1] - chain[-1][1]) > 5:
            pts = pts[::-1]
        chain += pts
    xy = np.array([(p[0], p[1]) for p in chain])
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
    bed = np.array([p[2] for p in chain])
    gr = np.array([max(M.ground(x, z), 0) for x, z in xy])
    VX, VY = 0.25, 5 * 0.25 * 1.0       # px per metre horizontally, vertically (x 5)
    Wp, Hp = int(s[-1] * VX) + 80, 360
    img = Image.new("RGB", (Wp, Hp), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    y0 = 90                               # pixel row of N2000 0 m

    def Y(h):
        return y0 - h * VY * 4

    for h in range(-40, 21, 10):
        dr.line((40, Y(h), Wp - 20, Y(h)), fill=(225, 225, 225))
        dr.text((2, Y(h) - 6), f"{h:+d}", fill=(120, 120, 120))
    dr.line((40, Y(0), Wp - 20, Y(0)), fill=(80, 120, 220), width=1)
    X = 40 + s * VX
    dr.line(list(zip(X, Y(gr))), fill=(110, 80, 50), width=2)
    dr.line(list(zip(X, Y(bed - 62))), fill=(220, 40, 30), width=2)
    for o in objs.values():
        if o["kind"] != "station":
            continue
        cav = LineString(xy)
        c = np.mean(np.array(o["cavern"][0]), axis=0)
        sc = cav.project(Point(*c))
        L = o["length"]
        x0, x1 = 40 + (sc - L / 2) * VX, 40 + (sc + L / 2) * VX
        dr.rectangle((x0, Y(o["platform_y"] - 62 + 1) - 2, x1, Y(o["platform_y"] - 62)), fill=(255, 200, 0))
        dr.text((x0, Y(o["platform_y"] - 62) + 8), o["name"].replace(" metro station", ""), fill=(0, 0, 0))
        dr.text((x0, Y(o["platform_y"] - 62) + 20), f"platform {o['platform_h']:+.0f} m", fill=(0, 0, 0))
    for x, z, h, note in M.CONTROLS:
        p = cav.project(Point(x, z))
        if 0 < p < s[-1]:
            dr.ellipse((40 + p * VX - 3, Y(h) - 3, 40 + p * VX + 3, Y(h) + 3), outline=(0, 0, 0))
            dr.text((40 + p * VX + 5, Y(h) + 4), note.split(":")[0], fill=(0, 0, 0))
    dr.text((40, 4), "Metro line in the box, west (x 0) to east/north (Hakaniemi, z -1500): ground (brown), "
                     "sea level (blue), rail level (red), platforms (yellow). Heights N2000 m, x 5.", fill=(0, 0, 0))
    img.save(HERE / "metro_profile.png")


def block_section(ctx, axis, at, lo, hi, ylo, yhi, scale=4):
    """Section through the grid: axis 'x' = a plane of constant world x (horizontal = z), 'z' = constant z."""
    G = ctx["G"]
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.uint8)
    if axis == "x":
        s = G[at - C.GX0, lo - C.GZ0:hi - C.GZ0, ylo:yhi]
    else:
        s = G[lo - C.GX0:hi - C.GX0, at - C.GZ0, ylo:yhi]
    img = cols[s]
    img[s == 0] = (25, 25, 35)
    nm = T.names(ctx)
    img[nm[s] == "light"] = (25, 25, 35)
    img = img.transpose(1, 0, 2)[::-1]
    sky = np.zeros(s.shape, bool)
    yt = ctx["ytop"][at - C.GX0, lo - C.GZ0:hi - C.GZ0] if axis == "x" else ctx["ytop"][lo - C.GX0:hi - C.GX0, at - C.GZ0]
    for i, t in enumerate(yt):
        sky[i, max(t + 1 - ylo, 0):] = True
    img[(sky & (s == 0)).T[::-1]] = (200, 225, 255)
    return Image.fromarray(np.kron(img, np.ones((scale, scale, 1), np.uint8)))


def section_along(ctx, pts, ylo, yhi, scale=3):
    """Unrolled section along a polyline (world x, z): one column per metre."""
    G = ctx["G"]
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.uint8)
    nm = T.names(ctx)
    ls = LineString([(p[0], p[1]) for p in pts])
    out, yts = [], []
    for d in np.arange(0, ls.length, 1.0):
        q = ls.interpolate(d)
        gx, gz = int(np.floor(q.x)) - C.GX0, int(np.floor(q.y)) - C.GZ0
        out.append(G[gx, gz, ylo:yhi])
        yts.append(ctx["ytop"][gx, gz])
    s = np.array(out)
    img = cols[s]
    img[(s == 0) | (nm[s] == "light")] = (25, 25, 35)
    for i, t in enumerate(yts):
        img[i, max(t + 1 - ylo, 0):][s[i, max(t + 1 - ylo, 0):] == 0] = (200, 225, 255)
    img = img.transpose(1, 0, 2)[::-1]
    return Image.fromarray(np.kron(img, np.ones((scale, scale, 1), np.uint8)))


def sections():
    panels = []
    ctx = T.world(2120, -720, 300, 240)
    U.build(ctx)
    panels.append(("Rautatientori: across the station at x 2283 (z -600..-520; entrance A shaft on the left)",
                   block_section(ctx, "x", 2283, -610, -520, 30, 80)))
    panels.append(("Rautatientori: along the platform at z -557 (x 2180..2360)",
                   block_section(ctx, "z", -557, 2180, 2360, 30, 80)))
    objs = {o["id"]: o for o in U.data()}
    ctx = T.world(1660, -520, 320, 240)
    U.build(ctx)
    panels.append(("Kamppi: unrolled along the shaft from entrance B (street y 79) to the platform (y 47, N2000 -15)",
                   section_along(ctx, objs["entrance_14258325010"]["line"], 35, 90, scale=4)))
    ctx = T.world(2700, -1500, 220, 760)
    U.build(ctx)
    line = [p for p in objs["metro_35744552"]["line"] if -1500 <= p[1] <= -800]
    panels.append(("Metro unrolled along the eastern track from Helsingin yliopisto (left) under Pitkäsilta "
                   "(sea above, track at -28 m) to Hakaniemi (right, box edge)", section_along(ctx, line, 25, 80, scale=2)))
    Wt = max(p.width for _, p in panels) + 20
    Ht = sum(p.height + 30 for _, p in panels) + 10
    out = Image.new("RGB", (Wt, Ht), (255, 255, 255))
    dr = ImageDraw.Draw(out)
    y = 6
    for t, p in panels:
        dr.text((10, y), t, fill=(0, 0, 0))
        out.paste(p, (10, y + 18))
        y += p.height + 30
    out.save(HERE / "section_stations.png")


if __name__ == "__main__":
    map_image()
    metro_profile()
    sections()
    print("wrote map_tunnels.png, metro_profile.png, section_stations.png")
