# Helsinki → Minecraft, the `jatkasaari` world (Jätkäsaari grown to the city centre)

Builds a 1:1 Minecraft Java world of central Helsinki from open data and deploys it to the NAS server as
world `jatkasaari` (`/mvtp jatkasaari`, BlueMap `#jatkasaari`). It started as the Jätkäsaari pilot in
`../helsinki-mc`; this folder is that pipeline made configurable and tiled so the world can keep growing,
with the pilot's park, bridge and landmark modules merged in. Since 2026-12-16 evening this folder
builds and deploys `jatkasaari`; the pilot folder no longer deploys it. (A separate `helsinki_city`
world existed for a few hours that day and was deleted: everything goes into `jatkasaari`.)

**Area now:** Jätkäsaari, Ruoholahti, Hietalahti, Punavuori, Eira, Ullanlinna, Kaivopuisto, Hernesaari,
Kamppi, Kluuvi, Kaartinkaupunki, Kruununhaka, Katajanokka, Etu-Töölö south and the islands off them:
EPSG:3879 E 25494400–25499000, N 6670200–6674000 (4.6 × 3.8 km).

**Coordinates:** the pilot's origin: x = E − 25494400, z = 6672500 − N, y = 62 + height in metres
(sea surface y 62). Data x 0…4599, z −1500…2299; region files r.0.-3 … r.8.4 (72 files).
Spawn in Hyväntoivonpuisto, 829 72 979 (see `deploy.sh`).

**Features** (hand-made buildings, parks and objects): one folder each under `features/`, found by the build
itself. `docs/PIPELINE.md` says how to add or improve one, also with several agents at once;
`features/QUEUE.md` lists the work. They are Hyväntoivonpuisto (plan terrain, park; `scripts/park.py`), the
planned Jätkäsaari, Kuplahalli, Bunkkeri, Victoria I at West Terminal 2, Naurunkatu 1, SkyWheel + Allas, and
the Hitas blocks Aruba, Atolli and Ahdinlaituri (engine `scripts/landmark_hitas_common.py`). Park animals:
`animals.py` + `summon_animals.sh`, run by `deploy.sh`, from the grid of the tile holding most of the park
(`data/work/grid_park.npy`).

## Growing the world
1. Widen the box in `scripts/config.py` (`E_MIN … N_MAX`, multiples of 100 m). Keep `WORLD_E0/N0`:
   areas west or north of Jätkäsaari get negative x/z, which is fine.
2. `fetch_data.py --force wfs dem osm` (the ortho and mesh steps only fetch missing tiles),
   then `preview.py`, `mesh_voxels.py`, `build.py`, `sh deploy.sh` (update `X0 X1 Z0 Z1` in it first).

## Data (all CC BY 4.0, City of Helsinki; OSM © OpenStreetMap contributors, ODbL)
| File | Source | Used for |
|---|---|---|
| `data/raw/mesh/*.zip` | 2017 reality mesh, OBJ 2 km tiles (3d.hel.ninja), level L19 | building shapes and wall colours, park tree canopy |
| `Rakennukset_alue_rekisteritiedot.json` | kartta.hel.fi WFS (2026) | footprints, storeys, use, facade material, completion year |
| `dem_2021_1m.tif` | WCS `Korkeusmalli_2021_1m` | ground height |
| `ortho/*.jpg` | WMS `Ortoilmakuva_2026_5cm` at 25 cm (April 2026) | ground and roof colours |
| `merialue.json`, `muut_vesialueet.json` | WFS `Maavesi_merialue`, `Maavesi_muut_vesialueet` | sea, ponds |
| `osm.json` | Overpass, filtered union query in 3 × 3 pieces (cached in `osm_parts/`) | streets, tram, parks, entrances, trees, lamps, benches, bridges |

`fetch_data.py` downloads all of it for the box (`wfs dem ortho osm mesh`, missing files only).
The 3D CityGML WFS is overloaded and not used. Overpass: `z.overpass-api.de` first; when the
overpass-api.de servers answer 502 "at capacity" it falls back to `maps.mail.ru`.

## Run
```sh
.venv/Scripts/python scripts/fetch_data.py         # inputs for the box in config.py
.venv/Scripts/python scripts/preview.py            # 1 m orthophoto mosaic (needed by build)
.venv/Scripts/python scripts/mesh_voxels.py        # mesh -> coloured 1 m voxels (~1 min)
.venv/Scripts/python scripts/build.py --changed    # only tiles whose code, data or features changed
.venv/Scripts/python scripts/build.py              # every tile -> out/region (~30 min); --help for options
.venv/Scripts/python scripts/check.py ID           # check one feature, features/ID/review.png
sh deploy.sh --changed                             # copy only changed regions (sh deploy.sh: all of them)
sh deploy.sh after-chunky                          # when Chunky has finished: restore its config, BlueMap
```
Review images in `data/work/`: `render_top.png` (whole area from above), `bridges_side.png` and
`bridges_report.json` (every bridge once), `features_report.json` (every feature once, with the box it wrote), `preview.png` (orthophoto with footprints).

## Tiles (`build.py`)
The world is built in tiles of 2 × 2 regions (1024 m). Each tile builds a grid of the tile plus a
192 m margin on every side (1408 × 1408 × 256 uint8, ~0.5 GB) and writes only its own regions, so memory
stays flat however big the box gets. Objects that cross a tile edge come out identical in both tiles:
all repeating patterns (windows, ceiling lights, seabed) use world coordinates, per-building and
per-tree randomness is seeded by the building id / OSM id / world cell, and building labels are ordered
by area then id. Each bridge is reported once, by the tile whose core holds its centre.

## How buildings are made
- Building existed in the 2017 mesh (≥60 % of footprint ≥2.5 m above ground and height plausible
  vs. storeys) → per-column roof heights and wall colours from the mesh. Inner steps of pitched roofs
  get the roof colour, not the facade colour. Church spires and towers (`Kirkko`) keep their mesh height.
- Otherwise → flat prism from the register's storey count (3 m homes, 4 m commercial/ground-floor shops,
  ~3.5 m for buildings completed before 1940), facade from the register's facade code; plastered
  pre-1940 buildings without a code get ochre/cream/pink/grey-green plaster colours. Parapet on top.
- All buildings: roof colour from the 2026 orthophoto, floor slab per storey, ceiling lights,
  window grid (3-high windows in tall old storeys), oak doors at OSM entrances (or the wall nearest a
  road), and a ladder between floors. Courtyards are the gaps between register footprints.

## Terrain, parks and water
- Ground height from the 2021 DEM (Observatory Hill, Eira's rocks; 1-block steps on slopes).
- Surface: orthophoto colour matched to blocks, then OSM areas on top (parks/grass/woods → grass,
  bare rock, beaches, playgrounds, pitches, parking, pedestrian areas), then streets by OSM width.
  OSM multipolygon relations are used as well as closed ways.
- Trees: OSM `natural=tree` nodes (seeded by node id), plus trees in parks, woods, cemeteries and
  lawns on a 7 m grid, snapped to the 2017 mesh canopy tops and as tall as the canopy (the 2026 photo
  is from April with bare trees, so it can't show canopies). Street lamps, benches.
- Water = city sea areas + other water areas + OSM water + canals (see `DIG_CANALS`).
- Bridges: `scripts/bridges.py` (deck profile from DEM/mesh/profile, railings, piers, trusses,
  cable-stayed pylons; Santasilta and Laivapojansilta towers measured from the 2026 photo).

## Server
World `jatkasaari`: creative, peaceful, PvP off, no mobs, noon and clear weather frozen, its own
inventory (not in the `default` group). Void flat generator outside the regions; ChunkyBorder rectangle
and BlueMap render-mask on the data box. `/mvtp jatkasaari` is allowed for the LuckPerms `default` group.
`deploy.sh` refuses if anyone is in the world or CoreProtect has player changes there since the last deploy
(`out/last_deploy_jatkasaari`; `FORCE=1` overrides the CoreProtect check only); after Chunky finishes run `sh deploy.sh after-chunky`.
Details: `../SERVER-SETUP.md` §3.

## Review (2026-12-16) and known weak spots
Built: 12 tiles, 35 regions (141 MB), 1,646 register buildings (about 80 % shaped from the 2017 mesh,
the rest storey prisms), OSM trees plus park/wood trees from the mesh canopy, 28 bridges (the log's
per-tile counts include the margins, so they double-count). Fixed during review:
- St John's Church (register: `Kirkko`, 2 storeys) failed the storey plausibility test and became a 7 m
  box; churches/halls/low old buildings now trust the mesh, and spires survive the roof median filter.
- Inner steps of pitched tin roofs were painted with facade colours (white streaks); now roof colour.
- April 2026 photo has bare trees, so park trees come from the 2017 mesh canopy instead.
- `render_top.png` showed slabs magenta (preview only); colours now from `blocks.block_rgb`.

Weak spots:
- Pitched roofs are voxel terraces from the mesh (no stairs/slabs); spire colours are blotchy.
- Buildings since 2017 (south Jätkäsaari, Hernesaari, some infill) are flat storey prisms.
- Park trees reflect 2017; trees felled or planted since then are wrong. Street trees not in OSM are missing.
- Hills are 1-block terraces; rocky slopes become small cliffs; a door on an uphill wall can open into a notch.
- Metro (Ruoholahti) and service tunnels are not carved; tunnel ways are simply skipped.
- Hietalahti shipyard: halls and quays are there, ships and cranes are not; the dry dock is plain ground.
- Interiors are empty floors with a ladder; no stairwells or rooms yet.
- `scripts/bridges.py` is a snapshot of the pilot's from 16 Dec 15:03, before the pilot session's
  photo-measured truss work (`apply_photo_trusses`, `landmarks.py`). Port it here when that work is done.
- Overpass: `z.overpass-api.de` was "at capacity" on 2026-12-16; the OSM data came through the
  `maps.mail.ru` Overpass mirror (data timestamp 2026-12-16).
