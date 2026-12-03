"""ArcGIS Pro map layouts for ChargeGap (Guelph). Run with ArcGIS Pro's Python, with ArcGIS Pro closed:

    "C:\\Users\\pranavpulliwar\\AppData\\Local\\Programs\\ArcGIS\\Pro\\bin\\Python\\Scripts\\propy.bat" scripts\\arcgis_maps.py

Needs outputs/arcgis/chargegap.gdb from scripts/arcgis_analysis.py.
If ChargeGap_Guelph/ChargeGap_Guelph.aprx does not exist, it is created from ArcGIS Pro's Blank.aprx.

Builds three maps, each with a Letter-landscape layout (title, legend, scale bar, north arrow, source note):
  1. Guelph public charging supply
  2. Where each method adds 8 sites            (real Guelph results; no synthetic layers)
  3. NRCan priority corridors and Guelph sites (skipped if the map service will not load)
Exports each layout to outputs/arcgis/ as PNG (300 dpi) and PDF, saves the project,
then packages it as outputs/arcgis/ChargeGap_Guelph.ppkx.
"""

import os
import sys

import arcpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "outputs", "arcgis")
GDB = os.path.join(OUT, "chargegap.gdb")
GUELPH = os.path.join(ROOT, "outputs", "guelph")
PROJ_DIR = os.path.join(ROOT, "ChargeGap_Guelph")
APRX_PATH = os.path.join(PROJ_DIR, "ChargeGap_Guelph.aprx")
PPKX = os.path.join(OUT, "ChargeGap_Guelph.ppkx")
CORRIDOR_URL = ("https://maps-cartes.services.geo.ca/server_serveur/rest/services/"
                "NRCan/Charging_CorridorV2_en/MapServer")
GRAY_BASE_URL = "https://services.arcgisonline.com/arcgis/rest/services/Canvas/World_Light_Gray_Base/MapServer"
GRAY_REF_URL = "https://services.arcgisonline.com/arcgis/rest/services/Canvas/World_Light_Gray_Reference/MapServer"
UTM17 = arcpy.SpatialReference(26917)

PAGE_W, PAGE_H = 11.0, 8.5
STATION_SRC = "NRCan station data via NREL Alternative Fuel Stations API (fetched Nov 25, 2026)"

problems = []


def log(msg):
    print(msg, flush=True)


def find_blank():
    install = arcpy.GetInstallInfo()["InstallDir"]
    path = os.path.join(install, "Resources", "ArcToolBox", "Services", "routingservices", "data", "Blank.aprx")
    if not os.path.exists(path):
        sys.exit(f"Blank.aprx not found at {path}")
    return path


def open_project():
    os.makedirs(PROJ_DIR, exist_ok=True)
    if not os.path.exists(APRX_PATH):
        log(f"Creating {APRX_PATH} from Blank.aprx")
        arcpy.mp.ArcGISProject(find_blank()).saveACopy(APRX_PATH)
    aprx = arcpy.mp.ArcGISProject(APRX_PATH)
    aprx.defaultGeodatabase = GDB
    try:
        aprx.homeFolder = PROJ_DIR
    except Exception as e:
        log(f"  note: could not set home folder: {e}")
    # start clean so reruns do not stack duplicate maps/layouts
    for lo in aprx.listLayouts():
        aprx.deleteItem(lo)
    for m in aprx.listMaps():
        aprx.deleteItem(m)
    return aprx


def import_geojson():
    arcpy.env.overwriteOutput = True
    for name in ["demand_points", "proposed_max_cover", "proposed_chargegap"]:
        src = os.path.join(GUELPH, f"{name}.geojson")
        dst = os.path.join(GDB, f"guelph_{name}")
        arcpy.conversion.JSONToFeatures(src, dst, "POINT")
        log(f"  imported {name}: {arcpy.management.GetCount(dst)[0]} features")
    iso = os.path.join(GDB, "isolated_sites")
    arcpy.analysis.Select(os.path.join(GDB, "stations_utm"), iso, "NEAR_FID = -1")
    log(f"  isolated_sites: {arcpy.management.GetCount(iso)[0]} features")


def add_basemap(m):
    for name in ["Light Gray Canvas", "Light Gray Base", "Light Gray"]:
        try:
            m.addBasemap(name)
            log(f"  basemap: {name}")
            return
        except Exception:
            pass
    # not signed in to a portal: add the Esri light gray tile services directly
    try:
        m.addDataFromPath(GRAY_BASE_URL)
        log("  basemap: World_Light_Gray_Base map service (addBasemap unavailable)")
        problems.append("addBasemap failed for all light-gray names; added the Esri World_Light_Gray_Base service by URL")
    except Exception as e:
        problems.append(f"no basemap: {e}")
        log(f"  basemap failed: {e}")


def add(m, path, name):
    lyr = m.addDataFromPath(path)
    lyr.name = name
    return lyr


def rgb(r, g, b, a=100):
    return {"RGB": [r, g, b, a]}


def simple_point(lyr, color, size, shape=None, outline=(255, 255, 255)):
    sym = lyr.symbology
    if hasattr(sym, "renderer"):
        sym.updateRenderer("SimpleRenderer")
        s = sym.renderer.symbol
        if shape:
            try:
                s.applySymbolFromGallery(shape)
            except Exception as e:
                log(f"  note: gallery symbol {shape!r} not applied: {e}")
        s.color = rgb(*color)
        s.size = size
        try:
            s.outlineColor = rgb(*outline)
        except Exception:
            pass
        lyr.symbology = sym


def color_ramp(aprx, names):
    for n in names:
        found = aprx.listColorRamps(n)
        if found:
            return found[0]
    return None


def add_size_by_need(lyr, field, vmin, vmax):
    """Add a size visual variable to a graduated-colours layer via CIM."""
    cim = lyr.getDefinition("V3")
    vv = arcpy.cim.CreateCIMObjectFromClassName("CIMSizeVisualVariable", "V3")
    expr = arcpy.cim.CreateCIMObjectFromClassName("CIMExpressionInfo", "V3")
    expr.expression = f"$feature.{field}"
    expr.title = field
    expr.returnType = "Numeric"
    vv.valueExpressionInfo = expr
    vv.minSize, vv.maxSize = 4, 16
    vv.minValue, vv.maxValue = float(vmin), float(vmax)
    vv.normalizationType = "Nothing"
    vv.valueRepresentation = "Radius"
    vv.variableType = "Graduated"
    vv.valueShape = "Unknown"
    vv.axis = "HeightAxis"
    vv.target = "outline"
    vv.randomMax = 1
    cim.renderer.visualVariables = [vv]
    lyr.setDefinition(cim)


def make_layout(aprx, m, title, source, extent_layers, margin_m, name):
    lo = aprx.createLayout(PAGE_W, PAGE_H, "INCH", name)
    frame_ext = arcpy.Extent(0.4, 0.75, 8.0, 7.75)
    mf = lo.createMapFrame(frame_ext, m, "Map Frame")

    ext = None
    for lyr in extent_layers:
        e = mf.getLayerExtent(lyr, False, True)
        ext = e if ext is None else arcpy.Extent(min(ext.XMin, e.XMin), min(ext.YMin, e.YMin),
                                                 max(ext.XMax, e.XMax), max(ext.YMax, e.YMax),
                                                 spatial_reference=e.spatialReference)
    ext = arcpy.Extent(ext.XMin - margin_m, ext.YMin - margin_m, ext.XMax + margin_m, ext.YMax + margin_m,
                       spatial_reference=ext.spatialReference)
    mf.camera.setExtent(ext)

    aprx.createTextElement(lo, arcpy.Point(0.4, 8.05), "POINT", title, 20, name="Title")
    aprx.createTextElement(lo, arcpy.Point(0.4, 0.2), "POINT", source, 7.5, name="Source")

    def style(kind, wildcard):
        items = aprx.listStyleItems("ArcGIS 2D", kind, wildcard)
        return items[0] if items else None

    leg = lo.createMapSurroundElement(arcpy.Point(8.2, 7.75), "LEGEND", mf, style("LEGEND", "Legend 1"), "Legend")
    leg.elementPositionX, leg.elementPositionY = 8.2, 7.75
    try:
        leg.elementWidth = 2.6
    except Exception:
        pass
    sb = lo.createMapSurroundElement(arcpy.Point(0.5, 0.45), "SCALE_BAR", mf,
                                     style("SCALE_BAR", "*Scale Line 1 Metric*") or style("SCALE_BAR", "*Metric*"),
                                     "Scale Bar")
    try:
        sb.elementWidth = 2.5
    except Exception:
        pass
    lo.createMapSurroundElement(arcpy.Point(8.6, 1.0), "NORTH_ARROW", mf,
                                style("NORTH_ARROW", "ArcGIS North 1"), "North Arrow")
    return lo


def export(lo, stem):
    png = os.path.join(OUT, f"{stem}.png")
    pdf = os.path.join(OUT, f"{stem}.pdf")
    lo.exportToPNG(png, resolution=300)
    lo.exportToPDF(pdf, resolution=300)
    log(f"  exported {png}\n  exported {pdf}")


# ------------------------------------------------------------------ maps

def map_supply(aprx):
    m = aprx.createMap("Guelph public charging supply")
    m.spatialReference = UTM17
    add_basemap(m)
    dens = add(m, os.path.join(GDB, "port_density"), "Port density (ports per km², 1 km radius)")
    dens.transparency = 35
    cov = add(m, os.path.join(GDB, "coverage_1km"), "Within 1 km of a public site")
    sym = cov.symbology
    sym.renderer.symbol.color = rgb(66, 135, 245, 100)
    sym.renderer.symbol.outlineColor = rgb(30, 80, 160, 100)
    cov.symbology = sym
    cov.transparency = 70

    st = add(m, os.path.join(GDB, "stations_utm"), "Public charging sites (ports)")
    sym = st.symbology
    sym.updateRenderer("GraduatedSymbolsRenderer")
    sym.renderer.classificationField = "ports"
    sym.renderer.breakCount = 4
    sym.renderer.minimumSymbolSize = 5
    sym.renderer.maximumSymbolSize = 18
    for brk in sym.renderer.classBreaks:
        brk.symbol.color = rgb(40, 40, 40, 100)
        brk.symbol.outlineColor = rgb(255, 255, 255, 100)
    st.symbology = sym

    iso = add(m, os.path.join(GDB, "isolated_sites"), "Isolated: no other site within 1 km")
    simple_point(iso, (230, 60, 30), 11, shape="Circle 1", outline=(255, 255, 255))
    try:
        sym = iso.symbology
        sym.renderer.symbol.outlineWidth = 1.5
        iso.symbology = sym
    except Exception:
        pass

    lo = make_layout(aprx, m, "Guelph public charging supply",
                     f"Source: {STATION_SRC}. 51 sites; straight-line 1 km reach. ArcGIS Pro 3.6. Basemap: Esri.",
                     [st], 1500, "Guelph public charging supply")
    export(lo, "map1_guelph_supply")


def map_methods(aprx):
    m = aprx.createMap("Where each method adds 8 sites")
    m.spatialReference = UTM17
    add_basemap(m)
    dp_path = os.path.join(GDB, "guelph_demand_points")
    dp = add(m, dp_path, "Census DAs: home-charging gap (size = need)")
    sym = dp.symbology
    sym.updateRenderer("GraduatedColorsRenderer")
    sym.renderer.classificationField = "gap"
    sym.renderer.breakCount = 5
    ramp = color_ramp(aprx, ["Oranges (5 Classes)", "Yellow to Red", "Oranges*"])
    if ramp:
        sym.renderer.colorRamp = ramp
    dp.symbology = sym
    try:
        needs = [r[0] for r in arcpy.da.SearchCursor(dp_path, ["need"]) if r[0] is not None]
        add_size_by_need(dp, "need", min(needs), max(needs))
        log("  demand points sized by need (CIM size visual variable)")
    except Exception as e:
        problems.append(f"size-by-need visual variable not applied: {e}")
        log(f"  size by need not applied: {e}")

    st = add(m, os.path.join(GDB, "stations_utm"), "Existing public sites (NRCan)")
    simple_point(st, (60, 60, 60), 6, shape="Circle 1")

    mc = add(m, os.path.join(GDB, "guelph_proposed_max_cover"), "B. Max coverage: new sites")
    simple_point(mc, (30, 100, 220), 14, shape="Square 1", outline=(255, 255, 255))
    cg = add(m, os.path.join(GDB, "guelph_proposed_chargegap"), "C. ChargeGap: new sites")
    simple_point(cg, (200, 30, 120), 16, shape="Star 1", outline=(255, 255, 255))

    lo = make_layout(aprx, m, "Where each method adds 8 sites",
                     "Source: Statistics Canada 2021 Census (GAF, Census Profile); " + STATION_SRC + ".\n"
                     "ChargeGap model: k = 8, 1 km straight-line reach, 75% port uptime. Basemap: Esri.",
                     [dp], 1000, "Where each method adds 8 sites")
    export(lo, "map2_methods_new_sites")


def map_corridors(aprx):
    m = aprx.createMap("NRCan priority corridors and Guelph sites")
    m.spatialReference = UTM17
    add_basemap(m)
    try:
        svc = m.addDataFromPath(CORRIDOR_URL)
    except Exception as e:
        problems.append(f"corridor map service did not load, map 3 skipped: {e}")
        log(f"  corridor service failed: {e}")
        aprx.deleteItem(m)
        return False
    if getattr(svc, "isBroken", False):
        problems.append("corridor map service layer is broken, map 3 skipped")
        aprx.deleteItem(m)
        return False
    svc.name = "NRCan EV public charging planning map (priority corridors)"
    svc.transparency = 20
    st = add(m, os.path.join(GDB, "stations_utm"), "Guelph public charging sites")
    simple_point(st, (20, 20, 20), 7, shape="Circle 1")

    lo = make_layout(aprx, m, "NRCan priority corridors and Guelph sites",
                     "Source: NRCan Charging_CorridorV2_en map service (maps-cartes.services.geo.ca); " +
                     STATION_SRC + ". Basemap: Esri.",
                     [st], 15000, "NRCan priority corridors and Guelph sites")
    export(lo, "map3_corridors_guelph")
    return True


def main():
    if not arcpy.Exists(os.path.join(GDB, "stations_utm")):
        sys.exit("Run scripts/arcgis_analysis.py first (stations_utm missing).")
    aprx = open_project()
    log("Importing GeoJSON into the geodatabase")
    import_geojson()

    for step in (map_supply, map_methods, map_corridors):
        log(f"\n{step.__name__}")
        step(aprx)

    aprx.save()
    log(f"\nSaved {APRX_PATH}")

    log("Packaging project")
    arcpy.management.PackageProject(APRX_PATH, PPKX, "INTERNAL", "PROJECT_PACKAGE",
                                    summary="ChargeGap: Guelph EV charging maps (CIS*4900, Fall 2026)",
                                    tags="EV charging, Guelph, ChargeGap",
                                    # Blank.aprx references .\Blank.atbx, which does not exist in the
                                    # install; packaging toolboxes fails with ERROR 000229. No custom tools.
                                    include_toolboxes="NO_TOOLBOXES")
    log(f"Created {PPKX}")

    if problems:
        log("\nProblems recorded:")
        for p in problems:
            log(f"  - {p}")


if __name__ == "__main__":
    main()
