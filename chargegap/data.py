"""Loading and cleaning inputs.

Stations: Natural Resources Canada data, served through the NREL/AFDC Alternative Fuel Stations API
(the same database behind NRCan's Electric Charging and Alternative Fuelling Stations Locator).

Demand: one row per 2021 census dissemination area (DA): representative point, population,
share of dwellings that are apartments, share of households that rent.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .geo import in_bbox

DEMAND_COLUMNS = ["id", "lat", "lon", "population", "apartment_share", "renter_share"]


def load_stations(path, bbox=None, include_planned=False, public_only=True):
    """Read AFDC JSON (as saved by scripts/fetch_stations.py) or CSV and return a tidy site table."""
    path = Path(path)
    if path.suffix == ".json":
        raw = json.loads(path.read_text())
        df = pd.DataFrame(raw.get("fuel_stations", raw))
    else:
        df = pd.read_csv(path)

    for col in ["ev_level1_evse_num", "ev_level2_evse_num", "ev_dc_fast_num"]:
        if col not in df:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

    keep = pd.Series(True, index=df.index)
    if "status_code" in df:
        ok = {"E", "P"} if include_planned else {"E"}
        keep &= df["status_code"].isin(ok)
    if public_only and "access_code" in df:
        keep &= df["access_code"].str.lower().eq("public")
    df = df[keep].copy()

    out = pd.DataFrame({
        "id": df.get("id", pd.Series(range(len(df)), index=df.index)).astype(str),
        "name": df.get("station_name", ""),
        "lat": pd.to_numeric(df["latitude"], errors="coerce"),
        "lon": pd.to_numeric(df["longitude"], errors="coerce"),
        "l2_ports": df["ev_level2_evse_num"] + df["ev_level1_evse_num"],
        "dcfc_ports": df["ev_dc_fast_num"],
        "network": df.get("ev_network", "unknown"),
        "city": df.get("city", ""),
        "province": df.get("state", ""),
    }).dropna(subset=["lat", "lon"])
    out["ports"] = (out["l2_ports"] + out["dcfc_ports"]).clip(lower=1)
    out["source"] = "existing"
    if bbox is not None:
        out = out[in_bbox(out["lat"], out["lon"], bbox)]
    return out.reset_index(drop=True)


def load_demand(path, bbox=None):
    d = pd.read_csv(path, dtype={"id": str})
    missing = [c for c in DEMAND_COLUMNS if c not in d]
    if missing:
        raise ValueError(f"demand file missing columns: {missing}")
    d = d[d["population"] > 0].copy()
    if bbox is not None:
        d = d[in_bbox(d["lat"], d["lon"], bbox)]
    return d.reset_index(drop=True)


def candidates_from_demand(demand, min_population=1):
    """Default candidate sites: populated DA representative points.
    In the ArcGIS stage these can be swapped for real parcels (plazas, libraries, municipal lots)."""
    c = demand[demand["population"] >= min_population][["id", "lat", "lon"]].copy()
    c["name"] = "Candidate near DA " + c["id"]
    return c.reset_index(drop=True)


def synthetic_city(seed=1, n_demand=300, n_stations=25, center=(43.545, -80.248), spread_km=5.0):
    """A clearly fake city used ONLY for tests and the demo. Never report these numbers as findings.
    Dense apartment core, suburban edges, stations clustered downtown."""
    rng = np.random.default_rng(seed)
    km_lat = 1 / 110.57
    km_lon = 1 / (111.32 * np.cos(np.radians(center[0])))
    r = spread_km * np.sqrt(rng.random(n_demand))
    t = rng.random(n_demand) * 2 * np.pi
    lat = center[0] + r * np.sin(t) * km_lat
    lon = center[1] + r * np.cos(t) * km_lon
    core = np.exp(-(r / 2.0) ** 2)
    demand = pd.DataFrame({
        "id": [f"SYN{i:04d}" for i in range(n_demand)],
        "lat": lat, "lon": lon,
        "population": rng.integers(300, 900, n_demand),
        "apartment_share": np.clip(0.75 * core + rng.normal(0, 0.08, n_demand), 0, 1),
        "renter_share": np.clip(0.65 * core + 0.15 + rng.normal(0, 0.08, n_demand), 0, 1),
    })
    # one off-centre apartment cluster with no chargers: the kind of place ChargeGap should find
    cluster = rng.choice(n_demand, 15, replace=False)
    demand.loc[cluster, ["lat", "lon"]] = [center[0] - 3 * km_lat, center[1] + 2.5 * km_lon]
    demand.loc[cluster, "lat"] += rng.normal(0, 0.3 * km_lat, 15)
    demand.loc[cluster, "lon"] += rng.normal(0, 0.3 * km_lon, 15)
    demand.loc[cluster, ["apartment_share", "renter_share"]] = [0.9, 0.85]

    rs = 2.5 * np.sqrt(rng.random(n_stations))
    ts = rng.random(n_stations) * 2 * np.pi
    stations = pd.DataFrame({
        "id": [f"SYNST{i:03d}" for i in range(n_stations)],
        "name": [f"Synthetic station {i}" for i in range(n_stations)],
        "lat": center[0] + rs * np.sin(ts) * km_lat,
        "lon": center[1] + rs * np.cos(ts) * km_lon,
        "l2_ports": rng.choice([1, 1, 2, 2, 4], n_stations),
        "dcfc_ports": rng.choice([0, 0, 0, 2], n_stations),
        "network": rng.choice(["NetA", "NetB", "NetC"], n_stations),
        "city": "Synthetic", "province": "ON",
    })
    stations["ports"] = stations["l2_ports"] + stations["dcfc_ports"]
    stations["source"] = "existing"
    return demand, stations
