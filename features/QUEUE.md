# Feature queue

One row per feature being added or improved. Pick from **Ideas**. When an agent starts, move the row to
**In progress** with its branch. After review and merge, move it to **Done**. See docs/PIPELINE.md.

## In progress

| id | what | branch / agent | notes |
|---|---|---|---|
| megastar | M/S Megastar (Tallink) moored at West Terminal 2 berth LJ7: hull, livery, car decks 3/5/6/7 with vehicles and ramps, passenger decks 7-10 from the deck plans, bridge, sun deck, 3 stairwells + lifts | merged | live |
| saukonnokanallas | small-boat basin, dog park, parking, service building, winter swimming (plan VIO6485/1, 28.10.2025) | feature/saukonnokanallas, agent | runs after future_jatkasaari, inside the plan boundary |
| melkinlaituri_school | Melkinlaituri comprehensive school and daycare (YIT), detailed with yard and interiors | feature/melkinlaituri_school, agent | replaces the generic or zoning-plan copy on its plot |
| saukonpaadenpuisto | Saukonpaadenpuisto as built 2021 (WSP): granite shores, sea steps, landform lawn, timber decks, planting belts | feature/saukonpaadenpuisto, agent | replaces the generic park |
| rautatieasema | Helsinki Central railway station (Saarinen 1919) rebuilt from the register footprint, MFA plan, photos and the 2024 mesh: granite facades, clock tower, Lantern Carriers, main hall and side halls, presidential lounge, platform roofs, stair to Asematunneli | merged | live; stair to Asematunneli at x 2343-2347, z -598, floor y 59 |
| ahdinranta | Ahdinranta beach and shore, Valtamerilaituri, outdoor exercise area (plan 32037/2, 28.1.2025) | feature/ahdinranta, agent | runs after future_jatkasaari, around the Ahdinallas basin |
| l3_makasiini | L3 Makasiini, Tyynenmerenkatu 6 (Lars Sonck 1924 harbour warehouse, hybrid renovation by AFRY) | feature/l3_makasiini, agent | replaces the generic register/mesh building |
| eduskuntatalo | Parliament House, Mannerheimintie 30 (J. S. Sirén 1931): Kalvola granite, 14 Corinthian columns, steps, wings, session hall, Hall of State, lobby, offices (ready for review) | feature/eduskuntatalo, agent | replaces the generic register building 1031902037; 1978 C building and Little Parliament stay generic |
| hyvantoivonpuisto_south | Hyväntoivonpuisto south part (parcel 9622) as planned: paths, blue route, lawns, beds, heath, ~300 trees, playgrounds, stage, seat terraces, wetland (plan VIO 5806/1, Ramboll 4.10.2017) | merged | live; runs after hyvantoivonpuisto (pre_trees 12), only inside parcel 9622 |
| underground | Helsinki underground from published sources: metro tunnels and 5 stations with entrance shafts, KEHU service tunnel + parking cavern, Kluuvi tunnel, Kamppi bus terminal, Mallaskatu tunnel, Suomenlinna service tunnel, Kaisantunneli | merged | live |
| satama | Port of Helsinki: T2 with interiors, LJ7 linkspan and gangways to Megastar, check-in, marshalling, quay furniture (LJ5-LJ8, LHB-LHD, EO1/EO2, EMA, EKL/EK6/EK7, ERA), Olympia terminal and Katajanokka K8 rebuilt | merged | live |
| jatka_interiors | real floor-by-floor interiors from published vector floor plans, second pass: Länsisatamankatu 39 B (HASO Atlantinkaari B), 8 storeys, 42 of 43 register flats as rooms with one entrance each, no walls opened; the other 6 first-pass buildings dropped (see research.md) | merged | live |
| living_city | living Helsinki rolled out to the whole map (plans/living_world.md phases 2-4): the pilot's generator for every plain register building (flats, houses, offices, schools, hotels, churches, halls, shops), villagers with a density cap, one workstation each in their own building, bells, vegetable plots, OSM shop names; replaces living_pilot | feature/living_city, agent | merged; draft on purpose (built only with --drafts); live in helsinki_live since 2026-12-20; changes scripts/check.py (--tiles=) |

## Ideas

| id | what | sources to start from |
|---|---|---|
| | | |

## Done (live)

| id | what |
|---|---|
| future_jatkasaari | planned Jätkäsaari: Saukonlaituri, Melkinlaituri, Keskuskortteli, parks (zoning plans); the uncertain Tyynenmerenkatu 29 tower (y 180) stays, user decision 2026-12-16 |
| hyvantoivonpuisto | Hyväntoivonpuisto park: plan terrain, paths, play areas, trees |
| kuplahalli | Kuplahalli sports dome |
| bunkkeri | Bunkkeri swimming and sports centre (as it will be) |
| victoria | M/S Victoria at West Terminal 2, berth LJ8 |
| naurunkatu1 | Naurunkatu 1 |
| skywheel | SkyWheel Helsinki at Allas Sea Pool |
| hitas_aruba | As Oy Helsingin Aruba (Hitas) |
| hitas_atolli | As Oy Helsingin Atolli (Hitas) |
| hitas_ahdinlaituri | As Oy Helsingin Ahdinlaituri (Hitas) |
