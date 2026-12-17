# M/S Megastar (Tallink Shuttle): research notes

Feature `megastar`. The ship is moored at its real berth: West Terminal 2 (Länsiterminaali 2), berth LJ7, on the east side of the T2 pier.
Scale is 1 block = 1 m.

Third-party material stays out of git. That covers deck plan PNGs, photos and ortho crops:
- downloads are in `data/raw/megastar/`
- crops and thumbnails are in `features/megastar/sources/`

Only derived data and our own renders are committed:
- `deck_plans.json`
- `megastar_side.png`, `megastar_top.png`, `megastar_decks.png`
- `review.png`

Legend: **[M]** = measured from a source, **[D]** = derived or computed from measured values, **[G]** = guess or design choice.

## Sources

| # | Source | Used for |
|---|--------|----------|
| 1 | Tallink, ship page: https://www.tallink.com/on-board/fleet/megastar | length 212.2 m, beam 30.6 m, 22 cabins, deck plan set (decks 3, 5–10), names of public spaces |
| 2 | Tallink deck plans, one PNG per deck: `https://image.tallink.com/image/upload//d_it:placeholder:placeholder.jpg/travel/fleet/megastar/deck-plan/megastar-deck-plan-NN.png`, NN = 03, 05, 06, 07, 08, 09, 10 (saved as `data/raw/megastar/deckNN.png`, not in git) | the whole interior layout: outlines, rooms, stairwells A/B/C, lifts, car lanes, exits |
| 3 | Wikipedia: https://en.wikipedia.org/wiki/MS_Megastar | GT 49,134, 12 decks, 2,800 passengers, 3,800 lane metres, 27 kn, LNG dual-fuel. Its beam of 36 m is wrong; source 1 says 30.6 m |
| 4 | CruiseMapper: https://www.cruisemapper.com/ships/Tallink-Megastar-ferry-1925 | same specifications, cross-check |
| 5 | Kalle Id, Kships blog, "Megastar interiors 27 January 2017": https://kships.blogspot.com/2017/01/megastar-interiors-27-january-2017.html | draught 7.1 m, 3,653 lane metres, 800 cars or 320 cars + 110 lorries, delivery 24 Jan 2017, Meyer Turku yard no. 1391, IMO 9773064, deck contents |
| 6 | aferry: https://www.aferry.com/ships/3w5upz/megastar/ | facilities list, cross-check |
| 7 | Wikimedia Commons, category: https://commons.wikimedia.org/wiki/Category:Megastar_(ship,_2017) | livery and exterior. Files used (thumbnails in `sources/p0–p8.jpg`, not in git): "Megastar - 20251209 - 13/14/19", "Megastar underway in Tallinn Bay Tallinn 13 August 2021 (cropped)" (main livery source, starboard side), "Megastar arriving in Tallinn 4 April 2017 (cropped)", "Megastar savupiipu" (funnel), "Sun deck, Megastar - 20240906 - 13", "Megastar, Tallinn 20240614", "Megastar.jpg" |
| 8 | Orthophoto 2026, Helsinki (pipeline `data/raw/ortho/*.jpg` at 0.25 m/px and `data/work/ortho_1m.png`) | berth: quay line, linkspan, gangway towers |
| 9 | Existing feature `features/victoria/` (Victoria I at LJ8) | hull and placement conventions, livery lettering style |

## Ship dimensions used

| item | value | |
|---|---|---|
| length overall | 212.2 m (transom s=0 to stem s=212.2) | [M] 1 |
| beam | 30.6 m (half 15.3) | [M] 1, 5 |
| plan half-breadths per deck and per metre | `deck_plans.json` `half_width`, scaled by 15.3/15.5 | [M] 2, traced |
| plan scale | 9.2 px/m. The plan hull length is ≈213 m, close to 212.2 | [D] 2 |
| plan x offsets per deck (px) | 3: 0, 5: 38.5, 6: 78.5, 7: 142, 8: 171, 9: 171, 10: 276. Each deck plan is cropped differently; aligned with stairwells A/B/C | [D] 2 |
| draught | 7 blocks: keel y 55, water surface y 62 (draught 7.1 m) | [M] 5 |
| deck floor heights (y) | 3: 65, 5: 72, 6: 76 (hoistable deck), 7: 80, 8: 86, 9: 91, 10: 96, 11 (funnel deck roof): 100, top roof 105 | [G]. Chosen for Minecraft headroom: car decks have 6 clear blocks, passenger decks 4 clear blocks. The real deck heights are ≈2.6–3 m (passenger) and ≈5–6 m (vehicle) |
| funnel | s 58–90, half-width 6.5, base y 97, top y 108, exhaust pipes to y 113 | [M] position from photo 7 (approx.) and the plan of deck 10, [G] heights |
| bridge | bridge room from s 182.8 forward, helm at s ≈ 188; wings clamped to 16 m from the centreline so they stay off the quay | [M] deck 10 plan, [G] clamp |
| stairwells | C s 50.4, B s 98.6, A s 154.0 | [M] 2 |
| superstructure aft end (deck 7/8) | s 15.9 | [M] 2 |
| rescue boat recess (deck 8) | s 67–89, inner half-breadth 12.3 | [M] 2 (plan recess) and 7, [G] depth |

## Berth placement (how it was measured)

- **Quay line.** The LJ7 quay edge was picked from the 2026 ortho. The fit is `x = −0.5336·z + 1879.56` (world coordinates; residual std 1.0 m) [M]. Direction (−0.4708, 0.8823), bearing ≈ 208°.
- **Linkspan.** The double linkspan face runs from ≈(944.2, 1759.6) to (969.2, 1772.9), 28 m wide and square to the quay. It meets the quay line at (941.44, 1758.13) [M].
- **Gangway towers.** They meet the quay ≈52 m and ≈153 m from that corner [M]. These match stairwells C (deck 7 starboard "Exit" on the plan) and A (deck 8 starboard "Exit"). This confirms starboard-side-to and stern-to-linkspan [D].
- **Fenders [G].** The hull side is 2.0 m off the quay line and the transom 1.0 m off the linkspan face.
- **Result [D]:**
  - transom centre (956.2, 1767.2), stem (856.3, 1954.4), heading 208.1°
  - written box x 853..970, z 1760..1955, y 55..114
  - `feature.toml` area is [851, 1758, 972, 1957]

## Deck by deck (what was built)

The interior follows the traced plans (source 2). Room names and their positions come from the plans [M]. Furniture is designed for Minecraft [G].

| deck | floor y | contents |
|---|---|---|
| 3 | 65 | Lower car deck, mainly lorries. Stern door to the lower linkspan; yellow lane lines every 3 m, lashing points, lamps. Ramp 3→5 on the port side (s 111–132). Stairwells A/B/C with lifts in closed lobbies. Parked block lorries and cars. |
| 5 | 72 | Main car deck, cars and lorries. Upper stern door. Ramp 5→6 (s 110–122) and 6→7 (s 126–138). Parked vehicles. |
| 6 | 76 | Hoistable car deck (mezzanine) along the centreline, cars only. Reached by the ramp from deck 5. |
| 7 | 80 | Car deck forward with ramp from deck 6, mooring deck (crew) forward. Aft: Traveller Superstore lower floor / Pre Order, with atrium stairs to deck 8 (s 22–34). Pet room. Passenger door C on the starboard side (gangway). |
| 8 | 86 | Traveller Superstore with shelves and checkouts, toilets, Coffee & Co (port and starboard), Lobby Shop, information desk at the A-entrance, luggage storage, Comfort Lounge, Business Lounge, toilets. Passenger door A on the starboard side (gangway), carpeted corridors, rescue boats outside in the recess. |
| 9 | 91 | Garden (winter garden) with stairs up to the sun deck, Sea Pub, Sitting Lounge, Game Room, Victory Bar, Fast Lane, Burger King, galley (crew), Delight Buffet with servery island, buffet kitchen, Children's Playroom, The Chef's Kitchen, toilets. |
| 10 | 96 | Aft: open sun deck (blue floor with lime squares, benches, glass windscreens, railings). Crew deckhouse [G], 17 cabins along a corridor, Drivers' Club, corridor to the bridge. Bridge with consoles, chairs, lodestone helm and windows; wings. Funnel deck with liferaft canisters and 2 MES stations. |
| 11 | 100 | Roof over deck 10 with funnel, lime "MEGASTAR" on both sides, radar mast. Exposed roof edges have railings. |

## Guesses and simplifications

- **Deck heights** (above) [G]. Deck 4 does not exist in the public plans, so deck 3's headroom also covers it.
- **Hull shape** [G]: bilge, bulbous bow, stern cut-up, flare. Only the per-deck half-breadths come from the plan.
- **Livery** [G], after photo 7: lime swooshes, red sine loops, navy "TALLINK", red "SHUTTLE", navy "MEGASTAR". Letter positions are approximate.
- **Crew areas** [G]: deck 7 bow (mooring), the deck 9 galley and kitchens, and the deck 10 deckhouse are closed simple rooms. Cabins: 17 built against 22 real ones, simple rooms.
- **Lifts** are ladder shafts behind iron doors with buttons. There are no working elevators in vanilla Minecraft.
- **Vehicles** are block models placed by a hash of the lane and slot.
- **Signs** can't hold text: the pipeline writes no block entities. The intended texts (English / Finnish) are in the build report `signs`, and deck numbers are built from blocks beside each lift.
