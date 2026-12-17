"""Dev tool (not part of the build): trace Tallink's public Megastar deck plans into a 1 m class grid.

    .venv/Scripts/python -I features/megastar/trace_plans.py

Reads data/raw/megastar/deckNN.png (Tallink's deck-plan images, not in git) and writes
features/megastar/deck_plans.json: for each deck, 32 rows (t = -16 .. 15, metres to starboard; row 0 =
port side) of 214 characters (s = 0 .. 213, metres forward of the stern transom). Classes:

    ' ' outside the deck     'g' public space (green on the plan)     'w' walkway / lobby (white)
    'd' closed: crew, galley, technical (dark)     'v' vehicle deck (grey)

Scale and offsets (measured, see research.md): all plans share 9.2 px/m (beam 285 px = 31 m) but each
image starts at a different x. The offsets line up the three stairwells A, B and C, which are vertical.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[1] / "data" / "raw" / "megastar"
PX_M = 9.2
X0 = 34            # stern of deck 3 in its image
Y_C = 179.5        # centreline row
OFFSET = {"3": 0, "5": 38.5, "6": 78.5, "7": 142, "8": 171, "9": 171, "10": 276}
COLORS = {"g": (4, 168, 97), "w": (255, 255, 255), "d": (0, 65, 81), "v": (120, 154, 160)}
NS, NT = 214, 32


def classify(a):
    """per-pixel class index: 0 outside, 1.. COLORS order"""
    rgb = a[..., :3].astype(float)
    keys = list(COLORS)
    d = np.stack([np.linalg.norm(rgb - np.array(COLORS[k]), axis=-1) for k in keys], -1)
    cls = d.argmin(-1) + 1
    cls[a[..., 3] < 128] = 0
    return cls, [" "] + keys


def trace(deck):
    a = np.asarray(Image.open(RAW / f"deck{int(deck):02d}.png").convert("RGBA"))
    cls, names = classify(a)
    rows = []
    for t in range(-16, 16):
        y0, y1 = Y_C + t * PX_M, Y_C + (t + 1) * PX_M
        row = []
        for s in range(NS):
            x0 = X0 - OFFSET[deck] + s * PX_M
            xa, xb = int(round(x0)), int(round(x0 + PX_M))
            ya, yb = int(round(y0)), int(round(y1))
            if xb <= 0 or xa >= a.shape[1] or yb <= 0 or ya >= a.shape[0]:
                row.append(" ")
                continue
            blk = cls[max(ya, 0):yb, max(xa, 0):xb].ravel()
            row.append(names[np.bincount(blk, minlength=len(names)).argmax()])
        rows.append("".join(row))
    return rows


def half_widths(deck):
    """outline half-breadth (m, 0.1 m) at s = 0.5, 1.5, ... from the opaque pixel rows (0 = no deck)"""
    a = np.asarray(Image.open(RAW / f"deck{int(deck):02d}.png").convert("RGBA"))
    op = a[..., 3] >= 128
    out = []
    for s in range(NS):
        x = int(round(X0 - OFFSET[deck] + (s + 0.5) * PX_M))
        ys = np.nonzero(op[:, x])[0] if 0 <= x < a.shape[1] else []
        out.append(round(float((ys.max() - ys.min() + 1) / 2 / PX_M), 1) if len(ys) else 0.0)
    return out


def main():
    out = {"px_per_m": PX_M, "offset_px": OFFSET, "s0": 0, "t0": -16,
           "classes": {" ": "outside", "g": "public", "w": "walkway", "d": "closed", "v": "vehicle"},
           "decks": {d: trace(d) for d in OFFSET},
           "half_width": {d: half_widths(d) for d in OFFSET}}
    (HERE / "deck_plans.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for d, rows in out["decks"].items():
        print("deck", d)
        for r in rows[::2]:
            print("  |" + r[::2] + "|")


if __name__ == "__main__":
    main()
