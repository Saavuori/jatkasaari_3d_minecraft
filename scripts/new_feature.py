"""Start a new feature folder.

    python scripts/new_feature.py ID "Title" --kind building [--area x0,z0,x1,z1]
    python scripts/new_feature.py ID "Title" --kind code [--phase landmark|pre_trees] [--area ...]

--kind building   features/ID/building.toml (a data spec for the Hitas engine, see
                  docs/examples/building.example.toml), entry = "spec"
--kind code       features/ID/feature.py with a build(ctx) stub
Both get feature.toml (status "draft") and research.md. Area: the world block box the feature may
write in (x1, z1 exclusive); scripts/check.py --measure fills it in after the first build.
"""
import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

RESEARCH = """# {title}

## Sources
- (drawings, plans, photos, register ids; with links and dates)

## Measurements
- footprint, storeys, heights, materials, with where each number came from

## Choices and uncertainties
- what was guessed and why
"""

CODE = '''"""{title}. Feature {fid}: see research.md for the sources."""
import numpy as np


def build(ctx):
    """ctx: G (grid [x, z, y] of palette ids), P (P("block_state") -> id), ytop (ground y per cell),
    dem, sea, osm, rasterize, label, footprint, tree_skip; grid origin is config.GX0, GZ0 (world x, z).
    Build only when the whole object fits in this grid; same blocks in every tile."""
    G, P, ytop = ctx["G"], ctx["P"], ctx["ytop"]
    return {{"name": "{title}", "blocks": 0}}
'''

BUILDING = """# {title}: a building for the Hitas engine (scripts/landmark_hitas_common.py).
# Full example: docs/examples/building.example.toml. Local frame in metres: a along `toward`, b across.
name = "{title}"
gb = 65                      # ground-floor slab y (world y = 62 + N2000 height, rounded)
own_ids = []                 # building-register ids of the existing building (their generic copy is removed)

[frame]
origin = [0.0, 0.0]          # EPSG:3879 E, N of the corner where a = b = 0
toward = [0.0, 0.0]          # a point along the main facade
flip = false

[site]
clear = []                   # polygons cleared to the ground before building
yard = []                    # polygons painted with yard_items
ground = 65
margin = 3.0

[[masses]]
name = "A"
rect = [0, 20, 0, 12]        # a0, a1, b0, b1 (metres)
n = 4                        # storeys
mat = "white_concrete"
solar = false
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("title")
    ap.add_argument("--kind", choices=("building", "code"), default="building")
    ap.add_argument("--phase", choices=("landmark", "pre_trees"), default="landmark")
    ap.add_argument("--area")
    ap.add_argument("--order", type=int, default=100)
    a = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9_]+", a.id):
        raise SystemExit("id: lower-case letters, digits and _ only")
    d = ROOT / "features" / a.id
    if d.exists():
        raise SystemExit(f"{d} exists already")
    d.mkdir(parents=True)
    lines = [f'id = "{a.id}"', f'title = "{a.title}"', f'phase = "{a.phase}"', f"order = {a.order}"]
    if a.area:
        x0, z0, x1, z1 = (int(v) for v in a.area.split(","))
        lines.append(f"area = [{x0}, {z0}, {x1}, {z1}]")
    lines.append('entry = "spec"' if a.kind == "building" else 'entry = "feature:build"')
    lines += ['status = "draft"', "sources = []"]
    (d / "feature.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (d / "research.md").write_text(RESEARCH.format(title=a.title), encoding="utf-8")
    if a.kind == "building":
        (d / "building.toml").write_text(BUILDING.format(title=a.title), encoding="utf-8")
    else:
        (d / "feature.py").write_text(CODE.format(title=a.title, fid=a.id), encoding="utf-8")
    print(f"created {d}: " + ", ".join(sorted(p.name for p in d.iterdir())))


if __name__ == "__main__":
    main()
