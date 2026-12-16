"""Download all inputs for the data box in config.py.

    python scripts/fetch_data.py                 # everything that is missing
    python scripts/fetch_data.py osm ortho       # only these (osm, ortho, wfs, dem, mesh)
    python scripts/fetch_data.py --force osm     # re-download

Sources (City of Helsinki CC BY 4.0, OSM ODbL):
  wfs   kartta.hel.fi WFS: building register footprints, sea and other water areas
  dem   kartta.hel.fi WCS Korkeusmalli_2021_1m (GeoTIFF, 1 m)
  ortho kartta.hel.fi WMS Ortoilmakuva_2026_5cm resampled to 0.25 m, 400 m tiles
  osm   z.overpass-api.de with a filtered query (the full nwr query times out)
  mesh  3d.hel.ninja 2017 reality mesh OBJ zips, 2 km tiles (~0.7-1.5 GB each)
"""
import json
import sys
import time

import requests
from pyproj import Transformer

from config import RAW, E_MIN, E_MAX, N_MIN, N_MAX

UA = {"User-Agent": "helsinki-mc-builder/0.2"}
FORCE = "--force" in sys.argv
KARTTA = "https://kartta.hel.fi/ws/geoserver/avoindata"


def get(url, params=None, timeout=300, tries=4, **kw):
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout, **kw)
            if r.ok:
                return r
            print("  HTTP", r.status_code, r.text[:200])
        except requests.RequestException as ex:
            print("  error", ex)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"failed: {url}")


# ---------------------------------------------------------------- WFS
WFS_LAYERS = {
    "Rakennukset_alue_rekisteritiedot": "avoindata:Rakennukset_alue_rekisteritiedot",
    "Rakennukset_alue": "avoindata:Rakennukset_alue",
    "merialue": "avoindata:Maavesi_merialue",
    "muut_vesialueet": "avoindata:Maavesi_muut_vesialueet",
}


def wfs():
    for name, layer in WFS_LAYERS.items():
        f = RAW / f"{name}.json"
        if f.exists() and not FORCE:
            continue
        pad = 200 if name in ("merialue", "muut_vesialueet") else 0
        params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer,
                  "outputFormat": "application/json", "srsName": "EPSG:3879",
                  "bbox": f"{E_MIN - pad},{N_MIN - pad},{E_MAX + pad},{N_MAX + pad},EPSG:3879"}
        r = get(f"{KARTTA}/wfs", params)
        f.write_bytes(r.content)
        print("wfs", name, len(r.json()["features"]), "features")


# ---------------------------------------------------------------- DEM
def dem():
    f = RAW / "dem_2021_1m.tif"
    if f.exists() and not FORCE:
        return
    params = [("service", "WCS"), ("version", "2.0.1"), ("request", "GetCoverage"),
              ("coverageId", "avoindata__Korkeusmalli_2021_1m"), ("format", "image/tiff"),
              ("subset", f"E({E_MIN},{E_MAX})"), ("subset", f"N({N_MIN},{N_MAX})")]
    r = get(f"{KARTTA}/wcs", params, timeout=600)
    if not r.content.startswith((b"II*", b"MM\0*")):
        raise RuntimeError(r.text[:500])
    f.write_bytes(r.content)
    import rasterio
    d = rasterio.open(f)
    print("dem", d.shape, d.bounds)
    if (d.bounds.left, d.bounds.top, d.width, d.height) != (E_MIN, N_MAX, E_MAX - E_MIN, N_MAX - N_MIN):
        print("  WARNING: DEM grid differs from the box; build.py resamples by bounds")


# ---------------------------------------------------------------- orthophoto
def ortho(layer="avoindata:Ortoilmakuva_2026_5cm", res=0.25, tile_m=400):
    out = RAW / "ortho"
    out.mkdir(exist_ok=True)
    px = int(tile_m / res)
    for e in range(E_MIN, E_MAX, tile_m):
        for n in range(N_MIN, N_MAX, tile_m):
            f = out / f"{e}_{n}.jpg"
            if f.exists() and not FORCE:
                continue
            params = {
                "service": "WMS", "version": "1.1.1", "request": "GetMap", "layers": layer,
                "styles": "", "srs": "EPSG:3879", "bbox": f"{e},{n},{e + tile_m},{n + tile_m}",
                "width": px, "height": px, "format": "image/jpeg",
            }
            for attempt in range(4):
                r = requests.get(f"{KARTTA}/wms", params=params, headers=UA, timeout=120)
                if r.ok and r.headers.get("content-type", "").startswith("image"):
                    f.write_bytes(r.content)
                    break
                time.sleep(3)
            else:
                print("failed", f.name, r.status_code, r.text[:200])
    print("ortho tiles:", len(list(out.glob("*.jpg"))))


# ---------------------------------------------------------------- OSM
# z.overpass-api.de first; maps.mail.ru when the overpass-api.de servers are "at capacity" (502)
OVERPASS = ["https://z.overpass-api.de/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
            "https://overpass-api.de/api/interpreter"]
OSM_FILTERS = [
    'way["highway"]', 'way["railway"]', 'way["natural"]', 'rel["natural"]',
    'node["natural"="tree"]', 'node["highway"~"street_lamp|bus_stop"]', 'node["entrance"]',
    'way["landuse"]', 'rel["landuse"]', 'way["leisure"]', 'rel["leisure"]',
    'way["amenity"~"parking|fountain"]', 'node["amenity"~"bench|fountain"]', 'way["area:highway"]',
    'way["man_made"]', 'node["man_made"]', 'rel["man_made"="bridge"]',
    'way["waterway"]', 'way["barrier"~"fence|wall|retaining_wall"]',
]


def osm():
    f = RAW / "osm.json"
    if f.exists() and not FORCE:
        return
    t = Transformer.from_crs(3879, 4326, always_xy=True)
    lons, lats = zip(*[t.transform(e, n) for e in (E_MIN, E_MAX) for n in (N_MIN, N_MAX)])
    s, w, n, e = min(lats), min(lons), max(lats), max(lons)
    # one union query per 3 x 3 piece of the box (the servers answer 502 "at capacity" or time out
    # on the whole box), merged by type/id. Each answer is cached in data/raw/osm_parts/, so
    # a re-run continues where it stopped. Exponential backoff on errors.
    import hashlib
    parts = RAW / "osm_parts"
    parts.mkdir(exist_ok=True)
    k = 3
    elements = {}
    boxes = [(s + (n - s) * i / k, w + (e - w) * j / k, s + (n - s) * (i + 1) / k, w + (e - w) * (j + 1) / k)
             for i in range(k) for j in range(k)]
    for bi, b in enumerate(boxes):
        bb = ",".join(f"{v:.6f}" for v in b)
        body = "".join(f"{flt}({bb});" for flt in OSM_FILTERS)
        q = f"[out:json][timeout:180];({body});out body geom;"
        cache = parts / (hashlib.sha1(q.encode()).hexdigest()[:16] + ".json")
        if cache.exists():
            els = json.loads(cache.read_text(encoding="utf-8"))["elements"]
        else:
            wait = 15
            for attempt in range(40):
                url = OVERPASS[attempt % len(OVERPASS)]
                try:
                    r = requests.post(url, data={"data": q}, headers=UA, timeout=200)
                    r.raise_for_status()
                    els = r.json()["elements"]
                    cache.write_bytes(r.content)
                    break
                except Exception as ex:
                    print("  overpass failed piece", bi, url, str(ex)[:90], f"- retry in {wait}s", flush=True)
                    time.sleep(wait)
                    wait = min(wait * 2, 120)
            else:
                sys.exit(f"overpass gave up on piece {bi}")
        for el in els:
            elements[(el["type"], el["id"])] = el
        print(f"osm piece {bi + 1}/{len(boxes)}: {len(els)} elements", flush=True)
    f.write_text(json.dumps({"elements": list(elements.values())}), encoding="utf-8")
    print("osm", len(elements), "elements")


# ---------------------------------------------------------------- 2017 reality mesh
MESH_URL = "https://3d.hel.ninja/data/mesh/Helsinki3D-MESH_2017_OBJ_2km-250m_ZIP/Helsinki3D_2017_OBJ_{}x2.zip"


def mesh_tiles():
    """Names like 670496 = SW corner N 6670 km, E 25496 km (2 km tiles on even km)."""
    out = []
    for n in range(N_MIN // 2000 * 2000, N_MAX, 2000):
        for e in range(E_MIN // 2000 * 2000, E_MAX, 2000):
            out.append(f"{(n // 1000) % 1000:03d}{(e // 1000) % 1000:03d}")
    return out


def mesh():
    d = RAW / "mesh"
    d.mkdir(exist_ok=True)
    for t in mesh_tiles():
        f = d / f"Helsinki3D_2017_OBJ_{t}x2.zip"
        if f.exists() and not FORCE:
            continue
        print("mesh", t, "downloading ...", flush=True)
        with get(MESH_URL.format(t), timeout=3600, stream=True) as r:
            tmp = f.with_suffix(".part")
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
            tmp.rename(f)
    print("mesh tiles:", mesh_tiles())


if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    what = [a for a in sys.argv[1:] if not a.startswith("--")] or ["wfs", "dem", "ortho", "osm", "mesh"]
    for w in what:
        {"wfs": wfs, "dem": dem, "ortho": ortho, "osm": osm, "mesh": mesh}[w]()
