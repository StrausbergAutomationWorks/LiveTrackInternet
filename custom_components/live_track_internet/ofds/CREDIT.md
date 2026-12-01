# Terrestrial fibre routes and points of presence from the Open Fibre Data Standard's public data: credit and permission

`ofds_spans.json.gz` and `ofds_pops.json.gz` in this folder are built from the network data published by the Open
Telecoms Data project in the Open Fibre Data Standard (OFDS) format:

> Source: https://ofds.info (Open Fibre Data Standard). Repository https://github.com/Open-Telecoms-Data/OFDS-public-data, commit `fd9b7fc`,
> every `*_ofds-spans_*.geojson` and `*_ofds-nodes_*.geojson`.

**Permission:** re-published with the explicit permission of Steve Song (Internet Society), given by email on
27 November 2026, who asked that https://ofds.info be credited as the source. The source repository carries no
licence file. These files are **not** covered by Live Track Internet's MIT licence; anyone who wants to re-use the
data should take it from the source and read its terms there.

**What the data is:** each network was digitised by the OFDS project from a map the operator, a regulator or a
report made public. The project says the routes are approximations, not authoritative network records: points of
presence may be approximate and the routes between them are often notional, in several networks guessed from
driving directions. Each operator's README in the source repository names the map it was drawn from.

**What Live Track Internet changed:** kept the lines and points, and from their properties only the names (of the
span or point, its network and the organisations OFDS names as operator, cable owner and infrastructure provider)
and whether it is operational; no ids or styling fields. Rounded the coordinates to 3 decimals (about
110 m); dropped repeated points; simplified each line to within one rounding step (0.001 degree,
latitude-scaled); left out 2 spans with one point left, 57 spans repeated and 0 points of presence repeated in the same network.
Nothing was added to or corrected in the data.

**On the map:** the routes in the Terrestrial links layer, beside ITU's links, off until the box is ticked;
operational spans plum, spans with no status grey; a click on a route shows its name, network, operator and status.
The points of presence are their own layer, Points of presence, also off until ticked; a click shows the same.
Each credit line names ofds.info.

Built by `tools/build_ofds.py`: 36 networks in 31 countries, 3,136 spans (2,763
operational, 373 with no status), 3,077 drawn; 140,371 coordinate pairs in, 37,097 kept;
2,927 points of presence in, 2,927 kept.

| Country | Operator | Network | Spans | Drawn | Points of presence |
|---|---|---|---|---|---|
| Angola | Angola Telecom | Angola Telecom | 40 | 40 | 33 |
| Australia | Vocus | Vocus National Network | 30 | 30 | 28 |
| Botswana | Bofinet | Bofinet | 114 | 57 | 61 |
| Brazil | Eletronet | Eletronet Network | 169 | 169 | 162 |
| Bulgaria | GCN | GCN Bulgaria | 40 | 40 | 40 |
| Cameroon | Camtel | Camtel | 50 | 50 | 49 |
| Canada | Bell Canada | Bell Canada Network | 77 | 77 | 74 |
| Canada | Dempster Fibre | Dempster Fibre Line | 3 | 3 | 4 |
| Canada | Mackenzie Valley Fibre Link | Mackenzie Valley Fibre | 6 | 6 | 7 |
| Canada | NorthWestTel | NorthWestTel | 27 | 27 | 27 |
| Canada | Rogers Communications | Rogers Network | 66 | 66 | 62 |
| Republic of the Congo | CAB3 | Central Africa Backbone 3 | 5 | 5 | 6 |
| Costa Rica | Ufinet | Ufinet Costa Rica | 42 | 42 | 39 |
| Côte d'Ivoire | RHND | Réseau national haut débit | 168 | 168 | 162 |
| Gabon | CAB4 | Central Africa Backbone 4 | 14 | 14 | 15 |
| Georgia | OpenNet | OpenNet Georgia | 953 | 953 | 950 |
| Guinea | BNG | Backbone National de Guinée | 76 | 76 | 74 |
| Kenya | BCS Kenya | BCS Kenya | 35 | 35 | 32 |
| Mozambique | TDM | TDM Backbone | 91 | 91 | 83 |
| Namibia | Paratus | Paratus Namibia Network | 62 | 62 | 63 |
| New Zealand | Chorus | Chorus National Fibre Backbone | 56 | 56 | 45 |
| Nicaragua | Ufinet | UFINET Nicaragua | 57 | 57 | 51 |
| Niger | Niger Telecoms | Niger Telecoms | 32 | 32 | 31 |
| Nigeria | MTN Nigeria | MTN Nigeria Network | 148 | 148 | 123 |
| Nigeria | Phase3 | Phase3 Nigeria | 115 | 113 | 93 |
| Panama | Ufinet | Ufinet Panama | 42 | 42 | 44 |
| Philippines | Globe | Globe | 93 | 93 | 82 |
| Romania | directONE | directONE | 56 | 56 | 57 |
| South Africa | Broadband Infraco | Broadband Infraco | 134 | 134 | 123 |
| Sudan | Sudatel | Sudatel | 37 | 37 | 33 |
| Tajikistan | TojikTelecom | Tojiktelecom National Network Tajikistan | 52 | 52 | 53 |
| Tanzania | NICTBB | NICTBB-2025 | 134 | 134 | 115 |
| Togo | Togocom | Togocom | 22 | 22 | 19 |
| Uganda | UETCL | UETCL Fiber Network | 37 | 37 | 35 |
| United Kingdom | FibreSpeed | FibreSpeed | 12 | 12 | 13 |
| Zimbabwe | Liquid | Liquid Telecom Zimbabwe | 41 | 41 | 39 |
