# ChargeGap research log

CIS*4900, Fall 2026. Pranav Pulliwar, supervised by Dr. John Akinyemi.

Each entry records what was tried, what happened, and what changed as a result. Entries start from the point the EV charger placement topic was chosen.

---

## Entry 1: Topic chosen (mid-November 2026, exact date to confirm)

**Decision.** EV charging station placement, starting with Guelph.

**Rationale.**
- Strong fit for geospatial analysis and established location-science methods.
- Authoritative public data is available: Natural Resources Canada station data, the 2021 Census and Statistics Canada boundaries.
- Builds on prior experience with EV charging systems (OCPP 1.6).

**Open questions at this point.** Which GIS software to use, and how to make the work a contribution beyond standard coverage analysis.

---

## Entry 2: Method designed and tested on synthetic data (Nov 23, 2026)

**Problem noticed.** Plain "distance to nearest charger" and maximal-coverage placement are well-studied. On their own they would not be a contribution.

**What was added.**
1. *Need weighting.* Residents of apartments and rentals usually cannot install home chargers, so demand is weighted by the share of apartments and renters in each census dissemination area.
2. *Reliability.* Public chargers are often broken (Rempel et al., 2023: 73.3% of 655 fast-charging connectors working). Coverage is measured as the probability of reaching at least one working port.
3. *Redundancy (N-1).* A neighbourhood counts as resilient only if it stays covered after any one site fails. (Later found to match the established "backup coverage" idea in location science, which becomes related work.)

**Research question.** Does accounting for home-charging access and charger reliability change where new public chargers should go, and does the network hold up better when chargers fail, compared with standard distance-based and coverage-based placement?

**Hypotheses.**
- H1: Standard methods leave apartment-heavy neighbourhoods under-served relative to their need.
- H2: Reliability-aware placement gives better coverage under outages for the same number of new sites.
- H3: The ranking of methods holds across reasonable uptime and distance assumptions.
- H4 (method check): Straight-line distance is a good-enough approximation of road distance.

**Test.** Built a Python pipeline comparing three methods (A: farthest gap, B: maximal covering, C: ChargeGap) and ran it on a clearly labelled synthetic city. 9 unit tests pass.

**Result (synthetic data only, not a finding about Guelph).**
- Method A missed a dense apartment cluster entirely. B found it. C found it and placed a second site there for redundancy.
- N-1 resilient need: existing network 34%, A 34%, B 35%, C 43%.
- 5th-percentile coverage under simulated outages: B 64.5%, C 70.4%.
- The ranking held across all 12 uptime/distance combinations tested.

**What this means.** The method behaves as intended. It is not yet evidence for H1–H4, which need real data.

---

## Entry 3: Software and tooling decisions (Nov 23, 2026)

**Options evaluated.**
- *ArcGIS Online.* Offers only a subset of the analysis tools in ArcGIS Pro, and network analysis is charged in credits per demand point, which does not scale to a provincial run.
- *ArcGIS Pro.* Full Network Analyst, Location-Allocation and spatial statistics. Available on university computers.

**Decision: twin pipeline.**
- ArcGIS Pro: Network Analyst road distances, Location-Allocation benchmark, Hot Spot Analysis, a custom Python toolbox, and map layouts.
- Open-source twin on Mac: GeoPandas, DuckDB/GeoParquet, OSMnx, PySAL (spopt, esda), H3, MapLibre web map.
- The two are cross-checked against each other, which validates the results and keeps the analysis reproducible without proprietary software.

---

## Entry 4: Scope set (Nov 23, 2026)

**Decision.** Guelph as the in-depth case study; all Ontario municipalities as a scale demonstration; the rest of Canada, winter highway corridors and shared home chargers as future work.

**Rationale.** A single city allows in-depth validation (road distances, candidate sites, sensitivity). The same census and station sources cover all of Ontario, so the provincial run tests whether the method generalizes.

---

## Entry 5: Data pipeline (Nov 23, 2026)

Wrote scripts to download Ontario station data and to build demand points from the 2021 Geographic Attribute File and the Ontario Census Profile (`scripts/fetch_stations.py`, `scripts/prepare_demand.py`). The census parser was tested on mock Statistics Canada files.

**Next.** Download the real data and run Guelph.

---

## Entry 6: Census download blocked for automated access (Dec 2, 2026)

**What ran.** Re-ran the existing pipeline before moving to real data. All 9 unit tests pass. `data/stations_ON.json` (fetched 2026-11-25, 4,659 Ontario stations) was already present. `scripts/station_summary.py` for Guelph reported 51 public sites, 163 ports (151 Level 2, 12 DC fast), 8 single-port sites (16%), 14 non-networked sites, and an average 88% chance a site is usable at 75% port uptime. The synthetic demo reproduced the Entry 2 numbers exactly.

**Problem.** Tried to download the two 2021 Census files (Geographic Attribute File, 92-151-X; Census Profile for DAs, 98-401-X2021006) from statcan.gc.ca by script. Every request, including the download pages and direct file links, returned HTTP 403 with a "Vérification de sécurité / Security Check" bot-challenge page. A second fetch method was also refused with 403.

**What changed.** The census files have to be downloaded by hand in a browser and placed in `data/raw/`. The pipeline cannot fetch census data by itself, so the "any Canadian city" workflow needs a manual download step, which should be documented in the README. Both files were later downloaded by hand the same day; see Entry 7.

---

## Entry 7: First run on real Guelph data (Dec 2, 2026)

**Data.** 2021 Geographic Attribute File (`2021_92-151_X.csv`) and the Census Profile for Ontario DAs (`98-401-X2021006_English_CSV_data_Ontario.csv`, 8.8 GB), both downloaded by hand into `data/raw/`. Stations: `data/stations_ON.json`, fetched 2026-11-25.

**Problem found and fixed.** The parser expected a DA population column (`DAPOP...`) in the GAF. The real 2021 GAF has none; it has one row per dissemination block with block population (`DBPOP2021_IDPOP2021`). `scripts/prepare_demand.py` now sums block populations within each DA when no DA population column exists. A unit test using the real 2021 column layout was added (10 tests pass). The Census Profile row names (dwelling-type total, three apartment rows, tenure total, Renter) matched the parser without change. `chargegap/model.py` and `placement.py` were not changed.

**Data checks.**
- City of Guelph (CSD 3523008): 200 DAs, population 143,740. The summed block populations match the Census Profile's own "Population, 2021" for all 200 DAs.
- Only one DA (35230380) has suppressed values ("x"); its population is 0 and the analysis drops it, leaving 199 demand points.
- 14 DAs have a renter share of 0. These are reported zeros in the census, not suppressed values.
- Across the city, 31.5% of occupied dwellings are apartments (the three apartment rows combined).

**Results (k = 8, 1 km straight-line reach, 75% port uptime, 2,000 outage simulations).** Values are % of need unless noted.

| Method | Population covered | Need reliably covered | N-1 resilient need | High-gap reliably covered | Low-gap reliably covered | Outage sim p05 |
|---|---|---|---|---|---|---|
| Existing only | 63.8 | 66.2 | 49.3 | 69.8 | 58.3 | 62.5 |
| A. Farthest gap | 90.4 | 86.6 | 52.5 | 87.5 | 84.7 | 80.5 |
| B. Max coverage | 95.0 | 91.4 | 55.3 | 92.7 | 88.5 | 84.3 |
| C. ChargeGap | 94.0 | 91.8 | 60.4 | 94.6 | 85.7 | 85.3 |

**Sensitivity (12 combinations: port uptime 0.65/0.75/0.85/0.95 x reach 0.8/1.0/1.5 km).**
- ChargeGap was at least equal to Max coverage on both reliable coverage and N-1 resilient need in all 12. It tied Max coverage at 0.8 km reach: within 0.01 points on reliable coverage, and within 0.13 points on N-1 except at 65% uptime (+2.5 points).
- ChargeGap's N-1 advantage over Max coverage grows with reach: +3.5 to +5.2 points at 1.0 km and about +15 points at 1.5 km.
- Farthest gap beat Max coverage at 1.5 km (on both metrics) but not at 0.8 or 1.0 km.

**What this means (tentatively).**
- H2: on this real data the direction matches the synthetic test. ChargeGap gives more N-1 resilient need (60.4% vs 55.3%) and a slightly higher 5th-percentile outage coverage (85.3% vs 84.3%) for the same 8 sites. The 5th-percentile gap is small.
- H3: ChargeGap ranked first or tied in all 12 combinations. The order of the two baselines changed with reach.
- H1: under the existing network, high-gap DAs are reliably covered more often than low-gap DAs (69.8% vs 58.3%). In this first look, the current Guelph network does not under-serve apartment-heavy areas overall. H1 is about where *new* sites go, so it needs a direct comparison of where each method places its sites.
- These use straight-line reach, DA centroids as candidate sites, and an assumed uptime. They are a first real-data result, not a final finding.

**Next.** Check the proposed sites on the map; compare NRCan station locations with the City of Guelph's own list (done; see Entry 8); move to road-network reach in ArcGIS Pro.

---

## Entry 8: City of Guelph station list checked against NRCan (Dec 2, 2026)

**Problem.** Tried to fetch the City of Guelph's "Public Electric Vehicle (EV) Charging Stations" page from guelph.ca by script. Both requests returned HTTP 403 with a Cloudflare "Sorry, you have been blocked" page. As with Statistics Canada (Entry 6), the page has to be opened in a browser. It was captured by hand as a PDF on Dec 2, 2026, 5:24 PM (`data/raw/FireShot Capture 004 - Public electric vehicle (EV) charging stations - City of Guelph - [guelph.ca].pdf`).

**What the City lists.** 11 City-run locations, all Level 2, 38 chargers in total, $1.50/hour, accessed through the FLO network.

**Result.** All 11 City locations matched an NRCan record (`outputs/guelph/stations.csv`), with identical charger counts at every location (38 in total on both sides). One difference in how sites are recorded: NRCan splits Riverside Park into two records ("Guelph - Riverside Park" and "Guelph - Riverside Park 02", 2 ports each), 0.18 km apart; the City lists it as one location with 4 chargers. Results are in `outputs/validation/guelph_city_check.csv`.

**What this means.** For the City's own chargers, the NRCan data agrees with the City in location and port count. The City list accounts for 12 of the 51 NRCan site records in Guelph (11 locations, Riverside Park counted twice), so this does not check the other 39 non-City sites. It also checks only that chargers are listed, not that they work. The Riverside Park split matters for the model: two records 0.18 km apart are treated as two sites that fail independently, which may overstate redundancy there if they share power or network equipment.
