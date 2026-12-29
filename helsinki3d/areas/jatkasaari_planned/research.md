# Jätkäsaari as planned: where it comes from

The plots, storeys, building types and rules were worked out in the Minecraft project of this repository and are reused
by `pipeline/import_jatkasaari_plan.py`:

| Part | Source |
|---|---|
| Plots, permitted floor area, storeys | the city's zoning plans (WFS `Kaavayksikot`, CC BY 4.0) and plan texts, collected in `features/future_jatkasaari/future_jatkasaari.py` |
| Aruba | the builder's sales brochure, see `features/hitas_aruba/` |
| Melkinlaituri school | published drawings, see `features/melkinlaituri_school/` |
| Ground heights | the city's elevation model 2021 |

Known from the sources: where the blocks are, how many storeys, what is street, yard and park.

**Made up by rule:** facades, windows, balconies, colours, how a block is divided into buildings, and where each tree
stands. They are seeded by plot, so they stay the same from build to build, but they are not anybody's design.

Hitas Atolli and Ahdinlaituri are left out: the building register has finished buildings on their plots, and those are in
`areas/new_buildings/`.
