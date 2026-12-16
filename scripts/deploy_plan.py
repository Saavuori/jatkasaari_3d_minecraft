"""Which region files a deploy has to copy (used by deploy.sh --changed).

    python scripts/deploy_plan.py changed WORLD     # region names whose bytes differ from the last deploy
    python scripts/deploy_plan.py record WORLD F..  # after copying: remember these files as deployed
    python scripts/deploy_plan.py record-all WORLD  # after a full deploy: every file in out/region
    python scripts/deploy_plan.py box NAMES         # "x0 z0 x1 z1" block box around region names (a,b,...)

The record is out/deployed_<WORLD>.json: {region file name: sha256 prefix}. Region bytes depend only on
their blocks (mca.py sorts section palettes), so an unchanged rebuild is not copied again.
A region that is not in the record (never deployed by this pipeline) counts as changed.
"""
import json
import sys
from pathlib import Path

import config as C
from tilecache import file_sha

REG = C.OUT / "region"


def record_path(world):
    return C.OUT / f"deployed_{world}.json"


def load(world):
    p = record_path(world)
    return json.loads(p.read_text()) if p.exists() else {}


def changed(world):
    rec = load(world)
    return [f.name for f in sorted(REG.glob("r.*.mca")) if rec.get(f.name) != file_sha(f)]


def record(world, names):
    rec = load(world)
    for n in names:
        rec[Path(n).name] = file_sha(REG / Path(n).name)
    record_path(world).write_text(json.dumps(rec, indent=1, sort_keys=True))


def box(names):
    rs = [tuple(int(v) for v in n.split(".")[1:3]) for n in names]
    return (min(r[0] for r in rs) * 512, min(r[1] for r in rs) * 512,
            max(r[0] for r in rs) * 512 + 511, max(r[1] for r in rs) * 512 + 511)


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "changed":
        print(" ".join(changed(args[0])))
    elif cmd == "record":
        record(args[0], args[1:])
    elif cmd == "record-all":
        record(args[0], [f.name for f in REG.glob("r.*.mca")])
    elif cmd == "box":
        print(*box([n for a in args for n in a.split(",") if n]))


if __name__ == "__main__":
    main()
