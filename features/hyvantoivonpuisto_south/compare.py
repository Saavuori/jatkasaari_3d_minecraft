"""plan_vs_model.png: the park plan (georeferenced), the model from above and the 2026 orthophoto, side by side.

    .venv/Scripts/python features/hyvantoivonpuisto_south/compare.py

Runs check.py's check for this feature (builds the tiles, nothing is written to out/region) with render_review
wrapped so that the final grid's top view is kept, then composes the picture. Needs data/work/hyvantoivonpuisto_south/
plan_world.png (written by trace_plan.py: the plan rendered over the traced box at 3 px per m).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check  # noqa: E402
import config as C  # noqa: E402
from blocks import block_rgb  # noqa: E402

FID = "hyvantoivonpuisto_south"
BOX = (600, 1015, 850, 1440)              # world box shown
_top = {}
SPOTS = {"stage": (773, 1410), "seating triangle": (796, 1049), "play structure": (644, 1150),
         "dining table": (686, 1162), "lamp (north half)": (753, 1058), "seat stone": (780, 1405)}


def _grab(fid, area, G, ctx, path):
    x0, z0, x1, z1 = BOX
    sub = G[x0 - C.GX0:x1 - C.GX0, z0 - C.GZ0:z1 - C.GZ0]
    cols = np.array([block_rgb(s) for s in ctx["P"].states], np.uint8)
    nonair = sub != 0
    top_y = sub.shape[2] - 1 - np.argmax(nonair[:, :, ::-1], axis=2)
    ids = np.take_along_axis(sub, top_y[..., None], axis=2)[..., 0]
    shade = (0.75 + 0.25 * (top_y - 60) / 80).clip(0.6, 1.3)[..., None]
    _top["model"] = (cols[ids] * shade).clip(0, 255).astype(np.uint8).transpose(1, 0, 2)
    spots = dict(SPOTS)
    plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    g = np.array([list(r) for r in plan["grid"]])
    px0, pz0 = plan["box"][:2]
    from scipy import ndimage
    for c, name in (("B", "blue cycle route"), ("K", "stone-dust path"), ("C", "brown path"), ("A", "art glass"),
                    ("E", "wetland pool"), ("W", "black wall"), ("T", "brown safety surface"), ("D", "play sand"),
                    ("V", "heath"), ("N", "natural-stone paving")):
        m = ndimage.binary_erosion(g == c, iterations=1 if c in "AEW" else 2)
        m[:, : 1015 - pz0] = False
        xs, zs = np.nonzero(m)
        if len(xs):
            i = np.argmin((xs - xs.mean()) ** 2 + (zs - zs.mean()) ** 2)
            spots[name] = (int(xs[i] + px0), int(zs[i] + pz0))
    for name, (sx, sz) in spots.items():                    # spot checks for the live server
        col = G[sx - C.GX0, sz - C.GZ0]
        y = int(ctx["ytop"][sx - C.GX0, sz - C.GZ0])
        st = ctx["P"].states
        print(f"  spot {name:24s} X {sx} Z {sz}: y {y} {st[col[y]]} | y {y + 1} {st[col[y + 1]]}")
    _top["ortho"] = ctx["ortho"][x0 - C.GX0:x1 - C.GX0, z0 - C.GZ0:z1 - C.GZ0].transpose(1, 0, 2).copy()
    return _orig(fid, area, G, ctx, path)


_orig = check.render_review
check.render_review = _grab


def main():
    check.check([FID])
    plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    px0, pz0, px1, pz1 = plan["box"]
    pw = Image.open(ROOT / "data" / "work" / FID / "plan_world.png")      # 3 px per m over plan["box"]
    s = pw.size[0] / (px1 - px0)
    x0, z0, x1, z1 = BOX
    plan_img = pw.crop((int((x0 - px0) * s), int((z0 - pz0) * s), int((x1 - px0) * s), int((z1 - pz0) * s)))
    S = 3
    size = ((x1 - x0) * S, (z1 - z0) * S)
    panels = [("plan VIO 5806/1 (georeferenced)", plan_img.resize(size)),
              ("model, top view", Image.fromarray(_top["model"]).resize(size, Image.NEAREST)),
              ("orthophoto 2026 + plan outlines", Image.fromarray(_top["ortho"]).resize(size))]
    # plan class edges over the orthophoto: where the class grid changes
    g = np.array([list(r) for r in plan["grid"]])[x0 - px0:x1 - px0, z0 - pz0:z1 - pz0].T
    edge = np.zeros(g.shape, bool)
    edge[1:, :] |= g[1:, :] != g[:-1, :]
    edge[:, 1:] |= g[:, 1:] != g[:, :-1]
    ov = np.array(panels[2][1])
    e = np.kron(edge, np.ones((S, S), bool))
    ov[e] = (255, 40, 40)
    panels[2] = (panels[2][0], Image.fromarray(ov))
    out = Image.new("RGB", (size[0] * 3 + 40, size[1] + 30), "white")
    d = ImageDraw.Draw(out)
    for i, (t, im) in enumerate(panels):
        out.paste(im, (i * (size[0] + 20), 30))
        d.text((i * (size[0] + 20) + 4, 8), f"{t}   x {x0}..{x1}, z {z0}..{z1} (north up, 10 m grid)", fill=(0, 0, 0))
        for gx in range(x0 - x0 % 50 + 50, x1, 50):
            X = i * (size[0] + 20) + (gx - x0) * S
            d.line((X, 30, X, 30 + size[1]), fill=(0, 0, 255))
            d.text((X + 2, 32), str(gx), fill=(0, 0, 255))
        for gz in range(z0 - z0 % 50 + 50, z1, 50):
            Z = 30 + (gz - z0) * S
            d.line((i * (size[0] + 20), Z, i * (size[0] + 20) + size[0], Z), fill=(0, 0, 255))
            d.text((i * (size[0] + 20) + 2, Z + 2), str(gz), fill=(0, 0, 255))
    out.quantize(colors=128, method=Image.Quantize.MEDIANCUT).save(HERE / "plan_vs_model.png", optimize=True)
    print("wrote", HERE / "plan_vs_model.png")


if __name__ == "__main__":
    main()
