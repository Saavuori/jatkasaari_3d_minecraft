"""Feature registry: every folder under features/ with a feature.toml is one building, area or object.

A feature is self-contained: its manifest, its code (or a pointer to a shared engine in scripts/), its
research notes and its review image live in features/<id>/. The build discovers them; adding one never
needs an edit to build.py.

feature.toml
    id = "bunkkeri"                       # folder name
    title = "Jätkäsaari swimming and sports centre"
    phase = "landmark"                    # dem | pre_trees | landmark   (see PHASES)
    order = 20                            # lower runs first inside a phase (ties: id)
    area = [1060, 1000, 1200, 1120]       # world x0, z0, x1, z1 (x1, z1 exclusive) it may write in;
                                          # omit while unknown: then it runs in every tile
    entry = "feature:build"               # module:function, module looked up in this folder, then scripts/;
                                          # entry = "spec": a building described in building.toml
                                          # (scripts/spec_building.py, no Python needed)
    depends = ["scripts/landmark_hitas_common.py"]   # other files whose change means a rebuild
    status = "live"                       # draft | reviewed | live   (only reviewed + live are built)
    sources = ["https://..."]
    [review]                              # optional: what the review image shows
    elevations = ["south", "west"]

Phases (the order inside build.build_tile):
    dem        after the inputs load, before terrain:  fn(dem, rasterize) edits the height model in place
    pre_trees  after buildings and the park, before the generic trees: fn(ctx) -> report dict. It may
               OR cells into ctx["tree_skip"] (no generic tree/lamp there) and ctx["footprint"] (building
               cells: generic trees treat them like buildings).
    landmark   after the trees: fn(ctx) -> report dict. Runs last, so it wins on its plot.

Every feature must give the same blocks whichever tile grid it runs in (seed randomness per world
cell or plot id; build an object only when the grid holds it whole), because tiles overlap by
config.MARGIN and each tile writes only its own core regions.
"""
import hashlib
import importlib.util
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import config as C

ROOT = C.ROOT
FEATURES = ROOT / "features"
SCRIPTS = ROOT / "scripts"
PHASES = ("dem", "pre_trees", "landmark")
BUILT_STATUS = ("reviewed", "live")


@dataclass
class Feature:
    id: str
    title: str
    phase: str
    order: int
    area: tuple | None
    entry: str
    path: Path
    status: str = "draft"
    depends: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    review: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    # ------------------------------------------------------------ geometry
    def touches(self, gx0, gz0, w, d):
        """Does the feature's area overlap the grid [gx0, gx0+w) x [gz0, gz0+d) (world blocks)?"""
        if self.area is None:
            return True
        x0, z0, x1, z1 = self.area
        return x0 < gx0 + w and x1 > gx0 and z0 < gz0 + d and z1 > gz0

    # ------------------------------------------------------------ code
    def files(self):
        """Every file whose content defines this feature (its folder + entry module + depends)."""
        out = sorted(p for p in self.path.rglob("*") if p.is_file() and p.suffix in (".py", ".toml", ".json", ".yaml", ".yml")
                     and not p.name.startswith("test_")
                     and "__pycache__" not in p.parts)
        mod = self.entry.split(":")[0]
        if self.entry == "spec":
            out += [SCRIPTS / "spec_building.py", SCRIPTS / "landmark_hitas_common.py"]
        elif not (self.path / f"{mod}.py").exists() and (SCRIPTS / f"{mod}.py").exists():
            out.append(SCRIPTS / f"{mod}.py")
        out += [ROOT / d for d in self.depends]
        return out

    def digest(self):
        h = hashlib.sha256()
        for p in self.files():
            h.update(str(p.relative_to(ROOT)).replace("\\", "/").encode())
            h.update(p.read_bytes().replace(b"\r\n", b"\n") if p.exists() else b"<missing>")
        return h.hexdigest()[:16]

    def load(self):
        """The entry function. The feature folder and scripts/ are on sys.path while importing."""
        if self.entry == "spec":
            if str(SCRIPTS) not in sys.path:
                sys.path.insert(0, str(SCRIPTS))
            import spec_building
            return lambda ctx: spec_building.build(self.path / "building.toml", ctx)
        mod_name, fn_name = self.entry.split(":")
        for p in (str(SCRIPTS), str(self.path)):
            if p not in sys.path:
                sys.path.insert(0, p)
        local = self.path / f"{mod_name}.py"
        if local.exists():
            key = f"feature_{self.id}_{mod_name}"
            mod = sys.modules.get(key)
            if mod is None:
                spec = importlib.util.spec_from_file_location(key, local)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[key] = mod
                spec.loader.exec_module(mod)
        else:
            mod = importlib.import_module(mod_name)
        return getattr(mod, fn_name)


def _parse(path):
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    fid = raw.get("id", path.parent.name)
    if fid != path.parent.name:
        raise ValueError(f"{path}: id {fid!r} must match its folder name")
    phase = raw.get("phase", "landmark")
    if phase not in PHASES:
        raise ValueError(f"{path}: phase must be one of {PHASES}")
    area = raw.get("area")
    if area is not None:
        area = tuple(int(v) for v in area)
        if len(area) != 4 or area[0] >= area[2] or area[1] >= area[3]:
            raise ValueError(f"{path}: area must be [x0, z0, x1, z1] with x0 < x1 and z0 < z1")
    return Feature(id=fid, title=raw.get("title", fid), phase=phase, order=int(raw.get("order", 50)),
                   area=area, entry=raw.get("entry", "feature:build"), path=path.parent,
                   status=raw.get("status", "draft"), depends=list(raw.get("depends", [])),
                   sources=list(raw.get("sources", [])), review=dict(raw.get("review", {})), raw=raw)


def discover(include_drafts=False, only=None):
    """All features, in build order. only: ids to keep (others dropped), drafts included if named."""
    out = []
    for p in sorted(FEATURES.glob("*/feature.toml")):
        f = _parse(p)
        if only is not None:
            if f.id in only:
                out.append(f)
        elif include_drafts or f.status in BUILT_STATUS:
            out.append(f)
    if only is not None:
        missing = set(only) - {f.id for f in out}
        if missing:
            raise SystemExit(f"unknown feature(s): {', '.join(sorted(missing))}")
    return sorted(out, key=lambda f: (PHASES.index(f.phase), f.order, f.id))


def in_phase(features, phase, gx0, gz0, w, d):
    return [f for f in features if f.phase == phase and f.touches(gx0, gz0, w, d)]
