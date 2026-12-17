"""Dev tool (not part of the build): build one tile with satama and render crops of world boxes.

    .venv/Scripts/python features/satama/dev_preview.py TX TZ name:x0,z0,x1,z1 [...] [--base]

TX TZ: tile core origin in world blocks (e.g. 0 1536). --base: without satama. Images go to features/satama/sources/
(gitignored): <name>_top.png (top view, 3 px/block) and <name>_<side>.png elevations.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
import numpy as np                     # noqa: E402
from PIL import Image                  # noqa: E402

import build as B                      # noqa: E402
import config as C                     # noqa: E402
import features as FT                  # noqa: E402
from blocks import block_rgb           # noqa: E402

OUT = HERE / "sources"


class Grab:
    def __call__(self, f, before, ctx):
        if f is None:
            self.G, self.ctx = ctx["G"], ctx


def top(G, cols, x0, z0, x1, z1, s=3, ymax=255):
    sub = G[x0:x1, z0:z1, :ymax]
    nz = sub != 0
    ty = sub.shape[2] - 1 - np.argmax(nz[:, :, ::-1], axis=2)
    ids = np.take_along_axis(sub, ty[..., None], axis=2)[..., 0]
    shade = (0.7 + 0.3 * (ty - 60) / 40).clip(0.6, 1.4)[..., None]
    img = (cols[ids] * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    return Image.fromarray(img).resize((img.shape[1] * s, img.shape[0] * s), Image.NEAREST)


def side(G, cols, x0, z0, x1, z1, axis, rev, y0=55, y1=120, s=3):
    sub = G[x0:x1, z0:z1, y0:y1]
    if axis == 0:
        sub = sub.transpose(1, 0, 2)
    if rev:
        sub = sub[:, ::-1]
    hit = sub != 0
    first = np.argmax(hit, axis=1)
    idv = np.take_along_axis(sub, first[:, None, :], axis=1)[:, 0, :]
    dep = (1.0 - 0.6 * first / max(sub.shape[1], 1))[..., None]
    img = np.where(hit.any(axis=1)[..., None], cols[idv] * dep, (200, 225, 255)).clip(0, 255).astype(np.uint8)
    img = img.transpose(1, 0, 2)[::-1]
    return Image.fromarray(img).resize((img.shape[1] * s, img.shape[0] * s), Image.NEAREST)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tx, tz = int(args[0]), int(args[1])
    boxes = []
    for a in args[2:]:
        n, b = a.split(":")
        boxes.append((n, [int(v) for v in b.split(",")]))
    core = next(c for c in C.tiles() if c[0] == tx and c[1] == tz)
    feats = FT.discover()
    if "--base" not in sys.argv:
        feats = sorted(feats + FT.discover(only=["satama"]), key=lambda f: (FT.PHASES.index(f.phase), f.order, f.id))
    import os
    os.environ["SATAMA_REPORT"] = str(OUT / "last_report.json")
    os.environ["SATAMA_FULLGRID"] = "1"
    B.load_global()
    B.osm_all()
    g = Grab()
    B.build_tile(core, False, feats, True, tracker=g)
    G = g.G
    cols = np.array([block_rgb(s) for s in B.P.states], np.uint8)
    OUT.mkdir(exist_ok=True)
    np.save(OUT / "last_grid.npy", G)
    import json
    json.dump({"states": B.P.states, "gx0": C.GX0, "gz0": C.GZ0}, open(OUT / "last_grid.json", "w"))
    for n, (x0, z0, x1, z1) in boxes:
        lx0, lz0, lx1, lz1 = x0 - C.GX0, z0 - C.GZ0, x1 - C.GX0, z1 - C.GZ0
        s = 3 if max(x1 - x0, z1 - z0) < 400 else 2
        top(G, cols, lx0, lz0, lx1, lz1, s).save(OUT / f"{n}_top.png")
        side(G, cols, lx0, lz0, lx1, lz1, 1, True, s=2).save(OUT / f"{n}_south.png")
        side(G, cols, lx0, lz0, lx1, lz1, 0, False, s=2).save(OUT / f"{n}_west.png")
    print("done", [n for n, _ in boxes])


if __name__ == "__main__":
    main()
