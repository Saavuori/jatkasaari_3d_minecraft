"""data/groundmap.webp: street light and ground height of the whole city, one pixel per 6 m.

    python pipeline/refresh_ground.py

Red    light on the ground from the city's 71,000 registered street and park lamps
Green  ground height, (h - demMin) / demStep, so the night shader knows how high above the street a wall is
Blue   sea: 0 on land, rising to 255 at 60 m from the shore. The viewer turns the photographed sea into moving water
The picture is in ENU metres round config/world.json `origin`; its box is `groundmap`. Also writes data/water.geojson,
the outline of the sea surface.
"""
import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import box, shape

import common as c

G = c.WORLD["groundmap"]
MPP = G["metresPerPixel"]


def lamps(enu, w, h):
    from scipy.ndimage import gaussian_filter
    f = c.wfs("YLRE_Katuosat_piste", "alatyyppi='Valaisimet'", crs=4326) \
        + c.wfs("YLRE_Viherosat_piste", "alatyyppi='Valaisimet'", crs=4326)
    p = np.array([x["geometry"]["coordinates"][:2] if x["geometry"]["type"] == "Point"
                  else x["geometry"]["coordinates"][0][:2] for x in f if x["geometry"]])
    q = enu.from_ll(p[:, 0], p[:, 1])
    a = np.zeros((h, w), np.float32)
    ix, iy = ((q[:, 0] - G["west"]) / MPP).astype(int), ((G["north"] - q[:, 1]) / MPP).astype(int)
    ok = (ix >= 0) & (iy >= 0) & (ix < w) & (iy < h)
    np.add.at(a, (iy[ok], ix[ok]), 1.0)
    # a bright pool under the lamp and a wide, weak one
    a = gaussian_filter(a, 9 / MPP) * 5.0 + gaussian_filter(a, 24 / MPP) * 9.0
    print(f"lamps: {ok.sum():,} of {len(p):,}")
    return np.clip(a, 0, 1) ** 0.8


def heights(enu, w, h):
    dem = c.Dem()
    x, y = np.meshgrid(G["west"] + (np.arange(w) + 0.5) * MPP, G["north"] - (np.arange(h) + 0.5) * MPP)
    # ENU -> lon/lat -> grid is smooth: do it on a coarse mesh and interpolate
    from scipy.ndimage import map_coordinates
    lon = np.linspace(24.80, 25.29, 60)
    lat = np.linspace(60.10, 60.32, 60)
    lo, la = np.meshgrid(lon, lat)
    q = enu.from_ll(lo, la)
    e, n = c.ll_to_gk(lo, la)
    A = np.column_stack([np.ones(3600), q[..., 0].ravel(), q[..., 1].ravel(), q[..., 0].ravel() * q[..., 1].ravel(),
                         q[..., 0].ravel() ** 2, q[..., 1].ravel() ** 2])
    fe, *_ = np.linalg.lstsq(A, e.ravel(), rcond=None)
    fn, *_ = np.linalg.lstsq(A, n.ravel(), rcond=None)
    assert np.abs(A @ fe - e.ravel()).max() < 1 and np.abs(A @ fn - n.ravel()).max() < 1
    B = [np.ones_like(x), x, y, x * y, x * x, y * y]
    z = dem.at(sum(k * b for k, b in zip(fe, B)), sum(k * b for k, b in zip(fn, B)))
    return np.nan_to_num(z, nan=0.0)


def sea_mask(enu, w, h):
    from scipy.ndimage import distance_transform_edt
    im = Image.new("L", (w, h))
    d = ImageDraw.Draw(im)
    def ring(r, fill):
        lon, lat = np.array(c.to_ll(r).coords).T
        q = enu.from_ll(lon, lat)
        d.polygon([((x - G["west"]) / MPP, (G["north"] - y) / MPP) for x, y in q[:, :2]], fill=fill)
    for p in shapely.get_parts(shapely.make_valid(shape(c.wfs("Maavesi_merialue")[0]["geometry"]))):
        if p.geom_type == "Polygon" and p.area > 400:
            ring(p.exterior, 1)
            for i in p.interiors:
                ring(i, 0)
    return np.clip(distance_transform_edt(np.asarray(im)) * MPP / 60, 0, 1)


def water():
    """The sea as a few big polygons. The viewer lays a flat surface on them: shores and islands stick up through it by
    themselves, so the outline is generous and has no holes. East, west and south of the city it goes on to the horizon."""
    sea = shapely.make_valid(shape(c.wfs("Maavesi_merialue")[0]["geometry"])).buffer(25).simplify(12)
    parts = [shapely.Polygon(p.exterior) for p in shapely.get_parts(sea) if p.area > 1e5]
    far = [box(23.6, 59.2, 26.4, 59.925), box(24.3, 59.92, 24.784, 60.09), box(25.24, 59.92, 26.1, 60.18)]
    g = shapely.union_all([*parts, *(c.to_gk(shapely.segmentize(b, 0.05)) for b in far)])
    parts = [shapely.Polygon(p.exterior) for p in shapely.get_parts(g) if p.geom_type == "Polygon"]
    c.write_geojson(c.DATA / "water.geojson", [c.feature(p) for p in parts],
                    source="City of Helsinki WFS Maavesi_merialue (CC BY 4.0), simplified; open sea added by hand")
    print("water:", len(parts), "polygons,", sum(shapely.get_num_coordinates(p) for p in parts), "points")


if __name__ == "__main__":
    enu = c.Enu(**{k: c.WORLD["origin"][k] for k in ("lon", "lat")})
    w, h = (G["east"] - G["west"]) // MPP, (G["north"] - G["south"]) // MPP
    r = lamps(enu, w, h)
    g = np.clip((heights(enu, w, h) - G["demMin"]) / G["demStep"], 0, 255)
    img = np.dstack([(r * 255), g, sea_mask(enu, w, h) * 255]).round().astype(np.uint8)
    c.DATA.mkdir(exist_ok=True)
    Image.fromarray(img).save(c.DATA / "groundmap.webp", lossless=True, method=6)
    print("groundmap:", img.shape, (c.DATA / "groundmap.webp").stat().st_size // 1024, "kB")
    water()
