# Asunto Oy Helsingin Merenranta (Naurunkatu 1): rebuilt from the sales brochure plans

Module: `landmark_naurunkatu1.py`, entry `build_naurunkatu1(ctx)` (landmark phase, order 40).
Data: `plans.json`, written by `extract_brochure.py` from the brochure PDF. The PDF itself stays in
`data/raw/hitas/merenranta_brochure/myyntiesite.pdf` and is not committed.
Test and comparison image: `test_naurunkatu1.py` (`--images` writes `compare_plans.png`).

```
<venv with PyMuPDF>/python -I features/naurunkatu1/extract_brochure.py data/raw/hitas/merenranta_brochure/myyntiesite.pdf \
    --scratch <scratch dir> --out features/naurunkatu1/plans.json          # ~25 s, only when the reading changes
.venv/Scripts/python features/naurunkatu1/test_naurunkatu1.py --images      # ~15 s
```

## Sources

Sales brochure "As Oy Helsingin Merenranta", City of Helsinki housing production (ATT), 18.9.2024.
Architects Kirsi Korhonen & Mika Penttinen Oy. All drawings in it are vector graphics, and they are read
as vectors (lines, fills, words), not from pixels. The only exception is the courtyard surfaces.

| page | content | used for |
|---|---|---|
| 3 | description | winter gardens and narrow cantilevered balconies to the streets, French balconies on floor 1, glazed courtyard balconies on the Tongankuja maisonettes, entrances from the courtyard, club rooms, laundry and drying rooms on floor 1, remote-work room on floor 4, house sauna on floor 6 |
| 7 | site plan 1:500 | footprint check, spot heights (+5.1 to +6.8) |
| 8 | courtyard plan 1:400 | surfaces, 134 tree discs, raised beds, waste shelter, courtyard outline |
| 9-10 | elevations 1:600 | brick tone of each section, storeys, gate passage height, compare image |
| 15-20 | floor plans 1-6, 1:400 | walls, exterior openings, door swings, balconies, lifts, stair flights, room names, the extent of every storey, roof boxes (pages 19-20) |
| 22-59 | flat sheets 1:100 (79 flats) | room and fixture names of every flat |

The building register footprint (building 104141663F, EPSG:3879) gives the frame. It has not changed:
`_O`, `_NW`, `_U`, `_V` and `GB` are the same as before.

## Frame and fit

Local frame: a = metres along Naurunkatu from the south corner towards the north-west, b = metres along
Melkinlaituri from the south corner towards the north-east. World x = E − 25494400, z = 6672500 − N.

- **Floor plans (pages 15–20, 1:400, K = 7.08661 pt/m):** b = (x − x0) / K, a = (y0 − y) / K.
  - Fit: x0 = 72.74 and y0 = 707.53 on floors 1–4; x0 = 72.70 on floor 6.
  - x0 and y0 come from least squares on the measured facade lines against the register footprint.
  - Residuals are at most 1 cm on every page.
  - With the scale left free, the best scale is 1.000–1.001, so the drawings are true to 1:400.
- **Flat sheets (pages 22–59, 1:100):** each sheet is fitted onto the flat's outline on the 1:400 plan.
  - All 79 flats match with a score of at least 0.98, all in the same orientation.
  - The room and fixture names are moved into the local frame.
- **Courtyard plan (page 8, 1:400, drawn turned):** x = X8 − K·a, y = Y8 − K·b, with X8 = 534.01 and Y8 = 772.99.
  - Residuals on the facade lines:

    | line | residual |
    |---|---|
    | a = 0 | +0.031 m |
    | a = 15.07 | −0.043 m |
    | a = 66.73 | +0.013 m |
    | b = 0 | +0.004 m |
    | b = 15.03 | −0.030 m |
    | b = 52 | +0.026 m |

- **Elevation crop for the compare image (page 9, 1:600):** 4.741 pt/m. The ground line is at page y 611 and a = 0 at page x 418.2, both measured.

On the block grid, plan features land within about ±0.5 m: the building stands at 43.6° to the world axes,
and every cell is snapped to the 1 m grid.

## Massing (storeys from the floor plans: a part is drawn on a floor's plan or is roof there)

Ground storey 4 blocks, the others 3. Ground-floor slab y 65. Roofs are at y 84 (6 storeys), 81 (5), 78 (4)
and 75 (3), with a 1-block parapet where the roof meets a lower part or the edge.

| section | a (m) | b (m) | storeys | roof y | tone |
|---|---|---|---|---|---|
| corner, stair B | 0–15.07 | 0–19.2 | 6 | 84 | light (diorite) |
| narrow | 0–15.07 | 19.2–29 | 5 | 81 | dark (deepslate bricks) |
| A wing, stair A | 0–15.07 | 29–52 | 6 | 84 | mid (stone bricks) |
| Naurunkatu mid | 15.07–34 | 0–15.03 | 5 | 81 | mid |
| gate | 34–39.21 | 0–15.03 | 4, open through floors 1–2 | 78 | dark |
| C part, stair C | 39.21–66.73 | 0–15.03 | 5 | 81 | dark |
| Tongankuja maisonettes | 51.6–62.83 | 15.03–37.18 | 4 | 78 | mid |
| gallery stair (bump) | 49.19–54.43 | 37.15–39.58 | 3 | 75 | dark |

- **Band on the courtyard side of the Tongankuja wing** (a 49.4–51.6, b 15.03–37.15, outside the register footprint):
  - floor 1: glazed terraces;
  - floor 2: glazed balconies;
  - floor 3: open access gallery with railings;
  - floor 4: glazed balconies.
  - The partitions between flats continue the party walls of the plan.
- **Private yards of D76–G79** (a 62.83–66.73) along Tongankuja: deck by the wall, then grass, and low walls along the street and between the yards.
- **Gate:** the passage at a 34–39.21 is paved and open up to the floor-3 slab, as on the plans and the Naurunkatu elevation.

## What is built from the plans

- **Facades:**
  - The facade is a ring of brick in the section's tone.
  - Windows and winter-garden glazing go where the plan has an opening in the exterior wall (by footprint edge and position along it). This gives the window rhythm of every face, the courtyard faces included.
  - Floor 1 glazing is 3 blocks high (French balconies and entrances); on upper floors it is 2 blocks.
  - The narrow street balconies are the 0.8 m slabs drawn outside the Naurunkatu and Melkinlaituri faces and the Melkinlaituri-wing courtyard face on floors 2–6: smooth-stone slab and iron-bar railing.
- **Interiors, floors 1–6:**
  - Walls come from the plans' wall centre lines, 1 block thick, white concrete.
  - Doorways are carved where the plan has a door swing with a wall at the closed leaf (doors found per floor: 83, 95, 84, 89, 66, 31).
  - Rooms take their names from the 1:100 sheets and the common-room words of the 1:400 plans.
  - Furnishing by room type:
    - bedroom (AH): bed, a double bed in rooms of 11+ cells;
    - kitchen (KT, K): smooth-quartz counters where the plan draws cabinets or a dishwasher or microwave, and an iron-block fridge at JK/PA;
    - bathroom and WC (KPH, WC, KHH): cauldron;
    - sauna (S, TALOSAUNA): spruce benches;
    - winter garden (VIHERH.): stone floor, glazing and a plant;
    - living room (OH): carpet;
    - storage: barrels;
    - built-in wardrobes: spruce, where the plan draws them;
    - club rooms: tables;
    - laundry: machines;
    - plant rooms on floor 6: iron blocks;
    - a ceiling light in every room.
  - Floors are birch, with calcite in the wet rooms and andesite in the common spaces.
- **Common spaces:**
  - floor 1: KERHOTILA ×2, PESULA, KUIVAUS, LJH, UVV, LVV, SPK, IRT. VAR, LAJITTELU, YTKN;
  - floor 4: ETÄ- (remote work);
  - floor 6: TALOSAUNA, KUIV., IV-KONEHUONE ×2.
- **Stairwells A, B, C:**
  - The lift shafts are where the plans draw them.
  - A stair winds round each shaft, one step per ring cell, with a landing on every floor. It starts at the floor-1 stair hall (PRH label).
  - Stairs A and B go to floor 6, stair C to floor 5.
  - The bump stair to the access gallery is a ladder from floor 1 to floor 3.
- **Maisonettes** (D76–G79 on floors 1–2, C58–C61 on floors 3–4, A16–A17 on floors 5–6):
  - an inner ladder through the upper slab, placed at the flight drawn on the plan (A16, A17) or next to the upper hall;
  - the double-height living rooms of C58–C61 leave out the floor-4 slab (84 cells).
- **Roof:** the 45 boxes drawn on the lower roofs of pages 19–20.
  - Boxes up to 1.25 m are vents (andesite wall).
  - Larger boxes are skylights or hatches (daylight detector).
- **Courtyard (page 8):**
  - Every 0.5 m cell is classified by the colour of the rendered plan:
    - lawn → grass;
    - planting → moss with plants;
    - path → light-grey concrete powder;
    - sand → sand;
    - deck → spruce;
    - paving → smooth sandstone;
    - gravel → gravel.
  - Tree discs: the 32 larger trees go through the shared tree builder (birch, oak, spruce, cherry by fill colour, height from the disc). Discs under 2.6 m become azalea shrubs.
  - Raised beds are podzol.
  - The waste shelter outline comes from the drawing: plank walls with a gap to the yard and a moss roof.
  - The ground rises at most 1 block per cell towards the higher terrain around it.

## Check numbers (test_naurunkatu1.py, synthetic flat world)

- **Reach:** share of the floor under a ceiling that can be walked to from the stair halls, the gallery, the ground-floor entrances and the maisonette ladders:

  | floor | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|
  | reached | 89% | 97% | 96% | 97% | 98% | 95% |

  The rest is shafts, closets and rooms whose door was not read and that border no common space.
- **Furniture:** 144 of 161 bedroom areas have a bed (146 beds), and 127 of 130 bathrooms and WCs have a bowl.
- **Repairs on the 45° grid:** the doorways the block grid closed were reopened. Blocks opened per floor: 39, 63, 74, 69, 66, 18.
- **Other checks:** same blocks from two grid origins, all-or-nothing outside the grid, the roof heights of all eight sections, the gate open on floors 1–2 and closed above, every stair walkable to its top floor, and no step over 1 block where the courtyard and yards meet the ground around them.

## Guesses

- **Brick tones:** diorite, stone bricks and deepslate bricks stand for the three brick colours. The tone of each section comes from the elevations; the courtyard faces take the same tone as the street face.
- **Courtyard white areas:** white or very light areas on page 8 are taken as lawn.
- **Band glazing:** the floors of the Tongankuja band are glazed as the description says. The plan shows only the outline.
- **Stairs:**
  - The main stairs are spirals round the lift. The drawn stairs are switchback flights beside the lift, and a straight flight does not fit cleanly on a 45° grid.
  - The gallery stair and the maisonette stairs are ladders.
- **No roof terraces:** none are drawn or described, so none are built. Only the boxes drawn on the roofs are.
- **Tongankuja level:** the world terrain along Tongankuja is 2–3 blocks above the other streets (DEM 2021: 5.3–5.75 m against 2.4–2.7 m). The brochure spot heights are about +5.3–5.6 at the streets and +6.2 in the yard, on another datum. GB stays 65, and the yards and courtyard ramp up 1 block per cell where they meet the higher ground.
- **Waste shelter:** the outline was trimmed to 11.6 m from its top corners. The traced outline closed through the planting next to it.
- **Doorways reopened by the repair:** they are placed next to the nearest drawn door, so a few open into the neighbouring room rather than the drawn one.
- **Courtyard furniture:** play equipment, benches and lamps are not modelled.

## Differences from the previous model

The previous model (on main before this branch) was hand-built from the elevations, the listing photos and the price list.

| | previous | now |
|---|---|---|
| Massing | same frame and footprint; storeys per section from the elevations | same frame; storeys per section from the plans (unchanged counts); band and bump taken from the plans |
| Tones | per face, the Naurunkatu mid part light towards the court | one tone per section, as on the elevations |
| Windows | measured on the street elevations; courtyard rhythm assumed regular | from the plans' wall openings on every face |
| Balconies | 1.5 m slabs | 0.8 m, as drawn |
| Interiors | spine and cross walls following the flat counts, world-axis stair cores of 8 × 4 with switchback stairs | plan walls and doors on all six floors, named rooms with furniture, lifts and stairs at the drawn positions, common rooms, sauna, maisonette stairs |
| Roof | solar-panel rows | the boxes drawn on the roof plans (the plans show no panel rows) |
| Courtyard | broad layout: 28 trees, play area, boulder | surface per 0.5 m from the plan, trees placed from the 134 drawn discs, beds and shelter as drawn |
| Tongankuja wing | front doors and double-height windows on the street side | the maisonettes with their yards, the band, and the double-height living rooms of C58–C61 |
