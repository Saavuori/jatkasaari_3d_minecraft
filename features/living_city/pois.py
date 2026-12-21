"""Shops, cafes, offices and workshops of OpenStreetMap for living_city: osm_pois.json.

The map's OSM extract (data/raw/osm.json) is fetched with a filtered query that leaves shops out, so the
names for the shop signs come from this small file in the feature folder (a derived database under the
ODbL, (c) OpenStreetMap contributors). It lists each ground-level shop-like node or way of the map box
as [type, id, x, z, tags] with world x, z and only the tags the signs and jobs need.

    python features/living_city/pois.py --from FILE [FILE ...]   # take them from OSM JSON files on disk
    python features/living_city/pois.py --fetch                  # one Overpass query for the whole map box

Both merge into the existing file (by OSM type and id). After a change, rebuild: the file is part of the
feature's digest.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import config as C                                    # noqa: E402

OUT = HERE / "osm_pois.json"
KEEP = ("name", "shop", "amenity", "office", "craft", "brand", "level")
AMENITY = "cafe|restaurant|bar|pub|fast_food|pharmacy|bank|library|dentist|doctors|clinic|post_office|veterinary|" \
          "ice_cream|food_court|nightclub|bureau_de_change"
OVERPASS = "https://overpass-api.de/api/interpreter"


def rows(elements):
    from pyproj import Transformer
    t = Transformer.from_crs(4326, 3879, always_xy=True)
    out = {}
    for el in elements:
        tg = el.get("tags") or {}
        if not ("shop" in tg or "office" in tg or "craft" in tg or tg.get("amenity", "") in AMENITY.split("|")):
            continue
        if el["type"] == "node" and "lon" in el:
            lon, lat = el["lon"], el["lat"]
        elif el.get("center"):
            lon, lat = el["center"]["lon"], el["center"]["lat"]
        elif el.get("geometry"):
            g = [p for p in el["geometry"] if p]
            lon, lat = sum(p["lon"] for p in g) / len(g), sum(p["lat"] for p in g) / len(g)
        else:
            continue
        e, n = t.transform(lon, lat)
        x, z = e - C.WORLD_E0, C.WORLD_N0 - n
        if C.BOX_X0 <= x < C.BOX_X1 and C.BOX_Z0 <= z < C.BOX_Z1:
            out[(el["type"], el["id"])] = [el["type"], el["id"], round(x, 1), round(z, 1),
                                           {k: tg[k] for k in KEEP if k in tg}]
    return out


def main():
    have = {(r[0], r[1]): r for r in json.loads(OUT.read_text(encoding="utf-8"))} if OUT.exists() else {}
    n0 = len(have)
    if "--from" in sys.argv:
        for f in sys.argv[sys.argv.index("--from") + 1:]:
            have.update(rows(json.load(open(f, encoding="utf-8"))["elements"]))
    elif "--fetch" in sys.argv:
        import urllib.parse
        import urllib.request
        from pyproj import Transformer
        t = Transformer.from_crs(3879, 4326, always_xy=True)
        w, s = t.transform(C.E_MIN, C.N_MIN)
        e, n = t.transform(C.E_MAX, C.N_MAX)
        bb = f"({s:.5f},{w:.5f},{n:.5f},{e:.5f})"
        q = f'[out:json][timeout:120];(nw["shop"]{bb};nw["office"]{bb};nw["craft"]{bb};nw["amenity"~"^({AMENITY})$"]{bb};);out center tags;'
        req = urllib.request.Request(OVERPASS, data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "osm-poi-script/1.0"})
        have.update(rows(json.load(urllib.request.urlopen(req, timeout=180))["elements"]))
    else:
        print(__doc__)
        return
    OUT.write_text("[\n" + ",\n".join(json.dumps(have[k], ensure_ascii=False) for k in sorted(have)) + "\n]\n",
                   encoding="utf-8", newline="\n")
    print(f"{OUT.name}: {len(have)} places ({len(have) - n0} new)")


if __name__ == "__main__":
    main()
