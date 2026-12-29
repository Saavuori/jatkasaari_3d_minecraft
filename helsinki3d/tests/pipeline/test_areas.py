"""python -m unittest discover -s tests/pipeline       (offline)"""
import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
import numpy as np  # noqa: E402
import build_areas as b  # noqa: E402
import common as c  # noqa: E402

TOML = 'title = "T"\nstatus = "live"\nsource = "S"\nupdated = "2026-12-28"\n[cut]\nfrom = "buildings"\nbuffer = 1.5\n[buildings]\n'
SQUARE = [[24.94, 60.17], [24.9405, 60.17], [24.9405, 60.1702], [24.94, 60.1702], [24.94, 60.17]]


def house(**p):
    return dict(type="Feature", geometry=dict(type="Polygon", coordinates=[SQUARE]),
                properties=dict(dict(id="a", floors=5, floor_height=3.1, ground=8.0, facade="brick_red", use="home", roof="flat"), **p))


class Areas(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def area(self, toml=TOML, features=None):
        f = self.dir / "demo"
        f.mkdir(exist_ok=True)
        (f / "area.toml").write_text(toml)
        (f / "buildings.geojson").write_text(json.dumps(dict(type="FeatureCollection", features=features or [house()])))
        return f

    def wrong(self, words, **kw):
        with self.assertRaises(b.AreaError) as e:
            b.load(self.area(**kw))
        self.assertIn(words, str(e.exception))

    def test_every_area_in_the_repository_is_valid(self):
        for f in sorted(c.AREAS.glob("*/area.toml")):
            with self.subTest(f.parent.name):
                b.load(f.parent)

    def test_mistakes_are_explained(self):
        self.wrong("unknown key 'colour'", toml='colour = "red"\n' + TOML)
        self.wrong("status must be one of", toml=TOML.replace("live", "ready"))
        self.wrong("must be a date", toml=TOML.replace("2026-12-28", "yesterday"))
        self.wrong("facade 'gold'", features=[house(facade="gold")])
        self.wrong("'floors' must be", features=[house(floors="five")])
        self.wrong("'ground' (metres N2000) is missing", features=[house(ground=None)])
        swapped = house()
        swapped["geometry"]["coordinates"] = [[[y, x] for x, y in SQUARE]]
        self.wrong("coordinates must be lon, lat", features=[swapped])

    def test_a_building_becomes_a_model_of_the_right_height_in_the_right_place(self):
        out = self.dir / "out"
        e = b.build(b.load(self.area()), out)
        self.assertEqual(e["buildings"], 1)
        m, = e["models"]
        self.assertLess(abs(m["lon"] - 24.94), 0.02)
        raw = (out / Path(m["url"]).name).read_bytes()
        self.assertEqual(raw[:4], b"glTF")
        self.assertEqual(struct.unpack("<I", raw[8:12])[0], len(raw))
        g = json.loads(raw[20:20 + struct.unpack("<I", raw[12:16])[0]])
        acc = [g["accessors"][p["attributes"]["POSITION"]] for q in g["meshes"] for p in q["primitives"]]
        top = max(a["max"][1] for a in acc) + m["height"]                       # y is up
        self.assertGreater(top, 8 + 5 * 3.1)
        self.assertLess(top, 8 + 5 * 3.1 + 5)                                   # parapet and roof plant on top
        self.assertLess(min(a["min"][1] for a in acc) + m["height"], 8.01)

    def test_the_same_input_gives_the_same_file(self):
        a = b.load(self.area())
        for n in ("one", "two"):
            b.build(b.load(a and self.area()), self.dir / n)
        one, two = ({p.name: p.read_bytes() for p in (self.dir / n).iterdir()} for n in ("one", "two"))
        self.assertEqual(one, two)


class Tracks(unittest.TestCase):
    def test_the_metro_does_not_climb_over_a_station_roof(self):
        import refresh_tracks as r
        z = np.full(120, 10.0)
        z[50:72] += 7                  # a 170 m station hall
        z[20] = 30                     # a mast
        z[90:93] = np.nan              # a hole in the mesh
        self.assertLess(np.abs(r.smooth_deck(z) - 10).max(), 0.6)

    def test_the_metro_follows_a_slope(self):
        import refresh_tracks as r
        z = np.linspace(0, 24, 120)    # 2.5 %
        self.assertLess(np.abs(r.smooth_deck(z) - z)[5:-5].max(), 0.3)

    def test_track_data_fits_together(self):
        tracks, heights = (json.loads((c.DATA / f).read_text()) for f in ("tracks.json", "track_heights.json"))
        self.assertGreater(len(tracks), 40)
        for k, h in heights.items():
            self.assertIn(k, tracks)
            self.assertTrue(-5 < min(h["z"]) and max(h["z"]) < 60, k)


if __name__ == "__main__":
    unittest.main()
