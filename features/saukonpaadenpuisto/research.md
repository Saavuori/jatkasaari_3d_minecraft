# Saukonpaadenpuisto (WSP, finished 2021)

Seaside park on the west shore of Jätkäsaari, about 25,000 m² (register parcels: 23,100 m²). Designed by WSP.
Half of the west part was finished in 2018; the rest of the west and east parts in August 2021.

## Sources
- **City of Helsinki park register (YLRE) and tree register**, kartta.hel.fi WFS `avoindata:` layers, fetched
  2026-12-16 (records updated to the service 2026-12-15), EPSG:3879, bbox E 25494600..25495040,
  N 6671480..6671820. Saved in `data/` and trimmed to the park:
  - `YLRE_Viheralue_alue.json`: parcels 9601 (main park), 9621 (playground, "Lähileikkipaikka"),
    254541 (exercise / play area on the north-west shore);
  - `YLRE_Viherosat_alue.json`: 288 surface polygons (lawns, asphalt, setts, stone dust, timber decks, shore
    revetment "Rantakiveys", steps "Portaat", stone fields "Erotusalue", beds with species, walls);
  - `YLRE_Viherosat_piste.json`: 355 points (54 lamps, 60 benches incl. 10 sun loungers "Muu penkki",
    8 picnic table sets, 2 grills, play and exercise equipment, bins, trees);
  - `YLRE_Viherosat_viiva.json`: 69 lines (granite kerbs, fences, railings, hand rail of the seating steps);
  - `Puurekisteri_piste.json`: park trees with species and planting year (2013-2026).
  This is the main source for the layout; it matches the 2026 orthophoto to about 1 m.
- **Orthophoto 2026** (`data/work/ortho_1m.png`, kartta.hel.fi Ortoilmakuva_2026): checked the layout, the
  landform on the big lawn (a light "U" line) and the colour of the playground (sand-coloured, no red rubber).
- **Elevation model 2021** (`data/raw/dem_2021_1m.tif`): park ground +3.0..+4.5 m (y 65-66), the lawn landform
  about 1.5 m higher (y 67), the revetment slope already in it (2.7 m to 0.8 m over 5 m).
- **WSP project page** (fetched 2026-12-16): https://www.wsp.com/fi-fi/projects/saukonpaadenpuisto and
  https://www.wsp.com/en-us/projects/saukonpaasi-park-a-maritime-sanctuary-for-helsinki-residents
  (completion dates, size, timber sun decks, picnic areas, swimming and seating steps; garden-like east part,
  minimal west part with grasses and stones).
- **WSP photos** in `sources/` (local only, not in git): `wsp_banner_aerial_west_tip.jpg`,
  `wsp_aerials_whole_park.jpg`, `wsp_decks_picnic_loungers.jpg` (taken in autumn, after 2021). Used for
  materials, colours and the look of decks, loungers, tables, fire pits, kerbs and revetment.
- Not found: the city's park plan drawing (puistosuunnitelma) for Saukonpaadenpuisto; the register covers it.

## What is built and how
- **Area**: parcels 9601/9621/254541 plus every register polygon of these parks (the revetment polygons reach
  4-6 m into the sea), minus building footprints and bridge decks. Streets, blocks and the marina are untouched.
  The generic trees and lamps are kept out (`tree_skip`).
- **Ground height**: the generic terrain (2021 DEM) is kept, so the edges meet the streets and courtyards
  unchanged; inside the park a 3x3 median removes 1-block spikes (never within 2 cells of the edge).
- **Surfaces** (by register material): asphalt -> `gray_concrete` (dark), small setts -> `andesite`, cobbles ->
  `cobblestone`, granite slabs -> `polished_andesite`, stone dust -> `light_gray_concrete_powder`, gravel,
  timber decks and boardwalk -> `spruce_planks`, lawns -> grass, playground sand turf and rubber -> `sand` /
  `smooth_sandstone`. Slivers between polygons take the nearest surface.
- **Kerbs**: register granite kerb lines, plus a 1-block `smooth_stone` kerb wherever a planting bed meets
  asphalt or a deck (the light kerbs of the photos).
- **Shore revetment** (1,840 cells): pink-red granite boulders (`granite`, `polished_granite`, `terracotta`, some
  `andesite`), sloping from the promenade level to y 61 at the register's outer edge, rough by ±1 per cell,
  with an underwater toe 3 cells wide (y 57-59).
- **Seating steps** (west shore, register "Portaat" x 272-288, z 921-947): `smooth_stone` terraces, 0.5 m rise
  (slab) per 1 m tread from the promenade into the sea, full blocks under water; register hand rail as iron bars.
- **Winter-swimming steps** (north-west corner, granite / concrete "Portaat" x 243-254, z 819-828): 1 m steps
  down to the register's sea-water pocket ("Merivesi-alue"), railings from the register.
- **Stone arrangements**: "Erotusalue Luonnonkivi" (boulder band between the deck and the big lawn) -> granite
  boulders 1-2 high; "Seulanpääkivi" (loose stone fields) -> gravel with granite / andesite / diorite stones
  and a few boulders.
- **Planting**: shrub beds on podzol: conifers (Pinus pumila / mugo, Juniperus, Taxus) -> spruce leaves;
  red or autumn-red species (Berberis 'Atropurpurea', Physocarpus 'Diabolo', Aronia, Cotoneaster: 85 %;
  Stephanandra, Spiraea japonica, Diervilla, Amelanchier, Sorbaria: 50 %) -> `nether_wart_block`, rest azalea;
  flowering shrubs (Rosa, Syringa, Hydrangea, white Spiraea, Forsythia, Malus, Dasiphora) -> flowering azalea;
  tall species 2 blocks high on half the cells. Perennial beds: ornamental grasses (Calamagrostis, Deschampsia,
  Molinia, Miscanthus, Sporobolus) -> `tall_grass`; flowers by species (Sanguisorba poppy, Veronica bluet,
  Salvia / Lythrum allium, Ligularia / Doronicum dandelion, Eupatorium / Sedum pink tulip).
- **Trees**: 178 tree-register trees plus park-register tree points missing from it (> 2.5 m away), 189 placed.
  Height from planting year: 3.8 m + 0.32 m per year (2021 -> about 5.4 m, 2013 -> about 8 m). Birch ->
  birch, Pinus -> spruce shape, Malus / Prunus -> cherry, others -> oak; Juniperus communis -> narrow
  spruce-leaf columns (also the 15 single columnar junipers).
- **Furniture** at register points: lamp poles (4 walls + lantern; light posts 3), wooden benches
  (`spruce_slab`), small stone seats (`smooth_stone_slab`), sun loungers on the decks (`spruce_stairs` with the
  back toward land and a `dark_oak_slab` foot toward the nearest sea), picnic sets (dark `polished_deepslate`
  table with deepslate slab benches), grills / fire pits (`cauldron`), bins, ventilation shafts, bollards,
  playground equipment (as in park.py), the north-west exercise area (granite stepping stones, balance beams,
  see-saw, a pull-up bar frame of iron bars).
- **Walls**: "Melumuuri" along the east street -> `polished_blackstone` 1 block over the park (the dark stone
  wall of the photo); "Tukimuuri" -> `smooth_stone` retaining walls.

## Measurements
- Written box x 227..601, z 708..999, y 53..75; area set to [225, 706, 603, 1001] (check.py --measure).
- Levels: sea surface y 62; promenade and lawns y 65-66; landform crest y 67; revetment y 65 -> 61 -> toe 57.
- Seating steps: about 25 m along the shore, 6-7 m deep, 6 rises of 0.5 m.

## Choices and uncertainties
- The lawn landform comes only from the 2021 DEM (one block high). The WSP photo shows the wave mounds
  and the boulder bank toward the deck a little higher and steeper than that.
- Rubber safety surfaces: colour unknown; sand-coloured in the orthophoto, so `smooth_sandstone`.
- Timber is weathered grey in the photos; `spruce_planks` is browner (no grey planks in the palette).
- Autumn colours: the photos are from autumn; the red-leaved beds are shown in their autumn / red colour all year.
- Malus and Prunus as cherry trees (pink) follows park.py; it overstates the blossom.
- Outdoor musical instruments are not in the register and are not placed. Life buoys, signs, gates, drains and
  bulbs are not placed.
- Lamp heads, loungers, tables and fire pits are block stand-ins; their positions come from the register.
