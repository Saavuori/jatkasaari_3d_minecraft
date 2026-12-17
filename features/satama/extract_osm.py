"""Dev tool: pull the harbour objects out of data/raw/osm.json into osm_port.json (world x, z).

    .venv/Scripts/python features/satama/extract_osm.py

Kept: lighting masts, fences/walls/gates/lift gates, bollards, ferry/port landuse polygons, parking areas, bus stops,
taxi, service roads with ferry destinations, piers/quays, inside the harbour boxes below. OSM data (c) OpenStreetMap
contributors, ODbL.
"""
import json
from pathlib import Path

from pyproj import Transformer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BOXES = {"west": (660, 760, 1470, 2240), "south": (2940, -10, 3470, 660), "katajanokka": (3260, -260, 4320, 300)}
T = Transformer.from_crs(4326, 3879, always_xy=True)


def w(p):
    e, n = T.transform(p["lon"], p["lat"])
    return [round(e - 25494400, 2), round(6672500 - n, 2)]


def kind(t):
    if t.get("man_made") == "mast" and t.get("tower:type") == "lighting":
        return "mast"
    if t.get("highway") == "street_lamp":
        return "lamp"
    if t.get("barrier") in ("fence", "wall", "retaining_wall", "guard_rail", "jersey_barrier", "kerb"):
        return "fence:" + t["barrier"]
    if t.get("barrier") in ("gate", "lift_gate", "swing_gate", "sliding_gate", "border_control", "toll_booth",
                            "bollard", "block", "turnstile"):
        return "gate:" + t["barrier"]
    if t.get("landuse") == "industrial" and t.get("industrial") == "port":
        return "port"
    if t.get("amenity") == "parking":
        return "parking"
    if t.get("highway") == "bus_stop" or t.get("public_transport") == "platform":
        return "bus_stop"
    if t.get("amenity") == "taxi":
        return "taxi"
    if t.get("man_made") in ("pier", "quay"):
        return "pier"
    if t.get("highway") and "check" in (t.get("destination", "") + t.get("name", "")).lower():
        return "checkin_road"
    if t.get("highway") == "service":
        return "service"
    if t.get("amenity") in ("bench", "waste_basket", "ticket_validator", "vending_machine", "atm", "toilets"):
        return "amenity:" + t["amenity"]
    if t.get("highway") == "street_lamp" or t.get("man_made") in ("surveillance",):
        return "misc"
    return None


def main():
    els = json.loads((ROOT / "data" / "raw" / "osm.json").read_text(encoding="utf-8"))["elements"]
    out = []
    for e in els:
        t = e.get("tags", {})
        k = kind(t)
        if not k:
            continue
        if e["type"] == "node":
            pts = [w(e)]
        elif e["type"] == "way":
            pts = [w(p) for p in e.get("geometry", [])]
        else:
            pts = [w(p) for m in e.get("members", []) if m.get("role") == "outer" for p in (m.get("geometry") or [])]
        if not pts:
            continue
        for name, (x0, z0, x1, z1) in BOXES.items():
            if any(x0 <= p[0] < x1 and z0 <= p[1] < z1 for p in pts):
                keep = {a: b for a, b in t.items() if a in ("name", "ref", "height", "direction", "barrier", "access",
                                                             "destination", "parking", "capacity", "shelter",
                                                             "highway", "material", "operator")}
                out.append(dict(harbour=name, kind=k, type=e["type"], id=e["id"], tags=keep, pts=pts))
                break
    (HERE / "osm_port.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
    from collections import Counter
    print(Counter((o["harbour"], o["kind"]) for o in out))


if __name__ == "__main__":
    main()
