# Helsinki Central railway station (Helsingin päärautatieasema), Kaivokatu 1

Eliel Saarinen's station: competition 1904, built 1905–1919 (the railway board building first, finished 1909, and
the main building and tower last, 1919). The model shows the building as it is in December 2026. That includes
the 2001 glass roof over the main platforms, the Scandic hotel (since 2021) in the office wing and the railway board
building, and the Kauppakuja shopping street (since 2003) in the west wing.

All web sources were accessed on 2026-12-16 and 2026-12-17. Downloaded copies are in `data/raw/rautatieasema/` and
crops in `sources/`. Both folders are gitignored and kept as local reference only; no third-party image is committed.

## Sources

**Building register** (Helsinki rakennusrekisteri, id 739621, building 103036759D, "Asemarakennus", Kaivokatu 1):
- footprint polygon with 128 outer points and a courtyard hole of 100 points;
- kokala 66,708 m², kerrosala 46,486 m², 5 storeys, basement 6,256 m², volume 315,974 m³;
- completion date in the register: 1909 (the railway board building's date).

The polygon is saved in world coordinates as `footprint.json` (derived data). Its area is 14,775 m²; the courtyard
is 1,796 m².

**Floor plans and drawings:**
- Museum of Finnish Architecture (MFA), basement plan, CC BY 4.0. https://finna.fi/Record/mfa.a21ce17e-da12-4cff-aab6-d384ec8910d3
  Local copy: `data/raw/rautatieasema/mfa_kellari_pohjapiirros.jpg` (3000×2454, scale 1:1500). Used for the layout
  of the wings, the tower square and the courtyard with its apse.
- 1903 programme plan by Bruno Granholm (public domain): https://commons.wikimedia.org/wiki/File:Helsingin_rautatieasema_-_pohjapiirustus.jpg
- Other MFA records looked at (drawings and old photos of the station):
  - central hall perspective, 1913: https://finna.fi/Record/mfa.4ac76461-c455-43b9-9b86-adc531c35d31
  - imperial waiting room: https://finna.fi/Record/mfa.e48e8ace-6226-427d-8d80-61f9f1c14096
  - west portal elevation: https://finna.fi/Record/mfa.2f85a176-9f4d-4ae3-a78e-f46d3a4f03c2
  - side hall, 1911: https://finna.fi/Record/mfa.5faade89-4baa-4805-8e98-b49bd8764570
  - waiting room, 1910: https://finna.fi/Record/mfa.d567fbff-ce0a-4bf2-925b-deee01c3c330
  - tower: https://finna.fi/Record/mfa.82C6C9064BC0934E2B0C58B60DF95394
  - main entrance: https://finna.fi/Record/mfa.e2a7d01e-f372-45d0-b1cc-b79321c78b82
  - Lantern Carriers: https://finna.fi/Record/mfa.d6615294-a050-42bc-9e0d-519ee4935d07
- Helsinki City Museum, Kaivokatu facade 1919 (PDM): https://finna.fi/Record/hkm.684EEBF7-B77A-406B-9C2E-8FCB22FE7545

**Text:**
- Finnish Wikipedia, "Helsingin päärautatieasema": https://fi.wikipedia.org/wiki/Helsingin_p%C3%A4%C3%A4rautatieasema
  Facts used (see the table below): materials, hall areas, tower data, Lantern Carriers, the presidential waiting
  room, the wings, Asematunneli, the platform roofs.
- English Wikipedia, "Helsinki Central Station": https://en.wikipedia.org/wiki/Helsinki_Central_Station
- HAM, "Lyhdynkantajat (Lantern Carriers)": https://www.hamhelsinki.fi/en/sculptures/lyhdynkantajat-lantern-carriers/
- Swedish Wikipedia, "Helsingfors centralstation" (cross-check).

**Photos** (Wikimedia Commons, local copies in `data/raw/rautatieasema/photos/`):
- Helsinki_Central_Railway_Station_4.jpg and _5.jpg, CC BY-SA 4.0 (Slyronit)
- Helsinki_Central_railway_station_on_Asema-aukio_in_June_2023.jpg, CC BY-SA 4.0 (JIP): the west portal
- Zebra crossing over Kaivokatu with Helsinki Central railway station, December 2025, CC BY-SA 4.0 (JIP): the main
  facade straight on, the Lantern Carriers, the canopy and the clock in the arch
- Helsinki_Railway_Station,_western_entrance.jpg, CC0
- View towards Helsinki Central railway station from Panoraama, CC BY 4.0
- Helsinki_Central_railway_station_ticket_hall.jpg, CC BY-SA 3.0
- Interior of Helsinki Central railway station facing the main entrance, April 2024, CC BY-SA 4.0
- Rautatientori on Christmas Day 2024, CC BY-SA 4.0: the east side and the tower
- Helsingin_rautatieasema2.jpg, public domain: the platform-side facade in plaster

Pages: https://commons.wikimedia.org/wiki/Category:Helsinki_Central_railway_station

**OpenStreetMap** (the project's OSM extract):
- way 396373370 (tower): height 48.5, roof:height 12.32;
- entrances (main doors, Rautatientori doors, presidential lounge doors, west wing doors), indoor corridors at
  level 0, the level −1 Asematunneli corridor and an escalator node, and the railway=platform polygons.

**Project data:** the 2024 reality mesh voxels (`data/work/mesh2024_vox.npz`), the 2026 orthophoto
(`data/work/ortho_1m.png`) and the 2021 DEM.

## Frame

u = metres east along the Kaivokatu facade from its west corner, v = metres north toward the tracks.
- Origin (world) O = (2295.8, −606.3); U = (0.99826, −0.05889); V = (−0.05889, −0.99826). The building is turned
  3.4° from the grid.
- Measured from the register polygon. The forecourt (ground) is at block y 66, which is the hall floor. h is blocks
  above y 66.

## Measured or taken from a source, and guessed

| item | value in the model | from |
|---|---|---|
| footprint, all wings, courtyard | register polygon | **measured** (register) |
| main block, west part (Eliel restaurant), roof | cornice h 12, mansard top h 16 (y 82) | **measured**: mesh 82–83 |
| main hall vault crest | h 21 (y 87) | **measured**: mesh 85–87 |
| main hall size | u 45.8–66.2, v 0–24 plus the vestibule to v −11, about 20 × 36 m | **measured** mesh/plan; Wikipedia says 780 m² |
| main portal: round top, width 21 m, crown h 25 | crown y 91 | width **measured** (register); crown **guess** fitted to photos (mesh max 96 is the flag pole / roof edge) |
| arch window, glazing bars, the clock above the canopy | radius 7.5, springing h 9 | **guess** from photos |
| canopy over the main doors | copper, h 5 | photos (**guess** of height) |
| pylons with copper caps | h 14 | mesh 80; caps from photos |
| Lantern Carriers: four, in pairs on the pylon fronts, holding lamps | about 6 m tall, feet at h 7, light grey granite | positions and pairs from **photos/Wikipedia**; height and figure shape a **guess** (the height is not published) |
| east part (old waiting hall / ticket hall) | cornice 13, mansard top h 19, vault along u up to h 21 | **measured**: mesh 85–87 |
| tower | 10 × 10 m (register), top h 48 (y 114), shaft to h 36 | **measured**: 48.5 m (OSM, Wikipedia), mesh max 114 |
| clock faces | 3 m dials centred at h 33, four sides | diameter **measured** (Wikipedia, 300 cm); height of centre a **guess** from photos |
| tower roof | balcony ring at h 36, copper tiers, cupola 4.5 m, globe | cupola diameter from Wikipedia; tier shape a **guess** |
| west exit hall and portal (Elielinaukio) | block h 18, portal h 20, pylons h 15 | **measured**: mesh 84–85; portal shape from photos |
| Rautatientori exit hall | cornice 13, top h 17, Olympic hall floor at h 8 | mesh 82–84; the 1955–57 intermediate floor from Wikipedia |
| concourse along the platform side | flat roof h 12 | **measured**: mesh 77–78 |
| east (office) wing | cornice 16, mansard h 19, floors every 4 m | **measured**: mesh 85 |
| railway board building | cornice 16, mansard h 19, courtyard with apse | **measured**: mesh 85–87 (max 91 is the courtyard dome, not modelled) |
| west wing | cornice 12, mansard h 16 | **measured**: mesh 82 |
| west wing north end | flat h 12 | **measured**: mesh 78 |
| head-platform canopy (1925) | roof at h 14 (y 80), columns every 8 m | **measured**: mesh 80 |
| main platform glass roof (2001, 165 m) | glass with steel ribs at h 10 (y 76), u 24–90.5, v 60–225 | **measured**: mesh 75–77; length about 165 m from Wikipedia |
| glass roof columns | on the OSM platform centre lines, every 18 m | positions on platforms from OSM; spacing a **guess** |
| facade rhythm | 4.5 m bays with granite pilasters; round-headed upper windows | **guess** from photos |
| materials | granite and polished granite on the street faces, plaster (smooth sandstone) and brick on the track and yard sides, dark iron-sheet roofs, copper on the tower, portal edges, caps and canopies | Wikipedia (Hanko granite, plaster and burnt brick on the track side, copper details) and photos |

**Interiors.** The hall sizes and uses come from Wikipedia; the layout is a **guess**.
- Main hall: open full height, barrel vault, three chandeliers, benches, departure boards.
- West side hall (u 3–37.5): restaurant Eliel with tables and a bar. Which old waiting hall Eliel occupies is a
  **guess**.
- East side hall (u 74.4–101): the old ticket hall, now a restaurant, with green tiled columns. The columns are a
  **guess** after photos of the ticket hall.
- Concourse along the platforms: kiosks.
- Exit halls on both ends. The Olympic hall sits on the 1955–57 intermediate floor of the Rautatientori exit hall.
- Presidential (imperial) waiting room in the east wing (u 92–112, v 50–64):
  - two storeys high, red carpet, a chandelier;
  - doors to Rautatientori and to the platform side.
  - Wikipedia gives the wing and the two entrances; the exact rooms are a **guess**.
- Hotel floors in the east wing and the railway board building: rooms along corridors (**guess**).
- West wing: Kauppakuja, a corridor with glass shop fronts on both sides, and offices above (**guess**).
- Switchback stairs: 9 cores plus the tower stair (**guess** of positions).

**Entrances** (positions from OSM):
- main doors under the arch (Kaivokatu / Asema-aukio);
- west portal (Elielinaukio);
- the arched Rautatientori exit in the east face;
- Kaivokatu doors at the restaurant and in the east part;
- presidential lounge doors;
- doors from the concourse and the main hall to the head platform;
- west wing doors;
- the east wing and railway board building doors.

## Asematunneli connection

Wikipedia says stairs were built from the central hall down to the Asematunneli (1967) under Kaivokatu. OSM has
the level −1 corridor under the forecourt along v −13..−20. Its escalator node lies outside the facade line, which
looks misplaced.

The model has a stair in the south-west part of the main hall. It is 7 cells wide:
- a fixed stair in the middle, an escalator lane (smooth quartz) on each side, granite dividers and rails, and a
  railing round the opening;
- it goes down 6 steps to south (+z) from about v 9 to v 3, then a corridor runs under the vestibule to the
  portal front.
- The tunnel floor block is at y 59; people stand at y 60, and the ceiling is under the hall floor at y 66.

**Joint for the underground feature:**
- world x 2343–2347 (centre 2345), z −598 (the portal front line, v −11.6);
- floor y 59, open y 60–65;
- the corridor continues south (+z) from there.

The exact position of the real stair is a **guess**.

## Comparison

Images:
- `compare_top.png`: model top view, the 2026 orthophoto, and the model roof minus the 2024 mesh;
- `compare_elev.png`: four elevations;
- `compare_plans.png`: plan slices at y 67, 75 and 80, and a section through the main hall;
- `view_sw.png`, `view_se.png`: oblique views;
- `review.png` (check.py);
- `sources/photo_vs_model.jpg`: local only, photos next to the model.

Roof height against the 2024 mesh, over 27,347 columns changed by the feature:
- median difference 0;
- 84% within ±1 block, 93% within ±3.

Larger differences:
- The portal round top is higher than the mesh, by up to 5. The mesh top there is the dark half-dome behind the
  copper edge, so the crown height is a guess.
- A 1–2 block strip along the east face of the west wing, where the register wall line and the mesh roof edge differ.
- The courtyard dome of the railway board building is not modelled, so the model is lower there.
- Single cells of roof equipment and chimneys are higher in the mesh.

## Gaps

- No basement except the Asematunneli stair and corridor. The other agent's `underground` feature owns the tunnels.
- The courtyard dome and inner apse of the railway board building, the flag pole, roof equipment.
- The 1999–2000 underpass and the Kaisantunneli under the platforms (underground).
- Platforms and tracks are the base map's. The feature only adds roofs and columns, and puts columns only where the
  cell above the ground is air, so it does not break the tracks.
- Statue shape is schematic (2×2 robe, shoulders, head, arms, lamp).
- Copper uses oxidized_cut_copper and its slab. These have no review colour in `scripts/blocks.py`, so they show
  magenta in check.py previews. Suggested colours: oxidized_cut_copper (79, 153, 126), and the same for the slab and
  stairs.
