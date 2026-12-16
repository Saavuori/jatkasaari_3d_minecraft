"""Build only the tile that holds Asunto Oy Helsingin Merenranta with landmark_naurunkatu1 hooked in,
and save previews. Does not edit build.py and writes no regions (build_tile(..., write=False)).

    python scripts/test_naurunkatu1.py            # full tile: generic build + hook (~3-6 min)
    python scripts/test_naurunkatu1.py --cached   # re-run only the hook on the cached generic crop
    python scripts/test_naurunkatu1.py --no-hook  # generic result only (for before/after)

The hook runs where build.py would call it: after buildings, park, trees and landmarks, right before
render_top. Outputs in data/work:
    naurunkatu1_top.png       top view, north up (left) and in the building frame like the site plan (right)
    naurunkatu1_side.png      elevations: Melkinlaituri, Naurunkatu, Tongankuja, two courtyard faces
    naurunkatu1_section.png   sections through stairwells A and C
    naurunkatu1_cache.npz     generic crop before the hook (for --cached)
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                      # noqa: E402
import landmark_naurunkatu1 as L        # noqa: E402
from blocks import Palette, block_rgb   # noqa: E402

PAD = 60                                 # crop margin around the building + courtyard (blocks)
CACHE = C.WORK / "naurunkatu1_cache.npz"
EXTRA = {"deepslate_bricks": (72, 72, 74), "stone_brick_stairs": (122, 121, 122), "chain": (60, 60, 70),
         "spruce_fence": (114, 84, 48), "smooth_quartz_stairs": (236, 230, 223), "short_grass": (98, 140, 62),
         "glass": (70, 92, 112), "light": (0, 0, 0), "oak_door": (160, 120, 60), "iron_bars": (150, 150, 155),
         "smooth_stone_slab": (175, 175, 175), "polished_deepslate_slab": (40, 45, 70)}


def rgb_of(state):
    name = state.split(":")[-1].split("[")[0]
    return EXTRA.get(name) or block_rgb(state)


def crop_box():
    """World block box (x0, z0, x1, z1) around building + courtyard."""
    pts = []
    C.set_grid(0, 0)
    for a in (-6, 72):
        for b in (-6, 86):
            pts.append(L._grid(a, b))
    xs, zs = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs) - PAD, min(zs) - PAD, max(xs) + PAD, max(zs) + PAD


def run_tile(hook=True):
    import build
    box = crop_box()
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
        np.savez_compressed(CACHE, G=G[x0:x1, z0:z1], ytop=st["ytop"][x0:x1, z0:z1],
                            states=np.array(build.P.states), origin=np.array([box[0], box[1]]))
        if hook:
            t = time.time()
            rep = L.build(G, build.P, st["ytop"])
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


def run_cached():
    d = np.load(CACHE)
    G, ytop = d["G"].copy(), d["ytop"]
    P = Palette()
    P.states = [str(s) for s in d["states"]]
    P.index = {s: i for i, s in enumerate(P.states)}
    ox, oz = (int(v) for v in d["origin"])
    C.set_grid(ox, oz)
    t = time.time()
    rep = L.build(G, P, ytop)
    print("hook:", rep, f"{time.time() - t:.1f}s  palette {len(P.states)}")
    return G, P.states


# ------------------------------------------------------------------ rendering
def top_view(G, cols, scale=3):
    H = G.shape[2]
    nonair = G != 0
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].astype(float)
    shade = (0.7 + 0.3 * (topy - 62) / 25).clip(0.6, 1.25)[..., None]
    img = (img * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    return Image.fromarray(img).resize((G.shape[0] * scale, G.shape[1] * scale), Image.NEAREST), topy


def local_sampler(G):
    nx, nz = G.shape[:2]

    def cell(a, b):
        e = L._O[0] + a * L._U[0] + b * L._V[0]
        n = L._O[1] + a * L._U[1] + b * L._V[1]
        x = np.floor(e - C.E0).astype(int)
        z = np.floor(C.N0 - n).astype(int)
        ok = (x >= 0) & (x < nx) & (z >= 0) & (z < nz)
        return np.clip(x, 0, nx - 1), np.clip(z, 0, nz - 1), ok
    return cell


def plan_view(G, cols, topy, s=4):
    """Top view in the building frame: a up, b to the right (like the brochure's site plan)."""
    cell = local_sampler(G)
    av = np.arange(90, -10, -1 / s)
    bv = np.arange(-10, 90, 1 / s)
    Aa, Bb = np.meshgrid(av, bv, indexing="ij")
    x, z, ok = cell(Aa, Bb)
    H = G.shape[2]
    ids = G[x, z, topy[x, z]]
    img = cols[ids].astype(float) * (0.7 + 0.3 * (topy[x, z] - 62) / 25).clip(0.6, 1.25)[..., None]
    img[~ok] = 255
    return Image.fromarray(img.clip(0, 255).astype(np.uint8))


ALPHA = None
SEE_THROUGH = {"air": 0.0, "light": 0.0, "glass": 0.8, "iron_bars": 0.4, "chain": 0.3, "spruce_fence": 0.5,
               "andesite_wall": 0.5, "lantern": 0.6}


def set_alpha(states):
    global ALPHA
    ALPHA = np.array([SEE_THROUGH.get(s.split(":")[-1].split("[")[0], 1.0) for s in states])


def elevation(G, cols, view, s=8, y0=63, y1=90, depth=30):
    """Orthographic elevation. view = (axis, start, step_sign, t0, t1, flip):
    march along `axis` (a or b) from `start` in direction step_sign, t along the other axis."""
    axis, start, sgn, t0, t1, flip = view
    cell = local_sampler(G)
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
        ids = G[x[None, :], z[None, :], ys[:, None]]                  # [y, t]
        key = (x * 100000 + z)[None, :] * 512 + ys[:, None]
        new = ok[None, :] & (ALPHA[ids] > 0) & (remain > 0.02) & (key != last)
        if new.any():
            al = ALPHA[ids] * new
            c = cols[ids].astype(float) * max(0.6, 1 - step * 0.012)
            out += (remain * al)[..., None] * c
            remain *= 1 - al
            last = np.where(new, key, last)
    out += remain[..., None] * 235
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8)).resize((len(tv), ny * s), Image.NEAREST)
    return img


def section(G, cols, axis, at, t0, t1, s=8, y0=62, y1=90):
    cell = local_sampler(G)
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


def perspective(G, cols, cam, target, fov, w=640, h=400, maxd=220.0):
    """Pinhole camera in the building frame (a, b, metres above GB); voxel DDA with face shading."""
    nx, nz, ny = G.shape

    def to_grid(a, b, yr):
        e = L._O[0] + a * L._U[0] + b * L._V[0]
        n = L._O[1] + a * L._U[1] + b * L._V[1]
        return np.array([e - C.E0, L.GB + 1 + yr, C.N0 - n])      # (x, y, z) continuous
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
        al = ALPHA[ids] * ins
        hit = al > 0
        if hit.any():
            hi = idx[hit]
            shade = np.array([0.80, 1.0, 0.65])[face[hi]] * np.clip(1 - dist[hi] / 400, 0.6, 1)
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


def floor_slice(G, cols, y, s=5):
    """Horizontal cut at world y, in the building frame (a up, b right)."""
    cell = local_sampler(G)
    av = np.arange(70, -6, -1 / s)
    bv = np.arange(-6, 58, 1 / s)
    Aa, Bb = np.meshgrid(av, bv, indexing="ij")
    x, z, ok = cell(Aa, Bb)
    ids = G[x, z, y]
    img = cols[ids].copy()
    img[ALPHA[ids] == 0] = (250, 250, 250)
    below = G[x, z, y - 1]
    img[(ALPHA[ids] == 0) & (ALPHA[below] > 0)] = (cols[below[(ALPHA[ids] == 0) & (ALPHA[below] > 0)]] * 0.35 + 165).astype(np.uint8)
    img[~ok] = 255
    return Image.fromarray(img)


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
    cols = np.array([rgb_of(s) for s in states], np.uint8)
    set_alpha(states)
    top, topy = top_view(G, cols)
    plan = plan_view(G, cols, topy)
    plan = plan.resize((int(plan.width * top.height / plan.height), top.height), Image.NEAREST)
    sheet = Image.new("RGB", (top.width + plan.width + 10, top.height), "white")
    sheet.paste(top, (0, 0))
    sheet.paste(plan, (top.width + 10, 0))
    label(sheet, "top: north up (left) | building frame, a = along Naurunkatu up, b = along Melkinlaituri "
          "right (right)").save(C.WORK / f"naurunkatu1_top{tag}.png")
    views = [
        (("a", -8, 1, -2, 54, False), 26, "Melkinlaituri facade (from the south-east; left = Naurunkatu corner)"),
        (("b", -8, 1, -2, 69, True), 26, "Naurunkatu facade (from the south-west; left = Tongankuja end)"),
        (("a", 70, -1, -2, 42, True), 22, "Tongankuja side (from the north-west; left = north-east)"),
        (("a", 30, -1, 13, 54, True), 16, "courtyard -> Melkinlaituri wing, trees left out (left = north-east)"),
        (("b", 30, -1, 13, 68, False), 16, "courtyard -> Naurunkatu wing and Tongankuja wing (left = Melkinlaituri wing)"),
    ]
    stack([label(elevation(G, cols, v, depth=dp), t) for v, dp, t in views]).save(
        C.WORK / f"naurunkatu1_side{tag}.png")
    sl = [floor_slice(G, cols, L.GB + 1), floor_slice(G, cols, L.GB + 9)]
    sheet = Image.new("RGB", (sl[0].width * 2 + 10, sl[0].height), "white")
    sheet.paste(sl[0], (0, 0)); sheet.paste(sl[1], (sl[0].width + 10, 0))
    label(sheet, f"floor plans (building frame, a up, b right): ground floor y={L.GB + 1} | 3rd floor y={L.GB + 9}"
          ).save(C.WORK / f"naurunkatu1_floors{tag}.png")
    cams = [
        ((21.0, 44.0, 1.6), (50.0, 23.0, 7.0), 72, "courtyard, looking north-west, trees hidden (compare: listing photo 'pihalta')"),
        ((-22.0, 50.0, 1.6), (0.0, 30.0, 10.0), 62, "Melkinlaituri, looking up at stairwell A (balconies)"),
        ((50.0, -17.0, 1.6), (52.0, 0.0, 11.0), 62, "Naurunkatu, looking up (compare: listing photo 'naurunkadulta')"),
        ((-75.0, -35.0, 55.0), (30.0, 25.0, 5.0), 48, "aerial from the south-east over the sea (compare: brochure render)"),
    ]
    global ALPHA
    keep = ALPHA.copy()
    imgs = []
    for i, c in enumerate(cams):
        if i == 0:
            ALPHA = np.where([("leaves" in st or "_log" in st) for st in states], 0.0, keep)
        imgs.append(label(perspective(G, cols, *c[:3]), c[3]))
        ALPHA = keep
    stack(imgs).save(C.WORK / f"naurunkatu1_views{tag}.png")
    secs = [
        (("b", 40.3, -6, 62), "section b = 40.3 through stairwell A (Melkinlaituri wing, courtyard, bump)"),
        (("a", 48.3, -6, 30), "section a = 48.3 through stairwell C (Naurunkatu wing)"),
        (("a", 57.0, -6, 42), "section a = 57 through the Tongankuja wing maisonettes (left: Naurunkatu)"),
        (("a", 36.5, -6, 30), "section a = 36.5 through the gate passage"),
    ]
    stack([label(section(G, cols, *v), t) for v, t in secs]).save(C.WORK / f"naurunkatu1_section{tag}.png")


def main():
    t = time.time()
    if "--cached" in sys.argv:
        G, states = run_cached()
    else:
        G, states = run_tile(hook="--no-hook" not in sys.argv)
    render_all(G, states, "_generic" if "--no-hook" in sys.argv else "")
    print(f"done {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
