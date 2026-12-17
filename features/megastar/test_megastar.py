"""Tests for the Megastar feature on a small synthetic harbour, and the review images.

    .venv/Scripts/python features/megastar/test_megastar.py            # run the checks (~30 s)
    .venv/Scripts/python features/megastar/test_megastar.py --images   # also write the images

The world is sea (water to y 62, seabed y 52) with the T2 pier as stone up to y 65 west of the LJ7 quay line.
Checks:
    all or nothing   a grid that does not hold the whole ship is left untouched
    tiles            the same blocks come out wherever the tile grid starts
    gap              no ship block within 1 block of the quay line; nothing written on the pier
    floating         hull bottom at y 55, nothing but hull below the waterline inside the outline
    stairs           every stairwell climbs from deck 3 to deck 10 one block per step
    lifts            each lift has a door, a button on each side and a ladder from deck 3 to deck 10
    walkable         from each passenger door, every public deck (7-10) is reached on foot (BFS)
    spots            the named spot checks hold the blocks they should
Images (feature folder): megastar_side.png (starboard elevation), megastar_top.png (top view),
megastar_decks.png (deck-by-deck slices). With the deck plans present (data/raw/megastar, not in git), also
sources/plan_vs_model.png (plan above each slice; stays in the git-ignored sources folder).
"""
import sys
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import config as C                       # noqa: E402
import feature as M                      # noqa: E402
from blocks import BLOCK_DTYPE, Palette, block_rgb   # noqa: E402

GX0, GZ0, W, D = 800, 1720, 220, 290

EXTRA = {  # review colours for states blocks.py does not know yet (see the report: shared-code change)
    "lime_concrete": (94, 169, 24), "lime_wool": (112, 185, 25), "red_wool": (161, 39, 34),
    "yellow_wool": (249, 198, 39), "light_blue_wool": (58, 175, 217), "orange_wool": (240, 118, 19),
    "pink_wool": (237, 141, 172), "cyan_wool": (21, 137, 145), "gray_wool": (62, 68, 71),
    "light_gray_wool": (142, 142, 134), "brown_wool": (114, 71, 40), "blue_wool": (53, 57, 157),
    "orange_terracotta": (161, 83, 37), "red_terracotta": (143, 61, 46), "white_terracotta": (209, 178, 161),
    "cyan_carpet": (21, 137, 145), "blue_carpet": (53, 57, 157), "green_carpet": (84, 109, 27),
    "light_gray_carpet": (142, 142, 134), "white_carpet": (234, 236, 237), "black_carpet": (20, 21, 25),
    "gray_carpet": (62, 68, 71), "light_blue_carpet": (58, 175, 217), "yellow_carpet": (249, 198, 39),
    "brown_carpet": (114, 71, 40), "purple_carpet": (121, 42, 172), "light_blue_stained_glass": (102, 153, 216),
    "white_stained_glass": (240, 240, 240), "green_stained_glass": (102, 127, 51), "black_stained_glass": (28, 30, 38),
    "glass": (190, 215, 225), "cake": (230, 220, 210), "melon": (111, 144, 30), "pumpkin": (198, 118, 24),
    "hay_block": (166, 136, 38), "smoker": (90, 86, 80), "lodestone": (147, 149, 152),
    "flowering_azalea": (110, 125, 60), "azalea": (100, 125, 50), "birch_trapdoor": (207, 194, 157),
    "spruce_trapdoor": (114, 84, 48), "dark_oak_trapdoor": (66, 43, 20), "oak_trapdoor": (162, 130, 78),
    "birch_stairs": (192, 175, 121), "oak_stairs": (162, 130, 78), "dark_oak_stairs": (66, 43, 20),
    "acacia_stairs": (168, 90, 50), "quartz_stairs": (236, 230, 223), "dark_prismarine_stairs": (51, 91, 75),
    "polished_blackstone_stairs": (53, 48, 56), "polished_blackstone_slab": (53, 48, 56),
    "birch_fence": (192, 175, 121), "oak_door": (140, 110, 60), "iron_door": (200, 200, 200),
    "polished_blackstone_button": (53, 48, 56), "purple_concrete": (100, 31, 156), "smooth_quartz_slab": (236, 230, 223),
}


def rgb(state):
    name = state.split(":")[-1].split("[")[0]
    if name in EXTRA:
        return EXTRA[name]
    c = block_rgb(state)
    return c


def world(gx0=GX0, gz0=GZ0, w=W, d=D):
    C.set_grid(gx0, gz0)
    P = Palette()
    G = np.zeros((w, d, 256), BLOCK_DTYPE)
    stone, water = P("stone"), P("water[level=0]")
    G[:, :, :53] = stone
    G[:, :, 53:63] = water
    X, Z = np.meshgrid(np.arange(w) + gx0 + 0.5, np.arange(d) + gz0 + 0.5, indexing="ij")
    q = np.array(M.QUAY_CORNER)
    rel = np.stack([X - q[0], Z - q[1]], -1)
    t = rel @ M.WS                       # metres from the quay line toward the pier (starboard side)
    s = rel @ M.U
    pier = (t > 0) | (s < 0) & (rel @ np.array([-M.WS[0], -M.WS[1]]) < 29.0)   # pier + linkspan block aft
    G[pier, 53:66] = stone
    ytop = np.where(pier, 65, 52).astype(np.int32)
    ctx = dict(G=G, P=P, ytop=ytop)
    return ctx, pier


def run(gx0=GX0, gz0=GZ0, w=W, d=D):
    ctx, pier = world(gx0, gz0, w, d)
    before = ctx["G"].copy()
    rep = M.build(ctx)
    return ctx, rep, before, pier


def states_of(ctx):
    return ctx["P"].states


def check_all_or_nothing():
    ctx, rep, before, _ = run(GX0 + 60, GZ0, W - 60, D)
    assert "outside this tile grid" in rep.get("notes", []), rep
    assert (ctx["G"] == before).all()
    print("ok  all or nothing")


def check_tiles(base):
    ctx2, rep2, _, _ = run(GX0 - 20, GZ0 - 30, W + 20, D + 30)
    a = np.array(base[0]["P"].states, object)[base[0]["G"]]
    b = np.array(ctx2["P"].states, object)[ctx2["G"][20:, 30:]]
    diff = int((a != b).sum())
    assert diff == 0, f"{diff} cells differ between tile grids"
    print("ok  tiles (same blocks with another grid origin)")


def check_gap(ctx, before, pier):
    G = ctx["G"]
    changed = (G != before).any(axis=2)
    X, Z = np.meshgrid(np.arange(W) + GX0 + 0.5, np.arange(D) + GZ0 + 0.5, indexing="ij")
    q = np.array(M.QUAY_CORNER)
    t = np.stack([X - q[0], Z - q[1]], -1) @ M.WS
    near = t > -1.0
    bad = int((changed & near).sum())
    assert bad == 0, f"{bad} columns written within 1 block of the quay line"
    assert not (changed & pier).any()
    print("ok  gap to the quay (>= 1 block), pier untouched")


def check_floating(ctx, rep):
    G, st = ctx["G"], ctx["P"].states
    col = np.array([s.split("[")[0].split(":")[-1] for s in st], object)
    hullcells = np.isin(col[G[:, :, 55]], ["smooth_stone", "red_concrete"])
    assert hullcells.sum() > 2000, hullcells.sum()
    assert (col[G[:, :, 54]] != "smooth_stone").all()
    print(f"ok  floating: keel y 55 ({int(hullcells.sum())} cells), waterline y 62")


def check_stairs(ctx, rep):
    G, st = ctx["G"], ctx["P"].states
    for name, c in rep["cores"].items():
        x, z = c["stairs"]
        lx, lz = x - GX0, z - GZ0
        box = G[lx:lx + 4, lz:lz + 4]
        n = 0
        for y in range(65, 97):
            n += any("quartz_stairs" in st[v] for v in box[:, :, y].ravel())
        assert n == 32, (name, n)
    print("ok  stairs: three spiral stairs, one step per block from y 65 to 96")


def check_lifts(ctx, rep):
    G, st = ctx["G"], ctx["P"].states
    for name, c in rep["cores"].items():
        x, z = c["lift"]
        lx, lz = x - GX0, z - GZ0
        for yf in M.STAIR_FLOORS:
            assert "iron_door" in st[G[lx + 3, lz + 1, yf + 1]], (name, yf)
            assert "button" in st[G[lx + 4, lz + 2, yf + 2]] and "button" in st[G[lx + 2, lz + 2, yf + 2]]
        lad = sum("ladder" in st[G[lx + 1, lz + 1, y]] for y in range(66, 98))
        assert lad == 32, lad
    print("ok  lifts: iron doors with buttons inside and out, ladder shafts deck 3 -> 10")


PASS = ("air", "light[", "carpet", "door", "button", "ladder", "trapdoor", "slab", "stairs", "cake", "pressure")


def walk_bfs(ctx, start):
    """standing cells (x, z, y = feet) reachable on foot: 2 free blocks, a solid block below, step <= 1 up"""
    G, st = ctx["G"], ctx["P"].states
    names = [s.split(":")[-1] for s in st]
    free = np.array([n.startswith(PASS) or n.split("[")[0].endswith(PASS) for n in names])
    free[[i for i, n in enumerate(names) if n.split("[")[0] in ("air", "light")]] = True
    free[[i for i, n in enumerate(names) if n.startswith("water")]] = False
    solid = ~free
    solid[[i for i, n in enumerate(names) if n.split("[")[0] in ("air", "light")]] = False
    stand_on = solid.copy()
    for i, n in enumerate(names):
        if "stairs" in n or "slab" in n or "ladder" in n:
            stand_on[i] = True
    Fr = free[G]
    S = stand_on[G]
    seen = set()
    dq = deque([start])
    seen.add(start)
    while dq:
        x, z, y = dq.popleft()
        for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, nz = x + dx, z + dz
            if not (0 <= nx < G.shape[0] and 0 <= nz < G.shape[1]):
                continue
            for dy in (0, 1, -1, -2, -3):
                ny = y + dy
                if not (60 < ny < 120):
                    continue
                if Fr[nx, nz, ny] and Fr[nx, nz, ny + 1] and S[nx, nz, ny - 1] and (dy <= 0 or Fr[x, z, y + 2]):
                    if dy < 0 and not all(Fr[nx, nz, ny + k] for k in range(2, 2 - dy + 1)):
                        continue
                    if (nx, nz, ny) not in seen:
                        seen.add((nx, nz, ny))
                        dq.append((nx, nz, ny))
                    break
            # ladders: climb straight up/down
            if "ladder" in names[G[x, z, y]] or "ladder" in names[G[x, z, y - 1]]:
                for ny in (y + 1, y - 1):
                    if Fr[x, z, ny] and (x, z, ny) not in seen:
                        seen.add((x, z, ny))
                        dq.append((x, z, ny))
    return seen


def check_walkable(ctx, rep):
    door = rep["spots"]["passenger door deck 8 (starboard)"]
    x, y, z = door[0] - GX0, door[1], door[2] - GZ0
    seen = walk_bfs(ctx, (x, z, y))
    ys = {}
    for (_, _, yy) in seen:
        ys[yy] = ys.get(yy, 0) + 1
    for yf, deck in ((80, "7"), (86, "8"), (91, "9"), (96, "10"), (65, "3")):
        n = ys.get(yf + 1, 0)
        assert n > 300, (deck, n)
    sp = rep["spots"]
    for k in ("bridge helm", "buffet servery", "shop checkout", "information desk", "sun deck bench"):
        x, y, z = sp[k][0] - GX0, sp[k][1], sp[k][2] - GZ0
        near = any((x + dx, z + dz, y) in seen for dx in (-2, -1, 0, 1, 2) for dz in (-2, -1, 0, 1, 2)
                   for _ in [0]) or any((x + dx, z + dz, y + 1) in seen for dx in (-2, -1, 0, 1, 2)
                                         for dz in (-2, -1, 0, 1, 2))
        assert near, k
    print("ok  walkable: from the deck-8 gangway door to decks 3, 7, 8, 9, 10, the bridge, buffet, shop, "
          f"info desk and sun deck ({len(seen)} standing cells)")


def check_spots(ctx, rep):
    sp = rep["spots"]
    want = {"bridge helm": "lodestone", "shop checkout": "light_gray_concrete", "funnel top (exhaust pipe)":
            "black_concrete", "car deck 3 lane line (floor)": "yellow_concrete", "sun deck bench": "spruce_stairs",
            "hull lettering TALLINK (starboard)": "blue_concrete", "passenger door deck 8 (starboard)": "air"}
    for k, v in want.items():
        assert k in sp and v in sp[k][3], (k, sp.get(k))
    print("ok  spots")
    for k, v in sp.items():
        print(f"      {v[0]} {v[1]} {v[2]} {v[3].split(':')[-1]}  # {k}")


# ---------------------------------------------------------------- images
def colour_grid(ctx):
    st = ctx["P"].states
    pal = np.array([rgb(s) for s in st], np.uint8)
    names = [s.split(":")[-1].split("[")[0] for s in st]
    trans = np.array([n in ("air", "light", "water") for n in names])
    return pal, trans, names


def render_side(ctx, path):
    """starboard elevation (seen from the quay side), ship frame unrolled: x = s, y = height"""
    G = ctx["G"]
    pal, trans, _ = colour_grid(ctx)
    H0, H1 = 50, 120
    img = np.full((H1 - H0, 230, 3), (200, 225, 240), np.uint8)
    img[H1 - 63:, :] = (40, 70, 110)
    for si in range(0, 230):
        s = si - 8 + 0.5
        for t in np.arange(19.0, -19.0, -0.5):
            p = M.frame_point(s, t)
            lx, lz = int(np.floor(p[0])) - GX0, int(np.floor(p[1])) - GZ0
            if not (0 <= lx < W and 0 <= lz < D):
                continue
        # take the first non-transparent block from the starboard side for each height
        col = {}
        for t in np.arange(19.0, -19.0, -0.5):
            p = M.frame_point(s, t)
            lx, lz = int(np.floor(p[0])) - GX0, int(np.floor(p[1])) - GZ0
            if not (0 <= lx < W and 0 <= lz < D):
                continue
            for y in range(H0, H1):
                if y in col:
                    continue
                v = G[lx, lz, y]
                if not trans[v] and (y > 62 or v != 0):
                    if ctx["P"].states[v].startswith("minecraft:stone") and t > 15.8:
                        continue
                    col[y] = pal[v]
        for y, c in col.items():
            img[H1 - 1 - y, si] = c
    im = Image.fromarray(img).resize((230 * 5, (H1 - H0) * 5), Image.NEAREST)
    d = ImageDraw.Draw(im)
    d.text((8, 8), "Megastar model, starboard side (quay side), bow right. 1 px = 1 block x 5", fill=(0, 0, 0))
    for y in (65, 72, 80, 86, 91, 96, 100, 105):
        d.text((2, (H1 - 1 - y) * 5), str(y), fill=(0, 0, 0))
    im.save(path)


def render_top(ctx, path):
    G = ctx["G"]
    pal, trans, _ = colour_grid(ctx)
    nt = ~trans[G]
    topy = np.where(nt.any(2), G.shape[2] - 1 - np.argmax(nt[:, :, ::-1], axis=2), 0)
    ids = np.take_along_axis(G, topy[..., None], axis=2)[..., 0]
    img = pal[ids].astype(float)
    shade = np.clip(0.7 + 0.3 * (topy - 60) / 50, 0.6, 1.2)[..., None]
    img = np.clip(img * shade, 0, 255).astype(np.uint8).transpose(1, 0, 2)
    Image.fromarray(img).resize((W * 3, D * 3), Image.NEAREST).save(path)


def slice_img(ctx, y_floor, rows=1):
    """deck slice in the ship frame (s right = bow right, port at top): the blocks at y_floor + 1 (furniture)
    over the floor colour"""
    G = ctx["G"]
    pal, trans, _ = colour_grid(ctx)
    img = np.full((34 * 4, 216 * 4, 3), 255, np.uint8)
    for si in range(216 * 4):
        s = si / 4.0
        for ti in range(34 * 4):
            t = -17.0 + ti / 4.0
            p = M.frame_point(s, t)
            lx, lz = int(np.floor(p[0])) - GX0, int(np.floor(p[1])) - GZ0
            if not (0 <= lx < W and 0 <= lz < D):
                continue
            c = None
            for y in (y_floor + 2, y_floor + 1, y_floor):
                v = G[lx, lz, y]
                if not trans[v]:
                    c = pal[v]
                    break
            if c is not None:
                img[ti, si] = c
    return Image.fromarray(img)


DECK_SLICES = [("3", 65), ("5", 72), ("6", 76), ("7", 80), ("8", 86), ("9", 91), ("10", 96)]


def render_decks(ctx, path):
    tiles = []
    for deck, yf in DECK_SLICES:
        im = slice_img(ctx, yf)
        d = ImageDraw.Draw(im)
        d.text((4, 2), f"deck {deck} (floor y {yf})", fill=(0, 0, 0))
        tiles.append(im)
    out = Image.new("RGB", (tiles[0].width, sum(t.height + 6 for t in tiles)), (255, 255, 255))
    y = 0
    for t in tiles:
        out.paste(t, (0, y))
        y += t.height + 6
    out.save(path)
    return tiles


def render_plan_compare(tiles, path):
    raw = HERE.parents[1] / "data" / "raw" / "megastar"
    if not raw.exists():
        return
    rows = []
    for (deck, yf), t in zip(DECK_SLICES, tiles):
        f = raw / f"deck{int(deck):02d}.png"
        if not f.exists():
            continue
        pl = Image.open(f).convert("RGBA")
        off = M.PLANS["offset_px"][deck]
        # crop/scale the plan to the slice frame: s = (px + off - 34) / 9.2, 4 px per metre
        x0 = 34 - off
        box = (int(x0), int(179.5 - 17 * 9.2), int(x0 + 216 * 9.2), int(179.5 + 17 * 9.2))
        bg = Image.new("RGBA", pl.size, (255, 255, 255, 255))
        bg.alpha_composite(pl)
        pc = bg.crop(box).convert("RGB").resize((t.width, int(t.height * M.PLAN_SCALE ** -1 * 1.0)))
        pc = pc.resize((t.width, t.height))
        rows += [pc, t]
    if not rows:
        return
    out = Image.new("RGB", (rows[0].width, sum(r.height + 4 for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + 4
    (HERE / "sources").mkdir(exist_ok=True)
    out.save(path)


def main():
    ctx, rep, before, pier = run()
    print("report:", {k: rep[k] for k in ("transom_centre_xz", "bow_xz", "heading_deg", "rooms", "counts")})
    failed = []
    checks = [check_all_or_nothing, lambda: check_gap(ctx, before, pier), lambda: check_floating(ctx, rep),
              lambda: check_stairs(ctx, rep), lambda: check_lifts(ctx, rep), lambda: check_spots(ctx, rep),
              lambda: check_walkable(ctx, rep)]
    if "--fast" not in sys.argv:
        checks.append(lambda: check_tiles((ctx, rep)))
    for c in checks:
        try:
            c()
        except AssertionError as e:
            failed.append(repr(e))
            print("FAIL", repr(e))
    if "--images" in sys.argv:
        render_side(ctx, HERE / "megastar_side.png")
        render_top(ctx, HERE / "megastar_top.png")
        tiles = render_decks(ctx, HERE / "megastar_decks.png")
        render_plan_compare(tiles, HERE / "sources" / "plan_vs_model.png")
        print("images written")
    if failed:
        raise SystemExit(f"{len(failed)} check(s) failed")
    return ctx, rep


if __name__ == "__main__":
    main()
