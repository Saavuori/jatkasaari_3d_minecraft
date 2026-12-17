# Jätkäsaari interiors: sources, method and what is guessed

Second pass (vector plans). The first pass traced seven blocks of flats from rendered plan pixels; review
found the result unreadable (1-block wall fragments, merged flats, ~900 walls opened between flats). This
pass rebuilds the plans from the PDFs' vector paths instead and keeps only the building where that gives a
clean result: **Länsisatamankatu 39 B (HASO Atlantinkaari, B-talo)**. The other six are dropped for now (see
"Dropped buildings"). The exterior stays as build_buildings makes it (facade material, roof, parapet); the
windows of each storey are glass in front of living rooms, bedrooms and kitchens.

All sources are public web pages and PDFs, downloaded once into `data/raw/jatka_interiors/<dir>/` (shared,
not in git). Nothing from them is committed: the repository holds only the derived room grid
(`plans/l39_b.json`) and our own renders (`images/`). Plan overlays and fit caches are written to
`sources/` (not in git).

## Buildings

| key | address | register id (vtj_prt) | completed | storeys / flats (register) | plans used |
|---|---|---|---|---|---|
| melkinlaituri4 | Melkinlaituri 4 / Atlantinkatu 23 (Heka rental, Asuin- ja liikerakennus) | 880630 (104143443W) | 17.4.2026 | 8 / 70 | brochure p14 1st, p15 2nd, p16 3rd-5th, p17 6th, p18 7th, p19 8th storey, 1:300 |
| atlantinkatu10 | Atlantinkatu 10, "Atlantinkaari" (SATO) | 794877 (103639446X) | 27.11.2019 | 8 / 33 | brochure p4 1st, p5 2nd, p6 3rd-7th, p7 8th storey, "not to scale" |
| atlantinkatu8 | Atlantinkatu 8 (Asuntosäätiö, right-of-occupancy, Asuin- ja liikerakennus) | 879466 (1039430398) | 11.4.2025 | 8 / 83 | brochure p13-p20: every storey 1-8, "suuntaa antava mittakaava" |
| azorit | Azorienkuja 1, As Oy Jätkäsaaren Azorit (Asuin- ja liikerakennus) | 875083 (1037439235) | 27.5.2021 | 7 / 74 | pre-marketing brochure p9 (1st), p10 (2nd, 3rd), p11 (4th, 5th), p12 (6th, 7th); small scale |
| l39_a | Länsisatamankatu 39, HASO Atlantinkaari, A-talo | 877117 (103870750B) | 21.6.2023 | 15 / 102 | brochure p20-p34: every storey 1-15 |
| l39_b | Länsisatamankatu 39, HASO Atlantinkaari, B-talo | 877118 (103870751C) | 21.6.2023 | 8 / 43 | brochure p36-p43: every storey 1-8 |
| l39_c | Länsisatamankatu 39, HASO Atlantinkaari, C-talo | 877116 (103870752D) | 21.6.2023 | 6 / 25 | brochure p45-p50: every storey 1-6 |

Architects and dates as printed in the brochures:
- Melkinlaituri 4: Arkkitehdit Kirsi Korhonen ja Mika Penttinen Oy, brochure 27.10.2025 (Heka).
- Atlantinkatu 10: brochure by SATO, 5/2018.
- Atlantinkatu 8: brochure by Asuntosäätiö, plans dated 11.9.2023.
- Azorit: pre-marketing brochure 18.1.2019 (Kiinteistömaailma), As Oy Jätkäsaaren Azorit.
- Länsisatamankatu 39: Arkkitehtiryhmä A6 Oy, plans dated 11.5.2021 (HASO, Helsingin Asumisoikeus Oy).

## Source links

- Melkinlaituri 4 brochure: https://www.hekaoy.fi/app/uploads/Melkinlaituri-4-esite.pdf
  (object page https://www.hekaoy.fi/kohde/melkinlaituri-4/, flat sheets
  https://www.hekaoy.fi/app/uploads/kohteet/8d59d95c-0a24-4c7e-bb0d-d41676cd8283/attachments/Pohjakuvat.pdf)
  -> `data/raw/jatka_interiors/melkinlaituri4/`
- Atlantinkatu 10 (Atlantinkaari, SATO):
  https://assets.ctfassets.net/z7ety0aygnfq/3uyn14XQGkMcqAs8awOUaO/399771dffe64dce31363454fcad0777f/Atlantinkaari_esite_052018_light.pdf
  -> `data/raw/jatka_interiors/atlantinkatu10/esite.pdf`
- Atlantinkatu 8 (Asuntosäätiö): https://www.asuntosaatio.fi/app/uploads/2024/01/Esite-Atlantinkatu-8.pdf
  -> `data/raw/jatka_interiors/atlantinkatu8/esite.pdf`
- Azorit: https://www.kiinteistomaailma.fi/km/uudiskohteet%202/%20J%C3%A4tk%C3%A4saaren%20Azorit/Ennakkomarkkinointiesite%2018.1.19.pdf
  -> `data/raw/jatka_interiors/azorit/esite.pdf`
- Länsisatamankatu 39 (HASO Atlantinkaari, brochure and building description):
  https://haso.fi/app/uploads/2024/02/Lansisatamankatu-39-Esite-ja-rakennustapaseloste.pdf
  -> `data/raw/jatka_interiors/lansisatamankatu39/esite.pdf`
- Building register (footprints, storeys, flats, completion): `data/raw/Rakennukset_alue_rekisteritiedot.json`.

Found but not used (only single-flat sheets or raster plans; candidates for a later round):
Länsisatamankatu 37 (Heka, raster plans per house, https://www.hekaoy.fi/kohde/lansisatamankatu-37/),
Bahamankatu 8 (Lumo/Peab brochure with two rotated plans per page,
https://assets.ctfassets.net/hxzymevk2hfq/6XLAnO41fK6Z7TD3LgeV6f/d14f602f45b4ffcc150ed29cdd585531/bahamankatu8_markkinointiesite.pdf),
Livornonkatu 7, Atlantinkatu 11, Tahitinkatu 1, Tongankuja 1, Kanariankatu 3 (flat sheets only).

## Result (final build, `build.py --feature jatka_interiors --no-write`)

| building | storeys built | flats found | register flats | share | rooms | doorways | flat entrances | walls opened |
|---|---|---|---|---|---|---|---|---|
| l39_b (Länsisatamankatu 39 B) | 8 | 42 | 43 | 98 % | 112 | 105 | 42 (one per flat) | 0 |

Per storey (plan page -> flats): 1st (p36) 2 (B104 and one unlabelled flat), 2nd (p37) 5, 3rd (p38) 5,
4th-8th (p39-p43) 6 each. The one register flat not found is on the 2nd or 3rd storey: those plans show 5
labelled flats, the register average is 5.4 per storey.

## Dropped buildings (first pass only, not built now)

| key | register flats | why dropped |
|---|---|---|
| melkinlaituri4 | 70 | plan drawn at 44 deg to the world; walls are fills of many triangles; only 10 of 70 flats came out with an entrance |
| atlantinkatu10 | 33 | no flat fills, "not to scale" plans; 5 flats with an entrance |
| atlantinkatu8 | 83 | flats found by fill, but their entrances were cut off by kitchen and wardrobe double lines read as walls; 32 flat-storeys reachable |
| azorit | 74 | plans at 1:~600, partitions below the 1 m grid; 23 flat-storeys |
| l39_a | 102 | the plan pages are drawn at different places on the page (fit IoU 0.42-0.94) and the 15-storey tower has a 23 deg wing; whole storeys lost |
| l39_c | 25 | the stair hall fills with stair-tread double lines; the register outline is bigger than the plan; 10 flat-storeys |

All of them need per-building tuning of the partition detector (or a finer than 1 m grid); the sources and
fits stay listed above for a later round.

## How the plans were traced (tools/vector_plans.py, dev only, PyMuPDF)

`<helsinki-mc venv>/python -I features/jatka_interiors/tools/vector_plans.py l39_b` (about 15 s; uses
`config.py`, `register.py`, `pdfplan.py` and, for the page fit and the room words, `trace_plans.py`):

1. **Fit.** Each plan page is fitted once onto the register footprint (similarity transform: scale, rotation,
   shift; FFT correlation of the plan silhouette with the footprint). L39 B: 1 pt = 0.0678 m (1:~190 on
   the page), rotation 90 deg, IoU 0.90 (p36 0.69: the ground floor plan is smaller than the footprint).
2. **Walls as vectors.** The page's dark filled paths (concrete walls) are painted in page order into the
   building frame (the plan turned to its own wall axes; for L39 B these are the world axes) at 5 cm; light
   partitions are the pairs of parallel dark strokes 7-20 cm apart with about the same extent (the two faces
   of a wall). A line element 0.8 m long along each axis keeps the straight wall pieces; each becomes a
   segment (axis, centre line, from, to); pieces less than 0.35 m apart are merged into lines.
3. **Snap.** The plan is shifted (here 0.22 m, 0.38 m) so the wall centre lines fall on 1 m cell centres,
   lines are drawn as cells, gaps under 1.5 m in a line are closed, free-standing stubs up to 2 m are dropped.
4. **Rooms** are the closed regions of that grid. Rooms under 4 m2 (wet rooms under 2 m2) join the
   neighbour of their own flat they share most wall with (the minor partition between them goes).
5. **Flats** come from the plan's flat fills (each flat is a pastel area, the corridor and stair are white):
   a fill covers a cell when it covers 40 % of it; a room belongs to the fill under most of its cells, a room
   that spans two fills is split by a wall where the fills meet; the fill's label (B111, "4H+KT+S") names
   the flat. Rooms without a fill are common (stair hall, corridor, storage).
6. **Doorways** are where the plan draws a door swing (a quarter circle: the doorway is half a leaf from the
   hinge) over a wall between two rooms, and the 0.6-1.5 m gaps of a wall line. Then: no doorway between two
   flats; exactly one doorway between each flat and the common area (the one from the hall first); a flat
   or room without one gets one where it shares a wall with the stair hall / its own flat (through at most
   4 wall cells, walls inside the flat's own fill do not count). No wall between flats or to the outside is
   ever opened.
7. **World.** Every world cell takes the frame cell under its centre (whole cells; for L39 B frame and world
   coincide); where the plan's outer wall lies inside the register outline the rooms reach the facade;
   leftover wall masses go to the one room they border. The stair core (4 x 4: a stair winding round a 2 x 2
   lift) is placed where it covers most stair-hall and wall cells, no flat cell and no doorway, without
   cutting the hall in two; its landing faces the hall.

`--dump` prints the world grid of the first page, `--cores` the core candidates.

## What the feature builds (feature.py)

Per storey (slabs every 3 blocks under the base roof, spare blocks to the lowest storeys): floors by room
type (birch living rooms, bedrooms, kitchens, halls; calcite bathrooms; spruce saunas; andesite stair hall
and corridors), white concrete inner walls, oak doors in every doorway (wall above), glass in the facade in
front of living rooms, bedrooms, kitchens and common rooms (two of three cells), ceiling lights in every
room. Furniture against the walls: a kitchen line on the longest wall (fridge = iron block, counters =
smooth quartz, sink = cauldron; in the living room when the flat has no separate kitchen), beds with the
head to a wall and free floor beside them plus a wardrobe (barrel), a sofa (spruce stairs) with its back to
a wall and a rug in front, sink and WC in bathrooms, stove (blackstone) and benches (spruce slabs) in the
sauna, barrels in storage rooms. Nothing in front of a doorway; every room stays in one piece. The stair
core: stone-brick stairs round an iron-block lift shaft from the ground floor to the top storey, a street
door in the facade next to the ground-floor stair hall.

## What is guessed

- The 1 m grid: a 1.6 m corridor is one block wide, a 2.2 m bathroom one or two; rooms under 4 m2 are merged
  into their neighbour (so many WCs, wardrobes and some bathrooms disappear into halls).
- The triangular wing (B114, B120, ...): its walls are diagonal, which this pass does not draw; the flat is
  one or two big rooms.
- Room types come from the plan's words (OH, KT, MH, KH, S, ET, VH, PARV, ...) when the word falls in the
  room, otherwise from windows and size.
- The stair core is a generic 4 x 4 block; on L39 B it sits at the east end of the corridor, beside the
  plan's stair.
- Storey heights: the base building's roof shared out (3 blocks each).
