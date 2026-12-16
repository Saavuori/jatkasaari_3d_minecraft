# Ahdinranta: beach, shore, Valtamerilaituri and outdoor exercise area

The public areas round the Ahdinallas basin in Jätkäsaari as the City of Helsinki plans them: the beach
(Ahdinrannan uimaranta-alue) with its lawn, the shore promenade Ahdinranta along the east side of the basin, the quay
walk Valtamerilaituri along the Royal Arena plot and its outdoor exercise area at Atlantinkatu. Not built yet
(December 2026: the basin's north end and a peninsula in its south-east are still preloading fill).

## Sources

- **City of Helsinki, street and park plan "AHDINRANTA"** – Valtamerilaituri, Valtamerilaiturin ulkoliikunta-alue,
  Ahdinranta, Ahdinrannan uimaranta-alue; katu- ja puistosuunnitelmien koostepiirustus, drawing **32037/2**,
  Ramboll Finland Oy, 28.1.2025; scale 1:500, sections 1:200; zoning plans 12655, 12750, 12842; ETRS-GK25, N2000.
  File: `data/raw/future/ahdinallas_park/puistosuunnitelma.pdf` (one vector page, 3572 × 2105 pt).
- `trace_plan.py` (this folder) reads the PDF with PyMuPDF and writes `plan.json`; the build only reads plan.json.
  Re-run it with a Python that has PyMuPDF if the PDF changes (command in its docstring).
- Context: `features/future_jatkasaari` (plots 20835 and 20836, the streets) and the 2026 orthophoto.

## Transform (page → EPSG:3879 → world)

- The plan map carries a 50 m grid of coordinate crosses (two 14.17 pt black lines each). 29 of them were found;
  the labelled ones are E 25495100 / N 6671000 at (162.22, 1300.66) pt, E 25495150 / N 6671100 at (445.68, 733.73)
  and E 25495300 / N 6671100 at (1296.07, 733.73).
- Least-squares 6-parameter affine fit over the 29 crosses:
  - E = 0.176389 · x − 0.0000000026 · y + 25495071.387
  - N = −0.0000000807 · x − 0.176389 · y + 6671229.422
  - scale 5.66930 pt/m (1:500 is 5.66929), rotation 0.00003°, north up;
  - **residuals: RMS 0.0005 m, max 0.0007 m** (the crosses sit exactly on the grid; the fit is stored in
    plan.json, `transform`).
- World: x = E − 25494400, z = 6672500 − N, y = 62 + round(N2000 height).
- **Check against the ground:** the plan's quay lines along Melkinlaituri (north-west side of the basin) and
  Atlantinsilta (south-west side) lie a median 0.4 m from the water edge in the 2026 orthophoto (117 and 71 samples
  along the lines). The world's sea mask, from older data, stands up to about 2 m off along Melkinlaituri; the streets'
  quay strips there are not touched (see below). The plan's thick area lines (plot and park boundaries) lie a median
  0.3 m from the boundaries of the zoning-plan units 12655/12750/12842 (WFS `Kaavayksikot`) that future_jatkasaari
  builds the plots 20835 and 20836 on.

## What the plan shows and how it is built

Filled areas are sorted by fill colour into the legend's classes and painted in the PDF's own painting order
(later areas cover earlier ones). Cells between the areas (edge lines, kerbs) take the nearest class.

| Plan (legend) | Fill | Cells | Block |
|---|---|---|---|
| Vesialue (Ahdinallas, W-1) | pale cyan | 10 991 | water to y 62, sand bed at y 52; shallow near the beach (1 block per 1.4 m) |
| Valettu betonipinta (cast concrete: beach walk, promenade, exercise area) | light grey, 50 % | 1 991 | light_gray_concrete |
| Asfaltti (Valtamerilaituri quay walk, along Atlantinkatu) | grey | 1 338 | gray_concrete (the world's asphalt) |
| Nupukiveys, monivärinen (multicoloured setts, edge bands) | grey-beige | 133 | andesite, tuff, granite, polished_andesite by cell |
| Luonnonkivilaatoitus / betoniportaat (furniture zones 0.75 m, steps) | grey | 63 | polished_andesite, polished_diorite |
| Huomiokiveys (warning strips at steps) | light grey | 26 | polished_diorite |
| Pinkish pavers (not in the legend: upper walks along Ahdinranta, the plaza at the top) | pink-beige | 727 | polished_granite, granite |
| Puuterassi / istuskeluportaat (timber deck, seating steps) | brown | 229 | spruce_planks |
| Hiekka (beach) | peach | 1 160 | sand (2 blocks deep) |
| Nurmi (lawn VV) | green | 387 | grass_block, a little short grass and flowers |
| Monilajinen istutus (multi-species planting) | yellow-green | 1 861 | grass_block with azalea, fern, grass and flowers by cell |
| Kiviverhous (stone revetment, unpainted gaps that touch both sand and water: the beach's two ends) | – | 26 | cobblestone, andesite, tuff, stone, also under the water next to it |

Symbols:

- **Trees** (Istutettava havu-/lehtipuu): 62 crowns (44 deciduous, 18 conifers), crown 4.8–4.9 m. Placed with
  ctx["place_tree"], 7–12 m tall; deciduous are oak (60 %), birch (32 %) or cherry (8 %) by cell, conifers spruce.
- **Shrubs** (yksittäispensas): 111 → azalea leaves in the planting.
- **Stones** (maakivi): 185 → andesite or tuff blocks on the soft areas.
- **Benches, chairs and tables**: 83 orange symbols → 27 benches (spruce stairs along the bench, the seat facing the
  nearest walk) and 19 small ones (spruce top slabs).
- **Bins** (jäteastia): 12 → cauldrons. **Fitness equipment** (kuntoiluvälineet): 60 symbol pieces → iron-bar posts
  and benches (slabs). **Handrails** (käsijohde/suojakaide): 9 lines → iron bars on 53 cells.
- **Lights** (valaisin): 29 bollard lights on the quay edges and along Melkinlaituri (andesite post + lantern) and
  28 pole lamps (4-block andesite post + lantern). Lamps drawn on the plots are left out.
- **Changing booths** (pukeutumiskoppi, 3) on the timber deck north of the beach: dark oak boxes, 2 high.
- **Beach service building** (Uimarannan huoltorakennus, space reservation, "location indicative in the zoning
  plan"): its 206 m² footprint at the top of the plaza, one storey, spruce walls with a glass band, flat roof, door
  towards the beach. Its cells go into ctx["footprint"].
- **Quay walls** (rantamuuri): every land cell next to the water except the beach: light grey concrete from the
  bed (y 52) up, the top a smooth_stone cap (the steel edge strip).
- **Left out:** the floating spa reservation (kelluva kylpylä, varaus; dash-dot outline in the water), the
  service-building reservation circle on the promenade, the plots' own walks (white, "jalkakäytävä ja pyörätie
  tontilla"), the beach's water-channel play element (shown as revetment stones), bicycle racks, info boards,
  the shower and the drinking fountain.

## Levels

The plan's spot heights (N2000 m, ellipses on the map), read by eye; positions moved with the transform (± 1 m):

| Where | Height | y |
|---|---|---|
| Water (MW) | +0.2 | 62 (water surface) |
| Beach at the water / at the seating step | +0.2 / +0.9 | 62 / 63 |
| Beach walk, west → east | +1.0, +1.5, +1.8 | 63–64 |
| Lawn VV, top (Melkinlaituri, the north tip) | +2.8, +2.9 | 65 |
| Promenade Ahdinranta, quay walk Valtamerilaituri, exercise area | +2.0 … +2.1 | 64 |
| Valtamerilaituri along Atlantinkatu, west → east | +2.1, +2.4, +2.7, +3.0, +4.0, +4.1 | 64 → 66 |
| Plot edges 20835/20836, Ahdinranta street, upper walk | +4.0 … +4.2 | 66 |

The sections (1:200) give the same picture: quay wall at the water, walk 4.75–6.7 m at Tsv ±0.00 (= +2.0…+2.1),
a 0.75 m furniture zone, then seating steps (6 m, +2.2 m) or a planted slope (8.3 m) up to the plot edge; the beach
falls 0.05 from the lawn (+2.8) to the water (+0.2) with a 0.5 m seating step; the exercise area is flat at
+2.1…+2.3 with planted mounds up to +3.5.

How the level of each cell is found:

1. Walk cells (concrete, asphalt, setts, stone, pavers): harmonic interpolation along the walks between the spot
   heights that fall on them and the quay edges (each fixed to the nearest quay spot height).
2. Soft cells (sand, lawn, planting, timber, revetment): harmonic interpolation between the walks, the water edge
   (+0.2), the spot heights on them and the ground round the plan as the world has it.
3. y = 62 + round(h); a cell next to the ground outside the plan is clamped to within 1 block of it.

Result: y 62–66; no step over 1 block at the plan's edge. Inside it, apart from the quay walls at the water, there
are 3 steps of 2 blocks, where the revetment stones at the water's edge (y 62) meet the promenade's quay edge (y 64)
at the beach's east end (x 864, z 1438).
Where the plan's level and the world's ground round it differ, the edge follows the world: the plots 20835 and
20836 stand at y 65 (+3, future_jatkasaari's guess from the 2021 height model), so the upper walks and the tops of
the slopes and seating steps come out at y 65 instead of the plan's +4.0…+4.2 (y 66).

## Water and fill

- Plan water that is still land in the world (the preloading peninsula in the south-east, the basin's north end):
  1 387 cells dug to the bed (y 52). Plan land that is water in the world: 3 543 cells filled (stone, dirt under
  soft surfaces).
- Strips of plan water within 3 m of land outside the plan are left as they are: they are the world's Melkinlaituri
  and Atlantinsilta quays, drawn up to 2 m too wide from older data, and belong to the streets.

## Edges and other features

- Writes only the cells the plan colours, plus the basin water inside the plan. Register buildings, future_jatkasaari
  buildings (ctx["label"]) and bridge decks are never touched; the plots' walks are left to future_jatkasaari.
- Its cells (and one cell round them) are ORed into ctx["tree_skip"]; the plan's trees are planted here.
- Built only when the whole plan (x 712–893, z 1367–1617, + 8 m) lies in the tile grid: tiles (0, 2) and (0, 3)
  both hold it and give the same blocks.
- Hitas Ahdinlaituri (landmark, after this feature) writes nothing over it; Saukonnokanallas (x < 440),
  Saukonpaadenpuisto (z < 1010) and the Melkinlaituri school (west of Melkinlaituri) are far outside its area.

## Choices and uncertainties

- Spot heights were read by eye from the map; their positions are good to about 1 m, the heights are the plan's.
- The upper walks and plot edges are 1 block lower than the plan (see Levels) to meet the plots as modelled.
- Tree species, heights and the planting mix are guessed (the plan shows only "havu-/lehtipuu" and
  "monilajinen istutus").
- Fitness equipment, benches and lamps are simple block shapes at the plan's symbol positions.
- The service building is only a space reservation in the plan; its form here is guessed.
- The pinkish paving is not in the legend; it is read as stone pavers.
- The basin bed (y 52) is the existing Ahdinallas bed in the world; the beach shallows are guessed (1:1.4).
