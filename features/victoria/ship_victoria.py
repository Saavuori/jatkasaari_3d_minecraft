"""Tallink's cruise ferry Victoria I, moored at West Terminal 2 (Länsiterminaali 2), berth LJ8.

Called from landmarks.build_landmarks(ctx):  build_victoria(ctx) -> report dict.
Research and sources: data/raw/victoria/victoria_research.md

Ship (Aker Finnyards Rauma 2004, Romantika class): LOA 192.9 m, beam 29 m, draught 6.5 m, 12 decks.
Berth: since 5 Aug 2026 Victoria I uses berth LJ8 on the west side of the T2 pier (shared with Eckerö's
Finlandia), port side to the quay, stern to the linkspan at the north end of the berth (loading over the
stern ramp), bow to the south-south-west. The quay line and the linkspan face were measured from the 5 cm
2026 orthophoto (data/raw/victoria/ortho_LJ8_25cm.jpg, ortho_LJ8_ramp_10cm.jpg).

Ship frame: s = metres forward of the stern transom, t = metres to starboard of the centreline
(starboard faces the open water, port faces the quay). Heights: waterline = top of the water block y 62,
so a point h metres above the waterline is block y = 63 + h. Deck heights were scaled from a broadside
photo (Commons "Victoria I - 20251209 - 01.jpg", 0.119 m/px after zoom).
"""
import numpy as np

# ---------------------------------------------------------------- placement (MC x/z, measured 2026 photo)
QUAY_DIR = np.array([-0.534, 1.0]) / np.hypot(0.534, 1.0)  # LJ8 quay edge, from the linkspan toward the pier tip
QUAY_STERN = np.array([796.8, 1682.0])                     # quay edge at the linkspan face (stern position)
GAP = 1.0                                                  # fenders: hull side to quay edge

LOA, BEAM = 193.0, 29.0
HALF = BEAM / 2
KEEL_Y = 57            # 6.5 m draught below the waterline (y 62 top)
S0 = 0.5               # transom (linkspan face at s = 0)

# floors (block y) and the deck each one carries
FLOORS = {65: "3", 71: "5", 74: "6", 77: "7", 81: "8", 84: "9", 87: "10", 90: "11", 93: "roof"}
DECK_ROWS = {"3": (66, 70), "5": (72, 73), "6": (75, 76), "7": (78, 80), "8": (82, 83), "9": (85, 86),
             "10": (88, 89), "11": (91, 92)}
FRONT_D = {"6": 17.5, "7": 19.5, "8": 21.3, "9": 23.0, "10": 24.7}   # superstructure fronts, metres from the bow
AFT_S = {"6": 0.0, "7": 3.0, "8": 3.0, "9": 8.0, "10": 31.0}         # aft ends, metres from the stern
RECESS = (39.0, 100.0, 9.5)          # lifeboat / embarkation recess on deck 7: s range, inner |t|
BOATS = [(50.7, 61.4), (62.6, 73.3), (74.6, 85.4)]   # three enclosed lifeboats per side
RESCUE = (89.0, 95.0)
FUNNEL = dict(base=91, top=102, front0=71.0, front1=61.0, aft0=47.0, aft1=50.0, hw0=4.5, hw1=3.5, v_s=56.0)
MAST_S = 145.0
HELI = (104.0, 8.5)
STAIRS = {22.0: 87, 88.0: 90, 150.0: 90}   # stairwell s -> top floor it reaches (ladder from the car deck)
GANGWAY_S = (34.0, 36.5)                   # new port-side entrance on deck 7 aft (2026), gangway to the quay

FONT = {  # 6 rows, top first
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#"],
    "L": ["#...", "#...", "#...", "#...", "#...", "####"],
    "I": ["#", "#", "#", "#", "#", "#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"],
    "K": ["#...#", "#..#.", "###..", "#..#.", "#...#", "#...#"],
}
TALLINK_S = 92.0      # centre of the hull lettering (s), rows y 67..72


def _text_bitmap(word):
    cols = []
    for i, ch in enumerate(word):
        g = FONT[ch]
        if i:
            cols.append([False] * 6)
        for c in range(len(g[0])):
            cols.append([g[r][c] == "#" for r in range(6)])
    return np.array(cols, bool)          # [col, row]


def _stem(y):
    """s of the stem at height y (raked bow)."""
    if y >= 74:
        return LOA
    if y >= 62:
        return 189.0 + 4.0 * (y - 62) / 12
    return 184.0 + 5.0 * (y - 57) / 5


def _taper(y):
    """bow entrance length at height y (fuller at deck level: flare)."""
    if y >= 74:
        return 40.0
    if y >= 62:
        return 52.0 - 12.0 * (y - 62) / 12
    return 60.0 - 8.0 * (y - 57) / 5


def _half(s, y):
    d = _stem(y) - s
    f = np.clip(d / _taper(y), 0, 1)
    h = HALF * (1 - (1 - f) ** 2)
    r = 2.5                                         # rounded transom corners
    ss = np.clip(s - S0, 0, r)
    h = np.minimum(h, HALF - r + np.sqrt(np.maximum(r * r - (r - ss) ** 2, 0)))
    h = h - {57: 2.5, 58: 1.0, 59: 0.3}.get(y, 0.0)  # bilge
    return np.where((s >= S0) & (d >= 0), h, -1.0)


def build_victoria(ctx):
    G, P = ctx["G"], ctx["P"]
    W, D, H = G.shape
    import config as Cfg
    off = np.array([Cfg.GX0, Cfg.GZ0], float)      # tiled build: QUAY_STERN is world x, z; shift into the tile grid
    u = QUAY_DIR
    w = np.array([-u[1], u[0]])                    # starboard (toward the water)
    C0 = QUAY_STERN - off + w * (GAP + HALF)       # centreline at the transom
    bow = C0 + u * LOA

    # local box
    corners = np.array([C0 + u * s + w * t for s in (-12, LOA + 5) for t in (-35, 20)])
    x0, z0 = np.floor(corners.min(0)).astype(int)
    x1, z1 = np.ceil(corners.max(0)).astype(int) + 1
    if x0 < 0 or z0 < 0 or x1 > W or z1 > D:       # build the whole ship in one tile grid, never a cut one
        return dict(name="Victoria I (Tallink)", notes=["outside this tile grid"])
    x0, z0, x1, z1 = max(x0, 0), max(z0, 0), min(x1, W), min(z1, D)
    X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
    rel = np.stack([X + 0.5 - C0[0], Z + 0.5 - C0[1]], -1)
    s, t = rel @ u, rel @ w
    at = np.abs(t)
    dbow = LOA - s

    b = {k: P(v) for k, v in dict(
        air="air", white="white_concrete", red="red_concrete", blue="blue_concrete", navy="blue_concrete",
        win="black_stained_glass", glass="glass", green="green_concrete", lgray="light_gray_concrete",
        gray="gray_concrete", black="black_concrete", orange="orange_concrete", cyan="cyan_concrete",
        lblue="light_blue_concrete", yellow="yellow_concrete", fill="smooth_stone",
        quartz="smooth_quartz", diorite="polished_diorite", oak="oak_planks", spruce="spruce_planks",
        dark="dark_oak_planks", carpet="red_carpet", wool="white_wool", barrel="barrel[facing=up,open=false]",
        table="spruce_slab[type=top,waterlogged=false]", chair="spruce_slab[type=bottom,waterlogged=false]",
        lantern="sea_lantern", light="light[level=15,waterlogged=false]",
        ladder="ladder[facing=south,waterlogged=false]").items()}

    # ---------------------------------------------------------------- envelope per level
    def plan(deck):
        hd = _half(s, 74)
        m = at <= hd
        if deck in FRONT_D:
            m &= dbow >= FRONT_D[deck] + 5.0 * (t / HALF) ** 2
            m &= s >= AFT_S[deck] + 4.0 * (t / HALF) ** 4
        if deck == "7":
            m &= ~((s >= RECESS[0]) & (s <= RECESS[1]) & (at > RECESS[2]))
        if deck == "11":
            m = (at <= 9.5) & (s >= 113) & (s <= 166 - 3.0 * (t / 9.5) ** 2)
        return m

    plans = {k: plan(k) for k in ("6", "7", "8", "9", "10", "11")}

    def envelope(y):
        if y < 74:
            return at <= _half(s, y)
        if y == 74:
            return at <= _half(s, 74)
        for yf, deck in FLOORS.items():
            if deck in DECK_ROWS and DECK_ROWS[deck][0] <= y <= DECK_ROWS[deck][1]:
                return plans[deck]
        # floor levels: union of the deck below and the deck above
        below = {77: "6", 81: "7", 84: "8", 87: "9", 90: "10", 93: "11"}[y]
        above = FLOORS[y]
        m = plans[below].copy()
        if above in plans:
            m |= plans[above]
        return m

    Y0, Y1 = KEEL_Y, 94
    S = {y: envelope(y) for y in range(Y0, Y1)}
    S[Y1] = np.zeros_like(S[Y0])

    def outer_of(m):
        inner = m.copy()
        inner[1:, :] &= m[:-1, :]
        inner[:-1, :] &= m[1:, :]
        inner[:, 1:] &= m[:, :-1]
        inner[:, :-1] &= m[:, 1:]
        inner[0, :] = inner[-1, :] = inner[:, 0] = inner[:, -1] = False
        return m & ~inner

    # windows / livery helpers ------------------------------------------------
    smod = np.mod(s, 3.0)
    small3 = (smod >= 1.0) & (smod < 2.0)
    small2 = np.mod(s, 2.0) < 1.0
    letters = _text_bitmap("TALLINK")
    ncol = letters.shape[0]
    col_port = np.floor(TALLINK_S + ncol / 2 - s).astype(int)      # port: reads bow -> stern
    col_stbd = np.floor(s - (TALLINK_S - ncol / 2)).astype(int)    # starboard: reads stern -> bow
    col = np.where(t < 0, col_port, col_stbd)
    in_text = (col >= 0) & (col < ncol)
    colc = np.clip(col, 0, ncol - 1)
    # bow decoration: a teal fan (sea shell) on both bows
    fan_s, fan_r = 160.0, 7.0

    def wall_block(y, m_out):
        """block ids for exterior wall cells at an interior row y."""
        out = np.full(s.shape, b["white"], np.uint16)
        side = at > 8.0
        if y <= 62:
            out[:] = b["red"]
            return out
        if y <= 73:                               # hull
            if 67 <= y <= 72:
                row = 72 - y
                hit = in_text & letters[colc, row] & side
                out[hit] = b["navy"]
            r = np.hypot(s - fan_s, (y - 63) * 1.0)
            ang = np.degrees(np.arctan2(y - 63, s - fan_s))
            fan = (r <= fan_r) & (y >= 63) & side
            ray = (np.mod(ang, 18.0) < 9.0)
            out[fan & ray] = b["cyan"]
            out[fan & ~ray & (r > 2)] = b["lblue"]
            dash = side & (s > 130) & (s < 151) & (np.mod(s + 2.0 * (y - 63), 7.0) < 1.0) & (y >= 66) & (y <= 69)
            out[dash] = b["lblue"]
            if y == 72:
                wn = small3 & (s > 5) & (s < 140) & ~(in_text & side)
                out[wn & m_out] = b["win"]
            return out
        deck = next(k for k, (a, c) in DECK_ROWS.items() if a <= y <= c)
        if deck in FRONT_D:
            front = dbow < FRONT_D[deck] + 9.0
            aft = s < AFT_S[deck] + 7.0
        else:
            front = np.zeros(s.shape, bool)
            aft = front
        rows_front = {"6": (75,), "7": (78, 79), "8": (82,), "9": (85,), "10": (88, 89), "11": (91,)}
        if y in rows_front.get(deck, ()):
            out[front] = b["win"]
        if deck == "6" and y == 75:
            out[(s >= 102) & (s <= 153) & side] = b["win"]
            out[small3 & ((s < 102) | (s > 153)) & side & ~front] = b["win"]
        if deck == "7" and y in (78, 79):
            out[(s >= 105) & (s <= 156) & side] = b["win"]
            out[(y == 78) & small3 & (s < 39) & side] = b["win"]
            out[aft & (y == 78)] = b["win"]
        if deck == "8" and y == 82:
            out[small2 & side & ~front] = b["win"]
            out[aft] = b["win"]
        if deck == "9" and y == 85:
            out[(s >= 10) & (s <= 100) & side] = b["win"]
            out[small2 & (s > 100) & side & ~front] = b["win"]
            out[aft] = b["win"]
        if deck == "10" and y == 88:
            out[(np.mod(s, 4.0) < 1.0) & side & ~front] = b["win"]
        if deck == "11" and y == 91:
            out[side | ~front] = b["win"]
            out[front] = b["win"]
        return out

    # interior furniture ------------------------------------------------------
    xm6, zm6 = (X % 6 == 0), (Z % 6 == 0)
    near_stairs = np.zeros(s.shape, bool)
    for ss in STAIRS:
        near_stairs |= (np.abs(s - ss) < 3.5) & (at < 5.5)

    def cabins(y, ya):
        """cabin deck: two corridors (3 <= |t| < 5.5) between solid cabin blocks with door panels every 3 m;
        the corridors meet in a lobby at each stairwell."""
        out = np.full(s.shape, b["white"], np.uint16)
        corridor = (at >= 3.0) & (at < 5.5)
        out[corridor | near_stairs] = 0
        doors = (((at >= 5.5) & (at < 6.9)) | ((at >= 1.6) & (at < 3.0))) & (smod >= 1.0) & (smod < 2.0)
        out[doors & ~near_stairs] = b["spruce"]
        return out

    def furnish(deck, y, inner):
        ya, yb = DECK_ROWS[deck]
        out = np.zeros(s.shape, np.uint16)
        k = y - ya
        if deck == "3":                           # car deck: parked cars in 3 m lanes
            lane = np.round(t / 3.0)
            dt = t - lane * 3.0
            slot = np.floor((s - 6) / 5.5)
            ds = (s - 6) - slot * 5.5
            rnd = (np.abs(np.sin(lane * 12.9898 + slot * 78.233)) * 43758.5453) % 1.0
            car = (np.abs(dt) < 0.9) & (ds < 4.3) & (rnd < 0.45) & (s > 8) & (dbow > 30) & (at < 12)
            colors = np.array([b["red"], b["blue"], b["white"], b["black"], b["gray"], b["lblue"]], np.uint16)
            cc = colors[(rnd * 1000).astype(int) % len(colors)]
            if k == 0:
                out[car] = cc[car]
            elif k == 1:
                cab = car & (ds > 0.8) & (ds < 3.3)
                out[cab] = b["win"]
        elif deck in ("5", "8", "9"):
            out = cabins(y, ya)
        elif deck == "6":
            shop = (s >= 110) & (s < 150)
            shelf = shop & (Z % 3 == 0) & (X % 7 != 0) & (at < 11)
            out[shelf & (k == 0)] = b["barrel"]
            desk = (s >= 96.5) & (s < 97.5) & (at < 5)
            out[desk & (k == 0)] = b["dark"]
            cafe = (s >= 60) & (s < 85)
            out[cafe & (k == 0) & (X % 4 == 0) & (Z % 4 == 0)] = b["table"]
            out[cafe & (k == 0) & (X % 4 == 1) & (Z % 4 == 0)] = b["chair"]
            out[cafe & (k == 0) & (X % 4 == 3) & (Z % 4 == 0)] = b["chair"]
            conf = (s >= 150) & (np.mod(s, 8.0) < 1.4) & (at > 3)
            out[conf] = b["white"]
            aftc = cabins(y, ya)
            out = np.where(s < 55, aftc, out).astype(np.uint16)
        elif deck == "7":
            dining = (s >= 120) & (s < 175)
            out[dining & (k == 0) & (X % 4 == 0) & (Z % 4 == 0)] = b["table"]
            out[dining & (k == 0) & (X % 4 == 1) & (Z % 4 == 0)] = b["chair"]
            out[dining & (k == 0) & (X % 4 == 3) & (Z % 4 == 0)] = b["chair"]
            buffet = (s >= 158) & (s < 172) & (np.abs(at - 4.0) < 0.6)
            out[buffet & (k == 0)] = b["quartz"]
            pub = (s >= 100) & (s < 120)
            bar = pub & (((s >= 108) & (s < 109) & (at < 6)) | ((np.abs(at - 6) < 0.6) & (s >= 104) & (s < 109)))
            out[bar & (k == 0)] = b["dark"]
            out[pub & (k == 0) & (X % 4 == 2) & (Z % 4 == 2) & ~bar] = b["table"]
            casino = (s >= 39) & (s < 100) & (at < RECESS[2] - 1)
            out[casino & (k == 0) & (X % 5 == 0) & (Z % 3 == 0)] = b["green"]
            disco_bar = (s >= 30) & (s < 31) & (at < 7)
            out[disco_bar & (k == 0)] = b["dark"]
        elif deck == "10":
            out = cabins(y, ya)
            console = (dbow >= FRONT_D["10"] + 3) & (dbow < FRONT_D["10"] + 4) & (at < 12)
            out[console & (k == 0)] = b["gray"]
            bridge = dbow < FRONT_D["10"] + 3.0
            out[bridge & ~console] = 0
        if deck in ("8",):
            cab = (s >= 3) & (s < 20) & (at < 12)        # Starlight cabaret (aft, decks 8-9)
            out[cab] = 0
            if k == 0:
                out[cab & (s < 7)] = b["dark"]          # stage
                out[cab & (s >= 9) & (np.mod(s, 2.0) < 1.0) & (at < 9)] = b["carpet"]
        if deck == "9":
            cab = (s >= 8) & (s < 20) & (at < 12)
            out[cab] = 0
        if k == yb - ya:                                   # lights under the ceiling
            lt = inner & (((X * 3 + Z) % 7 == 0) if deck in ("5", "8", "9", "10") else (xm6 & zm6)) & (out == 0)
            out[lt] = b["light"]
        return out

    def floor_block(y, exposed, deck_above):
        out = np.full(s.shape, b["white"], np.uint16)
        if deck_above == "3":
            out[:] = b["gray"]
            lane = np.abs(t - (np.floor(t / 3.0) * 3.0 + 1.5)) < 0.5
            out[lane & (at < 12) & (s > 3) & (dbow > 28)] = b["yellow"]
        elif deck_above in ("5", "8", "9", "10", "11"):
            out[:] = b["diorite"]
            corr = ((at >= 3) & (at < 5.5))
            out[corr] = b["dark"]
        elif deck_above == "6":
            out[:] = b["quartz"]
            out[(s >= 110) & (s < 150)] = b["diorite"]
        elif deck_above == "7":
            out[:] = b["oak"]
            out[(s >= 100) & (s < 120)] = b["spruce"]
            disco = (s < 39)
            out[disco] = b["black"]
            out[disco & (X % 3 == 0) & (Z % 3 == 0)] = b["lantern"]
        if deck_above == "8":
            out[(s >= 3) & (s < 20)] = b["dark"]
        # open decks
        ex = np.full(s.shape, b["white"], np.uint16)
        if y == 74:
            ex[:] = b["lgray"]                      # foredeck (mooring deck)
        elif y == 77:
            ex[(s >= RECESS[0]) & (s <= RECESS[1])] = b["green"]    # embarkation deck by the lifeboats
        elif y == 87:
            ex[s < AFT_S["10"] + 1] = b["green"]                      # aft sun deck
        elif y == 90:
            r = np.hypot(s - HELI[0], t)
            ex[r <= HELI[1]] = b["gray"]                              # helideck
            ex[(r <= HELI[1]) & (r > HELI[1] - 1)] = b["yellow"]
            a = s - HELI[0]
            hh = (np.abs(a) < 3.2) & ((np.abs(t - 2.2) < 0.6) | (np.abs(t + 2.2) < 0.6))
            hh |= (np.abs(a) < 0.6) & (at < 2.2)
            ex[hh & (r <= HELI[1])] = b["white"]
        return np.where(exposed, ex, out).astype(np.uint16)

    # ---------------------------------------------------------------- write the hull and superstructure
    sub = G[x0:x1, z0:z1]
    water_id = P("water[level=0]")
    land = np.zeros(s.shape, bool)
    for y in range(Y0, Y1 + 1):
        m = S[y]
        if not m.any():
            continue
        if y <= 65:
            land |= m & (sub[:, :, y] != water_id) & (sub[:, :, y] != 0)
        m_out = outer_of(m)
        col_y = sub[:, :, y]
        if y < 65:                                 # solid bottom
            fill = np.where(m_out, wall_block(y, m_out), b["fill"]).astype(np.uint16)
            col_y[m] = fill[m]
        elif y in FLOORS:
            exposed = m & ~S[y + 1]
            fb = floor_block(y, exposed, FLOORS[y])
            fb = np.where(m_out & ~exposed, b["white"], fb).astype(np.uint16)
            col_y[m] = fb[m]
        else:
            deck = next(k for k, (a, c) in DECK_ROWS.items() if a <= y <= c)
            wb = wall_block(y, m_out)
            inner = m & ~m_out
            fur = furnish(deck, y, inner)
            blk = np.where(m_out, wb, fur).astype(np.uint16)
            col_y[m] = blk[m]
        sub[:, :, y] = col_y
    # clear anything above the ship's envelope inside its outline (water / old blocks)
    allm = np.zeros(s.shape, bool)
    for y in range(Y0, Y1):
        allm |= S[y]
    for y in range(Y1 + 1, min(Y1 + 12, H)):
        lay = sub[:, :, y]
        lay[allm] = 0
        sub[:, :, y] = lay

    # Starlight cabaret: double height (no deck-9 floor over the aft lounge)
    cab = (s >= 8) & (s < 20) & (at < 11) & ~outer_of(S[84])
    lay = sub[:, :, 84]
    lay[cab & S[84]] = 0
    sub[:, :, 84] = lay

    # stern door: open car deck toward the linkspan
    door = (s < S0 + 2.0) & (at < 8.5) & S[66]
    for y in range(66, 71):
        lay = sub[:, :, y]
        lay[door] = 0
        sub[:, :, y] = lay

    # ---------------------------------------------------------------- lifeboats in the deck-7 recess
    rec = (s >= RECESS[0]) & (s <= RECESS[1]) & (at > RECESS[2]) & (at <= _half(s, 74))
    boat = np.zeros(s.shape, bool)
    for a0, a1 in BOATS:
        boat |= (s >= a0) & (s < a1) & (at >= 11.5)
    resc = (s >= RESCUE[0]) & (s < RESCUE[1]) & (at >= 12.0)
    boat &= rec
    resc &= rec
    for y, blk in ((78, b["orange"]), (79, b["orange"]), (80, b["white"])):
        lay = sub[:, :, y]
        lay[boat] = blk
        if y == 78:
            lay[resc] = b["navy"]
        sub[:, :, y] = lay

    # ---------------------------------------------------------------- railings around open decks
    bars_mask = np.zeros(sub.shape[:2] + (Y1 + 2 - Y0,), bool)
    bulwark = []
    for y in FLOORS:
        if y < 74:
            continue
        m = S[y]
        exposed = m & ~S[y + 1]
        edge = exposed & outer_of(m)
        if y == 77:
            edge = exposed & (outer_of(m) | (rec & (at >= 11.0) & ~boat & ~resc))
            edge &= ~boat & ~resc
        if y == 74:
            bulwark.append((y + 1, edge))
            continue
        bars_mask[:, :, y + 1 - Y0] |= edge
    for y, edge in bulwark:
        lay = sub[:, :, y]
        lay[edge & (lay == 0)] = b["white"]
        sub[:, :, y] = lay

    # ---------------------------------------------------------------- funnel, pipes, mast
    F = FUNNEL
    for y in range(F["base"], F["top"] + 1):
        f = (y - F["base"]) / (F["top"] - F["base"])
        fr = F["front0"] + (F["front1"] - F["front0"]) * f
        af = F["aft0"] + (F["aft1"] - F["aft0"]) * f
        hw = F["hw0"] + (F["hw1"] - F["hw0"]) * f
        mid, hl = (fr + af) / 2, (fr - af) / 2
        m = (np.abs(s - mid) <= hl) & (at <= hw * np.sqrt(np.clip(1 - (np.abs(s - mid) / hl) ** 4, 0, 1)))
        mo = outer_of(m)
        blk = np.full(s.shape, b["white"], np.uint16)
        a = s - F["v_s"]
        h = y - F["base"]
        hv = 0.75 * np.abs(a) - 0.5 + np.where(a > 0, 0.0, 0.6)
        red = (h >= hv) & (h < hv + 2.0)
        blu = (h >= hv + 3.0) & (h < hv + 5.0)
        blk[mo & red] = b["red"]
        blk[mo & blu] = b["navy"]
        if y == F["top"]:
            blk[m] = b["gray"]
        lay = sub[:, :, y]
        lay[m] = blk[m]
        sub[:, :, y] = lay
        if y == F["top"]:
            topm = m
    pipes = topm & (s >= 52) & (s <= 59) & (at < 2.2) & ((X + Z) % 2 == 0)
    for y in range(F["top"] + 1, F["top"] + 4):
        lay = sub[:, :, y]
        lay[pipes] = b["black"]
        sub[:, :, y] = lay
    mast = (np.abs(s - MAST_S) < 0.71) & (at < 0.71)
    for y in range(94, 102):
        lay = sub[:, :, y]
        lay[mast] = b["white"]
        if y == 99:
            lay[(np.abs(s - MAST_S) < 0.6) & (at < 4.0)] = b["white"]
        if y == 101:
            lay[(np.abs(s - MAST_S) < 0.6) & (at < 2.0)] = b["lgray"]
        sub[:, :, y] = lay
    lay = sub[:, :, 102]
    lay[mast] = b["lantern"]
    sub[:, :, 102] = lay

    # ---------------------------------------------------------------- stairwells (ladders, car deck -> top)
    stair_cells = []
    furniture = {b[k] for k in ("barrel", "table", "chair", "wool", "dark", "green", "quartz", "red", "blue",
                                "white", "black", "gray", "lblue", "win", "carpet", "light")}
    for ss, ytop in STAIRS.items():
        p = C0 + u * ss
        cx, cz = int(np.floor(p[0])), int(np.floor(p[1]))
        lx, lz = cx - x0, cz - z0
        for y in range(66, ytop + 1):
            sub[lx, lz, y] = b["ladder"]                 # ladder hangs on the south face of the post
            if y in FLOORS:
                continue
            sub[lx, lz - 1, y] = b["white"]              # post
            inner = S[y] & ~outer_of(S[y])
            for dx, dz in ((1, 0), (0, 1), (1, 1), (-1, 0), (-1, 1)):   # free landing around the shaft
                if inner[lx + dx, lz + dz] and sub[lx + dx, lz + dz, y] in furniture:
                    sub[lx + dx, lz + dz, y] = 0
        if ytop + 1 < H and S[ytop + 1][lx, lz]:
            sub[lx, lz, ytop + 1] = 0
        stair_cells.append((cx, cz, ytop))

    # doors from the embarkation deck (lifeboat recess) into deck 7
    rdoor = (at < RECESS[2] + 0.1) & (at >= RECESS[2] - 1.5) & ((np.abs(s - 44.5) < 1.0) | (np.abs(s - 95.0) < 1.0))
    for y in (78, 79):
        lay = sub[:, :, y]
        lay[rdoor & outer_of(S[78])] = 0
        sub[:, :, y] = lay

    # ---------------------------------------------------------------- gangway to the quay (deck 7, port, aft)
    g0, g1 = GANGWAY_S
    port_door = (s >= g0) & (s < g1) & (t < 0) & outer_of(S[78])
    for y in (78, 79):
        lay = sub[:, :, y]
        lay[port_door] = 0
        sub[:, :, y] = lay
    tube = (s >= g0 - 1.0) & (s < g1 + 1.0) & (t < -HALF + 0.3) & (t >= -24.0) & ~S[78]
    tube_in = (s >= g0) & (s < g1) & tube
    tower = (s >= g0 - 3.0) & (s < g1 + 3.0) & (t < -23.0) & (t >= -28.0)
    tower_in = tower & ~outer_of(tower)
    for y in range(66, 82):
        lay = sub[:, :, y]
        if y == 77:
            lay[tube] = b["lgray"]
        elif y in (78, 79):
            lay[tube & ~tube_in] = b["glass"]
            lay[tube_in] = 0
        elif y == 80:
            lay[tube] = b["lgray"]
        lay[tower & ~tower_in] = b["glass"] if 70 <= y <= 79 and (y % 3) else b["lgray"]
        lay[tower_in] = b["lgray"] if y in (77, 81) else 0
        if y in (78, 79):
            lay[tower & (t >= -24.0) & (s >= g0) & (s < g1)] = 0     # opening into the tube
        sub[:, :, y] = lay
    # ladder inside the tower, door at the quay
    tin = np.argwhere(tower_in)
    if len(tin):
        cs = s[tower_in]
        k = int(np.argmin(np.abs(cs - (g0 + g1) / 2) + np.abs(t[tower_in] + 25.5)))
        lx, lz = tin[k]
        sub[lx, lz - 1, 66:78] = b["lgray"]
        sub[lx, lz, 66:78] = b["ladder"]
        doorq = tower & ~tower_in & (t < -27.0) & (np.abs(s - (g0 + g1) / 2) < 1.2)
        for y in (66, 67):
            lay = sub[:, :, y]
            lay[doorq] = 0
            sub[:, :, y] = lay
        lay = sub[:, :, 65]
        lay[tower] = b["lgray"]
        sub[:, :, 65] = lay

    # ---------------------------------------------------------------- iron-bar railings with connections
    solid_ids = set(int(v) for v in b.values()) - {b["air"], b["light"], b["ladder"]}
    for yi in range(bars_mask.shape[2]):
        bm = bars_mask[:, :, yi]
        if not bm.any():
            continue
        y = Y0 + yi
        lay = sub[:, :, y]
        bm = bm & (lay == 0)
        conn = {}
        for name, (dx, dz) in (("east", (1, 0)), ("west", (-1, 0)), ("south", (0, 1)), ("north", (0, -1))):
            nb = np.zeros_like(bm)
            src = np.roll(np.roll(bm, -dx, 0), -dz, 1)
            nb |= src
            conn[name] = nb
        xs, zs = np.nonzero(bm)
        for x, z in zip(xs, zs):
            e, wv, so, no = (bool(conn["east"][x, z]), bool(conn["west"][x, z]),
                             bool(conn["south"][x, z]), bool(conn["north"][x, z]))
            lay[x, z] = P(f"iron_bars[east={str(e).lower()},north={str(no).lower()},"
                          f"south={str(so).lower()},waterlogged=false,west={str(wv).lower()}]")
        sub[:, :, y] = lay

    G[x0:x1, z0:z1] = sub

    hull_cells = int(S[62].sum())
    return dict(
        name="Victoria I (Tallink)", berth="West Terminal 2, berth LJ8 (port side to quay, stern to linkspan)",
        stern_mc=[round(float(C0[0] + off[0]), 1), round(float(C0[1] + off[1]), 1)],
        bow_mc=[round(float(bow[0] + off[0]), 1), round(float(bow[1] + off[1]), 1)],
        heading_deg=round(float(np.degrees(np.arctan2(u[0], -u[1])) % 360), 1),
        length=LOA, beam=BEAM, keel_y=KEEL_Y, waterline_y=62, top_deck_y=93, funnel_top_y=F["top"] + 3,
        waterplane_cells=hull_cells, land_cells_overwritten=int(land.sum()),
        stairwells=stair_cells,
        notes=["hull/decks from Tallink + Wikipedia specs and a 2025 broadside photo; berth from 2026 orthophoto",
               "bow extends past the data edge z=1800 (pier tip south of it is not in the world)"],
    )
