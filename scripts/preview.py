"""Mosaic the orthophoto at 1 m/px (one pixel per block, data-box coordinates) and draw footprints."""
import json

from PIL import Image, ImageDraw

from config import RAW, WORK, E_MIN, N_MAX, SIZE_X, SIZE_Z

Image.MAX_IMAGE_PIXELS = None
WORK.mkdir(parents=True, exist_ok=True)
mosaic = Image.new("RGB", (SIZE_X, SIZE_Z))
for f in (RAW / "ortho").glob("*.jpg"):
    e, n = map(int, f.stem.split("_"))
    im = Image.open(f).convert("RGB").resize((400, 400), Image.LANCZOS)
    mosaic.paste(im, (e - E_MIN, N_MAX - (n + 400)))
mosaic.save(WORK / "ortho_1m.png")


def box(p):
    return p[0] - E_MIN, N_MAX - p[1]


img = mosaic.copy()
d = ImageDraw.Draw(img)
for name, col in (("Rakennukset_alue", (255, 0, 0)), ("Rakennukset_alue_rekisteritiedot", (0, 255, 255))):
    gj = json.load(open(RAW / f"{name}.json", encoding="utf-8"))
    for ft in gj["features"]:
        g = ft["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        for poly in polys:
            d.line([box(p[:2]) for p in poly[0]], fill=col, width=1)
    print(name, len(gj["features"]))
img.resize((SIZE_X // 2, SIZE_Z // 2)).save(WORK / "preview.png")
