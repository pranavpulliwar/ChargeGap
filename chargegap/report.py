"""Outputs: GeoJSON layers for ArcGIS Pro / ArcGIS Online, an interactive Leaflet map, and a results table."""

import json
from pathlib import Path

import numpy as np
import pandas as pd


def to_geojson(df, props):
    feats = []
    for _, r in df.iterrows():
        feats.append({
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [round(float(r["lon"]), 6), round(float(r["lat"]), 6)]},
            "properties": {k: _clean(r[k]) for k in props if k in r},
        })
    return {"type": "FeatureCollection", "features": feats}


def _clean(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else round(float(v), 4)
    return v


def write_geojson(path, df, props):
    Path(path).write_text(json.dumps(to_geojson(df, props)))


MAP_TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ChargeGap: __TITLE__</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
 body{margin:0;font-family:system-ui,-apple-system,Segoe UI,sans-serif;color:#1d2330}
 #wrap{display:grid;grid-template-columns:360px 1fr;height:100vh}
 #side{padding:18px 20px;overflow:auto;border-right:1px solid #e3e6eb;background:#fafbfc}
 #map{height:100%}
 h1{font-size:19px;margin:0 0 4px} .sub{color:#5b6475;font-size:13px;margin:0 0 14px}
 .warn{background:#fff4e0;border:1px solid #f0c674;padding:8px 10px;border-radius:6px;font-size:12.5px;margin-bottom:14px}
 table{border-collapse:collapse;width:100%;font-size:12.5px;margin:8px 0 14px}
 th,td{padding:5px 4px;border-bottom:1px solid #e3e6eb;text-align:right} th:first-child,td:first-child{text-align:left}
 th{font-weight:600;color:#5b6475} tr.sel td{background:#eef4ff}
 .btns button{margin:0 6px 6px 0;padding:6px 10px;border:1px solid #c8cdd6;background:#fff;border-radius:6px;cursor:pointer;font-size:12.5px}
 .btns button.on{background:#1d2330;color:#fff;border-color:#1d2330}
 .legend{font-size:12px;color:#5b6475;line-height:1.7} .sw{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:6px;vertical-align:-1px}
 p.note{font-size:12px;color:#5b6475}
</style></head><body><div id="wrap"><div id="side">
<h1>ChargeGap: __TITLE__</h1>
<p class="sub">Need- and reliability-aware EV charger placement</p>
__WARNING__
<div class="btns" id="btns"></div>
<table id="tbl"></table>
<div class="legend">
 <div><span class="sw" style="background:#c0392b"></span>Low chance of reaching a working charger</div>
 <div><span class="sw" style="background:#f1c40f"></span>Medium</div>
 <div><span class="sw" style="background:#27ae60"></span>High</div>
 <div>Circle size = residents relying on public charging</div>
 <div><span class="sw" style="background:#1d2330"></span>Existing public station &nbsp; <span class="sw" style="background:#7b2ff7"></span>Proposed site</div>
</div>
<p class="note">Reach radius __RADIUS__ km, straight line. Port uptime __UPTIME__. Settings and sources are in the project README.</p>
</div><div id="map"></div></div>
<script>
const D=__DATA__;
const map=L.map('map').setView(D.center,13);
L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png',{maxZoom:19,attribution:'&copy; OpenStreetMap contributors &copy; CARTO'}).addTo(map);
const col=r=>r<0.34?'#c0392b':r<0.67?'#f1c40f':'#27ae60';
let layer=L.layerGroup().addTo(map);
const maxNeed=Math.max(...D.demand.map(d=>d.need));
const metrics=[['need_reliably_covered','Reliable need'],['need_resilient_n1','N-1 resilient'],['population_covered','Pop. in reach']];
function draw(m){
 layer.clearLayers();
 const rel=D.reliability[m];
 D.demand.forEach((d,i)=>L.circleMarker([d.lat,d.lon],{radius:3+9*Math.sqrt(d.need/maxNeed),color:col(rel[i]),fillColor:col(rel[i]),fillOpacity:.55,weight:1})
  .bindTooltip(`DA ${d.id}<br>Population ${d.population}<br>No home charging (est.) ${(d.gap*100).toFixed(0)}%<br>Chance a working charger is in reach ${(rel[i]*100).toFixed(0)}%`).addTo(layer));
 D.existing.forEach(s=>L.circleMarker([s.lat,s.lon],{radius:5,color:'#fff',weight:1.5,fillColor:'#1d2330',fillOpacity:1})
  .bindTooltip(`${s.name}<br>${s.ports} port(s), ${s.network}`).addTo(layer));
 (D.proposed[m]||[]).forEach(s=>L.marker([s.lat,s.lon],{icon:L.divIcon({className:'',html:`<div style="background:#7b2ff7;color:#fff;border-radius:50%;width:22px;height:22px;line-height:22px;text-align:center;font:600 12px system-ui;border:2px solid #fff">${s.rank}</div>`})})
  .bindTooltip(`Proposed site #${s.rank} (${m})`).addTo(layer));
 document.querySelectorAll('#btns button').forEach(b=>b.classList.toggle('on',b.dataset.m===m));
 document.querySelectorAll('#tbl tr[data-m]').forEach(r=>r.classList.toggle('sel',r.dataset.m===m));
}
const btns=document.getElementById('btns');
Object.keys(D.reliability).forEach(m=>{const b=document.createElement('button');b.textContent=D.labels[m];b.dataset.m=m;b.onclick=()=>draw(m);btns.appendChild(b)});
document.getElementById('tbl').innerHTML='<tr><th>Scenario</th>'+metrics.map(x=>`<th>${x[1]}</th>`).join('')+'</tr>'+
 D.table.map(r=>`<tr data-m="${r.key}"><td>${D.labels[r.key]}</td>`+metrics.map(x=>`<td>${(r[x[0]]*100).toFixed(1)}%</td>`).join('')+'</tr>').join('');
draw(Object.keys(D.reliability).slice(-1)[0]);
</script></body></html>"""

LABELS = {"existing": "Existing only", "farthest": "A: Farthest gap",
          "max_cover": "B: Max coverage", "chargegap": "C: ChargeGap"}


def write_map(path, title, demand, existing, picks, reliability, table, p, synthetic=False):
    key_of = {"existing only": "existing"}
    tbl = table.copy()
    tbl["key"] = tbl["method"].map(lambda m: key_of.get(m, m))
    data = {
        "center": [float(demand["lat"].mean()), float(demand["lon"].mean())],
        "demand": demand[["id", "lat", "lon", "population", "gap", "need"]].round(5).to_dict("records"),
        "existing": existing[["lat", "lon", "name", "ports", "network"]].astype({"name": str, "network": str}).to_dict("records"),
        "proposed": {m: df[["lat", "lon", "rank"]].to_dict("records") for m, df in picks.items()},
        "reliability": {m: [round(float(x), 4) for x in r] for m, r in reliability.items()},
        "table": tbl.drop(columns=["method"]).to_dict("records"),
        "labels": LABELS,
    }
    warning = ('<div class="warn"><b>Synthetic test data.</b> This map runs the pipeline on a made-up city '
               'so the method can be checked. These numbers are not findings about Guelph.</div>') if synthetic else ""
    html = (MAP_TEMPLATE.replace("__TITLE__", title).replace("__WARNING__", warning)
            .replace("__RADIUS__", f"{p.radius_km:g}").replace("__UPTIME__", f"{p.port_uptime:.0%}")
            .replace("__DATA__", json.dumps(data, default=_clean)))
    Path(path).write_text(html)
