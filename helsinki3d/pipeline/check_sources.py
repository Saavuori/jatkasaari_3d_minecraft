"""Has the city, HSL, Fintraffic or FMI published something new, or moved something this project uses?

    python pipeline/check_sources.py              prints a report; exit code 1 if there is anything to do
    python pipeline/check_sources.py --accept     the news is dealt with: remember today's state

It compares the city's 3D map configuration (new re-scanned areas) and its map service (new aerial photos and terrain)
with config/known-upstream.json, and calls every address the viewer uses. The data-refresh workflow runs it weekly
and opens an issue with the report.
"""
import json
import re
import sys
import tomllib
from concurrent.futures import ThreadPoolExecutor

import common as c

KNOWN = c.ROOT / "config" / "known-upstream.json"
CITY = c.UP["city3d"]
LAYER = re.compile(r"Ortoilmakuva_\d{4}|Korkeusmalli_\d{4}|Ortoilma.*20\d\d")


def city_tilesets():
    """3D Tiles in the city's own viewer: a new mesh of an area appears here first."""
    app = c.get(CITY + "app.config.json").json()
    found = set()
    todo, seen = [app], set()
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            todo += v.values()
        elif isinstance(v, list):
            todo += v
        elif isinstance(v, str):
            if v.endswith("tileset.json"):
                found.add(v if v.startswith("http") else CITY + v.lstrip("/"))
            elif re.fullmatch(r"(https://kartta\.hel\.fi/3d/)?\.?/?configs/[\w-]+\.json", v) and v not in seen:
                seen.add(v)
                todo.append(c.get(CITY + v.replace(CITY, "").lstrip("./")).json())
            elif re.search(r"/mesh/[^/]+/?$", v):
                found.add((v if v.startswith("http") else CITY + v.lstrip("/")).rstrip("/") + "/tileset.json")
    return sorted({re.sub(r"(?<!:)/(\./|/)+", "/", v) for v in found})


def city_layers():
    xml = c.get(c.UP["wms"], dict(service="WMS", version="1.1.1", request="GetCapabilities")).text
    return sorted({n for n in re.findall(r"<Name>([^<]+)</Name>", xml) if LAYER.search(n)})


def addresses():
    """Everything the viewer loads from others: (name, url, params, what the answer must contain)."""
    b, wms = c.WORLD["base"], c.WORLD["base"]["imagery"]
    out = [("base mesh", b["mesh"]["url"], None, b'"root"'), ("terrain", b["terrain"]["url"] + "layer.json", None, b"quantized"),
           ("aerial photo", wms["url"], dict(service="WMS", version="1.1.1", request="GetMap", layers=wms["layer"], srs="EPSG:4326",
                                             bbox="24.94,60.168,24.942,60.169", width="64", height="64", format="image/jpeg", styles=""), b"\xff\xd8"),
           ("ships", "https://meri.digitraffic.fi/api/ais/v1/locations", dict(latitude=60.16, longitude=24.95, radius=5), b"features"),
           ("trains", "https://rata.digitraffic.fi/api/v1/train-locations/latest/", None, b"["),
           ("weather", "https://opendata.fmi.fi/wfs", dict(service="WFS", version="2.0.0", request="getFeature", fmisid=100971, parameters="t2m",
                                                          storedquery_id="fmi::observations::weather::simple"), b"t2m"),
           ("HSL timetables", c.UP["gtfs"], "HEAD", b"")]
    for f in sorted(c.AREAS.glob("*/area.toml")):
        a = tomllib.loads(f.read_text(encoding="utf-8"))
        if "mesh" in a:
            out.append((f"mesh of {f.parent.name}", a["mesh"]["url"], None, b'"root"'))
    return out


def probe(a):
    import requests
    name, url, params, want = a
    try:
        if params == "HEAD":
            r = requests.head(url, timeout=60, headers=c.UA)
            r.raise_for_status()
            return None
        r = c.get(url, params, timeout=60)
        return None if want in r.content else f"**{name}** answers, but not with what is expected: {url}"
    except Exception as e:
        return f"**{name}** does not work: {url} ({type(e).__name__}: {str(e)[:120]})"


def main(argv):
    now = dict(tilesets=city_tilesets(), layers=city_layers())
    if "--accept" in argv:
        KNOWN.write_text(json.dumps(now, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"remembered {len(now['tilesets'])} tilesets and {len(now['layers'])} map layers")
        return 0
    old = json.loads(KNOWN.read_text(encoding="utf-8"))
    lines = []
    for k, what, hint in (("tilesets", "3D dataset", "see docs/UPDATING.md, \"The city re-scanned an area\""),
                          ("layers", "map layer", "see docs/UPDATING.md, \"New aerial photo\"")):
        lines += [f"- New {what}: `{v}` ({hint})" for v in now[k] if v not in old.get(k, [])]
        lines += [f"- Gone: {what} `{v}`" for v in old.get(k, []) if v not in now[k]]
    with ThreadPoolExecutor(8) as ex:
        lines += [f"- {v}" for v in ex.map(probe, addresses()) if v]
    if not lines:
        print("Nothing new, and every source works.")
        return 0
    print("\n".join(lines))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
