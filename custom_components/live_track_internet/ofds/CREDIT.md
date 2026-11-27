# Terrestrial fibre routes from the Open Fibre Data Standard's public data: credit and permission

`ofds_spans.json.gz` in this folder is built from the network data published by the Open Telecoms Data project in
the Open Fibre Data Standard (OFDS) format:

> Source: https://ofds.info (Open Fibre Data Standard). Repository https://github.com/Open-Telecoms-Data/OFDS-public-data, commit `fd9b7fc`,
> every `*_ofds-spans_*.geojson`.

**Permission:** re-published with the explicit permission of Steve Song (Internet Society), given by email on
27 November 2026, who asked that https://ofds.info be credited as the source. The source repository carries no
licence file. This file is **not** covered by Live Track Internet's MIT licence; anyone who wants to re-use the data
should take it from the source and read its terms there.

**What the data is:** each network was digitised by the OFDS project from a map the operator, a regulator or a
report made public. The project says the routes are approximations, not authoritative network records: points of
presence may be approximate and the routes between them are often notional, in several networks guessed from
driving directions. Each operator's README in the source repository names the map it was drawn from.

**What Live Track Internet changed:** kept only the lines and whether a span is operational (no name, operator,
owner or other property reaches this file); rounded the coordinates to 3 decimals (about 110 m); dropped
repeated points; simplified each line to within one rounding step (0.001 degree, latitude-scaled); left out
2 spans with one point left and 57 spans repeated. Nothing was added to or corrected in the data.

**On the map:** the Terrestrial links layer, beside ITU's links, off until the box is ticked; operational spans
plum, spans with no status grey; not clickable. The credit line names ofds.info.

Built by `tools/build_ofds.py`: 36 networks in 31 countries, 3,136 spans (2,763
operational, 373 with no status), 3,077 drawn; 140,371 coordinate pairs in, 37,097 kept.

| Country | Operator | Network | Spans | Drawn |
|---|---|---|---|---|
| Angola | Angola Telecom | Angola Telecom | 40 | 40 |
| Australia | Vocus | Vocus National Network | 30 | 30 |
| Botswana | Bofinet | Bofinet | 114 | 57 |
| Brazil | Eletronet | Eletronet Network | 169 | 169 |
| Bulgaria | GCN | GCN Bulgaria | 40 | 40 |
| Cameroon | Camtel | Camtel | 50 | 50 |
| Canada | Bell Canada | Bell Canada Network | 77 | 77 |
| Canada | Dempster Fibre | Dempster Fibre Line | 3 | 3 |
| Canada | Mackenzie Valley Fibre Link | Mackenzie Valley Fibre | 6 | 6 |
| Canada | NorthWestTel | NorthWestTel | 27 | 27 |
| Canada | Rogers Communications | Rogers Network | 66 | 66 |
| Republic of the Congo | CAB3 | Central Africa Backbone 3 | 5 | 5 |
| Costa Rica | Ufinet | Ufinet Costa Rica | 42 | 42 |
| Côte d'Ivoire | RHND | Réseau national haut débit | 168 | 168 |
| Gabon | CAB4 | Central Africa Backbone 4 | 14 | 14 |
| Georgia | OpenNet | OpenNet Georgia | 953 | 953 |
| Guinea | BNG | Backbone National de Guinée | 76 | 76 |
| Kenya | BCS Kenya | BCS Kenya | 35 | 35 |
| Mozambique | TDM | TDM Backbone | 91 | 91 |
| Namibia | Paratus | Paratus Namibia Network | 62 | 62 |
| New Zealand | Chorus | Chorus National Fibre Backbone | 56 | 56 |
| Nicaragua | Ufinet | UFINET Nicaragua | 57 | 57 |
| Niger | Niger Telecoms | Niger Telecoms | 32 | 32 |
| Nigeria | MTN Nigeria | MTN Nigeria Network | 148 | 148 |
| Nigeria | Phase3 | Phase3 Nigeria | 115 | 113 |
| Panama | Ufinet | Ufinet Panama | 42 | 42 |
| Philippines | Globe | Globe | 93 | 93 |
| Romania | directONE | directONE | 56 | 56 |
| South Africa | Broadband Infraco | Broadband Infraco | 134 | 134 |
| Sudan | Sudatel | Sudatel | 37 | 37 |
| Tajikistan | TojikTelecom | Tojiktelecom National Network Tajikistan | 52 | 52 |
| Tanzania | NICTBB | NICTBB-2025 | 134 | 134 |
| Togo | Togocom | Togocom | 22 | 22 |
| Uganda | UETCL | UETCL Fiber Network | 37 | 37 |
| United Kingdom | FibreSpeed | FibreSpeed | 12 | 12 |
| Zimbabwe | Liquid | Liquid Telecom Zimbabwe | 41 | 41 |
