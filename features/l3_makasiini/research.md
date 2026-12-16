# L3 Makasiini, Tyynenmerenkatu 6 (Lars Sonck 1924)

Tyynenmerenkatu 6, Jätkäsaari. A harbour warehouse by Lars Sonck: designed 1922, completed 1924. The model shows the
building as it stands in December 2026.

The renovation has not started. The City of Helsinki reopened the sale on 5 March 2026. The sales brochure (31.3.2026)
says the sheet-metal roof is renewed during 2026; the 2026 orthophoto shows the new grey sheet on the north and middle
parts of the roof, with the old rusty sheet still on the south part.

The outside is therefore the protected (sr-1) 1924 warehouse with a new grey roof. The insides follow the uses drawn in
AFRY's 2023 conversion drafts (restaurants, central hall, shops, offices, café round a new atrium, gym, gallery), as the
task brief asks for halls with uses. Those drafts keep the shell unchanged.

All web sources were accessed on 2026-12-16. Downloaded copies are in `sources/` (gitignored, local reference only).

## Sources

**Building register** (Helsinki rakennusrekisteri, building 103303986M, id 739988, building number 4265):
- type: Varastorakennus (warehouse);
- completed 1924, 4 storeys;
- kerrosala 14,935 m², volume 46,800 m³;
- plot 091-020-9906-0101.

The register polygon is the footprint used. Corners (world x, z): SW (1279.04, 908.69), NW (1267.96, 788.47),
NE (1296.98, 785.72), SE (1308.07, 906.16).

**Floor plans:** AFRY / Cobbleyard Real Estate, "L3-pohjat-06_2023.pdf", drawing L003, dated 17.5.2023, scale 1:200.
- Basement, F1–F4, and the column grid.
- Local copy: `data/raw/l3_makasiini/L3-pohjat-06_2023.pdf`. Online: https://www.l3makasiini.fi/wp-content/uploads/2023/08/L3-pohjat-06_2023.pdf

**History report:** City of Helsinki, "LIITE 02 HISTORIA: Satamamakasiinin L3 historiallinen arvo" (2019).
- Sonck, the mushroom-column frame, rendered ground floor, red-brick upper floors, the glass-block band under the
  eaves, end risalits with stair towers, loading doors, the stepped quay side, the 1964 lift machine room, the 1970 ramp.
- https://www.hel.fi/static/liitteet-2019/Kymp/Liitemateriaali_LIITE%2002%20HISTORIA%20Satamamakasiinin%20L3%20historiallinen%20arvo.pdf

**News item:** City of Helsinki, 5 March 2026, "The sale of the L3 storage building in Jätkäsaari continues".
- Its photo by Antti Pulkkinen (taken from the south-west in winter) is the main photo used for comparison
  (`sources/helfi_2026_pulkkinen.webp`).
- https://www.hel.fi/en/news/the-sale-of-the-l3-storage-building-in-jatkasaari-continues

**Sales brochure:** City of Helsinki, "Myyntiesite L3 Makasiini", 31.3.2026.
- 4 floors plus basement; 10,214 htm²; 14,935 brm²; building rights 11,000 k-m².
- The tower crane is sold with the building. Roof renewal in 2026.
- Oblique aerial from the east (`sources/esite2026_p4.jpeg`).
- https://www.hel.fi/static/kymp/tontit/kilpailut/20799_1_Jatkasaari_2026/Myyntiesite_L3_Makasiini.pdf

**Plot-search page** (updated 30.4.2026): https://www.hel.fi/fi/kaupunkiymparisto-ja-liikenne/jatkuva-tonttihaku-l3-makasiini-jatkasaari-0

**l3makasiini.fi** (Cobbleyard, 2021–2023 project site). Renders and interior mood images: L3_03, L3_Office_1,
L3_Gallery, L3_Gym and L3-sea. https://www.l3makasiini.fi/

**Wallpaper\*:** "L3 Design Dock" (Helsinki Design Week pop-up). Photo of the exterior and the interior halls.

**Helsinki City Museum photos (Finna):** download with
`https://finna.fi/Cover/Show?source=Solr&id=<id>&index=0&size=large`.
- `hkm.fe5d0df9-c898-4475-b4da-f644e15f572e`: 2021, vaccination queue on the east side, with the east facade and the
  crane. CC BY 4.0.
- `hkm.4c053b66-1962-44b9-861f-be495965ac7e`: 2024, aerial from the south-west. CC BY 4.0.
- `hkm.add49ae0-dca1-43e0-b94e-e1a68a2c9063`: 2022, the crane over the quay.
- `hkm.A09582F1-2832-4557-A32D-7D725D06542C`: 1924, L2 and L3 new. Public domain.
- `hkm.12073646-4B38-40F1-BFA4-BB3D61003AF9`: 1926, the harbour cranes. Public domain.
- `hkm.37456771…`, `hkm.7CF3A98F…`, `hkm.80AAB488…`, `hkm.9FFEFE9B…`: other harbour views.

**Finnish Heritage Agency photos (Finna)**, Galleria Huuto 2018, CC BY 4.0. They show the mushroom columns and the
stairwell: `museovirasto.A1BF9A1E…`, `DA3EA91C…`, `638D8782…`, `415F6129…`, `BA664401…`.

**Pipeline data:**
- orthophoto 2026 (`data/work/ortho_1m.png`);
- 2017 city mesh (roof heights);
- DEM 2021 (`data/raw/dem_2021_1m.tif`).

## Measurements

**Frame:** u is metres north along the long axis from the south gable; v is metres east from the west face.
- The long axis is 5.3° west of north.
- Register size: 120.7 × 29.1 m. The polygon area is 3,526 m²; the model footprint is 3,512 cells.

**Column grid** (plan L003): u = 5.25 + 4.8k (k = 0…23); v = 4.7, 9.4, 14.1, 18.8, 23.5. These are mushroom columns
(museum photos); the model has calcite columns with a cross-shaped capital.

**Stepped section** toward the quay, from the plans and the mesh:

| part | east face (v) | top (N2000) | model top |
|---|---|---|---|
| floor 1 | 29.1 m (terrace 5.5 m beyond) | F2 balcony, about 7 m | yg+4 |
| floor 2 | 26.0 m | F3 balcony, about 11 m | yg+8 |
| floors 3–4, middle | 23.5 m | mono-pitch roof, 15 m at the west eave to 18 m at the east | yg+12.5 … yg+15.5 |
| end blocks (u 0–10.5, 110.2–120.7) | 26.0 m | 19–20 m, plus the attic | cornice yg+16, attic to yg+18 |
| stair towers A (u 106–111) and B (u 10–15) | project 0.4–0.8 m west | 20–23 m | yg+18 |
| lift machine rooms, roof | u 34–40.5 / 81–88, v 10–22 / 10–16 | 21 m | yg+18 |

**Ground:** the street on the west is at N2000 3.5–4.1. The floor is at about 4.2. The east platform is at 4.0, the
quay at 3.0, the sea at 0. The basement ramp at the south end goes down to 2.0.

Model levels (world y = 62 + N2000):
- the street and floor-1 block is yg = 66;
- floors are at y 66, 70, 74 and 78, and the basement floor is at 62;
- the west eave is at about y 79; the roof at the east wall is at about y 82;
- the end-block cornice is at y 82, with the attic to y 84;
- the crane jib top is at y 94 (the mesh gives N2000 31, which is y 93).

**Stairs and lifts** (plan L003):
- stair A: u 106–111 on the west face;
- stair B: u 10–15 on the west face;
- stair C: u 82–86, v 13–23;
- stair D: u 34.5–39, v 13.5–23;
- lifts next to C and D;
- fire walls at u ≈ 39 and u ≈ 82;
- a new atrium through the floor-2 slab at u 55–66, v 11–21.6;
- the main entrance on the west at u ≈ 60.7.

**Crane:** a half-portal harbour crane on the quay at the north end (u 113.6–123.4). The mesh gives the portal at about
12 m, the machinery at 23–25 m and the jib top at 31 m (N2000). The crane is white, with a rust-red machinery house
(photos).

**Materials** (history report and photos):
- ground floor smooth yellowish render: smooth_sandstone;
- upper floors dark red fair-faced brick: bricks;
- light cornices and bands: calcite;
- doors green-grey: green_terracotta;
- the glass-block band under the eaves: alternating glass and brick;
- galvanised sheet on the lift machine rooms and the end-block attic: iron_block / light_gray_concrete;
- the renewed sheet roof: smooth_stone / smooth_stone_slab.

## What is in the model

**Exterior:**
- Register footprint, with the stepped east section, end blocks with a ribbed metal attic, and stair towers A and B.
- The mono-pitch main roof in light grey, with a west eave overhang. Two lift machine rooms on the roof.
- The one-storey entrance porch at the south-west.
- Windows per 4.8 m bay:
  - west floor 1: arched doors and small windows on alternate bays, and a glazed main entrance at u 60.7;
  - west floor 2: three narrow windows per bay;
  - the glass-block band at yg+11;
  - east: windows on floors 1–2 and closed loading openings (louvres or boarded) on floor 3, every second bay;
  - gables: a row of 8 windows on floor 2.
- The 5.5 m east loading terrace (timber deck) with a railing and three flights of steps down to the quay.
- The half-portal crane.

**Interior** (uses from the 2023 drafts):
- **Basement:** bike hall and storage cages.
- **Floor 1:** restaurants with tables, chairs and a bar counter (south); the central hall with planters; shops;
  the old customs office with a counter and desks (north).
- **Floor 2:** offices (south and north) with glass meeting rooms; a café round the atrium; a stair from floor 1 up
  through the atrium with a railing.
- **Floor 3:** a gym in the double-height west strip at the south (black floor, machines); a gallery with art walls in
  the west strip; offices on the east side; a plant room in the south-east corner.
- **Floor 4:** a gym with mats in the south end block; exhibition walls in the north end block; ducts in the low
  space under the main roof. The west strip under the low roof is open down to floor 3, as in the plans.
- **Structure and services:** four switchback stair cores from the basement to the top floor (C stops at floor 3, as
  in the plans); two lift shafts; the EI60 fire walls with door openings; invisible light blocks under each ceiling.

## Choices and uncertainties

- **Exterior:** the exterior is modelled unchanged, with a new grey roof, because no conversion had started by
  December 2026 (sale reopened March 2026; roof renewal only).
- **Interior:** the uses follow AFRY's 2023 drafts. They are a proposal, not built.
- **Storey height:** storeys are 4 blocks (floor plus 3 air), so the floors and roof stand about 1–1.5 m higher than
  the real building. The real storeys are about 3.5–4 m, and 3 air blocks is the minimum for a usable storey.
- **Roof colour:** the new roof is assumed to be light grey (smooth_stone). The colour is taken from the renewed
  parts in the 2026 orthophoto.
- **Window counts and positions:** these are approximate. They come from the 4.8 m bay rhythm and the photos, not
  from facade drawings (none found). The arched shape of the old loading doors cannot be shown at 1 m resolution;
  they are 3-wide door openings.
- **Crane:** the shape is simplified from photos. The jib is shown parked, raised toward the building.
- **Basement:** the extent (the full footprint) and the depth (floor at yg−4) are guessed. The plans show a basement
  but not its height.
- **Roof boxes:** the sizes come from the 2017 mesh. The windows on the south box are approximate.
- **East platform:** the edge railing and the step positions are guessed.
- **Stair cores:** they are built world-axis-aligned (the building is rotated 5.3°), with 4 steps per floor between
  landings, so the cores are about 5 × 8 m. This is larger than the real stairs but in the planned places.
