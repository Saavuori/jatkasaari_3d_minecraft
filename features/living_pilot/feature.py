"""living_pilot: lived-in interiors, villagers and a yard for the block round Länsisatamankatu 37-39.

A thin feature over livinglib.py (the rule-based generator): the list of register buildings and the yard
cells come from feature.toml [pilot]. See research.md.
"""
import tomllib
from pathlib import Path

import livinglib as L

HERE = Path(__file__).resolve().parent
CFG = tomllib.loads((HERE / "feature.toml").read_text(encoding="utf-8"))["pilot"]


def build(ctx):
    plans, wr, notes = L.run(ctx, CFG["buildings"], CFG.get("yard"))
    tot = {}
    for r, c in wr.report.items():
        if r != "yard":
            for k, v in c.items():
                if isinstance(v, int):
                    tot[k] = tot.get(k, 0) + v
    return dict(buildings={str(r): wr.report[r] for r in plans}, skipped={str(r): w for r, w in notes.items()},
                yard=wr.report.get("yard"), totals=tot)
