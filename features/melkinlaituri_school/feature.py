"""Melkinlaituri school and daycare: what building.toml cannot say (called by the Hitas engine as extra(ctx)).

  * arcade columns: round light columns (andesite wall posts) in front of the set-back ground floor
  * the sea horse in darker brick on the blank gym wall toward Naurunkuja (night render)
  * the sitting stair from the daycare yard up to the roof terrace on the podium T1, terrace furniture
  * rooftop plant boxes on the three-storey block
  * yard: climbing dome, adventure frame, carousel, fitness bars, swings, sandbox rim, play house,
    the 1.6 m fence round the daycare yard, trees, shrubs, benches and lamps (yard plan, Ahjo 2024)

Everything is placed from local frame coordinates (see building.toml), so it is the same in every tile.
Block states: all in out/palette.json or already used by the Hitas engine.
"""
import numpy as np

import landmark_hitas_common as H

AIR = 0
GB = 65
POST = H.LAMP_POST                                   # andesite wall post: the round arcade columns
FENCE0 = H.FENCE0
CHAIN = "chain[axis=y,waterlogged=false]"
SLAB = "spruce_slab[type=bottom,waterlogged=false]"
FENCE_EW = "spruce_fence[east={e},north=false,south=false,waterlogged=false,west={w}]"
STAIR_E = "stone_brick_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"
BENCH = "spruce_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"
SEAHORSE = "polished_andesite"

# arcades: (mass, side, column positions t)
ARCADES = [
    ("GYM", "a0", (4.5, 9.5)),
    ("N3", "a0", (20.0, 25.5, 31.0, 36.5, 42.0)),
    ("N3", "e3", (14.5, 20.0, 25.5, 31.0, 36.5)),
    ("T1", "e3", (49.0,)),
    ("S1", "e4", (84.5, 89.5, 99.5, 104.5, 114.5, 119.5)),
]
# sea horse on the Naurunkuja face of the gym, as seen from the street (left = larger a); rows top -> bottom
SEAHORSE_T = (8.5, 21.5)
SEAHORSE_ROWS = [
    "......XX.....",
    "XXXXXXXXX....",
    ".....XXXXX...",
    "......XXXXX..",
    "......XXXXXX.",
    ".......XXXXX.",
    "........XXX..",
    "......XX.XX..",
]
TREES = [(7, 58), (3, 66), (2.5, 60.5), (2.5, 70), (16, 74), (31, 58.5), (30, 73), (22, 84), (37, 80),
         (60, 71), (62, 82), (76, 80), (78, 91), (66, 95), (56, 98)]
SHRUBS = [(38.0, 69.0), (39.5, 70.5), (27.0, 92.0), (28.5, 93.5), (1.6, 52.0), (2.0, 56.0), (3.0, 74.0),
          (66.0, 64.0), (72.0, 75.0), (78.0, 86.0), (60.0, 102.0), (70.0, 99.0)]
BENCHES = [((14.0, 60.0), (0.0, -1.0)), ((34.0, 64.0), (-1.0, 0.0)), ((19.0, 80.5), (1.0, 0.0)),
           ((58.0, 78.0), (-1.0, 0.0)), ((66.0, 88.0), (1.0, 0.0))]
LAMPS = [(10.0, 54.5), (41.0, 63.0), (25.0, 79.0), (62.0, 96.0), (50.0, 86.0)]
# the daycare fence: school | daycare divider, then along Tulimaankatu to the daycare wing (gate gaps in metres)
DAYCARE_FENCE = [(45.6, 56.9), (43.6, 66.0), (44.0, 80.0), (47.0, 88.0), (48.6, 103.2), (50.5, 104.4), (84.3, 94.1)]
FENCE_GATES = (11.5, 40.0)


def _cell(ctx, a, b):
    x, z = ctx.grid(a, b)
    return (x, z) if ctx.inside(x, z) else None


def _edge_point(ctx, mass, side, t, inset):
    """Point on the facade line of (mass, side) at facade coordinate t, `inset` metres inside the mass."""
    e = H.edge_for(ctx, ctx.MI[mass], side, t)
    s = np.linspace(0.0, e["len"], 600)
    pts = e["p0"][None, :] + s[:, None] * e["dir"][None, :]
    tt = H.t_of(e, pts[:, 0], pts[:, 1])
    p = pts[int(np.argmin(np.abs(tt - t)))]
    return p - e["nrm"] * inset


def arcade_columns(ctx):
    post = ctx.bid(POST)
    for mass, side, ts in ARCADES:
        hs = ctx.LV[ctx.MI[mass]][1]
        for t in ts:
            c = _cell(ctx, *_edge_point(ctx, mass, side, t, 0.5))
            if c is None or not ctx.bld[c]:
                continue
            col = ctx.sub[c]
            for y in range(GB + 1, GB + hs):
                if col[y] == AIR:
                    col[y] = post


def seahorse(ctx):
    gym = ctx.MI["GYM"]
    wall = ctx.bid("calcite")
    blk = ctx.bid(SEAHORSE)
    t0, t1 = SEAHORSE_T
    w = len(SEAHORSE_ROWS[0])
    ytop = GB + ctx.LV[gym][-1] - 1                 # top row just under the roof slab
    for x, z in zip(*np.nonzero((ctx.mid == gym) & (ctx.B < 1.3))):
        t = float(ctx.A[x, z])
        if not t0 <= t < t1:
            continue
        cv = w - 1 - int((t - t0) / (t1 - t0) * w)  # seen from the street, larger a is on the left
        for r, row in enumerate(SEAHORSE_ROWS):
            y = ytop - r
            if row[cv] == "X" and ctx.sub[x, z, y] == wall:
                ctx.sub[x, z, y] = blk


def sitting_stair(ctx):
    """Wide sitting stair (two cells per rise) from the yard up to the terrace roof of T1, along world +x.
    Five rises reach the roof slab at GB + 5; the parapet is opened where the stair arrives."""
    sub = ctx.sub
    t1 = ctx.MI["T1"]
    top = GB + ctx.LV[t1][-1]
    st, full, fill = ctx.bid(STAIR_E), ctx.bid("smooth_stone"), ctx.bid("smooth_stone")
    c = _cell(ctx, 57.0, 57.0)
    if c is None:
        return
    xs, zs = c
    for dz in (-1, 0, 1):
        z = zs + dz
        xt = next((x for x in range(xs - 6, xs + 8) if ctx.inside(x, z) and ctx.bld[x, z] and ctx.mid[x, z] == t1),
                  None)
        if xt is None:
            continue
        cells = [(xt - 1 - k, z) for k in range(10)]
        if not all(ctx.inside(*p) and ctx.yard[p] for p in cells):
            continue
        for k, (x, zz) in enumerate(cells):
            j = 9 - k                                   # 0 = bottom (west end)
            h = GB + j // 2 + 1
            col = sub[x, zz]
            col[GB + 1:h] = fill
            col[h] = st if j % 2 == 0 else full
            col[h + 1:h + 5] = AIR
        sub[xt, z, top + 1:top + 3] = AIR             # open the parapet onto the terrace


def terrace(ctx):
    """Tables and benches on the T1 roof terrace, planters along the yard edge."""
    t1 = ctx.MI["T1"]
    y = GB + ctx.LV[t1][-1] + 1
    for a, b in ((39.0, 51.5), (44.0, 52.0), (50.5, 52.0)):
        c = _cell(ctx, a, b)
        if c is None or ctx.mid[c] != t1:
            continue
        x, z = c
        ctx.sub[x, z, y] = ctx.bid(FENCE0)
        for dx, f in ((-1, "east"), (1, "west")):
            if ctx.inside(x + dx, z) and ctx.mid[x + dx, z] == t1 and ctx.sub[x + dx, z, y] == AIR:
                ctx.sub[x + dx, z, y] = ctx.bid(BENCH.format(f=f))
    leaves = ctx.bid(H.LEAVES.format(k="azalea"))
    for a in np.arange(37.0, 56.0, 3.0):
        c = _cell(ctx, float(a), 54.2 + (a - 37.0) * 0.06)
        if c is not None and ctx.mid[c] == t1 and ctx.sub[c[0], c[1], y] == AIR:
            ctx.sub[c[0], c[1], y] = leaves


def roof_plant(ctx):
    for a, b in ((8.0, 43.0), (20.0, 45.0), (29.5, 46.5)):
        H.box(ctx, H.rect(a - 1.2, a + 1.2, b - 1.2, b + 1.2), GB + 14, GB + 15, "light_gray_concrete",
              only_yard=False)


# ------------------------------------------------------------------ yard
def _yput(ctx, x, z, y, state):
    if ctx.inside(x, z) and ctx.yard[x, z] and not ctx.bld[x, z]:
        ctx.sub[x, z, y] = ctx.bid(state)
        return True
    return False


def climbing_dome(ctx, a, b, r=3.2):
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    R = int(np.ceil(r))
    for dx in range(-R, R + 1):
        for dz in range(-R, R + 1):
            d = np.hypot(dx, dz)
            if d > r:
                continue
            hh = max(1, int(round(np.sqrt(max(r * r - d * d, 0.0)))))
            ys = range(GB + 1, GB + hh + 1) if d > r - 1.0 else (GB + hh,)
            for y in ys:
                if _yput(ctx, x0 + dx, z0 + dz, y, H.BARS0):
                    ctx.bars.append((x0 + dx, z0 + dz, y))


def adventure_frame(ctx, a, b):
    """Two decks on spruce posts joined by a bar bridge."""
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    for ox, h in ((0, 3), (5, 2)):
        for dx in (0, 1):
            for dz in (0, 1):
                _yput(ctx, x0 + ox + dx, z0 + dz, GB + h, "spruce_planks")
        for dx, dz in ((0, 0), (1, 1)):
            for y in range(GB + 1, GB + h):
                _yput(ctx, x0 + ox + dx, z0 + dz, y, FENCE0)
    for dx in (2, 3, 4):                               # bridge two cells wide, bar rails on both sides
        for dz in (0, 1):
            _yput(ctx, x0 + dx, z0 + dz, GB + 2, "spruce_planks")
        for dz in (-1, 2):
            if _yput(ctx, x0 + dx, z0 + dz, GB + 3, H.BARS0):
                ctx.bars.append((x0 + dx, z0 + dz, GB + 3))


def carousel(ctx, a, b):
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            _yput(ctx, x0 + dx, z0 + dz, GB + 1, H.SLAB_BOT)
    _yput(ctx, x0, z0, GB + 2, POST)


def fitness_bars(ctx, a, b):
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    for dz in (0, 3):
        for dx in (0, 3):
            for y in (GB + 1, GB + 2):
                _yput(ctx, x0 + dx, z0 + dz, y, POST)
        for dx in (1, 2):
            if _yput(ctx, x0 + dx, z0 + dz, GB + 2, H.BARS0):
                ctx.bars.append((x0 + dx, z0 + dz, GB + 2))


def swings(ctx, a, b):
    """A swing frame along world x: posts, a fence beam, two chains with seats."""
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    cells = [(x0 + dx, z0) for dx in range(5)]
    if not all(ctx.inside(*p) and ctx.yard[p] and not ctx.bld[p] for p in cells):
        return
    for dx in (0, 4):
        for y in range(GB + 1, GB + 4):
            _yput(ctx, x0 + dx, z0, y, FENCE0)
    for dx in range(5):
        _yput(ctx, x0 + dx, z0, GB + 4, FENCE_EW.format(e="true" if dx < 4 else "false",
                                                       w="true" if dx > 0 else "false"))
    for dx in (1, 3):
        _yput(ctx, x0 + dx, z0, GB + 3, CHAIN)
        _yput(ctx, x0 + dx, z0, GB + 2, SLAB)


def sandbox_rim(ctx, a0, a1, b0, b1):
    for x, z in zip(*np.nonzero(H.in_poly(ctx.A, ctx.B, H.rect(a0, a1, b0, b1)) & ctx.yard)):
        inner = H.in_poly(np.array([ctx.A[x, z]]), np.array([ctx.B[x, z]]), H.rect(a0 + 0.8, a1 - 0.8, b0 + 0.8, b1 - 0.8))[0]
        if not inner:
            ctx.sub[x, z, GB + 1] = ctx.bid(SLAB)


def play_house(ctx, a, b):
    c = _cell(ctx, a, b)
    if c is None:
        return
    x0, z0 = c
    for dx in (-1, 0, 1):
        for dz in (-1, 0, 1):
            edge = dx != 0 or dz != 0
            door = (dx, dz) == (0, 1)
            if edge and not door:
                for y in (GB + 1, GB + 2):
                    _yput(ctx, x0 + dx, z0 + dz, y, "spruce_planks")
            _yput(ctx, x0 + dx, z0 + dz, GB + 3, SLAB)


def fence(ctx, pts, gates=(), h=2):
    """Iron-bar fence along a local polyline, h blocks high, with 2 m gate gaps at the given distances."""
    pts = [np.array(p, float) for p in pts]
    seen = set()
    dist = 0.0
    for p, q in zip(pts[:-1], pts[1:]):
        L = float(np.linalg.norm(q - p))
        for s in np.arange(0.0, L, 0.25):
            if any(abs(dist + s - g) < 1.0 for g in gates):
                continue
            c = _cell(ctx, *(p + (q - p) * s / L))
            if c is None or c in seen:
                continue
            seen.add(c)
            for y in range(GB + 1, GB + 1 + h):
                if _yput(ctx, c[0], c[1], y, H.BARS0):
                    ctx.bars.append((c[0], c[1], y))
        dist += L


def yard(ctx):
    climbing_dome(ctx, 24.5, 63.4)
    adventure_frame(ctx, 26.0, 69.0)
    carousel(ctx, 19.5, 64.5)
    fitness_bars(ctx, 10.5, 74.0)
    swings(ctx, 31.0, 89.0)
    swings(ctx, 35.0, 95.0)
    sandbox_rim(ctx, 54.0, 57.6, 68.0, 71.6)
    play_house(ctx, 55.0, 90.0)
    swings(ctx, 68.0, 87.0)
    carousel(ctx, 49.0, 75.5)
    fence(ctx, DAYCARE_FENCE, FENCE_GATES)
    for i, (a, b) in enumerate(TREES):
        H.tree(ctx, a, b, i, hgt=6 + i % 3)
    for a, b in SHRUBS:
        H.shrub(ctx, a, b)
    for (a, b), (fa, fb) in BENCHES:
        H.bench(ctx, a, b, fa, fb, 3)
    for a, b in LAMPS:
        H.lamp(ctx, a, b)


def extra(ctx):
    arcade_columns(ctx)
    seahorse(ctx)
    sitting_stair(ctx)
    terrace(ctx)
    roof_plant(ctx)
    yard(ctx)
