# Helsinki underground: research notes

Feature `underground`. It carves Helsinki's public tunnels and rock caverns inside the world box
(x 0–4599, z −1500–2299) out of the solid ground below the plain map.

- Plan positions come from OpenStreetMap (`data/raw/osm.json`). `make_data.py` turns them into `tunnels.json`.
- Depths and sizes come from the published sources below.
- Heights use block y = 62 + N2000 height in metres.
- Some sources give "below sea level" in the older N60 system. N60 and N2000 differ by about 0.3 m in Helsinki, which is less than one block, so they are used as they are.

Downloaded source files are in `data/raw/underground/` (not in git):
- `metro/`: HKL, HSL and city PDFs.
- `other/`: KEHU, Kluuvi, master-plan and shelter documents.
- The city WFS underground-plan index (`Kaavahakemisto_alue_maanalainenkaava_*`).

**Not used anywhere:** non-public spaces, defence sites, and the insides of civil-defence shelters.

## Built objects

| Object | Plan position (source) | Depth / level used | Size used | Source of depth and size | Guess? |
|---|---|---|---|---|---|
| **Metro line**, Länsimetro west of Ruoholahti (2 tubes) | OSM ways 373890219, 384381070 (`railway=subway`, `tunnel=yes`, `layer=-4`) | rail −30 m at the box edge (x 0), rising to Ruoholahti | one 6 m tube per track, 6 m clear | Tunnel 3/2011: "2 parallel … rock tunnels"; tube 36–42 m² (Metrostav) | **guess**: the depth under Lauttasaarensalmi is not published. The line descends toward the strait, deepest point −57 m somewhere (fi.wikipedia Länsimetro), minimum rock cover under sea 7 m (city geotechnical publication 94) |
| **Metro line** Ruoholahti – Kamppi – Rautatientori – Helsingin yliopisto – Hakaniemi | OSM 1302542786/7, 35744552, 122595259, 320761265 | interpolated by chainage between the station platforms and one control point: rail −28 m under Pitkäsilta | one 6 m tube per OSM track; where the tracks run close together the tubes merge into one double-track tunnel | Kaupunkiliikenne "Metro tracks and depot": track 28 m below sea level under Pitkäsilta; fi.wikipedia Helsingin metro: "mostly over 20 m deep" | single tube vs two tubes not published: the model follows the OSM track spacing; cross-section **guess** |
| Turnback, storage and crossover tracks (Ruoholahti west, the Kamppi storage tunnels, Kamppi turnback) | OSM `service=spur/crossover` subway ways | level of the nearest main track point | same tube | OSM; Kamppi turnback in use since 2016 (fi/en.wikipedia Kamppi) | level **guess** |
| **Ruoholahti** station | OSM platform areas 132880861, 559501548 | platform top −21.8 (y 40): "26 m deep" below the ground (+4.2 at the platform centroid) | 135 m island platform as mapped; vault 9 m | fi.wikipedia Ruoholahden metroasema: "26 metrin syvyydessä"; three 67 m escalators | vault height **guess** |
| **Kamppi** station | OSM platform edges 28931419, 300319780 | platform −15 (y 47) | 130 m platform between the mapped edges (OSM gives a ~30 m wide island) | fi.wikipedia Kampin metroasema: "30 m below ground and 15 m below sea level"; deepest station | the unused lower hall (about −30 m) is not built: no plan published |
| **Rautatientori** station | OSM 18378772, 300319781 | platform −22 (y 40) | 135 m island platform | fi.wikipedia Rautatientorin metroasema: "about 27 m below ground and 22 m below sea level"; island platform | — |
| **Helsingin yliopisto** station | OSM 35744431, 560328564 (42 m apart) | platform −22 (y 40) | two 10 m platform halls, one along each track, joined by a concourse where the escalators land | en.wikipedia: 22 m below sea level; fi.wikipedia: "no central platform; the platform area splits clearly in two after the escalators" | hall widths **guess** |
| **Hakaniemi** station (only the south 47 m lie in the box) | OSM 1113145702, 1113145704 | platform −21 (y 41) | as mapped, cut at the box edge z −1500 | fi.wikipedia Hakaniemen metroasema: 23 m below ground, 21 m below sea level (tagged "source needed") | its entrances are north of the box |
| Entrance shafts: Ruoholahti (Itämerenkatu 14), Kamppi B and D, Rautatientori A, Helsingin yliopisto C | OSM `railway=subway_entrance` nodes | street → stairs to a ticket hall 6 m down → 30° escalator shaft onto the platform | 4 m wide | escalator angle is the standard 30°; Ruoholahti escalators 67 m (fi.wikipedia) | ticket-hall depth and shaft routes **guess**: the real ones run inside buildings and passages that are not published as plans |
| **KEHU**, city-centre service tunnel: west ramp, west roundabout, main tunnel to Stockmann, Stockmann loop and branch | OSM 32732949, 34572844, 43997240, 43997238, 1122952689, 29050024, 34573416 | portal at Ruoholahdenkatu (ground), down at 7 % to the level section at −10 (y 52) | 14 m wide (r 6.5) × 7 m | fi.wikipedia Keskustan huoltotunneli: traffic space 12.3 m, height limit 4 m; Rakli/KSV 2012: single rock tunnel B 14 m × H 8 m; max grade 7 % (2019 city study); eastern part "at depths of up to 35 m" (Tunnels & Tunnelling 2008); west roundabout "under Lapinlahdenkatu/Albertinkatu on a level section" (2019 study) | the level −10 is a **guess** (no floor height is published); the Stockmann loop and branch levels are **guesses** (OSM marks them `source=extrapolation`) |
| **Parking cavern off KEHU** (two levels) | OSM parking aisles 1014258370/1, 1014255660, 1014258367; access ways 1014258368/9/5 | lower −10, upper −6 | aisles ± 8 m, 3 m clear per level, pillars every 8 m | 2008 article: a Kamppi parking cavern and a City Center service and parking cavern were built with the tunnel; operator not identified | levels and width **guess** |
| **Kluuvi U-shaped service tunnel** (Kluuvitunneli) | OSM 1321510986/5, 27193233, 1321510987 | portals on Puutarhakatu and Fabianinkatu, down at 8 % to −6 (y 56) | 7 m × 5 m | KYLK 2025 and Yle: entry Puutarhakatu next to Kaisaniemi school, exit Fabianinkatu, narrow with tight corners; Vuorikatu 24 plan: lowest excavation −3.5 for a new link | depth **guess**; kept below −3.5 and above the station |
| **Kamppi long-distance bus terminal** (level −1) | the 35 OSM stop nodes "Kamppi, laituri 1–35" (`level=-1`) | floor 6 m below the ground (y 71) | 137 × 28 m around the stops, 4–5 m clear | fi.wikipedia Kampin keskus: "about 6 m below ground", about 14 × 125 m, 35 platforms, opened 2005 | the outline is a rectangle around the mapped stops, larger than the published 14 m |
| Kamppi terminal bus ramp from Antinkatu | OSM 88551602 (`layer=-1`) | street → terminal floor | 8 m | OSM | — |
| **Mallaskatu tunnel** (cut and cover, 1969) | OSM 15103559 | floor +4.0 at the south portal (Hietalahdenranta), +7.0 at the north (Uudenmaankatu) | 9 m × 5 m | 2019 city study: 9 m wide, 4.7 m high, about 190 m, portals +4.0 / +7.0 | — |
| **Suomenlinna service tunnel** (utility and emergency tunnel, 1980s) | OSM 24428545 | portal at Kaivopuisto (Uunisaari pier), 10 % down to −18 (y 44) under the sea, up at 14 % to the Länsi-Mustasaari portal | 4 × 4 m (15 m²), district heat, water and cable runs along the walls | Sitowise: 1,300 m, about 15 m², carries district heat, electricity, water, sewer; emergency vehicles | depth and grades **guess** (not published). Kept at least 3 blocks under the world seabed |
| **Kaisantunneli** pedestrian and cycle tunnel (2024) | OSM 753384651 | floor −1.5: "at its lowest 6 m below platform level" (railway platforms about +4.5) | 8 m wide, 4 m clear; cycle lane on one side | fi.wikipedia Kaisantunneli: 220 m, 8 m wide | ends ramp up at 12 %; the real ramps and stairs are not published in detail (**guess**) |

## Researched and left out

| Object | Why left out |
|---|---|
| Asematunneli, Kompassitaso, Hansatunneli, Forum–Kamppi passage, Opintoputki | Mostly basement corridors inside buildings (OSM `highway=corridor`, levels −1/−2). No depth published. Building them would mean cutting into register buildings. |
| Kamppi metro lower hall (1970s, about −30 m) | No published plan or size |
| KEHU east of Stockmann (under Aleksanterinkatu to the east roundabout and the Kluuvi tunnel), Mikonkatu branch | Not mapped in OSM and no published route. Left out rather than invented. So the Kluuvi tunnel is not joined to the main KEHU. |
| P-Kluuvi (600 places), P-CityForum, P-Simonkenttä, P-Kamppi (under the bus terminal), P-Eliel, Stockmann parking | Capacities and entrances are published, but no outlines or levels |
| Katajanokka rock car park (plan 12333; permit 2020) | Not confirmed as built |
| Hakaniemi market-square car park | Plan only; also at or beyond the box edge |
| Helen utility tunnels (Kamppi–Erottaja–Kruununhaka, Salmisaari–Kamppi–Ruskeasuo), district-cooling tunnels, Esplanadi heat-pump cavern | Exist and run at −10 to −30 m (geotechnical publication 91/2007), but no routes are published |
| Salmisaari coal silos (40 m wide, 70 m high, deepest tunnel 123 m below sea "roughly at Kaapelitehdas") | Positions not published |
| Sewer outfall tunnel through the Kluuvi fault zone (1982) | Route not published |
| Public civil-defence shelters (Erottaja, Kamppi-Forum, Kaisaniemi-Kluuvi, metro station shelters, Johanneksen puisto, Tähtitorni, Jätkäsaari Rokkiparkki and others) | The city publishes points and addresses only. Their insides are not public, so they are not modelled. |
| Itämerensola, Tammasaarenlaituri and similar short underpasses | Shallow underpasses already open in the terrain model. Not rock tunnels. |
| Mariantunneli | Proposed only |

## Guesses in one place

- **Länsimetro rail level at x 0:** −30 m.
- **Metro tubes:** cross-section 6 m wide and 6 m clear, one tube per track. The metro line between stations is a straight interpolation of levels by chainage.
- **Station vault height:** 9 m.
- **Station platforms:**
  - Platform height above the rail: 1 block.
  - Everything in a cavern more than 1.7 m from a track is at platform height. This gives narrow escape ledges outside the tracks.
- **Entrance shafts:** ticket-hall level 6 m under the street, escalator shafts at 30°. The routes are straight lines from the entrance to the platform end.
- **KEHU:** level −10, parking levels −10 and −6, Stockmann branch rising 5 m.
- **Kluuvi tunnel:** −6, with 8 % portal ramps.
- **Suomenlinna tunnel:** −18 under the sea; portal grades 10 % and 14 %.
- **Kaisantunneli:** end ramps at 12 %.

## Notes on the plan data

- OSM puts the Kamppi and Rautatientori platform edges 26–30 m apart. The model follows that, so those islands are wide.
- The Helsingin yliopisto platform edges are 42 m apart. That matches the fi.wikipedia description of a split platform.
- The OSM Hakaniemi platform areas overlap the mapped tracks. The station is built as the hull of both, minus the track clearances.
- The Ruoholahti platform areas are about 27 m wide in OSM.

## Entrances, buildings and water

- **Entrance nodes on building walls:** the OSM entrance nodes for Ruoholahti (Itämerenkatu 14), Kamppi B, Kamppi D and Rautatientori A sit on the walls of the buildings that hold the real entrances.
  - The stairs open to the sky outside the footprint, and for at most 5 steps (until the floor is 5 blocks down) inside it.
  - After that the building keeps its ground and the shaft runs under it.
  - Helsingin yliopisto C opens in the street.
- **Kamppi bus ramp:** it opens only outside buildings and runs covered under the Kamppi centre.
- **Bus terminal hall:**
  - It has 1–2 blocks of cover under the Kamppi centre, which matches the real terminal: it sits directly under the building.
  - A small water area in the map (x 1827–1842, z −433 to −425) lies next to the hall. Within 2 blocks of it the hall is left solid, a cut-out of about 160 cells.
- **Under the sea:** the metro and the Suomenlinna tunnel stay at y 49 or lower wherever the water is less than 3 cells away. That leaves y 50–51 solid and y 52 as seabed.
