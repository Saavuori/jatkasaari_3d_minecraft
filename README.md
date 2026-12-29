# Helsinki in Minecraft

**[▶ Project page with a live 3D view of the world](https://saavuori.github.io/jatkasaari_3d_minecraft/)**: fly over Jätkäsaari in your browser.

A 1:1 Minecraft Java world of central Helsinki, built automatically from the City of Helsinki's open data.
Every block is one metre. The world covers 7.8 × 4.2 km, from Lauttasaari and Jätkäsaari through the city centre to
Katajanokka, and every building stands where it stands in reality, at its real height.

Jätkäsaari is still being built in 2026: much of it is building sites in the aerial photos. In this world it
is **finished as the city has planned it**. The blocks, parks, schools and shores come from the zoning plans,
park plans and sales brochures. You can walk around the district years before it is built.

![Jätkäsaari, finished as planned, seen from the south-west](docs/images/view_hero.jpg)

> **New: [Helsinki 3D](helsinki3d/README.md)**, a realistic 3D Helsinki in the browser with live trams, buses, trains and ships, built on
> this project's data.

## Today and as planned

Left: the city's aerial photo from April 2026. The south and west of Jätkäsaari are still sand and building
sites. Right: the same area in the Minecraft world, built to the zoning plans.

![Aerial photo 2026 next to the Minecraft world](docs/images/jatkasaari_2026_vs_future.jpg)

![Hand-made features in Jätkäsaari](docs/images/jatkasaari_features_map.jpg)

**Orange boxes** are areas that are planned or under construction in 2026. They are built from the plans:
- **Saukonnokanallas:** the small-boat basin with its piers, the sand island and the dog park.
- **Melkinlaituri:** the comprehensive school and daycare.
- **Aruba and Atolli:** the Hitas housing blocks.
- **Ahdinranta:** the beach, the shore park and Valtamerilaituri, built from the city's park plan.

The rest of planned Jätkäsaari also comes from the zoning plans: every block, courtyard and street.

**Yellow boxes** are hand-made models of places that already exist.

## The whole area

![The whole world from above](docs/images/overview_map.jpg)

The rest of the city is made automatically:
- **Buildings:** shapes and wall colours come from the city's 3D mesh; storeys and facade materials come from the building register.
- **Ground:** heights come from the 2021 elevation model; ground and roof colours come from the 2026 aerial photo.
- **Streets, parks, trees and lamps** come from OpenStreetMap.

The hand-made features sit on top of that.

## Gallery

| | |
|---|---|
| ![Saukonnokanallas, Melkinlaituri and the western shore](docs/images/view_melkinlaituri.jpg) | ![Saukonpaadenpuisto](docs/images/view_saukonpaa.jpg) |
| **Western Jätkäsaari, as planned:** Saukonnokanallas, the Melkinlaituri school and the shore park | **Saukonpaadenpuisto:** the 2021 park on the tip of Saukonpaasi |
| ![Ahdinranta](docs/images/view_ahdin.jpg) | ![Saukonnokanallas](docs/images/view_basin.jpg) |
| **Ahdinranta, as planned:** the beach and shore park of Ahdinallas | **Saukonnokanallas, as planned:** the boat basin and the dog park |
| ![Melkinlaituri school](docs/images/view_school.jpg) | ![Hitas blocks](docs/images/view_hitas.jpg) |
| **Melkinlaituri school and daycare, as planned** | **Aruba, Atolli and Naurunkatu 1:** housing blocks, from their floor plans |
| ![Kuplahalli and Bunkkeri](docs/images/view_kupla_bunkkeri.jpg) | ![L3 Makasiini](docs/images/view_l3.jpg) |
| **Kuplahalli and Bunkkeri:** the sports dome and the swimming and sports centre | **L3 Makasiini:** Lars Sonck's 1924 harbour warehouse |
| ![Victoria I](docs/images/view_victoria.jpg) | ![SkyWheel](docs/images/view_skywheel.jpg) |
| **Victoria I** at West Terminal 2 | **SkyWheel and Allas Sea Pool** in Katajanokka |

The pictures come from the built world files, with `scripts/render_view.py`.

## Put the world on your own server

You need Minecraft Java **1.21 or newer**. The chunks are written in the 1.21 format, and newer versions
upgrade them when they load.

The world is a set of region files (`r.X.Z.mca`, 72 files, about 290 MB). Get them by building the world
(see *Build it yourself*). The files end up in `out/region/`.

Wherever you put the world, use a **void (empty) world** for it: anything outside the 7.8 × 4.2 km box would
otherwise be generated as normal terrain next to the city.

### Single player
1. Create a new world: *Creative*, *World type: Superflat*, then *Customize → Presets* and choose
   **The Void**. Leave *Generate structures* off.
2. Open the world once, then quit it.
3. Copy all the `r.*.mca` files into `saves/<your world>/region/`, replacing the files there.
4. Open the world and teleport to Hyväntoivonpuisto in the middle of Jätkäsaari: `/tp @s 829 72 979`.

### Paper or Spigot server with Multiverse
1. Create a void world:
   ```
   mv create jatkasaari normal --world-type flat --no-structures --generator-settings {"layers":[{"block":"minecraft:air","height":1}],"biome":"minecraft:plains"}
   ```
2. Unload it with `mv unload jatkasaari`.
3. Copy the `r.*.mca` files into `world/dimensions/minecraft/jatkasaari/region/`. Make sure the server user owns them.
4. Load it again with `mv load jatkasaari`, then join with `/mvtp jatkasaari`.

Recommended settings: creative mode, peaceful, no mob spawning, and fixed time and weather. `deploy.sh`
shows the exact commands.

The world has no entities. `sh summon_animals.sh` adds the park's rabbits, bees and dogs.

### Automatic deploy to a Docker server

`deploy.sh` copies the region files over SSH into an
[itzg/minecraft-server](https://github.com/itzg/docker-minecraft-server) container running Paper with
Multiverse. It then configures the world, pre-loads it with Chunky, and writes a BlueMap map for it.

1. Copy `server.env.example` to `server.env`.
2. Fill in your settings: SSH host, container name, data folder and file owner.
3. Run:

```sh
sh deploy.sh            # first time: creates the world and copies every region
sh deploy.sh --changed  # later: only the regions that changed since the last deploy
sh deploy.sh --dry-run  # show what would be copied
sh deploy.sh after-chunky   # when Chunky has finished: restore its config and re-render BlueMap
sh spotcheck.sh         # check a list of known blocks on the live server (spotchecks_jatkasaari.txt)
```

`deploy.sh` refuses to replace the world if a player is in it. With CoreProtect installed, it also refuses
if players have built there since the last deploy; `FORCE=1` skips that check.

Plugins used: Multiverse-Core and Multiverse-Inventories, Chunky and ChunkyBorder, BlueMap, LuckPerms,
EssentialsX and CoreProtect. The script expects all of them; edit it to leave one out.

## Build it yourself

You need Python 3.13 and about 7 GB of disk for the downloads. Building the whole area takes about
30 minutes.

```sh
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # on Linux/macOS: .venv/bin/pip

.venv/Scripts/python scripts/fetch_data.py         # download the open data for the box in scripts/config.py
.venv/Scripts/python scripts/preview.py            # 1 m aerial photo mosaic
.venv/Scripts/python scripts/mesh2024.py           # city 3D mesh 2024 -> coloured 1 m voxels (1.6 GB of tiles)
.venv/Scripts/python scripts/build.py              # every tile -> out/region/*.mca
.venv/Scripts/python scripts/build.py --changed    # later: only tiles whose code, data or features changed
.venv/Scripts/python scripts/render_view.py 0 1050 1000 1900 view.png   # 3D picture of a box (x0 z0 x1 z1)
.venv/Scripts/python scripts/export_web.py         # world files for the 3D view on the project page (docs/)
```

Pictures for checking the build are written to `data/work/`:
- `render_top.png`: the whole world from above;
- `features_report.json`: the box each feature wrote;
- `bridges_side.png`: every bridge from the side.

On Windows, run the shell scripts in Git Bash.

### Coordinates

The world uses the Helsinki map grid, EPSG:3879:

- x = E − 25494400
- z = 6672500 − N
- y = 62 + height above sea level in metres. The sea surface is at y 62.

The data box is x −3200…4599 and z −1500…2699 (Lauttasaari has negative x). To find a real place, read its coordinates in
[kartta.hel.fi](https://kartta.hel.fi) and convert them.

### Growing the world

1. Widen the box in `scripts/config.py` (`E_MIN … N_MAX`, in multiples of 100 m). Areas west or north of
   Jätkäsaari get negative x or z, which is fine.
2. Run `fetch_data.py --force wfs dem osm`, then the steps above.
3. Update `X0 X1 Z0 Z1` in `deploy.sh`.

The world is built in tiles of 2 × 2 regions (1024 m), each with a 192 m margin, so memory use stays the same
however large the box gets. Anything that crosses a tile edge comes out the same in both tiles.

## Data

All City of Helsinki data is CC BY 4.0. OpenStreetMap data is © OpenStreetMap contributors, ODbL.

| Data | Source | Used for |
|---|---|---|
| 3D reality mesh 2024, 3D Tiles | City of Helsinki (kartta.hel.fi/3d) | building shapes and wall colours, tree canopies |
| Building register (`Rakennukset_alue_rekisteritiedot`) | kartta.hel.fi WFS | footprints, storeys, use, facade material, year built |
| Elevation model 2021, 1 m | kartta.hel.fi WCS `Korkeusmalli_2021_1m` | ground height |
| Aerial photo, April 2026 | kartta.hel.fi WMS `Ortoilmakuva_2026_5cm` | ground and roof colours |
| Sea and water areas | kartta.hel.fi WFS | sea, ponds |
| OpenStreetMap | Overpass API | streets, tram lines, parks, entrances, trees, lamps, benches, bridges |
| Zoning plans, park plans, building permits and sales brochures | City of Helsinki and the builders, per feature | the hand-made features: each `features/<id>/research.md` lists its sources |

`fetch_data.py` downloads everything except the per-feature documents. Third-party photos and plan PDFs are
used only as references while modelling and are not in this repository.

## How it is made

**Buildings**
- A building that is in the 2024 mesh gets its roof heights and wall colours from the mesh, column by column.
  Church spires and towers keep their mesh height. Buildings finished in 2017 or later take their wall colour
  from the register instead, because the mesh makes their new facades grey and streaky.
- A building newer than the mesh is a block as tall as its storeys in the register. Its facade comes from the
  register's material code; plastered pre-1940 buildings get the plaster colours of their time.
- Every building gets:
  - its roof colour from the 2026 aerial photo;
  - floor slabs, ceiling lights and a window grid;
  - doors at the entrances in OpenStreetMap;
  - a ladder between floors.

**Ground and water**
- Ground height comes from the 2021 elevation model.
- The surface starts as aerial-photo colours matched to blocks. Parks, rock, beaches, pitches and pavements
  from OpenStreetMap go on top, then streets at their mapped width.
- Water comes from the city's sea and water areas.

**Trees and bridges**
- Trees come from OpenStreetMap and from the mesh canopy. Their height matches the 2024 summer canopy, because the
  April 2026 photo shows bare trees.
- Bridges are modelled with:
  - deck profiles;
  - railings and piers;
  - trusses;
  - cable-stayed pylons.

**Features**
- Each hand-made place has its own folder under `features/`. In it are:
  - the code that builds it;
  - `research.md` with its sources;
  - a check that renders `review.png`.
- `docs/PIPELINE.md` explains how to add or improve one. Several people or agents can work on different
  features at the same time.
- `features/QUEUE.md` lists the work done and the work still open.

## Known limitations

- Pitched roofs are terraces of blocks; there are no stairs or slabs on roofs.
- Buildings finished after 2024 outside the hand-made features are simple storey blocks.
- Park trees reflect 2024. Street trees missing from OpenStreetMap are missing here too.
- Hills are 1-block terraces, and rocky slopes become small cliffs.
- Tunnels (feature `underground`) follow OpenStreetMap lines; depths that are not published (KEHU, Kluuvi, the Suomenlinna service tunnel, the west end of the metro) are estimates. Utility tunnels, shelters and car-park caverns without public plans are left out.
- Hietalahti shipyard has its halls and quays, but no ships or cranes.
- Ordinary buildings have empty floors inside. Only some features have rooms.
- Planned areas follow the plans as published in 2026. What is finally built will differ in details.

## About

This is a hobby project. The world runs on the author's own Paper server on a home NAS, under Docker; that
is what `deploy.sh` was written for. The code and the hand-made features were written with Claude Code.

Contributions are welcome: new features, fixes to places you know, or a wider area. Open an issue or a pull
request.
