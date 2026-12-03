"""ArcGIS Pro analysis for ChargeGap (Guelph). Run with ArcGIS Pro's Python, on Windows:

    "C:\\Program Files\\ArcGIS\\Pro\\bin\\Python\\Scripts\\propy.bat" scripts\\arcgis_analysis.py

ArcGIS Pro must be installed and signed in (licensed) on this machine.

What it does (all outputs go to outputs/arcgis/):
  1. XY Table To Point on outputs/guelph/stations.csv (WGS 1984)
  2. Project to NAD 1983 UTM Zone 17N (metres)
  3. Near within 1 km: sites with no other site within 1 km (cross-check of the Python result: 7)
  4. Buffer 1 km, dissolved: straight-line coverage area in km2
  5. Kernel Density weighted by ports (needs Spatial Analyst; skipped with a note if unavailable)
  6. Imports the synthetic-city GeoJSON layers, if present, for comparison maps
  7. Writes outputs/arcgis/arcgis_summary.json with every number for the report
"""

import json
import os
import sys
from datetime import date

import arcpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs", "arcgis")
GDB = os.path.join(OUT, "chargegap.gdb")
STATIONS_CSV = os.path.join(ROOT, "outputs", "guelph", "stations.csv")
SYN = os.path.join(ROOT, "outputs", "synthetic")

WGS84 = arcpy.SpatialReference(4326)
UTM17 = arcpy.SpatialReference(26917)  # NAD 1983 UTM Zone 17N


def log(msg):
    print(msg, flush=True)


def main():
    if not os.path.exists(STATIONS_CSV):
        sys.exit(f"Missing {STATIONS_CSV}. Run scripts/station_summary.py first.")
    os.makedirs(OUT, exist_ok=True)
    if not arcpy.Exists(GDB):
        arcpy.management.CreateFileGDB(OUT, "chargegap.gdb")
    arcpy.env.workspace = GDB
    arcpy.env.overwriteOutput = True
    summary = {"run_date": date.today().isoformat(), "arcgis_version": arcpy.GetInstallInfo().get("Version")}

    log("1. XY Table To Point")
    arcpy.management.XYTableToPoint(STATIONS_CSV, "stations_wgs", "lon", "lat", coordinate_system=WGS84)
    summary["sites"] = int(arcpy.management.GetCount("stations_wgs")[0])

    log("2. Project to NAD 1983 UTM Zone 17N")
    arcpy.management.Project("stations_wgs", "stations_utm", UTM17)

    log("3. Near within 1 km (isolated sites)")
    arcpy.analysis.Near("stations_utm", "stations_utm", "1 Kilometers")
    isolated, isolated_names, single_port_isolated, nn = 0, [], 0, []
    with arcpy.da.SearchCursor("stations_utm", ["NEAR_FID", "NEAR_DIST", "name", "ports"]) as cur:
        for fid, dist, name, ports in cur:
            if fid == -1:
                isolated += 1
                isolated_names.append(name)
                if ports == 1:
                    single_port_isolated += 1
            else:
                nn.append(dist)
    summary["isolated_sites_1km"] = isolated
    summary["isolated_site_names"] = isolated_names
    summary["isolated_and_single_port"] = single_port_isolated
    summary["python_isolated_sites_1km"] = 7
    summary["matches_python"] = isolated == 7

    log("4. Buffer 1 km, dissolved")
    arcpy.analysis.Buffer("stations_utm", "coverage_1km", "1 Kilometers", dissolve_option="ALL")
    area_m2 = sum(r[0] for r in arcpy.da.SearchCursor("coverage_1km", ["SHAPE@AREA"]))
    summary["coverage_1km_area_km2"] = round(area_m2 / 1e6, 2)

    log("5. Kernel Density weighted by ports")
    try:
        if arcpy.CheckExtension("Spatial") != "Available":
            raise RuntimeError("Spatial Analyst extension not available")
        arcpy.CheckOutExtension("Spatial")
        kd = arcpy.sa.KernelDensity("stations_utm", "ports", cell_size=50, search_radius=1000,
                                    area_unit_scale_factor="SQUARE_KILOMETERS")
        kd.save(os.path.join(GDB, "port_density"))
        summary["kernel_density"] = "port_density raster saved (ports per km2, 50 m cells, 1 km radius)"
        arcpy.CheckInExtension("Spatial")
    except Exception as e:  # licence or tool issue: record it, keep going
        summary["kernel_density"] = f"skipped: {e}"

    log("6. Synthetic-city layers (optional)")
    imported = []
    for name in ["existing_stations", "proposed_farthest", "proposed_max_cover", "proposed_chargegap", "demand_points"]:
        path = os.path.join(SYN, f"{name}.geojson")
        if os.path.exists(path):
            arcpy.conversion.JSONToFeatures(path, f"syn_{name}", "POINT")
            imported.append(f"syn_{name}")
    summary["synthetic_layers"] = imported

    out_json = os.path.join(OUT, "arcgis_summary.json")
    with open(out_json, "w") as f:
        json.dump(summary, f, indent=2)
    log("\nDone. Summary:")
    log(json.dumps(summary, indent=2))
    log(f"\nGeodatabase: {GDB}\nAdd its layers to a map in ArcGIS Pro to build the layouts.")


if __name__ == "__main__":
    main()
