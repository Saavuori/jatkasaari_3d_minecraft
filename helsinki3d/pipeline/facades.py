"""Facade, roof and ground textures, drawn by code (no photos, nothing to license).

A wall texture is 4 bays x 4 storeys, 1024 px square, and repeats. Every material gives a base colour, a normal map
(from a height drawing), occlusion/roughness/metal, and an emissive map with some windows lit. The viewer turns the
emissive part up when the sun goes down.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

N = 1024
BAY = N // 4
WALLS = ("brick_red", "brick_dark", "brick_light", "plaster", "concrete", "metal", "wood", "glass")
MATERIALS = WALLS + ("shop", "roof", "sedum", "seam", "trim", "leaf", "bark")


def _noise(rng, size, scale, amp):
    s = max(2, size // scale)
    a = rng.random((s, s)).astype(np.float32)
    a[:, -1], a[-1, :] = a[:, 0], a[0, :]                                   # close to seamless
    im = Image.fromarray((a * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC)
    return (np.asarray(im, np.float32) / 255 - 0.5) * 2 * amp


def _wall(style, rng):
    """(colour 0..255 float [N, N, 3], height 0..1, roughness, metal) of a wall without openings."""
    c = np.zeros((N, N, 3), np.float32)
    h = np.full((N, N), 0.5, np.float32)
    y, x = np.mgrid[0:N, 0:N]
    rough, metal = 0.9, 0.0
    if style.startswith("brick"):
        base = dict(brick_red=(143, 79, 61), brick_dark=(84, 66, 60), brick_light=(196, 180, 158))[style]
        bw, bh = 32, 8                                                       # about 0.4 x 0.1 m a pair of courses
        row = y // bh
        bx = (x + (row % 2) * bw // 2) % N
        mortar = (bx % bw < 2) | (y % bh < 1)
        tone = rng.normal(0, 11, (N // bh, N // bw))[row, bx // bw]
        c[:] = np.array(base) + tone[..., None] + _noise(rng, N, 160, 5)[..., None]
        c[mortar] = np.array(base) * 0.5 + 72
        h[mortar] = 0.35
    elif style == "plaster":
        c[:] = 226 + (_noise(rng, N, 220, 5) + _noise(rng, N, 12, 6))[..., None]
        h += _noise(rng, N, 4, 0.03)
    elif style == "concrete":
        c[:] = 176 + (_noise(rng, N, 128, 8) + _noise(rng, N, 6, 7))[..., None]
        seam = (x % BAY < 3) | (y % BAY < 3)
        c[seam] *= 0.62
        h[seam] = 0.2
    elif style == "metal":
        c[:] = np.array((150, 156, 162)) + _noise(rng, N, 8, 8)[..., None]
        seam = (x % (BAY // 4) < 3) | (y % (BAY // 2) < 3)
        c[seam] *= 0.6
        h[seam] = 0.2
        rough, metal = 0.45, 0.6
    elif style == "wood":
        board = x // 16
        c[:] = np.array((168, 122, 82)) + rng.normal(0, 12, N // 16)[board][..., None] + _noise(rng, N, 200, 6)[..., None]
        seam = x % 16 < 2
        c[seam] *= 0.55
        h[seam] = 0.25
    else:                                                                   # curtain wall: mullions only
        c[:] = (58, 64, 70)
        rough, metal = 0.4, 0.7
    return c, h, np.full((N, N), rough, np.float32), np.full((N, N), metal, np.float32)


def _windows(style, rng):
    """Window boxes in pixels (x0, y0, x1, y1) of the 4 x 4 bays; y grows downwards."""
    out = []
    for by in range(4):
        for bx in range(4):
            ox, oy = bx * BAY, by * BAY
            if style == "glass":
                out.append((ox + 6, oy + 6, ox + BAY - 6, oy + BAY - 40))
            elif style in ("metal", "concrete"):
                out.append((ox + 26, oy + 58, ox + BAY - 26, oy + 190))
            elif bx == 1:                                                   # French balcony / tall window
                out.append((ox + 78, oy + 40, ox + 178, oy + 226))
            elif bx == 3:
                out.append((ox + 40, oy + 62, ox + BAY - 40, oy + 184))
            else:
                out.append((ox + 66, oy + 62, ox + 190, oy + 184))
    return out


def _glaze(c, h, rough, metal, em, boxes, frame, rng, lit_share):
    for x0, y0, x1, y1 in boxes:
        h[y0 - 4:y1 + 4, x0 - 4:x1 + 4] = 0.05                                # the reveal
        c[max(y0 - 4, 0):y1 + 4, x0 - 4:x1 + 4] = frame
        gx = [(x0 + 5, (x0 + x1) // 2 - 3), ((x0 + x1) // 2 + 3, x1 - 5)] if x1 - x0 > 110 else [(x0 + 6, x1 - 6)]
        lit = rng.random() < lit_share
        warm = np.array([(255, 196, 120), (255, 214, 158), (238, 226, 205), (255, 180, 96)][rng.integers(4)], float)
        blind = rng.random() < 0.35
        for a, b in gx:
            t = np.linspace(0, 1, y1 - y0 - 10)[:, None, None]
            c[y0 + 5:y1 - 5, a:b] = (1 - t) * np.array((74, 88, 102)) + t * np.array((34, 40, 48))
            if blind:
                k = y0 + 5 + (y1 - y0) // 3
                c[y0 + 5:k, a:b] = (176, 172, 164)
            rough[y0 + 5:y1 - 5, a:b] = 0.08
            metal[y0 + 5:y1 - 5, a:b] = 0.0
            if lit:
                fall = 1.0 - 0.45 * np.abs(np.linspace(-1, 1, y1 - y0 - 10))[:, None, None]
                em[y0 + 5:y1 - 5, a:b] = warm * fall * rng.uniform(0.45, 1.0)


def _pack(c, h, rough, metal, em=None, strength=2.2):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    n = np.dstack([-dx, dy, np.ones_like(h)])                               # +y up in the texture (glTF)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    im = lambda a: Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))      # noqa: E731
    out = dict(base=im(c), normal=im((n * 0.5 + 0.5) * 255),
               orm=im(np.dstack([np.full_like(h, 255), rough * 255, metal * 255])))
    if em is not None:
        out["emissive"] = im(em)
    return out


def make(name):
    """The maps of one material as PIL images: base, and where it has them normal, orm, emissive."""
    rng = np.random.default_rng(sum(map(ord, name)) * 7919)
    if name in WALLS:
        c, h, rough, metal = _wall(name, rng)
        em = np.zeros_like(c)
        frame = np.array((52, 54, 57) if name in ("brick_light", "plaster", "metal", "glass", "wood") else (226, 224, 218))
        _glaze(c, h, rough, metal, em, _windows(name, rng), frame, rng, 0.42 if name in ("glass", "metal") else 0.36)
        return _pack(c, h, rough, metal, em)
    if name == "shop":                                                      # street floor: big panes, some doors
        c, h, rough, metal = _wall("concrete", rng)
        c *= 0.55
        em = np.zeros_like(c)
        boxes = [(bx * BAY + 14, by * BAY + 34, bx * BAY + BAY - 14, by * BAY + (BAY - 6 if bx == 2 else BAY - 34))
                 for by in range(4) for bx in range(4)]
        _glaze(c, h, rough, metal, em, boxes, np.array((38, 40, 42)), rng, 0.7)
        return _pack(c, h, rough, metal, em)
    y, x = np.mgrid[0:512, 0:512]
    flat = np.full((512, 512), 0.5, np.float32)
    if name == "roof":
        c = np.dstack([92 + _noise(rng, 512, 90, 10) + _noise(rng, 512, 3, 9)] * 3)
        c[(x % 128) < 2] *= 0.75
        return _pack(c, flat + _noise(rng, 512, 3, 0.05), flat * 1.9, flat * 0)
    if name == "sedum":
        a, b = _noise(rng, 512, 40, 1), _noise(rng, 512, 5, 1)
        c = np.dstack([104 + 40 * a + 22 * b, 116 + 16 * a + 24 * b, 66 + 10 * a + 14 * b])
        return _pack(c, flat + 0.12 * b, flat * 2, flat * 0)
    if name == "seam":                                                      # standing-seam metal roof
        c = np.dstack([74 + _noise(rng, 512, 60, 6)] * 3) + np.array((0, 2, 5))
        h = np.where(x % 64 < 4, 0.95, 0.5).astype(np.float32)
        return _pack(c, h, flat * 1.0, flat * 1.0)
    if name == "trim":
        return dict(base=Image.new("RGB", (8, 8), (188, 188, 186)))
    if name == "bark":
        c = np.dstack([92 + _noise(rng, 512, 8, 18), 80 + _noise(rng, 512, 8, 16), 68 + _noise(rng, 512, 8, 14)])
        return dict(base=Image.fromarray(np.clip(c, 0, 255).astype(np.uint8)).resize((128, 128)))
    if name == "leaf":                                                      # a cluster of leaves with alpha
        S = 512
        im = Image.new("RGBA", (S, S), (88, 116, 52, 0))
        d = ImageDraw.Draw(im)
        for _ in range(520):
            r = S * 0.44 * rng.random() ** 0.6
            t = rng.random() * 6.283
            px, py = S / 2 + r * np.cos(t), S / 2 + r * np.sin(t)
            L, w, a = rng.uniform(15, 27), rng.uniform(7, 12), rng.random() * 6.283
            g = rng.uniform(0.62, 1.15)
            u, v = np.array((np.cos(a), np.sin(a))), np.array((-np.sin(a), np.cos(a)))
            p = np.array((px, py))
            pts = [p - u * L, p - u * L * 0.2 + v * w, p + u * L, p - u * L * 0.2 - v * w]
            d.polygon([tuple(q) for q in pts], fill=(int(96 * g), int(126 * g), int(56 * g), 255))
        return dict(base=im)
    raise KeyError(name)


# ------------------------------------------------------------------ ground overlays
GROUND = dict(grass=(98, 116, 62), paving=(158, 153, 146), asphalt=(98, 98, 99), sand=(204, 187, 152),
              gravel=(168, 158, 142), water=(38, 56, 58), planting=(84, 98, 54), play=(172, 98, 74))


def paint_ground(size, layers, seed=1):
    """RGBA overlay. layers: [(surface, mask 'L' image 0..255)], painted in order."""
    w, h = size
    rng = np.random.default_rng(seed)
    rgb, alpha = np.zeros((h, w, 3), np.float32), np.zeros((h, w), np.float32)
    n = max(w, h)
    broad, mid, fine = (_noise(rng, n, s, 1)[:h, :w] for s in (120, 24, 2))
    yy, xx = np.mgrid[0:h, 0:w]
    for surface, mask in layers:
        m = np.asarray(mask.filter(ImageFilter.GaussianBlur(0.8)), np.float32)[..., None] / 255
        amp = dict(grass=(12, 9, 10), planting=(16, 14, 16), water=(3, 2, 1), sand=(6, 5, 5)).get(surface, (5, 4, 5))
        col = np.array(GROUND[surface]) + (broad * amp[0] + mid * amp[1] + fine * amp[2])[..., None]
        if surface == "paving":
            col = col * np.where((xx % 8 == 0) | (yy % 8 == 0), 0.88, 1.0)[..., None]
        rgb = rgb * (1 - m) + col * m
        alpha = np.maximum(alpha, m[..., 0])
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha * 255]).astype(np.uint8), "RGBA")
