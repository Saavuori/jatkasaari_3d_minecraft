# How features are added and improved

The world `jatkasaari` is built in two layers:

1. **The plain map.** Terrain, sea, streets, bridges, rails and the generic buildings come from open data
   (`scripts/build.py`, `bridges.py`). It is built tile by tile. Each tile is 2 × 2 regions plus a
   192-block margin. A tile's plain map is cached in `data/work/cache/`.
2. **Features.** Hand-made buildings, parks and objects, one folder each under `features/`. The build
   finds them itself, so adding one needs no edit to `build.py`.

## A feature folder

```
features/<id>/
  feature.toml     id, title, phase, order, area, entry, status, depends, sources
  building.toml    a building as data (entry = "spec"), or
  feature.py       build(ctx) in Python (entry = "feature:build"), or another module
  research.md      sources, measurements, what was guessed
  review.png       made by scripts/check.py: top view, orthophoto, four elevations
  test_*.py        optional tests (not part of the build digest)
```

Fields of `feature.toml` (the full list is in the docstring of `scripts/features.py`):

- **phase** says when the feature runs:
  - `dem` changes the height model;
  - `pre_trees` runs before the generic trees: parks, new quarters;
  - `landmark` runs last and wins on its plot.
- **order** sorts features inside a phase.
- **area** `[x0, z0, x1, z1]` is the world box the feature may write in.
  - It decides which tiles are rebuilt when the feature changes.
  - check.py fails if the feature writes outside it.
  - Without an area, the feature runs in every tile.
- **status**:
  - `draft` is built only on request (`--feature ID` or `--drafts`);
  - `reviewed` and `live` are built always.

Rules for feature code:

- Give the same blocks in every tile whose grid holds the object.
  - Seed randomness per world cell or per plot.
  - Build only when the object fits the grid whole.
- Add a block state only when needed. The grid uses 2-byte ids, so there is no 255 limit, but each new
  state needs a review colour in `blocks.py`.

## Block entities and mobs

Blocks alone cannot hold a sign's text, a chest's contents or a villager. A feature hands those to the
build through two lists in its ctx, with **world** coordinates (`scripts/extras.py` has the helpers):

```python
import extras
ctx["block_entities"].append(extras.sign(x, y, z, front=["Länsisatamankatu 37", "A"]))
ctx["block_entities"].append(extras.container(x, y, z, "chest", [("bread", 6), ("potato", 8)]))
ctx["block_entities"].append(extras.lectern(x, y, z, "Asunnot", ["page 1", "page 2"]))
ctx["entities"].append(extras.villager(x + 0.5, y, z + 0.5, "farmer", tags=["living"]))
ctx["entities"].append(extras.cat(x + 0.5, y, z + 0.5, "black"))
```

- The feature still places the block itself (the sign, the chest). A block entity without a block is
  reported by the build and fails `check.py`.
- **Format.** `mca.py` writes chunks of Minecraft 1.21.0 (DataVersion 3953) and the server upgrades them
  on first load. Block entities and mobs are written in that same version's format: text as JSON strings,
  items as `{id, count}`, villagers as `VillagerData {profession, type, level}`. Use the helpers, or give
  plain dicts in that format. A newer format would be read wrongly.
- **Where they go.** Block entities are part of the chunk in `out/region/r.X.Z.mca`. Mobs go to
  `out/entities/r.X.Z.mca` (chunks of `{DataVersion, Position, Entities}`). A region without mobs has no
  entity file. `out/build_manifest.json` lists the entity files under `"entities"`.
- **Tiles.** As with blocks, a feature must give the same items in every tile that holds the object. The
  build keeps an item only in the tile whose core holds its position. `check.py` compares the tiles.
- **Villagers** keep a job given at build time: the helper sets `Xp` to 1, and a villager only drops a job
  it has no workstation for while its Xp is 0. It still has to find a free workstation of its job, a bed
  and a bell by itself after the chunks load.
- **Deploy.** `deploy.sh` copies a region's entity file with the region and deletes the region's `poi/`
  file; the server makes the bed, workstation and bell records again from the blocks when it loads the
  chunks. A region whose mobs changed counts as changed (`deploy_plan.py`). The park animals are still
  summoned by `summon_animals.sh` after each deploy.
- **Spot checks.** `python scripts/probe.py --be x y z` prints the block and its block entity,
  `python scripts/probe.py --entities x0 z0 x1 z1` the build-time mobs in a box. `HMC_OUT=DIR` makes
  `build.py` and `probe.py` use `DIR/region` and `DIR/entities` instead of `out/` (a scratch build).
- **Walk test.** `scripts/walk.py` finds where a villager can walk in a built grid (full blocks, slabs,
  stairs, wooden doors; one block up, three down; no ladders, fences or iron doors) and tells which
  targets cannot be reached from a start cell. `step_up=0.5` is a walk without jumping. Feature tests use
  it for beds, workstations and flat doors.
- `python scripts/test_extras.py` tests all of the above on a small region.
- **The living city.** `features/living_city` (status `draft`, so only `build.py --drafts` builds it, for
  the survival world `helsinki_live`) fits out every plain register building of the map with rooms,
  stairs, villagers and their workstations, and places bells and vegetable plots. It runs last and
  touches only shells nobody else has built in. Its rules and numbers are in its `research.md`;
  `python features/living_city/test_living_city.py` checks three areas, `--totals` prints the numbers of
  the last whole build. A new landmark feature must be added to `[city] exclude` in its `feature.toml`
  (the test says so).

## Commands

| Command | Does |
|---|---|
| `python scripts/new_feature.py ID "Title" --kind building` | new feature folder from a template |
| `python scripts/build.py --feature ID --no-write` | build only the tiles ID touches, previews only |
| `python scripts/check.py ID [--measure]` | checks (see below), writes `features/ID/review.png` |
| `python scripts/check.py ID --tiles=4,1;4,2` | the same on chosen tiles only (a feature that covers the whole map) |
| `python scripts/test_spec_building.py` | the data specs give the same blocks as their Python modules |
| `python scripts/build.py --changed` | rebuild only the tiles whose code, data or features changed |
| `python scripts/region_tool.py diffdir A B` | compare two region folders block by block |
| `sh deploy.sh --dry-run` / `sh deploy.sh --changed` | copy only the changed region files to the server |
| `python scripts/worktree.py new ID` | own checkout and branch for a parallel agent |

`check.py` reports:

- blocks written outside the declared area (fails);
- a feature cut or different at a tile edge (fails);
- which features overwrite which;
- the block states it uses, and those without a review colour;
- its size and build time.

## Working in parallel

1. Add a row to `features/QUEUE.md`.
2. `python scripts/worktree.py new <id>` makes `../jatkasaari-wt/<id>` on branch `feature/<id>`. It shares
   the open data and the tile cache through links, so nothing is copied.
3. Brief the agent with `docs/AGENT_BRIEF.md`. The agent works only in `features/<id>/` and never deploys.
4. Review `features/<id>/review.png` and the `check.py` output. Then merge the branch and set `status = "reviewed"`.
5. In the main checkout:
   - `python scripts/build.py --changed` rebuilds only the tiles the merged features touch;
   - `sh deploy.sh --changed` replaces only the region files whose bytes changed. Region bytes depend
     only on their blocks.
6. When `chunky progress` says done, run `sh deploy.sh after-chunky`. It re-renders only those regions on BlueMap.

The two-stage cache makes repeat builds cheap:

- **Plain map:** cached per tile. Its key covers the input data, `build.py`, `blocks.py`, `config.py`,
  `bridges.py`, `tilecache.py` and the `dem` features.
- **Output:** a tile's output key adds the digest of every feature folder that touches the tile, plus
  `mca.py` and `features.py`.

A plain-map tile costs about 60 s to build. From the cache, a tile costs about 35 s, most of it the park.

## Older per-feature tests

The `test_*.py` files in the folders of the Hitas blocks, future_jatkasaari, naurunkatu1 and skywheel, and
`scripts/test_hitas_common.py`, were written for the layout before feature folders. They patch build.py
internals, such as `build_terrain`, that a cached tile no longer calls, so they may not run unchanged.
`check.py` replaces them. Rewrite one only when its feature is next worked on.
