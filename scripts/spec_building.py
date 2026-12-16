"""Buildings described as data: features/<id>/building.toml, built by the Hitas engine
(landmark_hitas_common.py). A feature whose feature.toml says  entry = "spec"  needs no Python.

    python scripts/spec_building.py export MODULE > features/<id>/building.toml
        write an existing Python building module (e.g. landmark_hitas_atolli) as a spec
    python scripts/spec_building.py show features/<id>/building.toml
        load a spec and print its masses (a quick syntax check)

building.toml (every key except name, frame, gb and masses is optional; see the Hitas engine docstring
for what each table means; the local frame is metres, a and b axes):

    name = "As Oy Example"
    gb = 65                              # ground-floor slab y
    own_ids = [879135]                   # building-register ids replaced by this model
    extra = "module:function"            # optional Python hook, module in the feature folder
    [frame]
    origin = [25494853.35, 6671138.66]   # EPSG:3879 E, N of local (0, 0)
    toward = [25494875.22, 6671100.14]   # +a points from origin toward this point
    flip = true                          # +b = +a turned counter-clockwise (default: clockwise)
    #   or explicit unit vectors:  o = [E, N]  u = [dE, dN]  v = [dE, dN]

    [[masses]]
    name = "A"   n = 6   mat = "calcite"   solar = true
    poly = [[0, 0], [25.2, 0], [25.2, 11.7], [0, 11.7]]      # or  rect = [a0, a1, b0, b1]

    patches = [["A", "b0", -99, 99, 0, 9, "bricks"]]          # "~" = any mass / any side
    [[openings]]
    mass = "A"   side = "b0"
    items = [[0.5, 1.7, "door", [0]], [2.2, 5.8, "win", "~"]]  # "~" storeys = every storey
    [[recesses]]   [[balconies]]   [[partitions]]              # tables as in the engine
    [cores.A]   [ladders.D]
    [site]
    clear = [[[0, 0], [52, 0], [52, 24], [0, 24]]]   yard = [...]   ground = 65   margin = 3.0
    ground_fn = "module:function"        # optional, sloping sites
    yard_items = [[[[0, 0], [9, 0], [9, 9]], "grass_block"], [["path", [[1, 1], [5, 5]], 1.0], "sand"],
                  [["disc", [3, 3], 2.0], "moss_block"]]

In TOML there is no null: the string "~" stands for None everywhere.
"""
import importlib
import importlib.util
import math
import sys
import tomllib
import types
from pathlib import Path

import numpy as np

import landmark_hitas_common as H

NONE = "~"
FIELDS = ("PATCHES", "RECESSES", "BALCONIES", "CORES", "LADDERS", "PARTITIONS", "FLOOR")


def _dec(v):
    if isinstance(v, str):
        return None if v == NONE else v
    if isinstance(v, list):
        return [_dec(x) for x in v]
    if isinstance(v, dict):
        return {k: _dec(x) for k, x in v.items()}
    return v


def _tup(v):
    """Lists of numbers -> tuples, recursively (points, storey lists)."""
    if isinstance(v, list):
        return tuple(_tup(x) for x in v)
    return v


def _fn(ref, folder):
    mod_name, fn_name = ref.split(":")
    for p in (str(folder), str(Path(__file__).resolve().parent)):
        if p not in sys.path:
            sys.path.insert(0, p)
    local = Path(folder) / f"{mod_name}.py"
    key = f"spec_{Path(folder).name}_{mod_name}"
    if local.exists() and key in sys.modules:
        mod = sys.modules[key]
    elif local.exists():
        spec = importlib.util.spec_from_file_location(key, local)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[key] = mod
        spec.loader.exec_module(mod)
    else:
        mod = importlib.import_module(mod_name)
    return getattr(mod, fn_name)


def load(path):
    """A namespace with the attributes the Hitas engine reads (NAME, _O, _U, _V, GB, MASSES, ...)."""
    path = Path(path)
    raw = _dec(tomllib.loads(path.read_text(encoding="utf-8")))
    S = types.SimpleNamespace()
    S.NAME, S.GB = raw["name"], int(raw["gb"])
    fr = raw["frame"]
    if "u" in fr:
        S._O, S._U, S._V = (np.asarray(fr[k], float) for k in ("o", "u", "v"))
    else:
        S._O, S._U, S._V = H.frame(fr["origin"], fr["toward"], bool(fr.get("flip", False)))
    S.OWN_IDS = tuple(raw.get("own_ids", ()))
    masses = []
    for m in raw["masses"]:
        m = dict(m)
        if "rect" in m:
            m["poly"] = H.rect(*m.pop("rect"))
        m["poly"] = [tuple(p) for p in m["poly"]]
        masses.append(m)
    S.MASSES = masses
    if "patches" in raw:
        S.PATCHES = [tuple(p) for p in raw["patches"]]
    if "openings" in raw:
        S.OPENINGS = {}
        for o in raw["openings"]:
            S.OPENINGS.setdefault((o.get("mass"), o["side"]), []).extend(
                (t0, t1, kind, None if st is None else tuple(st)) for t0, t1, kind, st in o["items"])
    else:
        S.OPENINGS = {}
    for key in ("recesses", "balconies", "partitions"):
        if key in raw:
            setattr(S, key.upper(), [_entry(e) for e in raw[key]])
    for key in ("cores", "ladders"):
        if key in raw:
            setattr(S, key.upper(), {k: _entry(e) for k, e in raw[key].items()})
    if "floor" in raw:
        S.FLOOR = raw["floor"]
    site = dict(raw.get("site", {}))
    for k in ("clear", "yard", "cut"):
        if k in site:
            site[k] = [[tuple(p) for p in poly] for poly in site[k]]
    if isinstance(site.get("ground_fn"), str):
        site["ground_fn"] = _fn(site["ground_fn"], path.parent)
    S.SITE = site
    if "yard_items" in raw:
        S.YARD = [(_shape(s), blk) for s, blk in raw["yard_items"]]
    if raw.get("extra"):
        S.extra = _fn(raw["extra"], path.parent)
    return S


def _entry(e):
    """Engine tables keep points as tuples ((a, b) pairs, c=(a, b), face=(dx, dz), storeys)."""
    out = {}
    for k, v in e.items():
        if k in ("seg", "path", "poly"):
            out[k] = [tuple(p) for p in v]
        elif isinstance(v, list):
            out[k] = _tup(v)
        else:
            out[k] = v
    return out


def _shape(s):
    if isinstance(s, list) and s and s[0] in ("path", "disc"):
        if s[0] == "path":
            return ("path", [tuple(p) for p in s[1]], s[2])
        return ("disc", tuple(s[1]), s[2])
    return [tuple(p) for p in s]


def build(path, ctx):
    """Feature entry for entry = "spec": build features/<id>/building.toml into ctx's grid."""
    S = load(path)
    return H.build(S, ctx["G"], ctx["P"], ctx["ytop"])


# ------------------------------------------------------------------ export (Python module -> TOML)
def _toml(v):
    if v is None:
        return f'"{NONE}"'
    if isinstance(v, (bool, np.bool_)):
        return "true" if v else "false"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        f = float(v)
        if math.isfinite(f) and f == int(f) and abs(f) < 1e15:
            return f"{f:.1f}"
        return repr(f)
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, (list, tuple, range, np.ndarray)):
        return "[" + ", ".join(_toml(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml(x)}" for k, x in v.items()) + " }"
    raise TypeError(f"cannot write {type(v)} as TOML")


def export(module_name):
    S = importlib.import_module(module_name)
    out = [f"# exported from {module_name}.py by spec_building.py", f"name = {_toml(S.NAME)}",
           f"gb = {_toml(S.GB)}"]
    if getattr(S, "OWN_IDS", ()):
        out.append(f"own_ids = {_toml(list(S.OWN_IDS))}")
    if getattr(S, "FLOOR", None):
        out.append(f"floor = {_toml(S.FLOOR)}")
    if callable(getattr(S, "extra", None)):
        out.append(f'extra = "{module_name}:extra"')
    if getattr(S, "PATCHES", ()):
        out.append("patches = [\n" + "".join(f"  {_toml(p)},\n" for p in S.PATCHES) + "]")
    yard = getattr(S, "YARD", None)
    if yard:
        out.append("yard_items = [\n" + "".join(f"  [{_toml(s)}, {_toml(b)}],\n" for s, b in yard) + "]")
    out.append(f"\n[frame]\no = {_toml(S._O)}\nu = {_toml(S._U)}\nv = {_toml(S._V)}")
    site = dict(S.SITE)
    if callable(site.get("ground_fn")):
        site["ground_fn"] = f"{module_name}:{site['ground_fn'].__name__}"
    out.append("\n[site]\n" + "".join(f"{k} = {_toml(v)}\n" for k, v in site.items()))
    for m in S.MASSES:
        out.append("[[masses]]\n" + "".join(f"{k} = {_toml(v)}\n" for k, v in m.items()))
    for (mass, side), items in getattr(S, "OPENINGS", {}).items():
        out.append(f"[[openings]]\nmass = {_toml(mass)}\nside = {_toml(side)}\nitems = [\n"
                   + "".join(f"  {_toml(i)},\n" for i in items) + "]\n")
    for key in ("RECESSES", "BALCONIES", "PARTITIONS"):
        for e in getattr(S, key, ()):
            out.append(f"[[{key.lower()}]]\n" + "".join(f"{k} = {_toml(v)}\n" for k, v in e.items()))
    for key in ("CORES", "LADDERS"):
        for name, e in getattr(S, key, {}).items():
            out.append(f"[{key.lower()}.{name}]\n" + "".join(f"{k} = {_toml(v)}\n" for k, v in e.items()))
    return "\n".join(out) + "\n"


def main():
    cmd = sys.argv[1]
    if cmd == "export":
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        sys.stdout.write(export(sys.argv[2]))
    elif cmd == "show":
        S = load(sys.argv[2])
        print(S.NAME, "gb", S.GB, "masses", [(m["name"], m.get("n")) for m in S.MASSES])


if __name__ == "__main__":
    main()
