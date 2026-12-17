"""M/S Megastar (Tallink Shuttle), moored at West Terminal 2 (Länsiterminaali 2), berth LJ7. Feature megastar.

Sources and every measured / guessed number: research.md. Deck layout: deck_plans.json, a 1 m trace of
Tallink's public deck plans (decks 3, 5-10) made by trace_plans.py.

Ship frame: s = metres forward of the stern transom, t = metres to starboard of the centreline. At LJ7 the
ship lies starboard side to the quay (the east face of the T2 pier), stern to the double linkspan at the
north end of the berth, bow to the south-south-west. Heights are block y: the water surface block is y 62.

Vertical layout (block y of each floor slab; the rows above it are the deck's air space):
    keel 55, deck 3 (car deck, freight) 65, deck 5 (freight, double height) 72, deck 6 (hoistable car deck,
    middle part only) 76, deck 7 (car deck forward, Superstore aft) 80, deck 8 (lobby, shops, lounges) 86,
    deck 9 (restaurants, bars) 91, deck 10 (bridge, cabins, Drivers' Club, sun deck) 96, roof 100,
    deck 11 (crew, guess) roof 105, funnel to 109, exhausts and arches to ~114.
Stairwells A, B, C: world-axis spiral stairs and ladder lifts from deck 3 to deck 10.
"""
import json
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NAME = "M/S Megastar (Tallink) at West Terminal 2, berth LJ7"

# ---------------------------------------------------------------- placement (world x/z, 2026 orthophoto)
QUAY_CORNER = (941.44, 1758.13)        # LJ7 quay edge meets the linkspan face
U = np.array([-0.47076, 0.88226])      # along the quay toward the pier tip = ship's bow direction
U = U / np.hypot(*U)
WS = np.array([-U[1], U[0]])           # starboard (toward the quay)
QUAY_GAP, STERN_GAP = 2.0, 1.0         # fenders: hull side to quay edge, transom to linkspan face
LOA, BEAM = 212.2, 30.6
HALF = BEAM / 2
C0 = np.array(QUAY_CORNER) + U * STERN_GAP - WS * (QUAY_GAP + HALF)   # transom centre (world)

KEEL_Y, WL_Y = 55, 62
FLOOR = {"3": 65, "5": 72, "6": 76, "7": 80, "8": 86, "9": 91, "10": 96, "11": 100}
ROWS = {"3": (66, 71), "5": (73, 79), "6": (77, 79), "7": (81, 85), "8": (87, 90), "9": (92, 95),
        "10": (97, 99), "11": (101, 104)}
ROOF11 = 105
STAIRS = {"C": 50.4, "B": 98.6, "A": 154.0}            # stairwell s (deck plans; gangways measured 51.4, 153)
STAIR_FLOORS = [65, 72, 76, 80, 86, 91, 96]
STAIR_DECK = dict(zip(STAIR_FLOORS, ["3", "5", "6", "7", "8", "9", "10"]))
WALLED_LOBBY = {"3", "5", "6", "7"}                     # lobbies on car decks are closed rooms with doors
SUPER7_S = 15.9                                         # aft end of decks 7-8 superstructure (deck 7 plan)
RECESS = (67.0, 89.0, 12.3)                             # rescue-boat recess on deck 8 (s0, s1, inner |t|)
BOATS = [(68.5, 77.0), (79.0, 87.5)]                    # two rescue boats per side
FUNNEL = dict(s0=58.0, s1=90.0, hw=6.5, base=97, top=108)
GANGWAY = {"8": (152.4, 155.6), "7": (48.8, 52.0)}      # starboard passenger doors (deck: s range)
STERN_DOOR = {"3": (-8.0, 12.0), "5": (-8.0, 0.0)}      # stern openings (t range) toward the linkspan
BRIDGE_S = 182.8

PLANS = json.loads((HERE / "deck_plans.json").read_text(encoding="utf-8"))
PLAN_SCALE = HALF / 15.5            # plans are drawn 31 m wide; real beam 30.6 m


def _hw(deck):
    return np.array(PLANS["half_width"][deck]) * PLAN_SCALE


HW = {d: _hw(d) for d in PLANS["half_width"]}
HW_UP = np.maximum(HW["5"], HW["6"])

# ---------------------------------------------------------------- rooms (plan metres: s, plan-t)
# deck, key, English, Finnish, kind, s0, s1, tp0, tp1, edge ("open" | "glass" | "wall")
ROOMS = [
    ("7", "super7", "Traveller Superstore, lower floor / Pre Order", "Traveller Superstore, alakerta",
     "shop", SUPER7_S, 46.7, -16, 16, "open"),
    ("7", "pets", "Pet room", "Lemmikkihuone", "pets", 141.1, 150.3, -4.6, 0.4, "wall"),
    ("7", "bow7", "Mooring deck (crew)", "Kiinnitystila (miehistö)", "crew", 195.4, 214, -16, 16, "wall"),
    ("8", "super8", "Traveller Superstore", "Traveller Superstore", "shop", 19.0, 94.8, -16, 16, "open"),
    ("8", "wc8b", "Toilets", "WC", "toilet", 102.4, 108.4, -7.8, 7.8, "wall"),
    ("8", "cafe8p", "Coffee & Co", "Coffee & Co", "cafe", 102.4, 150.2, -16, -7.8, "open"),
    ("8", "cafe8s", "Coffee & Co", "Coffee & Co", "cafe", 102.4, 132.8, 7.7, 16, "open"),
    ("8", "lobbyshop", "Lobby Shop", "Lobby Shop", "boutique", 108.4, 119.2, -7.8, 7.8, "glass"),
    ("8", "info", "Information desk", "Infopiste", "info", 132.8, 150.2, -4.8, 4.6, "open"),
    ("8", "luggage", "Luggage storage", "Matkatavarasäilytys", "crew", 143.0, 150.2, -5.2, -0.5, "wall"),
    ("8", "comfort", "Comfort Lounge", "Comfort-lounge", "comfort", 157.8, 196, -16, -1.9, "glass"),
    ("8", "business", "Business Lounge", "Business-lounge", "business", 157.8, 196, -1.9, 16, "glass"),
    ("8", "wc8a", "Toilets", "WC", "toilet", 157.8, 169.8, -8.6, 3.9, "wall"),
    ("9", "garden", "Garden (winter garden)", "Talvipuutarha", "garden", 19.0, 29.8, -16, 16, "open"),
    ("9", "seapub", "Sea Pub", "Sea Pub", "pub", 30.1, 54.0, -16, 16, "open"),
    ("9", "wc9c", "Toilets", "WC", "toilet", 44.2, 54.0, -16, -10.3, "wall"),
    ("9", "sitting", "Sitting Lounge", "Istumasali", "sitting", 54.0, 94.8, -16, -4.8, "open"),
    ("9", "game", "Game Room", "Pelihuone", "game", 54.0, 94.8, 0.2, 4.9, "glass"),
    ("9", "victory", "Victory Bar", "Victory Bar", "bar", 54.0, 94.8, 7.9, 16, "open"),
    ("9", "wc9b1", "Toilets", "WC", "toilet", 95.0, 101.8, -16, -8.1, "wall"),
    ("9", "wc9b2", "Toilets", "WC", "toilet", 95.0, 101.8, 8.2, 16, "wall"),
    ("9", "fastlane", "Fast Lane", "Fast Lane", "fastfood", 102.4, 150.2, -2.1, 16, "open"),
    ("9", "burger", "Burger King", "Burger King", "burger", 102.4, 118.7, -16, -2.1, "open"),
    ("9", "galley9", "Galley (crew)", "Keittiö (miehistö)", "galley", 118.7, 150.2, -16, 1.1, "wall"),
    ("9", "buffet", "Delight Buffet", "Delight-buffet", "buffet", 157.8, 196, -16, 7.9, "open"),
    ("9", "servery", "Buffet kitchen (crew)", "Buffetkeittiö (miehistö)", "galley", 157.8, 165.4, -7.0, 3.9,
     "wall"),
    ("9", "kids", "Children's Playroom", "Lasten leikkihuone", "kids", 150.5, 164.9, 7.9, 16, "glass"),
    ("9", "chefs", "The Chef's Kitchen", "The Chef's Kitchen", "restaurant", 164.9, 182.0, 7.9, 16, "glass"),
    ("10", "deckhouse", "Crew deckhouse (guess)", "Miehistön tila (arvaus)", "crew", 35.0, 54.6, -4.8, 7.9,
     "wall"),
    ("10", "cabins", "Cabins", "Hytit", "cabins", 95.0, 151.0, -11.4, -6.7, "wall"),
    ("10", "drivers", "Drivers' Club", "Drivers' Club (rekkakuskit)", "drivers", 104.6, 135.0, -4.6, 2.8,
     "glass"),
    ("10", "bridgecorr", "Corridor to the bridge", "Käytävä komentosillalle", "walk", 157.0, BRIDGE_S, -1.3,
     1.3, "open"),
    ("10", "bridge", "Bridge", "Komentosilta", "bridge", BRIDGE_S, 196, -20, 20, "wall"),
]
ROOM_DOORS = {"bridge": [(BRIDGE_S, 0.0)], "bridgecorr": [(157.0, 0.0)], "galley9": [(134.0, 1.2)],
              "pets": [(145.0, 0.6)], "luggage": [(146.0, -0.4)], "servery": [(161.0, 4.0)]}
OVERRIDE = {"toilet", "galley", "crew", "bridge", "pets", "walk", "cabins"}   # also cover plan walkways
WALK, LOBBY, PUBLIC, CLOSED, VEH = 1, 2, 3, 4, 5
OPEN_IDS = (WALK, LOBBY, PUBLIC, VEH)

FONT5 = {  # 5 rows, top first
    "A": [".##.", "#..#", "####", "#..#", "#..#"], "E": ["###", "#..", "##.", "#..", "###"],
    "G": [".###", "#...", "#.##", "#..#", ".###"], "H": ["#..#", "#..#", "####", "#..#", "#..#"],
    "I": ["#", "#", "#", "#", "#"], "K": ["#..#", "#.#.", "##..", "#.#.", "#..#"],
    "L": ["#..", "#..", "#..", "#..", "###"], "M": ["#...#", "##.##", "#.#.#", "#...#", "#...#"],
    "N": ["#..#", "##.#", "#.##", "#..#", "#..#"], "R": ["###.", "#..#", "###.", "#.#.", "#..#"],
    "S": [".###", "#...", ".##.", "...#", "###."], "T": ["###", ".#.", ".#.", ".#.", ".#."],
    "U": ["#..#", "#..#", "#..#", "#..#", ".##."], " ": [".", ".", ".", ".", "."],
}
DIGIT4 = {  # 3 x 4 digits for the deck numbers in the stair lobbies
    "0": ["###", "#.#", "#.#", "###"], "1": [".#", "##", ".#", ".#"], "3": ["###", ".##", "..#", "###"],
    "5": ["###", "##.", "..#", "##."], "6": ["#..", "###", "#.#", "###"], "7": ["###", "..#", ".#.", ".#."],
    "8": ["###", "#.#", "###", "###"], "9": ["###", "#.#", "###", "..#"],
}
FACE = {(1, 0): "east", (-1, 0): "west", (0, 1): "south", (0, -1): "north"}


def text_bitmap(word, font=FONT5, gap=True):
    cols = []
    rows = len(next(iter(font.values())))
    for i, ch in enumerate(word):
        g = font[ch]
        if i and gap:
            cols.append([False] * rows)
        for c in range(len(g[0])):
            cols.append([g[r][c] == "#" for r in range(rows)])
    return np.array(cols, bool)          # [col, row]


def hrand(*k):
    """deterministic 0..1 from integers (same in every tile)"""
    return (zlib.crc32(",".join(v if isinstance(v, str) else str(int(v)) for v in k).encode()) % 100000) / 100000.0


def shift(m, dx, dz, fill=False):
    """out[x, z] = m[x + dx, z + dz]"""
    out = np.full_like(m, fill)
    nx, nz = m.shape[:2]
    out[max(-dx, 0):nx - max(dx, 0), max(-dz, 0):nz - max(dz, 0)] = \
        m[max(dx, 0):nx + min(dx, 0) or None, max(dz, 0):nz + min(dz, 0) or None]
    return out


def outer_of(m):
    inner = m.copy()
    for d in FACE:
        inner &= shift(m, *d)
    return m & ~inner


def dilate(m, r=1):
    out = m.copy()
    for _ in range(r):
        o = out.copy()
        for d in FACE:
            o |= shift(out, *d)
        out = o
    return out


def erode(m, r=1):
    return ~dilate(~m, r)


def frame_point(s, t):
    """world x, z of ship point (s, t)"""
    return C0 + U * s + WS * t


# ====================================================================================== builder
class Megastar:
    def __init__(self, ctx, x0, z0, x1, z1, gx0, gz0):
        self.ctx, self.P = ctx, ctx["P"]
        self.G = ctx["G"]
        self.x0, self.z0, self.x1, self.z1 = x0, z0, x1, z1
        self.gx0, self.gz0 = gx0, gz0
        self.H = self.G.shape[2]
        X, Z = np.meshgrid(np.arange(x0, x1), np.arange(z0, z1), indexing="ij")
        self.WX, self.WZ = X + gx0, Z + gz0                        # world cell coords (patterns use these)
        rel = np.stack([self.WX + 0.5 - C0[0], self.WZ + 0.5 - C0[1]], -1)
        self.s, self.t = rel @ U, rel @ WS
        self.at = np.abs(self.t)
        self.tp = self.t / PLAN_SCALE
        self.si = np.clip(np.floor(self.s).astype(int), 0, 213)
        self.L = self.G[x0:x1, z0:z1].copy()
        self.shape = self.s.shape
        self.ids = {}
        self.bars = {}                       # y -> mask of iron-bar railings (connected at the end)
        self.counts = dict(seats=0, tables=0, stair_blocks=0, cars=0, lorries=0, liferafts=0)
        self.spots = {}
        self.signs = []
        self.rooms_built = []
        self.cls = {d: self._plan_cls(d) for d in PLANS["decks"]}

    # ------------------------------------------------------------ helpers
    def b(self, name):
        i = self.ids.get(name)
        if i is None:
            i = self.ids[name] = self.P(name)
        return i

    def put(self, y, mask, block):
        if not (0 <= y < self.H):
            return
        lay = self.L[:, :, y]
        if isinstance(block, str):
            lay[mask] = self.b(block)
        else:
            lay[mask] = block[mask]

    def get(self, y):
        return self.L[:, :, y]

    def cell(self, s, t):
        p = frame_point(s, t)
        return int(np.floor(p[0])) - self.gx0 - self.x0, int(np.floor(p[1])) - self.gz0 - self.z0

    def world_of(self, lx, lz):
        return int(lx + self.x0 + self.gx0), int(lz + self.z0 + self.gz0)

    def _plan_cls(self, deck):
        rows = np.array([list(r) for r in PLANS["decks"][deck]])      # [t 0..31, s 0..213]
        ti = np.floor(self.tp).astype(int) + 16
        si = np.floor(self.s).astype(int)
        ok = (ti >= 0) & (ti < 32) & (si >= 0) & (si < 214)
        out = np.full(self.shape, " ")
        out[ok] = rows[ti[ok], si[ok]]
        return out

    def rect(self, s0, s1, tp0, tp1):
        return (self.s >= s0) & (self.s < s1) & (self.tp >= tp0) & (self.tp < tp1)

    # ------------------------------------------------------------ hull
    def hull(self, y):
        """cells inside the hull at block row y"""
        s, si = self.s, self.si
        if y >= 72:
            h = HW_UP[si]
        elif y >= 65:
            f = (y - 65) / 7.0
            h = HW["3"][si] * (1 - f) + HW_UP[si] * f
        else:
            sh = np.clip(si + int(round((65 - y) * 0.5)), 0, 213)
            h = HW["3"][sh] - {55: 3.0, 56: 1.5, 57: 0.6, 58: 0.2}.get(y, 0.0)
        aft = 0.0 if y >= 60 else (60 - y) * 1.5
        m = (self.at <= h) & (s >= aft) & (h > 0.3)
        if 55 <= y <= 61:                                   # bulbous bow
            m |= (((s - 197.0) / 7.5) ** 2 + (self.t / 2.6) ** 2 + ((y - 58.0) / 3.0) ** 2 <= 1) & (s > 190)
        return m

    # ------------------------------------------------------------ envelopes
    def envelopes(self):
        H72 = self.hull(72)
        self.H72 = H72
        recess = (self.s >= RECESS[0]) & (self.s <= RECESS[1]) & (self.at > RECESS[2])
        self.recess = recess & H72
        E = {}
        E["7"] = H72 & (self.s >= SUPER7_S)
        E["8"] = (self.cls["8"] != " ") & H72 & ~recess
        E["9"] = (self.cls["9"] != " ") & H72
        c10 = self.cls["10"]
        deck10 = (c10 != " ") & (self.at <= 16.0)
        self.sundeck = deck10 & (self.s < 54.6) & (c10 == "g") & E["9"]
        self.funnel_deck = deck10 & (self.s >= 54.6) & (self.s < 92.1) & E["9"]
        E["10"] = deck10 & ~self.sundeck & ~self.funnel_deck & (E["9"] | (self.s > 150))
        E["11"] = (self.s >= 104) & (self.s <= 182) & (self.at <= 10.5) & E["10"]
        self.M6 = np.isin(self.cls["6"], ["v", "w", "g"]) & H72
        self.E = E
        self.F = {65: self.hull(65), 72: H72, 80: H72, 86: E["7"] | E["8"], 91: E["8"] | E["9"],
                  96: E["9"] | E["10"], 100: E["10"], ROOF11: E["11"]}

    # ------------------------------------------------------------ regions per deck
    def regions(self, deck, env):
        cls = self.cls[deck if deck in self.cls else "9"]
        R = np.zeros(self.shape, np.int16)
        R[env & (cls == "w")] = WALK
        R[env & (cls == "d")] = CLOSED
        R[env & (cls == "g")] = PUBLIC
        R[env & (cls == "v")] = VEH
        R[env & (R == 0)] = VEH if deck in ("3", "5", "6") else PUBLIC
        if deck == "7":
            R[env & (self.s > 54.3) & (self.s < 195.4) & (R == PUBLIC)] = VEH
        rooms = []
        for i, r in enumerate(ROOMS):
            if r[0] != deck:
                continue
            m = self.rect(*r[5:9]) & env
            rid = 10 + i
            if r[4] in OVERRIDE:
                R[m] = rid
            else:
                R[m & (R != WALK)] = rid
            rooms.append(rid)
        for name, sw in STAIRS.items():
            if deck in ("3", "5", "6", "7", "8", "9", "10"):
                R[self.lobby_mask(sw) & env] = LOBBY
        return R

    def style(self, rid):
        if rid in OPEN_IDS:
            return "none"
        if rid == CLOSED:
            return "wall"
        r = ROOMS[rid - 10]
        return "none" if r[4] == "walk" else r[9]

    def kind(self, rid):
        if rid >= 10:
            return ROOMS[rid - 10][4]
        return {WALK: "walk", LOBBY: "lobby", PUBLIC: "public", CLOSED: "crew", VEH: "vehicle"}.get(int(rid), "")

    def walls(self, R, env):
        """wall (solid) and glass masks inside env, and doorway cells (open in the two lowest rows)."""
        wall = np.zeros(self.shape, bool)
        glass = np.zeros(self.shape, bool)
        door = np.zeros(self.shape, bool)
        ids = [int(v) for v in np.unique(R) if v]
        st = {i: self.style(i) for i in ids}
        S = np.zeros(self.shape, np.int8)                  # 0 none, 1 open, 2 glass, 3 wall
        for i in ids:
            S[R == i] = {"none": 0, "open": 1, "glass": 2, "wall": 3}[st[i]]
        for (dx, dz) in FACE:
            Rn = shift(R, dx, dz)
            Sn = shift(S, dx, dz)
            diff = env & (Rn != R) & (Rn != 0) & (R != 0)
            a_room = S >= 2
            # rooms with walls/glass build them against anything that is not a walled room, or against a
            # lower-numbered walled room (one wall, not two)
            w1 = diff & a_room & ((Sn <= 1) | (R > Rn))
            # two different open rooms: a wall in the higher-numbered one
            w2 = diff & (S == 1) & (Sn == 1) & (R > Rn)
            hard = w1 & ((S == 3) | (Sn == 3)) | w2
            soft = w1 & ~hard
            wall |= hard
            glass |= soft
            # doorways: the wall's along-coordinate passes a pattern
            ds = dx * U[0] + dz * U[1]
            dt = dx * WS[0] + dz * WS[1]
            if abs(dt) > abs(ds):           # wall runs along s
                pat = np.isin(np.floor(self.s).astype(int) % 12, (5, 6))
            else:
                pat = np.isin(np.floor(self.t + 16).astype(int) % 8, (3, 4))
            door |= (w1 | w2) & pat & (Sn != 3) | (w1 | w2) & pat & (S == 3) & (Rn != 0)
        # partitions inside the big crew areas
        part = (R == CLOSED) & (np.mod(self.s, 11.0) < 1.2) & erode(R == CLOSED)
        wall |= part
        door |= part & np.isin(np.floor(self.t + 16).astype(int) % 9, (4,))
        # explicit doorways (room key -> ship points)
        for i in ids:
            if i < 10:
                continue
            for (ps, pt) in ROOM_DOORS.get(ROOMS[i - 10][1], ()):
                near = (np.abs(self.s - ps) < 1.6) & (np.abs(self.t - pt) < 1.6) & (wall | glass) & \
                    dilate(R == i, 1)
                door |= near
        # every walled room gets at least one doorway toward an open neighbour
        for i in ids:
            if st[i] not in ("wall", "glass") or i == CLOSED:
                continue
            m = R == i
            edge = (wall | glass) & m
            if (edge & door).any():
                continue
            touch = np.zeros(self.shape, bool)
            for d in FACE:
                touch |= np.isin(shift(R, *d), OPEN_IDS) & edge
            if touch.any():
                xs, zs = np.nonzero(touch)
                cs, ct = self.s[m].mean(), self.t[m].mean()
                k = np.argmin((self.s[xs, zs] - cs) ** 2 + (self.t[xs, zs] - ct) ** 2)
                door[xs[k], zs[k]] = True
                for d in FACE:                                         # two cells wide when possible
                    xx, zz = xs[k] + d[0], zs[k] + d[1]
                    if 0 <= xx < self.shape[0] and 0 <= zz < self.shape[1] and touch[xx, zz]:
                        door[xx, zz] = True
                        break
        wall &= env & ~outer_of(env)
        glass &= env & ~outer_of(env) & ~wall
        door = dilate(door & (wall | glass), 1) & (wall | glass)      # through jagged (2-cell) wall steps
        return wall, glass, door

    # ------------------------------------------------------------ lobby boxes (world-axis aligned)
    def lobby_anchor(self, sw):
        p = frame_point(sw, 0.0)
        return int(np.floor(p[0])) - 6 - self.gx0 - self.x0, int(np.floor(p[1])) - 6 - self.gz0 - self.z0

    def lobby_mask(self, sw):
        ax, az = self.lobby_anchor(sw)
        m = np.zeros(self.shape, bool)
        m[max(ax, 0):max(ax + 12, 0), max(az, 0):max(az + 12, 0)] = True
        return m

    # ================================================================================== build
    def run(self):
        self.envelopes()
        self.clear_site()
        self.bottom()
        for deck in ("3", "5", "7", "8", "9", "10", "11"):
            self.deck(deck)
        self.mezzanine()
        self.floors()
        self.exterior_decks()
        for name, sw in STAIRS.items():
            self.core(name, sw)
        self.ramps()
        self.stern_and_doors()
        self.boats_and_rafts()
        self.funnel_and_mast()
        self.livery()
        self.railings()
        self.G[self.x0:self.x1, self.z0:self.z1] = self.L
        return self.report()

    # ------------------------------------------------------------ site
    def clear_site(self):
        foot = np.zeros(self.shape, bool)
        for y in range(KEEL_Y, 80):
            foot |= self.hull(y)
        foot |= self.E["10"] | self.H72
        self.foot = foot
        water = self.b("water[level=0]")
        for y in range(KEEL_Y - 1, self.H):
            lay = self.get(y)
            if y <= WL_Y:
                lay[foot & (lay != water)] = water
            else:
                lay[foot] = 0

    def bottom(self):
        """decks 1-2 (engines, tanks, galley stores): solid below the deck-3 floor; red bottom, blue boot top"""
        for y in range(KEEL_Y, 65):
            m = self.hull(y)
            o = outer_of(m)
            blk = "red_concrete" if y <= 59 else ("blue_concrete" if y <= 63 else "white_concrete")
            self.put(y, m & ~o, "smooth_stone")
            self.put(y, o, blk)

    # ------------------------------------------------------------ one deck: walls, rooms, furniture
    def deck(self, deck):
        ya, yb = ROWS[deck]
        yf = FLOOR[deck]
        if deck == "3":
            envs = {y: self.hull(y) for y in range(ya, yb + 1)}
            env = self.hull(ya)
        elif deck == "5":
            env = self.H72
            envs = {y: env for y in range(ya, yb + 1)}
        else:
            env = self.E[deck]
            envs = {y: env for y in range(ya, yb + 1)}
        if deck == "11":
            self.crew_top(env, ya, yb)
            return
        R = self.regions(deck, env)
        wall, glass, door = self.walls(R, env)
        self.R = getattr(self, "R", {})
        self.R[deck] = (R, wall, glass, door, env)
        interior = env & ~wall & ~glass
        furn = self.furnish(deck, R, interior, wall | glass, door)
        top = yb
        for y in range(ya, yb + 1):
            k = y - yf - 1
            e = envs[y]
            out = outer_of(e)
            lay = np.zeros(self.shape, np.uint16)
            wb = self.b("white_concrete")
            lay[wall] = self.b("smooth_quartz") if deck in ("8", "9") else wb
            if deck == "10":
                lay[wall] = self.b("white_concrete")
            lay[glass] = self.b("glass")
            if k <= 1:
                lay[door] = 0
            for kk, m, blk in furn:
                if kk == k:
                    m2 = m & interior & e
                    if isinstance(blk, str):
                        lay[m2] = self.b(blk)
                    else:
                        lay[m2] = blk[m2]
            if y == top:
                lt = interior & e & (np.mod(self.WX, 5) == 2) & (np.mod(self.WZ, 5) == 2) & (lay == 0)
                lay[lt] = self.b("light[level=15,waterlogged=false]")
            lay[out] = self.exterior(deck, y, out)
            cur = self.get(y)
            cur[e] = lay[e]

    # ------------------------------------------------------------ exterior wall blocks
    def exterior(self, deck, y, out):
        s, at = self.s, self.at
        blk = np.full(self.shape, self.b("white_concrete"), np.uint16)
        win = self.b("black_stained_glass")
        if deck == "7":
            k = y - 81
            w = (s < 47) & (np.mod(s, 4.0) < 2.0) & (k == 1)
            blk[w] = win
        elif deck in ("8", "9"):
            k = y - (87 if deck == "8" else 92)
            front = s > (186.0 if deck == "8" else 184.0)
            band = (k <= 1) & (np.mod(s, 6.0) >= 1.0)
            if deck == "8":
                band &= ~((s >= 19) & (s < 46))          # Superstore back wall, few windows
            blk[band | (front & (k <= 2))] = win
        elif deck == "10":
            k = y - 97
            bridge = s > BRIDGE_S
            small = (k == 1) & (np.mod(s, 3.0) < 1.0)
            blk[bridge | small] = win
        elif deck == "11":
            k = y - 101
            blk[(k == 1) & (np.mod(s, 4.0) < 1.5)] = win
        return blk[out]

    # ------------------------------------------------------------ furniture
    def furnish(self, deck, R, interior, walls, door):
        """list of (row k, mask, block) for the deck's rooms; k = 0 is the row on the floor"""
        F = []
        WX, WZ = self.WX, self.WZ
        keep = dilate(door, 2)                      # in front of doorways stays free
        for rid in [int(v) for v in np.unique(R) if v]:
            room = (R == rid) & interior
            kind = self.kind(rid)
            inner = erode(room, 1) & ~keep
            if not room.any():
                continue
            if rid >= 10:
                r = ROOMS[rid - 10]
                cx = int(np.round(self.WX[room].mean())), int(np.round(self.WZ[room].mean()))
                self.rooms_built.append(dict(deck=deck, name=r[2], fi=r[3], kind=kind, cells=int(room.sum()),
                                             centre=cx))
                self.signs.append(dict(x=cx[0], y=FLOOR[deck] + 2, z=cx[1], text=f"{r[2]} / {r[3]}"))
            fn = getattr(self, "f_" + kind, None)
            if fn is not None:
                F += fn(room, inner, deck)
        # lobby / walkway carpets
        walk = (R == WALK) & interior & ~door
        carpet = {"8": "cyan_carpet", "9": "blue_carpet", "10": "green_carpet", "7": "light_gray_carpet"}
        if deck in carpet:
            F.append((0, walk, carpet[deck]))
        if deck in ("3", "5", "7"):
            F += self.vehicles(deck, R, interior)
        return F

    # --- small stamps
    def table_sets(self, inner, chair="spruce", table=None, period=4, tablecloth=False):
        """tables with four chairs (stairs facing away from the table), world-axis groups"""
        WX, WZ = self.WX, self.WZ
        anchor = (np.mod(WX, period) == 1) & (np.mod(WZ, period) == 1)
        ok = anchor.copy()
        for d in [(0, 0)] + list(FACE):
            ok &= shift(inner, *d)
        F = []
        if tablecloth:
            F += [(0, ok, f"{chair}_fence[east=false,north=false,south=false,waterlogged=false,west=false]"),
                  (1, ok, "white_carpet")]
        else:
            F.append((0, ok, table or f"{chair}_trapdoor[facing=north,half=top,open=false,powered=false,"
                                      f"waterlogged=false]"))
        for (dx, dz), f in FACE.items():
            m = shift(ok, -dx, -dz)
            F.append((0, m, f"{chair}_stairs[facing={f},half=bottom,shape=straight,waterlogged=false]"))
            self.counts["seats"] += int(m.sum())
        self.counts["tables"] += int(ok.sum())
        return F

    def sofa_rows(self, inner, mat="cyan_wool", stair="dark_prismarine", table="spruce_slab"):
        """back-to-back sofas along world x with low tables between, aisles every 7 blocks"""
        WX, WZ = self.WX, self.WZ
        zz = np.mod(WZ, 5)
        gap = np.mod(WX, 7) == 6
        a = inner & ~gap & (zz == 0)
        tb = inner & ~gap & (zz == 1) & shift(a, 0, -1)
        c = inner & ~gap & (zz == 2) & shift(tb, 0, -1)
        F = [(0, a, f"{stair}_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"),
             (0, tb, f"{table}[type=bottom,waterlogged=false]"),
             (0, c, f"{stair}_stairs[facing=south,half=bottom,shape=straight,waterlogged=false]")]
        self.counts["seats"] += int(a.sum() + c.sum())
        self.counts["tables"] += int(tb.sum())
        return F

    def band(self, room, s_c, width=1.0):
        return room & (np.abs(self.s - s_c) < width / 2 + 0.01)

    def counter(self, room, s_c, t0, t1, top="smooth_quartz", width=1.0):
        return room & (np.abs(self.s - s_c) < width / 2 + 0.01) & (self.t >= t0) & (self.t < t1)

    # --- kinds
    def f_shop(self, room, inner, deck):
        s, t = self.s, self.t
        F = []
        aisle = np.mod(np.floor(s), 10) == 0
        shelf = inner & (np.mod(np.floor(t + 16), 4) == 0) & ~aisle
        if deck == "8":
            check = self.band(room, 61.0) & (np.mod(np.floor(t + 16), 3) != 2) & (self.at < 12)
            atrium = (s > 21) & (s < 36) & (self.at < 4.5)
            shelf &= ~dilate(check, 2) & ~atrium & ~((s > 56) & (s < 66))
            F += [(0, check, "light_gray_concrete"), (1, check, "black_carpet")]
            seat = self.band(room, 62.2) & shift(check, 1, 0) & ~check
            F.append((0, seat, "dark_oak_stairs[facing=east,half=bottom,shape=straight,waterlogged=false]"))
            pos = np.argwhere(check)
            if len(pos):
                self.spots.setdefault("shop checkout", (int(pos[0][0]), int(pos[0][1]), FLOOR[deck] + 1))
        else:
            pre = self.counter(room, 30.0, -14.0, -6.0, width=1.0)
            F += [(0, pre, "light_gray_concrete"), (1, pre, "white_carpet")]
            shelf &= ~dilate(pre, 2)
        goods = np.array([self.b(n) for n in ("red_wool", "yellow_wool", "lime_wool", "light_blue_wool",
                                               "orange_wool", "white_wool", "pink_wool")], np.uint16)
        gi = goods[(np.floor(s).astype(int) * 7 + np.floor(t).astype(int) * 3) % len(goods)]
        F += [(0, shelf, "smooth_quartz"), (1, shelf, gi), (2, shelf, "spruce_slab[type=bottom,waterlogged=false]")]
        # drinks coolers along the side walls
        cool = room & ~inner & (self.at > 9) & (np.mod(np.floor(s), 9) < 6)
        F += [(0, cool, "white_concrete"), (1, cool, "light_blue_stained_glass")]
        return F

    def f_boutique(self, room, inner, deck):
        ring = room & ~inner
        disp = inner & (np.mod(self.WX, 3) == 0) & (np.mod(self.WZ, 3) == 0)
        till = self.counter(room, 117.0, -2.0, 2.0)
        return [(0, ring, "birch_planks"), (1, ring, "white_stained_glass"), (0, disp, "smooth_quartz"),
                (1, disp, "pink_wool"), (0, till, "light_gray_concrete"), (1, till, "black_carpet")]

    def f_cafe(self, room, inner, deck):
        F = []
        if ROOMS and deck == "8":
            cnt = self.counter(room, 126.0, -15.0, -8.5) | self.counter(room, 126.0, 8.5, 15.0)
            F += [(0, cnt, "birch_planks"), (1, cnt, "cake[bites=0]")]
            inner = inner & ~dilate(cnt, 1)
        return F + self.table_sets(inner, "birch")

    def f_info(self, room, inner, deck):
        desk = room & (np.abs(self.s - 140.0) < 0.6) & (self.at < 3.5)
        desk |= room & (np.abs(self.at - 3.5) < 0.6) & (self.s > 139.5) & (self.s < 145)
        chairs = room & (np.abs(self.s - 141.6) < 0.5) & (self.at < 2.5) & (np.mod(self.WX + self.WZ, 2) == 0)
        pos = np.argwhere(desk)
        if len(pos):
            self.spots.setdefault("information desk", (int(pos[0][0]), int(pos[0][1]), FLOOR[deck] + 1))
        self.counts["seats"] += int(chairs.sum())
        return [(0, desk, "smooth_quartz"), (1, desk, "light_blue_carpet"),
                (0, chairs, "quartz_stairs[facing=south,half=bottom,shape=straight,waterlogged=false]")]

    def f_toilet(self, room, inner, deck):
        sinks = room & ~inner & (np.mod(self.WX + self.WZ, 2) == 0)
        stall = inner & (np.mod(np.floor(self.s), 2) == 0) & (np.mod(np.floor(self.t), 3) == 0)
        return [(0, sinks, "cauldron"), (0, stall, "white_terracotta"), (1, stall, "white_terracotta"),
                (0, inner & ~stall, "white_carpet")]

    def f_crew(self, room, inner, deck):
        desk = inner & (np.mod(self.WX, 6) == 1) & (np.mod(self.WZ, 6) == 1)
        chair = shift(desk, 1, 0)
        self.counts["seats"] += int(chair.sum())
        return [(0, desk, "gray_concrete"), (1, desk, "light_blue_carpet"),
                (0, chair, "polished_blackstone_stairs[facing=west,half=bottom,shape=straight,waterlogged=false]")]

    def f_pets(self, room, inner, deck):
        kennel = inner & (np.mod(self.WX + self.WZ, 3) == 0)
        return [(0, kennel, "hay_block"), (0, room & ~kennel, "brown_carpet")]

    def f_galley(self, room, inner, deck):
        row = inner & (np.mod(np.floor(self.t + 16), 4) == 0) & (np.mod(np.floor(self.s), 8) != 0)
        cook = row & (np.mod(self.WX + self.WZ, 3) == 0)
        return [(0, row & ~cook, "iron_block"), (0, cook, "smoker[facing=north,lit=false]"),
                (1, row & ~cook & (np.mod(self.WX, 2) == 0), "cauldron")]

    def f_comfort(self, room, inner, deck):
        booths = inner & (self.s > 182)                 # three cabinet rooms forward (simplified)
        return self.sofa_rows(inner & ~booths, "cyan_wool", "dark_prismarine") + \
            self.table_sets(booths, "dark_oak")

    def f_business(self, room, inner, deck):
        bar = self.counter(room, 171.5, 4.0, 13.0)
        F = [(0, bar, "smooth_quartz"), (1, bar, "cake[bites=0]")]
        return F + self.sofa_rows(inner & ~dilate(bar, 2), "gray_wool", "quartz", "smooth_quartz_slab")

    def f_garden(self, room, inner, deck):
        plant = room & ~inner & ~dilate(self.garden_stair_mask(), 1)
        bench = inner & (np.mod(self.WX, 4) == 0) & (np.mod(self.WZ, 6) == 0) & ~dilate(self.garden_stair_mask(), 1)
        self.counts["seats"] += int(bench.sum())
        return [(0, plant, "moss_block"), (1, plant & (np.mod(self.WX + self.WZ, 2) == 0), "flowering_azalea"),
                (1, plant & (np.mod(self.WX + self.WZ, 2) == 1), "azalea"),
                (0, bench, "spruce_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")]

    def garden_stair_mask(self):
        return (self.s >= 19.0) & (self.s <= 30.5) & (self.t >= -9.5) & (self.t <= -5.5)

    def f_pub(self, room, inner, deck):
        bar = self.counter(room, 41.0, -3.0, 8.0)
        stools = self.counter(room, 42.6, -3.0, 8.0) & (np.mod(self.WX + self.WZ, 2) == 0)
        back = self.counter(room, 39.4, -3.0, 8.0)
        rest = inner & ~dilate(bar | back | stools, 1)
        self.counts["seats"] += int(stools.sum())
        F = [(0, bar, "dark_oak_planks"), (1, bar, "polished_blackstone_slab[type=bottom,waterlogged=false]"),
             (0, back, "barrel[facing=up,open=false]"), (1, back, "green_stained_glass"),
             (0, stools, "dark_oak_fence[east=false,north=false,south=false,waterlogged=false,west=false]")]
        return F + self.table_sets(rest & (self.s > 31) & (self.s < 52) & ~self.garden_stair_mask(), "dark_oak")

    def f_bar(self, room, inner, deck):
        bar = self.counter(room, 74.0, 8.5, 14.0)
        stools = self.counter(room, 75.6, 8.5, 14.0) & (np.mod(self.WX + self.WZ, 2) == 0)
        back = self.counter(room, 72.4, 8.5, 14.0)
        self.counts["seats"] += int(stools.sum())
        rest = inner & ~dilate(bar | back | stools, 1)
        F = [(0, bar, "polished_blackstone"), (1, bar, "smooth_quartz_slab[type=bottom,waterlogged=false]"),
             (0, back, "dark_oak_planks"), (1, back, "green_stained_glass"),
             (0, stools, "spruce_fence[east=false,north=false,south=false,waterlogged=false,west=false]")]
        return F + self.table_sets(rest, "spruce")

    def f_sitting(self, room, inner, deck):
        return self.sofa_rows(inner, "orange_wool", "acacia", "spruce_slab")

    def f_game(self, room, inner, deck):
        mach = inner & (np.mod(self.WX, 3) == 0) & (np.mod(self.WZ, 3) == 0)
        return [(0, mach, "black_concrete"), (1, mach, "light_blue_stained_glass"),
                (0, room & ~mach, "purple_carpet")]

    def f_fastfood(self, room, inner, deck):
        cnt = self.counter(room, 147.5, -1.5, 6.0) | self.counter(room, 147.5, 9.0, 14.5)
        F = [(0, cnt, "white_concrete"), (1, cnt, "melon")]
        return F + self.table_sets(inner & ~dilate(cnt, 1), "birch", period=4)

    def f_burger(self, room, inner, deck):
        cnt = self.counter(room, 116.5, -14.0, -4.0)
        F = [(0, cnt, "orange_concrete"), (1, cnt, "red_concrete")]
        return F + self.table_sets(inner & ~dilate(cnt, 1), "oak", table="red_concrete")

    def f_buffet(self, room, inner, deck):
        s, t = self.s, self.t
        isl = room & (((np.abs(s - 176.0) < 0.6) | (np.abs(s - 180.0) < 0.6)) & (t > -9) & (t < 1)) | \
            room & (np.abs(t + 9.0) < 0.6) & (s > 175.4) & (s < 180.6)
        food = np.array([self.b(n) for n in ("cake[bites=0]", "melon", "pumpkin", "glass")], np.uint16)
        fi = food[np.mod(self.WX * 3 + self.WZ, 4)]
        rest = inner & ~dilate(isl, 2)
        pos = np.argwhere(isl)
        if len(pos):
            self.spots.setdefault("buffet servery", (int(pos[0][0]), int(pos[0][1]), FLOOR[deck] + 1))
        return [(0, isl, "smooth_quartz"), (1, isl, fi)] + self.table_sets(rest, "oak", tablecloth=True)

    def f_kids(self, room, inner, deck):
        balls = np.array([self.b(n) for n in ("red_wool", "yellow_wool", "blue_wool", "lime_wool")], np.uint16)
        bi = balls[np.mod(self.WX * 5 + self.WZ * 3, 4)]
        pit = inner & (self.s > 155) & (self.s < 160)
        slide = inner & (self.s >= 160) & (self.s < 163) & (np.mod(self.WX, 2) == 0)
        return [(0, pit, bi), (0, slide, "lime_concrete"), (1, slide & (np.mod(self.WZ, 2) == 0), "red_concrete"),
                (0, room & ~pit & ~slide, "yellow_carpet")]

    def f_restaurant(self, room, inner, deck):
        return self.table_sets(inner, "dark_oak", tablecloth=True)

    def f_drivers(self, room, inner, deck):
        bar = self.counter(room, 133.0, -3.5, 1.5)
        return [(0, bar, "spruce_planks"), (1, bar, "cake[bites=0]")] + \
            self.sofa_rows(inner & ~dilate(bar, 1), "brown_wool", "spruce", "spruce_slab")

    def f_cabins(self, room, inner, deck):
        part = room & (np.mod(self.s - 95.0, 3.2) < 0.9)
        bed = inner & ~part & (self.tp < -9.0) & (np.mod(self.s - 95.0, 3.2) > 1.6)
        self.n_cabins = int(np.floor((151.0 - 95.0) / 3.2))
        return [(0, part, "white_concrete"), (1, part, "white_concrete"), (2, part, "white_concrete"),
                (0, bed, "white_wool"), (0, room & ~part & ~bed, "light_blue_carpet")]

    def f_bridge(self, room, inner, deck):
        s, t = self.s, self.t
        front = np.where(self.at < 10, 192.5 - 0.06 * t ** 2, 191.0)
        cons = room & (s > front - 2.6) & (s < front - 1.4) & (self.at < 14.5)
        wing = room & (self.at > 14.0) & (np.abs(s - 188.0) < 0.6)
        helm = room & (np.abs(s - (192.5 - 5.0)) < 0.6) & (self.at < 0.6)
        chairs = room & (np.abs(s - 186.0) < 0.5) & ((np.abs(t - 3.0) < 0.6) | (np.abs(t + 3.0) < 0.6))
        pos = np.argwhere(helm)
        if len(pos):
            self.spots.setdefault("bridge helm", (int(pos[0][0]), int(pos[0][1]), FLOOR[deck] + 1))
        self.counts["seats"] += int(chairs.sum())
        return [(0, cons | wing, "polished_andesite"), (1, cons | wing, "light_blue_stained_glass"),
                (0, helm, "lodestone"),
                (0, chairs, "polished_blackstone_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]"),
                (0, room & ~cons & ~wing & ~helm & ~chairs, "gray_carpet")]

    # ------------------------------------------------------------ vehicles on car decks
    def vehicles(self, deck, R, interior):
        s, t = self.s, self.t
        park = (R == VEH) & interior & erode(interior, 1)
        for sw in STAIRS.values():
            park &= ~dilate(self.lobby_mask(sw), 3)
        park &= ~self.ramp_zone(deck)
        if deck == "5":
            under = dilate(self.M6, 1)
        else:
            under = np.zeros(self.shape, bool)
        park &= (s > 3)
        lane = np.round((t - 1.5) / 3.0)
        dt = t - (lane * 3.0 + 1.5)
        F = []
        colors = [self.b(n) for n in ("red_concrete", "blue_concrete", "white_concrete", "black_concrete",
                                       "gray_concrete", "light_blue_concrete", "yellow_concrete")]
        if deck == "7":
            kinds = ["car"]
        else:
            kinds = ["lorry", "car"]
        taken = np.zeros(self.shape, bool)
        out = {k: (np.zeros(self.shape, bool), np.zeros(self.shape, np.uint16)) for k in range(4)}
        for kind in kinds:
            ln, hw = (16.5, 1.3) if kind == "lorry" else (5.5, 0.95)
            body = 13.5 if kind == "lorry" else 4.3
            slot = np.floor((s - 4.0) / ln)
            ds = (s - 4.0) - slot * ln
            fp = (np.abs(dt) < hw) & (ds < body + (2.4 if kind == "lorry" else 0))
            okc = park & ~taken & (~under if kind == "lorry" else np.ones(self.shape, bool))
            key = (lane + 20) * 1000 + slot
            bad = np.unique(key[fp & ~okc])
            good = fp & ~np.isin(key, bad)
            keys = np.unique(key[good])
            dens = {"3": 0.55, "5": 0.5, "7": 0.45}[deck]
            chosen = [k for k in keys if hrand(deck, kind, k) < dens]
            m = good & np.isin(key, chosen)
            taken |= dilate(m, 1)
            col = np.zeros(self.shape, np.uint16)
            for k in chosen:
                col[m & (key == k)] = colors[int(hrand("c", deck, kind, k) * 1000) % len(colors)]
            if kind == "car":
                self.counts["cars"] += len(chosen)
                glassm = m & (ds > 1.0) & (ds < 3.4)
                F += [(0, m, col), (1, glassm, "black_stained_glass")]
            else:
                self.counts["lorries"] += len(chosen)
                trailer = m & (ds < body)
                cab = m & (ds >= body + 0.2)
                F += [(0, m, "black_concrete"), (1, trailer, col), (2, trailer, col), (3, trailer, col),
                      (1, cab, col), (2, cab, "black_stained_glass")]
        if deck == "7":
            self.parkable7 = park
        return F

    def ramp_zone(self, deck):
        z = np.zeros(self.shape, bool)
        for r in self.RAMPS:
            if deck in (r["lo"], r["hi"]):
                z |= dilate(self.ramp_band(r), 2)
        return z

    RAMPS = [
        dict(name="car ramp deck 3 -> 5", lo="3", hi="5", y0=65, y1=72, s0=111.0, s1=132.0, t0=-13.4, t1=-9.6),
        dict(name="car ramp deck 5 -> 6", lo="5", hi="6", y0=72, y1=76, s0=110.0, s1=122.0, t0=0.8, t1=7.0),
        dict(name="car ramp deck 6 -> 7", lo="6", hi="7", y0=76, y1=80, s0=126.0, s1=138.0, t0=-7.0, t1=-0.8),
        dict(name="Superstore atrium stairs deck 7 -> 8", lo="7", hi="8", y0=80, y1=86, s0=22.0, s1=34.0,
             t0=-2.4, t1=2.4),
        dict(name="Garden stairs deck 9 -> 10 sun deck", lo="9", hi="10", y0=91, y1=96, s0=19.6, s1=29.6,
             t0=-9.0, t1=-6.0),
    ]

    def ramp_band(self, r):
        return (self.s >= r["s0"] - 0.5) & (self.s <= r["s1"] + 0.5) & (self.t >= r["t0"]) & (self.t <= r["t1"])

    # ------------------------------------------------------------ deck 6 (hoistable car deck)
    def mezzanine(self):
        M = self.M6
        R = self.regions("6", M)
        wall, glass, door = self.walls(R, M)
        interior = M & ~wall
        F = self.vehicles_m6(R, interior)
        floor = np.where(np.mod(np.floor(self.t / 3.0 + 0.5), 1) == 0, 0, 0)
        del floor
        lay = self.get(76)
        lay[M] = self.b("gray_concrete")
        lane = (np.abs(self.t - np.round(self.t / 3.0) * 3.0) < 0.5) & M
        lay[lane & ~outer_of(M)] = self.b("yellow_concrete")
        lay[outer_of(M)] = self.b("light_gray_concrete")
        for y in (77, 78, 79):
            k = y - 77
            cur = self.get(y)
            cur[M] = 0
            cur[wall] = self.b("white_concrete")
            if k <= 1:
                cur[door] = 0
            for kk, m, blk in F:
                if kk == k:
                    mm = m & interior
                    cur[mm] = self.b(blk) if isinstance(blk, str) else blk[mm]
            if y == 79:
                lt = interior & (np.mod(self.WX, 5) == 2) & (np.mod(self.WZ, 5) == 2) & (cur == 0)
                cur[lt] = self.b("light[level=15,waterlogged=false]")
        # rail along the open edges of the hoistable deck
        edge = outer_of(M) & ~outer_of(self.H72)
        self.bars.setdefault(77, np.zeros(self.shape, bool))
        self.bars[77] |= edge
        # lights under the mezzanine on deck 5
        cur = self.get(75)
        lt = M & (np.mod(self.WX, 5) == 2) & (np.mod(self.WZ, 5) == 2) & (cur == 0)
        cur[lt] = self.b("light[level=15,waterlogged=false]")
        self.R["6"] = (R, wall, glass, door, M)

    def vehicles_m6(self, R, interior):
        save = self.counts["cars"]
        F = []
        s, t = self.s, self.t
        park = (R == VEH) & interior & erode(interior, 1) & ~self.ramp_zone("6")
        for sw in STAIRS.values():
            park &= ~dilate(self.lobby_mask(sw), 3)
        lane = np.round((t - 1.5) / 3.0)
        dt = t - (lane * 3.0 + 1.5)
        slot = np.floor((s - 4.0) / 5.5)
        ds = (s - 4.0) - slot * 5.5
        fp = (np.abs(dt) < 0.95) & (ds < 4.3)
        key = (lane + 20) * 1000 + slot
        bad = np.unique(key[fp & ~park])
        good = fp & ~np.isin(key, bad)
        chosen = [k for k in np.unique(key[good]) if hrand("6", k) < 0.5]
        m = good & np.isin(key, chosen)
        colors = [self.b(n) for n in ("red_concrete", "blue_concrete", "white_concrete", "black_concrete",
                                       "gray_concrete", "light_blue_concrete")]
        col = np.zeros(self.shape, np.uint16)
        for k in chosen:
            col[m & (key == k)] = colors[int(hrand("c6", k) * 1000) % len(colors)]
        F += [(0, m, col), (1, m & (ds > 1.0) & (ds < 3.4), "black_stained_glass")]
        self.counts["cars"] = save + len(chosen)
        return F

    # ------------------------------------------------------------ floor slabs
    def floors(self):
        for yf, F in self.F.items():
            if yf in (72,):
                above = "5"
            else:
                above = {65: "3", 80: "7", 86: "8", 91: "9", 96: "10", 100: "11", ROOF11: None}[yf]
            enclosed_above = self.E.get(above, np.zeros(self.shape, bool)) if above not in ("3", "5", None) \
                else (self.hull(yf + 1) if above else np.zeros(self.shape, bool))
            lay = self.get(yf)
            out = np.full(self.shape, self.b("white_concrete"), np.uint16)
            if above in ("3", "5", "7"):
                R = self.R[above][0]
                veh = (R == VEH)
                out[:] = self.b("light_gray_concrete")
                out[veh] = self.b("gray_concrete")
                lane = veh & (np.abs(self.t - np.round(self.t / 3.0) * 3.0) < 0.36) & (self.s > 6)
                out[lane] = self.b("yellow_concrete")
                lash = veh & ~lane & (np.mod(self.WX, 3) == 0) & (np.mod(self.WZ, 3) == 0)
                out[lash] = self.b("black_concrete")
                if above == "7":
                    sup = (self.s < 47.0)
                    out[sup] = self.b("polished_diorite")
                    walk = (R == WALK)
                    out[walk] = self.b("smooth_quartz")
                lamp = veh & ~lane & (np.mod(self.WX, 7) == 3) & (np.mod(self.WZ, 7) == 3) & (yf > 65)
                # ceiling lamps of the deck below (seen from below; flush with the car-deck floor above)
                out[lamp] = self.b("sea_lantern")
            elif above in ("8", "9", "10"):
                R = self.R[above][0]
                mats = {"shop": "polished_diorite", "boutique": "birch_planks", "cafe": "birch_planks",
                        "info": "smooth_quartz", "toilet": "white_terracotta", "crew": "light_gray_concrete",
                        "galley": "light_gray_concrete", "comfort": "cyan_wool", "business": "light_gray_wool",
                        "garden": "spruce_planks", "pub": "dark_oak_planks", "bar": "spruce_planks",
                        "sitting": "orange_terracotta", "game": "black_concrete", "fastfood": "white_terracotta",
                        "burger": "red_terracotta", "buffet": "oak_planks", "kids": "lime_wool",
                        "restaurant": "dark_oak_planks", "drivers": "brown_wool", "cabins": "white_wool",
                        "bridge": "gray_concrete", "walk": "smooth_quartz", "lobby": "smooth_quartz",
                        "public": "oak_planks", "vehicle": "gray_concrete", "pets": "light_gray_concrete"}
                for rid in [int(v) for v in np.unique(R) if v]:
                    out[R == rid] = self.b(mats.get(self.kind(rid), "smooth_quartz"))
            exposed = F & ~enclosed_above
            if yf == 80:
                exposed = F & (self.s < SUPER7_S)
            if yf == 72 or yf == 65:
                exposed = np.zeros(self.shape, bool)
            ex = np.full(self.shape, self.b("light_gray_concrete"), np.uint16)
            if yf == 96:
                ex[self.sundeck] = self.b("blue_concrete")
                sq = self.sundeck & (np.mod(self.WX, 9) < 2) & (np.mod(self.WZ, 9) < 2)
                ex[sq] = self.b("lime_concrete")
            if yf == 91:
                ex[:] = self.b("white_concrete")
            if yf == 86:
                ex[self.recess] = self.b("blue_concrete")
            out = np.where(exposed, ex, out).astype(np.uint16)
            edge = outer_of(F) & ~exposed
            out[edge] = self.b("white_concrete")
            lay[F] = out[F]
            self.F_exposed = getattr(self, "F_exposed", {})
            self.F_exposed[yf] = exposed

    # ------------------------------------------------------------ open decks: sun deck, forecastle, aft
    def exterior_decks(self):
        s, t, at = self.s, self.t, self.at
        # aft mooring deck on deck 7 level: bulwark and bollards
        aft = self.H72 & (s < SUPER7_S)
        o = outer_of(self.H72) & aft
        self.put(81, o, "white_concrete")
        self.bars.setdefault(82, np.zeros(self.shape, bool))
        self.bars[82] |= o
        boll = aft & ~o & ((np.abs(at - 12.0) < 0.6) & ((np.abs(s - 4.0) < 0.6) | (np.abs(s - 9.0) < 0.6)))
        self.put(81, boll, "polished_andesite")
        self.put(82, boll, "polished_andesite")
        winch = aft & ~o & (at < 2.5) & (np.abs(s - 6.0) < 1.2)
        self.put(81, winch, "gray_concrete")
        # forecastle (deck 8 level forward of the superstructure)
        fc = self.F[86] & ~self.E["8"] & (s > 150)
        self.forecastle = fc
        ofc = outer_of(self.F[86]) & fc
        self.put(87, ofc, "white_concrete")
        self.bars.setdefault(88, np.zeros(self.shape, bool))
        self.bars[88] |= ofc
        wl = fc & ~ofc & (at < 3.5) & (np.abs(s - 202.0) < 1.5)
        self.put(87, wl, "gray_concrete")
        bl = fc & ~ofc & (np.abs(at - 6.0) < 0.6) & (np.abs(s - 198.0) < 0.6)
        self.put(87, bl, "polished_andesite")
        self.put(88, bl, "polished_andesite")
        # sun deck furniture (deck 10 aft, open): benches, tables, sun loungers, glass wind screens
        sd = self.sundeck & ~dilate(self.lobby_mask(STAIRS["C"]), 1) & ~dilate(self.garden_top(), 1)
        inner = erode(sd, 2)
        bench = inner & (np.mod(self.WX, 6) == 0) & (np.mod(self.WZ, 4) == 0)
        seat = bench | (inner & (np.mod(self.WX, 6) == 1) & (np.mod(self.WZ, 4) == 0))
        lounger = inner & (np.mod(self.WX, 6) == 3) & (np.mod(self.WZ, 4) == 2) & (s < 40)
        tbl = inner & (np.mod(self.WX, 6) == 0) & (np.mod(self.WZ, 4) == 1)
        self.put(97, seat, "spruce_stairs[facing=north,half=bottom,shape=straight,waterlogged=false]")
        self.put(97, tbl, "spruce_trapdoor[facing=north,half=top,open=false,powered=false,waterlogged=false]")
        self.put(97, lounger, "birch_trapdoor[facing=north,half=bottom,open=false,powered=false,waterlogged=false]")
        self.counts["seats"] += int(seat.sum() + lounger.sum())
        pos = np.argwhere(seat)
        if len(pos):
            self.spots["sun deck bench"] = (int(pos[0][0]), int(pos[0][1]), 97)
        # lights on open decks
        for yf, ex in self.F_exposed.items():
            lt = ex & erode(ex, 1) & (np.mod(self.WX, 6) == 3) & (np.mod(self.WZ, 6) == 3)
            cur = self.get(yf + 1)
            lt &= cur == 0
            self.put(yf + 2, lt & (self.get(yf + 2) == 0), "light[level=15,waterlogged=false]")
        # open-deck railings at the outer edges of every exposed floor
        for yf, ex in self.F_exposed.items():
            edge = ex & outer_of(self.F[yf])
            if yf == 96:
                self.put(97, edge & self.sundeck, "white_concrete")         # glass wind screen on a sill
                self.put(98, edge & self.sundeck, "glass")
                edge = edge & ~self.sundeck
            if yf in (86,):
                edge = edge & ~self.forecastle
            self.bars.setdefault(yf + 1, np.zeros(self.shape, bool))
            self.bars[yf + 1] |= edge

    def garden_top(self):
        return self.garden_stair_mask() & (self.s > 28.0)

    # ------------------------------------------------------------ stairwells and lifts
    def core(self, name, sw):
        ax, az = self.lobby_anchor(sw)
        if ax < 0 or az < 0 or ax + 12 > self.shape[0] or az + 12 > self.shape[1]:
            return
        B = self.b
        L = self.L
        floors = STAIR_FLOORS
        top = floors[-1]
        roof = {96: 100}
        nxt = {f: (floors[i + 1] if i + 1 < len(floors) else 100) for i, f in enumerate(floors)}
        quartz, iron = B("smooth_quartz"), B("iron_block")
        light = B("light[level=15,waterlogged=false]")
        # clear the box and lay floors
        for yf in floors:
            deck = STAIR_DECK[yf]
            walled = deck in WALLED_LOBBY or (deck == "10" and name == "C")
            L[ax:ax + 12, az:az + 12, yf] = quartz
            for y in range(yf + 1, nxt[yf]):
                L[ax:ax + 12, az:az + 12, y] = 0
                if walled:
                    L[ax, az:az + 12, y] = B("white_concrete")
                    L[ax + 11, az:az + 12, y] = B("white_concrete")
                    L[ax:ax + 12, az, y] = B("white_concrete")
                    L[ax:ax + 12, az + 11, y] = B("white_concrete")
            L[ax + 2, az + 2, nxt[yf] - 1] = light
            L[ax + 9, az + 9, nxt[yf] - 1] = light
            if walled:
                for (i, j, f) in ((5, 0, "north"), (5, 11, "south"), (0, 8, "west"), (11, 8, "east")):
                    if deck == "10" or self.lobby_door_ok(ax + i, az + j, yf, f):
                        L[ax + i, az + j, yf + 1] = B(f"oak_door[facing={f},half=lower,hinge=left,open=false,"
                                                      f"powered=false]")
                        L[ax + i, az + j, yf + 2] = B(f"oak_door[facing={f},half=upper,hinge=left,open=false,"
                                                      f"powered=false]")
                if deck == "10":
                    L[ax:ax + 12, az:az + 12, 100] = B("white_concrete")
        # spiral stair 4 x 4 at i 6..9, j 3..6
        ring = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (3, 3), (2, 3), (1, 3), (0, 3), (0, 2), (0, 1)]
        si0, sj0 = ax + 6, az + 3
        for y in range(floors[0] + 1, top + 1):
            for (a, c) in ring:
                L[si0 + a, sj0 + c, y] = 0
            if y in floors:
                for (a, c) in ring:
                    L[si0 + a, sj0 + c, y] = 0
        for n in range(0, top - floors[0] + 1):
            y = floors[0] + n
            a, c = ring[n % 12]
            a2, c2 = ring[(n + 1) % 12]
            f = FACE[(a2 - a, c2 - c)]
            L[si0 + a, sj0 + c, y] = B(f"smooth_quartz_stairs[facing={f},half=bottom,shape=straight,"
                                       f"waterlogged=false]")
            self.counts["stair_blocks"] += 1
        for y in range(floors[0], 100):
            for (a, c) in ((1, 1), (2, 1), (1, 2), (2, 2)):
                L[si0 + a, sj0 + c, y] = B("sea_lantern") if (y % 4 == 0 and (a + c) % 2 == 0) else quartz
        glass = B("glass")
        for yf in floors:
            n = yf - floors[0]
            ks = range(3, 12) if yf == top else range(3, 11)
            for k in ks:
                a, c = ring[(n - k) % 12]
                if L[si0 + a, sj0 + c, yf + 1] == 0:
                    L[si0 + a, sj0 + c, yf + 1] = glass
        # ladder lift 4 x 4 at i 1..4, j 3..6: door on the east wall at j 4, button wall j 5
        li, lj = ax + 1, az + 3
        for y in range(floors[0], 100):
            for a in range(4):
                for c in range(4):
                    edge = a in (0, 3) or c in (0, 3)
                    L[li + a, lj + c, y] = (iron if (a == 3 and c == 2) else quartz) if edge else 0
            if y <= top + 1 and y > floors[0]:
                for c in (1, 2):
                    L[li + 1, lj + c, y] = B("ladder[facing=east,waterlogged=false]")
        L[li:li + 4, lj:lj + 4, 100] = quartz
        for yf in floors:
            for c in (1, 2):
                L[li + 2, lj + c, yf] = B("polished_andesite")             # the "lift car" landing
            L[li + 3, lj + 1, yf + 1] = B("iron_door[facing=east,half=lower,hinge=right,open=false,powered=false]")
            L[li + 3, lj + 1, yf + 2] = B("iron_door[facing=east,half=upper,hinge=right,open=false,powered=false]")
            L[li + 4, lj + 2, yf + 2] = B("polished_blackstone_button[face=wall,facing=east,powered=false]")
            L[li + 2, lj + 2, yf + 2] = B("polished_blackstone_button[face=wall,facing=west,powered=false]")
            # deck number on the lift's south wall (j = 6), seen from the forward side of the lobby
            deck = STAIR_DECK[yf]
            bm = text_bitmap(deck, DIGIT4, gap=False)
            ncol = bm.shape[0]
            i0 = li + 4 - ncol
            for cc in range(ncol):
                for r in range(4):
                    if bm[cc, r]:
                        yy = yf + 4 - r
                        if yy < nxt[yf]:
                            L[i0 + cc, lj + 3, yy] = B("black_concrete")
            self.signs.append(dict(x=self.world_of(li + 2, lj + 4)[0], y=yf + 2, z=self.world_of(li + 2, lj + 4)[1],
                                   text=f"Deck {deck} / Kansi {deck} - stairs {name}"))
        self.cores = getattr(self, "cores", {})
        self.cores[name] = dict(stairs=self.world_of(si0, sj0), lift=self.world_of(li, lj),
                                floors=floors)

    def lobby_door_ok(self, x, z, yf, f):
        """a lobby door only where something walkable is in front of it"""
        d = {"north": (0, -1), "south": (0, 1), "west": (-1, 0), "east": (1, 0)}[f]
        xx, zz = x + d[0], z + d[1]
        if not (0 <= xx < self.shape[0] and 0 <= zz < self.shape[1]):
            return False
        L = self.L
        free = {0, self.b("light[level=15,waterlogged=false]")}
        if L[xx, zz, yf + 1] not in free or L[xx, zz, yf + 2] not in free:
            L[xx, zz, yf + 1] = 0                                      # clear a parked-car corner etc.
            L[xx, zz, yf + 2] = 0
        return L[xx, zz, yf] != 0

    # ------------------------------------------------------------ ramps and stairs between decks
    def ramps(self):
        for r in self.RAMPS:
            band = self.ramp_band(r) & self.H72
            if not band.any():
                continue
            y0, y1 = r["y0"], r["y1"]
            f = np.clip((self.s - r["s0"]) / (r["s1"] - r["s0"]), 0, 1)
            Hs = y0 + 1 + (y1 - y0) * f                      # walking surface (absolute)
            Hq = np.floor(Hs * 2) / 2
            n = np.floor(Hq).astype(int)
            half = (Hq - n) > 0.25
            stairs = r["lo"] in ("7", "9")
            mat = "smooth_quartz" if stairs else "gray_concrete"
            slab = "smooth_quartz_slab[type=bottom,waterlogged=false]" if stairs else \
                "smooth_stone_slab[type=bottom,waterlogged=false]"
            cut = band & (n - 1 < y1) & (n >= y1 - 3)
            hi = half.astype(int)
            for y in range(y0 + 1, y1 + 4):
                if y < y1 or (y == y1):
                    self.put(y, band & (y <= n - 1) & ((y < y1) | (n - 1 >= y1)), mat)
                slabm = band & half & (y == n)
                self.put(y, slabm, slab)
                air = band & (y >= n + hi) & (y < n + hi + 3)
                if y >= y1:
                    air &= cut
                self.put(y, air & ~slabm, "air")
            # top of the ramp is the upper floor itself
            self.put(y1, band & (n - 1 >= y1), mat)
            # railings around the opening in the upper floor (not across the top end)
            hole = cut & (n - 1 < y1)
            ring = dilate(hole, 1) & ~hole & self.F.get(y1, self.H72) & ~(band & (n - 1 >= y1))
            ring &= self.get(y1) != 0
            self.bars.setdefault(y1 + 1, np.zeros(self.shape, bool))
            self.bars[y1 + 1] |= ring & (self.get(y1 + 1) == 0)
            if stairs:
                self.counts["stair_blocks"] += int(band.sum())
            r["top_cells"] = int((band & (n - 1 >= y1)).sum())
        # garden roof: glass over the winter garden, open over its stairs
        g = self.E["9"] & (self.s >= 19.0) & (self.s < 29.8)
        lay = self.get(96)
        gl = g & ~outer_of(g) & ~self.garden_stair_mask()
        lay[gl] = self.b("glass")

    # ------------------------------------------------------------ stern doors, gangway doors
    def stern_and_doors(self):
        s, t = self.s, self.t
        for deck, (t0, t1) in STERN_DOOR.items():
            ya, yb = ROWS[deck]
            if deck == "5":
                yb = 78
            door = (s < 1.6) & (t >= t0) & (t <= t1) & self.H72
            for y in range(ya, yb + 1):
                self.put(y, door & (self.get(y) != 0), "air")
        self.doors = {}
        for deck, (a, c) in GANGWAY.items():
            yf = FLOOR[deck]
            env = self.E[deck]
            o = outer_of(env) & (s >= a) & (s < c) & (t > 0)
            for y in (yf + 1, yf + 2, yf + 3):
                self.put(y, o, "air")
            # keep a clear path inward
            path = dilate(o, 2) & env & (t > 9.0) & (s >= a - 0.5) & (s < c + 0.5)
            for y in (yf + 1, yf + 2):
                cur = self.get(y)
                path2 = path & (cur != 0) & ~np.isin(cur, [self.b("light[level=15,waterlogged=false]")])
                cur[path2] = 0
            pos = np.argwhere(o)
            if len(pos):
                cs = self.s[o].mean()
                k = np.argmin(np.abs(self.s[o] - cs))
                self.doors[deck] = (int(pos[k][0]), int(pos[k][1]), yf + 1)

    # ------------------------------------------------------------ lifesaving
    def boats_and_rafts(self):
        s, at = self.s, self.at
        boat = np.zeros(self.shape, bool)
        for a, c in BOATS:
            boat |= (s >= a) & (s < c) & (at >= 12.8) & (at <= 14.6) & self.recess
        self.put(87, boat, "orange_concrete")
        self.put(88, boat, "orange_concrete")
        self.put(89, boat & ((np.mod(s, 2.0) < 1.0)), "white_concrete")
        self.n_boats = 2 * len(BOATS)
        # davits
        dav = self.recess & (at > 14.7) & np.isin(np.round(s), [int(a) - 1 for a, _ in BOATS] +
                                                   [int(c) + 1 for _, c in BOATS])
        for y in (87, 88, 89, 90):
            self.put(y, dav, "light_gray_concrete")
        # liferaft canisters along the funnel deck sides, MES containers forward of them (deck 10 level)
        fd = self.funnel_deck
        can = fd & (np.abs(self.at - 13.0) < 0.6) & (np.mod(np.floor(s), 3) == 0) & (s > 60) & (s < 88)
        self.put(97, can, "white_concrete")
        self.put(98, can, "white_concrete")
        self.counts["liferafts"] = int(can.sum())
        mes = fd & (self.at > 11.5) & (self.at < 14.0) & (s > 88.5) & (s < 91.5)
        self.put(97, mes, "white_concrete")
        self.put(98, mes, "orange_concrete")
        self.put(99, mes, "white_concrete")

    # ------------------------------------------------------------ funnel, arches, mast, top deck
    def crew_top(self, env, ya, yb):
        o = outer_of(env)
        R = np.where(env, CLOSED, 0).astype(np.int16)
        wall, glass, door = self.walls(R, env)
        for y in range(ya, yb + 1):
            lay = np.zeros(self.shape, np.uint16)
            lay[wall] = self.b("white_concrete")
            if y - ya <= 1:
                lay[door] = 0
            if y == yb:
                lt = env & ~wall & (np.mod(self.WX, 5) == 2) & (np.mod(self.WZ, 5) == 2)
                lay[lt] = self.b("light[level=15,waterlogged=false]")
            lay[o] = self.exterior("11", y, o)
            cur = self.get(y)
            cur[env] = lay[env]
        self.put(ROOF11, env, "white_concrete")
        # crew door from the open roof (aft face)
        d = o & (self.s < 105.5) & (self.at < 1.0)
        for y in (101, 102):
            self.put(y, d, "air")

    def funnel_and_mast(self):
        s, t, at = self.s, self.t, self.at
        F = FUNNEL
        topm = None
        for y in range(F["base"], F["top"] + 2):
            f = (y - F["base"]) / (F["top"] - F["base"])
            a0 = F["s0"] + 4.0 * f
            a1 = F["s1"] - 2.0 * f
            hw = F["hw"] - 1.0 * f
            mid, hl = (a0 + a1) / 2, (a1 - a0) / 2
            m = (np.abs(s - mid) <= hl) & (at <= hw * np.sqrt(np.clip(1 - (np.abs(s - mid) / hl) ** 6, 0, 1)))
            mo = outer_of(m)
            blk = np.full(self.shape, self.b("white_concrete"), np.uint16)
            if y <= F["top"] - 2:
                blk[mo & (y % 2 == 0)] = self.b("light_gray_concrete")      # louvres
            else:
                blk[mo] = self.b("lime_concrete")                           # green band under the arches
            if y == F["top"] + 1:
                blk[m] = self.b("gray_concrete")
                topm = m
            self.put(y, m, blk)
        pipes = topm & (np.abs(s - 76.0) < 5.0) & (at < 2.5) & (np.mod(self.WX + self.WZ, 2) == 0)
        for y in range(F["top"] + 2, F["top"] + 6):
            self.put(y, pipes, "light_gray_concrete" if y < F["top"] + 5 else "black_concrete")
        if pipes.any():
            p = np.argwhere(pipes)[0]
            self.spots["funnel top (exhaust pipe)"] = (int(p[0]), int(p[1]), F["top"] + 5)
        # two red arches over the funnel, rising from aft to forward
        for tc in (-3.8, 3.8):
            for sa in np.arange(50.0, 96.0, 0.25):
                yy = 100 + 11.0 * np.sin(np.pi / 2 * np.clip((sa - 50.0) / 32.0, 0, 1))
                m = (np.abs(s - sa) < 0.5) & (np.abs(t - tc) < 0.9)
                self.put(int(round(yy)), m, "red_concrete")
        # radar mast with a red arch over the top deck forward
        mast = (np.abs(s - 176.0) < 0.6) & (at < 0.6)
        for y in range(ROOF11 + 1, ROOF11 + 9):
            self.put(y, mast, "white_concrete")
        self.put(ROOF11 + 6, (np.abs(s - 176.0) < 0.6) & (at < 4.0), "white_concrete")
        self.put(ROOF11 + 9, mast, "sea_lantern")
        for ta in np.arange(-8.0, 8.01, 0.25):
            yy = ROOF11 + 5.0 * np.cos(np.pi / 2 * ta / 8.0)
            m = (np.abs(s - 179.0) < 0.9) & (np.abs(t - ta) < 0.5)
            self.put(int(round(yy)), m, "red_concrete")
        # MEGASTAR in green on the sides of the top deck
        bm = text_bitmap("MEGASTAR")
        n = bm.shape[0]
        mid = 147.0
        col = np.where(t < 0, np.floor(mid + n / 2 - s), np.floor(s - (mid - n / 2))).astype(int)
        inn = (col >= 0) & (col < n)
        cc = np.clip(col, 0, n - 1)
        side = outer_of(self.E["11"]) & (at > 8.0)
        for r in range(5):
            y = ROOF11 - r
            hit = side & inn & bm[cc, r]
            self.put(y, hit, "lime_concrete")

    # ------------------------------------------------------------ hull livery and names
    def livery(self):
        s, t, at = self.s, self.t, self.at
        for y in range(63, 86):
            m = self.hull(y) if y < 72 else self.H72
            if y >= 81:
                m = m & (s >= SUPER7_S)
            o = outer_of(m)
            cur = self.get(y)
            o &= (cur != 0) & (cur != self.b("black_stained_glass"))
            if y <= 63:
                continue
            lime, red, navy = self.b("lime_concrete"), self.b("red_concrete"), self.b("blue_concrete")
            blk = cur.copy()
            green = (s > 158) & (y <= 64 + (s - 158) * 0.5)
            green |= ((s - 120.0) / 18.0) ** 2 + ((y - 70.0) / 2.6) ** 2 <= 1
            green |= ((s - 92.0) / 8.0) ** 2 + ((y - 78.0) / 3.5) ** 2 <= 1
            green |= ((s - 104.0) / 3.5) ** 2 + ((y - 66.0) / 1.8) ** 2 <= 1
            green |= ((s - 20.0) / 10.0) ** 2 + ((y - 76.0) / 2.0) ** 2 <= 1
            blk[o & green] = lime
            ph = 2 * np.pi * (s - 10.0) / 95.0
            r1 = np.abs(y - (73.0 + 5.0 * np.sin(ph))) < 0.6
            r2 = np.abs(y - (73.0 - 5.0 * np.sin(ph))) < 0.6
            red_line = (r1 | r2) & (s > 78) & (s < 170) & ~green
            blk[o & red_line] = red
            cur[o] = blk[o]
        # TALLINK (navy) SHUTTLE (red) aft, MEGASTAR (navy) forward, rows y 66..70 on both sides
        self.hull_text("TALLINK", 5.0, 66, "blue_concrete")
        self.hull_text("SHUTTLE", 52.0, 66, "red_concrete")
        self.hull_text("MEGASTAR", 126.0, 75, "blue_concrete", colw=1.2)

    def hull_text(self, word, s_start, y_bottom, block, colw=1.5):
        """letters 5 blocks tall, colw metres per font column (so the jagged rotated hull side never skips one)"""
        bm = text_bitmap(word)
        n = bm.shape[0]
        s, t = self.s, self.t
        length = n * colw
        col = np.where(t < 0, np.floor((s_start + length - s) / colw), np.floor((s - s_start) / colw)).astype(int)
        inn = (col >= 0) & (col < n)
        cc = np.clip(col, 0, n - 1)
        for r in range(5):
            y = y_bottom + 4 - r
            m = outer_of(self.hull(y) if y < 72 else self.H72)
            hit = m & inn & bm[cc, r] & (self.at > 10)
            hit &= self.get(y) != 0
            self.put(y, hit, block)
            if hit.any() and word == "TALLINK":
                p = np.argwhere(hit & (t > 0))
                if len(p):
                    self.spots.setdefault("hull lettering TALLINK (starboard)", (int(p[0][0]), int(p[0][1]), y))

    # ------------------------------------------------------------ iron-bar railings with connections
    def railings(self):
        solid = None
        for y, bm in sorted(self.bars.items()):
            lay = self.get(y)
            bm = bm & (lay == 0)
            if not bm.any():
                continue
            below = self.get(y - 1)
            bm &= below != 0
            con = {}
            for name, (dx, dz) in (("east", (1, 0)), ("west", (-1, 0)), ("south", (0, 1)), ("north", (0, -1))):
                nb = shift(bm, dx, dz) | (shift(lay, dx, dz) != 0)
                con[name] = nb
            xs, zs = np.nonzero(bm)
            for x, z in zip(xs, zs):
                st = ",".join(f"{k}={str(bool(con[k][x, z])).lower()}" for k in ("east", "north", "south"))
                lay[x, z] = self.b(f"iron_bars[{st},waterlogged=false,west={str(bool(con['west'][x, z])).lower()}]")
        del solid

    # ------------------------------------------------------------ report
    def report(self):
        def w(c):
            if c is None:
                return None
            x, z = self.world_of(c[0], c[1])
            return [x, int(c[2]), z]

        spots = {}
        for k, c in self.spots.items():
            x, z = self.world_of(c[0], c[1])
            spots[k] = [x, int(c[2]), z, self.P.states[int(self.L[c[0], c[1], c[2]])]]
        # car-deck lane line and the passenger doors
        lx, lz = self.cell(80.0, 1.5 + 3.0 * 2 - 1.5)
        if 0 <= lx < self.shape[0] and 0 <= lz < self.shape[1]:
            x, z = self.world_of(lx, lz)
            spots["car deck 3 lane line (floor)"] = [x, 65, z, self.P.states[int(self.L[lx, lz, 65])]]
        for d, c in self.doors.items():
            x, z = self.world_of(c[0], c[1])
            spots[f"passenger door deck {d} (starboard)"] = [x, c[2], z, self.P.states[int(self.L[c[0], c[1], c[2]])]]
        stern = {}
        for deck, (t0, t1) in STERN_DOOR.items():
            pts = [frame_point(0.0, t0), frame_point(0.0, t1)]
            stern[f"deck {deck}"] = dict(floor_y=FLOOR[deck], from_xz=[round(float(pts[0][0]), 1), round(float(pts[0][1]), 1)],
                                         to_xz=[round(float(pts[1][0]), 1), round(float(pts[1][1]), 1)],
                                         clear_rows=[ROWS[deck][0], 78 if deck == "5" else ROWS[deck][1]])
        gang = {}
        for deck, (a, c) in GANGWAY.items():
            p = frame_point((a + c) / 2, HALF)
            gang[f"deck {deck}"] = dict(s=[a, c], hull_face_xz=[round(float(p[0]), 1), round(float(p[1]), 1)],
                                        floor_y=FLOOR[deck], door_rows=[FLOOR[deck] + 1, FLOOR[deck] + 3])
        ytop = self.ctx.get("ytop")
        quay_y = None
        if ytop is not None:
            q = frame_point(80.0, HALF + QUAY_GAP + 3.0) - np.array([self.gx0, self.gz0])
            qx, qz = int(q[0]), int(q[1])
            if 0 <= qx < ytop.shape[0] and 0 <= qz < ytop.shape[1]:
                quay_y = int(ytop[qx, qz])
        bow = frame_point(LOA, 0)
        return dict(
            name=NAME, berth="West Terminal 2, berth LJ7: starboard side to the quay, stern to the linkspan",
            transom_centre_xz=[round(float(C0[0]), 1), round(float(C0[1]), 1)],
            bow_xz=[round(float(bow[0]), 1), round(float(bow[1]), 1)],
            heading_deg=round(float(np.degrees(np.arctan2(U[0], -U[1])) % 360), 1),
            length=LOA, beam=BEAM, keel_y=KEEL_Y, waterline_y=WL_Y, floors=FLOOR, roof_y=100, top_deck_roof_y=ROOF11,
            quay_top_y=quay_y, stern_doors=stern, gangway_doors=gang, cores=getattr(self, "cores", {}),
            rooms=len(self.rooms_built), room_list=sorted({(r["deck"], r["name"]) for r in self.rooms_built}),
            counts=dict(self.counts, rescue_boats=getattr(self, "n_boats", 0), lifts=len(getattr(self, "cores", {})),
                        spiral_stairs=len(getattr(self, "cores", {})), cabins=getattr(self, "n_cabins", 0),
                        mes=2),
            ramps=[dict(name=r["name"], s=[r["s0"], r["s1"]], y=[r["y0"], r["y1"]]) for r in self.RAMPS],
            spots=spots, signs=self.signs,
            notes=["layout traced from Tallink's deck plans; heights, deck 11, crew areas and livery partly guessed "
                   "(features/megastar/research.md)",
                   "sign texts are listed in 'signs' (the pipeline writes no block entities yet)"],
        )


def build(ctx):
    import config as Cfg
    G = ctx["G"]
    Wg, Dg, _ = G.shape
    gx0, gz0 = Cfg.GX0, Cfg.GZ0
    pts = np.array([frame_point(s, t) for s in (-4, LOA + 4) for t in (-22, 22)]) - np.array([gx0, gz0])
    x0, z0 = np.floor(pts.min(0)).astype(int)
    x1, z1 = np.ceil(pts.max(0)).astype(int) + 1
    if x0 < 0 or z0 < 0 or x1 > Wg or z1 > Dg:
        return dict(name=NAME, notes=["outside this tile grid"])
    return Megastar(ctx, int(x0), int(z0), int(x1), int(z1), gx0, gz0).run()
