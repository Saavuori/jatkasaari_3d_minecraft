# Melkinlaituri comprehensive school and daycare

Melkinlaiturin peruskoulu ja päiväkoti, Tulimaankatu 4 / Samoankuja, Jätkäsaari, Helsinki.
Block 20085 (Y, public buildings), local plan 12500 (12.3.2019). Built by YIT under a life-cycle contract,
with Verstas Arkkitehdit as architect. Construction started in early 2025. It is to be in use in May 2027 and
in operation from August 2027. Status in the world: draft, built as if finished.

## Sources (read 2026-12-16 unless noted)

| what | where | used for |
|---|---|---|
| YIT project page | https://www.yit.fi/melkinlaituri | about 8,200 brm²; 550 pupils and 250 daycare children; done late spring 2027; 20-year service period; solar ≥30 % of property electricity; "functional yard with adventure courses"; image credits Verstas Architects |
| YIT English page | https://www.yit.fi/en/projects/melkinlaituri-elementary-school-and-daycare-centre-helsinki | start early 2025; reused hollow-core slabs (about 350 m²); low-carbon concrete |
| City council decision HEL 2024-003973, 28.8.2024 §152 | https://ahjojulkaisu.hel.fi/5DCA57C1-9028-C6CF-ABC3-91B6C5600006.pdf, case page https://paatokset.hel.fi/fi/asia/hel-2024-003973 | 8,183 brm², 7,085 htm², €38.98 M; gym 350 m²; school yard 2,278 m²; daycare yard 1,717 m²; in use 5/2027 |
| Project plan (hankesuunnitelma) 20.3.2024 | https://ahjojulkaisu.hel.fi/66F7D2C4-E3D2-C75E-B74D-8E60AEC00000.pdf | address, plot, plan 12500 |
| "Havainnekuvat ja pihasuunnitelma" (renders and yard plan), attachment to the 2024 decision | https://ahjojulkaisu.hel.fi/DB8D003E-6FEE-CF94-BE80-901055600001.pdf | the three renders and the yard plan (page 4, saved as `sources/yard_plan.jpg`) |
| Subcommittee decision 18.4.2024 (service provider YIT; architect Verstas Oy) | https://paatokset.hel.fi/fi/asia/hel-2024-003973/412ac80d-fb1f-418a-bd9d-837d5b69a3d3 | architect |
| Preliminary space programme 6.9.2023 | https://ahjojulkaisu.hel.fi/43EFC3C0-D451-C20B-96F3-8AD019000002.pdf | 26 home bases for 550 pupils; daycare 245 places in 5 group areas; dining hall, gym, kitchen |
| City news 17.6.2024 | https://www.hel.fi/fi/uutiset/jatkasaaren-uuden-koulun-ja-paivakodin-hankesuunnitelma-etenee-valtuustoon | background |
| Building register (Rakennukset_alue_rekisteritiedot, in data/raw) | id 881521 Opetusrakennus, footprint about 4,153 m², no storey count, record created 2025-11-11; id 881522 "Muu rakennus" 67 m² (waste shelter) | footprint of every mass |
| Plot register (Kaavayksikot 09102000850001) | 8,845 m², building right 11,000 k-m² | yard outline |
| Orthophoto 2026 (data/raw, as `ortho_1m.png`) | | check of the footprint and roofs |

Saved pictures (`sources/`, resized to ≤1200 px):
- `render_verstas_architects.jpg`: aerial view from the SW. Source: https://www.yit.fi/globalassets/images/projektisivut/melkinlaituri/yit_melkinlaiturin_koulu_ja_paivakoti_kuva_verstas_architects.jpg (also in the Ahjo PDF).
- `render_verstas_architects_2.jpg`: view from Tulimaanpuisto (`..._2.jpg`).
- `render_verstas_architects_3.jpg`: night view of the gym corner on Naurunkuja, with the sea-horse brick figure and the blue entrance (`..._3.jpg`).
- `aerial_2025-10-06.jpg`: YIT drone photo of the site, 6.10.2025: https://www.yit.fi/globalassets/images/projektisivut/melkinlaituri/6.10.-ilmakuva.jpg
- `photo_2026-12-01_canopy.jpg`: YIT site photo, 1.12.2026. Shows the wooden canopy on round columns and the light grey brick. Source: https://www.yit.fi/siteassets/white-papers/whatsapp-image-2026-12-01-at-13.25.11.jpeg
- `photo_2026_green_roof.jpg`: YIT site photo of the green roof being laid. Source: https://www.yit.fi/siteassets/white-papers/mediasisalto-21.jpg (date not given; 2026)
- `yard_plan.jpg`: page 4 of the "Havainnekuvat ja pihasuunnitelma" PDF.

`compare.jpg`: the aerial and night renders next to the model, seen from the same directions.

## Frame and coordinates

Local frame: origin is the north corner of register 881521, at E 25494907.3, N 6671033.0 = world (507.3, 1467.0).
+a runs along the Naurunkuja face (SE) to the east corner, world (521.0, 1491.1). +b runs along the
Samoankuja face (SW). Conversion: x = 507.3 + 0.494a − 0.869b, z = 1467 + 0.869a + 0.494b.

The yard plan was georeferenced by an affine fit on the four plot corners (residuals 0.1–1.3 m). Yard features
are placed from that fit. The building outline in the plan is about 5 m smaller on the west than the
register footprint (the plan is from 2024; the register records the building as built). The register is used for the building.

## Measurements

Footprint: the register polygon 881521, split into masses along the lines the renders show. Sum 4,136 m²,
against 4,153 m² in the register.

| mass | what | storeys (height m) | footprint m² | source of the split |
|---|---|---|---|---|
| GYM | north corner on Naurunkuja: entrance hall and changing rooms below, gym hall (about 350 m²) above, blank brick wall with the sea horse | 2 (5 + 8) | 418 | night render; space programme (gym 350 m²) |
| N3 | main block: dining hall and kitchen on the ground floor, learning spaces above | 3 (5 + 4 + 4) | 1,304 | aerial and park renders: three storeys, solar roof |
| M2 | middle wing behind the roof terrace | 2 (5 + 4) | 529 | aerial render: green roof one storey below N3 |
| T1 | one-storey podium with a roof terrace, reached by the sitting stair | 1 (5) | 165 | park render (stair, blue doors), yard plan |
| S1 | daycare wing along Tongankuja, canopy toward its yard | 1 (5) | 1,720 | aerial render: long low green roof; space programme |
| W | waste shelter, register 881522 | 1 (3) | 67 | register |

Gross area in the model is about 7,700 m², against 8,183 brm² in the council decision. Part of the gap is
technical space that is not modelled.

Heights: the ground floor is 5 m (a school ground floor with a kitchen and dining hall, about 4.5–5 m), upper floors 4 m.
The gym is 8 m clear, a usual height for a 350 m² school gym. Top of N3 and the gym at y 78 (build report `top_y`).

Materials:
- walls: light grey brick (photo 1.12.2026, renders) → `calcite`
- sea horse: darker brick relief → `polished_andesite`
- canopy and columns: round light columns → andesite wall posts
- roofs: solar panels on the three-storey block (YIT: solar ≥30 %) → engine solar rows on `gray_concrete`; green roofs on the low wings (renders, photo) → `moss_block`; terrace → `smooth_stone`
- entrances: blue entrance recesses → `blue_concrete`

Yard (yard plan, school yard 2,278 m² and daycare yard 1,717 m² in the decision):
- paving: light paving (`polished_andesite`) and asphalt paths (`gray_concrete`)
- fitness: gravel oval with fitness bars
- play: sand-turf ovals with a climbing dome, an adventure frame with a bridge, a carousel and two swing frames
- rain gardens
- daycare: a 2-block iron-bar fence round the daycare yard with two gates, a sandbox, a play house in an asphalt ring, swings, a carousel
- planting: a planting strip along Samoankuja, about 15 trees, shrubs, benches, lamps

## Choices and uncertainties

- **Storey counts and heights are inferred** from the renders and the drone photo. No drawings with levels are published.
  Three storeys for the main block and one for the daycare wing are clear in the renders; the two-storey middle
  wing is less certain.
- **Ground level: y 65** (+3 m), to meet the streets around, which future_jatkasaari paves at y 65. The yard plan
  has spot heights of about +5.5 to +6.5. If the streets are raised later, raise `gb` and `site.ground`.
- **The multi-use court (13 × 23 m, sand-filled turf) at the west corner is left out.** It lies at world x 414–441,
  inside the saukonnokanallas area [120, 1220, 440, 1600]. The yard is clipped at x 441, so the plot's west
  strip (about 800 m²) is not touched by this feature. The court is listed in building.toml as a yard item, but it
  falls outside the clipped yard and is not painted. If saukonnokanallas narrows its box, extend this feature's
  area to x 412 and drop the clip.
- **Interior is invented**: corridors and classrooms on the upper floors of N3, kitchen and dining hall below, gym
  changing rooms, corridor and group rooms in the daycare wing. There are two stair cores. Room sizes follow the space
  programme only loosely.
- **Windows**: the count and rhythm were read from the renders (2 m wide, staggered per storey). Exact positions are not known.
- **Sea horse**: drawn by hand as 13 × 8 blocks from the night render. Its place on the wall (about 9–22 m from the corner) is approximate.
- **Yard equipment** is simplified to Minecraft-scale stand-ins. Their positions come from the georeferenced plan (±1–2 m).
  The trees are young trees, smaller than in the renders.
- The waste shelter (881522) is kept as a small timber box on the service yard.
- No new block states. check.py reports 8 cells that future_jatkasaari wrote earlier (at the plot edge) and this feature overwrites.
