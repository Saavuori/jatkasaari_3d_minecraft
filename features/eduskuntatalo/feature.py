"""Parliament House (Eduskuntatalo), Mannerheimintie 30. J. S. Sirén, 1926-31. Feature eduskuntatalo.

Sources and numbers are in research.md. Frame: u = metres along the long axis from the north end of the register
footprint (building 1031902037) toward the south, v = metres from the back (west) face toward the front on
Mannerheimintie (east). The long axis lies 17.2 degrees east of north.

- Register footprint: the main block with the low side wings, their four sunken courts, and the two pavilions
  beside the front steps. The main block is u 31.8-109.2, v 0-58.7 (77.4 x 58.7 m); the plan (2nd floor,
  Wikimedia Commons) measures 77 x 58 m.
- Heights from the 2024 reality mesh: the terrace and podium at N2000 +18 m (block yg), forecourt +11 (yg - 7),
  main roof +44 (yg + 26), hall roof +37..+41, lantern +47 (yg + 29).
- Front: 14 Corinthian columns (axis spacing 3.33 m, from the plan) on the podium, rising to yg + 13; entablature,
  a band of 16 round windows and the attic above; plain end pavilions; the broad steps down to the forecourt.
- Inside, from the 2nd-floor plan and published photos: the main lobby (1st floor) behind the colonnade, the
  Hall of State (Valtiosali) above it, the round session hall (25 m, galleries, Corinthian columns, dome and
  lantern) at the centre between four light courts, corridors and generic offices, four corner staircases.
"""
import math

import numpy as np
from scipy import ndimage

# frame: NW corner of the register polygon and the direction of its west edge (world x, z)
O_W = (1829.58, -858.14)
DIR = (32.19, 104.04)
POLY_UV = [(0.0, 0.0), (108.9, 0.0), (108.9, 11.9), (108.5, 11.9), (108.5, 15.0), (113.7, 14.9), (113.7, 0.0),
           (140.1, 0.0), (140.1, 65.6), (102.1, 65.6), (102.0, 69.0), (95.6, 68.9), (95.7, 58.9), (97.3, 58.9),
           (97.3, 57.8), (43.0, 57.7), (43.0, 58.9), (44.5, 58.9), (44.4, 68.9), (38.2, 69.0), (38.2, 65.7),
           (0.0, 65.6), (0.0, 62.3), (7.9, 62.2), (7.8, 54.7), (0.0, 54.7)]
MU0, MU1 = 31.8, 109.2          # main block, along u
MV1 = 56.0                      # front wall behind the colonnade
FRONT = 58.7                    # front plane of the pavilions, the entablature and the attic
LOG_U = (47.5, 93.5)            # colonnade (loggia) between the end pavilions
CU = 70.5                       # axis of symmetry
COLS = [CU + (k - 6.5) * 3.33 for k in range(14)]   # 14 column axes (plan)
COL_V = 57.4
HALL = (70.5, 29.0)             # session hall centre (plan, mesh lantern)
R_HALL, R_RING = 12.5, 16.0     # hall radius (25 m), outer radius of the gallery/ring corridor
INNER = (53.0, 88.0, 15.5, 43.0)   # low central block round the hall (roof at +19)
# four light courts: the holes of the register polygon (the 2nd-floor plan agrees, 10 x 11.5-13.5 m)
COURTS = [(43.9, 53.8, 11.3, 24.9), (43.9, 54.0, 29.2, 40.7), (87.1, 97.0, 11.3, 24.9), (87.1, 97.1, 29.2, 40.8)]
WCOURTS = [(6.4, 24.4, 6.1, 19.5), (6.4, 24.4, 30.0, 48.0), (116.0, 134.0, 6.1, 19.6), (122.6, 133.9, 30.1, 48.3)]   # sunken courts of the wings (register holes)
STAIRS = [(33.0, 40.5, 46.5, 55.0, -7), (101.0, 108.5, 46.5, 55.0, -7),          # front corners: from the wings
          (33.0, 40.5, 1.5, 10.0, 0), (101.0, 108.5, 1.5, 10.0, 0)]              # back corners
VALTIO = (50.8, 90.2, 44.5, 56.0)  # Hall of State over the main lobby (plan)
LOBBY = (47.5, 93.5, 40.0, 56.0)
CAFE = (101.3, 108.2, 12.0, 39.0)  # cafe along the south facade, 2nd floor (plan)
FL = (0, 6, 10, 14, 18, 22)        # floor blocks above yg
ROOF = 26
HOFF, NH = 8, 40                   # local height index = h + HOFF, h from -8 to 31


def _poly_mask(u, v, poly):
    import shapely
    from shapely.geometry import Polygon
    return shapely.contains_xy(Polygon(poly), u, v)


def build(ctx):
    import config as C
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    name = "Parliament House (Eduskuntatalo, J. S. Siren 1931)"
    Wg, Dg, Hg = G.shape
    o = np.array(O_W) - (C.GX0, C.GZ0)
    U = np.array(DIR) / np.hypot(*DIR)
    V = np.array([U[1], -U[0]])

    def to_grid(uu, vv):
        return o + U * uu + V * vv

    corners = np.array([to_grid(a, b) for a in (-4, 144) for b in (-3, 85)])
    x0, z0 = int(np.floor(corners[:, 0].min())), int(np.floor(corners[:, 1].min()))
    x1, z1 = int(np.ceil(corners[:, 0].max())) + 1, int(np.ceil(corners[:, 1].max())) + 1
    if x0 < 0 or z0 < 0 or x1 > Wg or z1 > Dg:
        return dict(name=name, notes=["outside this tile grid"])
    nx, nz = x1 - x0, z1 - z0
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    WX, WZ = X + C.GX0, Z + C.GZ0
    rx, rz = X + 0.5 - o[0], Z + 0.5 - o[1]
    u = rx * U[0] + rz * U[1]
    v = rx * V[0] + rz * V[1]
    hsh = ((WX * 73856093) ^ (WZ * 19349663)) & 0xFFFF            # per world cell, for textures

    def box(a, b, c, d):
        return (u >= a) & (u < b) & (v >= c) & (v < d)

    st4 = ndimage.generate_binary_structure(2, 1)
    F = _poly_mask(u, v, POLY_UV)
    M = F & box(MU0, MU1, -1, FRONT)
    LOG = box(*LOG_U, MV1, FRONT)
    PAV = F & ~M & (box(38.2, 44.6, 58.7, 70) | box(95.6, 102.2, 58.7, 70))
    WING = F & ~M & ~PAV
    INN = box(*INNER)
    COURT = np.zeros_like(F)
    for c in COURTS:
        COURT |= box(*c)
    WCT = np.zeros_like(F)
    for c in WCOURTS:
        WCT |= box(*c) & WING
    ST = np.zeros_like(F)
    for a, b, c, d, _ in STAIRS:
        ST |= box(a, b, c, d)
    du, dv = u - HALL[0], v - HALL[1]
    r = np.hypot(du, dv)
    # steps: surface (blocks above yg) of the podium, the upper flight, the landing and the lower flight
    STEPS = ~F & ~M & ((box(43.0, 97.3, 56.0, 60.5) | box(44.6, 95.6, 60.5, 69.0) | box(36.5, 104.5, 69.0, 78.5)))
    Ssurf = np.where(v < 60.5, 0.0, np.where(v < 69, -4 * (v - 60.5) / 8.5,
                     np.where(v < 73, -4.0, -4 - 3 * (v - 73) / 5.5)))
    Ssurf = np.maximum(Ssurf, -7.0)
    FORE = ~F & ~STEPS & box(-3, 143, 65.7, 84)

    # ground: the street level of the podium = the terrace west of the building
    ring = box(40, 100, -6, -2) & ~F
    yg = int(np.median(ytop[X[ring], Z[ring]]))
    lo = yg - HOFF

    ids = {}

    def B_(s):
        if s not in ids:
            ids[s] = P(s)
        return ids[s]

    AIR = 0
    gran, gran2, gdark = B_("white_terracotta"), B_("diorite"), B_("polished_granite")
    fill, calc, quartz = B_("stone"), B_("calcite"), B_("smooth_quartz")
    qslab = B_("smooth_quartz_slab[type=bottom,waterlogged=false]")
    qslab_top = B_("smooth_quartz_slab[type=top,waterlogged=false]")
    glass, roofb, paving = B_("glass"), B_("smooth_stone"), B_("polished_diorite")
    andes, pandes = B_("andesite"), B_("polished_andesite")
    white, cream, oak = B_("white_concrete"), B_("smooth_sandstone"), B_("spruce_planks")
    walnut, carpet, panel = B_("dark_oak_planks"), B_("birch_planks"), B_("light_blue_terracotta")
    gold, light = B_("gold_block"), B_("light[level=15,waterlogged=false]")
    sea = B_("sea_lantern")
    desk = B_("dark_oak_slab[type=top,waterlogged=false]")
    lantern_h = B_("lantern[hanging=true,waterlogged=false]")
    chain = B_("chain[axis=y,waterlogged=false]")
    iron = B_("iron_block")

    B = np.zeros((nx, nz, NH), G.dtype)
    H = np.arange(NH) - HOFF                         # height above yg per index

    def col(m, h0, h1, blk):
        """Set blocks h0..h1 (inclusive, heights above yg) in the cells of mask m."""
        B[m, h0 + HOFF:h1 + HOFF + 1] = blk

    # ------------------------------------------------------------ solid envelope
    env = np.zeros((nx, nz, NH), bool)

    def efill(m, h0, h1):
        env[m, h0 + HOFF:h1 + HOFF + 1] = True

    MW = M & ~LOG
    efill(MW & ~INN & ~COURT, -8, ROOF)
    efill(LOG & M, -8, 0)
    efill(LOG & M, 14, ROOF)
    efill(M & COURT, -8, 6)
    # inner block: flat roof +19, the hall roof rising to the lantern drum
    Rroof = np.where(r < 14, 19 + 3.5 * (14 - r) / 8.4, 19).clip(19, 22)
    efill(M & INN & ~COURT, -8, 19)
    for hh in (20, 21, 22):
        env[:, :, hh + HOFF] |= M & INN & (r < 14) & (Rroof >= hh)
    DRUM = r < 5.6
    efill(DRUM, 23, 28)
    efill(r < 2.6, 29, 29)
    # parapet ring on the main roof
    Mtop = M & ~INN & ~COURT
    edge_m = Mtop & ~ndimage.binary_erosion(Mtop, st4, border_value=0)
    efill(edge_m, ROOF + 1, ROOF + 1)
    # wings, their parapets and sunken courts; pavilions
    efill(WING & ~WCT, -8, 0)
    efill(WING & WCT, -8, -7)
    Wtop = WING & ~WCT
    edge_w = Wtop & ~ndimage.binary_erosion(Wtop | M | PAV, st4, border_value=0) | (
        Wtop & ndimage.binary_dilation(WCT, st4))
    efill(edge_w, 1, 1)
    efill(PAV, -8, 1)
    B[env] = fill

    # ------------------------------------------------------------ interior of the main block
    mid = M & ~COURT & ndimage.binary_erosion(M & ~COURT, st4, border_value=0)    # not an outer/court wall
    d_n, d_s, d_w, d_e = u - MU0, MU1 - u, v, MV1 - v
    dist = np.minimum.reduce([d_n, d_s, d_w, d_e])
    face = np.argmin(np.stack([d_n, d_s, d_w, d_e]), axis=0)          # 0 N, 1 S, 2 W, 3 E
    s_al = np.where(face <= 1, v, u)
    s0 = np.where(face <= 1, 10.0, 40.5)                              # partitions halfway between windows
    phase = np.mod(s_al - s0, 4.0)
    OZ = mid & ~INN & ~ST
    VS = box(*VALTIO) & OZ
    LB = box(*LOBBY) & OZ
    CF = box(*CAFE) & OZ
    corr = (dist >= 7.5) & (dist < 10)
    cwall = ((dist >= 6.5) & (dist < 7.5)) | ((dist >= 10) & (dist < 11))
    door = (phase >= 1.5) & (phase < 2.5)
    part = (dist < 6.5) & (phase < 0.8)
    # floors and storeys
    n_rooms = 0
    for k, f in enumerate(FL):
        top = FL[k + 1] if k + 1 < len(FL) else ROOF
        zone = OZ.copy()
        if f < 14:
            zone &= ~LOG
        if f == 10:
            zone &= ~VS                                               # the Hall of State is two storeys tall
        col(zone, f, f, oak if f > 0 else pandes)
        if f == 0:
            col(LB, 0, 0, pandes)
        room = zone.copy()
        for hh in range(f + 1, top):
            B[room, hh + HOFF] = AIR
        if f == 6:
            for hh in range(10, 14):
                B[VS, hh + HOFF] = AIR
        special = LB if f == 0 else (VS | CF) if f == 6 else (VS if f == 10 else np.zeros_like(OZ))
        gen = zone & ~special
        wall = gen & (cwall | part) & ~(cwall & door)
        col(wall, f + 1, top - 1, white)
        n_rooms += int((gen & ~wall & (dist < 6.5) & (phase >= 1.5) & (phase < 2.5)).sum())
        # floor material: corridors in stone
        col(gen & corr, f, f, pandes)
    # marble patterns: lobby (F1) and Hall of State (F2): grey with white bands every 4 m
    band = (np.mod(u - CU + 0.5, 4.0) < 1.0) | (np.mod(v - 50.0, 4.0) < 1.0)
    col(LB & band, 0, 0, calc)
    col(VS, 6, 6, pandes)
    col(VS & band, 6, 6, calc)
    col(VS, 14, 14, cream)                                            # beamed ceiling
    col(CF, 6, 6, carpet)
    # lobby pillars and the Hall of State chandeliers
    pill = LB & (np.hypot(np.mod(u - CU + 3, 6.0) - 3, v - 47.0) < 0.6)
    col(pill, 1, 5, calc)
    chand = VS & (np.hypot(np.mod(u - CU + 3, 6.0) - 3, v - 50.3) < 0.5)
    col(chand, 13, 13, chain)
    col(chand, 12, 12, lantern_h)

    # basement passages from the front stair halls into the wings, and the wings' floor
    for a, b in ((MU0 - 1.0, 33.5), (108.0, MU1 + 1.0)):
        col(box(a, b, 49.0, 52.0) & (M | WING), -6, -4, AIR)
    Wmid = WING & ~WCT & ndimage.binary_erosion(WING & ~WCT, st4, border_value=0)
    col(Wmid, -7, -7, oak)
    col(Wmid, -6, -1, AIR)
    wpart = Wmid & ((np.mod(u, 6.0) < 0.8) & (np.mod(v, 12.0) >= 1.5)) & ~box(-5, 200, 48, 53)
    col(wpart, -6, -1, white)

    # ------------------------------------------------------------ inner block and the session hall
    IZ = mid & INN
    col(IZ, 0, 0, pandes)
    col(IZ, 1, 5, AIR)
    col(IZ & (r >= R_HALL), 6, 6, pandes)
    col(IZ & (r >= R_HALL), 7, 9, AIR)
    col(IZ & (r >= R_HALL - 0.7), 10, 10, oak)                         # gallery floor / 3rd floor
    col(IZ & (r >= R_RING), 10, 10, pandes)
    col(IZ & (r >= R_HALL - 0.7), 11, 18, AIR)
    col(IZ & (r >= R_RING) & (r < R_RING + 1), 7, 18, white)           # ring wall round the gallery
    ring_door = IZ & (r >= R_RING) & (r < R_RING + 1) & (np.abs(du) < 1.2) | \
        IZ & (r >= R_RING) & (r < R_RING + 1) & (np.abs(dv) < 1.2)
    col(ring_door, 7, 8, AIR)
    col(ring_door, 11, 12, AIR)
    # the hall: floor, tiers, dome
    Hd = 19 + 3 * (1 - (r / R_HALL) ** 2)
    HALLm = IZ & (r < R_HALL - 0.7)
    q = np.array([HALL[0], 19.0])                                     # speaker's place
    qu, qv = u - q[0], v - q[1]
    dq = np.hypot(qu, qv)
    ang = np.degrees(np.arctan2(qu, qv))                              # 0 = toward the members (east)
    tier = 6 + np.clip(((dq - 4) // 5).astype(int), 0, 2)
    tier = np.where(HALLm & (dq >= 4) & (np.abs(ang) <= 85), tier, 6)
    for i, j in zip(*np.nonzero(HALLm)):
        t = int(tier[i, j])
        B[i, j, HOFF + 6:HOFF + t + 1] = fill
        B[i, j, HOFF + t] = carpet
        top = int(np.floor(Hd[i, j]))
        B[i, j, HOFF + t + 1:HOFF + top] = AIR
        B[i, j, HOFF + top] = cream                                     # the yellow dome
    # glass ceiling into the lantern
    col(HALLm & (r < 4.6), 22, 22, glass)
    col(DRUM & (r < 4.6), 23, 27, AIR)
    # lower wall of the hall (blue-grey panels), balustrade and doors
    LW = IZ & (r >= R_HALL - 0.7) & (r < R_HALL + 0.3)
    col(LW, 7, 9, panel)
    col(LW, 11, 11, calc)
    hang = np.degrees(np.arctan2(du, dv))                              # 0 = east, +-180 = west (speaker)
    for a in (60, -60, 120, -120):
        dd = np.abs((hang - a + 180) % 360 - 180)
        col(LW & (dd * np.pi / 180 * R_HALL < 0.8), 7, 8, AIR)
    west = np.abs((hang + 180) % 360 - 180) > 140                     # within 40 deg of west
    # columns round the gallery (16 places, those in front of the speaker's wall left out)
    COLm = np.zeros_like(F)
    ncol_hall = 0
    for k in range(16):
        a = math.radians(k * 22.5 + 11.25)
        cu, cv = HALL[0] + 12.9 * math.sin(a), HALL[1] + 12.9 * math.cos(a)
        if abs(((math.degrees(a) + 180) % 360) - 180) > 140:
            continue
        m = IZ & (np.hypot(u - cu, v - cv) < 0.65)
        if m.any():
            COLm |= m
            ncol_hall += 1
    col(COLm, 11, 17, calc)
    col(COLm, 18, 18, gold)
    # speaker's wall with five niches and gilded statues (Aaltonen)
    SW = IZ & west & (r >= R_HALL - 0.7) & (r < R_HALL + 0.6)
    col(SW, 7, 18, calc)
    col(SW & ~(r >= R_HALL + 0.3), 7, 9, panel)
    for a in (-24, -12, 0, 12, 24):
        aa = math.radians(180 + a)
        cu, cv = HALL[0] + 12.4 * math.sin(aa), HALL[1] + 12.4 * math.cos(aa)
        m = IZ & (np.hypot(u - cu, v - cv) < 0.6)
        col(m, 11, 14, AIR)
        col(m, 11, 12, gold)
    # cornice ring with cove lights under the dome
    cove = IZ & (r >= R_HALL - 1.5) & (r < R_HALL - 0.7)
    for i, j in zip(*np.nonzero(cove)):
        top = int(np.floor(Hd[i, j]))
        B[i, j, HOFF + top - 1] = sea if (WX[i, j] + WZ[i, j]) % 3 == 0 else calc
    # members' seats: arcs round the speaker, desks and chairs, five aisles
    n_seats = 0

    def on_ray(adeg):
        a = math.radians(adeg)
        return np.abs(qu * math.cos(a) - qv * math.sin(a)) < 0.6

    aisle = on_ray(0) | on_ray(40) | on_ray(-40)
    seat_zone = HALLm & (dq >= 4) & (np.abs(ang) <= 85) & ~aisle & (r < R_HALL - 1.0) & ~box(65.4, 75.6, 0, 19.6)
    rowpos = np.mod(dq - 4, 2.0)
    DESK = seat_zone & (rowpos < 0.9)
    CHAIR = seat_zone & (rowpos >= 0.9)
    for i, j in zip(*np.nonzero(DESK)):
        B[i, j, HOFF + int(tier[i, j]) + 1] = desk
    for i, j in zip(*np.nonzero(CHAIR)):
        gx, gz = -qu[i, j] * U[0] - qv[i, j] * V[0], -qu[i, j] * U[1] - qv[i, j] * V[1]   # toward the speaker
        if abs(gx) >= abs(gz):
            fac = "west" if gx > 0 else "east"
        else:
            fac = "north" if gz > 0 else "south"
        B[i, j, HOFF + int(tier[i, j]) + 1] = B_(f"dark_oak_stairs[facing={fac},half=bottom,shape=straight,waterlogged=false]")
        n_seats += 1
    # speaker's podium (walnut), the speaker's chair, the rostrum and the stenographers' table
    POD = HALLm & box(65.5, 75.5, 16.4, 19.5)
    col(POD, 7, 7, walnut)
    col(POD & (v >= 18.5), 8, 8, walnut)
    col(POD & box(69.5, 71.5, 16.4, 17.5), 8, 8, walnut)
    col(POD & box(69.5, 71.5, 16.4, 17.5), 9, 9, B_("dark_oak_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]"))
    ROST = HALLm & box(70.0, 71.0, 19.5, 20.5)
    col(ROST, 7, 8, walnut)
    TAB = HALLm & (np.hypot(u - CU, v - 22.0) < 1.3)
    col(TAB, 7, 7, desk)
    # gallery seats (public and press), two tiers
    gal = IZ & (r >= R_HALL + 0.6) & (r < R_HALL + 2.6) & ~west
    col(gal & (r < R_HALL + 1.6), 11, 11, qslab)
    col(gal & (r >= R_HALL + 1.6), 11, 11, quartz)
    # ------------------------------------------------------------ courts: open above the 2nd floor
    COURT_IN = M & COURT
    col(COURT_IN, 6, 6, glass)
    col(COURT_IN, 7, NH - HOFF - 1, AIR)
    # ------------------------------------------------------------ stair halls: helix of half-blocks
    calc_slab = B_("smooth_quartz_slab[type=bottom,waterlogged=false]")
    for a, b, c, d, base in STAIRS:
        hall = box(a, b, c, d) & M
        col(hall, base + 1, ROOF - 1, AIR)
        col(hall, base, base, pandes)
        pa, pb, pc, pd = a + 1.0, b - 1.0, c + 1.0, d - 1.0          # path rectangle (1 m in from the walls)
        Wp, Hp = pb - pa, pd - pc
        per = 2 * (Wp + Hp)
        ring_c = hall & ~box(a + 2.0, b - 2.0, c + 2.0, d - 2.0)
        for i, j in zip(*np.nonzero(ring_c)):
            uu = min(max(u[i, j], pa), pb)
            vv = min(max(v[i, j], pc), pd)
            # nearest side and perimeter position, clockwise from (pa, pc)
            ds = [abs(vv - pc), abs(uu - pb), abs(vv - pd), abs(uu - pa)]
            sd = int(np.argmin(ds))
            p = [uu - pa, Wp + (vv - pc), Wp + Hp + (pb - uu), 2 * Wp + Hp + (pd - vv)][sd]
            for n in range(6):
                t2 = 2 * base + int(p) + n * int(round(per))
                if t2 > 2 * (ROOF - 4):
                    break
                if t2 <= 2 * base:
                    continue
                yb = t2 // 2
                if t2 % 2 == 0:
                    for hh in (yb - 1, yb):
                        if base <= hh < ROOF:
                            B[i, j, hh + HOFF] = calc
                else:
                    B[i, j, yb + HOFF] = calc
                    B[i, j, yb + 1 + HOFF] = calc_slab
        # the well: a railing at every storey
        well_edge = box(a + 2.0, b - 2.0, c + 2.0, d - 2.0) & hall & ~box(a + 3.0, b - 3.0, c + 3.0, d - 3.0)
        for f in FL:
            if f > base:
                col(well_edge, f + 1, f + 1, B_("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]"))

    # ------------------------------------------------------------ exterior faces
    side = np.zeros_like(env)
    odx = np.zeros(env.shape, np.int8)
    odz = np.zeros(env.shape, np.int8)
    for ddx, ddz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nb = np.zeros_like(env)
        sx = slice(max(ddx, 0), nx + min(ddx, 0))
        tx = slice(max(-ddx, 0), nx + min(-ddx, 0))
        sz = slice(max(ddz, 0), nz + min(ddz, 0))
        tz = slice(max(-ddz, 0), nz + min(-ddz, 0))
        nb[tx, tz] = env[sx, sz]
        # a neighbour counts as outside only if it is outside the envelope and not a carved room
        out = ~nb
        oo = env & out
        side |= oo
        odx += oo * ddx
        odz += oo * ddz
    WCTd = ndimage.binary_dilation(WCT, st4)
    top = env.copy()
    top[:, :, :-1] &= ~env[:, :, 1:]

    # outward normals smoothed over 3 x 3 cells: on a wall at 17 degrees, single cells are open to one side only
    odx_s = ndimage.uniform_filter(odx.astype(np.float32), size=(3, 3, 1), mode="constant")
    odz_s = ndimage.uniform_filter(odz.astype(np.float32), size=(3, 3, 1), mode="constant")

    def face_of(i, j, hi):
        ou = odx_s[i, j, hi] * U[0] + odz_s[i, j, hi] * U[1]
        ov = odx_s[i, j, hi] * V[0] + odz_s[i, j, hi] * V[1]
        if abs(ov) >= abs(ou):
            return "W" if ov < 0 else "E"
        return "N" if ou < 0 else "S"

    def textured(i, j, hi):
        hv = ((int(hsh[i, j]) * 2654435761 + hi * 40503) >> 9) % 100       # varies per block, not per column
        return gran2 if hv < 6 else gdark if hv < 8 else gran

    def win_main(f, s, h, uu, vv):
        """Window pattern of the main block's side, back and court faces."""
        if f in "NS":
            stair = min(abs(s - 5.75), abs(s - 50.75)) < 0.9
            centres = [12.0 + 4.0 * k for k in range(9)]
        else:
            stair = min(abs(s - 36.75), abs(s - 104.75)) < 0.9
            centres = [42.5 + 4.0 * k for k in range(15)]
        if stair:
            return 2 <= h <= 20 and h % 4 != 1
        if min(abs(s - c) for c in centres) >= 0.75:
            return False
        return h in (1, 2, 3, 7, 8, 11, 12, 15, 16, 19, 20, 23, 24)

    n_win = 0
    for i, j, hi in zip(*np.nonzero(side)):
        h = int(H[hi])
        uu, vv = u[i, j], v[i, j]
        f = face_of(i, j, hi)
        s = uu if f in "WE" else vv
        blk = textured(i, j, hi)
        if M[i, j]:
            if h <= 0:
                blk = gdark
            elif INN[i, j] and not COURT[i, j] and 20 <= h <= 22:
                blk = roofb
            elif h == ROOF + 1 or h == ROOF:
                blk = calc if h == ROOF + 1 else gran
            elif COURT[i, j] or INN[i, j] or (vv > 1.5 and vv < 54.5 and MU0 + 1.5 < uu < MU1 - 1.5):
                # faces toward the courts and the inner roof
                if (h - 1) % 4 in (0, 1) and int(np.floor(s)) % 3 != 0 and h < ROOF:
                    blk = glass
            elif f == "E":
                in_log = LOG_U[0] <= uu < LOG_U[1]
                if in_log and vv < MV1 + 0.6 and 1 <= h <= 13:
                    bay = min(range(13), key=lambda k: abs(uu - (COLS[k] + COLS[k + 1]) / 2))
                    cb = (COLS[bay] + COLS[bay + 1]) / 2
                    ds = abs(uu - cb)
                    if h <= 4 and ds < 1.0:
                        blk = AIR if (bay in (5, 6, 7) and h <= 3) else glass
                    elif h == 5 and ds < 0.5:
                        blk = glass
                    elif 7 <= h <= 12 and ds < 0.5:
                        blk = glass
                    else:
                        blk = gdark                                     # the shaded wall behind the columns
                elif h in (14, 15):
                    blk = gran
                elif h == 16 and LOG_U[0] - 1 <= uu < LOG_U[1] + 1:
                    blk = gdark                                         # frieze line over the columns
                elif 17 <= h <= 19 and LOG_U[0] - 1 <= uu < LOG_U[1] + 1:
                    cs = [49.1 + 2.853 * k for k in range(16)]
                    dc = min(abs(uu - c) for c in cs)
                    blk = glass if (h == 18 and dc < 0.5) else calc if dc < 0.5 else gran
                elif h == 21 and LOG_U[0] - 1 <= uu < LOG_U[1] + 1:
                    blk = calc                                         # cornice line over the round windows
            else:
                if win_main(f, s, h, uu, vv):
                    blk = glass
                elif h in (5, 21):
                    blk = calc if h == 21 else blk
        elif WING[i, j] or PAV[i, j]:
            if h == -7 or h == 1:
                blk = gdark if h == -7 else calc
            elif PAV[i, j] and f == "E" and abs(uu - (41.4 if uu < CU else 98.9)) < 1.2 and -6 <= h <= -4:
                blk = AIR                                               # pavilion doors at the forecourt
            elif WCTd[i, j]:
                if -6 <= h <= -2:
                    blk = glass
            elif -6 <= h <= -2 and np.mod(s, 3.5) < 1.6:
                blk = glass                                             # tall arched windows
            elif h == -1 and 0.3 < np.mod(s, 3.5) < 1.3:
                blk = glass
        if blk == glass:
            n_win += 1
        B[i, j, hi] = blk
    # roofs
    for i, j, hi in zip(*np.nonzero(top)):
        h = int(H[hi])
        if M[i, j]:
            if h == ROOF + 1:
                B[i, j, hi] = calc
            elif DRUM[i, j] and h >= 28:
                B[i, j, hi] = roofb if h == 28 else iron
            elif h <= 6 and COURT[i, j]:
                B[i, j, hi] = glass
            elif h >= 19:
                B[i, j, hi] = roofb
        elif PAV[i, j] or WING[i, j]:
            B[i, j, hi] = calc if h == 1 else paving
    # lantern drum: glazed clerestory between posts
    DR = DRUM & (r >= 4.6)
    for i, j in zip(*np.nonzero(DR)):
        post = int((math.degrees(math.atan2(du[i, j], dv[i, j])) + 360) // 12) % 3 == 0
        B[i, j, HOFF + 23] = roofb
        for hh in range(24, 28):
            B[i, j, HOFF + hh] = calc if post else glass
    # roof skylights and vents
    sky = Mtop & ~edge_m & (np.abs(dist - 4.0) < 0.5) & (np.mod(s_al, 4.0) < 1.0)
    col(sky, ROOF, ROOF, glass)
    for (cu, cv) in ((40.0, 28.0), (101.0, 28.0), (60.0, 8.0), (81.0, 8.0), (60.0, 50.0), (81.0, 50.0)):
        vent = Mtop & box(cu - 1, cu + 1, cv - 1, cv + 1)
        col(vent, ROOF + 1, ROOF + 2, gran)
    # podium of the colonnade and the 14 columns with Corinthian capitals
    POD_L = LOG & M
    col(POD_L, 0, 0, quartz)
    col(POD_L, 1, 13, AIR)
    ncol = 0
    for cu in COLS:
        dd = np.hypot(u - cu, v - COL_V)
        m_base = (LOG | STEPS) & (dd < 1.0)
        shaft = (LOG | STEPS) & (dd < 0.62)
        col(m_base, 1, 1, gdark)
        col(shaft, 2, 11, gran)
        col((LOG | STEPS) & (dd < 1.0), 12, 12, calc)                  # bell of the capital
        col((LOG | STEPS) & (np.maximum(np.abs(u - cu), np.abs(v - COL_V)) < 1.4), 13, 13, gran)   # abacus
        ncol += 1
    # a soffit over the loggia: the entablature bottom
    col(POD_L, 14, 14, gran)

    # ------------------------------------------------------------ lights in every carved room
    air = (B == AIR) & np.broadcast_to((M | WING)[:, :, None], B.shape)
    above = np.zeros_like(air)
    above[:, :, :-1] = B[:, :, 1:] != AIR
    grid5 = ((WX % 5 == 0) & (WZ % 5 == 0))[:, :, None]
    lights = air & above & grid5 & (H[None, None, :] >= -6) & (H[None, None, :] <= ROOF - 1)
    B[lights] = light
    # the hall: lights under the dome
    for i, j in zip(*np.nonzero(HALLm & (WX % 4 == 0) & (WZ % 4 == 0))):
        hh = int(np.floor(Hd[i, j])) - 1
        if B[i, j, HOFF + hh] == AIR:
            B[i, j, HOFF + hh] = light

    # ------------------------------------------------------------ flagpoles on the wing terraces (guessed)
    poles = []
    for pu in (34.0, 106.5):
        pm = (WING | PAV) & (np.hypot(u - pu, v - 62.0) < 0.6)
        if pm.any():
            i, j = [int(a[0]) for a in np.nonzero(pm)]
            poles.append((i, j))

    # ------------------------------------------------------------ write into the grid
    own = F | STEPS
    lab = ctx.get("label")
    lab_id = 0
    if lab is not None:
        vals = lab[X[M], Z[M]]
        vals = vals[vals > 0]
        if len(vals):
            lab_id = int(np.bincount(vals).argmax())
    cleared = 0
    if lab_id:
        sliver = (lab[X, Z] == lab_id) & ~own
        for i, j in zip(*np.nonzero(sliver)):
            x, z = X[i, j], Z[i, j]
            G[x, z, ytop[x, z] + 1:] = AIR
            cleared += 1
    for i, j in zip(*np.nonzero(F)):
        x, z = X[i, j], Z[i, j]
        G[x, z, lo:] = AIR
        G[x, z, lo:lo + NH] = B[i, j]
        ctx["footprint"][x, z] = True
        ctx["tree_skip"][x, z] = True
    n_steps = 0
    for i, j in zip(*np.nonzero(STEPS)):
        x, z = X[i, j], Z[i, j]
        t2 = int(round(2 * Ssurf[i, j]))
        yt = yg + t2 // 2
        gy = min(int(ytop[x, z]), yt)
        G[x, z, gy + 1:] = AIR
        G[x, z, gy:yt] = paving
        G[x, z, yt] = quartz
        if t2 % 2:
            G[x, z, yt + 1] = qslab
        n_steps += 1
        # columns stand partly on the podium edge: copy their blocks
        for hi in range(HOFF + 1, NH):
            if B[i, j, hi] != AIR:
                G[x, z, lo + hi] = B[i, j, hi]
    for i, j in zip(*np.nonzero(FORE)):
        x, z = X[i, j], Z[i, j]
        gy = int(ytop[x, z])
        if abs(gy - (yg - 7)) <= 2:
            G[x, z, gy + 1:] = AIR
            G[x, z, gy] = andes
    for pu in (50.0, 91.0):
        pm = FORE & (np.hypot(u - pu, v - 80.0) < 0.6)
        if pm.any():
            i, j = [int(a_[0]) for a_ in np.nonzero(pm)]
            x, z = X[i, j], Z[i, j]
            gy = int(ytop[x, z])
            if abs(gy - (yg - 7)) <= 2:
                G[x, z, gy + 1:gy + 6] = B_("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
                G[x, z, gy + 6] = B_("lantern[hanging=false,waterlogged=false]")
    for i, j in poles:
        x, z = X[i, j], Z[i, j]
        base = yg + 1 if not PAV[i, j] else yg + 2
        G[x, z, base:base + 18] = B_("iron_bars[east=false,north=false,south=false,waterlogged=false,west=false]")
        G[x, z, base + 18] = B_("lightning_rod[facing=up,powered=false,waterlogged=false]")
        for k in range(3):
            G[x + 1 if x + 1 < Wg else x, z, base + 15 - k] = B_("white_wool") if k != 1 else B_("blue_wool")
    return dict(name=name, footprint_m2=int(F.sum()), ground_y=yg, forecourt_y=yg - 7, roof_y=yg + ROOF,
                lantern_top_y=yg + 29, floors_y=[yg + f for f in FL], columns=ncol, hall_columns=ncol_hall,
                seats=n_seats, rooms=n_rooms, windows=n_win, steps_cells=n_steps, generic_label=lab_id,
                label_slivers_cleared=cleared,
                notes=["register footprint (main block, wings, pavilions); heights from the 2024 mesh",
                       "plan: 2nd floor (Commons, Eduskuntatalon_toinen_kerros.jpg); interiors partly generic"])
