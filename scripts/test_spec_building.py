"""The data specs give the same blocks as the Python modules they were exported from.

    python scripts/test_spec_building.py      # every Python building module of the Hitas engine in
                                              # features/ is exported to a spec, loaded back and built
                                              # on every cached tile that holds it whole

Needs the tile cache (data/work/cache, filled by build.py or check.py).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as B  # noqa: E402
import config as C  # noqa: E402
import features as FT  # noqa: E402
import landmark_hitas_common as H  # noqa: E402
import spec_building as SB  # noqa: E402
import tilecache as TC  # noqa: E402


def main():
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    specs = []
    for mp in sorted(FT.FEATURES.glob("*/landmark_*.py")):
        if "MASSES = " not in mp.read_text(encoding="utf-8") or "H.build(" not in mp.read_text(encoding="utf-8"):
            continue
        sys.path.insert(0, str(mp.parent))
        p = tmp / mp.parent.name / "building.toml"
        p.parent.mkdir()
        p.write_text(SB.export(mp.stem), encoding="utf-8")
        # the spec's Python hooks (extra, ground_fn) are looked up next to it: point at the module
        (p.parent / f"{mp.stem}.py").write_bytes(mp.read_bytes())
        specs.append((p, mp.stem))
    B.load_global()
    dem = [f for f in FT.discover() if f.phase == "dem"]
    ok = True
    tested = set()
    for core in C.tiles():
        gx0, gz0 = core[0] - C.MARGIN, core[1] - C.MARGIN
        w, d = core[2] - core[0] + 2 * C.MARGIN, core[3] - core[1] + 2 * C.MARGIN
        base = TC.load_base(core, TC.base_key(core, [f for f in dem if f.touches(gx0, gz0, w, d)]))
        if base is None:
            continue
        C.set_grid(core[0] - C.MARGIN, core[1] - C.MARGIN)
        G0 = TC.remap(base["G"], base["states"], B.P)
        for path, mod_name in specs:
            sys.path.insert(0, str(path.parent))
            mod = __import__(mod_name)
            Ga, ya = G0.copy(), base["ytop"].copy()
            ra = H.build(mod, Ga, B.P, ya)
            if not (Ga != G0).any():
                continue                      # not (whole) in this tile
            Gb, yb = G0.copy(), base["ytop"].copy()
            H.build(SB.load(path), Gb, B.P, yb)
            nd = int((Ga != Gb).sum()) + int((ya != yb).sum())
            tested.add(path.parent.name)
            print(f"{path.parent.name} tile {TC.tile_name(core)}: {int((Ga != G0).sum())} blocks, "
                  f"{nd} differ between module and spec  ({ra.get('name') if isinstance(ra, dict) else ''})")
            ok &= nd == 0
            del Ga, Gb
    missing = {p.parent.name for p, _ in specs} - tested
    if missing:
        print("not tested (no cached tile holds them whole):", sorted(missing))
    print("OK" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
