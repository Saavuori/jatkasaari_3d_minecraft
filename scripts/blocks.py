"""Block palette with approximate average texture colours, and colour matching in CIELAB."""
import numpy as np
from scipy.spatial import cKDTree

# Approximate average colours of block top/side textures (sRGB).
COLORS = {
    "white_concrete": (207, 213, 214), "white_bed": (234, 236, 237), "light_gray_concrete": (125, 125, 115),
    "gray_concrete": (54, 57, 61), "black_concrete": (8, 10, 15),
    "brown_concrete": (96, 59, 31), "red_concrete": (142, 32, 32),
    "orange_concrete": (224, 97, 0), "yellow_concrete": (240, 175, 21),
    "green_concrete": (73, 91, 36), "cyan_concrete": (21, 119, 136),
    "light_blue_concrete": (35, 137, 198), "blue_concrete": (44, 46, 143),
    "terracotta": (152, 94, 67), "white_terracotta": (209, 178, 161),
    "light_gray_terracotta": (135, 106, 97), "gray_terracotta": (57, 42, 35),
    "black_terracotta": (37, 22, 16), "brown_terracotta": (77, 51, 35),
    "red_terracotta": (143, 61, 46), "orange_terracotta": (161, 83, 37),
    "yellow_terracotta": (186, 133, 35), "green_terracotta": (76, 83, 42),
    "cyan_terracotta": (86, 91, 91), "light_blue_terracotta": (113, 108, 137),
    "lime_terracotta": (103, 117, 52), "blue_terracotta": (74, 59, 91),
    "stone": (125, 125, 125), "smooth_stone": (158, 158, 158), "andesite": (136, 136, 136),
    "polished_andesite": (132, 134, 133), "diorite": (188, 182, 183),
    "polished_diorite": (192, 193, 194), "granite": (149, 103, 85),
    "polished_granite": (154, 106, 89), "stone_bricks": (122, 121, 122),
    "deepslate_tiles": (54, 54, 55), "polished_deepslate": (72, 72, 73), "tuff": (108, 109, 102),
    "calcite": (223, 224, 220), "bricks": (150, 97, 83), "mud_bricks": (137, 103, 79),
    "smooth_sandstone": (223, 214, 170), "sand": (219, 207, 163), "gravel": (131, 127, 126),
    "dirt": (134, 96, 67), "coarse_dirt": (119, 85, 59), "packed_mud": (142, 106, 79),
    "smooth_quartz": (236, 230, 223), "oak_planks": (162, 130, 78),
    "spruce_planks": (114, 84, 48), "birch_planks": (192, 175, 121),
    "dark_oak_planks": (66, 43, 20), "iron_block": (220, 220, 220),
    "polished_blackstone": (53, 48, 56), "prismarine": (99, 156, 151),
    "dark_prismarine": (51, 91, 75), "moss_block": (89, 109, 45),
    "grass_block": (98, 140, 62), "dirt_path": (148, 122, 65),
}

WALL = ["white_concrete", "light_gray_concrete", "gray_concrete", "brown_concrete",
        "terracotta", "white_terracotta", "light_gray_terracotta", "gray_terracotta",
        "brown_terracotta", "red_terracotta", "orange_terracotta", "yellow_terracotta",
        "cyan_terracotta", "light_blue_terracotta", "stone", "smooth_stone", "andesite",
        "polished_andesite", "diorite", "polished_diorite", "granite", "stone_bricks",
        "deepslate_tiles", "polished_deepslate", "tuff", "calcite", "bricks", "mud_bricks",
        "smooth_sandstone", "smooth_quartz", "spruce_planks", "birch_planks",
        "dark_oak_planks", "iron_block", "polished_blackstone", "black_concrete"]
ROOF = ["white_concrete", "light_gray_concrete", "gray_concrete", "black_concrete",
        "light_gray_terracotta", "gray_terracotta", "brown_terracotta", "red_terracotta",
        "cyan_terracotta", "green_terracotta", "blue_terracotta", "stone", "smooth_stone",
        "andesite", "polished_andesite", "polished_diorite", "deepslate_tiles",
        "polished_deepslate", "tuff", "calcite", "moss_block", "iron_block",
        "polished_blackstone", "gravel"]
GROUND = ["grass_block", "moss_block", "dirt", "coarse_dirt", "packed_mud", "gravel", "sand",
          "stone", "smooth_stone", "andesite", "polished_andesite", "gray_concrete",
          "light_gray_concrete", "stone_bricks", "tuff", "dirt_path", "polished_diorite",
          "calcite", "red_terracotta", "green_terracotta"]


def srgb_to_lab(rgb):
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], axis=-1)


class Matcher:
    """Nearest block by CIELAB distance."""

    def __init__(self, names):
        self.names = list(names)
        self.tree = cKDTree(srgb_to_lab([COLORS[n] for n in self.names]))

    def match(self, rgb):
        """rgb: (..., 3) array -> array of indices into self.names."""
        rgb = np.asarray(rgb)
        _, idx = self.tree.query(srgb_to_lab(rgb.reshape(-1, 3)))
        return idx.reshape(rgb.shape[:-1])


BLOCK_DTYPE = np.uint16   # palette ids in the tile grids (2 bytes: up to 65535 block states)


class Palette:
    """Global block-state palette (index 0 = air), stored in BLOCK_DTYPE grids."""

    def __init__(self):
        self.states = ["minecraft:air"]
        self.index = {"minecraft:air": 0}

    def __call__(self, state):
        if ":" not in state.split("[")[0]:
            state = "minecraft:" + state
        i = self.index.get(state)
        if i is None:
            i = len(self.states)
            if i > np.iinfo(BLOCK_DTYPE).max:
                raise ValueError("palette overflow")
            self.states.append(state)
            self.index[state] = i
        return i


EXTRA_RGB = {"deepslate_bricks": (70, 70, 71), "light_blue_stained_glass": (102, 153, 216),
             "cherry_leaves": (229, 172, 194), "cherry_log": (54, 33, 44), "oak_fence": (162, 130, 78),
             "dark_oak_fence": (66, 43, 20), "dark_oak_slab": (66, 43, 20), "podzol": (91, 63, 24),
             "cobblestone": (127, 127, 127), "cauldron": (73, 72, 74), "barrel_top": (110, 80, 45), "chain": (60, 64, 72),
             "spruce_fence": (114, 84, 48), "dandelion": (220, 200, 40), "poppy": (190, 40, 30),
             "allium": (170, 110, 200), "azure_bluet": (200, 210, 200), "pink_tulip": (230, 170, 190),
             "oxeye_daisy": (220, 220, 200), "cornflower": (70, 100, 190), "fern": (80, 120, 50),
             "water": (40, 70, 110), "black_stained_glass": (28, 30, 38), "barrel": (110, 80, 45), "nether_bricks": (60, 32, 34), "daylight_detector": (60, 70, 95), "white_wool": (234, 236, 237), "light_gray_concrete_powder": (154, 154, 148), "azalea_leaves": (90, 115, 45), "flowering_azalea_leaves": (110, 115, 70), "red_concrete": (142, 33, 33), "red_carpet": (160, 39, 34), "light_blue_concrete": (36, 137, 199), "short_grass": (90, 140, 60), "scaffolding": (170, 135, 80), "polished_blackstone": (53, 49, 56), "blackstone": (42, 36, 41), "polished_basalt": (99, 98, 100), "sea_lantern": (172, 199, 190), "orange_concrete": (224, 97, 1), "glass": (170, 200, 210), "oak_leaves": (60, 110, 40),
             "birch_leaves": (90, 130, 60), "spruce_leaves": (40, 80, 40), "rail": (110, 100, 90),
             "iron_bars": (90, 90, 95), "lantern": (220, 170, 80), "oak_door": (140, 110, 60),
             "ladder": (130, 100, 60), "oak_log": (100, 80, 50), "birch_log": (210, 205, 195),
             "spruce_log": (60, 45, 30), "bedrock": (80, 80, 80), "air": (0, 0, 0), "light": (0, 0, 0)}
# review colours for feature blocks (megastar, rautatieasema, eduskuntatalo reports, 2026-12-17)
EXTRA_RGB.update({
    "acacia_stairs": (168, 90, 50), "azalea": (100, 125, 50), "birch_fence": (192, 175, 121), "birch_stairs": (192, 175, 121),
    "birch_trapdoor": (207, 194, 157), "black_carpet": (20, 21, 25), "blue_carpet": (53, 57, 157), "blue_wool": (53, 57, 157),
    "brown_carpet": (114, 71, 40), "brown_wool": (114, 71, 40), "cake": (230, 220, 210), "cyan_carpet": (21, 137, 145),
    "cyan_wool": (21, 137, 145), "dark_oak_stairs": (66, 43, 20), "dark_oak_trapdoor": (66, 43, 20), "dark_prismarine_stairs": (51, 91, 75),
    "flowering_azalea": (110, 125, 60), "gold_block": (246, 208, 61), "gray_carpet": (62, 68, 71), "gray_wool": (62, 68, 71),
    "green_carpet": (84, 109, 27), "green_stained_glass": (102, 127, 51), "hay_block": (166, 136, 38), "iron_door": (200, 200, 200),
    "light_blue_carpet": (58, 175, 217), "light_blue_wool": (58, 175, 217), "light_gray_carpet": (142, 142, 134), "light_gray_wool": (142, 142, 134),
    "lightning_rod": (200, 120, 90), "lime_concrete": (94, 169, 24), "lime_wool": (112, 185, 25), "lodestone": (147, 149, 152),
    "melon": (111, 144, 30), "oak_stairs": (162, 130, 78), "oak_trapdoor": (162, 130, 78), "orange_wool": (240, 118, 19),
    "oxidized_cut_copper": (79, 153, 126), "oxidized_cut_copper_slab": (79, 153, 126), "oxidized_cut_copper_stairs": (79, 153, 126), "pink_wool": (237, 141, 172),
    "polished_blackstone_button": (53, 48, 56), "polished_blackstone_slab": (53, 48, 56), "polished_blackstone_stairs": (53, 48, 56), "pumpkin": (198, 118, 24),
    "purple_carpet": (121, 42, 172), "purple_concrete": (100, 31, 156), "quartz_stairs": (236, 230, 223), "red_wool": (161, 39, 34),
    "smoker": (90, 86, 80), "spruce_trapdoor": (114, 84, 48), "white_carpet": (234, 236, 237), "white_stained_glass": (240, 240, 240),
    "yellow_carpet": (249, 198, 39), "yellow_wool": (249, 198, 39),
})
# review colours for the living-city interiors (living_pilot, 2026-12-18)
EXTRA_RGB.update({
    "beetroots": (95, 130, 50), "bell": (250, 210, 60), "brewing_stand": (120, 110, 90), "carrots": (80, 140, 45),
    "cartography_table": (104, 87, 67), "chest": (162, 114, 40), "composter": (112, 70, 31), "crafting_table": (150, 110, 70),
    "dropper": (120, 120, 120), "farmland": (82, 44, 15), "fletching_table": (197, 180, 133), "furnace": (95, 95, 95),
    "grindstone": (142, 142, 142), "lectern": (175, 138, 82), "light_blue_bed": (58, 175, 217), "lime_bed": (112, 185, 25),
    "loom": (142, 119, 91), "oak_slab": (162, 130, 78), "oak_wall_sign": (162, 130, 78), "oak_fence": (162, 130, 78),
    "potatoes": (90, 150, 50), "red_bed": (161, 39, 34), "smithing_table": (57, 58, 70), "stonecutter": (123, 118, 111),
    "water_cauldron": (45, 90, 190), "wheat": (205, 175, 80), "yellow_bed": (249, 198, 39), "blast_furnace": (80, 80, 85),
    "potted_fern": (80, 120, 50), "potted_azure_bluet": (150, 170, 130), "potted_oxeye_daisy": (170, 180, 140),
    "potted_blue_orchid": (50, 140, 170), "potted_cactus": (85, 127, 43),
})
SUFFIX_BASE = {"polished_deepslate_slab": "polished_deepslate", "polished_andesite_slab": "polished_andesite",
               "stone_brick_slab": "stone_bricks", "spruce_slab": "spruce_planks",
               "smooth_stone_slab": "smooth_stone", "andesite_slab": "andesite", "andesite_wall": "andesite",
               "spruce_stairs": "spruce_planks", "dark_oak_stairs": "dark_oak_planks", "stone_brick_stairs": "stone_bricks",
               "smooth_quartz_stairs": "smooth_quartz", "smooth_quartz_slab": "smooth_quartz"}


def block_rgb(state):
    name = state.split(":")[-1].split("[")[0]
    name = SUFFIX_BASE.get(name, name)
    return COLORS.get(name) or EXTRA_RGB.get(name, (255, 0, 255))
