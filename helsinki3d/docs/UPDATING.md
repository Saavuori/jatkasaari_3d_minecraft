# Updating an area

Everything that is newer than the city's 2024 mesh lives in `areas/`, one folder per place. To update a place you
change files in its folder. Nothing else.

```
areas/<id>/area.toml          what it is, where the data came from, what it replaces
areas/<id>/*.geojson, *.glb   the data
```

The way is always the same:

1. Change or add files in `areas/<id>/`.
2. `python pipeline/build_areas.py <id>` checks them and builds. Mistakes are explained with the file and feature number.
3. `npm run dev` and look. Drafts show with `?drafts` in the address.
4. Commit, open a pull request. CI checks it; merging to `main` publishes it.

A small change can be made on github.com alone: edit the file, open a pull request, merge when the check is green.

## What is the news?

| You found out that ... | Do this |
|---|---|
| a building is finished | Nothing. The weekly refresh finds it in the city's register and opens a pull request. |
| a plan has changed, or has more detail | [Edit the buildings](#edit-buildings) |
| a new block or area is planned | [Add an area](#add-an-area) |
| there is an exact model of a building | [Use your own model](#your-own-model) |
| the city re-scanned an area | [Add its mesh](#the-city-re-scanned-an-area) |
| there is a new aerial photo | [Change one line](#new-aerial-photo) |
| there is a new mesh of the whole city | [Change the base](#new-base-mesh) |
| a planned block is now built | [Retire the plan](#a-plan-has-been-built) |
| a tram route has changed | Nothing. The weekly refresh does it. |

The workflow **Helsinki 3D · refresh data** also watches the city's own 3D map and photo service, and opens an issue
when something new appears there.

## Edit buildings

Open `areas/<id>/buildings.geojson` in a text editor, [geojson.io](https://geojson.io) or QGIS. One feature is one
building or one part of a building with its own height:

```json
{"type": "Feature",
 "properties": {"id": "20088-3", "floors": 7, "floor_height": 3.1, "ground": 2.8, "facade": "brick_red", "use": "home", "roof": "green"},
 "geometry": {"type": "Polygon", "coordinates": [[[24.9083, 60.1502], [24.9086, 60.1503], ...]]}}
```

| Property | |
|---|---|
| `floors` | storeys, 1–80. Required |
| `ground` | height of the ground, metres above sea level (N2000). Required |
| `id` | anything that stays the same. Windows, tints and balconies are drawn from it, so the building looks alike after every build |
| `floor_height` | metres; 3.1 if left out |
| `height` | the exact height in metres, instead of `floors` × `floor_height` |
| `facade` | `brick_red`, `brick_dark`, `brick_light`, `plaster`, `concrete`, `metal`, `wood`, `glass` |
| `tint` | `[r, g, b]`, 0–1, multiplied on the facade: `[1, 0.9, 0.75]` is warmer |
| `use` | `home` (balconies) or `other` |
| `roof` | `flat`, `green`, `gable` |
| `no_balconies` | `true` to leave them out |

Coordinates are longitude, latitude (WGS84). Then set `updated` and, if it changed, `source` in `area.toml`.

`ground.geojson` holds surfaces (`"surface"`: `asphalt`, `paving`, `gravel`, `grass`, `planting`, `sand`, `play`,
`water`) and `trees.geojson` points with `ground` and `height`.

Two files are written by scripts, so edits by hand are lost at the next run: `new_buildings/buildings.geojson` (weekly)
and `berths/cut.geojson`. To replace one building there with something better, make an area for it with a higher
`order`: the higher one wins where two overlap.

## Add an area

```sh
pip install -r pipeline/requirements-refresh.txt          # once

# start from what the city's register knows about a box (west,south,east,north)
python pipeline/new_area.py pasila_tower --bbox 24.930,60.197,24.935,60.199 --since 2025-01-01

# or from one example building
python pipeline/new_area.py kaivopuisto_plan --title "Kaivopuisto as planned"
```

Both make a draft. When it is ready, set `status` in its `area.toml`: `live` for what exists, `planned` for what does
not yet. The viewer marks planned areas and lets people switch them off. Keep the two apart; an area is one or the other.

`area.toml`:

```toml
title = "Pasila tower"
status = "planned"                # live, planned or draft
order = 60                        # the higher one wins where areas overlap
source = "Who published it"       # shown in the viewer
source_url = "https://..."
updated = "2026-12-28"
note = "Optional; shown in the viewer."

[cut]                             # what to remove from the mesh
from = "buildings"                # buildings, ground, file or none
buffer = 1.5                      # and metres round it
# file = "cut.geojson"            # with from = "file"

[buildings]
file = "buildings.geojson"
[ground]
file = "ground.geojson"
[trees]
file = "trees.geojson"

[view]                            # where "Show" takes the camera
lon = 24.9325
lat = 60.1950
height = 250
heading = 0
pitch = -35
```

Where the mesh is cut, the city's terrain and newest aerial photo show.

## Your own model

```sh
python pipeline/new_area.py olympiastadion_new --model
```

Put the `.glb` in the folder (metres, y up, base at 0) and set `lon`, `lat`, `ground`, `heading` and `scale` under
`[[model]]`. Repeat `[[model]]` for more. Draw what it replaces in `cut.geojson`. Use only models you may publish.

## The city re-scanned an area

The city sometimes flies one place again and adds it to [its 3D map](https://kartta.hel.fi/3d/), as it did with
Uunisaari in 2026. The refresh workflow opens an issue with the address. Then:

```sh
python pipeline/new_area.py kalasatama_2027 --mesh https://kartta.hel.fi/3d/mesh/Kalasatama_2027/tileset.json
```

Look at it with `?drafts` and check two things:

- **Height.** If it floats or sinks, change `height_offset`. The city's sets so far needed −17.6 to −18.
- **Edge.** The outline is worked out roughly from the tiles. If a hole shows at the edge, draw `cut.geojson` smaller.

Then set `status = "live"` and run `python pipeline/check_sources.py --accept`.

## New aerial photo

In `config/world.json`, `base.imagery.layer`, write the new layer's name, for example `avoindata:Ortoilmakuva_2028_5cm`.
Look at a cut area and at the edge of the city: outside its coverage a photo is white, so correct `bounds` if needed.
Then `python pipeline/check_sources.py --accept`.

## New base mesh

1. Change `base.mesh.url` (and `name`) in `config/world.json`.
2. In `areas/new_buildings/area.toml`, set `completed_after` to a little before the mesh was flown.
3. Measure everything against the new mesh:
   ```sh
   python pipeline/refresh_new_buildings.py
   python pipeline/refresh_tracks.py
   python pipeline/refresh_berths.py
   ```
4. Remove re-scanned areas that are older than the new mesh, and planned blocks that are now in it.
5. Build, look round, commit.

## A plan has been built

Delete its features from the planned area (or the whole folder when nothing is left) and make sure its outline is gone
from `cut.geojson` too. If the building is newer than the mesh, the next refresh adds it to `new_buildings`. For
Jätkäsaari, `python pipeline/import_jatkasaari_plan.py` does all this: it skips plots with a finished building. Review the
diff, because it also overwrites edits made by hand.

## If the build complains

| Message | Meaning |
|---|---|
| `coordinates must be lon, lat (WGS84)` | They are swapped, or in the city's EPSG:3879. In QGIS, export as EPSG:4326 |
| `'ground' (metres N2000) is missing` | Read it from the city's map, or from a neighbour in the same file |
| `Self-intersection` | The outline crosses itself. In QGIS: *Fix geometries* |
| `nothing to show` | `area.toml` has none of `[buildings]`, `[ground]`, `[mesh]`, `[[model]]`, `[cut]` |
