# Saukonnokanallas small-boat basin and dog park

## Sources
- `data/raw/future/saukonnokka_park/puistosuunnitelma.pdf`: *Saukonnokanallas, yleisten alueiden suunnitelma*,
  drawing VIO6485/1, Ramboll, 28.10.2025, scale 1:500. It is a vector PDF and keeps the CAD layers as optional content.
  It is the only source. Sections A–A, B–B and C–C and the spot heights are on the same sheet.
- `extract_plan.py` traces the PDF into `plan_data.json` (world coordinates). Run it with any Python that has PyMuPDF.
  It was run with the helsinki-mc venv, `-I`, for reading the PDF only.
- The 2026 orthophoto (in review.png) shows a building site, so nothing of the plan exists yet to check against.
- `data/raw/future/research.md` says only: "Saukonnokka small-boat harbour basin: in design; not dug".

## Georeferencing
- Three coordinate crosses (layer `A47_koord_500`). Their labels are vector glyphs, so they were read by eye:
  - page (397.36, 548.31) = E 25494569 / N 6671119
  - page (1263.01, 1558.99) = E 25494790 / N 6671040
  - page (1348.72, 499.95) = E 25494711 / N 6671210
- Least-squares similarity transform. Scale 5.6642 pt/m (nominal 1:500 is 5.6693, −0.09 %). Rotation 29.689°.
- North on the page is 60.311°. The drawn north arrow is 60.355°.
- Residuals (E, N) in m: (0.057, 0.235), (0.203, −0.079), (−0.260, −0.157). RMS 0.26 m.
- Check: over the orthophoto, the traced kerbs and quay lines line up with Panamankatu and the canal quay.
- World coordinates: x = E − 25494400, z = 6672500 − N, y = 62 + round(N2000 m).

## Measurements (from the plan)
- Plan boundary (`A45_suunnitelmanraja`): x 208.8..381.1, z 1336..1541.4, 19 888 m² in blocks.
  - It leaves out plot 20058 (KTY-2, the pavilion plot) and the streets.
  - The east edge is the Barbadoksenkatu quay wall.
- Basin water 11 470 m². Bottom HS −3.40, so the bed is y 58 (water y 59..62). The sea outside keeps its bed at y 52.
- Three timber pontoon piers with gangways, about 2 × 45 m each (layer `A49_ras_puupinta_taytto` of the PS layer).
  - Finger booms 7.5 m and 10.5 m (`xx Venepuomi … Pohja`). Only their long edges are used.
- Section A–A (dog-park breakwater, 31.6 m):
  - From the sea (MW +0.21): riprap 1:1.5 up to a +3.2 timber deck (2 + 2 m) with a 1.1 m railing, then planting 1.75 m.
  - Then a 0.4 m natural-stone wall and the dog park, gravel/sand 20.88 m at +2.4 → +2.2.
  - Then 1:1 up to the +3.2 deck (2.5 + 1.6 m) with railing, and riprap 1:1.5 into the basin.
- Section B–B (NE corner):
  - Panamankatu 7.6 m, then walkway 3 m at +4.20, then green 3.5 m with trees.
  - Service building (huoltorakennus) 8.39 m wide, about 3.1 m high.
  - Timber deck with railing at +4.00.
  - Planting terraces with 0.4 m walls, a 2 m ramp, then seat steps 2.00 / 1.22 / 1.22 m down to +1.50 and into the water (winter swimming).
- Section C–C (south quay):
  - Basin bottom −3.40, riprap 1:1.5 to a +1.20 ledge, then the lower quay walk +1.2..1.4 (3.7 m wide).
  - A wall with a 0.7 m pipe railing up to the parking at +2.25 (12 m, EV-charging stalls).
  - Planting 2.79 m with a tree row, then a 2.2 m retaining wall to Barbadoksenkatu at +4.45.
- Spot heights, read by eye (world x, z, m N2000):
  - Dog park: 3.2 (217,1444), 2.4 (222,1446), 2.2 (222,1458), 2.4 (227,1469), 2.2 (231,1481), 3.2 (249,1481).
  - Square and mound: 3.2 (238,1497), 3.3 (257,1493), 3.0 (241,1512), 3.2 (239,1516), 3.3 (266,1499), 3.8 (255,1516), 3.2 (252,1530), 3.2 (227,1510).
  - Lower walk: 1.2 (267,1486), 1.2 (309,1462), 1.2 (356,1436).
  - Parking and SE square: 2.3 (316,1463), 2.3 (347,1445), 2.3 (358,1443).
  - NE: 4.0 (276,1349), 4.2 (307,1343), 3.7 (280,1359), 2.6 (280,1365), 3.8 (295,1356), 4.1 (310,1347), 3.6 (312,1354), 1.5 / 1.1 / 0.7 on the swim steps (288,1371..1373).
  - Streets outside: Panamankatu +3.98 / +4.29; Barbadoksenkatu +4.03..+4.55.
- Plan symbols traced:
  - 78 deciduous and 21 coniferous trees, 35 lamp posts, 43 benches, 6 sun loungers, 4 bins, 61 seat stones, 39 rocks, 6 bike racks.
  - Fences (`A05_aita`), gates (`A05_portti`), railings, pipe railings, walls, steps, kerbs, parking lines.

## Model
- Surfaces by fill layer:
  - water → water; riprap → a cobblestone / andesite / stone / tuff mix
  - slab (`glaatta`) → smooth_stone; setts → andesite
  - grass-joint setts (parking) → andesite with grass_block joints; parking lines → smooth_stone
  - timber decks → spruce_planks; dog park (`hiekka`) → sand
  - stone dust → light_gray_concrete_powder; natural-stone slabs → polished_andesite; field stone → cobblestone
  - lawn, meadow, shrubs → grass_block with short grass, flowers and azalea leaves
  - winter-swim concrete steps → smooth_stone, carried under water as two steps
- Heights:
  - Zone rules: dog park 64, decks and planting 65, lower walk 63, parking and SE square 64, NE 66.
  - Paved areas that carry spot heights use an inverse-distance mean of their spots. The NE ramp comes from this.
  - Steps interpolate between their high and low sides. Riprap interpolates from the ground behind it down to y 62.
  - Under water the bed rises 1:1.5 to the shore.
- Walls:
  - Quay edge (BM) → stone_bricks. LKM walls → granite with a polished_granite cap. Kerbs → polished_granite.
  - Basin cells against outside land → a stone_bricks quay wall at street level.
- Fences: dog-park fence 2 high and the other `A05_aita` fences on land → iron_bars. Gates → oak doors.
  Railings 1 high (deck edges, plan railings on drops of a block or more, pipe railing at the parking edge) → iron_bars.
- Stairs: stone_brick_stairs facing east/west, stone_brick_slab half steps facing north/south.
  This keeps to states already in the palette.
- Buildings:
  - Service building: dark_oak_planks walls with glass, 3 high, gray_concrete roof, door to the south.
  - WC: light_gray_concrete, 2 high.
  - Harbour waste and electrical cabinets (VARAUS box) next to the WC: barrels and grey blocks.
- Furniture:
  - Lamps: andesite_wall post ×4 + lantern. Benches and loungers: spruce_slab along their drawn direction.
  - Bins: barrel. Rocks: tuff. Seat stones: polished_andesite set into the surface.
  - 6 EV chargers: white + green concrete posts at the stall ends.
- Trees: on the plan's 99 positions.
  - Deciduous → oak or birch, 6.5–12 m. Coniferous → spruce.
  - Tree shapes copy build.place_tree, bounded to the model window.
- Outside the boundary:
  - 540 cells of water east of the plan's east quay are paved with the nearest street column, because the plan has Barbadoksenkatu reaching the quay.
    - This water is future_jatkasaari's basin poking past the quay line, plus a 4–6 m strip of 2026 sea between it and the street paving.
  - This is the only write outside the plan boundary. Box x 328..384, z 1344..1452.
- Edges: a walkable or planted cell that meets outside ground two or more blocks away is brought to within one block.
  The correction fades out over 6 m. Outside buildings and single tall cells are ignored.
  The plan's levels are about 2 m above future_jatkasaari's streets at Panamankatu and at the dog-park square.
  Result: no step over 1 block across the boundary. The one exception is a single 10-block-high cell outside, at (273, 1503), which future_jatkasaari built.

## Tiles
- The plan's south tip (z 1536..1541) belongs to tile (0,3), whose grid starts at z 1344. That grid does not hold the whole plan.
- The model is computed on a fixed world window (x 200..392, z 1330..1550) from plan geometry, fixed heights and per-cell hashes, on a copy of the grid.
  - A grid that holds the window (tile 0,2) writes everything.
  - A grid that misses only the north rows (tile 0,3) fills them with open water and writes only rows z ≥ 1528.
  - Every neighbourhood used is under 20 m, so those rows come out the same. check.py confirms both tiles give the same blocks.
  - This deviates from "build only when the whole area is in the grid".

## Choices and uncertainties
- All spot heights, tick labels and section dimensions were read by eye from rendered crops (glyphs, not text).
  They could be about 0.1 m off. After rounding to blocks this matters only at the half-block boundaries.
- Heights between spot heights are guessed by zone rules (above). The north tip has no spot heights. It sits at 65, like its neighbours.
- Dog-park surface: sand, from the layer name `hiekka`. park.py uses gravel for dog parks elsewhere.
- Building heights are guessed: the service building about 3.1 m from section B–B, the WC 2 m.
  Their facades are not in the plan.
- The low plant-protection fences (railing layer on flat ground) are left out. Only railings on drops are built.
- Riprap below water is sand and gravel bed, not stones.
- Tree species and heights are guessed from symbol type and size.
- Hitas aruba (a landmark that runs later) writes x 374..436, z 1384..1461. It may overwrite the east quay corner (x 374..381).
