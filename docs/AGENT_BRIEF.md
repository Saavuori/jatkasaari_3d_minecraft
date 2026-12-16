# Brief template for a feature agent

Copy this, fill in the `<...>` parts, and give it to the agent as its prompt.

---

You are modelling **<title>** (`<id>`) for a 1:1 Minecraft world of Helsinki built from open data.
Coordinates are EPSG:3879:

- world x = E − 25494400;
- world z = 6672500 − N;
- world y = 62 + round(N2000 height).

**Where you work**

- Checkout `<path of ../jatkasaari-wt/<id>>`, branch `feature/<id>`. It was made with
  `python scripts/worktree.py new <id>`.
- Change only `features/<id>/`. Shared code in `scripts/` is read-only for you. If something there must
  change, describe the change in your report instead.
- `data/raw`, `data/work/cache` and `.venv` are links shared with other agents. Never write into them
  yourself. The build writes the cache safely.
- Never run `deploy.sh`, ssh, or anything that touches the server. Never build without `--no-write`.
  Never push.

**What to build**

- <what it is, its address, register ids, plot>
- <sources to start from: drawings, brochures, plan pages, photos>
- <level of detail: facade rhythm, materials, interiors, yard>

**How**

1. Collect sources in `features/<id>/research.md`: measurements and where each comes from, choices, and uncertainties.
2. Prefer a data spec, `features/<id>/building.toml` with `entry = "spec"`. See
   `docs/examples/building.example.toml` and the docstring of `scripts/landmark_hitas_common.py`.
   Use Python (`feature.py`, `build(ctx)`) only for what the spec cannot express. Hook it in with
   `extra = "feature:extra"`, or use `entry = "feature:build"` for objects that are not buildings.
3. Iterate:
   - `.venv/Scripts/python scripts/build.py --feature <id> --no-write`
   - `.venv/Scripts/python scripts/check.py <id>` (add `--measure` once to store the area)
4. Look at `features/<id>/review.png` against the sources. Fix what differs, then check again.
5. Done when:
   - `check.py <id>` passes, with nothing written outside the area and the same blocks in every tile;
   - review.png matches the sources;
   - research.md is complete;
   - everything is committed on `feature/<id>` (`git add features/<id>`).

**Report**

- what you built;
- sources and their dates;
- what is guessed;
- the check.py output;
- the path of review.png;
- any change to shared code you would need.

---

The person running the agents reviews the branch, merges it, sets `status = "reviewed"` and deploys with
`build.py --changed` and `deploy.sh --changed`.
