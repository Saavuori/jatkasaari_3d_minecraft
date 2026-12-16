"""L3 Makasiini, Tyynenmerenkatu 6 (Lars Sonck 1922-24). Feature l3_makasiini; sources and numbers in research.md.

The building as it stands in December 2026: the city of Helsinki is still selling it (sales brochure 31.3.2026) and
renewed its sheet-metal roof during 2026. The outside is the protected (sr-1) 1924 warehouse; the inside shows the
uses of AFRY's 2023 conversion drafts (restaurants, offices, café, gallery, gym), which keep the shell as it is.

- Footprint: the building register polygon (building 103303986M), 120.7 x 29.1 m, long axis 5.3 deg west of north.
  Frame: u = metres north from the south gable, v = metres east from the west (Tyynenmerenkatu) face.
- Section, stepped toward the quay (east) as the history report describes: floor 1 the full 29.1 m, floor 2 to
  v 26.0, floors 3-4 to v 23.5 (2023 plans, 2017 mesh). The 10.5 m end blocks (risalits) are full width (to v 26) and
  one storey taller, with a grey metal attic band. Stair towers A and B stand on the west face beside them.
- Main roof: a mono-pitch sheet-metal roof rising from the west eave to the east wall (2017 mesh: 15.5 -> 18.5 m).
- Ground floor rendered yellowish, upper floors red brick; window rhythm per the 4.8 m column bays.
- Storeys are 4 blocks (floor + 3 air), so the model stands about 1.5 m taller than the real building.
- East: a 5.5 m loading platform (terrace) at floor level, and the half-portal harbour crane at the north end.
"""
import numpy as np
from scipy import ndimage

# register polygon corners, world x, z (EPSG:3879 - 25494400, 6672500 - N)
SW_W, NW_W, SE_W = (1279.04, 908.69), (1267.96, 788.47), (1308.07, 906.16)
L = 120.7                       # length, south -> north gable
W1, W2, W3 = 29.1, 26.0, 23.5   # east face of floor 1, floor 2, floors 3-4 (from the west face)
END = 10.5                      # end blocks (risalits) at both gables
BAY0, BAY = 5.25, 4.8           # mushroom-column lines along u (plan grid)
COLV = (4.7, 9.4, 14.1, 18.8, 23.5)
FLOORS = (0, 4, 8, 12)          # floor slabs above the street block yg
TERR = 5.5                      # east loading platform depth
ROOF_W, ROOF_E = 12.5, 15.5     # mono-pitch roof surface at the west face and at v = W3 (blocks above yg)
TOWERS = {"A": (105.7, 110.8), "B": (9.9, 15.0)}        # stair towers on the west face (u range)
BOXES = [(34.0, 40.5, 10.0, 22.0), (81.0, 88.0, 10.0, 16.0)]   # lift machine rooms on the roof (u0, u1, v0, v1)
MAIN_DOOR_U = 60.7              # main entrance (plan arrow) on the west face
HOFF, NH = 6, 40                # local height index = h + HOFF, h from -6 to 33


def build(ctx):
    import config as C
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    name = "L3 Makasiini (Lars Sonck 1924)"
    Wg, Dg, Hg = G.shape
    sw = np.array(SW_W) - (C.GX0, C.GZ0)
    U = np.array(NW_W) - np.array(SW_W)
    U /= np.linalg.norm(U)
    V = np.array([-U[1], U[0]])

    def to_grid(u, v):
        return sw + U * u + V * v

    corners = np.array([to_grid(u, v) for u in (-6, L + 8) for v in (-6, W1 + 16)])
    x0, z0 = int(np.floor(corners[:, 0].min())), int(np.floor(corners[:, 1].min()))
    x1, z1 = int(np.ceil(corners[:, 0].max())) + 1, int(np.ceil(corners[:, 1].max())) + 1
    if x0 < 0 or z0 < 0 or x1 > Wg or z1 > Dg:
        return dict(name=name, notes=["outside this tile grid"])
    nx, nz = x1 - x0, z1 - z0
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    WX, WZ = X + C.GX0, Z + C.GZ0                     # world coordinates: patterns use these
    rx, rz = X + 0.5 - sw[0], Z + 0.5 - sw[1]
    u = rx * U[0] + rz * U[1]
    v = rx * V[0] + rz * V[1]

    def zone(u0, u1, v0, v1):
        return (u >= u0) & (u < u1) & (v >= v0) & (v < v1)

    def cell(uu, vv):
        p = to_grid(uu, vv)
        return int(np.floor(p[0])) - x0, int(np.floor(p[1])) - z0

    # ground: the street on the west side
    ring = zone(0, L, -6, -2)
    yg = int(np.median(ytop[X[ring], Z[ring]]))

    ids = {}

    def B_(s):
        if s not in ids:
            ids[s] = P(s)
        return ids[s]

    AIR = 0
    brick, render, band, plinth = B_("bricks"), B_("smooth_sandstone"), B_("calcite"), B_("stone_bricks")
    glass, roof, roof_slab = B_("glass"), B_("smooth_stone"), B_("smooth_stone_slab[type=bottom,waterlogged=false]")
    eave = B_("smooth_stone_slab[type=top,waterlogged=false]")
    metal, metal2, deck = B_("iron_block"), B_("light_gray_concrete"), B_("gray_concrete")
    floor_c, white, stone = B_("polished_andesite"), B_("white_concrete"), B_("stone")
    door_old, louvre, shutter = B_("green_terracotta"), B_("polished_andesite"), B_("spruce_planks")
    planks, col_b, light = B_("spruce_planks"), B_("calcite"), B_("light[level=15,waterlogged=false]")

    # ---------------------------------------------------------------- envelope
    F1m = zone(0, L, 0, W1)
    F2m = zone(0, L, 0, W2)
    ENDm = (u < END) | (u >= L - END)
    MID = F2m & ~ENDm & (v < W3)
    F3m = (F2m & ENDm) | MID
    EP = F2m & ENDm
    st4 = ndimage.generate_binary_structure(2, 1)
    ATT = ndimage.binary_erosion(EP, st4) & EP
    TW = np.zeros_like(F1m)
    for ua, ub in TOWERS.values():
        TW |= zone(ua, ub, -1.0, 4.7)
    PORCH = zone(0.3, 9.6, -3.2, -1.0) | zone(0.3, 9.6, -1.0, 0) & ~TW
    BOX = np.zeros_like(F1m)
    for ua, ub, va, vb in BOXES:
        BOX |= zone(ua, ub, va, vb) & MID
    R = ROOF_W + (ROOF_E - ROOF_W) * np.clip(v, 0, W3) / W3          # roof surface (blocks above yg)
    Rfull = np.floor(R).astype(int)
    Rslab = (R - Rfull) >= 0.5

    env = np.zeros((nx, nz, NH), bool)

    def fill(m, h0, h1, arr=env):
        arr[m, h0 + HOFF:h1 + HOFF + 1] = True

    fill(F1m, -4, 4)
    fill(F2m, 0, 8)
    for h in range(0, 16):
        env[:, :, h + HOFF] |= MID & (h <= Rfull)
    fill(EP, 0, 16)
    fill(ATT, 17, 18)
    fill(TW, 0, 18)
    fill(PORCH, 0, 4)
    fill(BOX, 0, 18)

    # exposure: side faces (4-neighbours outside the envelope) and tops
    side = np.zeros_like(env)
    odx = np.zeros(env.shape, np.int8)
    odz = np.zeros(env.shape, np.int8)
    for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nb = np.zeros_like(env)
        sx = slice(max(dx, 0), nx + min(dx, 0))
        tx = slice(max(-dx, 0), nx + min(-dx, 0))
        sz = slice(max(dz, 0), nz + min(dz, 0))
        tz = slice(max(-dz, 0), nz + min(-dz, 0))
        nb[tx, tz] = env[sx, sz]
        o = env & ~nb
        side |= o
        odx += o * dx
        odz += o * dz
    top = env.copy()
    top[:, :, :-1] &= ~env[:, :, 1:]
    inner = env & ~side & ~top

    B = np.zeros((nx, nz, NH), G.dtype)
    touched = np.zeros((nx, nz, NH), bool)

    def bay(s):
        k = int(np.floor((s - BAY0) / BAY))
        return k, s - (BAY0 + (k + 0.5) * BAY)

    def face_of(i, j, hi):
        ou = odx[i, j, hi] * U[0] + odz[i, j, hi] * U[1]
        ov = odx[i, j, hi] * V[0] + odz[i, j, hi] * V[1]
        if abs(ov) >= abs(ou):
            return "W" if ov < 0 else "E"
        return "S" if ou < 0 else "N"

    door_rows = []

    def side_block(i, j, hi):
        h = hi - HOFF
        uu, vv = u[i, j], v[i, j]
        f = face_of(i, j, hi)
        s = uu if f in "WE" else vv
        is_top = top[i, j, hi]
        if h < 0:
            return stone
        if h == 0:
            return plinth
        if BOX[i, j] and h >= 13:
            if is_top:
                return roof
            return glass if (h in (15, 16) and int(np.floor(s)) % 3 == 1) else metal
        if h >= 17 and not TW[i, j]:                                   # attic band on the end blocks
            if is_top:
                return metal
            return metal if int(np.floor(s)) % 2 == 0 else metal2
        if PORCH[i, j]:                                                # one-storey entrance porch (south-west)
            if h == 4:
                return band
            if f == "W" and 1.5 < uu < 8.5:
                if abs(uu - 5.0) < 0.6 and h in (1, 2):
                    door_rows.append((i, j, h, "west"))
                    return glass
                return glass if h in (1, 2, 3) else render
            return render
        if TW[i, j] and (v[i, j] < 0.6 or h >= 13):                    # stair tower faces
            if h <= 4:
                return band if h == 4 else render
            if is_top:
                return band
            uc = (TOWERS["A"][0] + TOWERS["A"][1]) / 2 if uu > L / 2 else (TOWERS["B"][0] + TOWERS["B"][1]) / 2
            if f == "W" and abs(uu - uc) < 0.5 and h in (6, 7, 10, 11, 14, 15):
                return glass
            return brick
        end = ENDm[i, j]
        if MID[i, j] and h >= 13 and not (f == "E" and vv >= W3 - 1.0):
            return roof                                                # steps of the mono-pitch roof
        if is_top:
            return band if (h in (4, 8) or end or f in "ESN") else brick
        rend = h <= 4 or (5 <= h <= 8 and f == "E" and not end and vv >= W3 - 0.6)
        mat = render if rend else brick
        if h == 4 and f != "E":
            mat = band
        k, ds = bay(s)
        if f == "W" and not end:
            if 1 <= h <= 3:
                if abs(MAIN_DOOR_U - (BAY0 + (k + 0.5) * BAY)) < BAY / 2:
                    if abs(ds) < 1.5:
                        if abs(ds) < 0.5 and h in (1, 2):
                            door_rows.append((i, j, h, "west"))
                        return glass
                elif k % 2 == 0:
                    if abs(ds) < 1.5 and h in (1, 2):
                        return door_old
                    if abs(ds) < 0.5 and h == 3:
                        return glass
                elif abs(ds) < 1.5 and h in (2, 3):
                    return glass
            elif h in (6, 7, 8) and abs(ds) < 2.5 and abs(ds - 2 * round(ds / 2)) < 0.5:
                return glass                                           # three narrow windows per bay
            elif h == 11 and int(np.floor(s)) % 2 == 0 and abs(ds) < 2.0:
                return glass
            return mat
        if f == "E" and not end:
            if 1 <= h <= 3 and vv > W2:
                if abs(ds) < 1.0 and (k % 2 == 0 or h >= 2):
                    return glass
            elif 5 <= h <= 8 and vv > W3:
                if abs(ds) < 1.0 and h in (6, 7):
                    return glass
            elif 9 <= h <= 11 and k % 2 == 0 and abs(ds) < 1.0:
                return louvre if k % 4 == 0 else shutter
            elif h == 14 and int(np.floor(s)) % 2 == 0 and abs(ds) < 2.0:
                return glass
            return mat
        if f in "SN":
            gable = (f == "S" and uu < END) or (f == "N" and uu >= L - END)
            if gable:
                if 1 <= h <= 3:
                    if abs(vv - 15.5) < 1.0:
                        if h in (1, 2):
                            door_rows.append((i, j, h, "south" if f == "S" else "north"))
                        return glass
                    if int(np.floor(vv)) % 4 in (1, 2) and h in (2, 3) and vv < W1 - 1:
                        return glass
                elif h in (6, 7) and vv < W2 - 0.5:
                    if min(abs(vv - (4.8 + 2.45 * q)) for q in range(8)) < 0.5:
                        return glass
            if h == 14 and int(np.floor(s)) % 2 == 0:
                return glass
            return mat
        # long faces of the end blocks (west and east)
        endc = 5.25 if uu < L / 2 else L - 5.25
        if 1 <= h <= 3:
            if f == "W" and abs(ds) < 1.5 and h in (2, 3):
                return glass
            if f == "E" and abs(ds) < 1.0 and h in (2, 3):
                return glass
        elif h in (6, 7) and abs(uu - endc) < 2.0:
            return glass
        elif h in (10, 11) and abs(uu - endc) < 0.5:
            return glass
        elif h == 14 and int(np.floor(s)) % 2 == 0:
            return glass
        return mat

    def top_block(i, j, hi):
        h = hi - HOFF
        if h <= 0:
            return floor_c
        if TW[i, j] and h >= 17:
            return band
        if BOX[i, j] and h >= 13:
            return roof
        if h >= 17:
            return roof                                   # attic roof
        if EP[i, j] and h == 16:
            return band                                   # ledge in front of the attic
        if MID[i, j] and h >= 12:
            return roof                                   # main sheet-metal roof (renewed 2026)
        if PORCH[i, j]:
            return band
        return deck                                       # balcony decks on the stepped east side

    for i, j, hi in zip(*np.nonzero(side)):
        B[i, j, hi] = side_block(i, j, hi)
    for i, j, hi in zip(*np.nonzero(top & ~side)):
        B[i, j, hi] = top_block(i, j, hi)
    # half-block step of the mono-pitch roof and the west eave
    for i, j in zip(*np.nonzero(MID & Rslab & ~BOX)):
        hi = Rfull[i, j] + 1 + HOFF
        if not env[i, j, hi]:
            B[i, j, hi] = roof_slab
            touched[i, j, hi] = True
    for i, j, hi in zip(*np.nonzero(side & MID[:, :, None])):
        if hi - HOFF == 12 and face_of(i, j, hi) == "W":
            for dx, dz in ((-1, 0), (0, -1), (0, 1), (1, 0)):
                a, b = i + dx, j + dz
                if 0 <= a < nx and 0 <= b < nz and not env[a, b, hi] and v[a, b] < 0.5:
                    B[a, b, hi] = eave
                    touched[a, b, hi] = True
    touched |= env

    # ---------------------------------------------------------------- floors and voids
    VOID4 = MID & zone(17, 104, -9, 9.4)                     # floor 4 cut away under the low roof (2023 plan)
    ATRIUM = zone(55, 66.5, 11, 20)                           # new opening floor 1 -> 2 (2023 plan)
    for f in (-4,) + FLOORS:
        m = inner[:, :, f + HOFF].copy()
        if f == 4:
            m &= ~ATRIUM
        if f == 12:
            m &= ~VOID4
        B[m, f + HOFF] = floor_c

    def is_air(i, j, h):
        return inner[i, j, h + HOFF] and B[i, j, h + HOFF] == AIR

    # ---------------------------------------------------------------- columns (mushroom columns, 4.8 x 4.7 m grid)
    ncol = 0
    for kk in range(0, 24):
        for vc in COLV:
            i, j = cell(BAY0 + kk * BAY, vc)
            for f in (-4,) + FLOORS:
                if not (0 <= i < nx and 0 <= j < nz) or not is_air(i, j, f + 1):
                    continue
                if B[i, j, f + HOFF] == AIR and f != -4:
                    continue
                h = f + 1
                while h + HOFF < NH - 1 and is_air(i, j, h):
                    h += 1
                topc = h - 1
                if topc - f < 2:
                    continue
                B[i, j, f + 1 + HOFF:topc + 1 + HOFF] = col_b
                for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    if is_air(i + dx, j + dz, topc) and topc - f >= 3:
                        B[i + dx, j + dz, topc + HOFF] = col_b
                ncol += 1

    # ---------------------------------------------------------------- helpers for the interior
    def free(f, extra=None):
        m = inner[:, :, f + 1 + HOFF] & (B[:, :, f + 1 + HOFF] == AIR) & (B[:, :, f + 2 + HOFF] == AIR) \
            & (B[:, :, f + HOFF] != AIR)
        return m if extra is None else m & extra

    def put(m, h, blk):
        B[m, h + HOFF] = blk

    def bars_state(m, i, j):
        con = []
        for dx, dz in ((1, 0), (0, -1), (0, 1), (-1, 0)):        # east, north, south, west
            a, b = i + dx, j + dz
            con.append(0 <= a < nx and 0 <= b < nz and bool(m[a, b]))
        return B_("iron_bars[east=%s,north=%s,south=%s,waterlogged=false,west=%s]" % tuple(
            str(c).lower() for c in con))

    def bars_line(m, h):
        for i, j in zip(*np.nonzero(m)):
            B[i, j, h + HOFF] = bars_state(m, i, j)

    def tables(f, region, top_blk, chair="spruce_stairs", lamp=False, px=4, pz=3):
        fr = free(f, region)
        fr &= ndimage.binary_erosion(fr, iterations=1)
        t = fr & (WX % px == 1) & (WZ % pz == 1)
        n = 0
        for i, j in zip(*np.nonzero(t)):
            B[i, j, f + 1 + HOFF] = top_blk
            if lamp and (WX[i, j] + WZ[i, j]) % 3 == 0:
                B[i, j, f + 2 + HOFF] = B_("lantern[hanging=false,waterlogged=false]")
            for dx, fc in ((-1, "west"), (1, "east")):
                if fr[i + dx, j] and B[i + dx, j, f + 1 + HOFF] == AIR:
                    B[i + dx, j, f + 1 + HOFF] = B_(f"{chair}[facing={fc},half=bottom,shape=straight,waterlogged=false]")
            n += 1
        return n

    def desks(f, region):
        fr = free(f, region)
        fr &= ndimage.binary_erosion(fr, iterations=1)
        d = fr & (WZ % 4 == 1) & (WX % 7 != 0)
        put(d, f + 1, B_("smooth_stone_slab[type=top,waterlogged=false]"))
        for dz, fc in ((-1, "north"), (1, "south")):
            ch = np.roll(d, dz, axis=1) & fr & (WX % 2 == 0) & (B[:, :, f + 1 + HOFF] == AIR)
            put(ch, f + 1, B_(f"spruce_stairs[facing={fc},half=bottom,shape=straight,waterlogged=false]"))
        return int(d.sum())

    def partition(f, m, blk=white, gaps=None, art=False):
        m = m & inner[:, :, f + 1 + HOFF]
        if gaps is not None:
            m &= ~gaps
        for h in range(f + 1, f + 4):
            mm = m & (B[:, :, h + HOFF] == AIR) & inner[:, :, h + HOFF]
            put(mm, h, blk)
        if art:
            arts = [B_(s) for s in ("orange_terracotta", "blue_terracotta", "yellow_terracotta", "red_terracotta",
                                    "cyan_terracotta", "lime_terracotta", "light_blue_terracotta", "black_concrete")]
            for i, j in zip(*np.nonzero(m & ((WX + 2 * WZ) % 3 == 0))):
                if B[i, j, f + 2 + HOFF] == blk:
                    B[i, j, f + 2 + HOFF] = arts[(WX[i, j] * 7 + WZ[i, j] * 13) % len(arts)]

    def line_u(uc, v0, v1, w=0.5):
        return (np.abs(u - uc) < w) & (v >= v0) & (v < v1)

    def line_v(vc, u0, u1, w=0.5):
        return (np.abs(v - vc) < w) & (u >= u0) & (u < u1)

    # fire walls (EI60 lines of the 2023 plans) with door gaps
    for f in (0, 4, 8):
        for uc in (39.0, 82.0):
            partition(f, line_u(uc, 0.5, W2), gaps=zone(-1, L + 1, 2.5, 5.5) | zone(-1, L + 1, 14, 18))

    # ---- floor 1: restaurants (south), central hall, shops, old customs office (north)
    n_tab = 0
    put(free(0, zone(1, 34, 1, 14) | zone(1, 34, 18, 28) | zone(43.5, 54.4, 1, 28)), 0, planks)
    for reg in (zone(1, 30, 1.5, 13.5), zone(1, 34, 18.5, 28), zone(43.5, 54.4, 1.5, 13), zone(43.5, 54.4, 18.5, 28)):
        n_tab += tables(0, reg, B_("spruce_slab[type=top,waterlogged=false]"), lamp=True)
    put(free(0, line_v(13.0, 31, 37.5)), 1, B_("dark_oak_planks"))                       # bar counter
    put(free(0, line_v(12.0, 31.5, 37)), 1, B_("barrel[facing=up,open=false]"))
    hall = zone(54.4, 66.7, 1, 28)
    plant = free(0, hall) & (WX % 6 == 0) & (WZ % 5 == 0) & ~ATRIUM
    put(plant, 1, B_("moss_block"))
    put(plant, 2, B_("flowering_azalea_leaves[distance=1,persistent=true,waterlogged=false]"))
    shops = zone(66.7, 110.2, 1, 28)
    for uc in (74.5, 96.0):
        partition(0, line_u(uc, 0.5, W1 - 0.5), gaps=zone(-1, L + 1, 13.5, 18))
    put(free(0, shops & zone(-1, L, 1, 13) | shops & zone(-1, L, 18.5, 28)) & (WX % 4 == 2) & (WZ % 4 == 2), 1,
        B_("spruce_slab[type=top,waterlogged=false]"))
    put(free(0, shops) & ~zone(-1, L, 2, W1 - 1.5) & (WZ % 2 == 0), 1, B_("barrel[facing=up,open=false]"))
    cust = line_u(113.5, 1.5, W1 - 1.5) & ~zone(-1, L + 1, 13.5, 16.5)                # customs counter
    partition(0, cust, blk=white)
    for i, j in zip(*np.nonzero(cust & inner[:, :, 2 + HOFF])):
        B[i, j, 2 + HOFF] = glass
    desks(0, zone(114.5, L - 1, 1.5, W1 - 1.5))

    # atrium stair floor 1 -> 2 (along +v, world east) and railing round the opening
    ai, aj = cell(66.0, 15.8)
    for step in range(4):
        for dz in (0, 1):
            B[ai + step, aj + dz, step + 1 + HOFF] = B_("spruce_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]")
            B[ai + step, aj + dz, 4 + HOFF] = AIR if step < 3 else B[ai + step, aj + dz, 4 + HOFF]
    for dz in (0, 1):
        B[ai + 3, aj + dz, 4 + HOFF] = B_("spruce_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]")
        B[ai + 4, aj + dz, 4 + HOFF] = floor_c
    hole = ATRIUM & inner[:, :, 4 + HOFF]
    rail = ndimage.binary_dilation(hole, st4) & ~hole & (B[:, :, 4 + HOFF] == floor_c) & inner[:, :, 5 + HOFF]
    for dz in (0, 1):
        rail[ai + 4, aj + dz] = False
    bars_line(rail & (B[:, :, 5 + HOFF] == AIR), 5)

    # ---- floor 2: offices at both ends, café round the atrium
    desks(4, zone(1, 38, 1.5, W2 - 1.5) | zone(83, L - 1, 1.5, W2 - 1.5))
    for u0 in (20.0, 95.0):                                           # glass meeting rooms
        box = zone(u0, u0 + 5, 16, 21)
        ring_ = box & ~ndimage.binary_erosion(box, st4) & ~zone(u0 + 2, u0 + 3, 15, 17)
        partition(4, ring_, blk=glass)
    n_tab += tables(4, zone(40, 54.5, 1.5, W2 - 1.5) | zone(67, 81, 1.5, W2 - 1.5),
                    B_("spruce_slab[type=top,waterlogged=false]"), lamp=True)
    put(free(4, line_v(3.0, 69, 77)), 5, B_("dark_oak_planks"))                       # café counter

    # ---- floor 3: gym (south-west, high space), gallery (west strip, high space), offices (east)
    gym3 = zone(0.5, 39, 0.5, 9.4) | zone(0.5, END, 0.5, 19)
    put(free(8, gym3), 8, B_("black_concrete"))
    put(free(8, gym3) & (WX % 3 == 1) & (WZ % 3 == 0), 9, B_("polished_blackstone"))
    put(free(8, gym3) & (WX % 3 == 1) & (WZ % 3 == 1), 9, B_("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"))
    gal3 = zone(39.5, 104, 0.5, 9.4)
    for uc in np.arange(44.0, 104.0, 7.0):
        partition(8, line_u(uc, 1.5, 7.0), art=True)
    desks(8, zone(END, 110, 9.6, W3 - 1.2) & ~zone(33, 41, 9, 24) & ~zone(80, 88, 9, 24))
    put(free(8, zone(0.5, END, 19, W2 - 0.5)) & (WX % 2 == 0), 9, metal)               # plant room (IV-KONEH)

    # ---- floor 4: gym in the south end block, exhibition in the north end block, plant in the attic
    gym4 = zone(0.5, END, 0.5, W2 - 0.5)
    mats = free(12, gym4) & (WZ % 3 != 0)
    put(mats & (WX % 4 < 2), 12, B_("green_concrete"))
    put(mats & (WX % 4 >= 2), 12, B_("blue_concrete"))
    put(free(12, gym4) & (WZ % 3 == 0) & (WX % 2 == 0), 13, B_("polished_blackstone"))
    for vc in (6.0, 13.0, 20.0):
        partition(12, line_v(vc, L - END + 1.5, L - 2.5), art=True)
    duct = free(12, MID & ~VOID4) & (WZ % 4 == 0)
    put(duct & inner[:, :, 13 + HOFF], 13, metal)

    # ---- basement: bicycle hall (heated, 52 places), storage cages, plant
    put(free(-4, zone(12, 26, 7, 21)) & (WX % 2 == 0) & (WZ % 3 != 0), -3,
        B_("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"))
    cages = zone(42, 108, 1.5, 12) | zone(42, 108, 18, W1 - 1.5)
    cm = free(-4, cages) & ((WZ % 5 == 0) | (WX % 6 == 0)) & ~((WX % 6 == 3) & (WZ % 5 == 0))
    for h in (-3, -2):
        bars_line(cm & (B[:, :, h + HOFF] == AIR), h)

    # ---------------------------------------------------------------- stair cores and lifts
    def core(uc, vc, along, levels, flip=False):
        ci, cj = cell(uc, vc)
        if along == "z":
            box = [(ci + b - 2, cj + a - 4) for a in range(8) for b in range(5)]
            asc = ["south", "north"]
        else:
            box = [(ci + a - 4, cj + b - 2) for a in range(8) for b in range(5)]
            asc = ["east", "west"]

        def at(a, b):
            return (ci + b - 2, cj + a - 4) if along == "z" else (ci + a - 4, cj + b - 2)
        h0, h1 = levels[0], levels[-1] + 3
        for a in range(8):
            for b in range(5):
                i, j = at(a, b)
                wall = a in (0, 7) or b in (0, 4)
                for h in range(h0, h1 + 1):
                    hi = h + HOFF
                    if side[i, j, hi] or top[i, j, hi] or not env[i, j, hi]:
                        continue
                    B[i, j, hi] = white if wall or (b == 2 and 2 <= a <= 5) else AIR
        for n, lv in enumerate(levels):
            la = 1 if (n % 2 == 0) != flip else 6
            for b in (1, 2, 3):
                i, j = at(la, b)
                B[i, j, lv + HOFF] = floor_c
            # door to the floor: through the end wall, else a side wall, where the floor continues
            for (a, b) in ((0 if la == 1 else 7, 2), (la, 4), (la, 0)):
                i, j = at(a, b)
                oi, oj = at(a + (-1 if a == 0 else 1 if a == 7 else 0), b + (1 if b == 4 else -1 if b == 0 else 0))
                if inner[oi, oj, lv + 1 + HOFF] and B[oi, oj, lv + HOFF] != AIR and not side[i, j, lv + 1 + HOFF]:
                    B[i, j, lv + 1 + HOFF] = AIR
                    B[i, j, lv + 2 + HOFF] = AIR
                    B[oi, oj, lv + 1 + HOFF] = AIR if B[oi, oj, lv + 1 + HOFF] != col_b else col_b
                    B[oi, oj, lv + 2 + HOFF] = AIR if B[oi, oj, lv + 2 + HOFF] != col_b else col_b
                    break
            if n == len(levels) - 1:
                break
            lane = 1 if la == 1 else 3
            for s in range(4):
                a = 2 + s if la == 1 else 5 - s
                i, j = at(a, lane)
                B[i, j, lv + 1 + s + HOFF] = B_(f"spruce_stairs[facing={asc[0 if la == 1 else 1]},half=bottom,shape=straight,waterlogged=false]")
                for hh in range(lv + 2 + s, lv + 5 + s):
                    if B[i, j, hh + HOFF] != AIR and hh <= h1 and not side[i, j, hh + HOFF]:
                        B[i, j, hh + HOFF] = AIR
        return len(levels)

    core(12.45, 2.6, "z", [-4, 0, 4, 8, 12], flip=True)   # B: top landing on the end-block side
    core(108.25, 2.6, "z", [-4, 0, 4, 8, 12])        # A
    core(36.8, 18.0, "x", [-4, 0, 4, 8, 12])         # D (under the south roof box)
    core(84.0, 18.0, "x", [-4, 0, 4, 8])             # C
    for uc, vc in ((37.0, 12.0), (84.0, 11.6)):      # lift shafts
        i, j = cell(uc, vc)
        for h in range(-4, 16):
            for a in range(i - 1, i + 2):
                for b in range(j, j + 2):
                    if inner[a, b, h + HOFF]:
                        B[a, b, h + HOFF] = metal2

    # doors in the openings marked on the facade
    for i, j, h, fc in door_rows:
        B[i, j, h + HOFF] = B_(f"oak_door[facing={fc},half={'lower' if h == 1 else 'upper'},hinge=left,open=false,powered=false]")

    # lights under every ceiling (invisible light blocks)
    for f in (-4,) + FLOORS:
        for h in (f + 3,):
            m = inner[:, :, h + HOFF] & (B[:, :, h + HOFF] == AIR) & (WX % 5 == 2) & (WZ % 5 == 2)
            put(m, h, light)
    m = inner[:, :, 11 + HOFF] & (B[:, :, 11 + HOFF] == AIR) & (WX % 5 == 2) & (WZ % 5 == 2) & VOID4
    put(m, 11, light)

    # ---------------------------------------------------------------- east loading platform (terrace)
    TER = zone(0, L, W1, W1 + TERR) & ~env.any(axis=2)
    steps_u = ((12.0, 15.0), (59.0, 62.0), (98.0, 101.0))
    gap = np.zeros_like(TER)
    for ua, ub in steps_u:
        gap |= zone(ua, ub, -99, 99)
    edge = TER & (v >= W1 + TERR - 1.0) & ~gap
    for i, j in zip(*np.nonzero(TER)):
        gy = int(ytop[X[i, j], Z[i, j]]) - yg
        for h in range(max(gy + 1, -5), 0):
            B[i, j, h + HOFF] = stone
            touched[i, j, h + HOFF] = True
        B[i, j, HOFF] = planks
        touched[i, j, HOFF:HOFF + 12] = True
    for i, j in zip(*np.nonzero(edge)):
        B[i, j, 1 + HOFF] = bars_state(edge, i, j)
    outer = ndimage.binary_dilation(TER, st4) & ~TER & ~env.any(axis=2) & gap & (v > W1 + TERR - 0.5)
    for i, j in zip(*np.nonzero(outer)):
        if int(ytop[X[i, j], Z[i, j]]) == yg - 1:
            B[i, j, HOFF] = B_("stone_brick_slab[type=bottom,waterlogged=false]")
            touched[i, j, HOFF] = True

    # ---------------------------------------------------------------- harbour crane (half-portal, north end)
    white_c = B_("white_concrete")
    rust, rust2 = B_("orange_terracotta"), B_("red_terracotta")
    ci, cj = cell(118.5, 36.0)

    def cset(i, j, h, blk):
        B[i, j, h + HOFF] = blk
        touched[i, j, h + HOFF] = True

    def ground(i, j):
        return int(ytop[X[i, j], Z[i, j]]) - yg

    for dz in (-1, 0):
        for dx in range(-4, 5):
            cset(ci + dx, cj + dz, 7, white_c)                       # portal girder across the quay
        for h in range(max(ground(ci - 4, cj + dz), 0) + 1, 7):
            cset(ci - 4, cj + dz, h, white_c)                        # building-side leg on the platform
    for zb in (cj - 6, cj + 5):                                      # A-frame on the quay edge
        zt = cj - 1 if zb < cj else cj
        g = ground(ci + 4, zb) + 1
        for t in np.linspace(0, 1, 16):
            cset(ci + 4, int(round(zb + (zt - zb) * t)), int(round(g + (6 - g) * t)), white_c)
    for dz in range(-6, 6):
        g = ground(ci + 4, cj + dz) + 1
        cset(ci + 4, cj + dz, g, B_("yellow_concrete") if dz in (-6, 5) else white_c)
    for dx in (-1, 0):
        for dz in (-1, 0):
            for h in range(8, 13):
                cset(ci + dx, cj + dz, h, white_c)                   # slewing column
    for dx in range(-2, 3):
        for dz in range(-3, 3):
            for h in range(13, 17):
                wall = dx in (-2, 2) or dz in (-3, 2)
                if wall:
                    blk = glass if (dx == 2 and h in (14, 15) and dz in (-1, 0)) else (rust if (dx + dz + h) % 5 else rust2)
                    cset(ci + dx, cj + dz, h, blk)
            cset(ci + dx, cj + dz, 12, rust2)
            cset(ci + dx, cj + dz, 17, rust2)
    for t in np.linspace(0, 1, 24):                                  # jib, parked steep toward the building
        jx = int(round(ci + 1 - 6 * t))
        jh = int(round(17 + 11 * t))
        for dz in (-1, 0):
            cset(jx, cj + dz, jh, white_c if int(t * 23) % 2 == 0 else B_("iron_bars[east=false,north=true,south=true,waterlogged=false,west=false]"))
    for h in range(23, 28):
        cset(ci - 5, cj, h, B_("chain[axis=y,waterlogged=false]"))

    # ---------------------------------------------------------------- write into the grid
    bld = env.any(axis=2)
    lab = ctx.get("label")
    lab_id = 0
    if lab is not None:
        vals = lab[X[F1m], Z[F1m]]
        vals = vals[vals > 0]
        if len(vals):
            lab_id = int(np.bincount(vals).argmax())
    cleared_extra = 0
    if lab_id:
        sliver = (lab[X, Z] == lab_id) & ~bld
        for i, j in zip(*np.nonzero(sliver)):
            x, z = X[i, j], Z[i, j]
            G[x, z, ytop[x, z] + 1:] = AIR
            cleared_extra += 1
    lo = yg - HOFF
    hh = np.arange(NH) - HOFF
    B[bld[:, :, None] & ~env & (hh < 0)[None, None, :]] = stone          # solid ground under towers and porch
    for i, j in zip(*np.nonzero(bld)):
        x, z = X[i, j], Z[i, j]
        G[x, z, lo:] = AIR
        G[x, z, lo] = stone
        G[x, z, lo + 1:lo + NH] = B[i, j, 1:]
        ctx["footprint"][x, z] = True
        ctx["tree_skip"][x, z] = True
    for i, j in zip(*np.nonzero(TER)):
        x, z = X[i, j], Z[i, j]
        G[x, z, yg + 1:] = AIR
    oth = touched & ~bld[:, :, None]
    for i, j, hi in zip(*np.nonzero(oth)):
        G[X[i, j], Z[i, j], lo + hi] = B[i, j, hi]

    return dict(name=name, footprint_m2=int(F1m.sum()), ground_y=yg, floors_y=[yg + f for f in FLOORS],
                eave_west_y=yg + int(ROOF_W) + 1, roof_east_y=yg + int(ROOF_E) + 1, end_block_top_y=yg + 18,
                columns=ncol, tables=n_tab, generic_label=lab_id, label_slivers_cleared=cleared_extra,
                notes=["register footprint; stepped section and heights from the 2023 AFRY plans and the 2017 mesh",
                       "exterior as standing in 2026 (unsold, roof renewed 2026); interior uses from the 2023 drafts"])
