"""Port of Helsinki: West Harbour (T2, LJ5-LJ8, Hernesaari LHB-LHD), South Harbour (Olympia, Makasiini quay,
Market Square end) and the Katajanokka terminal.

Every block is written through kit.Writer: a cell is written only by a tile grid that holds its whole 128 x 128
world square with 32 blocks to spare, and objects read only cells near themselves, so every tile that writes a
cell writes the same block. No ships (the LJ7 berth is kept free for the `megastar` feature).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import satama_kit as K          # noqa: E402
import satama_west as west              # noqa: E402
import satama_south as south             # noqa: E402
import satama_katajanokka as katajanokka       # noqa: E402

# boxes of other features' buildings that this feature never writes into (measured written boxes, 2026-12)
EXCLUDE = [
    (3205, -228, 3364, -128),        # skywheel
    (1074, 1016, 1182, 1114),        # bunkkeri
    (940, 1210, 1065, 1334),         # kuplahalli
    (1267, 781, 1313, 909),          # l3_makasiini
    (714, 1367, 884, 1615),          # ahdinranta
    (780, 1288, 900, 1372),          # hitas_ahdinlaituri
]
# future_jatkasaari's planned blocks north of T2 (convex hulls of its written columns, 2026-12): the OSM parking,
# fences, masts and the bus stop that lie there are left to it
FUTURE = [
    [(900.8, 1344.0), (847.4, 1365.1), (833.1, 1380.5), (775.0, 1562.8), (775.0, 1566.5), (783.4, 1573.8),
     (791.5, 1578.9), (839.6, 1604.9), (859.6, 1613.9), (865.8, 1616.0), (882.2, 1616.0), (899.8, 1605.6),
     (933.9, 1541.4), (959.0, 1485.2), (959.0, 1481.9), (937.9, 1377.5), (904.4, 1344.0)],
    [(760.8, 1590.0), (758.3, 1591.3), (737.0, 1632.8), (737.0, 1636.4), (738.4, 1637.8), (753.8, 1645.0),
     (757.4, 1645.0), (758.8, 1643.6), (778.0, 1602.2), (778.0, 1598.5), (764.2, 1590.0)],
    [(672.6, 1514.0), (654.2, 1533.4), (638.0, 1566.8), (638.0, 1590.0), (642.4, 1590.0), (693.0, 1536.4),
     (693.0, 1531.6), (684.7, 1522.3), (676.4, 1514.0)],
]


def build(ctx):
    wr = K.Writer(ctx, exclude=EXCLUDE, exclude_polys=[west.VICTORIA, west.MEGASTAR] + FUTURE,
                  core_only=not os.environ.get("SATAMA_FULLGRID"))       # dev_preview: the whole grid
    notes = []
    info = {}
    info["west"] = west.build(wr, notes)
    info["south"] = south.build(wr, notes)
    info["katajanokka"] = katajanokka.build(wr, notes)
    rep = dict(name="satama", writes=wr.writes, counts=dict(sorted(wr.counts.items())), notes=notes,
               signs=wr.signs)
    rep.update(info)
    if os.environ.get("SATAMA_REPORT"):                       # dev: dev_preview.py sets it
        with open(os.environ["SATAMA_REPORT"], "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=1, default=str)
    return rep
