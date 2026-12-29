"""areas/berths/cut.geojson: ships that were in port when the mesh was photographed.

    python pipeline/refresh_berths.py

They stand in the mesh for ever, also when the real ship is at sea, and the live one would be drawn inside them. This
finds them: something ship-sized, higher than HIGH above the sea, inside the sea's outline at the passenger and cargo
quays. Cut out, the water closes over the hole and the live layer (AIS) shows who is really there.

Icebreakers and museum ships that lie still all year are outside the boxes on purpose.
"""
import json

import numpy as np
import shapely
from shapely.geometry import LineString, box, shape

import common as c
from mesh_probe import mesh_points

QUAYS = {                                    # west, south, east, north
    "Katajanokka": (24.9600, 60.1630, 24.9730, 60.1672),
    "South Harbour": (24.9505, 60.1580, 24.9600, 60.1665),
    "West Harbour": (24.9080, 60.1450, 24.9260, 60.1585),
    "Hernesaari": (24.9225, 60.1420, 24.9330, 60.1510),
    "Vuosaari": (25.1700, 60.2040, 25.2120, 60.2260),
}
BRIDGES = [(24.9114, 60.1509, 24.9133, 60.1519)]    # as long and narrow as a ship, and not in data/bridges.json: Atlantinsilta
HIGH = 5.0
CELL = 25                                    # metres; mesh points are asked for one square of sea at a time


def ships(points):
    """Outlines of ship-shaped heaps of points."""
    heap = shapely.union_all([shapely.Point(p).buffer(3.5, 2) for p in points]).buffer(2).buffer(-4)
    for p in shapely.get_parts(heap):
        r = shapely.minimum_rotated_rectangle(p)
        if r.geom_type != "Polygon":
            continue
        x, y = np.array(r.exterior.coords)[:3].T
        a, b = sorted(np.hypot(np.diff(x), np.diff(y)))
        if b > 60 and 11 < a < 48 and b / a > 2.6 and p.area > 0.45 * a * b:
            yield shapely.Polygon(p.exterior)


def main():
    sea = shapely.make_valid(shape(c.wfs("Maavesi_merialue")[0]["geometry"]))
    shapely.prepare(sea)
    bridges = c.to_gk(shapely.MultiLineString([LineString(b) for b in json.loads((c.DATA / "bridges.json").read_text()) if len(b) > 1]))
    out = []
    cells, where = [], []
    for name, b in QUAYS.items():
        w, s, e, n = c.to_gk(box(*b)).bounds
        g = [box(x, y, x + CELL, y + CELL) for x in np.arange(w, e, CELL) for y in np.arange(s, n, CELL)]
        g = [q for q in g if sea.intersects(q)]
        cells += g
        where += [name] * len(g)
    P = mesh_points(cells, 3.0)
    for name in QUAYS:
        v = np.concatenate([p for p, w in zip(P, where) if w == name])
        v = v[(v[:, 2] > HIGH)]
        v = v[shapely.contains_xy(sea, v[:, 0], v[:, 1])] if len(v) else v
        found = list(ships(np.unique(np.round(v[:, :2]), axis=0))) if len(v) else []
        found = [g for g in found if not g.buffer(-2).intersects(bridges)]
        found = [g for g in found if not any(c.to_gk(box(*b)).contains(g.centroid) for b in BRIDGES)]
        for g in found:
            g = shapely.simplify(g.buffer(5).intersection(sea.buffer(-0.5)), 0.5)
            g = max(shapely.get_parts(g), key=lambda q: q.area)
            x0, y0, x1, y1 = g.bounds
            print(f"{name}: {g.area:.0f} m2, {max(x1 - x0, y1 - y0):.0f} m")
            out.append(c.feature(g, quay=name))
        if not found:
            print(f"{name}: no ships")
    c.write_geojson(c.AREAS / "berths" / "cut.geojson", out, source="Measured from the City of Helsinki reality mesh 2024 (CC BY 4.0)")


if __name__ == "__main__":
    main()
