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

## Commands

| Command | Does |
|---|---|
| `python scripts/new_feature.py ID "Title" --kind building` | new feature folder from a template |
| `python scripts/build.py --feature ID --no-write` | build only the tiles ID touches, previews only |
| `python scripts/check.py ID [--measure]` | checks (see below), writes `features/ID/review.png` |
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
