"""Shared test harness for the hand-built Hitas landmarks (landmark_hitas_*.py).

Builds the generic tile that holds Jätkäsaari's Melkinlaituri / Länsisatamankatu blocks once, caches a crop
that covers all three Hitas sites, and renders review images. Nothing here writes outside data/work/hitas/:
build.build_tile is called with write=False (no regions, no grid_tile.npy, no reports), exactly like
test_naurunkatu1.py does, and the cache and every preview go to data/work/hitas/.

    python scripts/test_hitas_common.py          # (re)build the generic tile and the shared cache (~3-6 min)

The per-building scripts (test_hitas_<name>.py) use run_cached() on that cache and render_views().
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C                      # noqa: E402
from blocks import Palette, block_rgb   # noqa: E402

OUT = C.WORK / "hitas"
CACHE = OUT / "tile_cache.npz"
# world box (x0, z0, x1, z1) holding Aruba, Atolli and Ahdinlaituri with ~60 m margins
BOX = (320, 1230, 960, 1520)

EXTRA = {"deepslate_bricks": (72, 72, 74), "stone_brick_stairs": (122, 121, 122), "chain": (60, 60, 70),
         "spruce_fence": (114, 84, 48), "smooth_quartz_stairs": (236, 230, 223), "short_grass": (98, 140, 62),
         "glass": (150, 175, 190), "light": (0, 0, 0), "oak_door": (160, 120, 60), "iron_bars": (70, 70, 75),
         "smooth_stone_slab": (175, 175, 175), "polished_deepslate_slab": (40, 45, 70), "ladder": (130, 100, 60),
         "black_stained_glass": (40, 44, 52), "nether_bricks": (60, 32, 34), "white_wool": (234, 236, 237),
         "red_concrete": (142, 33, 33), "blue_concrete": (44, 46, 143), "lantern": (220, 170, 80),
         "cherry_leaves": (228, 172, 200), "cherry_log": (60, 36, 40), "oak_fence": (160, 130, 80),
         "dark_oak_fence": (66, 43, 20), "dark_oak_slab": (66, 43, 20), "cobblestone": (122, 122, 122),
         "podzol": (92, 64, 26), "cauldron": (60, 60, 62), "azure_bluet": (100, 140, 70), "allium": (150, 100, 170),
         "pink_tulip": (110, 150, 80), "fern": (80, 125, 50), "oxeye_daisy": (110, 150, 80),
         "cornflower": (90, 120, 150), "dandelion": (150, 160, 50), "poppy": (140, 80, 50)}


def rgb_of(state):
    name = state.split(":")[-1].split("[")[0]
    return EXTRA.get(name) or block_rgb(state)


# ------------------------------------------------------------------ generic tile + cache
def run_tile():
    """Generic build of the tile holding BOX (hooks of landmarks.py run as in build.py), cache the crop."""
    import build
    OUT.mkdir(parents=True, exist_ok=True)
    cx, cz = (BOX[0] + BOX[2]) // 2, (BOX[1] + BOX[3]) // 2
    core = next(t for t in C.tiles() if t[0] <= cx < t[2] and t[1] <= cz < t[3])
    assert core[0] <= BOX[0] and BOX[2] <= core[2] and core[1] <= BOX[1] and BOX[3] <= core[3], core
    st = {}
    orig_terrain, orig_render = build.build_terrain, build.render_top

    def terrain(*a, **k):
        ytop, roads = orig_terrain(*a, **k)
        st["ytop"] = ytop
        return ytop, roads

    def render(G):
        x0, z0, x1, z1 = BOX[0] - C.GX0, BOX[1] - C.GZ0, BOX[2] - C.GX0, BOX[3] - C.GZ0
        np.savez_compressed(CACHE, G=G[x0:x1, z0:z1], ytop=st["ytop"][x0:x1, z0:z1],
                            states=np.array(build.P.states), origin=np.array([BOX[0], BOX[1]]))
        print("  cached", CACHE, flush=True)
        return orig_render(G)

    build.build_terrain, build.render_top = terrain, render
    try:
        build.load_global()
        build.osm_all()
        ox, oz = build._canvas_origin()
        big = np.zeros((C.BOX_Z1 - oz + 1024, C.BOX_X1 - ox + 1024, 3), np.uint8)
        print("tile core", core, flush=True)
        build.build_tile(core, False, big, [], [])          # write=False: no regions, no grid files
    finally:
        build.build_terrain, build.render_top = orig_terrain, orig_render


def run_cached(module, fn="build"):
    """Load the cached generic crop, run module.build(G, P, ytop) on it. Returns G, states, report, P."""
    if not CACHE.exists():
        run_tile()
    d = np.load(CACHE)
    G, ytop = d["G"].copy(), d["ytop"]
    P = Palette()
    P.states = [str(s) for s in d["states"]]
    P.index = {s: i for i, s in enumerate(P.states)}
    n0 = len(P.states)
    ox, oz = (int(v) for v in d["origin"])
    C.set_grid(ox, oz)
    t = time.time()
    rep = getattr(module, fn)(G, P, ytop)
    print("hook:", rep, f"{time.time() - t:.1f}s  palette {n0} -> {len(P.states)}")
    return G, list(P.states), rep, P, d["G"]


def new_states(states):
    """States not in the deployed out/palette.json (the shared palette budget)."""
    import json
    f = C.OUT / "palette.json"
    if not f.exists():
        return []
    have = set(json.load(open(f, encoding="utf-8"))["states"])
    return [s for s in states if s not in have]


# ------------------------------------------------------------------ rendering in a building frame
ALPHA = None
SEE_THROUGH = {"air": 0.0, "light": 0.0, "glass": 0.75, "iron_bars": 0.45, "chain": 0.3, "spruce_fence": 0.5,
               "andesite_wall": 0.5, "lantern": 0.6, "oak_fence": 0.5, "dark_oak_fence": 0.5}


def set_alpha(states):
    global ALPHA
    ALPHA = np.array([SEE_THROUGH.get(s.split(":")[-1].split("[")[0], 1.0) for s in states])


def colours(states):
    set_alpha(states)
    return np.array([rgb_of(s) for s in states], np.uint8)


def sampler(G, L):
    nx, nz = G.shape[:2]

    def cell(a, b):
        e = L._O[0] + a * L._U[0] + b * L._V[0]
        n = L._O[1] + a * L._U[1] + b * L._V[1]
        x = np.floor(e - C.E0).astype(int)
        z = np.floor(C.N0 - n).astype(int)
        ok = (x >= 0) & (x < nx) & (z >= 0) & (z < nz)
        return np.clip(x, 0, nx - 1), np.clip(z, 0, nz - 1), ok
    return cell


def top_view(G, cols, box=None, scale=3):
    """North-up top view of the world box (x0, z0, x1, z1) in world coords (default: whole crop)."""
    if box is not None:
        x0, z0, x1, z1 = box[0] - C.GX0, box[1] - C.GZ0, box[2] - C.GX0, box[3] - C.GZ0
        G = G[max(x0, 0):x1, max(z0, 0):z1]
    H = G.shape[2]
    nonair = ALPHA[G] > 0.5
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].astype(float)
    shade = (0.7 + 0.3 * (topy - 62) / 40).clip(0.6, 1.25)[..., None]
    img = (img * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    return Image.fromarray(img).resize((G.shape[0] * scale, G.shape[1] * scale), Image.NEAREST)


def elevation(G, cols, L, view, s=6, y0=None, y1=None, depth=30):
    """Orthographic elevation in the building frame. view = (axis, start, sign, t0, t1, flip):
    march along `axis` ('a' or 'b') from `start` in direction sign; t runs along the other axis."""
    axis, start, sgn, t0, t1, flip = view
    y0 = L.GB - 3 if y0 is None else y0
    y1 = L.GB + 60 if y1 is None else y1
    cell = sampler(G, L)
    tv = np.arange(t0, t1, 1 / s)
    if flip:
        tv = tv[::-1]
    ny = y1 - y0
    out = np.zeros((ny, len(tv), 3), float)
    remain = np.ones((ny, len(tv)))
    last = np.full((ny, len(tv)), -1, np.int64)
    ys = np.arange(y1 - 1, y0 - 1, -1)
    for step in np.arange(0, depth, 0.06):
        d = start + sgn * step
        a, b = (np.full_like(tv, d), tv) if axis == "a" else (tv, np.full_like(tv, d))
        x, z, ok = cell(a, b)
        ids = G[x[None, :], z[None, :], ys[:, None]]
        key = (x * 100000 + z)[None, :] * 512 + ys[:, None]
        new = ok[None, :] & (ALPHA[ids] > 0) & (remain > 0.02) & (key != last)
        if new.any():
            al = ALPHA[ids] * new
            c = cols[ids].astype(float) * max(0.6, 1 - step * 0.012)
            out += (remain * al)[..., None] * c
            remain *= 1 - al
            last = np.where(new, key, last)
    out += remain[..., None] * 235
    return Image.fromarray(out.clip(0, 255).astype(np.uint8)).resize((len(tv), ny * s), Image.NEAREST)


def section(G, cols, L, axis, at, t0, t1, s=6, y0=None, y1=None):
    y0 = L.GB - 3 if y0 is None else y0
    y1 = L.GB + 60 if y1 is None else y1
    cell = sampler(G, L)
    tv = np.arange(t0, t1, 1 / s)
    a, b = (np.full_like(tv, at), tv) if axis == "a" else (tv, np.full_like(tv, at))
    x, z, ok = cell(a, b)
    out = np.zeros((y1 - y0, len(tv), 3), np.uint8)
    for yi, y in enumerate(range(y1 - 1, y0 - 1, -1)):
        c = cols[G[x, z, y]].copy()
        c[ALPHA[G[x, z, y]] == 0] = (225, 235, 245)
        c[~ok] = 255
        out[yi] = c
    return Image.fromarray(out).resize((len(tv), (y1 - y0) * s), Image.NEAREST)


def floor_slice(G, cols, L, y, arange, brange, s=5):
    """Horizontal cut at world y in the building frame (a up, b right)."""
    cell = sampler(G, L)
    av = np.arange(arange[1], arange[0], -1 / s)
    bv = np.arange(brange[0], brange[1], 1 / s)
    Aa, Bb = np.meshgrid(av, bv, indexing="ij")
    x, z, ok = cell(Aa, Bb)
    ids = G[x, z, y]
    img = cols[ids].copy()
    solid = ALPHA[ids] >= 1.0
    img[solid] = (img[solid] * 0.55).astype(np.uint8)          # cut walls dark, floors below light
    img[ALPHA[ids] == 0] = (250, 250, 250)
    below = G[x, z, y - 1]
    m = (ALPHA[ids] == 0) & (ALPHA[below] > 0)
    img[m] = (cols[below[m]] * 0.35 + 165).astype(np.uint8)
    img[~ok] = 255
    return Image.fromarray(img)


def perspective(G, cols, L, cam, target, fov, w=560, h=360, maxd=260.0, hide=None):
    """Pinhole camera, positions in the building frame (a, b, metres above GB)."""
    nx, nz, ny = G.shape
    alpha = ALPHA if hide is None else np.where(hide, 0.0, ALPHA)

    def to_grid(a, b, yr):
        e = L._O[0] + a * L._U[0] + b * L._V[0]
        n = L._O[1] + a * L._U[1] + b * L._V[1]
        return np.array([e - C.E0, L.GB + 1 + yr, C.N0 - n])
    o = to_grid(*cam)
    f = to_grid(*target) - o
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    t = np.tan(np.radians(fov) / 2)
    px, py = np.meshgrid((np.arange(w) + 0.5) / w * 2 - 1, 1 - (np.arange(h) + 0.5) / h * 2)
    d = f[None, None] + px[..., None] * t * r + py[..., None] * t * (h / w) * u
    d = (d / np.linalg.norm(d, axis=-1, keepdims=True)).reshape(-1, 3)
    N = len(d)
    pos = np.floor(o).astype(np.int64)[None].repeat(N, 0)
    step = np.where(d >= 0, 1, -1)
    with np.errstate(divide="ignore"):
        inv = np.where(d != 0, 1 / np.abs(d), 1e30)
    nxt = np.where(d >= 0, pos + 1 - o, o - pos) * inv
    out = np.zeros((N, 3)); remain = np.ones(N); face = np.zeros(N, int); dist = np.zeros(N)
    active = np.ones(N, bool)
    dims = np.array([nx, ny, nz])
    for _ in range(int(maxd * 2)):
        idx = np.nonzero(active)[0]
        if not len(idx):
            break
        p = pos[idx]
        ins = np.all((p >= 0) & (p < dims), axis=1)
        ids = np.zeros(len(idx), np.int64)
        q = p[ins]
        ids[ins] = G[q[:, 0], q[:, 2], q[:, 1]]
        al = alpha[ids] * ins
        hit = al > 0
        if hit.any():
            hi = idx[hit]
            shade = np.array([0.80, 1.0, 0.65])[face[hi]] * np.clip(1 - dist[hi] / 500, 0.6, 1)
            out[hi] += (remain[hi] * al[hit] * shade)[:, None] * cols[ids[hit]]
            remain[hi] *= 1 - al[hit]
        ax = np.argmin(nxt[idx], axis=1)
        rows = np.arange(len(idx))
        dist[idx] = nxt[idx][rows, ax]
        pos[idx, ax] += step[idx, ax]
        nxt[idx, ax] += inv[idx, ax]
        face[idx] = ax
        active[idx] = (remain[idx] > 0.03) & (dist[idx] < maxd)
    sky = np.array([200, 220, 240]) * (0.85 + 0.15 * np.clip(d[:, 1], 0, 1))[:, None]
    out += remain[:, None] * sky
    return Image.fromarray(out.reshape(h, w, 3).clip(0, 255).astype(np.uint8))


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 18), "white")
    out.paste(img, (0, 18))
    ImageDraw.Draw(out).text((4, 3), text, fill=(0, 0, 0))
    return out


def stack(imgs, gap=8):
    W = max(i.width for i in imgs)
    out = Image.new("RGB", (W, sum(i.height + gap for i in imgs)), "white")
    y = 0
    for i in imgs:
        out.paste(i, (0, y))
        y += i.height + gap
    return out


def side_by_side(imgs, gap=8):
    H = max(i.height for i in imgs)
    out = Image.new("RGB", (sum(i.width + gap for i in imgs), H), "white")
    x = 0
    for i in imgs:
        out.paste(i, (x, 0))
        x += i.width + gap
    return out


def fit(img, w):
    return img.resize((w, max(1, int(img.height * w / img.width))), Image.LANCZOS)


def reference(path, w):
    """A source image (render / photo / drawing crop) scaled to width w, or a blank note if missing."""
    p = Path(path)
    if not p.exists():
        im = Image.new("RGB", (w, 40), "white")
        ImageDraw.Draw(im).text((4, 4), f"missing {p.name}", fill=(200, 0, 0))
        return im
    return fit(Image.open(p).convert("RGB"), w)


if __name__ == "__main__":
    t = time.time()
    run_tile()
    print(f"done {time.time() - t:.0f}s")
