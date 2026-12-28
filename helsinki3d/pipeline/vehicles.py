"""public/world/vehicles/*.glb: trams, buses, metro, trains and ships, modelled by code in simplified liveries.

    python pipeline/vehicles.py        (build_areas.py runs it too)

Models face east (+x), stand on z = 0 and are centred on their own length. Lamps and lit windows are in the emissive
part, which the viewer turns up at night. Ships have a nominal size; the viewer scales them to the size AIS reports.
"""
import numpy as np

import common as c
from gltf import Mesh, write_glb

plain = lambda col, r=.45, me=0., em=None: dict(  # noqa: E731
    pbrMetallicRoughness=dict(baseColorFactor=[*col, 1], roughnessFactor=r, metallicFactor=me),
    **(dict(emissiveFactor=em) if em else {}))
# sRGB values, turned into the linear ones glTF wants
lin = lambda *v: [round((x / 255) ** 2.2, 4) for x in v]  # noqa: E731
MATS = dict(
    green=plain(lin(0, 122, 74)), yellow=plain(lin(240, 200, 60)), blue=plain(lin(0, 110, 190)), orange=plain(lin(240, 100, 20)),
    purple=plain(lin(122, 66, 148)), white=plain(lin(236, 238, 238)), grey=plain(lin(120, 124, 128)), dark=plain(lin(38, 40, 44), .7),
    red=plain(lin(190, 36, 40)), navy=plain(lin(28, 48, 84)), deck=plain(lin(112, 128, 116), .9), steel=plain(lin(150, 90, 70), .8),
    glass=plain(lin(26, 32, 38), .08, 0., [.75, .62, .42]), head=plain([1, 1, .95], .2, 0., [1, .97, .88]),
    tail=plain([.6, .02, .02], .3, 0., [.9, .05, .04]))


def loft(m, stations, bands, caps=("dark", "dark")):
    """A body along x. stations: [(x, half width, z bottom, z top)]; bands: [(share of height, material)] from the floor
    up. The section is a rounded box: the sides lean in over the last quarter."""
    def ring(w, z0, z1):
        h = z1 - z0
        prof = [(0.94, 0.0)] + [(1.0 if s < .72 else 1.0 - ((s - .72) / .28) ** 2 * .22, s) for s, _ in bands]
        return [(w * k, z0 + h * s) for k, s in prof]
    rings = [(x, ring(w, a, b)) for x, w, a, b in stations]
    for (xa, ra), (xb, rb) in zip(rings, rings[1:]):
        for i, (_, mat) in enumerate(bands):
            (wa0, za0), (wa1, za1), (wb0, zb0), (wb1, zb1) = ra[i], ra[i + 1], rb[i], rb[i + 1]
            m.quad(mat, (xa, -wa0, za0), (xb, -wb0, zb0), (xb, -wb1, zb1), (xa, -wa1, za1), (0, 0, 1, 1))
            m.quad(mat, (xb, wb0, zb0), (xa, wa0, za0), (xa, wa1, za1), (xb, wb1, zb1), (0, 0, 1, 1))
        (wa, za), (wb, zb) = ra[-1], rb[-1]
        m.quad(bands[-1][1], (xa, -wa, za), (xb, -wb, zb), (xb, wb, zb), (xa, wa, za), (0, 0, 1, 1))
    for (x, r), s, mats in ((rings[0], -1, caps[0]), (rings[-1], 1, caps[1])):
        for i in range(len(r) - 1):
            (w0, z0), (w1, z1) = r[i], r[i + 1]
            q = [(x, -w0, z0), (x, w0, z0), (x, w1, z1), (x, -w1, z1)]
            mat = mats if isinstance(mats, str) else mats[i]
            m.quad(mat, *(q if s > 0 else q[::-1]), (0, 0, 1, 1))


def boxat(m, mat, x, y, z, lx, ly, lz):
    m.box(mat, (x, y, z), (1, 0), (0, 1), (lx / 2, ly / 2), lz)


def lamps(m, x, w, z, front):
    for s in (-1, 1):
        boxat(m, "head" if front else "tail", x, s * w, z, .12, .28, .16)


def rail_car(L, W, H, low, high, stripe, nose=0.0, top="grey", floor=.35, pillars=5):
    """One car or section; `nose` metres of its front slope back into a windscreen."""
    m, w = Mesh(), W / 2
    bands = [(.26, low), (.32, stripe), (.68, "glass"), (.84, high), (1.0, top)]
    st = [(-L / 2 + .12, w * .97, floor, H), (L / 2 - max(nose, .12), w, floor, H)]
    front = "dark"
    if nose:
        st += [(L / 2 - nose * .35, w * .95, floor, H * .95), (L / 2, w * .84, floor + .05, H * .74)]
        front = [low, low, "glass", "glass", high]
    loft(m, st, bands, ("dark", front))
    span = L - nose - .6
    for i in range(pillars + 1):                                            # pillars split the window band
        x = -L / 2 + .3 + span * i / pillars
        for s in (-1, 1):
            boxat(m, high, x, s * (w + .005), floor + (H - floor) * .32, .3, .03, (H - floor) * .36)
    for x in (-L / 4, L / 4):
        boxat(m, "dark", x, 0, 0.05, 2.4, W * .78, floor + .1)
    boxat(m, "grey", -L * .1, 0, H - .02, L * .45, W * .5, .28)
    if nose:
        lamps(m, L / 2 - .02, w * .6, floor + .45, True)
    return m


def bus(col, low):
    m = rail_car(12.2, 2.55, 3.05, low, col, col, nose=.7, top=col, floor=.32, pillars=6)
    lamps(m, -6.1, .95, .85, False)
    return m


def ship(L, W, hull, H, decks, funnel=None, boxes=None, bow=.22):
    """Hull with a pointed bow, then decks: [(x0 share, x1 share, width share, z0, z1, n rows of windows)]."""
    m, w = Mesh(), W / 2
    xs = [(-.5, .82), (-.44, 1), (.5 - bow * 1.4, 1), (.5 - bow, .93), (.5 - bow * .55, .66), (.5 - bow * .2, .28), (.5, .02)]
    loft(m, [(x * L, w * k, -2.0, H + (max(0, x - .3) * H * .5)) for x, k in xs], [(.16, "red"), (.9, hull), (1.0, hull)], (hull, hull))
    for x0, x1, k, z0, z1, rows in decks:
        n = max(rows, 1) * 2
        bands = [((i + 1) / n, "glass" if i % 2 else "white") for i in range(n)] + [(1.0001, "white")]
        a, b = x0 * L, x1 * L
        loft(m, [(a, w * k, z0, z1), (b - (z1 - z0) * .5, w * k, z0, z1), (b, w * k * .8, z0, z0 + (z1 - z0) * .8)], bands, ("white", "white"))
    if funnel:
        x, z, h, mat = funnel
        boxat(m, mat, x * L, 0, z, L * .055, W * .3, h)
    for x, y, z, lx, ly, lz, mat in boxes or ():
        boxat(m, mat, x, y, z, lx, ly, lz)
    boxat(m, "white", .1 * L, 0, H, .5, .5, H * 1.6)
    return m


def models():
    rng = np.random.default_rng(3)
    crates = [(x, y, 9.5, 11.6, 4.8, 2.6 * rng.integers(1, 5), ("steel", "blue", "orange", "grey", "green")[rng.integers(5)])
              for x in np.arange(-46, 60, 12.4) for y in (-7.4, -2.5, 2.5, 7.4)]
    return dict(
        tram_end=rail_car(9.2, 2.4, 3.55, "green", "green", "yellow", nose=1.5, pillars=3),
        tram_mid=rail_car(9.2, 2.4, 3.55, "green", "green", "yellow", pillars=4),
        metro_end=rail_car(22.2, 3.2, 3.7, "orange", "orange", "orange", nose=1.1, floor=.9, pillars=7),
        metro_mid=rail_car(22.2, 3.2, 3.7, "orange", "orange", "orange", floor=.9, pillars=7),
        train_end=rail_car(18.8, 3.2, 4.3, "white", "white", "purple", nose=1.9, floor=.5, pillars=6),
        train_mid=rail_car(18.8, 3.2, 4.3, "white", "white", "purple", floor=.5, pillars=6),
        ic_loco=rail_car(19.0, 3.0, 4.2, "green", "white", "green", nose=1.0, floor=.6, pillars=1),
        ic_coach=rail_car(26.4, 3.2, 5.1, "green", "white", "green", floor=.5, pillars=9),
        bus=bus("blue", "white"), bus_trunk=bus("orange", "white"),
        ferry=ship(34, 9, "white", 3.0, [(-.3, .22, .9, 3.0, 5.6, 1), (.0, .16, .6, 5.6, 7.9, 1)], (-.12, 5.6, 2.4, "navy")),
        ship_passenger=ship(200, 30, "white", 13, [(-.47, .36, .97, 13, 25, 4), (-.4, .32, .93, 25, 31, 2), (.18, .3, .9, 31, 34.5, 1)],
                            (-.25, 31, 11, "navy"), bow=.2),
        ship_cargo=ship(130, 22, "navy", 9.5, [(-.47, -.36, .85, 9.5, 24, 5)], (-.45, 24, 5, "orange"), crates, bow=.16),
        ship_small=ship(22, 6.4, "navy", 2.2, [(-.12, .2, .7, 2.2, 4.8, 1)], (-.2, 2.2, 2.2, "orange"), bow=.3))


def build(out=c.OUT / "vehicles"):
    n = 0
    for name, m in models().items():
        write_glb(out / f"{name}.glb", m, MATS)
        n += (out / f"{name}.glb").stat().st_size
    print(f"vehicles: {len(models())} models, {n / 1e6:.1f} MB")


if __name__ == "__main__":
    build()
