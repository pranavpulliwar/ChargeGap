"""Quick first look at real station data for one city: how much supply exists and how fragile it is.
Needs only the station download (no census files).

    python scripts/fetch_stations.py --province ON
    python scripts/station_summary.py --city config/guelph.json
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chargegap.data import load_stations  # noqa: E402
from chargegap.model import Params, site_availability  # noqa: E402

MAP = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>__NAME__ public EV chargers</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>body{margin:0;font-family:system-ui,sans-serif}#m{height:100vh}
.box{position:absolute;z-index:999;top:12px;left:56px;background:#fff;padding:10px 14px;border-radius:8px;
box-shadow:0 1px 4px #0003;font-size:13px;line-height:1.6;max-width:320px}</style></head><body>
<div class="box"><b>__NAME__: public EV charging sites</b><br>__STATS__<br>
<span style="color:#c0392b">&#9679;</span> 1 port &nbsp;<span style="color:#e6a700">&#9679;</span> 2 ports
&nbsp;<span style="color:#27ae60">&#9679;</span> 3+ ports &nbsp;&#9670; has DC fast<br>
<span style="color:#666">Source: NRCan via NREL AFDC, fetched __DATE__</span></div><div id="m"></div><script>
const S=__DATA__;const m=L.map('m').setView([S[0].lat,S[0].lon],12);
L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',{attribution:'&copy; OpenStreetMap contributors &copy; CARTO'}).addTo(m);
const b=[];S.forEach(s=>{const c=s.ports>=3?'#27ae60':s.ports==2?'#e6a700':'#c0392b';b.push([s.lat,s.lon]);
L.circleMarker([s.lat,s.lon],{radius:s.dcfc_ports>0?9:6,color:'#fff',weight:1.5,fillColor:c,fillOpacity:.95})
.bindTooltip(`${s.name}<br>${s.l2_ports} Level 2, ${s.dcfc_ports} DC fast<br>${s.network}<br>Chance usable: ${(s.avail*100).toFixed(0)}%`).addTo(m)});
m.fitBounds(b,{padding:[30,30]});</script></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True)
    a = ap.parse_args()
    cfg = json.loads(Path(a.city).read_text())
    path = ROOT / cfg["stations_file"]
    s = load_stations(path, cfg.get("bbox"))
    p = Params(**cfg.get("params", {}))
    if s.empty:
        sys.exit("No public stations found in the bounding box.")
    s["avail"] = site_availability(s["ports"], p)

    fetched = json.loads(path.read_text()).get("_fetched", "unknown date")
    one = (s["ports"] == 1).mean()
    stats = {
        "public sites": len(s),
        "ports": int(s["ports"].sum()),
        "Level 2 ports": int(s["l2_ports"].sum()),
        "DC fast ports": int(s["dcfc_ports"].sum()),
        "sites with only 1 port": f"{(s['ports'] == 1).sum()} ({one:.0%})",
        "sites with DC fast": int((s["dcfc_ports"] > 0).sum()),
        "networks": s["network"].nunique(),
        f"avg chance a site is usable (port uptime {p.port_uptime:.0%})": f"{s['avail'].mean():.0%}",
    }
    print(f"\n{cfg['name']} (stations fetched {fetched})")
    for k, v in stats.items():
        print(f"  {k:<55} {v}")
    print("\nTop networks by sites:")
    print(s["network"].value_counts().head(8).to_string())

    out = ROOT / "outputs" / cfg["slug"]
    out.mkdir(parents=True, exist_ok=True)
    s.to_csv(out / "stations.csv", index=False)
    html = (MAP.replace("__NAME__", cfg["name"]).replace("__DATE__", fetched)
            .replace("__STATS__", f"{len(s)} sites, {int(s['ports'].sum())} ports; {one:.0%} of sites have a single port")
            .replace("__DATA__", s[["name", "lat", "lon", "ports", "l2_ports", "dcfc_ports", "network", "avail"]]
                     .astype({"name": str, "network": str}).to_json(orient="records")))
    (out / "stations_map.html").write_text(html)
    print(f"\nMap: {out / 'stations_map.html'}")


if __name__ == "__main__":
    main()
