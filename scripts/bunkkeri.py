"""Jätkäsaari swimming and sports centre on the Bunkkeri site (PES-Arkkitehdit, under construction 2026-29).

The old Bunkkeri warehouse (Länsisatamankuja 1) was demolished in 2024-26. It is not being converted, and no housing
towers go on top. This builds the new centre as it will look when finished (preliminary design 2025). Research notes:
data/raw/bunkkeri/bunkkeri_research.md.

- Footprint: the old Bunkkeri block fitted from the 2017 mesh (97.9 x 57.9 m, axis -5 deg from east), grown 2 m a side
  -> 102 x 62 m. The register no longer has the building, so nothing generic stands here to replace.
- Base (9 m): dark reclaimed brick (nether bricks) with tall narrow windows, a fully glazed SE corner (entrance and café).
  Inside: the pool hall in the west part (50 m 8-lane pool, diving pool and tower, teaching, children's, hot and cold pools)
  under timber beams. Changing rooms, saunas and the lobby are under the box.
- Roof courtyard on the pool hall: running-track loop, two meadow lawns, a fenced small ball court, outdoor gym, timber deck
  and a railing.
- Box (east 58 m, +9...+25): a glazed band at roof-court level, then an undulating white aluminium skin (ribs alternate in and out,
  out-ribs hang one block lower). Inside: the gym/group level (+9) and the 3-court ball hall (+14). Roof +24 with solar panels.
- Bunkkerinaukio: two round glass pavilions with green roofs, from the renders (position approximate).
"""
import numpy as np
from scipy import ndimage

# old Bunkkeri rectangle from the 2017 mesh (Minecraft x, z): NW, NE, SE, SW corners
OLD_RECT = [(1076.1, 1027.6), (1173.6, 1019.1), (1178.7, 1076.7), (1081.1, 1085.2)]
GROW = 2.0
A_BOX = 44            # box starts this many metres from the west end
H_BASE = 9            # base roof slab (roof court surface)
H_L2 = 14             # ball hall floor
H_ROOF = 24           # box roof
PAVILIONS = [((1143.0, 1104.0), 5.0), ((1156.0, 1109.0), 5.0)]   # Bunkkerinaukio, from renders


def _frame():
    A, B, C, D = (np.array(p) for p in OLD_RECT)
    u = (B - A) / np.linalg.norm(B - A)
    n = (D - A) / np.linalg.norm(D - A)
    L = np.linalg.norm(B - A) + 2 * GROW
    W = np.linalg.norm(D - A) + 2 * GROW
    O = A - GROW * u - GROW * n
    return O, u, n, round(L), round(W)


_OLD_RECT_W, _PAVILIONS_W = OLD_RECT, PAVILIONS      # world x, z (= the pilot grid)


def build_bunkkeri(ctx):
    # tiled build: shift the world-coordinate constants into the tile grid, and build only in a tile whose
    # grid holds the whole site (the core + 192 m margin of any tile touching it does)
    global OLD_RECT, PAVILIONS
    import config as C
    OLD_RECT = [(x - C.GX0, z - C.GZ0) for x, z in _OLD_RECT_W]
    PAVILIONS = [((x - C.GX0, z - C.GZ0), r) for (x, z), r in _PAVILIONS_W]
    name = "Jätkäsaari swimming and sports centre (Bunkkeri site)"
    G, P, ytop, dem = ctx["G"], ctx["P"], ctx["ytop"], ctx["dem"]
    Wg, Dg = G.shape[:2]
    xs_all = [p[0] for p in OLD_RECT] + [c[0] for c, _ in PAVILIONS]
    zs_all = [p[1] for p in OLD_RECT] + [c[1] for c, _ in PAVILIONS]
    if min(xs_all) < 20 or min(zs_all) < 20 or max(xs_all) > Wg - 20 or max(zs_all) > Dg - 20:
        return dict(name=name, notes=["outside this tile grid"])
    O, u, n, L, Wd = _frame()
    # local window
    x0, z0 = int(O[0] - 8), int(min(O[1], O[1] + L * u[1]) - 8)
    x1, z1 = int(O[0] + L * u[0] + Wd * abs(n[0]) + 9), int(O[1] + Wd * n[1] + 9)
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    rx, rz = X + 0.5 - O[0], Z + 0.5 - O[1]
    a, b = rx * u[0] + rz * u[1], rx * n[0] + rz * n[1]          # metres east / south from the NW corner
    F = (a >= 0) & (a < L) & (b >= 0) & (b < Wd)
    Bx = F & (a >= A_BOX)
    st4 = ndimage.generate_binary_structure(2, 1)
    edge = F & ~ndimage.binary_erosion(F, st4)
    bedge = Bx & ~ndimage.binary_erosion(Bx, st4)
    out1 = ndimage.binary_dilation(Bx, st4) & ~Bx
    fs = np.nonzero(F)
    # ground floor level = median street/plaza surface in a 2-4 m ring around the footprint
    ring = ndimage.binary_dilation(F, st4, iterations=4) & ~ndimage.binary_dilation(F, st4, iterations=1)
    y0 = max(int(np.median(ytop[X[ring], Z[ring]])), 63)

    # palette
    AIR = 0
    brick, frame = P("nether_bricks"), P("polished_blackstone")
    glass, light = P("glass"), P("light[level=15,waterlogged=false]")
    white, calc, quartz = P("white_concrete"), P("calcite"), P("smooth_quartz")
    water, stone = P("water[level=0]"), P("stone")
    andes, oak, birch, spruce = P("polished_andesite"), P("oak_planks"), P("birch_planks"), P("spruce_planks")
    black, roof_c, lblue = P("black_concrete"), P("gray_concrete"), P("light_blue_concrete")
    grass, tallg, turf, path = P("grass_block[snowy=false]"), P("short_grass"), P("green_concrete"), P("light_gray_concrete")
    solar = P("daylight_detector[inverted=false,power=0]")
    slab = P("smooth_stone_slab[type=bottom,waterlogged=false]")
    moss = P("moss_block")

    def facade_coord(i, j, box=False):
        """Coordinate along the facade (for N/S faces: a, for W/E faces: b) and the face name."""
        ai, bi = a[i, j], b[i, j]
        lo = A_BOX if box else 0
        d = {"N": abs(bi), "S": abs(Wd - bi), "W": abs(ai - lo), "E": abs(L - ai)}
        f = min(d, key=d.get)
        return (ai if f in "NS" else bi), f

    def bars_state(i, j, mask):
        nb = dict(east=(1, 0), west=(-1, 0), south=(0, 1), north=(0, -1))
        con = {k: (0 <= i + dx < mask.shape[0] and 0 <= j + dz < mask.shape[1] and mask[i + dx, j + dz])
               for k, (dx, dz) in nb.items()}
        return P("iron_bars[east=%s,north=%s,south=%s,waterlogged=false,west=%s]" % tuple(
            str(con[k]).lower() for k in ("east", "north", "south", "west")))

    # ---- clear the site and lay a foundation
    for i, j in zip(*fs):
        col = G[X[i, j], Z[i, j]]
        col[y0 - 6:y0] = stone
        col[y0] = andes
        col[y0 + 1:] = AIR
    rows = range(1, H_BASE)

    pool_hall = F & (a < A_BOX - 1)
    # ---- base interior: floors, roof slab, lights, pool-hall beams
    for i, j in zip(*fs):
        x, z, ai, bi = X[i, j], Z[i, j], a[i, j], b[i, j]
        col = G[x, z]
        col[y0 + H_BASE] = andes
        if pool_hall[i, j]:
            col[y0] = quartz
            if int(bi) % 6 == 0:
                col[y0 + H_BASE - 1] = birch                      # timber beams across the hall
            elif x % 5 == 2 and z % 5 == 2:
                col[y0 + H_BASE - 1] = light
        elif x % 6 == 3 and z % 6 == 3:
            col[y0 + H_BASE - 1] = light
        if A_BOX - 1 <= ai < A_BOX and not (28 <= bi < 31):    # timber-clad wall between pool hall and changing area
            col[y0 + 1:y0 + H_BASE] = birch

    # ---- pools (depth below the deck at y0)
    lanes = 8
    pools = [  # (a0, a1, b0, b1, depth, basin)
        (3, 24, 6, 56, 2, white),       # 50 m, 8 lanes
        (28, 40, 6, 18, 5, white),      # diving pool
        (28, 40, 23, 31, 1, lblue),     # teaching pool (adjustable depth)
        (29, 39, 36, 44, 1, lblue),     # children's pool
        (29, 33, 50, 54, 1, lblue),     # hot tub
        (35, 39, 50, 54, 1, lblue),     # cold pool
    ]
    for a0, a1, b0, b1, dep, basin in pools:
        m = F & (a >= a0) & (a < a1) & (b >= b0) & (b < b1)
        for i, j in zip(*np.nonzero(m)):
            col = G[X[i, j], Z[i, j]]
            col[y0 - dep + 1:y0 + 1] = water
            col[y0 - dep] = basin
            if dep == 2:
                lane_c = a0 + (a1 - a0) / lanes * (np.floor((a[i, j] - a0) / ((a1 - a0) / lanes)) + 0.5)
                if abs(a[i, j] - lane_c) < 0.5 and b0 + 2 <= b[i, j] < b1 - 2:
                    col[y0 - dep] = black
    # starting blocks on the north end of the 50 m pool
    for k in range(lanes):
        ac = 3 + (21 / lanes) * (k + 0.5)
        m = F & (abs(a - ac) < 0.5) & (b >= 5) & (b < 6)
        for i, j in zip(*np.nonzero(m)):
            G[X[i, j], Z[i, j], y0 + 1] = slab
    # diving tower: 3 m and 5 m platforms on the north side of the diving pool
    tower = F & (a >= 33) & (a < 39) & (b >= 2) & (b < 5)
    for i, j in zip(*np.nonzero(tower)):
        G[X[i, j], Z[i, j], y0 + 1:y0 + 6] = white
    for lo, hi, h in ((33, 36, 3), (36, 39, 5)):
        m = F & (a >= lo) & (a < hi) & (b >= 5) & (b < 8)
        for i, j in zip(*np.nonzero(m)):
            G[X[i, j], Z[i, j], y0 + h] = white
    m = F & (a >= 32) & (a < 33) & (b >= 3) & (b < 4)
    for i, j in zip(*np.nonzero(m)):
        G[X[i, j], Z[i, j], y0 + 1:y0 + 6] = P("ladder[facing=west,waterlogged=false]")

    # ---- ground floor under the box: changing rooms (north), saunas (south-west), lobby/café (east)
    for i, j in zip(*np.nonzero(F & (a >= A_BOX))):
        x, z, ai, bi = X[i, j], Z[i, j], a[i, j], b[i, j]
        col = G[x, z]
        wall = False
        if ai < 80 and 30 <= bi < 31 and int(ai) % 8 not in (3, 4):
            wall = True
        if bi < 30 and any(c <= ai < c + 1 for c in (56, 68, 80)) and not (14 <= bi < 16):
            wall = True
        if 31 <= bi < 42 and any(c <= ai < c + 1 for c in (52, 60, 68)):
            col[y0 + 1:y0 + 4] = spruce                          # saunas
        if 31 <= bi < 42 and 44 <= ai < 68:
            col[y0] = spruce
        if 41 <= bi < 42 and 44 <= ai < 68 and int(ai) % 8 not in (5, 6):
            col[y0 + 1:y0 + 4] = spruce
        if wall:
            col[y0 + 1:y0 + H_BASE] = white
        if 88 <= ai < 97 and 40 <= bi < 41:
            col[y0 + 1] = spruce                                 # reception desk

    # ---- base facades
    for i, j in zip(*np.nonzero(edge)):
        x, z = X[i, j], Z[i, j]
        col = G[x, z]
        s, f = facade_coord(i, j)
        k = int(np.floor(s))
        ai, bi = a[i, j], b[i, j]
        col[y0 + 1:y0 + H_BASE + 1] = brick
        lobby = (f == "S" and ai >= 84) or (f == "E" and bi >= 40)
        if lobby:
            if k % 4 != 0:
                col[y0 + 1:y0 + 7] = glass
                col[y0 + 7] = frame
        elif f == "N":
            if k % 6 in (2, 3):
                col[y0 + 1:y0 + 6] = glass
        elif ai >= A_BOX and f in "SE":
            if k % 4 in (1, 2):                                      # paired windows under the box
                col[y0 + 1:y0 + 6] = glass
                col[y0 + 6] = frame
        else:
            if k % 3 != 0:
                col[y0 + 1:y0 + 6] = glass
                col[y0 + 6] = frame
    # entrance doors on the south facade of the lobby
    doors = 0
    for i, j in zip(*np.nonzero(edge & (a >= 93) & (a < 96) & (b > Wd - 1.5))):
        col = G[X[i, j], Z[i, j]]
        col[y0 + 1] = P("oak_door[facing=south,half=lower,hinge=left,open=false,powered=false]")
        col[y0 + 2] = P("oak_door[facing=south,half=upper,hinge=left,open=false,powered=false]")
        col[y0 + 3:y0 + 7] = glass
        doors += 1

    # ---- roof courtyard on the pool hall
    court = F & (a < A_BOX)
    rail = edge & (a < A_BOX)
    ca, cb = (A_BOX - 6) / 2, Wd / 2                 # track loop centre
    for i, j in zip(*np.nonzero(court)):
        x, z, ai, bi = X[i, j], Z[i, j], a[i, j], b[i, j]
        col = G[x, z]
        if edge[i, j]:
            continue
        # rounded-rectangle track: 2 m wide, 4 m in from the parapet
        dx = max(abs(ai - ca) - (ca - 4 - 9), 0)
        dz = max(abs(bi - cb) - (cb - 4 - 9), 0)
        r = np.hypot(dx, dz)
        surf = andes
        if ai >= A_BOX - 6:
            surf = spruce                                            # timber deck in front of the glazed band
        elif 7 <= r < 9:
            surf = path                                              # running track
        elif r < 7:
            if bi < cb - 1 and abs(ai - ca) < 6 and bi > 9:
                surf = turf                                          # small fenced ball court
            elif bi > cb + 1 or bi < cb - 1:
                surf = grass
        col[y0 + H_BASE] = surf
        if surf == grass and (x * 7 + z * 13) % 3 == 0:
            col[y0 + H_BASE + 1] = tallg
    # court fence
    cmask = court & (np.abs(a - ca) < 6) & (b > 9) & (b < cb - 1)
    cfence = cmask & ~ndimage.binary_erosion(cmask, st4)
    for i, j in zip(*np.nonzero(cfence)):
        s = bars_state(i, j, cfence)
        G[X[i, j], Z[i, j], y0 + H_BASE + 1:y0 + H_BASE + 4] = s
    # outdoor gym equipment by the track
    for i, j in zip(*np.nonzero(court & (np.abs(b - (Wd - 10)) < 0.5) & (a > 6) & (a < 30))):
        if int(a[i, j]) % 4 == 0:
            G[X[i, j], Z[i, j], y0 + H_BASE + 1] = frame
    for i, j in zip(*np.nonzero(rail)):
        G[X[i, j], Z[i, j], y0 + H_BASE + 1] = bars_state(i, j, rail)

    # ---- box: floors, interior, glazed band, skin, roof
    for i, j in zip(*np.nonzero(Bx)):
        x, z, ai, bi = X[i, j], Z[i, j], a[i, j], b[i, j]
        col = G[x, z]
        if not bedge[i, j]:
            col[y0 + H_BASE] = oak
        if 70 <= ai < 100 and 4 <= bi < 28:
            col[y0 + H_BASE] = black                                 # gym floor
            if int(ai) % 3 == 0 and int(bi) % 4 == 0:
                col[y0 + H_BASE + 1] = frame                         # machines
        col[y0 + H_L2] = oak
        col[y0 + H_ROOF] = roof_c
        if x % 6 == 0 and z % 6 == 0:
            col[y0 + H_L2 - 1] = light
            col[y0 + H_ROOF - 1] = light
        # three basketball courts (28 x 15) across the hall
        for c0 in (47, 65, 83):
            if c0 <= ai < c0 + 15 and 17 <= bi < 45:
                on_line = (ai - c0 < 1 or c0 + 15 - ai <= 1 or bi - 17 < 1 or 45 - bi <= 1
                           or abs(bi - 31) < 0.5 or abs(np.hypot(ai - c0 - 7.5, bi - 31) - 1.8) < 0.5)
                if on_line:
                    col[y0 + H_L2] = white
        if not bedge[i, j]:
            # solar panels on the south half of the roof, vents at the west edge
            if bi > Wd / 2 + 1 and bi < Wd - 3 and ai > A_BOX + 3 and ai < L - 3 and int(bi) % 3 != 0:
                col[y0 + H_ROOF + 1] = solar
            if A_BOX + 3 <= ai < A_BOX + 4 and 5 <= bi < 25 and int(bi) % 4 == 0:
                col[y0 + H_ROOF + 1:y0 + H_ROOF + 3] = frame
    # baskets at both ends of each court
    for c0 in (47, 65, 83):
        for bb, bp in ((16.5, 15.5), (44.5, 45.5)):
            m = Bx & (np.abs(a - (c0 + 7.5)) < 1) & (np.abs(b - bb) < 0.5)
            for i, j in zip(*np.nonzero(m)):
                G[X[i, j], Z[i, j], y0 + H_L2 + 4:y0 + H_L2 + 6] = white
            m = Bx & (np.abs(a - (c0 + 7.5)) < 0.5) & (np.abs(b - bp) < 0.5)
            for i, j in zip(*np.nonzero(m)):
                G[X[i, j], Z[i, j], y0 + H_L2 + 1:y0 + H_L2 + 5] = P("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
    # glazed band and skin on the box edge
    for i, j in zip(*np.nonzero(bedge)):
        col = G[X[i, j], Z[i, j]]
        s, f = facade_coord(i, j, box=True)
        rib_out = int(np.floor(s)) % 3 != 2
        col[y0 + H_BASE + 1:y0 + 13] = glass
        if f == "W" and any(lo <= b[i, j] < lo + 2 for lo in (20, 40)):
            col[y0 + H_BASE + 1:y0 + H_BASE + 3] = AIR              # doors to the roof courtyard
        col[y0 + 13:y0 + H_ROOF + 2] = white if rib_out else calc
    for i, j in zip(*np.nonzero(out1 & (a >= A_BOX - 1.5) & (a < L + 1.5) & (b > -1.5) & (b < Wd + 1.5))):
        s, f = facade_coord(i, j, box=True)
        if int(np.floor(s)) % 3 != 2:
            G[X[i, j], Z[i, j], y0 + 12:y0 + H_ROOF + 2] = white

    # ---- ladder core (lobby -> gym level -> ball hall -> roof)
    m = F & (a >= 81) & (a < 82) & (b >= 31) & (b < 32)
    core = None
    for i, j in zip(*np.nonzero(m)):
        core = (X[i, j], Z[i, j])
    if core:
        x, z = core
        G[x, z, y0 + 1:y0 + H_ROOF] = white
        G[x, z + 1, y0 + 1:y0 + H_ROOF + 1] = P("ladder[facing=south,waterlogged=false]")
        G[x, z + 1, y0 + H_ROOF + 1:y0 + H_ROOF + 3] = AIR

    # ---- Bunkkerinaukio pavilions
    pav = 0
    for (cx, cz), R in PAVILIONS:
        for x in range(int(cx - R - 1), int(cx + R + 2)):
            for z in range(int(cz - R - 1), int(cz + R + 2)):
                d = np.hypot(x + 0.5 - cx, z + 0.5 - cz)
                if d > R + 0.5:
                    continue
                gy = int(ytop[x, z])
                G[x, z, gy + 1:gy + 6] = AIR
                G[x, z, gy] = andes
                G[x, z, gy + 4] = moss if d < R - 0.5 else white
                if d > R - 0.5:
                    G[x, z, gy + 1:gy + 4] = glass
                elif (x + z) % 7 == 0:
                    G[x, z, gy + 3] = light
        pav += 1

    return dict(name="Jätkäsaari swimming and sports centre (Bunkkeri site)", footprint_m2=int(F.sum()),
                size_m=(L, Wd), floor_y=y0, base_top_y=y0 + H_BASE, box_roof_y=y0 + H_ROOF,
                skin_top_y=y0 + H_ROOF + 1, doors=doors, pavilions=pav,
                notes=["PES-Arkkitehdit preliminary design 2025; footprint from old Bunkkeri (2017 mesh)",
                       "heights fitted to renders; interior layout invented to fit published room list"])
