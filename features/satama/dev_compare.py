"""Dev tool: side-by-side top view (orthophoto 2024 | model) of world boxes from the last dev_preview grid.

    .venv/Scripts/python features/satama/dev_compare.py name:x0,z0,x1,z1 [...] [--side]

Writes features/satama/compare_<name>.png (and with --side compare_<name>_side.png: model elevation from the sea side).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import numpy as np                      # noqa: E402
from PIL import Image, ImageDraw        # noqa: E402

from blocks import block_rgb            # noqa: E402
import dev_preview as DP                # noqa: E402

Image.MAX_IMAGE_PIXELS = None


def main():
    G = np.load(HERE / "sources" / "last_grid.npy")
    J = json.load(open(HERE / "sources" / "last_grid.json"))
    cols = np.array([block_rgb(s) for s in J["states"]], np.uint8)
    gx, gz = J["gx0"], J["gz0"]
    ortho = Image.open(ROOT / "data" / "work" / "ortho_1m.png").convert("RGB")
    for a in sys.argv[1:]:
        if a.startswith("--"):
            continue
        n, b = a.split(":")
        x0, z0, x1, z1 = (int(v) for v in b.split(","))
        s = 2 if max(x1 - x0, z1 - z0) < 500 else 1
        o = ortho.crop((x0, z0 + 1500, x1, z1 + 1500)).resize(((x1 - x0) * s, (z1 - z0) * s), Image.NEAREST)
        m = DP.top(G, cols, x0 - gx, z0 - gz, x1 - gx, z1 - gz, s)
        out = Image.new("RGB", (o.width * 2 + 6, o.height + 18), (255, 255, 255))
        out.paste(o, (0, 18))
        out.paste(m, (o.width + 6, 18))
        d = ImageDraw.Draw(out)
        d.text((4, 3), f"orthophoto 2024 (City of Helsinki, CC BY 4.0)  x {x0}-{x1} z {z0}-{z1}", fill=(0, 0, 0))
        d.text((o.width + 10, 3), "model (satama)", fill=(0, 0, 0))
        out.save(HERE / f"compare_{n}.png")
        if "--side" in sys.argv:
            DP.side(G, cols, x0 - gx, z0 - gz, x1 - gx, z1 - gz, 0, True, y0=55, y1=110, s=2).save(
                HERE / f"compare_{n}_side.png")
        print("saved", n)


if __name__ == "__main__":
    main()
