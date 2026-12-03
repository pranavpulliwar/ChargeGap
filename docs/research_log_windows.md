# ChargeGap research log: Windows / ArcGIS Pro

Entries for work done on the Windows VM with ArcGIS Pro. The main log is `docs/research_log.md`.

---

## Entry W1: ArcGIS Pro analysis run (Dec 2, 2026)

**Setup.** ArcGIS Pro 3.6 is installed per-user, so its Python is at
`C:\Users\pranavpulliwar\AppData\Local\Programs\ArcGIS\Pro\bin\Python\Scripts\propy.bat`,
not the `C:\Program Files\...` path in the script docstring.

**What ran.** `scripts\arcgis_analysis.py` on `outputs\guelph\stations.csv`. It completed on the first run;
no script changes were needed. Spatial Analyst was available, so the Kernel Density raster was made.

**Result.** 51 sites loaded. Near (1 km) found 7 sites with no other site within 1 km, matching the Python
result (7). 2 of the 7 are single-port. Dissolved 1 km straight-line buffer area: 56.54 km2.
Full output: `outputs\arcgis\arcgis_summary.json`. Synthetic-city layers (made-up data, not Guelph) were
also imported into `outputs\arcgis\chargegap.gdb` for comparison maps.

**Observed, not fixed.** propy.bat printed `'"activate-gdal.bat"' is not recognized` before the run and
`'"deactivate-gdal.bat"' is not recognized` after it. This comes from the ArcGIS Python environment's
activation scripts, not from the project code, and did not affect the run or its outputs.

---

## Entry W2: Map layouts and project package (Dec 3, 2026)

**What ran.** New script `scripts\arcgis_maps.py` (arcpy.mp, ArcGIS Pro 3.6, Pro closed). It builds three maps,
each with a Letter-landscape layout, and exports them to `outputs\arcgis\` as PNG (300 dpi) and PDF:
`map1_guelph_supply`, `map2_methods_new_sites`, `map3_corridors_guelph`. It then saves
`ChargeGap_Guelph\ChargeGap_Guelph.aprx` and packages it as `outputs\arcgis\ChargeGap_Guelph.ppkx`.
The Guelph GeoJSON layers (demand points, Max coverage and ChargeGap proposed sites) were imported into
`chargegap.gdb`. No synthetic layers are used in these maps.

**Problem 1: the project did not exist.** `C:\ChargeGap\ChargeGap_Guelph\ChargeGap_Guelph.aprx` was not on disk
(no .aprx anywhere under the user folder or on the Mac share). arcpy cannot create a new project from nothing.
Fix (agreed with Pranav): the script copies ArcGIS Pro's `Blank.aprx` template
(`Resources\ArcToolBox\Services\routingservices\data\Blank.aprx`) with `saveACopy` when the project is missing.

**Problem 2: PackageProject failed with `ERROR 000229: Cannot open .\Blank.atbx`.** The copied project keeps
Blank.aprx's default-toolbox reference to `Blank.atbx`, and that file does not exist in the ArcGIS Pro install.
First tried to give the project its own toolbox: `arcpy.management.CreateToolbox` does not exist in Pro 3.6
(AttributeError), and there was no Blank.atbx to copy. Fix: `PackageProject(..., include_toolboxes="NO_TOOLBOXES")`.
The project has no custom tools, so nothing is lost. After the fix the package was created (270,555 bytes).

**Problem 3 (layout): map 2's source note ran to the right edge of the page.** Split it onto two lines.

**Checks.**
- The basemap loaded through `addBasemap("Light Gray Canvas")` (Pro's portal sign-in worked from propy).
- The NRCan `Charging_CorridorV2_en` map service loaded (the REST endpoint returned HTTP 200). Around Guelph
  every corridor segment it draws is class "1 = Low"; that is the service's own data.
- Demand points are coloured by gap (5 classes) and sized by need with a CIM size visual variable. The legend
  shows the gap classes only, not the size scale.

**Observed, not fixed.** On map 1 the port-density raster ends in a straight vertical edge at the easternmost
station. Kernel Density in `scripts\arcgis_analysis.py` uses its default output extent, which is the extent of the
input points, so density is cut off at the outermost sites. It needs an expanded `arcpy.env.extent` and a rerun.
