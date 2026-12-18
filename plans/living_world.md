# Plan: a living Helsinki

Goal: every house can be entered and lived in, villagers live and work in them, and the city supplies what
a player needs to live there. Status: proposal, nothing built yet.

## Where we start from (checked 2026-12-18)

- The register has 5,137 buildings and 87,520 flats in the box. About 1,800 are blocks of flats.
- A generic building is a shell: walls, windows, one floor slab per storey, light blocks. It has no stairs,
  no rooms, no furniture and usually no door.
- About 15 buildings have real interiors (Naurunkatu 1, Länsisatamankatu 39 B, the Hitas blocks, the school,
  the station, Parliament, the terminals, Megastar).
- The build writes blocks only. It cannot write sign text or chest contents yet (`mca.write_region` supports
  block entities, `build.py` does not pass them), and it writes no mobs.
- Every deploy deletes all mobs and bed/workstation records in the regions it replaces. The park animals are
  put back by commands afterwards, one at a time. That is too slow for thousands of villagers.
- Server: 10 GB, simulation distance 10 chunks, so mobs only "live" within about 160 m of a player.

## The four decisions to make first

1. **Where the living city runs.** A rebuild wipes villagers, chest contents and anything a player built.
   Recommended: keep `jatkasaari` as the clean creative model, and run the living city as its own world
   (working name `helsinki_live`) that is refreshed from the model one district at a time, only when asked.
   This is the same idea as the zombie game's copy world.
2. **How many villagers.** One per flat (87,520) is impossible. Recommended budget: 150–200 villagers within
   160 m of any player, which is about 1–2 per house and 6,000–8,000 in the whole map. Only those near a
   player cost anything. The pilot measures the real limit.
3. **Creative or survival.** "Livable" only means something in survival. Recommended: `helsinki_live` is a
   survival world with its own inventory, monsters off at first.
4. **Interiors from rules, not plans.** Brochure plans gave one clean building out of seven tried. For 5,000
   buildings the interiors must be generated from the register (footprint, storeys, number of flats, use).
   Buildings with real plans keep them.
   Owner's rule (2026-12-18): insides may be changed to suit villagers; floor counts and plans need not be
   accurate. Only the outside stays true to the city.

## Phases

### 1. Build tools (shared code, done once)
- Pass block entities from features through `build.py` to the region writer: sign texts, chest and barrel
  contents, lecterns, furnaces with fuel.
- Write mobs into the world files at build time (`entities/r.x.z.mca`) instead of summoning them by command.
- Check that villagers find beds and workstations after a deploy without manual steps.
- A walk test for any building: from the street door to every flat door, no jumping.

### 2. Generated interiors for every house
- **Blocks of flats:** street door at the OSM entrance, stair core with lift, corridor per storey, flats cut
  to the register's flat count and floor area, each with one front door. Rooms: hall, kitchen, living room,
  bedrooms, bathroom; sauna in newer buildings. Furniture along the walls, as in Länsisatamankatu 39 B.
- **Small houses and villas (Lauttasaari, Eira, Kaivopuisto):** one or two dwellings with an inner stair.
- **Ground floors:** shops, cafés, restaurants, pharmacies and offices where OSM maps them, with the real
  names on signs.
- **Other buildings:** offices, schools, daycares, churches, hotels, hospitals and sports halls each get a
  simple fitting layout. Storage and plant buildings stay shells.
- **Shared rooms:** bike room, laundry, common sauna, bin shelter in the yard.

### 3. Villagers
- **Homes:** one bed per villager in a flat near the street door; the other flats stay free for players.
- **Jobs from the map:** bakery and grocery → farmer and butcher; library and bookshop → librarian; church →
  cleric; harbour → fisherman; workshop → toolsmith, weaponsmith, armourer; clothes shop → shepherd and
  leatherworker; school → librarians; map shop or tourist office → cartographer. Each gets the right
  workstation at their workplace within reach of home.
- **Meeting points:** bells on Senate Square, Market Square, Narinkkatori, Hietalahti square and each
  district's main square.
- **Safety:** railings on balconies and quays, fenced roofs, no monster spawning, no iron-golem swarms,
  villagers kept out of Megastar's car decks and the tunnels' track beds.
- No real people: villagers get no names of living persons.

### 4. Resources: what a player needs to live
- **Food:** working farms on real allotment gardens and in parks, the Old Market Hall and Hakaniemi-style
  halls as trading places, fishing at the quays, kitchens with a stocked barrel.
- **Trade:** every villager job gives trades, so shops really sell things. Prices use emeralds; a bank on
  Aleksanterinkatu exchanges ores for emeralds through a cleric-style trader.
- **Materials:** a timber yard and a stone yard at the harbour with renewable supplies (tree farm, a small
  quarry outside the centre) so nobody has to dig up the city.
- **Homes for players:** a free flat is claimed by placing your bed; a lectern in each stairwell lists the
  flats.
- **Getting around:** the metro with powered rails and minecarts between the five stations, boats at the
  piers, horses at Kaivopuisto.

### 5. Ambient life
- Cats in courtyards, dogs in the dog parks, gulls stay imaginary.
- Market stalls on Market Square with trading villagers by day.
- Harbour: dockers at T2, crew on Megastar's bridge and in its cafés.
- Lit windows and street lamps so the city looks inhabited at night.

### 6. Rollout
1. **Pilot:** one Jätkäsaari block round Länsisatamankatu 39 (about 12 buildings, 30 villagers, 3 shops).
   Measure server load with 1 and 3 players, watch one full day and night.
2. Jätkäsaari and Ruoholahti.
3. Kamppi, the centre and Kruununhaka.
4. Punavuori, Eira, Ullanlinna, Katajanokka.
5. Lauttasaari.
After each step: spot checks, a load measurement, and a walk-through with you.

## Risks
- **Server load** is the main one. The villager budget and the pilot exist to find the limit early.
- **World size and build time** grow: every building gets many more blocks. Expect the full build to take
  about twice as long.
- **Villagers wander.** Open doors and stairs let them drift; some will end up in odd places.
- **Generated flats are not the real ones.** Layouts are plausible, not surveyed.

## Not in this plan
Real floor plans for more buildings, weather or seasons, moving trams, and the zombie game (its own world).
