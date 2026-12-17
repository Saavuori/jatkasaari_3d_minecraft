# Parliament House (Eduskuntatalo), Mannerheimintie 30

J. S. Sirén (firm Borg–Sirén–Åberg won the 1924 competition), built 1926–1931, Nordic 1920s classicism. Renovated
2007–2017 (main building spring 2015 – August 2017: new roof, building services, restored stairs and courtyard
facades, new underground spaces). The model shows the building as it stands in 2026.

All web sources were read on 2026-12-17. Downloads are in `data/raw/eduskuntatalo/` (shared, gitignored);
comparison images with third-party pictures are in `sources/` (gitignored). Nothing third-party is committed.

## Sources

**Building register** (Helsinki, `data/raw/Rakennukset_alue_rekisteritiedot.json`): building 1031902037
(id 739664), Mannerheimintie 30, completed 1931, 5 storeys (Wikipedia says 6), kerrosala 28,957 m², volume
195,200 m³, plot 091-013-0400-0002. The polygon (7,233 m²) covers the main block, the two low side wings and the
two small pavilions beside the steps. Its 8 holes are the 4 light courts of the main block and the 4 sunken courts
of the wings; the model uses them as they are.

The same plot holds the curved C building of the 1978 extension (register 1031902059, "Eduskuntakatu 4",
behind the main building). The Little Parliament (Arkadiankatu 3, 2004) is on another plot across Arkadiankatu,
Pohjoinen Rautatiekatu 9 also on another plot. **These stay generic** (see "Not built").

**Plan:** 2nd floor ("II kerros"), Sirén's drawing as published, Wikimedia Commons
[Eduskuntatalon_toinen_kerros.jpg](https://commons.wikimedia.org/wiki/File:Eduskuntatalon_toinen_kerros.jpg).
No scale bar; scaled so that the main block is the register's 77.4 m long (19.6 px/m), which makes the depth
58 m against the register's 58.7 m. It gives the session hall, the speaker's place, the seat arcs, the Hall of
State (coffered hall behind the colonnade, 3 × 11 bays), the 14 columns, the 4 light courts, the corridors, the
café along the south facade, and stairs in the four corners and beside the courts.

**Wikipedia:**
- fi: [Eduskuntatalo](https://fi.wikipedia.org/wiki/Eduskuntatalo) — 25 m high, 6 floors; 14 columns to
  the 4th floor, capitals by Gunnar Finne; attic with round windows at the 5th floor; wing buildings with tall
  arched windows on both sides of the wide steps; reddish-grey granite from Kalvola (Taljala, shaped in
  Hämeenlinna); session hall cylindrical, **25 m across and 24 m high**, dome with a lantern-type roof window,
  Corinthian columns, between four wings and four courts; wings: east Hall of State, south café, west speaker's
  rooms, north government; main lobby on the 1st floor with marble stairs at both ends; 1978 extension by
  Pitkänen–Laiho–Raunio (A and B wings, curved C building); Little Parliament 2004.
- en: [Parliament House, Helsinki](https://en.wikipedia.org/wiki/Parliament_House,_Helsinki) — Hall of State on
  the 2nd floor; galleries for the public, press and diplomats; white marble stairs and paternoster lifts to the
  5th floor; statues by Wäinö Aaltonen in the hall.

**Parliament publications:** art brochure
([Eduskunta_Taide-esite_SUOMI_web.pdf](https://www.eduskunta.fi/FI/naineduskuntatoimii/esitemateriaalit/Documents/Eduskunta_Taide-esite_SUOMI_web.pdf)):
domed session hall on the 2nd floor; Sirén designed the lights and furniture. Building page
[eduskunta.fi … eduskunnan_talot_ja_taide](https://eduskunta.fi/EN/naineduskuntatoimii/eduskunnan_talot_ja_taide/Pages/default.aspx).

**Photos (Wikimedia Commons, category [Parliament House, Helsinki](https://commons.wikimedia.org/wiki/Category:Parliament_House,_Helsinki)):**
- `Eduskuntatalo_2_2020-03-23.jpg` — drone, straight at the front: colonnade, 16 round windows, steps with a
  landing, the pavilions, the wings with arched windows and two sunken courts each, the lantern drum.
- `Finnish_Parliament_in_September_2024.jpg` — from the south-east: column proportions, south facade.
- `Parliament_House,_side_view.jpg` — north-east: north wing arcade, tall stair window, flagpole.
- `Parliament_house_from_tower_of_National_Museum.jpg` — the north facade: window rows, tall end windows.
- `Roof_of_Parliament_of_Finland.jpg` — the roof: glazed drum with a flat cap, skylights.
- `Eduskunta_istuntosali.jpg` — the hall: speaker's wall with 5 gilded statues in niches, Corinthian columns with
  gilded capitals round the gallery, blue-grey panelled lower wall, walnut furniture, yellow lit dome.
- `Eduskuntalo_210819_04.jpg` — the Hall of State: tall arched windows, marble floor with white bands,
  chandeliers. `Eduskuntalo_210819_03.jpg` (marble stair), `Eduskuntatalon_kapiteelit.jpg` (capitals).

**Pipeline data:** 2026 orthophoto (`data/work/ortho_1m.png`), 2024 reality mesh (`data/work/mesh2024_vox.npz`).

## Frame and measurements

u = metres along the long axis from the north end of the register polygon (to the south), v = metres from the
back (west) face toward Mannerheimintie (east). Origin world (1829.58, −858.14); the axis lies 17.2° east of
north. yg = the podium / west terrace top block.

| item | value | from |
|---|---|---|
| main block | u 31.8–109.2, v 0–58.7 (77.4 × 58.7 m) | register + mesh (measured) |
| wings + pavilions | register polygon, terrace roof at yg | register, mesh (measured) |
| courts | 4 + 4 register holes | register (measured) |
| terrace / podium | +18 m N2000 → y 81 (yg) | mesh + terrain (measured) |
| forecourt | +11 m → y 74 (yg − 7) | mesh (measured) |
| main roof | +44 m → y 107 (yg + 26), parapet y 108 | mesh (measured) |
| inner block roof round the hall | +37 m → y 100 (yg + 19), rising to the drum | mesh (measured) |
| lantern drum | radius 5.6 m, top +47 m → y 110 | mesh (measured) |
| steps | podium to v 60.5, flight to v 69 (−4), landing to v 73, flight to v 78.5 (−7) | mesh profile (measured) |
| 14 columns | axes 3.33 m apart, symmetric about u 70.5, at v 57.4 | plan (measured) |
| column height | shaft to yg + 11, capital to yg + 13, entablature from yg + 14 | photo proportions (estimate) |
| session hall | centre u 70.5, v 29.0, radius 12.5 m | plan + mesh lantern (measured), Wikipedia 25 m |
| speaker's place | west side of the hall, v 16.4–19.5 | plan (measured) |
| Hall of State | u 50.8–90.2, v 44.5–56, floor yg + 6, ceiling yg + 14 | plan (measured), height guessed |
| main lobby | behind the colonnade, floor yg, 5 m high | Wikipedia (1st floor), extent guessed |
| corner stair halls | 4, 7.5 × 8.5 m | plan positions (measured), shape simplified |
| floors | yg + 0, 6, 10, 14, 18, 22; roof 26 | guess fitted to 6 floors in 26 m and the window rows |

**Heights vs mesh** (compare_heights.png): over the footprint |model − mesh| median 1 m; the 90th percentile
(8 m) comes from the court openings (the mesh does not see down the narrow wells) and trees in the mesh.

## What is a guess

- Storey heights and window rows (6 floors fitted into the 26 m between podium and roof; the real ones differ).
- Column proportions (from photos: about 14 m to the top of the capital); capitals are a calcite bell under a
  granite abacus, not Finne's carving.
- The session hall's vertical section: floor at yg + 6, lower wall to + 9, gallery at + 10, columns to + 18,
  dome from + 19 to + 22, lantern to + 27. The hall is about 21 m high inside (Wikipedia: 24 m).
- Seat layout: arcs round the speaker every 2 m (desk row + chair row), aisles at 0° and ± 40°; 195 chairs (200
  members; the plan's arcs are denser than 1 m blocks allow). Three shallow tiers.
- Generic office floors: rooms along the facades on a 4 m grid, corridor 7.5–10 m in, inner rooms to the courts.
  No security spaces are modelled; the plan's oval stairs, lifts, paternosters and toilets are left out.
- The café (south facade, 2nd floor) as an open room; the lobby pillars; the chandeliers.
- Courts: open from the 2nd-floor level (yg + 6) with a glass floor; the wing courts at forecourt level.
- Flagpoles: two on the wing terraces beside the main block (photos show a pole north-east; positions guessed).
- Basement: solid, except passages from the front stair halls to the wings, which are one tall storey
  (forecourt level to the terrace) with arched windows to the forecourt.
- Granite: `white_terracotta` (pinkish beige) with 6 % `diorite` and 2 % `polished_granite` per block; plinth
  and the wall behind the columns `polished_granite`; steps and podium `smooth_quartz`. Roof `smooth_stone`.

## Not built

- The 1978 extension (C building behind, A/B wings), the D building, the Little Parliament and the tunnels: on
  other register entries/plots or not documented enough here; they stay as the generic buildings.
- The Svinhufvud and Ståhlberg statues and the lawn in front of the forecourt (outside the site).
- Real interiors of offices; the underground spaces of the 2007–2017 renovation.
