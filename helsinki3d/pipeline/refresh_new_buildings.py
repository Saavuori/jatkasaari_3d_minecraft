"""areas/new_buildings/buildings.geojson: buildings that are finished in the register but missing from the mesh.

    python pipeline/refresh_new_buildings.py

1. Takes every building the city's register says was completed on or after [refresh] completed_after in area.toml.
2. Measures the reality mesh at each footprint. If the mesh already stands as high as the building should, the
   photographed building is better than a generated one, and it is left alone.
3. Writes the rest with storeys, facade material and ground height, for build_areas.py to model.

The data-refresh workflow runs this weekly and opens a pull request when the answer changes.
"""
import datetime
import math
import re
import tomllib

import numpy as np
import shapely
from shapely.geometry import shape

import common as c
from mesh_probe import mesh_points

# building register code c_julkisivu -> facade (see pipeline/facades.py)
FACADE = {"1": "concrete", "2": "brick_red", "3": "metal", "4": "plaster", "5": "wood", "6": "glass", "7": "plaster"}


def mesh_height(polys):
    """The mesh's roof height inside each footprint (75th percentile, N2000), NaN where it has nothing."""
    return np.array([float(np.percentile(v[:, 2], 75)) if len(v) >= 3 else math.nan for v in mesh_points(polys, 3.0, 0.8)])


def main():
    area = tomllib.loads((c.AREAS / "new_buildings" / "area.toml").read_text(encoding="utf-8"))
    r = area["refresh"]
    feats = c.wfs("Rakennukset_alue_rekisteritiedot", f"c_valmpvm >= '{r['completed_after']}T00:00:00Z'")
    dem = c.Dem()
    B = []
    for f in feats:
        p = f["properties"]
        g = shapely.make_valid(shape(f["geometry"]))
        floors = int(p["i_kerrlkm"] or 1)
        for g in (q for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area >= r["min_footprint_m2"]):
            home = p["tyyppi"] in ("Asuinrakennus", "Asuin- ja liikerakennus", "Palvelutalo", "Sauna")
            fh = 3.1 if home else 4.0
            B.append(dict(geom=shapely.simplify(g, 0.15), floors=floors, fh=fh, p=p, use="home" if home else "other",
                          ground=round(dem.ground(g), 1)))
    print(f"{len(feats)} register buildings completed after {r['completed_after']}, {len(B)} footprints", flush=True)
    top = mesh_height([b["geom"] for b in B])
    out, there = [], 0
    for b, z in zip(B, top):
        want = b["floors"] * b["fh"]
        have = z - b["ground"]
        if not math.isnan(have) and have >= r["mesh_ok_share"] * want:
            there += 1
            continue
        p = b["p"]
        addr = " ".join(str(v) for v in (p["katunimi_suomi"], p["osoitenumero"]) if v)
        out.append(c.feature(
            b["geom"], id=str(p["vtj_prt"] or p["id"]), name=addr or p["tyyppi"], kind=p["tyyppi"], use=b["use"],
            floors=b["floors"], floor_height=b["fh"], ground=b["ground"],
            facade=FACADE.get(p["c_julkisivu"], "plaster"),
            roof="gable" if b["floors"] <= 2 and b["geom"].area < 260 and b["use"] == "home" else "flat",
            completed=p["c_valmpvm"][:10]))
    out.sort(key=lambda f: (f["properties"]["id"], f["geometry"]["coordinates"][0][0]))
    f = c.AREAS / "new_buildings" / "buildings.geojson"
    before = f.read_bytes() if f.is_file() else b""
    c.write_geojson(f, out,
                    source="City of Helsinki building register, WFS Rakennukset_alue_rekisteritiedot (CC BY 4.0)")
    if f.read_bytes() != before:                                # the viewer shows this date
        t = f.with_name("area.toml")
        t.write_text(re.sub(r'(?m)^updated = ".*"$', f'updated = "{datetime.date.today()}"', t.read_text(encoding="utf-8")), encoding="utf-8")
    print(f"already in the mesh: {there}; modelled: {len(out)}")


if __name__ == "__main__":
    main()
