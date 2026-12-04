# ChargeGap

**Need- and reliability-aware EV charger placement for Canadian cities.** First study area: Guelph, Ontario. Designed to run for any Canadian municipality.

CIS*4900 project, Fall 2026. Pranav Pulliwar, supervised by Dr. John Akinyemi.

**Final report:** [`docs/ChargeGap_Final_Report.pdf`](docs/ChargeGap_Final_Report.pdf)

## Quick start: reproduce the Guelph results

Needs Python 3.10+. No API key or large downloads: the Guelph demand table and a snapshot of the Guelph stations are in `data/`.

```bash
git clone https://github.com/pranavpulliwar/ChargeGap.git && cd ChargeGap
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q                                    # 10 tests
python scripts/run_analysis.py --city config/guelph.json
```

The last command prints the results table and rewrites `outputs/guelph/` (results, sensitivity table, web map `map.html`, GeoJSON layers). `python scripts/run_analysis.py --synthetic` runs the made-up demo city.

## The problem

Most "where should the next charger go?" tools count how many people live near a charger. That misses two things.

1. **Not everyone needs public charging equally.** A family with a driveway charges at home. Someone in an apartment or a rental usually can't install a charger, so public chargers are their only option. Those residents are the ones a city most needs to serve.
2. **A charger on the map is not a working charger.** In a field test of 655 public fast-charging connectors in the San Francisco Bay Area, only 73.3% worked (Rempel et al., 2023). A neighbourhood near one single-port charger is covered on paper but not on a bad day.

## The research question

> Does accounting for home-charging access and charger reliability change where new public chargers should go, and how much better does the network hold up when chargers fail, compared with standard distance-based and coverage-based placement?

Hypotheses:

- **H1.** Standard methods leave apartment-heavy neighbourhoods under-served relative to their need.
- **H2.** Reliability-aware placement gives a network that holds up better under outages (higher 5th-percentile coverage in simulation) at the same number of new sites.
- **H3.** The method ranking stays the same across reasonable assumptions about uptime and walking/driving reach (sensitivity analysis).

## How it works

| Step | What happens |
|---|---|
| Demand | Each 2021 census dissemination area (DA) becomes a demand point. Its weight is the number of residents likely to rely on public charging: population x (base need + home-charging gap). The gap comes from the share of apartments and renters. |
| Supply | Every public station in the area from Natural Resources Canada's station data. Each site gets a chance of having at least one working port, based on its port count. |
| Metrics | Population in reach, need in reach, **need reliably covered** (expected share able to reach a working charger), **N-1 resilient need** (still covered if any one site fails), and coverage for high-gap vs low-gap areas. |
| Methods compared | **A. Farthest gap** (fill the biggest geographic hole). **B. Maximal covering** (Church and ReVelle, 1974). **C. ChargeGap** (maximize expected need that can reach a *working* charger). B and C are greedy on submodular objectives, so they reach at least 63% of the optimum (Nemhauser et al., 1978). |
| Stress test | Monte Carlo simulation knocks out ports and sites at random 2,000 times and reports the average and 5th-percentile coverage. |
| Outputs | Results table, sensitivity table, interactive web map, and GeoJSON layers that open directly in ArcGIS Pro or ArcGIS Online. |

## Testing

- Full pipeline in plain Python (pandas, NumPy, requests), so it runs on any laptop.
- 10 unit tests, including mock runs of the Statistics Canada file parser (one using the real 2021 Geographic Attribute File layout).
- A demo run on a **synthetic test city** (made-up data, clearly labelled). It shows the method behaves as intended: Farthest-gap misses a dense apartment cluster, Max-coverage finds it, and ChargeGap finds it *and* puts a second site there for redundancy. On that synthetic city ChargeGap raised N-1 resilient need from 34% to 43%, while Max-coverage reached 35%. **These numbers describe fake data and are not findings about Guelph.**
- **Real Guelph data** (2021 Census, 199 dissemination areas, 143,740 residents; 51 existing NRCan sites; 8 new sites; 1 km straight-line reach; 75% port uptime). ChargeGap raised N-1 resilient need from 49.3% (existing network) to 60.4%, against 55.3% for Max-coverage and 52.5% for Farthest-gap. It ranked first or tied in all 12 uptime/reach combinations tested. Limits: straight-line reach, DA centroids as candidate sites, and assumed uptime (see `docs/research_log.md`, Entry 7).

## Rebuilding the data from source

```bash
cd chargegap
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                                  # 10 tests should pass

# 1. Stations (Ontario). DEMO_KEY works; a free key avoids rate limits.
export NREL_API_KEY=your_key                          # optional, https://developer.nlr.gov/signup/
python scripts/fetch_stations.py --province ON
# then set "stations_file" in config/guelph.json to data/stations_ON.json
# (new stations since Nov 25, 2026 will change the results slightly)

# 2. Census files, see below, saved into data/raw/
python scripts/prepare_demand.py --gaf data/raw/<gaf file>.csv \
    --profile data/raw/<census profile file>.csv --csd 3523008 --out data/guelph_demand.csv

# 3. Analysis
python scripts/run_analysis.py --city config/guelph.json
open outputs/guelph/map.html
```

### Getting the census files (Statistics Canada, free)

1. **Geographic Attribute File, 2021** (catalogue 92-151-X). CSV with every DA's representative point (latitude/longitude) and 2021 population.
2. **Census Profile, 2021, comprehensive download for Ontario** at the dissemination-area level (catalogue 98-401-X2021006). CSV with dwelling types and tenure for each DA. This file is large (several GB unzipped). The script reads it in chunks and keeps only the DAs it needs.

The parser matches column and row names by their text, so small naming differences between releases should not break it. If a column can't be found, the script stops and prints the columns it saw.

## Results (real Guelph data)

Run on Dec 2, 2026: 2021 Census (CSD 3523008, 199 populated dissemination areas, 143,740 residents) and 51 existing public sites (163 ports) from NRCan station data fetched Nov 25, 2026. Settings: 8 new sites per method, 1 km straight-line reach, 75% port uptime, 95% site uptime, 2,000 outage simulations. All values are percentages; "need" is population weighted by likely reliance on public charging. From `outputs/guelph/results.csv`.

| Method | New sites | Population covered | Need covered | Need reliably covered | N-1 resilient need | High-gap reliably covered | Low-gap reliably covered | Outage sim mean | Outage sim 5th pct |
|---|---|---|---|---|---|---|---|---|---|
| Existing network only | 0 | 63.8 | 67.9 | 66.2 | 49.3 | 69.8 | 58.3 | 66.2 | 62.5 |
| A. Farthest gap | 8 | 90.4 | 90.4 | 86.6 | 52.5 | 87.5 | 84.7 | 86.7 | 80.5 |
| B. Max coverage | 8 | 95.0 | 95.5 | 91.4 | 55.3 | 92.7 | 88.5 | 91.5 | 84.3 |
| C. ChargeGap | 8 | 94.0 | 95.6 | 91.8 | 60.4 | 94.6 | 85.7 | 91.9 | 85.3 |

Sensitivity (`outputs/guelph/sensitivity.csv`, 12 combinations of port uptime 65-95% and reach 0.8-1.5 km): ChargeGap was first or tied on need reliably covered and on N-1 resilient need in all 12. It tied Max coverage at 0.8 km reach; its N-1 lead was 3.5 to 5.2 points at 1.0 km and about 15 points at 1.5 km. The order of the two baselines changed with reach (Farthest gap beat Max coverage only at 1.5 km).

Caveats: straight-line reach, DA centroids as candidate sites, and an assumed uptime; see `docs/research_log.md`, Entry 7.

Validation: all 11 City-owned charging locations listed on guelph.ca match NRCan records, with identical charger counts (38 in total). NRCan splits Riverside Park into two records 0.18 km apart. See `outputs/validation/guelph_city_check.csv` and `docs/research_log.md`, Entry 8.

## ArcGIS Pro

Run on Windows with ArcGIS Pro 3.6 (Dec 2, 2026; see `docs/research_log_windows.md`, Entry W1).

```
"C:\Users\<you>\AppData\Local\Programs\ArcGIS\Pro\bin\Python\Scripts\propy.bat" scripts\arcgis_analysis.py
```

Use ArcGIS Pro's own Python (`propy.bat`); the path above is for a per-user install (an all-users install is under `C:\Program Files\ArcGIS\Pro`). Work from a copy of the project on `C:\`: ArcGIS tools fail on network or shared-folder paths.

`scripts/arcgis_analysis.py` reproduces the Python station analysis inside ArcGIS Pro so the two can be cross-checked:

1. XY Table To Point on `outputs/guelph/stations.csv` (WGS 1984), then Project to NAD 1983 UTM Zone 17N.
2. Near within 1 km: sites with no other site within 1 km.
3. Buffer 1 km, dissolved: straight-line coverage area.
4. Kernel Density weighted by ports (needs Spatial Analyst; skipped with a note if unavailable).
5. Imports the synthetic-city GeoJSON layers for comparison maps (made-up data, not Guelph).
6. Writes every number to `outputs/arcgis/arcgis_summary.json`.

Results (Dec 2, 2026): 51 sites; 7 sites with no other site within 1 km, 2 of them single-port, the same 7 sites the Python pipeline finds; dissolved 1 km coverage area 56.54 km2; port-density raster saved.

### Map layouts: `scripts/arcgis_maps.py`

Run after `arcgis_analysis.py`, with ArcGIS Pro closed (Dec 3, 2026; see `docs/research_log_windows.md`, Entry W2):

```
"C:\Users\<you>\AppData\Local\Programs\ArcGIS\Pro\bin\Python\Scripts\propy.bat" scripts\arcgis_maps.py
```

It uses `arcpy.mp` to build three maps, each with a Letter-landscape layout (title, legend, scale bar, north arrow, source note), and exports each to `outputs/arcgis/` as PNG (300 dpi) and PDF:

1. **Guelph public charging supply**: the 51 NRCan sites sized by ports, the 7 isolated sites, the 1 km coverage area and the port-density raster.
2. **Where each method adds 8 sites**: census DAs coloured by home-charging gap (size = need), existing sites, and the new sites from B. Max coverage and C. ChargeGap on the real Guelph data (no synthetic layers). The two methods share 4 of their 8 sites. Farthest gap is not drawn.
3. **NRCan priority corridors and Guelph sites**: NRCan's `Charging_CorridorV2_en` map service with Guelph's sites. Every corridor segment near Guelph is class 1 = Low in NRCan's data. The script skips this map if the service will not load.

It then saves the project as `ChargeGap_Guelph/ChargeGap_Guelph.aprx` (created from ArcGIS Pro's `Blank.aprx` template if it does not exist) and packages it as `outputs/arcgis/ChargeGap_Guelph.ppkx`. The basemap is Esri Light Gray Canvas, which needs ArcGIS Pro to be signed in to a portal; otherwise the script adds Esri's light gray tile service by URL.

![Map 1: Guelph public charging supply](outputs/arcgis/map1_guelph_supply.png)

![Map 2: Where each method adds 8 sites](outputs/arcgis/map2_methods_new_sites.png)

![Map 3: NRCan priority corridors and Guelph sites](outputs/arcgis/map3_corridors_guelph.png)

Known issue: on map 1 the port-density raster stops in a straight edge at the outermost stations. Kernel Density in `arcgis_analysis.py` uses the input points' extent by default; it needs an expanded processing extent and a rerun.

### Outputs in `outputs/arcgis/`

- `arcgis_summary.json`: all numbers from `arcgis_analysis.py`, plus the names of the 7 isolated sites.
- `chargegap.gdb`: file geodatabase with the station points, 1 km coverage, `port_density` raster, the Guelph demand and proposed-site layers, and the synthetic-city layers.
- `map1_guelph_supply`, `map2_methods_new_sites`, `map3_corridors_guelph`: PNG (300 dpi) and PDF.
- `ChargeGap_Guelph.ppkx`: ArcGIS Pro project package (open in ArcGIS Pro). The unpackaged project is `ChargeGap_Guelph/ChargeGap_Guelph.aprx`.

### Not done yet in ArcGIS

- Replace straight-line reach with **road-network service areas** (Network Analyst), and compare results.
- Replace DA centroids with **realistic candidate sites** (municipal lots, plazas, libraries, transit hubs).
- Run ArcGIS **Location-Allocation (Maximize Coverage)** as an independent check on method B.
- Publish a public dashboard for the portfolio.

## Path to all of Canada

1. **Any city:** copy `config/guelph.json`, change the CSD code and bounding box. The pipeline is the same.
2. **National ranking:** run every census metropolitan area and rank cities by unmet reliable need per 1,000 residents.
3. **Winter-aware highway corridors:** find stretches of the national highway network where fast-charger spacing exceeds cold-weather range, and test how many failures each corridor can absorb.
4. **Shared home chargers (Dr. Akinyemi's idea):** simulate driveway owners in low-gap neighbourhoods sharing chargers with nearby high-gap neighbourhoods, and measure how much public infrastructure that could replace. Platforms such as EVmatch already exist, so the contribution is the measurement, not the marketplace.

## Assumptions and limits

- Port uptime of 75% comes from a California fast-charger study; Canadian Level 2 uptime is unknown. That is why every result is re-run from 65% to 95% (`sensitivity.csv`).
- Sites are treated as failing independently. Shared network or payment outages would make reality worse.
- Apartment and renter shares are a proxy for no home charging, not a direct measure.
- Reach is straight-line until the ArcGIS network stage.
- Coverage is not demand. This tool does not predict how many sessions a charger would get, and it does not check grid capacity or land availability.

## References

- Church, R. and ReVelle, C. (1974). The maximal covering location problem. *Papers of the Regional Science Association*, 32, 101-118.
- Nemhauser, G., Wolsey, L. and Fisher, M. (1978). An analysis of approximations for maximizing submodular set functions. *Mathematical Programming*, 14, 265-294.
- Rempel, D., Cullen, C., Bryan, M. M. and Cezar, G. V. (2023). Reliability of open public electric vehicle direct current fast chargers. *Human Factors*. https://doi.org/10.1177/00187208231215242
- NLR (formerly NREL) Alternative Fuel Stations API (includes Natural Resources Canada station data). https://developer.nlr.gov/docs/transportation/alt-fuel-stations-v1/
- Statistics Canada (2022-2023). 2021 Census of Population: Geographic Attribute File and Census Profile.

## Project layout

```
chargegap/        library: geo.py, model.py, placement.py, data.py, report.py
scripts/          fetch_stations.py, prepare_demand.py, run_analysis.py, station_summary.py,
                  arcgis_analysis.py and arcgis_maps.py (ArcGIS Pro)
config/           one JSON per city
data/             guelph_demand.csv (built from the 2021 Census), stations_guelph.json (station snapshot,
                  Nov 25, 2026); raw/ and stations_ON.json are not in git
ChargeGap_Guelph/ ArcGIS Pro project (.aprx)
docs/             ChargeGap_Final_Report.pdf, research_log.md, research_log_windows.md
tests/            unit tests
outputs/          guelph/ (real results, maps, GeoJSON), arcgis/, validation/, synthetic/ (made-up demo city)
```
