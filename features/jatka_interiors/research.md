# Jätkäsaari interiors: sources, fits and what is guessed

Seven blocks of flats in Jätkäsaari whose sales brochures publish floor plans of every storey (or of a
typical storey plus the ground and top storeys). Their insides are rebuilt from the plans; their exteriors
stay as build_buildings makes them (facade material, roof, parapet), only the windows move to where the plans
have them.

All sources are public web pages and PDFs, downloaded once into `data/raw/jatka_interiors/<dir>/` (shared,
not in git). Nothing from them is committed: the repository holds only the traced room grids
(`plans/<key>.json`, derived data) and our own renders (`images/`). Plan-vs-trace overlays are written to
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

## How the plans were traced (tools/, dev only, PyMuPDF)

`tools/trace_plans.py <key>` with the PyMuPDF venv (`helsinki-mc/.venv/Scripts/python.exe -I`):
1. The plan page is rendered without its text; walls are its dark grey/black pixels (coloured plot lines
   and fills dropped). The page's filled shapes give the plan's outline.
2. The outline is fitted onto the register footprint (rotation, scale, shift; FFT correlation, IoU).
   Melkinlaituri 4 is drawn at 1:300 (the printed scale fits: 1:300 found); the others were fitted freely:
   Atlantinkatu 10 1:185, Atlantinkatu 8 1:237, Azorit 1:484, Länsisatamankatu 39 1:192-1:200.
   The other storeys of a building reuse the first page's angle and scale and only search the shift.
3. On a 0.1 m world raster the plan's free space is split into rooms (door gaps closed by growing the walls
   0.6 m), every 1 m cell takes its room, and a cell becomes wall where a wall centre line crosses it or two
   rooms meet. Narrow contacts between rooms become doorways; facade cells with a gap in the plan's outer
   wall become windows.
4. Words of the plan name rooms (OH, KT, MH, KPH/KH, S/LH, WC, ET, VH, PRH, HISSI, LASITETTU PARVEKE ...)
   and fixtures (PY/ppk washing machine -> bathroom, JK/PA, APK -> kitchen); apartment labels (A12, B46)
   and their type strings (2h+kt+s) are kept.
5. The stair cores: a 4 x 4 block at the HISSI or PRH label of the typical storey (Atlantinkatu 10: at the
   stair drawn on page 6, given as a page point in config.py).

Fit quality (IoU of plan outline and footprint): Melkinlaituri 4 0.95 typical (0.28-0.80 on the setback
top storeys, whose plans cover only part of the footprint), Atlantinkatu 10 0.80-0.87, Atlantinkatu 8
0.86-0.90, Azorit 0.64-0.83, A-talo 0.92-0.94 (0.67 on storeys 7-14 and 0.42 on 15, the tower part only),
B-talo 0.69-0.92, C-talo 0.70-0.73 (its register footprint has a narrow strip towards B that the plan
does not show).

## What the feature builds (feature.py)

- Storeys: register count; the height under the base building's roof shared out, 3 blocks floor to floor
  and 4 for the lowest storeys when the base building is taller (mesh roofs, "Asuin- ja liikerakennus"). A storey is only built in columns whose
  base roof is high enough (setbacks of mesh-roofed buildings stay as they are).
- Walls white concrete, doorways 2 high, apartment entrance doors oak; floors birch (rooms), calcite (wet
  rooms), spruce (saunas), polished andesite (stair halls, common rooms), smooth stone (glazed balconies).
- Room types: the plan's names first (only if the room is small enough for that name); else per apartment
  the largest windowed room is the living room, the other windowed rooms bedrooms, a small windowless room
  the bathroom (and the sauna when the apartment type has "+s"), the windowless room at the entrance the hall.
- Furniture: beds (white_bed) and a wardrobe barrel per bedroom, kitchen counters (smooth quartz) and a
  fridge (iron block) in kitchens or along the living room when the plan has no separate kitchen, a sofa
  (spruce stairs) and rug (red carpet) in living rooms, a sink (cauldron) in bathrooms and WCs, benches
  (spruce slabs) and a stove (blackstone) in saunas, barrels in storage, bike racks (iron bars). Furniture
  never cuts a room in two or blocks a doorway.
- Lights: a light block under the ceiling of every room (more in big rooms) and over the stair landings.
- Stairs: in each core a 2 x 2 lift shaft (iron block) and a stone-brick stair winding round it: from each
  landing one step per cell up to the next storey, then flat to the next landing, which is at the same place
  on every storey.
- Reachability: each storey is walked from the landings; any room that cannot be reached gets the cheapest
  line of wall cells opened (preferring corridors over passing through another apartment). On the ground
  storey each stair hall gets a door to the street.
- Facade: the base building's wall block, glass 2 high where the plan has a window (a regular rhythm where
  the plan's windows were not found), iron-bar railings under the glazing of glazed balconies.

## What is guessed

- Room types where the plan prints no name (most of Melkinlaituri 4 and Atlantinkatu 8 print only flat
  labels and fixture codes): by windows and size, see above.
- The stair geometry: real stairs are straight flights beside the lift; here a spiral round a 2 x 2 lift
  at the lift/stair-hall label.
- 1 m blocks: walls are one block thick; on Melkinlaituri 4 (at 45 degrees) and the other rotated buildings
  the walls are block staircases and some thin rooms (closets, wet rooms) merge or vanish.
- Storeys without their own plan reuse the nearest plan (Melkinlaituri 4 storeys 3-5, Atlantinkatu 10
  storeys 3-7 share the typical plan, as the brochures say).
- Balconies outside the register footprint are not built (the feature writes only on its footprints).
- Basements are not built (the base world has none under these buildings).
