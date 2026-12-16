# Hyväntoivonpuisto, south part (as planned)

The big park in the middle of Jätkäsaari, between Länsisatamankatu (Rööriporkkana bridge) and Melkinlaituri:
park register parcel **9622** (YLRE, 36 000 m²). The 2026 orthophoto shows it as a building site with the main
paths laid out; the register knows only three areas, the lamps, benches, bins and wells. This feature builds it
the way the city's park plan draws it.

## Sources

| source | what | date |
|---|---|---|
| `data/raw/future/hyvantoivonpuisto_south/puistosuunnitelma.pdf` (not in git), <https://ahjojulkaisu.hel.fi/D80CFD4F-8F0E-CF1E-8DED-637226B00000.pdf> | "Hyväntoivonpuisto välillä Länsisatamankatu – Melkinlaituri, Puistosuunnitelma", drawing **VIO 5806/1**, 1:500, ETRS-GK25 / N2000, zoning plan 12331, Ramboll Finland Oy for Kaupunkiympäristön toimiala | 4.10.2017 |
| `data/raw/park/YLRE_Viheralue_alue.json` | parcel 9622 outline (the feature's write mask) | register 2026 |
| `data/raw/park/YLRE_Viherosat_piste.json` | 25 lamps, 31 benches, 2 bins in the parcel (built by `scripts/park.py`, kept) | register 2026 |
| `features/hyvantoivonpuisto_terrain` | ground levels: the plan's spot heights on the 2021 DEM (dem phase) | — |
| `data/work/ortho_1m.png` | 2026 orthophoto, for checking the georeference | 2026 |

## The drawing

One A4 page, the 1:500 plan printed reduced (1.4112 pt per m). It has **no text layer**: the PDF was flattened,
every line is a chain of 0.24 pt steps (268 000 vector paths), and the tree crowns, the brown safety surface, the
coordinate labels and the title text are 8 134 image fragments. So it is read as a raster (`trace_plan.py`):

1. **Georeference.** The three grid crosses on the page (7 pt grey crosses at page pt (106.80, 220.56),
   (318.48, 361.68), (177.36, 643.92)) carry the labels X = 6671400 / Y = 25495050, X = 6671300 / Y = 25495200 and
   X = 6671100 / Y = 25495100 (X = N, Y = E). A least-squares similarity fit (scale, rotation, shift):
   1.41120 pt/m, rotation 0.00005°, **residuals 0.001, 0.001, 0.000 m** (rms 0.001 m; the crosses are exactly on
   the 50 m grid). Independent check: the plan's park area against the register parcel 9622 (a different data
   set): the best overlap is at **zero shift** (searched ±4 m), and only 49 of 27 805 traced park cells fall
   outside the parcel, so the two agree within 1 m. The paths laid out on site (2026 orthophoto) follow the
   traced paths (see `plan_vs_model.png`, right panel).
2. **Two renders** at 10 px/m over world x 560..860, z 990..1460: one with all images removed from the content
   stream (vector surfaces only, no tree crowns over them), one whole.
3. **Surface classes** per 1 m cell: every pixel goes to the nearest legend colour; the cell takes the class that
   covers ≥ 30 % of it. Textured paving on white is told apart in a 3 × 3 m window by the share of its pattern
   colour (grey cobble outlines = natural stone, dark specks = stone dust, dark hatch = black setts). Inside the
   parcel the only big dark hatched mass (148 m²) is the black triangulated retaining wall at the Rööriporkkana
   landing (the black setts proper lie in Länsisatamankatu, outside the parcel); a 31 m² dark blob made by the
   conifer symbols of the west playground is left unclassified and filled from its neighbours. Play sand (LH) blobs under 40 m² are
   grey symbol fills (seating triangles, seat stones) and are left to the neighbours too. Lawn with green ink is meadow (lines,
   > 2 %) or transplanted heath (dots, > 7.5 %). The brown safety surface (TH) and the mint play lawn
   ("Lumenkasaus / Pelailu") are image fills: taken from the whole render where it differs from the vector one.
4. **Trees**: pixels the image layer adds in crown colours, smoothed into discs; distance-transform peaks
   (≥ 2.6 m apart, radius 1.2–4.5 m) are the trees, conifer if the crown is blue-green. 350 found in the traced
   box, 297 planted inside the parcel.

Objects the raster cannot give were read off the drawing by eye on renders with a world grid
(`data/work/hyvantoivonpuisto_south/w1..w6.png`, ±1 m): they are listed in `feature.py`.

## What the plan shows (south part, parcel 9622)

- **Paths**: a network of brown chip-sealed asphalt paths (Sirotepinta, ruskea, with a natural-stone divider
  strip): the east promenade "Raitti 2", the west edge and the cross paths of the north half; a grey stone-dust
  path (Kivituhka) zigzagging down the south half; mixed natural-stone paving (Luonnonkiveys, sekavärinen) at the
  plazas, the dining terrace, the kiosk reservation and the south plaza at Melkinlaituri; black setts by
  Länsisatamankatu (outside the parcel, not built here).
- **Blue cycle route** (Pyöräreitti, sininen sirotepintainen asfaltti) along the whole west edge, from the
  Rööriporkkana landing to Melkinlaituri.
- **Lawns** (Nurmikko A2): play/lounging lawns "+9.6 Pelailu- / oleskelunurmi", "+11.0", "+10.5", the south slope
  "Rinne" down to the seat terraces; a sunken play lawn used for snow storage ("Lumenkasaus, Pelailu", +7.0).
- **Planting**: shrub beds (Pensas), perennials / ground cover, ornamental grasses on the terrace edges
  (Koristeheinä), meadow with bulbs (Niittynurmi) under the tree groups, transplanted heath (Siirretty
  varvikkokasvillisuus) on the slopes round the sunken lawn; a stormwater swale with a stone bed and wetland plants
  along the west side (Hulevesiuoma, kivipinta / kosteikkokasvit); a wetland pool (Kosteikkokasvillisuus /
  hulevedet) at the south plaza.
- **Trees**: about 300 new trees, deciduous and conifers, in groups along the edges and round the lawns.
- **Play**: the west playground off Atlantinkatu (brown safety surface with play equipment, a water-play channel
  "Vesiuoma" on a blue safety surface with concrete plank bridges, a lawn mound "Kumpare", a timber deck and water
  play, sand play "Hiekkaleikki" with play sand, a ball-play area "+6.8 pelailu", a dining terrace with a canopy
  "Ruokailuterassi ja katos"); a multi-activity play frame on a loop "Leikki, monitoimiteline" with sitting steps;
  three fitness spots "Kuntoilu".
- **Other**: allotment / lounging area "Viljely, oleskelu" (green strips on stone dust), a kiosk reservation, black
  concrete seating platforms (triangles) by Länsisatamankatu, the black triangulated retaining wall at the
  Rööriporkkana landing, an art work "Taideteos" (blue pieces in the lawn), three natural-stone seat terraces and
  a 0.45 m stone wall on the south slope, a stage "Esiintymislava +4.45", raised planters with stone tops, seat
  stones "Istuinkivet" on the south plaza.
- **Furniture**: pole lamps 5/6 m, benches, bins, bike racks, deep-collection containers.
- **Levels**: spot heights and contours from +4.2 (Melkinlaituri) to +11.9 (kiosk), +7.0 in the sunken lawn.

## What is modelled

| plan | blocks |
|---|---|
| Nurmikko | grass, a few short grass |
| Pensas | grass + azalea leaves 1–2 high (20 % flowering) |
| Perenna / maanpeite | grass + flowers and ferns |
| Koristeheinä | grass + short grass and ferns |
| Niittynurmi | grass + short grass and flowers (45 %) |
| Siirretty varvikko | moss block + ferns, allium, some azalea |
| Sirotepinta, ruskea | packed mud |
| Kivituhka | light grey concrete powder (as in `park.py`) |
| Luonnonkiveys, sekavärinen | mix of andesite, stone, tuff, polished granite, cobblestone |
| Pyöräreitti, sininen | light blue concrete (as the blue route in the north part) |
| Turvakate, ruskea (TH) | brown concrete |
| Leikkihiekka (LH) | sand |
| blue safety surface (Vesiuoma) | light blue concrete |
| Kosteikko / hulevedet | one block of water on moss |
| Taideteos | light blue stained glass pieces, 1–2 high |
| Betoninen tukimuuri, musta (Rööriporkkana landing) | black concrete / polished blackstone, up to the highest open ground beside it (the street) |
| Viljely strips | coarse dirt beds with ferns and flowers |
| trees | `place_tree`: deciduous = oak (birch 30 %), height 5.5 + 1.3 × crown radius ± 1; conifer = spruce, 7 + 1.2 × r ± 1 |

Objects (`feature.py`, world coordinates read off the drawing): the stage (smooth-stone slab platform), three
raised planters (black stone rim) and two stone tops, the three seat terraces and the plaza wall (one block of
mixed natural stone along each line), three seat stones, seven black seating triangles, five play structures
(scaffolding frames), the stadium-shaped play frame loop (23 × 7 m), the timber deck, three concrete plank bridges
over the play channel, the dining terrace canopy (dark oak, 6 × 4 m) and four tables, three pull-up bars, and the
north half's lamps (20) and benches (9). South of z ≈ 1175 the register's own lamps, benches and bins (built by
`park.py`, which runs first) are kept: their positions match the plan's symbols within a block.

## Guessed / simplified

- Levels are the terrain feature's (plan spot heights on the 2021 DEM); contours inside the lawns are not traced
  again. Seat terraces, the plaza wall and the planter rims are one block on the local ground, not cut into the
  slope.
- The stormwater swale along the west side is a natural-stone strip, not a ditch; its two small bridges ("Silta")
  are left out. The wetland is one block of water.
- Play equipment, fitness bars and the dining canopy are generic block shapes at the drawn positions; the drawing
  shows their footprint only.
- North-half lamps and benches were read by eye (±1 m); a template match was tried and was not reliable on the
  flattened drawing. Bins, bike racks and deep-collection containers of the north half are not modelled.
- The kiosk (a reservation only) and the "Työkä"/sports labels without a symbol are not built.
- Tree species are not given in the plan: oak/birch/spruce by symbol type; a few trees under dense crown groups
  are missed or merged.
- Sirotepinta, ruskea → packed mud (the plan colour is light brown; `park.py` uses brown terracotta for the same
  material in the north part).

## Interaction with other features

- Runs in `pre_trees` at order 12, after `hyvantoivonpuisto` (10, register park, unchanged) and before
  `future_jatkasaari` (20, which leaves Hyväntoivonpuisto alone). It repaints only cells inside parcel 9622 that
  are not a building (label) or a bridge deck; it overwrote 3 253 blocks of `hyvantoivonpuisto` (OSM paths and the
  three register areas painted on this parcel).
- `hitas_ahdinlaituri` (landmark) overwrites 30 of its blocks at the east edge, next to its plot.
- It ORs the parcel into `tree_skip` (already there via `park_mask`): no generic trees.
- `hyvantoivonpuisto_terrain` (dem) gives its levels; nothing of it changes.

## Files

- `trace_plan.py`: reads the PDF (PyMuPDF; run with `helsinki-mc/.venv/Scripts/python.exe -I`), writes `plan.json`.
- `plan.json`: transform and residuals, class legend, 1 m class grid (`grid[x - 560][z - 990]`), trees.
- `feature.py`: the build. `compare.py`: makes `plan_vs_model.png` (plan | model top view | orthophoto with the
  plan's class edges).

## Check

`scripts/check.py hyvantoivonpuisto_south`: passes (nothing outside the area, tiles agree, no state without a
review colour); 52 510 blocks, bbox x 611..838, z 1023..1433, y 65..86; area stored `[609, 1021, 840, 1435]`.

Spot checks (from `compare.py`; ground block at y, object at y + 1):

| what | X | Z | y | block |
|---|---|---|---|---|
| stage | 773 | 1410 | 66 / 67 | polished andesite / smooth stone slab |
| seating triangle | 796 | 1049 | 67 | black concrete |
| black wall at the Rööriporkkana landing | 812 | 1069 | 76 | black concrete (top) |
| blue cycle route | 805 | 1115 | 71 | light blue concrete |
| stone-dust path | 745 | 1201 | 72 | light grey concrete powder |
| brown path | 725 | 1159 | 72 | packed mud |
| play frame loop surface (TH) | 707 | 1167 | 72 | brown concrete |
| play sand | 684 | 1181 | 70 | sand |
| art pieces | 759 | 1281 | 73 | light blue stained glass |
| wetland pool | 752 | 1397 | 66 | water |
| dining table | 686 | 1162 | 72 | spruce slab (top) |
| north-half lamp | 753 | 1058 | 70..73 / 74 | andesite wall posts / lantern |
