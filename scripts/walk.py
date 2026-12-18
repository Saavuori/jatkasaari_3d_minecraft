"""Walk test: where can a villager (or a player who does not jump) get to in a built grid?

    import walk
    w = walk.Walk(G, P.states)                     # G[x, z, y] palette ids, any crop of a tile grid
    seen = w.flood((x, z, y))                      # every standing cell reachable from that cell
    w.assert_reachable((x, z, y), [(x1, z1, y1), ...], near=True)

A cell (x, z, y) is the block the walker's feet are in. Rules (a simplified villager):
  - it stands on a full block (feet in the cell above it), or on a bottom slab / a stair (feet in the
    slab's own cell, half a block up), and needs two free blocks for its body;
  - a stair counts as a ramp from half a block to a full block whichever way it faces (so stair to
    stair, one block up each, needs no jump); the facing is not checked;
  - it moves to one of the four neighbour columns (no diagonals, so no squeezing past corners);
  - up at most `step_up` blocks: 1.0 = a villager, which jumps one block; 0.5 = no jumping, only slabs
    and stairs (use this for stair cores: a walk that needs no jump is the comfortable one);
  - down at most `drop` blocks (3: no fall damage);
  - wooden doors are passable (villagers open them); iron doors, fence gates, trapdoors are not;
  - fences, walls, panes and bars block the way and cannot be climbed over; ladders and vines are air
    (villagers do not climb);
  - water and lava are not walked through.
near=True accepts a target when a reachable standing cell touches it (side by side, at most one block
up or down): right for beds, workstations, chests. A door is its own standing cell.

Coordinates are grid cells of G. For world coordinates pass origin=(gx0, gz0, 0) and use world cells.
"""
from collections import deque

import numpy as np

PASS, FULL, HALF, OBST, TALL, STAIR = 0, 1, 2, 3, 4, 5

_PASS_NAMES = {"air", "cave_air", "void_air", "light", "ladder", "vine", "torch", "wall_torch", "lever",
               "redstone_torch", "redstone_wall_torch", "rail", "powered_rail", "detector_rail",
               "activator_rail", "short_grass", "tall_grass", "fern", "large_fern", "dead_bush", "snow",
               "dandelion", "poppy", "blue_orchid", "allium", "azure_bluet", "oxeye_daisy", "cornflower",
               "lily_of_the_valley", "sunflower", "lilac", "rose_bush", "peony", "wheat", "carrots",
               "potatoes", "beetroots", "sweet_berry_bush", "moss_carpet", "tripwire", "string",
               "structure_void"}
_PASS_SUFFIX = ("_carpet", "_sign", "_banner", "_button", "_pressure_plate", "_tulip", "_sapling",
                "_torch", "_mushroom")
_WOOD = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry", "bamboo",
         "crimson", "warped", "pale_oak")
# blocks that stop the walker but are no floor (furniture and thin things)
_OBST_NAMES = {"chest", "trapped_chest", "ender_chest", "cauldron", "water_cauldron", "lava_cauldron",
               "powder_snow_cauldron", "composter", "lectern", "bell", "brewing_stand", "anvil",
               "chipped_anvil", "damaged_anvil", "grindstone", "stonecutter", "enchanting_table", "hopper",
               "flower_pot", "lantern", "soul_lantern", "campfire", "soul_campfire", "chain", "end_rod",
               "iron_bars", "glass_pane", "scaffolding", "cobweb", "cactus", "bamboo", "sea_pickle",
               "conduit", "lightning_rod", "daylight_detector", "dragon_egg", "cake", "candle", "water",
               "lava", "bubble_column", "fire", "soul_fire", "magma_block",
               "decorated_pot", "iron_door"}
_OBST_SUFFIX = ("_bed", "_pane", "_trapdoor", "_fence_gate", "_head", "_skull", "_candle", "_door",
                "_anvil", "_hanging_sign", "_chain", "_bars", "potted_")
_TALL_SUFFIX = ("_fence", "_wall")              # 1.5 blocks high: nothing gets over them


def classify(state):
    """PASS / FULL / HALF / OBST / TALL for a block state string."""
    name = state.split("[")[0].split(":")[-1]
    props = state.split("[", 1)[1][:-1] if "[" in state else ""
    if name in _PASS_NAMES or name.endswith(_PASS_SUFFIX):
        return PASS
    if name.endswith("_door"):
        return PASS if name[:-5] in _WOOD else OBST          # villagers open wooden doors only
    if name.endswith("_slab"):
        return HALF if "type=bottom" in props else FULL      # top and double slabs: a full block's top
    if name.endswith("_stairs"):
        return FULL if "half=top" in props else STAIR
    if name in ("farmland", "dirt_path"):
        return FULL                                          # 15/16 high: a floor
    if name.endswith(_TALL_SUFFIX):
        return TALL
    if name in _OBST_NAMES or name.endswith(_OBST_SUFFIX) or name.startswith("potted_"):
        return OBST
    return FULL


class Walk:
    def __init__(self, G, states, step_up=1.0, drop=3, origin=(0, 0, 0)):
        self.G = G
        self.origin = tuple(origin)
        self.up2 = int(round(step_up * 2))            # heights in half blocks
        self.drop2 = int(drop * 2)
        lut = np.array([classify(s) for s in states], np.uint8)
        c = lut[G]                                     # [x, z, y]
        self.cls = c
        free = c == PASS
        tall_below = np.zeros_like(free)
        tall_below[:, :, 1:] = c[:, :, :-1] == TALL    # the cell over a fence is no place to stand or pass
        self.free = free & ~tall_below
        up1 = np.zeros_like(free)
        up1[:, :, :-1] = self.free[:, :, 1:]
        up2 = np.zeros_like(free)
        up2[:, :, :-2] = self.free[:, :, 2:]
        below_full = np.zeros_like(free)
        below_full[:, :, 1:] = c[:, :, :-1] == FULL
        # feet in a free cell over a full block; or feet in a slab/stair cell, half a block up
        self.stand_full = self.free & up1 & below_full
        self.stand_half = ((c == HALF) | (c == STAIR)) & up1 & up2
        self.stair = c == STAIR
        self.stand = self.stand_full | self.stand_half

    # ---------------------------------------------------------------- cells
    def _local(self, cell):
        return cell[0] - self.origin[0], cell[1] - self.origin[1], cell[2] - self.origin[2]

    def _world(self, cell):
        return cell[0] + self.origin[0], cell[1] + self.origin[1], cell[2] + self.origin[2]

    def _h2(self, x, z, y):
        """(lowest, highest) standing height in the cell, in half blocks: a stair is a ramp."""
        if self.stair[x, z, y]:
            return 2 * y + 1, 2 * y + 2
        h = 2 * y + (1 if self.stand_half[x, z, y] else 0)
        return h, h

    def _clear(self, x, z, y_from, y_to):
        """Are the cells y_from..y_to (inclusive) of a column free for a body?"""
        if y_to < y_from:
            return True
        if y_to >= self.free.shape[2]:
            return False
        return bool(self.free[x, z, y_from:y_to + 1].all())

    def standing(self, cell):
        """Can the walker stand with its feet in this cell?"""
        x, z, y = self._local(cell)
        s = self.stand.shape
        return 0 <= x < s[0] and 0 <= z < s[1] and 0 <= y < s[2] and bool(self.stand[x, z, y])

    def snap(self, cell):
        """The standing cell at or just above/below a cell (a door's lower half, a slab ...), or None."""
        for dy in (0, -1, 1):
            c = (cell[0], cell[1], cell[2] + dy)
            if self.standing(c):
                return c
        return None

    # ---------------------------------------------------------------- flood
    def flood(self, start, box=None):
        """Every standing cell reachable from start. box (x0, z0, x1, z1), x1/z1 exclusive, fences the walk in.
        Returns a set of cells (in the coordinates of `origin`)."""
        s0 = self.snap(start)
        if s0 is None:
            raise ValueError(f"walk start {start} is not a place to stand")
        W, D, H = self.stand.shape
        lx0, lz0, lx1, lz1 = 0, 0, W, D
        if box is not None:
            lx0, lz0 = max(box[0] - self.origin[0], 0), max(box[1] - self.origin[1], 0)
            lx1, lz1 = min(box[2] - self.origin[0], W), min(box[3] - self.origin[1], D)
        start = self._local(s0)
        seen = {start}
        todo = deque([start])
        stand, up2, drop2 = self.stand, self.up2, self.drop2
        while todo:
            x, z, y = todo.popleft()
            lo, h = self._h2(x, z, y)
            head = (h + 3) // 2                       # top cell the body is in (1.95 blocks tall)
            for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, nz = x + dx, z + dz
                if not (lx0 <= nx < lx1 and lz0 <= nz < lz1):
                    continue
                for ny in range(max(y - 4, 0), min(y + 2, H)):
                    if not stand[nx, nz, ny] or (nx, nz, ny) in seen:
                        continue
                    nlo, nh = self._h2(nx, nz, ny)
                    if nlo - h > up2 or lo - nh > drop2:      # too far up / too far down
                        continue
                    d = nh - h
                    nhead = (nh + 3) // 2
                    if d > 0 and not self._clear(x, z, head + 1, nhead):      # rise in the own column
                        continue
                    if d < 0 and not self._clear(nx, nz, nhead + 1, head):    # step out over the edge
                        continue
                    seen.add((nx, nz, ny))
                    todo.append((nx, nz, ny))
        if self.origin != (0, 0, 0):
            return {self._world(c) for c in seen}
        return seen

    @staticmethod
    def touches(seen, target):
        """Is a reached standing cell side by side with the target block (at most one block up/down)?"""
        x, z, y = target
        return any((x + dx, z + dz, y + dy) in seen
                   for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)) for dy in (0, -1, 1))

    def unreachable(self, start, targets, near=False, box=None, seen=None):
        """The targets that cannot be reached from start (an empty list = all fine)."""
        seen = self.flood(start, box) if seen is None else seen
        bad = []
        for t in targets:
            t = tuple(int(v) for v in t)
            ok = self.touches(seen, t) if near else any((t[0], t[1], t[2] + dy) in seen for dy in (0, -1, 1))
            if not ok:
                bad.append(t)
        return bad

    def assert_reachable(self, start, targets, near=False, box=None, what="target"):
        bad = self.unreachable(start, targets, near, box)
        assert not bad, f"{len(bad)} {what}(s) not reachable from {start}: {bad[:10]}"
