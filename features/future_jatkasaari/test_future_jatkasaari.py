"""Test harness for future_jatkasaari.py (Jätkäsaari as planned, finished). Writes only to data/work/future/.

    python scripts/test_future_jatkasaari.py --generic   # build the two tiles holding Jätkäsaari with build.py's
                                                       # functions (write=False), hook OFF; cache the state right
                                                       # after park.build_park and the finished "before" crop
    python scripts/test_future_jatkasaari.py --full      # same two tiles, hook ON in the real order:
                                                       # park -> future hook -> trees (skip |= future_mask) -> landmarks
    python scripts/test_future_jatkasaari.py             # cached: hook + trees on the cached post-park state (fast)

build.build_tile is called with write=False: no regions, no grid_tile.npy / grid_park.npy, no reports.
build.py, park.py and landmarks.py are not edited; the hook is spliced in by wrapping park.build_park for the
duration of the run, exactly where build_tile will call it (after park, before trees).

Outputs (data/work/future/):
    cache_<tile>.npz           post-park state of the tile crop (G, ytop, dem, sea, label, roads, canopy, masks)
    before_<tile>.npz          generic result (trees + landmarks, no hook) of the crop, for the before image
    future_top.png             before | after top view of Jätkäsaari, north up
    future_views.png           perspective views
    future_elev.png            elevations (street fronts)
    future_report.json         the hook's report per tile
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import config as C                      # noqa: E402
from blocks import Palette, block_rgb   # noqa: E402

OUT = C.WORK / "future"
# tile cores holding Jätkäsaari (config.tiles()) and the crop (world x0, z0, x1, z1) kept from each tile grid.
# Every plot is whole in at least one crop; plots whole in both come out identical (seeded per plot / cell).
TILES = {
    "A": dict(core=(0, 512, 1024, 1536), crop=(100, 540, 1216, 1728)),
    "B": dict(core=(0, 1536, 1024, 2560), crop=(100, 1344, 1216, 1900)),
}
ROI = (150, 540, 1010, 1850)            # review area (world)

EXTRA = {"glass": (150, 175, 190), "light": (0, 0, 0), "oak_door": (160, 120, 60), "ladder": (130, 100, 60),
         "iron_bars": (70, 70, 75), "lantern": (220, 170, 80), "short_grass": (98, 140, 62),
         "spruce_fence": (114, 84, 48), "smooth_stone_slab": (175, 175, 175), "white_wool": (234, 236, 237),
         "black_stained_glass": (40, 44, 52), "deepslate_bricks": (72, 72, 74), "chain": (60, 60, 70),
         "stone_brick_stairs": (122, 121, 122), "smooth_quartz_stairs": (236, 230, 223),
         "polished_deepslate_slab": (40, 45, 70), "nether_bricks": (60, 32, 34), "red_concrete": (142, 33, 33),
         "blue_concrete": (44, 46, 143), "spruce_trapdoor": (114, 84, 48), "bamboo_mosaic": (190, 170, 80),
         "dark_oak_slab": (66, 43, 20), "oak_slab": (162, 130, 78), "lime_concrete": (94, 169, 24),
         "pink_terracotta": (162, 78, 79), "purple_terracotta": (118, 70, 86), "mangrove_planks": (118, 54, 49),
         "copper_block": (192, 107, 79), "weathered_copper": (108, 153, 110), "oxidized_copper": (82, 162, 132),
         "exposed_copper": (161, 125, 103), "white_glazed_terracotta": (188, 212, 203),
         "light_blue_stained_glass": (102, 153, 216), "cyan_stained_glass": (76, 127, 153),
         "mud": (60, 57, 61), "rooted_dirt": (144, 103, 76), "hay_block": (166, 136, 38),
         "azure_bluet": (150, 160, 120), "allium": (150, 110, 170), "pink_tulip": (190, 140, 160),
         "fern": (80, 120, 50), "oxeye_daisy": (190, 195, 170), "cornflower": (90, 110, 180),
         "dandelion": (190, 180, 60), "poppy": (170, 50, 40), "podzol": (92, 63, 24), "cobblestone": (122, 122, 122),
         "cherry_log": (55, 33, 44), "cherry_leaves": (228, 172, 196), "cauldron": (70, 70, 72),
         "oak_fence": (160, 130, 80), "dark_oak_fence": (66, 43, 20)}


def rgb_of(state):
    name = state.split(":")[-1].split("[")[0]
    return EXTRA.get(name) or block_rgb(state)


# ------------------------------------------------------------------ tile runs
def run_tiles(hook):
    import build
    import park
    if hook:
        import future_jatkasaari as F
    OUT.mkdir(parents=True, exist_ok=True)
    reports = {}
    orig_terrain, orig_render, orig_park = build.build_terrain, build.render_top, park.build_park
    st = {}

    def terrain(*a, **k):
        ytop, roads = orig_terrain(*a, **k)
        st["roads"] = roads
        return ytop, roads

    def park_hook(ctx):
        park_mask = orig_park(ctx)
        x0, z0, x1, z1 = st["crop_g"]
        G = ctx["G"]
        if not hook:
            np.savez_compressed(
                OUT / f"cache_{st['tile']}.npz", G=G[x0:x1, z0:z1], ytop=ctx["ytop"][x0:x1, z0:z1],
                dem=ctx["dem"][x0:x1, z0:z1], sea=ctx["sea"][x0:x1, z0:z1], label=ctx["label"][x0:x1, z0:z1],
                roads=st["roads"][x0:x1, z0:z1], canopy=build._GLOBAL_CANOPY["h"][x0:x1, z0:z1],
                park=park_mask[x0:x1, z0:z1], deck=ctx["deck"][x0:x1, z0:z1],
                states=np.array(build.P.states), origin=np.array(st["crop"][:2]))
            print("  cached post-park state", flush=True)
            return park_mask
        t = time.time()
        rep = F.build_future_jatkasaari(ctx)
        print(f"  future hook {time.time() - t:.1f}s:", {k: v for k, v in rep.items() if k != "plots"}, flush=True)
        reports[st["tile"]] = rep
        # what the build owner does with the masks: trees skip future cells, label covers new buildings
        ctx["label"][ctx["future_label"] > 0] = 1 << 30
        return park_mask | ctx["future_mask"]

    def render(G):
        x0, z0, x1, z1 = st["crop_g"]
        st["out"][st["tile"]] = (G[x0:x1, z0:z1].copy(), list(build.P.states))
        return orig_render(G)

    build.build_terrain, build.render_top, park.build_park = terrain, render, park_hook
    st["out"] = {}
    # overlap check: what the Hitas landmark hooks (run after ours) change in cells this module built
    import importlib
    from scipy import ndimage
    hitas_orig = {}
    st["overlap"] = {}

    def hitas_wrap(modname, fname):
        mod = importlib.import_module(modname)
        orig = getattr(mod, fname)
        hitas_orig[(mod, fname)] = orig

        def run(ctx):
            G = ctx["G"]
            fm, fl = ctx.get("future_mask"), ctx.get("future_label")
            if fm is None:
                return orig(ctx)
            before = G.copy()
            r = orig(ctx)
            ch = (G != before).any(axis=2)
            _, _, zone = F._hitas_masks(*fm.shape, zone=True)
            cx0, cz0, cx1, cz1 = st["core_g"]
            core = np.zeros_like(fm)
            core[cx0:cx1, cz0:cz1] = True
            o = st["overlap"].setdefault(st["tile"], {})
            # what our changed cells in the declared area were: paving (street blocks on top) or something else
            names = np.array([x.split(":")[-1].split("[")[0] for x in ctx["P"].states])
            yt = ctx["ytop"]
            xs_, zs_ = np.nonzero(ch & fm & (fl == 0))
            tops = names[before[xs_, zs_, np.clip(yt[xs_, zs_], 0, 255)]] if len(xs_) else np.array([])
            paving = int(np.isin(tops, ["stone_bricks", "polished_andesite"]).sum())
            # steps: ground surface (top solid block below y 80, no buildings) next to the declared area
            ring = ndimage.binary_dilation(zone, iterations=4) & ~ndimage.binary_erosion(zone, iterations=4)
            ring &= (fl == 0) & (ctx["label"] == 0)
            ground = np.isin(names, ["stone_bricks", "polished_andesite", "grass_block", "dirt", "stone", "sand",
                                     "gray_concrete", "light_gray_concrete_powder", "smooth_stone", "polished_diorite",
                                     "andesite", "tuff", "gravel", "packed_mud", "moss_block", "light_gray_concrete",
                                     "cobblestone", "podzol", "dirt_path", "red_concrete", "gray_concrete_powder"])
            sol = ground[G[:, :, :80]]
            surf = 79 - np.argmax(sol[:, :, ::-1], axis=2)
            steps = 0
            for ax in (0, 1):
                d = np.abs(surf - np.roll(surf, -1, axis=ax))
                both = ring & np.roll(ring, -1, axis=ax)
                steps += int(((d > 1) & both).sum())
            o[fname] = dict(changed_cells=int(ch.sum()),
                            our_buildings=int((ch & (fl > 0)).sum()),
                            our_cells_in_declared_area=int((ch & fm & (fl == 0) & zone).sum()),
                            our_cells_outside_declared_area=int((ch & fm & (fl == 0) & ~zone).sum()),
                            our_cells_outside_in_core=int((ch & fm & ~zone & core).sum()),
                            of_which_paving=paving, steps_over_1_block_at_area_edge=steps)
            del before
            return r
        setattr(mod, fname, run)

    if hook:
        for mn, fn in (("landmark_hitas_aruba", "build_aruba"), ("landmark_hitas_atolli", "build_atolli"),
                       ("landmark_hitas_ahdinlaituri", "build_ahdinlaituri")):
            hitas_wrap(mn, fn)
    try:
        build.load_global()
        build.osm_all()
        ox, oz = build._canvas_origin()
        big = np.zeros((C.BOX_Z1 - oz + 1024, C.BOX_X1 - ox + 1024, 3), np.uint8)
        for name, t in TILES.items():
            core = t["core"]
            assert core in C.tiles(), core
            gx0, gz0 = core[0] - C.MARGIN, core[1] - C.MARGIN
            cx0, cz0, cx1, cz1 = t["crop"]
            st.update(tile=name, crop=t["crop"], crop_g=(cx0 - gx0, cz0 - gz0, cx1 - gx0, cz1 - gz0),
                      core_g=(core[0] - gx0, core[1] - gz0, core[2] - gx0, core[3] - gz0))
            print("tile", name, core, flush=True)
            build.build_tile(core, False, big, [], [])          # write=False: no regions, no grid files
    finally:
        build.build_terrain, build.render_top, park.build_park = orig_terrain, orig_render, orig_park
        for (mod, fname), orig in hitas_orig.items():
            setattr(mod, fname, orig)
    if not hook:
        for name, (G, states) in st["out"].items():
            np.savez_compressed(OUT / f"before_{name}.npz", G=G, states=np.array(states),
                                origin=np.array(TILES[name]["crop"][:2]))
    if hook:
        print("Hitas overlap:", json.dumps(st["overlap"]), flush=True)
        for n, o in st["overlap"].items():
            reports.setdefault(n, {})["hitas_overlap"] = o
    return st["out"], reports


def run_cached(hook=True):
    """Hook + trees on the cached post-park state of each crop (no landmarks: they only touch their own sites)."""
    import build
    import future_jatkasaari as F
    out, reports = {}, {}
    build.osm_all()
    for name, t in TILES.items():
        d = np.load(OUT / f"cache_{name}.npz")
        G = d["G"].copy()
        P = build.P
        P.states = [str(s) for s in d["states"]]
        P.index = {s: i for i, s in enumerate(P.states)}
        ox, oz = (int(v) for v in d["origin"])
        build.W, build.D = G.shape[:2]
        C.set_grid(ox, oz)
        ytop, sea, label = d["ytop"].copy(), d["sea"].copy(), d["label"].copy()
        osm = build.osm_elements()
        ctx = dict(G=G, P=P, ytop=ytop, dem=d["dem"], sea=sea, label=label, deck=d["deck"],
                   rasterize=build.rasterize, osm=osm, osm_line=build.osm_line, place_tree=build.place_tree)
        skip = d["park"].copy()
        if hook:
            t0 = time.time()
            rep = F.build_future_jatkasaari(ctx)
            print(name, f"hook {time.time() - t0:.1f}s", {k: v for k, v in rep.items() if k != "plots"}, flush=True)
            reports[name] = rep
            label[ctx["future_label"] > 0] = 1 << 30
            skip |= ctx["future_mask"]
        build._GLOBAL_CANOPY["h"] = d["canopy"]
        build.build_trees(G, ytop, osm, sea, label, d["roads"], skip=skip)
        out[name] = (G, list(P.states))
    return out, reports


def consistency(out, reps):
    """Plots and parks that straddle the tile seam (z = 1536) are written half by each tile, so both tiles must
    build them identically: block names compared over the part of the plot/park bbox within 40 m of the seam."""
    if len(reps) < 2:
        return {}
    (na, ra), (nb, rb) = list(reps.items())[:2]
    seam = TILES[nb]["core"][1]
    pa = {p.get("plot") or p.get("unit"): p for p in ra["plots"] + ra["parks"] if "world_bbox" in p}
    res = {}
    for p in rb["plots"] + rb["parks"]:
        q = pa.get(p.get("plot") or p.get("unit"))
        if not q or "world_bbox" not in p:
            continue
        x0, z0, x1, z1 = p["world_bbox"]
        if not z0 < seam <= z1:
            continue
        z0, z1 = max(z0, seam - 40), min(z1, seam + 40)
        sub = []
        for n in (na, nb):
            G, st = out[n]
            ox, oz = TILES[n]["crop"][:2]
            names = np.array(st)
            sub.append(names[G[x0 - ox:x1 + 1 - ox, z0 - oz:z1 + 1 - oz]])
        if sub[0].shape != sub[1].shape:
            res[p.get("plot") or p.get("unit")] = "outside crop"
            continue
        diff = int((sub[0] != sub[1]).sum())
        res[p.get("plot") or p.get("unit")] = diff
    return res


def stitch(parts):
    """Core parts of the tile crops -> one ROI array [x, z, y] with a common palette."""
    states = []
    index = {}
    x0, z0, x1, z1 = ROI
    big = np.zeros((x1 - x0, z1 - z0, 256), np.uint8)
    for name, (G, st) in parts.items():
        remap = np.zeros(256, np.uint8)
        for i, s in enumerate(st):
            if s not in index:
                index[s] = len(states)
                states.append(s)
            remap[i] = index[s]
        cx0, cz0, cx1, cz1 = TILES[name]["core"]
        ox, oz = TILES[name]["crop"][:2]
        ax0, az0 = max(cx0, x0), max(cz0, z0)
        ax1, az1 = min(cx1, x1, ox + G.shape[0]), min(cz1, z1, oz + G.shape[1])
        if ax1 <= ax0 or az1 <= az0:
            continue
        big[ax0 - x0:ax1 - x0, az0 - z0:az1 - z0] = remap[G[ax0 - ox:ax1 - ox, az0 - oz:az1 - oz]]
    assert len(states) <= 256
    return big, states


# ------------------------------------------------------------------ rendering
SEE = {"air": 0.0, "light": 0.0, "glass": 0.7, "iron_bars": 0.4, "spruce_fence": 0.5, "andesite_wall": 0.5,
       "lantern": 0.6, "oak_fence": 0.5, "dark_oak_fence": 0.5, "chain": 0.3, "short_grass": 0.25, "fern": 0.25,
       "allium": 0.3, "cornflower": 0.3, "oxeye_daisy": 0.3, "azure_bluet": 0.3, "pink_tulip": 0.3,
       "dandelion": 0.3, "poppy": 0.3}


def cols_alpha(states):
    cols = np.array([rgb_of(s) for s in states], np.uint8)
    alpha = np.array([SEE.get(s.split(":")[-1].split("[")[0], 1.0) for s in states])
    return cols, alpha


def top_view(G, cols, alpha, scale=1):
    H = G.shape[2]
    nonair = alpha[G] > 0.5
    topy = H - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = cols[ids].astype(float)
    t = topy.astype(float)
    shade = (0.62 + 0.5 * (t - 64) / 40).clip(0.55, 1.35)[..., None]
    # shadows: cells lower than something 1..12 blocks to the south-west get darker; edges get a dark line
    sh = np.zeros_like(t)
    for k in range(1, 13):
        sh = np.maximum(sh, np.roll(np.roll(t, k, 0), -k, 1) - k - t)
    img *= shade * np.where(sh > 1, 0.7, 1.0)[..., None]
    edge = (np.abs(np.gradient(t, axis=0)) + np.abs(np.gradient(t, axis=1))) > 3
    img[edge] *= 0.6
    img = img.clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    return Image.fromarray(img).resize((G.shape[0] * scale, G.shape[1] * scale), Image.NEAREST)


def perspective(G, cols, alpha, cam, target, fov, w=900, h=500, maxd=700.0):
    """Pinhole camera, cam/target in world (x, y, z); voxel DDA with face shading."""
    nx, nz, ny = G.shape
    o = np.array([cam[0] - ROI[0], cam[1], cam[2] - ROI[1]], float)
    f = np.array([target[0] - ROI[0], target[1], target[2] - ROI[1]], float) - o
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
            shade = np.array([0.80, 1.0, 0.65])[face[hi]] * np.clip(1 - dist[hi] / 900, 0.6, 1)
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


def elevation(G, cols, alpha, axis, at, t0, t1, sign, y0=60, y1=140, depth=60, s=3):
    """Orthographic elevation: look along +/-x (axis 'x', t = z) or +/-z (axis 'z', t = x) from `at`."""
    ny = y1 - y0
    tv = np.arange(t0, t1)
    out = np.zeros((ny, len(tv), 3)); remain = np.ones((ny, len(tv)))
    ys = np.arange(y1 - 1, y0 - 1, -1)
    for k in range(depth):
        c = at + sign * k
        if axis == "x":
            xi, zi = np.full(len(tv), c - ROI[0]), tv - ROI[1]
        else:
            xi, zi = tv - ROI[0], np.full(len(tv), c - ROI[1])
        ok = (xi >= 0) & (xi < G.shape[0]) & (zi >= 0) & (zi < G.shape[1])
        ids = G[np.clip(xi, 0, G.shape[0] - 1)[None, :], np.clip(zi, 0, G.shape[1] - 1)[None, :], ys[:, None]]
        al = alpha[ids] * ok[None, :]
        out += (remain * al)[..., None] * cols[ids] * max(0.55, 1 - k * 0.008)
        remain *= 1 - al
    out += remain[..., None] * 235
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8))
    return img.resize((img.width * s, img.height * s), Image.NEAREST)


def label(img, text):
    out = Image.new("RGB", (img.width, img.height + 18), "white")
    out.paste(img, (0, 18))
    ImageDraw.Draw(out).text((4, 3), text, fill=(0, 0, 0))
    return out


def stack(imgs, gap=8, horizontal=False):
    if horizontal:
        out = Image.new("RGB", (sum(i.width + gap for i in imgs), max(i.height for i in imgs)), "white")
        x = 0
        for i in imgs:
            out.paste(i, (x, 0)); x += i.width + gap
        return out
    out = Image.new("RGB", (max(i.width for i in imgs), sum(i.height + gap for i in imgs)), "white")
    y = 0
    for i in imgs:
        out.paste(i, (0, y)); y += i.height + gap
    return out


def grid_lines(img, scale=1):
    dr = ImageDraw.Draw(img)
    for x in range((ROI[0] // 100 + 1) * 100, ROI[2], 100):
        dr.line([((x - ROI[0]) * scale, 0), ((x - ROI[0]) * scale, 6)], fill=(255, 0, 0))
        dr.text(((x - ROI[0]) * scale + 2, 2), str(x), fill=(255, 255, 0))
    for z in range((ROI[1] // 100 + 1) * 100, ROI[3], 100):
        dr.line([(0, (z - ROI[1]) * scale), (6, (z - ROI[1]) * scale)], fill=(255, 0, 0))
        dr.text((2, (z - ROI[1]) * scale + 2), str(z), fill=(255, 255, 0))
    return img


def render_all(after, before=None):
    G, states = after
    cols, alpha = cols_alpha(states)
    top_a = grid_lines(top_view(G, cols, alpha))
    if before is not None:
        Gb, sb = before
        cb, ab = cols_alpha(sb)
        top_b = grid_lines(top_view(Gb, cb, ab))
        stack([label(top_b, "BEFORE: generic world (2026 data)"),
               label(top_a, "AFTER: future_jatkasaari hook (planned, finished)")], horizontal=True
              ).save(OUT / "future_top.png")
    else:
        label(top_a, "AFTER: future_jatkasaari hook").save(OUT / "future_top.png")
    top_a.save(OUT / "future_top_after.png")
    cams = [
        ((140.0, 150.0, 1960.0), (480.0, 70.0, 1450.0), 60, "aerial from the south-west over Melkinlaituri and Neptunuksenpuisto"),
        ((60.0, 120.0, 900.0), (400.0, 70.0, 1200.0), 60, "aerial from the north-west: Saukonlaituri, the canal island, Keskuskortteli"),
        ((1060.0, 140.0, 1760.0), (850.0, 80.0, 1500.0), 62, "aerial from the south-east: Ahdinallas blocks (Royal Arena plan, uncertain)"),
        ((560.0, 66.5, 1075.0), (630.0, 100.0, 940.0), 70, "street: Atlantinkatu looking north-east at the Keskuskortteli towers"),
        ((392.0, 66.5, 1452.0), (470.0, 72.0, 1580.0), 70, "street: Tulimaankatu looking south, Melkinlaituri blocks"),
        ((470.0, 66.0, 1785.0), (380.0, 68.0, 1650.0), 70, "Neptunuksenpuisto shore promenade looking north-west"),
        ((520.0, 170.0, 1100.0), (620.0, 70.0, 920.0), 55, "aerial from the south: Keskuskortteli, Saukonkatu 20062, Atlantinkatu 20833/20834"),
        ((300.0, 95.0, 1330.0), (390.0, 66.0, 1270.0), 60, "low aerial: Saukonkanava south blocks 20073, courtyard"),
    ]
    nonair = alpha[G] > 0.5

    def eye(c):
        x, y, z = c
        if y > 80:
            return c
        col = nonair[int(x) - ROI[0], int(z) - ROI[1]]
        top = len(col) - 1 - int(np.argmax(col[::-1]))
        return (x, top + 2.7, z)
    stack([label(perspective(G, cols, alpha, eye(c[0]), *c[1:3]), c[3]) for c in cams]).save(OUT / "future_views.png")
    els = [
        ("z", 1500, 160, 640, -1, "elevation looking north from z=1500 (Melkinlaituri north edge, Kiribatinkatu, Tulimaankatu)"),
        ("x", 600, 820, 1060, -1, "elevation looking east... from x=600 back to west (Keskuskortteli, Saukonkatu side)"),
        ("x", 230, 1000, 1500, 1, "elevation looking east from x=230 (canal island A blocks, Saukonlaituri)"),
    ]
    stack([label(elevation(G, cols, alpha, a, at, t0, t1, sg), txt) for a, at, t0, t1, sg, txt in els]
          ).save(OUT / "future_elev.png")


def new_states(states):
    have = set(json.load(open(C.OUT / "palette.json", encoding="utf-8"))["states"])
    return [s for s in states if s not in have]


def main():
    t = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    if "--generic" in sys.argv:
        out, _ = run_tiles(hook=False)
        G, st = stitch(out)
        cols, alpha = cols_alpha(st)
        grid_lines(top_view(G, cols, alpha)).save(OUT / "future_top_before.png")
        print(f"done {time.time() - t:.0f}s")
        return
    if "--full" in sys.argv:
        out, reps = run_tiles(hook=True)
    else:
        out, reps = run_cached(hook="--no-hook" not in sys.argv)
    cons = consistency(out, reps)
    print("tile consistency (differing blocks per plot built in both tiles):", cons)
    after = stitch(out)
    before = None
    if all((OUT / f"before_{n}.npz").exists() for n in TILES):
        parts = {}
        for n in TILES:
            d = np.load(OUT / f"before_{n}.npz")
            parts[n] = (d["G"], [str(s) for s in d["states"]])
        before = stitch(parts)
    render_all(after, before)
    allst = sorted({s for _, st in out.values() for s in st})
    rep = dict(tiles=reps, new_states=new_states(allst), consistency=cons)
    json.dump(rep, open(OUT / "future_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1,
              default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
    print("new block states vs out/palette.json:", rep["new_states"])
    print(f"done {time.time() - t:.0f}s")


if __name__ == "__main__":
    main()
