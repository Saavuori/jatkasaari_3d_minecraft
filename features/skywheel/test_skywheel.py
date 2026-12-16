"""Build the tile that holds SkyWheel Helsinki + Allas Sea Pool with landmark_skywheel hooked in, and save
previews to data/work/skywheel/. Does not edit build.py and writes no regions (build_tile(..., write=False)).

    python scripts/test_skywheel.py            # full tile: generic build + hook (~4-6 min)
    python scripts/test_skywheel.py --cached   # re-run only the hook on the cached generic crop
    python scripts/test_skywheel.py --no-hook  # generic result only (for before/after)
    python scripts/test_skywheel.py --origins  # tile-origin test on the cached crop (two origins + outside)

The hook runs where build.py calls landmarks.build_landmarks (after buildings, park, trees and the other
landmarks), right before render_top. Outputs in data/work/skywheel:
    skywheel_top.png       top view, north up
    skywheel_side.png      elevations from the south (edge-on), the west (face-on) and a north-south section
    skywheel_views.png     perspective views (compare with the Commons photos in photos/)
    skywheel_cache.npz     generic crop before the hook (for --cached)
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                      # noqa: E402
from blocks import Palette, block_rgb   # noqa: E402

OUTD = C.WORK / "skywheel"
CACHE = OUTD / "skywheel_cache.npz"
BOX = (3150, -260, 3430, -60)            # world x0, z0, x1, z1 of the crop (wheel, Allas, quay)
EXTRA = {"light_blue_stained_glass": (95, 175, 215), "black_stained_glass": (28, 30, 38), "glass": (175, 205, 215),
         "light": (0, 0, 0), "iron_bars": (150, 150, 155), "chain": (60, 60, 70), "white_stained_glass": (235, 235, 235),
         "spruce_fence": (114, 84, 48), "barrel": (110, 80, 45), "water": (40, 70, 110),
         "smooth_quartz_slab": (236, 230, 223), "spruce_trapdoor": (110, 80, 45), "sea_lantern": (172, 199, 190),
         "light_blue_concrete": (36, 137, 199), "cyan_concrete": (21, 119, 136), "spruce_slab": (114, 84, 48),
         "stripped_spruce_log": (115, 90, 52), "white_concrete": (220, 224, 225), "dark_oak_slab": (66, 43, 20),
         "end_rod": (240, 235, 225), "lantern": (220, 170, 80)}


def rgb_of(state):
    name = state.split(":")[-1].split("[")[0]
    return EXTRA.get(name) or block_rgb(state)


def hook(G, P, ytop):
    import landmark_skywheel as L
    return L.build_skywheel(dict(G=G, P=P, ytop=ytop))


def run_tile(do_hook=True):
    import build
    box = BOX
    cx, cz = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    core = next(t for t in C.tiles() if t[0] <= cx < t[2] and t[1] <= cz < t[3])
    st = {}
    orig_terrain, orig_render = build.build_terrain, build.render_top

    def terrain(*a, **k):
        ytop, roads = orig_terrain(*a, **k)
        st["ytop"] = ytop
        return ytop, roads

    def render(G):
        gx0, gz0 = C.GX0, C.GZ0
        x0, z0, x1, z1 = box[0] - gx0, box[1] - gz0, box[2] - gx0, box[3] - gz0
        OUTD.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(CACHE, G=G[x0:x1, z0:z1], ytop=st["ytop"][x0:x1, z0:z1],
                            states=np.array(build.P.states), origin=np.array([box[0], box[1]]))
        if do_hook:
            t = time.time()
            rep = hook(G, build.P, st["ytop"])
            print("  hook:", rep, f"{time.time() - t:.1f}s", flush=True)
        st["G"] = G[x0:x1, z0:z1].copy()
        st["states"] = list(build.P.states)
        return orig_render(G)

    build.build_terrain, build.render_top = terrain, render
    build.load_global()
    build.osm_all()
    ox, oz = build._canvas_origin()
    big = np.zeros((C.BOX_Z1 - oz + 1024, C.BOX_X1 - ox + 1024, 3), np.uint8)
    print("tile core", core, flush=True)
    build.build_tile(core, False, big, [], [])
    C.set_grid(box[0], box[1])
    return st["G"], st["states"]


def load_cache():
    d = np.load(CACHE)
    P = Palette()
    P.states = [str(s) for s in d["states"]]
    P.index = {s: i for i, s in enumerate(P.states)}
    return d["G"].copy(), d["ytop"].copy(), P, tuple(int(v) for v in d["origin"])


def run_cached():
    G, ytop, P, (ox, oz) = load_cache()
    n0 = len(P.states)
    C.set_grid(ox, oz)
    t = time.time()
    rep = hook(G, P, ytop)
    print("hook:", rep, f"{time.time() - t:.1f}s  palette {n0} -> {len(P.states)}")
    print("new states:", P.states[n0:])
    return G, P.states


def run_origins():
    """Same crop placed in grids with other origins: identical result in world coordinates; a grid that
    misses part of the site is left untouched."""
    G0, ytop0, P, (ox, oz) = load_cache()
    nx, nz, ny = G0.shape
    results = []
    for pad in ((0, 0), (37, 211), (300, 5)):           # grid origin = crop origin - pad
        G = np.zeros((nx + pad[0] + 40, nz + pad[1] + 40, ny), np.uint8)
        yt = np.zeros(G.shape[:2], ytop0.dtype)
        G[pad[0]:pad[0] + nx, pad[1]:pad[1] + nz] = G0
        yt[pad[0]:pad[0] + nx, pad[1]:pad[1] + nz] = ytop0
        C.set_grid(ox - pad[0], oz - pad[1])
        rep = hook(G, P, yt)
        results.append(G[pad[0]:pad[0] + nx, pad[1]:pad[1] + nz].copy())
        print("origin", (C.GX0, C.GZ0), "->", {k: rep[k] for k in rep if k in ("name", "hub_world", "notes")})
    same = all(np.array_equal(results[0], r) for r in results[1:])
    print("identical in world coordinates across origins:", same)
    # a grid that holds only world x 3150..3349 (cuts the wheel): must return the note, unchanged
    half = G0[:200].copy()
    before = half.copy()
    C.set_grid(ox, oz)
    rep = hook(half, P, ytop0[:200].copy())
    print("cut grid ->", rep, "unchanged:", np.array_equal(before, half))
    return same


# ------------------------------------------------------------------ rendering
ALPHA = None
SEE_THROUGH = {"air": 0.0, "light": 0.0, "glass": 0.75, "light_blue_stained_glass": 0.85,
               "black_stained_glass": 0.9, "iron_bars": 0.4, "chain": 0.3, "spruce_fence": 0.5,
               "lantern": 0.6, "water": 0.45, "white_stained_glass": 0.6, "end_rod": 0.6}


def set_alpha(states):
    global ALPHA
    ALPHA = np.array([SEE_THROUGH.get(s.split(":")[-1].split("[")[0], 1.0) for s in states])


def top_view(G, cols, scale=3):
    nonair = ALPHA[G] > 0
    H = G.shape[2]
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].astype(float)
    shade = (0.75 + 0.25 * (topy - 62) / 30).clip(0.6, 1.3)[..., None]
    img = (img * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    return Image.fromarray(img).resize((G.shape[0] * scale, G.shape[1] * scale), Image.NEAREST)


def ortho_view(G, cols, axis, sign, s=5, y0=60, y1=110, lo=None, hi=None, depth=None):
    """Orthographic elevation looking along +/- axis ('x' or 'z'); lo/hi limit the march range."""
    nx, nz, ny = G.shape
    if axis == "z":            # look north (sign=+1 from the south) -> columns = x
        rng = range(nz - 1, -1, -1) if sign > 0 else range(nz)
        width = nx
    else:                      # look east (sign=+1 from the west) -> columns = z
        rng = range(nx) if sign > 0 else range(nx - 1, -1, -1)
        width = nz
    rng = [i for i in rng if (lo is None or i >= lo) and (hi is None or i < hi)]
    ys = np.arange(y1 - 1, y0 - 1, -1)
    out = np.zeros((len(ys), width, 3))
    remain = np.ones((len(ys), width))
    for k, i in enumerate(rng):
        ids = (G[:, i, ys] if axis == "z" else G[i, :, ys]).T if False else None
        sl = G[:, i, :] if axis == "z" else G[i, :, :]         # [col, y]
        ids = sl[:, ys].T                                      # [y, col]
        al = ALPHA[ids]
        c = cols[ids] * max(0.55, 1 - k * 0.004)
        out += (remain * al)[..., None] * c
        remain *= 1 - al
    out += remain[..., None] * np.array([215, 228, 240])
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    if (axis == "x" and sign > 0) or (axis == "z" and sign < 0):
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img.resize((img.width * s, img.height * s), Image.NEAREST)


def perspective(G, cols, cam, target, fov, w=720, h=460, maxd=420.0):
    """Pinhole camera at world (x, y, z) looking at world (x, y, z); voxel DDA with face shading."""
    nx, nz, ny = G.shape
    o = np.array([cam[0] - C.GX0, cam[1], cam[2] - C.GZ0], float)
    f = np.array([target[0] - C.GX0, target[1], target[2] - C.GZ0], float) - o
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
        al = ALPHA[ids] * ins
        hit = al > 0
        if hit.any():
            hi = idx[hit]
            shade = np.array([0.80, 1.0, 0.66])[face[hi]] * np.clip(1 - dist[hi] / 700, 0.6, 1)
            out[hi] += (remain[hi] * al[hit] * shade)[:, None] * cols[ids[hit]]
            remain[hi] *= 1 - al[hit]
        ax = np.argmin(nxt[idx], axis=1)
        rows = np.arange(len(idx))
        dist[idx] = nxt[idx][rows, ax]
        pos[idx, ax] += step[idx, ax]
        nxt[idx, ax] += inv[idx, ax]
        face[idx] = ax
        active[idx] = (remain[idx] > 0.03) & (dist[idx] < maxd)
    sky = np.array([150, 190, 235]) * (0.85 + 0.15 * np.clip(d[:, 1], 0, 1))[:, None]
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


def render_all(G, states, tag=""):
    import landmark_skywheel as L
    cols = np.array([rgb_of(s) for s in states], np.uint8)
    set_alpha(states)
    label(top_view(G, cols), f"top view, north up, world x {C.GX0}..{C.GX0 + G.shape[0]}, "
          f"z {C.GZ0}..{C.GZ0 + G.shape[1]} (Allas left, SkyWheel right)").save(OUTD / f"skywheel_top{tag}.png")
    hx, hz = L.HUB[0] - C.GX0, L.HUB[1] - C.GZ0
    sides = [
        label(ortho_view(G, cols, "z", 1, lo=hz - 30, hi=hz + 30, y1=112),
              "from the south (edge-on), slab z = hub +-30 (compare photos/p02.jpg)"),
        label(ortho_view(G, cols, "x", 1, lo=hx - 12, hi=hx + 40, y1=112),
              "from the west (face-on), slab x = hub-12..hub+40 (Allas cut away; compare photos/p01.jpg)"),
        label(ortho_view(G, cols, "x", 1, lo=hx - 200, hi=hx - 50, y1=90),
              "from the west: Allas Sea Pool slab (x = hub-200..hub-50)"),
        label(ortho_view(G, cols, "z", 1, lo=hz - 60, hi=hz + 70, y1=90),
              "from the south over the sea: Allas + SkyWheel (slab z = hub-60..hub+70)"),
    ]
    stack(sides).save(OUTD / f"skywheel_side{tag}.png")
    H = L.HUB
    cams = [
        ((H[0] + 75, 66, H[1] - 30), (H[0], 85, H[1]), 60, "from the north-east parking, eye height (compare photos/p00.jpg, p05.jpg)"),
        ((H[0] - 10, 64, H[1] + 150), (H[0] - 5, 82, H[1]), 40, "from the sea, south (edge-on; compare photos/p02.jpg)"),
        ((H[0] - 330, 64, H[1] + 40), (H[0] - 60, 76, H[1]), 42, "from across the harbour, west (compare photos/p01.jpg)"),
        ((3125, 65, -175), (3265, 72, -185), 48, "Allas from the water, west (compare photos/p06.jpg, p07.jpg)"),
        ((3175, 105, -105), (3245, 63, -185), 55, "aerial over Allas from the south-west (compare the 2026 orthophoto)"),
        ((H[0] - 170, 120, H[1] + 150), (H[0] - 60, 68, H[1] - 10), 50, "aerial from the south-west: Allas and SkyWheel"),
    ]
    stack([label(perspective(G, cols, *c[:3]), c[3]) for c in cams]).save(OUTD / f"skywheel_views{tag}.png")


def main():
    t = time.time()
    OUTD.mkdir(parents=True, exist_ok=True)
    if "--origins" in sys.argv:
        run_origins()
        return
    if "--cached" in sys.argv:
        G, states = run_cached()
    else:
        G, states = run_tile(do_hook="--no-hook" not in sys.argv)
    render_all(G, states, "_generic" if "--no-hook" in sys.argv else "")
    print(f"done {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
