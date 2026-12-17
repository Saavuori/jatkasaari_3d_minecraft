"""Dev tool: which world columns other (built) features write near the harbours.

    .venv/Scripts/python features/satama/dev_foreign.py TX TZ [TX TZ ...]

Writes sources/foreign_<id>.npy (int32 [n, 2] world x, z columns) per feature, merged over the given tiles.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
import numpy as np        # noqa: E402

import build as B         # noqa: E402
import check as CK        # noqa: E402
import config as C        # noqa: E402
import features as FT     # noqa: E402


def main():
    a = [int(v) for v in sys.argv[1:]]
    cores = [next(c for c in C.tiles() if c[0] == a[i] and c[1] == a[i + 1]) for i in range(0, len(a), 2)]
    feats = FT.discover()
    B.load_global()
    B.osm_all()
    tr = CK.Tracker([f.id for f in feats])
    for core in cores:
        tr.start(core)
        B.build_tile(core, False, feats, True, tracker=tr)
    out = HERE / "sources"
    out.mkdir(exist_ok=True)
    acc = {}
    for t in tr.tiles:
        for fid, (keys, _) in t["writes"].items():
            x, z, _ = CK.unkey(keys)
            acc.setdefault(fid, set()).update(zip(x.tolist(), z.tolist()))
    for fid, s in acc.items():
        arr = np.array(sorted(s), np.int32)
        np.save(out / f"foreign_{fid}.npy", arr)
        print(fid, len(arr), arr.min(0) if len(arr) else None, arr.max(0) if len(arr) else None)


if __name__ == "__main__":
    main()
