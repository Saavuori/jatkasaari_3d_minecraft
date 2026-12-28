"""Paths, coordinates and open-data access shared by the pipeline scripts.

Coordinates
    lon/lat      WGS84, what every GeoJSON in this project uses (edit them in QGIS or geojson.io)
    GK25         EPSG:3879, the city's own grid (metres), used for anything that needs lengths or areas
    ENU          metres east/north/up of a given lon/lat, what the 3D models are written in
    height       metres N2000. The city publishes its mesh and terrain with N2000 heights in the ellipsoidal
                 height field, so N2000 is used directly as Cesium's height: sea level is 0.
"""
import json
import math
import time
from pathlib import Path

import numpy as np
import shapely
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent
AREAS = ROOT / "areas"
DATA = ROOT / "data"
CACHE = ROOT / ".cache"
OUT = ROOT / "public" / "world"
WORLD = json.loads((ROOT / "config" / "world.json").read_text(encoding="utf-8"))
UP = WORLD["upstream"]
UA = {"User-Agent": "helsinki3d-pipeline/0.1"}

_TO_GK = Transformer.from_crs(4326, 3879, always_xy=True)
_TO_LL = Transformer.from_crs(3879, 4326, always_xy=True)


def to_gk(geom):
    """lon/lat geometry -> EPSG:3879."""
    return shapely.transform(geom, lambda c: np.column_stack(_TO_GK.transform(c[:, 0], c[:, 1])))


def to_ll(geom):
    """EPSG:3879 geometry -> lon/lat."""
    return shapely.transform(geom, lambda c: np.column_stack(_TO_LL.transform(c[:, 0], c[:, 1])))


_A, _F = 6378137.0, 1 / 298.257223563
_E2 = _F * (2 - _F)


def _ecef(lon, lat, h):
    lon, lat = np.radians(lon), np.radians(lat)
    n = _A / np.sqrt(1 - _E2 * np.sin(lat) ** 2)
    return np.stack([(n + h) * np.cos(lat) * np.cos(lon), (n + h) * np.cos(lat) * np.sin(lon),
                     (n * (1 - _E2) + h) * np.sin(lat)], axis=-1)


class Enu:
    """East-north-up metres around an origin: the same frame as Cesium's Transforms.eastNorthUpToFixedFrame."""

    def __init__(self, lon, lat, h=0.0):
        self.lon, self.lat, self.h = lon, lat, h
        self.o = _ecef(np.float64(lon), np.float64(lat), np.float64(h))
        lo, la = math.radians(lon), math.radians(lat)
        self.r = np.array([[-math.sin(lo), math.cos(lo), 0],
                           [-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)],
                           [math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)]])

    def from_ll(self, lon, lat, h=0.0):
        lon, lat = np.asarray(lon, np.float64), np.asarray(lat, np.float64)
        return (_ecef(lon, lat, np.broadcast_to(np.float64(h), lon.shape)) - self.o) @ self.r.T

    def from_gk(self, e, n, h=0.0):
        return self.from_ll(*_TO_LL.transform(e, n), h)


def gk_to_ll(e, n):
    return _TO_LL.transform(e, n)


def ll_to_gk(lon, lat):
    return _TO_GK.transform(lon, lat)


# ------------------------------------------------------------------ open data
def get(url, params=None, tries=4, timeout=180, **kw):
    import requests
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            if i == tries - 1:
                raise
            print(f"  retry {i + 1}: {str(e)[:120]}", flush=True)
            time.sleep(4 * 2 ** i)


def wfs(layer, cql=None, page=20000, crs=3879):
    """All features of a City of Helsinki WFS layer, page by page. Geometry in EPSG:`crs`."""
    out, start = [], 0
    while True:
        p = dict(service="WFS", version="2.0.0", request="GetFeature", typeName=f"avoindata:{layer}",
                 outputFormat="application/json", srsName=f"EPSG:{crs}", count=page, startIndex=start)
        if cql:
            p["cql_filter"] = cql
        d = get(UP["wfs"], p).json()
        out += d["features"]
        start += page
        if len(d["features"]) < page:
            return out


# ------------------------------------------------------------------ elevation model
class Dem:
    """The 2021 elevation model of the whole city at 5 m, cached in .cache/ (four downloads of ~16 MB)."""
    E0, N0, E1, N1, STEP = 25490000, 6666000, 25514000, 6688000, 5

    def __init__(self):
        f = CACHE / "dem5.npy"
        if not f.exists():
            self._fetch(f)
        self.a = np.load(f, mmap_mode="r")

    def _fetch(self, f):
        import io
        from concurrent.futures import ThreadPoolExecutor
        from PIL import Image
        CACHE.mkdir(exist_ok=True)
        s, t = self.STEP, 6000
        a = np.full(((self.N1 - self.N0) // s, (self.E1 - self.E0) // s), np.nan, np.float32)

        def part(job):
            e, n = job
            e1, n1 = min(e + t, self.E1), min(n + t, self.N1)
            r = get(UP["wcs"], [("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
                                ("coverageId", UP["demCoverage"]), ("format", "image/tiff"),
                                ("subset", f"E({e},{e1})"), ("subset", f"N({n},{n1})"),
                                ("scaleFactor", str(1 / s))], timeout=300)
            if r.content[:2] not in (b"II", b"MM"):
                return job, None                   # outside the model
            return job, np.array(Image.open(io.BytesIO(r.content)))
        jobs = [(e, n) for e in range(self.E0, self.E1, t) for n in range(self.N0, self.N1, t)]
        with ThreadPoolExecutor(4) as ex:
            for (e, n), g in ex.map(part, jobs):
                if g is None:
                    continue
                h, w = min(t, self.N1 - n) // s, min(t, self.E1 - e) // s
                if g.shape != (h, w):              # clipped at the edge of the model: not usable by position
                    print(f"  dem {e},{n}: got {g.shape}, want {(h, w)}; skipped")
                    continue
                r1 = (self.N1 - n) // s
                a[r1 - h:r1, (e - self.E0) // s:(e - self.E0) // s + w] = np.where(g > -50, g, np.nan)
                print(f"  dem {e},{n}", flush=True)
        np.save(f, a)

    def at(self, e, n):
        """Height at EPSG:3879 points (nearest cell, NaN outside)."""
        c = np.floor((np.asarray(e) - self.E0) / self.STEP).astype(int)
        r = np.floor((self.N1 - np.asarray(n)) / self.STEP).astype(int)
        ok = (c >= 0) & (r >= 0) & (c < self.a.shape[1]) & (r < self.a.shape[0])
        out = np.full(np.shape(ok), np.nan)
        out[ok] = self.a[r[ok], c[ok]]
        return out

    def ground(self, poly):
        """Ground level for a building: a low percentile round its outline, so slopes do not bury the door."""
        ring = poly.buffer(2).exterior
        p = np.array([ring.interpolate(d).coords[0] for d in np.arange(0, ring.length, 4.0)])
        h = self.at(p[:, 0], p[:, 1])
        h = h[~np.isnan(h)]
        return float(np.percentile(h, 30)) if len(h) else 2.5


def write_geojson(path, features, **meta):
    """Stable, diff-friendly GeoJSON: one feature per line, 7 decimals."""
    def rnd(o):
        return [rnd(v) for v in o] if isinstance(o, (list, tuple)) else round(o, 7)
    lines = []
    for f in features:
        g = dict(type=f["geometry"]["type"], coordinates=rnd(f["geometry"]["coordinates"]))
        lines.append(json.dumps(dict(type="Feature", properties=f["properties"], geometry=g), ensure_ascii=False))
    head = json.dumps(dict(type="FeatureCollection", **meta), ensure_ascii=False)[:-1]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head + ', "features": [\n' + ",\n".join(lines) + "\n]}\n", encoding="utf-8")


def feature(geom_gk, **props):
    g = to_ll(shapely.normalize(geom_gk))
    return dict(properties={k: v for k, v in props.items() if v is not None}, geometry=shapely.geometry.mapping(g))
