# Helsinki 3D

Helsinki in the browser, as it stands and as it moves right now. The buildings are the city's own photographed 3D model.
The trams, buses, metro trains, trains, ferries and ships are where their own transmitters say they are.

![South Harbour on a June evening](docs/day.jpg)
![The same view on a December afternoon](docs/dusk.jpg)

It grew out of the [Minecraft Jätkäsaari](../README.md) in this repository and uses its plan data, sources and coordinate work.

## Run it

Node 22 and Python 3.11 or newer.

```sh
cd helsinki3d
npm install
pip install -r pipeline/requirements.txt
npm run areas          # builds public/world from areas/ and data/, about 15 s, offline
npm run dev            # http://localhost:5173
```

No keys or accounts are needed. `npm test` runs the viewer's tests, `python -m unittest discover -s tests/pipeline` the
pipeline's, and `npm run e2e` starts the built page in a browser.

**Something changed in the city? → [docs/UPDATING.md](docs/UPDATING.md)**
Publishing and the automatic checks → [docs/DEPLOY.md](docs/DEPLOY.md)

## What you see

| Layer | Source | Newest |
|---|---|---|
| Buildings, trees, streets | City of Helsinki reality mesh | 2024 |
| Buildings finished since | city building register, modelled by code (223) | weekly |
| Jätkäsaari as planned | zoning plans, builders' drawings; can be switched off | 2026 |
| Uunisaari | the city's new scan | 2026 |
| Ground where the mesh is cut | elevation model 2021, aerial photo 2026 | |
| Light | the sun's real position; 71,000 registered street lamps after dark | now |
| Weather | FMI, Kaisaniemi: clouds, wind on the waves, rain, snow, haze | 10 min |

## Live

| | Source | How often |
|---|---|---|
| Trams, buses, metro, commuter trains, ferries | HSL high-frequency positioning, MQTT | 1 s |
| Ships | Fintraffic Digitraffic marine (AIS), MQTT | seconds; minutes when moored |
| Long-distance trains | Fintraffic Digitraffic rail, MQTT | about 15 s |

The browser connects to them directly; there is no server in between. **Nothing is simulated.** Between two messages a
vehicle goes on at its last reported speed for a few seconds (`RULES` in `src/live/fleet.ts`), then it stops, and when
its source stays silent it disappears. Trams and the metro are held on their mapped rails, unless they report
from more than 30 m away, as on a diversion. Click one for its line, delay and the age of its position, and follow it.

The time slider changes only the light. The traffic is always this moment's.

What the data does not have: private cars, people, aircraft, and the metro's exact position in the tunnel (west of
Kalasatama only a marker is shown).

## How it fits together

```
config/world.json     addresses of the city's data, bounds, origin
areas/                what is newer than the mesh, one folder per place      <- you edit this
data/                 lamps, heights, shoreline, tracks, bridges             <- refresh scripts write this
pipeline/             build_areas.py (offline) and refresh_*.py (open APIs)
public/world/         built, not in git
src/world/            mesh, areas, terrain, water, light
src/live/             one adapter per source -> Fix -> Fleet -> 3D models
src/ui/               the panel
```

A new live source is one class with `start` and `stop` that calls `onFix` with positions (`src/live/types.ts`), added to
the list `feeds` in `src/main.ts`.

Address: `#lat,lon,height,heading,pitch` is the view. `?time=2026-12-24T17:00` sets the light, `?detail=low|medium|high`
the detail, `?live=0` turns the feeds off, `?ui=0` hides the panel, `?drafts` shows unfinished areas.

## Limits

- The mesh is photographed from the air: walls and what is under trees are soft at street level.
- Things that moved or stood there in 2024 (parked cars, people) are in the mesh. The big ships at the quays have been cut out.
- Modelled buildings have the right place, size and storeys; their facades are generated.
- Vehicle models are simple, and trams and trains always have the usual length of their type.
- The mesh comes from the city's server while you look. It needs WebGL 2 and a reasonable connection.

## Credits

City of Helsinki (3D mesh, elevation model, aerial photo, registers, plans), HSL (positions, timetables),
Fintraffic / digitraffic.fi (ships, trains), Finnish Meteorological Institute (weather): all
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Drawn with [CesiumJS](https://cesium.com/platform/cesiumjs/).
