"""Helsinki Central railway station (Helsingin päärautatieasema), Eliel Saarinen, 1904-1919. Feature rautatieasema.

Sources, measurements and guesses are in research.md. In short:

- Footprint: the building register polygon (building 739621, Kaivokatu 1), stored in footprint.json. It is the
  whole U: the main block on Kaivokatu, the west wing (the old express-goods wing, a shopping street since 2003),
  the east wing (office wing, hotel since 2021) and the 1909 railway-board building with its courtyard.
- Frame: u = metres east along the Kaivokatu facade from its west corner, v = metres north (toward the tracks).
  The building stands 3.4 degrees off the grid.
- Heights from the 2024 reality mesh (median roof heights per part) and published numbers: tower 48.5 m, clock
  faces 3 m, main hall about 780 m2 and as high as the building, two vaulted side halls about 450 m2.
- Hanko red granite facades on the streets (granite + polished_granite pilasters), plaster on the track and yard
  sides (smooth_sandstone), dark iron-sheet roofs (deepslate_tiles), copper (oxidized_cut_copper) on the tower,
  the portal tops, the pylon caps and the canopies.
- The four Lantern Carriers (Emil Wikström, 1914) stand in pairs on the two pylons of the main entrance.
- Platform side: the 1925 head-platform canopy and the 2001 glass roof over the main platforms (165 m),
  with steel columns on the OSM platforms. Tracks and platforms of the base map are left as they are.
- Asematunneli: a stair with two escalator lanes goes down from the south-west part of the main hall to the
  tunnel level (6 blocks below the hall floor) and ends at the portal front, where the tunnel feature joins.
"""
import json
from pathlib import Path

import numpy as np
from scipy import ndimage
from shapely.geometry import Polygon

HERE = Path(__file__).resolve().parent
O = np.array([2295.8, -606.3])                 # west corner of the Kaivokatu facade (world x, z)
U = np.array([0.99826437, -0.05889181])        # along the facade, east
V = np.array([-0.05889181, -0.99826437])       # north, toward the tracks
BOX = (-28.0, 174.0, -30.0, 232.0)             # u0, u1, v0, v1 of the work box
HOFF, NH = 9, 60                               # local height index = h + HOFF, h from -9 to 50

# parts: cornice height hw, roof top hr (blocks above the hall floor), style
PARTS = {
    1: ("MAINW", 12, 16, "mansard"),     # west part of the main block: restaurant Eliel (old 1st/2nd class)
    2: ("HALL", 17, 21, "vault"),        # main hall, barrel vault along v
    3: ("ARCH", 14, 25, "round"),        # main entrance portal, round top
    4: ("PYLON", 14, 14, "cap"),         # pylons beside the main portal (the statues stand on them)
    5: ("MAINE", 13, 19, "mansard"),     # east part: old ticket hall (vault along u), offices
    6: ("TOWER", 36, 36, "tower"),       # clock tower (roof built separately, top 48.5 m)
    7: ("CONC", 11, 12, "flat"),         # concourse (kiosk hall) along the platform side
    8: ("WEXIT", 18, 18, "flat"),        # exit hall toward Asema-aukio / Elielinaukio (350 m2)
    9: ("WPORT", 20, 20, "cap"),         # its portal block on the west face
    10: ("WPYL", 15, 15, "cap"),         # pylons of the west portal
    11: ("EEXIT", 13, 17, "mansard"),    # exit hall toward Rautatientori (200 m2), Olympic hall above
    12: ("EWING", 16, 19, "mansard"),    # east wing (office wing, hotel since 2021), presidential lounge
    13: ("ADMIN", 16, 19, "mansard"),    # railway board building 1909 (hotel since 2021), courtyard
    14: ("WWING", 12, 16, "mansard"),    # west wing (shopping street Kauppakuja since 2003)
    15: ("W2", 12, 12, "flat"),          # north end of the west wing
}
FLOORS = {1: [8, 12], 5: [8, 13], 11: [8, 13], 12: [4, 8, 12, 16], 13: [4, 8, 12, 16], 14: [4, 8, 12], 15: [4, 8],
          8: [], 7: [], 2: [], 3: [], 9: [], 10: [], 4: [], 6: []}
TOWER_TOP = 48                                 # 48.5 m above the square
CLOCK_H = 33                                   # clock face centre (blocks above floor)
SHED_TOP, HEAD_TOP = 10, 14                    # glass roof 2001 / head-platform canopy, above the hall floor
TUNNEL_FLOOR = -7                              # Asematunneli level: floor block at h -7, people stand at h -6
STATUES = [(39.6, "w"), (43.0, "w"), (68.2, "e"), (71.6, "e")]   # u of each Lantern Carrier (west pylon, east)


def footprint_polygon():
    d = json.loads((HERE / "footprint.json").read_text(encoding="utf-8"))
    return Polygon(d["outer"], d["holes"])


def build(ctx):
    import config as C
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    name = "Helsinki Central railway station (Eliel Saarinen 1919)"
    Wg, Dg, Hg = G.shape
    o = O - (C.GX0, C.GZ0)                       # frame origin in grid coordinates

    def to_grid(uu, vv):
        return o + U * uu + V * vv

    cs = np.array([to_grid(a, b) for a in BOX[:2] for b in BOX[2:]])
    x0, z0 = int(np.floor(cs[:, 0].min())), int(np.floor(cs[:, 1].min()))
    x1, z1 = int(np.ceil(cs[:, 0].max())) + 1, int(np.ceil(cs[:, 1].max())) + 1
    if x0 < 0 or z0 < 0 or x1 > Wg or z1 > Dg:
        return dict(name=name, notes=["outside this tile grid"])
    nx, nz = x1 - x0, z1 - z0
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    WX, WZ = X + C.GX0, Z + C.GZ0
    rx, rz = X + 0.5 - o[0], Z + 0.5 - o[1]
    u = rx * U[0] + rz * U[1]
    v = rx * V[0] + rz * V[1]

    def zone(u0, u1, v0, v1):
        return (u >= u0) & (u < u1) & (v >= v0) & (v < v1)

    def cell(uu, vv):
        p = to_grid(uu, vv)
        return int(np.floor(p[0])) - x0, int(np.floor(p[1])) - z0

    # footprint from the register polygon
    from shapely.affinity import translate
    poly = translate(footprint_polygon(), -C.GX0, -C.GZ0)
    FOOT = ctx["rasterize"]([poly])[x0:x1, z0:z1].copy()
    HOLE = zone(108, 152, 147, 207) & ~FOOT        # the courtyard of the railway board building

    ring = zone(0, 110, -26, -19)
    yg = int(np.median(ytop[X[ring], Z[ring]]))

    ids = {}

    def B_(s):
        if s not in ids:
            ids[s] = P(s)
        return ids[s]

    AIR = 0
    granite, pgran = B_("granite"), B_("polished_granite")
    plaster, trim = B_("smooth_sandstone"), B_("calcite")
    roofm, flatm = B_("deepslate_tiles"), B_("gray_concrete")
    copper = B_("oxidized_cut_copper")
    copper_slab = B_("oxidized_cut_copper_slab[type=bottom,waterlogged=false]")
    glass, frame = B_("glass"), B_("black_stained_glass")
    stone, floor_c, floor_d = B_("stone"), B_("polished_andesite"), B_("polished_granite")
    white, steel = B_("white_concrete"), B_("light_gray_concrete")
    light = B_("light[level=15,waterlogged=false]")
    planks, dark = B_("spruce_planks"), B_("dark_oak_planks")
    lamp = B_("sea_lantern")

    # ---------------------------------------------------------------- parts
    PART = np.zeros((nx, nz), np.int16)

    def setp(m, k):
        PART[m & FOOT & (PART == 0)] = k

    TW = zone(102.6, 112.7, 14.1, 24.0)
    setp(TW, 6)
    port = (v < -0.3) & (u > 36) & (u < 76)
    setp(port & ((u < 44.8) | (u > 66.2)), 4)
    setp(port, 3)
    setp(zone(45.6, 66.4, -0.3, 26), 2)
    setp(zone(-6, 0.2, 19, 24.7) | zone(-6, 0.2, 41.9, 48), 10)
    setp(zone(-6, 7.5, 24.7, 41.9), 9)
    setp(zone(-6, 25, 24, 41.6), 8)
    setp(zone(-6, 45.6, -0.3, 24), 1)
    setp(zone(25, 92, 24, 41.6), 7)
    setp(zone(66.4, 120, -0.3, 24), 5)
    setp(zone(92, 120, 24, 41.6), 11)
    setp((v >= 41.6) & (v < 127.6) & (u >= 80), 12)
    setp((v >= 127.6) & (u >= 80), 13)
    setp((v >= 41.6) & (v < 155) & (u < 30), 14)
    setp((v >= 155) & (u < 30), 15)
    HW = np.zeros((nx, nz), np.int16)
    for k, (_, hw, _, _) in PARTS.items():
        HW[PART == k] = hw

    # ---------------------------------------------------------------- height field (top solid block)
    d = ndimage.distance_transform_edt(np.pad(FOOT, 1))[1:-1, 1:-1]
    T = np.full((nx, nz), -1, np.int16)
    for k, (_, hw, hr, style) in PARTS.items():
        m = PART == k
        if style == "mansard":
            T[m] = np.minimum(hr, hw + np.floor(1.6 * (d[m] - 1)).astype(int))
        else:
            T[m] = hr
    hall = PART == 2
    T[hall] = 17 + np.round(4 * np.sqrt(np.clip(1 - ((u[hall] - 56.0) / 10.6) ** 2, 0, 1))).astype(int)
    arch = PART == 3
    T[arch] = 14 + np.floor(np.sqrt(np.clip(10.9 ** 2 - (u[arch] - 55.5) ** 2, 0, None))).astype(int)
    EHALL = zone(74.6, 101, -0.3, 19.8) & (PART == 5)
    T[EHALL] = np.maximum(T[EHALL], 15 + np.round(6 * np.sqrt(np.clip(1 - ((v[EHALL] - 9.5) / 10.5) ** 2, 0, 1))).astype(int))
    T[PART == 8] = 18 + (d[PART == 8] < 1.5)                         # parapet
    T[PART == 15] = 12 + (d[PART == 15] < 1.5)
    T[PART == 7] = 12

    # tower roof: copper tiers and cupola above the shaft (h 37..48)
    tc = ((102.6 + 112.7) / 2, (14.1 + 24.0) / 2)
    cheb = np.maximum(np.abs(u - tc[0]), np.abs(v - tc[1]))
    rad = np.hypot(u - tc[0], v - tc[1])
    TROOF = np.full((nx, nz), -1, np.int16)
    tm = PART == 6
    TROOF[tm & (cheb <= 5.1)] = 37
    TROOF[tm & (cheb <= 4.4)] = 38
    TROOF[tm & (cheb <= 3.7)] = 40
    TROOF[tm & (rad <= 2.5)] = 44                   # cupola, 4.5 m at its lower edge
    TROOF[tm & (rad <= 1.7)] = 45
    TROOF[tm & (rad <= 0.9)] = 46

    env = np.zeros((nx, nz, NH), bool)
    hh = np.arange(NH) - HOFF
    env |= FOOT[:, :, None] & (hh[None, None, :] >= 0) & (hh[None, None, :] <= T[:, :, None])

    # exposure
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
        e = env & ~nb
        side |= e
        odx += e * dx
        odz += e * dz
    top = env.copy()
    top[:, :, :-1] &= ~env[:, :, 1:]
    inner = env & ~side & ~top

    B = np.zeros((nx, nz, NH), G.dtype)
    touched = np.zeros((nx, nz, NH), bool)

    # ---------------------------------------------------------------- facades
    I, J, HI = np.nonzero(side)
    H = HI - HOFF
    du_ = odx[I, J, HI] * U[0] + odz[I, J, HI] * U[1]
    dv_ = odx[I, J, HI] * V[0] + odz[I, J, HI] * V[1]
    face = np.where(np.abs(dv_) >= np.abs(du_), np.where(dv_ < 0, 0, 1), np.where(du_ < 0, 2, 3))  # S N W E
    uu, vv = u[I, J], v[I, J]
    s = np.where(face <= 1, uu, vv)
    pk = PART[I, J]
    hw = HW[I, J]
    oi = np.clip(I + odx[I, J, HI], 0, nx - 1)
    oj = np.clip(J + odz[I, J, HI], 0, nz - 1)
    out_foot = FOOT[oi, oj] & (PART[oi, oj] != PART[I, J])   # the exposed face looks at another (lower) part
    out_hole = HOLE[oi, oj]
    plaster_face = ((face == 1) & np.isin(pk, (1, 5, 7, 8, 11, 14, 15)) & (vv > 30)) | \
                   ((face == 3) & np.isin(pk, (14, 15))) | ((face == 2) & np.isin(pk, (12, 13)) & (uu < 96)) | \
                   ((face == 1) & np.isin(pk, (14, 15))) | out_hole | ((face == 0) & np.isin(pk, (12, 13)) & (vv > 100)) | \
                   ((face == 1) & (pk == 2))
    # bay rhythm per part: (bay, half window width, [(h0, h1), ...])
    BAYS = {1: (4.5, 1.25, [(2, 6), (8, 10)]), 5: (4.5, 1.25, [(2, 6), (8, 11)]), 11: (4.5, 1.25, [(2, 6), (8, 11)]),
            8: (4.5, 1.25, [(2, 7), (10, 15)]), 7: (6.0, 2.0, [(2, 9)]), 12: (3.6, 0.75, [(1, 3), (5, 6), (9, 10), (13, 14)]),
            13: (3.6, 0.75, [(1, 3), (5, 6), (9, 10), (13, 14)]), 14: (4.0, 1.0, [(1, 3), (5, 6), (9, 10)]),
            15: (4.0, 1.0, [(1, 3), (5, 6), (9, 10)]), 2: (5.0, 1.5, [(18, 19)])}
    bay = np.full(len(I), 4.5)
    half = np.full(len(I), 1.0)
    win = np.zeros(len(I), bool)
    for k, (b, hwid, bands) in BAYS.items():
        m = pk == k
        bay[m], half[m] = b, hwid
        ds = (s[m] % b) - b / 2
        inband = np.zeros(m.sum(), bool)
        for h0, h1 in bands:
            inband |= (H[m] >= h0) & (H[m] <= h1)
        w = inband & (np.abs(ds) < hwid)
        if k in (1, 5, 11):            # round-headed upper windows: narrower top row
            toprow = H[m] == bands[-1][1]
            w &= ~toprow | (np.abs(ds) < 0.6)
        win[m] = w
    ds_all = (s % bay) - bay / 2
    pil = (np.abs(np.abs(ds_all) - bay / 2) < 0.55) & np.isin(pk, list(BAYS))   # pilaster at each bay line
    wall_mat = np.where(plaster_face, plaster, granite)
    band_mat = np.where(plaster_face, trim, pgran)
    mat = np.where(pil & ~plaster_face, pgran, wall_mat)
    mat = np.where(H == hw, band_mat, mat)
    mat = np.where(H == 0, np.where(plaster_face, B_("bricks"), pgran), mat)
    mat = np.where(win & (H < hw), glass, mat)
    # above the cornice: roof slope, or an attic wall where it looks at a lower part of the building
    mans = np.zeros(32, bool)
    for k, p_ in PARTS.items():
        mans[k] = p_[3] == "mansard"
    above = H > hw
    attic = above & out_foot
    dormer = above & ~out_foot & mans[pk] & (H == hw + 2) & (np.abs(ds_all) < 0.6)
    mat = np.where(above & ~out_foot, roofm, mat)
    mat = np.where(attic, np.where((np.abs(ds_all) < 0.8) & (H < T[I, J]), glass, wall_mat), mat)
    mat = np.where(dormer, glass, mat)
    mat = np.where(above & np.isin(pk, (3, 9)), granite, mat)
    # copper caps
    capm = np.isin(pk, (4, 9, 10)) & (H >= hw - 1)
    mat = np.where(capm, copper, mat)
    B[I, J, HI] = mat

    # ---------------------------------------------------------------- roofs
    I2, J2, HI2 = np.nonzero(top & ~side)
    pk2 = PART[I2, J2]
    flat_ = np.zeros(32, bool)
    for k, p_ in PARTS.items():
        flat_[k] = p_[3] == "flat"
    rm = np.where(flat_[pk2], flatm, roofm)
    rm = np.where(np.isin(pk2, (4, 10)) | (np.isin(pk2, (3, 9)) & (d[I2, J2] < 1.5)), copper, rm)
    B[I2, J2, HI2] = rm
    # the round top of the portal: copper on its curved edge as well
    for i, j, hi in zip(*np.nonzero(side & (PART == 3)[:, :, None])):
        if hi - HOFF > 14 and hi - HOFF >= T[i, j] - 1:
            B[i, j, hi] = copper

    # ---------------------------------------------------------------- tower
    tI, tJ, tH = np.nonzero(side & tm[:, :, None])
    for i, j, hi in zip(tI, tJ, tH):
        h = hi - HOFF
        uu1, vv1 = u[i, j], v[i, j]
        f_s = vv1 if abs(uu1 - tc[0]) > abs(vv1 - tc[1]) else uu1      # along the face
        c_s = tc[1] if abs(uu1 - tc[0]) > abs(vv1 - tc[1]) else tc[0]
        ds = f_s - c_s
        corner = abs(ds) > 4.0
        blk = pgran if corner else granite
        if 5 <= h <= 28 and abs(ds) < 0.6:
            blk = glass if h % 4 in (1, 2) else pgran
        if h in (12, 29, 36):
            blk = pgran
        dh = h - CLOCK_H
        if abs(dh) <= 2 and abs(ds) <= 2.1:                            # clock face, 3 m dial in a 5 m frame
            r2 = ds * ds + dh * dh
            blk = B_("black_concrete") if r2 <= 2.2 else pgran
            if (abs(ds) < 0.6 and dh in (2, -2)) or (abs(dh) == 0 and abs(ds) > 1.5):
                blk = B_("yellow_concrete")                            # gilded hour marks
            if (abs(ds) < 0.6 and dh == 1) or (abs(dh) == 0 and 0.4 < ds < 1.6):
                blk = B_("yellow_concrete")                            # hands
            if abs(ds) < 0.6 and dh == 0:
                blk = B_("yellow_concrete")
        B[i, j, hi] = blk
    # balcony ring at h 37 (viewing balconies on every side) and the copper roof
    shaft = tm
    ringm = ndimage.binary_dilation(shaft, ndimage.generate_binary_structure(2, 1)) & ~shaft & ~FOOT
    ringm |= ndimage.binary_dilation(shaft, ndimage.generate_binary_structure(2, 1)) & ~shaft & FOOT & (T < 36)
    for i, j in zip(*np.nonzero(ringm)):
        B[i, j, 36 + HOFF] = pgran
        touched[i, j, 36 + HOFF] = True
    for i, j in zip(*np.nonzero(tm & (TROOF >= 37))):
        for h in range(37, TROOF[i, j] + 1):
            B[i, j, h + HOFF] = copper
            touched[i, j, h + HOFF] = True
    edge37 = tm & (cheb > 4.4)
    for i, j in zip(*np.nonzero(edge37)):                               # railing on the balcony
        B[i, j, 37 + HOFF] = B_("iron_bars[east=true,north=true,south=true,waterlogged=false,west=true]")
    gi, gj = cell(*tc)
    for dx in (-1, 0, 1):                                              # globe on four winged wheels
        for dz in (-1, 0, 1):
            for h in (47, 48):
                if abs(dx) + abs(dz) + (h == 48) <= 2:
                    B[gi + dx, gj + dz, h + HOFF] = copper
                    touched[gi + dx, gj + dz, h + HOFF] = True

    # ---------------------------------------------------------------- floors and voids
    B[inner[:, :, HOFF], HOFF] = floor_c
    hallfloor = inner[:, :, HOFF] & np.isin(PART, (2, 3))
    B[hallfloor & ((WX + WZ) % 6 == 0), HOFF] = floor_d
    ELIEL = zone(3, 37.5, 1.5, 22.5) & (PART == 1)
    LOUNGE = zone(92, 112, 50, 64) & (PART == 12)
    OLYMP = PART == 11
    for k, fl in FLOORS.items():
        for f in fl:
            m = inner[:, :, f + HOFF] & (PART == k)
            if f == 8 and k == 1:
                m &= ~ELIEL
            if f == 8 and k == 5:
                m &= ~EHALL
            if f == 4 and k == 12:
                m &= ~LOUNGE
            B[m, f + HOFF] = floor_c
    # ceiling finish under the vaults of the three halls
    for m in (hall | arch, EHALL, ELIEL):
        for hi in range(HOFF + 5, NH - 1):
            cm = inner[:, :, hi] & m & (~inner[:, :, hi + 1] | (B[:, :, hi + 1] != AIR)) & (B[:, :, hi] == AIR)
            B[cm, hi] = trim

    st4 = ndimage.generate_binary_structure(2, 1)

    def free(f, extra=None):
        m = inner[:, :, f + 1 + HOFF] & (B[:, :, f + 1 + HOFF] == AIR) & (B[:, :, f + 2 + HOFF] == AIR) \
            & (B[:, :, f + HOFF] != AIR)
        return m if extra is None else m & extra

    def put(m, h, blk):
        B[m, h + HOFF] = blk

    def partition(f, m, blk=white, gaps=None, h1=3):
        m = m & inner[:, :, f + 1 + HOFF]
        if gaps is not None:
            m &= ~gaps
        for h in range(f + 1, f + 1 + h1):
            mm = m & (B[:, :, h + HOFF] == AIR) & inner[:, :, h + HOFF]
            put(mm, h, blk)

    def line_u(uc, v0, v1, w=0.5):
        return (np.abs(u - uc) < w) & (v >= v0) & (v < v1)

    def line_v(vc, u0, u1, w=0.5):
        return (np.abs(v - vc) < w) & (u >= u0) & (u < u1)

    def bars_state(m, i, j):
        con = []
        for dx, dz in ((1, 0), (0, -1), (0, 1), (-1, 0)):
            a, b = i + dx, j + dz
            con.append(0 <= a < nx and 0 <= b < nz and bool(m[a, b]))
        return B_("iron_bars[east=%s,north=%s,south=%s,waterlogged=false,west=%s]" % tuple(str(c).lower() for c in con))

    def tables(f, region, lampb=True, px=4, pz=3):
        fr = free(f, region)
        fr &= ndimage.binary_erosion(fr, iterations=1)
        t = fr & (WX % px == 1) & (WZ % pz == 1)
        n = 0
        for i, j in zip(*np.nonzero(t)):
            B[i, j, f + 1 + HOFF] = B_("spruce_slab[type=top,waterlogged=false]")
            if lampb and (WX[i, j] + WZ[i, j]) % 3 == 0:
                B[i, j, f + 2 + HOFF] = B_("lantern[hanging=false,waterlogged=false]")
            for dx, fc in ((-1, "east"), (1, "west")):
                if fr[i + dx, j] and B[i + dx, j, f + 1 + HOFF] == AIR:
                    B[i + dx, j, f + 1 + HOFF] = B_(f"spruce_stairs[facing={fc},half=bottom,shape=straight,waterlogged=false]")
            n += 1
        return n

    # ---- main block, ground floor
    sand = B_("smooth_sandstone")
    arches = zone(-9, 200, 3.5, 9.5) | zone(-9, 200, 13.5, 19.5)
    for uc in (45.8, 66.2):                         # main hall side walls with tall arched openings
        m = line_u(uc, -0.3, 24.0)
        partition(0, m & ~arches, sand, h1=16)
        for h in range(8, 17):
            put(m & arches & inner[:, :, h + HOFF] & (B[:, :, h + HOFF] == AIR), h, sand)
    partition(0, line_v(22.8, 3, 37.5), sand, gaps=zone(15, 21, -99, 999), h1=11)          # Eliel north wall
    partition(0, line_u(37.5, 1, 22.8), sand, gaps=zone(-99, 999, 9, 14), h1=11)            # Eliel east wall
    partition(0, line_u(74.4, 0.5, 20.0), sand, gaps=zone(-99, 999, 6, 13), h1=12)          # ticket hall west wall
    partition(0, line_v(20.0, 74.4, 101), sand, gaps=zone(80, 86, -99, 999) | zone(90, 96, -99, 999), h1=12)
    partition(0, line_u(101.2, 0.5, 20.0), sand, h1=12)
    partition(0, line_v(24.3, 0, 45.8), sand, gaps=zone(8, 16, -99, 999) | zone(30, 40, -99, 999), h1=7)
    partition(0, line_v(24.3, 66.2, 112), sand, gaps=zone(70, 80, -99, 999) | zone(94, 106, -99, 999), h1=7)
    partition(0, line_u(92.0, 24.5, 41.6), sand, gaps=zone(-99, 999, 30, 36), h1=7)       # Rautatientori exit hall
    # main hall: benches, floor stripes, three chandeliers
    nb = 0
    for vc in (4.0, 8.0, 12.0, 16.0):
        for uc in (50.0, 54.0, 58.0, 62.0):
            i, j = cell(uc, vc)
            for dx in (0, 1):
                B[i + dx, j, 1 + HOFF] = B_("spruce_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")
                B[i + dx, j + 1, 1 + HOFF] = B_("spruce_stairs[facing=south,half=bottom,shape=straight,waterlogged=false]")
            nb += 1
    for vc in (-4.0, 6.0, 18.0):
        i, j = cell(56.0, vc)
        hi_top = HOFF + 1
        while hi_top < NH - 1 and B[i, j, hi_top + 1] == AIR and inner[i, j, hi_top + 1]:
            hi_top += 1
        for hi in range(HOFF + 12, hi_top + 1):
            B[i, j, hi] = B_("chain[axis=y,waterlogged=false]")
        for dx, dz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            B[i + dx, j + dz, HOFF + 11] = B_("lantern[hanging=true,waterlogged=false]")
        B[i, j, HOFF + 10] = B_("lantern[hanging=true,waterlogged=false]")
    # departure boards on the hall's north end (hanging black panel)
    bd = line_v(23.5, 50, 62) & inner[:, :, HOFF + 7]
    put(bd, 7, B_("black_concrete"))
    put(bd, 8, B_("black_concrete"))
    # old ticket hall (now a restaurant): green tiled columns, tables
    for uc in (79.0, 84.0, 89.0, 94.0):
        for vc in (4.5, 15.0):
            i, j = cell(uc, vc)
            for h in range(1, 13):
                if inner[i, j, h + HOFF] and B[i, j, h + HOFF] == AIR:
                    B[i, j, h + HOFF] = B_("green_terracotta")
    n_tab = tables(0, zone(75.5, 100.5, 1.5, 19))
    # restaurant Eliel (west hall)
    n_tab += tables(0, zone(4, 36.5, 2, 21.5))
    put(free(0, line_v(20.5, 6, 14)), 1, dark)                         # bar
    # concourse (kiosk hall): kiosks after Nurmesniemi's 1980s kiosks
    nk = 0
    for uc in list(np.arange(28.0, 44.0, 5.0)) + list(np.arange(69.0, 90.0, 5.0)):
        kz = zone(uc, uc + 3, 31, 33)
        fr = free(0, kz)
        put(fr, 1, white)
        put(fr, 2, glass)
        put(fr, 3, B_("red_concrete"))
        nk += 1
    # West exit hall and Rautatientori exit hall: open halls with lights; Olympic hall above the east one
    tables(8, zone(93, 111, 25, 40))

    # ---- presidential lounge (east wing, two storeys, entrances from Rautatientori and the platform)
    put(free(0, LOUNGE), 0, dark)
    put(free(0, LOUNGE & ndimage.binary_erosion(LOUNGE, iterations=2)), 1, B_("red_carpet"))
    partition(0, line_v(64.0, 91, 113), trim, h1=7)
    partition(0, line_v(49.8, 91, 113), trim, h1=7)
    li, lj = cell(102.0, 57.0)
    for hi in range(HOFF + 6, HOFF + 8):
        B[li, lj, hi] = B_("chain[axis=y,waterlogged=false]")
    for dx, dz in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
        B[li + dx, lj + dz, HOFF + 5] = B_("lantern[hanging=true,waterlogged=false]")

    # ---- hotel floors (east wing and railway board building)
    def rooms(f, region, corridor, along_v=True, step=4.0):
        cm = region & corridor
        walls_c = ndimage.binary_dilation(cm, st4) & ~cm & region
        door = ((v if along_v else u) % step > 1.5) & ((v if along_v else u) % step < 2.5)
        partition(f, walls_c & ~door, white)
        cross = region & ~cm & ~walls_c & (np.abs(((v if along_v else u) % step)) < 0.5)
        partition(f, cross, white)

    EW = (PART == 12) & zone(0, 999, 64.5, 127.6)
    for f in (0, 4, 8, 12):
        rooms(f, EW if f else EW & zone(0, 999, 90, 999), zone(100.5, 103.5, -99, 999))
    AD = PART == 13
    adm_corr = zone(103, 106, 130, 216) | zone(153, 156, 130, 216) | zone(103, 156, 143, 146) | zone(103, 156, 208, 211)
    for f in (0, 4, 8, 12):
        rooms(f, AD & (zone(80, 108, 0, 999) | zone(150, 999, 0, 999)), adm_corr, along_v=True)
        rooms(f, AD & zone(108, 150, 0, 999), adm_corr, along_v=False)
    # west wing: Kauppakuja (shops along a corridor) on the ground floor, offices above
    WW = np.isin(PART, (14, 15))
    kuja = zone(8, 12, 41, 171)
    for uc in (7.6, 12.4):
        m = line_u(uc, 44, 168) & WW
        partition(0, m & ((v % 8) < 2.0), white)
        for h in (1, 2, 3):
            put(m & ((v % 8) >= 2.0) & inner[:, :, h + HOFF] & (B[:, :, h + HOFF] == AIR), h, glass)
    partition(0, WW & ~kuja & (np.abs(v % 8) < 0.5), white)
    for f in (4, 8):
        rooms(f, WW, zone(8.5, 11.5, -99, 999), step=5.0)

    # ---------------------------------------------------------------- stair cores (switchback, as in l3_makasiini)
    def core(uc, vc, along, levels, flip=False):
        ci, cj = cell(uc, vc)

        def at(a, b):
            return (ci + b - 2, cj + a - 4) if along == "z" else (ci + a - 4, cj + b - 2)
        asc = ["south", "north"] if along == "z" else ["east", "west"]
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
            for (a, b) in ((0 if la == 1 else 7, 2), (la, 4), (la, 0)):
                i, j = at(a, b)
                oi_, oj_ = at(a + (-1 if a == 0 else 1 if a == 7 else 0), b + (1 if b == 4 else -1 if b == 0 else 0))
                if inner[oi_, oj_, lv + 1 + HOFF] and B[oi_, oj_, lv + HOFF] != AIR and not side[i, j, lv + 1 + HOFF]:
                    B[i, j, lv + 1 + HOFF] = AIR
                    B[i, j, lv + 2 + HOFF] = AIR
                    B[oi_, oj_, lv + 1 + HOFF] = AIR
                    B[oi_, oj_, lv + 2 + HOFF] = AIR
                    break
            if n == len(levels) - 1:
                break
            lane = 1 if la == 1 else 3
            for s_ in range(4):
                a = 2 + s_ if la == 1 else 5 - s_
                i, j = at(a, lane)
                B[i, j, lv + 1 + s_ + HOFF] = B_(f"stone_brick_stairs[facing={asc[0 if la == 1 else 1]},half=bottom,shape=straight,waterlogged=false]")
                for hh_ in range(lv + 2 + s_, lv + 5 + s_):
                    if B[i, j, hh_ + HOFF] != AIR and hh_ <= h1 and not side[i, j, hh_ + HOFF]:
                        B[i, j, hh_ + HOFF] = AIR
        return len(levels)

    cores = [(41.5, 12.0, "z", [0, 4, 8, 12]),            # west part: to the upper floor and the attic
             (70.4, 12.0, "z", [0, 4, 8, 12]),            # east part, beside the main hall
             (96.5, 34.0, "z", [0, 4, 8]),               # Rautatientori exit hall -> Olympic hall
             (95.5, 70.0, "z", [0, 4, 8, 12, 16]),        # east wing
             (95.5, 120.0, "z", [0, 4, 8, 12, 16]),       # east wing, north end
             (160.0, 160.0, "z", [0, 4, 8, 12, 16]),      # railway board building, east arm
             (125.0, 136.0, "x", [0, 4, 8, 12, 16]),      # railway board building, south arm
             (17.0, 60.0, "z", [0, 4, 8]),                # west wing
             (17.0, 140.0, "z", [0, 4, 8])]
    for c in cores:
        core(*c)
    # tower: a stair up the shaft to the clock room (h 28) and the balconies
    core(107.6, 19.0, "z", list(range(0, 33, 4)))

    # ---------------------------------------------------------------- doors
    doors = []

    def door_at(uc, vc, n=2):
        """Door opening (h 1-2) through the outer wall nearest to (uc, vc), n cells wide along the wall."""
        i, j = cell(uc, vc)
        best = None
        for di in range(-3, 4):
            for dj in range(-3, 4):
                a, b = i + di, j + dj
                if 0 <= a < nx and 0 <= b < nz and side[a, b, HOFF + 1] and not np.isin(PART[a, b], (4, 10)):
                    dd = abs(di) + abs(dj)
                    if best is None or dd < best[0]:
                        best = (dd, a, b)
        if best is None:
            return
        _, a, b = best
        fx, fz = int(odx[a, b, HOFF + 1]), int(odz[a, b, HOFF + 1])
        facing = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}.get((fx, fz), "south")
        step = (0, 1) if fx != 0 else (1, 0)
        for k in range(n):
            aa, bb = a + step[0] * k, b + step[1] * k
            if side[aa, bb, HOFF + 1] and side[aa, bb, HOFF + 2]:
                for h in (1, 2):
                    doors.append((aa, bb, h, facing, "left" if k % 2 == 0 else "right"))
                B[aa, bb, HOFF + 3] = glass

    for uc in np.arange(30.0, 90.0, 8.0):                 # concourse -> head platform
        if not 44 < uc < 68:
            door_at(uc, 41.6)
    for uc in (48.0, 52.0, 56.0, 60.0, 64.0):             # main hall -> head platform
        door_at(uc, 41.6)
    door_at(19.0, 0.0)                                    # restaurant entrance on Kaivokatu (OSM: Olivia)
    door_at(76.5, 0.0)                                    # east part door (OSM entrance)
    door_at(104.0, 56.5)                                  # presidential lounge, Rautatientori side (east face)
    door_at(112.8, 58.0)
    door_at(91.0, 58.0)                                   # presidential lounge, platform side
    for vc in (48.8, 102.0, 157.9):                       # west wing west face (OSM entrances B, C, ...)
        door_at(0.0, vc)
    for vc in (53.7, 87.5, 107.6):                        # west wing to the platforms
        door_at(22.7, vc)
    door_at(14.9, 164.1)
    door_at(113.0, 93.0)                                  # east wing, Rautatientori (OSM entrance)
    door_at(130.0, 218.7)                                 # railway board building, Vilhonkatu side
    door_at(167.0, 158.0)                                 # railway board building, east face
    door_at(129.5, 205.0)                                 # courtyard

    # ---------------------------------------------------------------- portals
    # main entrance: big arch window, glazed at v -9, porch and doors under the copper canopy
    def arch_open(du, h, r, spring):
        return (np.abs(du) < r) & (h >= 1) & (h <= spring + np.sqrt(np.clip(r * r - du * du, 0, None)))
    am = zone(44.8, 66.2, -16, -8.0) & (PART == 3)
    for i, j in zip(*np.nonzero(am)):
        du = u[i, j] - 55.5
        for h in range(1, 26):
            hi = h + HOFF
            if not env[i, j, hi]:
                continue
            outer_ = arch_open(du, h, 8.5, 9.0)
            inner_ = arch_open(du, h, 7.5, 9.0)
            if v[i, j] < -9.5:
                if inner_:
                    B[i, j, hi] = AIR
                elif outer_ and v[i, j] < -10.5:
                    B[i, j, hi] = AIR
                elif outer_:
                    B[i, j, hi] = pgran
            elif v[i, j] < -8.5 and inner_:
                if h <= 4:
                    B[i, j, hi] = glass if h >= 3 else AIR
                else:
                    B[i, j, hi] = frame if (int(np.floor(u[i, j])) % 3 == 0 or h % 3 == 0) else glass
    for uc in (49.5, 52.5, 55.5, 58.5, 61.5):
        i, j = cell(uc, -9.0)
        for k in (0, 1):
            for h in (1, 2):
                if B[i + k, j, h + HOFF] == AIR:
                    doors.append((i + k, j, h, "south", "left" if k == 0 else "right"))
    # the clock in the arch glazing, above the canopy (photos)
    for uc in (54.5, 55.5, 56.5):
        for h in (6, 7, 8):
            i, j = cell(uc, -9.0)
            B[i, j, h + HOFF] = B_("black_concrete") if (uc == 55.5 and h == 7) else white
    # canopy over the main doors (copper, with the RAUTATIEASEMA JÄRNVÄGSSTATION band)
    can = zone(45.0, 66.0, -15.6, -8.0) & ~((PART == 3) & (v > -11.4))
    for i, j in zip(*np.nonzero(can)):
        h = 5
        B[i, j, h + HOFF] = copper_slab if v[i, j] > -14.6 else copper
        touched[i, j, h + HOFF] = True
        if v[i, j] < -14.6:
            B[i, j, 4 + HOFF] = copper
            touched[i, j, 4 + HOFF] = True
    # west portal (Asema-aukio / Elielinaukio): arch, doors, canopy
    wm = (PART == 9) & (u < -0.5)
    for i, j in zip(*np.nonzero(wm)):
        dv = v[i, j] - 33.3
        for h in range(1, 18):
            hi = h + HOFF
            if not env[i, j, hi]:
                continue
            if arch_open(dv, h, 4.8, 8.0):
                if u[i, j] < -1.6:
                    B[i, j, hi] = AIR
                else:
                    B[i, j, hi] = AIR if h <= 2 else (frame if (int(np.floor(v[i, j])) % 3 == 0 or h % 3 == 0) else glass)
            elif arch_open(dv, h, 5.8, 8.0) and u[i, j] < -1.6:
                B[i, j, hi] = pgran
    for vc in (30.5, 33.5, 36.5):
        i, j = cell(-1.0, vc)
        for k in (0, 1):
            for h in (1, 2):
                if B[i, j + k, h + HOFF] == AIR and env[i, j + k, h + HOFF]:
                    doors.append((i, j + k, h, "west", "left" if k == 0 else "right"))
    for i, j in zip(*np.nonzero(zone(-6.5, -2.0, 27.0, 39.6) & ~((PART == 9) & (u > -2.7)))):
        if not env[i, j, 5 + HOFF]:
            B[i, j, 5 + HOFF] = copper_slab
            touched[i, j, 5 + HOFF] = True
    # Rautatientori exit: arched doorway in the east face
    em = (PART == 11) & (u > 108.5)
    for i, j in zip(*np.nonzero(em)):
        dv = v[i, j] - 32.0
        for h in range(1, 13):
            hi = h + HOFF
            if side[i, j, hi] and arch_open(dv, h, 4.0, 6.0):
                B[i, j, hi] = AIR if h <= 2 else (frame if h % 3 == 0 else glass)
                if h <= 2 and abs(dv) < 2.6:
                    doors.append((i, j, h, "east", "left" if int(np.floor(v[i, j])) % 2 else "right"))
    for i, j in zip(*np.nonzero(zone(110, 116, 27.0, 37.0) & ~FOOT)):
        B[i, j, 5 + HOFF] = copper_slab
        touched[i, j, 5 + HOFF] = True

    for i, j, h, fc, hinge in doors:
        B[i, j, h + HOFF] = B_(f"oak_door[facing={fc},half={'lower' if h == 1 else 'upper'},hinge={hinge},open=false,powered=false]")

    # ---------------------------------------------------------------- Lantern Carriers (Emil Wikström 1914)
    nstat = 0
    gstone, pgstone = B_("andesite"), B_("polished_andesite")      # light grey granite of the figures
    for us, side_ in STATUES:
        # each figure stands on a granite bracket on the pylon front (v -15.6), facing south (+z), 6 m tall
        i0, j0 = cell(us, -16.0)
        b = 7                                                        # feet at h 7 (photos: above the canopy line)
        figure = []
        for dx in (0, 1):
            for dz in (0, 1):
                for h in range(b, b + 3):
                    figure.append((i0 + dx, j0 + dz, h, gstone))    # robe
                figure.append((i0 + dx, j0 + dz, b + 4, pgstone if dz == 1 else gstone))   # face / head
                figure.append((i0 + dx, j0 + dz, b + 5, gstone))
                figure.append((i0 + dx, j0 + dz, b - 1, pgran))      # bracket
        for dx in (-1, 0, 1, 2):
            for dz in (0, 1):
                figure.append((i0 + dx, j0 + dz, b + 3, gstone))    # shoulders
        for dx in (-1, 2):
            figure.append((i0 + dx, j0 + 1, b + 2, gstone))         # arms
            figure.append((i0 + dx, j0 + 2, b + 2, pgstone))           # hands
        for dx in (0, 1):
            figure.append((i0 + dx, j0 + 2, b + 2, lamp))            # the spherical lamp
        for i, j, h, blk in figure:
            if 0 <= i < nx and 0 <= j < nz:
                B[i, j, h + HOFF] = blk
                touched[i, j, h + HOFF] = True
        nstat += 1

    # ---------------------------------------------------------------- Asematunneli stair
    # grid aligned: lanes along x, steps along +z (south), from the hall floor down to the tunnel level
    si, sj = cell(50.0, 9.5)
    lanes = list(range(si - 3, si + 4))
    nsteps = -TUNNEL_FLOOR - 1                                       # 6 steps
    end_j = cell(50.0, -11.6)[1]
    for k, i in enumerate(lanes):
        rail = k in (0, 6)
        divider = k in (2, 4)
        for n in range(1, nsteps + 1):
            j = sj + n
            h = -n
            if rail or divider:
                blk = pgran
                B[i, j, h + HOFF] = blk
                B[i, j, h + 1 + HOFF] = blk
                for hh_ in range(h + 2, 1):
                    B[i, j, hh_ + HOFF] = AIR if not rail else pgran
                B[i, j, HOFF] = pgran if rail else AIR
                B[i, j, 1 + HOFF] = bars_state(np.zeros((nx, nz), bool), i, j) if rail else B[i, j, 1 + HOFF]
                continue
            stair = "smooth_quartz_stairs" if k in (1, 5) else "stone_brick_stairs"   # escalator lanes / fixed stair
            B[i, j, h + HOFF] = B_(f"{stair}[facing=north,half=bottom,shape=straight,waterlogged=false]")
            for hh_ in range(h + 1, 1):
                B[i, j, hh_ + HOFF] = AIR
            B[i, j, HOFF] = AIR
            B[i, j, h - 1 + HOFF] = stone
        # corridor under the vestibule to the portal front
        for j in range(sj + nsteps + 1, end_j + 1):
            for h in range(TUNNEL_FLOOR, 0):
                B[i, j, h + HOFF] = (pgran if rail else (floor_c if h == TUNNEL_FLOOR else AIR))
            if not rail and (WX[i, j] + WZ[i, j]) % 4 == 0:
                B[i, j, -2 + HOFF] = light
    # railing round the opening on the hall floor (north end open as the way down)
    op = np.zeros((nx, nz), bool)
    for i in lanes:
        for n in range(1, nsteps + 2):
            op[i, sj + n] = True
    rl = ndimage.binary_dilation(op, st4) & ~op
    rl[:, :sj + 1] = False
    for i, j in zip(*np.nonzero(rl)):
        if B[i, j, 1 + HOFF] == AIR and inner[i, j, 1 + HOFF]:
            B[i, j, 1 + HOFF] = bars_state(rl, i, j)
    tunnel_join = (int(WX[si, end_j]), int(WZ[si, end_j]))

    # ---------------------------------------------------------------- lights
    for hi in range(HOFF + 3, NH - 1):
        m = inner[:, :, hi] & (B[:, :, hi] == AIR) & (B[:, :, hi + 1] != AIR) & (WX % 5 == 2) & (WZ % 5 == 2)
        B[m, hi] = light
    for hall_m in (hall | arch, EHALL, ELIEL, PART == 7, PART == 8):
        m = hall_m & inner[:, :, HOFF + 6] & (B[:, :, HOFF + 6] == AIR) & (WX % 5 == 2) & (WZ % 5 == 2)
        B[m, HOFF + 6] = light

    # ---------------------------------------------------------------- platform side: canopies
    shed_n = head_n = cols = 0
    osm = ctx.get("osm") or []
    plat_geoms = []
    for el in osm:
        t = el.get("tags", {})
        if el.get("type") == "way" and t.get("railway") == "platform" and el.get("_closed"):
            pts = ctx["osm_line"](el)
            if len(pts) >= 4:
                plat_geoms.append(Polygon(pts).buffer(0))
    PLAT = ctx["rasterize"](plat_geoms)[x0:x1, z0:z1] if plat_geoms else np.zeros((nx, nz), bool)
    HEAD = zone(22.8, 91.0, 41.6, 60.0) & ~FOOT
    SHED = zone(24.0, 90.5, 60.0, 225.0) & ~FOOT
    gy = ytop[X, Z]

    def place(i, j, y, blk, only_air=True):
        y = int(y)
        hi = y - (yg - HOFF)
        if 0 <= hi < NH and (not only_air or G[X[i, j], Z[i, j], y] == AIR):
            B[i, j, hi] = blk
            touched[i, j, hi] = True
            return True
        return False

    rib = (np.abs(((v - 60.0) % 9.0) - 4.5) > 3.9)
    for i, j in zip(*np.nonzero(SHED)):
        place(i, j, yg + SHED_TOP, steel if rib[i, j] else glass)
        shed_n += 1
    pdist = ndimage.distance_transform_edt(PLAT)
    pmed = PLAT & (pdist >= ndimage.maximum_filter(pdist, size=(5, 1)) - 0.01) & (pdist >= 2)
    for i, j in zip(*np.nonzero(SHED & pmed)):
        place(i, j, yg + SHED_TOP - 1, steel)                     # longitudinal beam over each platform
        if abs(((v[i, j] - 60.0) % 18.0) - 9.0) > 8.4:           # column every 18 m
            for y in range(int(gy[i, j]) + 1, yg + SHED_TOP - 1):
                if place(i, j, y, steel):
                    cols += 1
        elif (WX[i, j] + WZ[i, j]) % 6 == 0:
            place(i, j, yg + SHED_TOP - 2, light)
    for i, j in zip(*np.nonzero(SHED & rib)):
        place(i, j, yg + SHED_TOP - 1, steel)
    hrib = (np.abs((u % 8.0) - 4.0) < 1.6)
    for i, j in zip(*np.nonzero(HEAD)):
        place(i, j, yg + HEAD_TOP, glass if hrib[i, j] and 44 < v[i, j] < 58 else flatm)
        place(i, j, yg + HEAD_TOP - 1, steel if (abs(v[i, j] - 51.0) < 0.6 or abs(v[i, j] - 59.4) < 0.6) else AIR, only_air=True)
        if (WX[i, j] % 5 == 2) and (WZ[i, j] % 5 == 2):
            place(i, j, yg + HEAD_TOP - 1, light)
        head_n += 1
    for uc in np.arange(26.0, 91.0, 8.0):
        for vc in (51.0, 59.4):
            i, j = cell(uc, vc)
            if HEAD[i, j] and G[X[i, j], Z[i, j], int(gy[i, j]) + 1] == AIR:
                for y in range(int(gy[i, j]) + 1, yg + HEAD_TOP - 1):
                    if place(i, j, y, steel):
                        cols += 1

    # ---------------------------------------------------------------- write into the grid
    bld = FOOT
    lab = ctx.get("label")
    lab_id = 0
    cleared = 0
    if lab is not None:
        vals = lab[X[bld], Z[bld]]
        vals = vals[vals > 0]
        if len(vals):
            lab_id = int(np.bincount(vals).argmax())
    if lab_id:
        sliver = (lab[X, Z] == lab_id) & ~bld
        for i, j in zip(*np.nonzero(sliver)):
            x, z = X[i, j], Z[i, j]
            G[x, z, ytop[x, z] + 1:] = AIR
            cleared += 1
    lo = yg - HOFF
    below = bld[:, :, None] & ~env & (hh < 0)[None, None, :] & (B == AIR)
    # keep the Asematunneli stair and corridor open
    shaft = np.zeros_like(below)
    for i in lanes:
        for j in range(sj + 1, end_j + 1):
            shaft[i, j, :HOFF] = True
    B[below & ~shaft] = stone
    for i, j in zip(*np.nonzero(bld)):
        x, z = X[i, j], Z[i, j]
        G[x, z, lo:] = AIR
        G[x, z, lo + 1:lo + NH] = B[i, j, 1:]
        G[x, z, lo] = stone
        ctx["footprint"][x, z] = True
        ctx["tree_skip"][x, z] = True
    oth = touched & ~bld[:, :, None]
    for i, j, hi in zip(*np.nonzero(oth)):
        G[X[i, j], Z[i, j], lo + hi] = B[i, j, hi]

    return dict(name=name, footprint_m2=int(bld.sum()), ground_y=yg, tower_top_y=yg + TOWER_TOP,
                hall_crest_y=yg + 21, portal_crown_y=yg + 25, statues=nstat, tables=n_tab, kiosks=nk, benches=nb,
                shed_cells=shed_n, head_canopy_cells=head_n, canopy_columns=cols, generic_label=lab_id,
                label_slivers_cleared=cleared, asematunneli_join_xz=list(tunnel_join),
                asematunneli_floor_y=yg + TUNNEL_FLOOR,
                notes=["register footprint; heights from the 2024 mesh; tower 48.5 m",
                       "interiors after the published hall sizes and uses (see research.md)"])
