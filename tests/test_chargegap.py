import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chargegap.geo import haversine_matrix  # noqa: E402
from chargegap.model import Params, home_charging_gap, add_need, site_availability, evaluate, simulate_outages  # noqa: E402
from chargegap.placement import compare, chargegap, max_cover  # noqa: E402
from chargegap.data import load_stations, synthetic_city, candidates_from_demand  # noqa: E402


def test_haversine_guelph_toronto():
    d = haversine_matrix([43.5448], [-80.2482], [43.6532], [-79.3832])[0, 0]
    assert 69 < d < 72


def test_gap_rules():
    assert home_charging_gap(1.0, 1.0, 0.5) == pytest.approx(1.0)
    assert home_charging_gap(0.0, 0.0, 0.5) == pytest.approx(0.0)
    # 20% apartments, 40% renters -> 20% + 0.5 * (40% - 20%) = 30%
    assert home_charging_gap(0.2, 0.4, 0.5) == pytest.approx(0.3)


def test_site_availability_grows_with_ports():
    p = Params()
    a = site_availability([1, 2, 4], p)
    assert a[0] == pytest.approx(0.95 * 0.75)
    assert a[0] < a[1] < a[2] < 0.95 + 1e-9


def tiny_case():
    demand = pd.DataFrame({"id": ["a", "b", "c"], "lat": [43.50, 43.50, 43.60], "lon": [-80.20, -80.21, -80.20],
                           "population": [1000, 1000, 1000], "apartment_share": [0.9, 0.9, 0.0],
                           "renter_share": [0.9, 0.9, 0.1]})
    existing = pd.DataFrame({"id": ["s1"], "name": ["s1"], "lat": [43.60], "lon": [-80.20], "ports": [4],
                             "network": ["x"], "source": ["existing"]})
    return demand, existing


def test_evaluate_counts_reach_and_resilience():
    p = Params(radius_km=1.0)
    d, e = tiny_case()
    d = add_need(d, p)
    m = evaluate(d, e, p)
    assert m["population_covered"] == pytest.approx(1 / 3)
    assert m["need_resilient_n1"] == 0.0
    assert 0 < m["need_reliably_covered"] < m["need_covered"]


def test_chargegap_prefers_high_need_uncovered_area():
    p = Params(radius_km=1.0)
    d, e = tiny_case()
    d = add_need(d, p)
    pick = chargegap(d, e, candidates_from_demand(d), 1, p)
    assert pick["id"].iloc[0] in {"a", "b"}


def test_chargegap_beats_others_on_its_own_objective():
    p = Params()
    d, e = synthetic_city()
    d = add_need(d, p)
    t = compare(d, e, candidates_from_demand(d), 6, p)[0].set_index("method")
    assert t.loc["chargegap", "need_reliably_covered"] >= t.loc["farthest", "need_reliably_covered"]
    assert t.loc["chargegap", "need_reliably_covered"] >= t.loc["max_cover", "need_reliably_covered"] - 1e-9
    assert t.loc["max_cover", "population_covered"] >= t.loc["farthest", "population_covered"]


def test_outage_sim_matches_analytic_mean():
    p = Params(monte_carlo_runs=4000)
    d, e = synthetic_city()
    d = add_need(d, p)
    sims = simulate_outages(d, e, p)
    assert sims.mean() == pytest.approx(evaluate(d, e, p)["need_reliably_covered"], abs=0.01)


def test_load_stations_filters(tmp_path):
    raw = {"fuel_stations": [
        {"id": 1, "station_name": "ok", "latitude": 43.55, "longitude": -80.25, "status_code": "E",
         "access_code": "public", "ev_level2_evse_num": 2, "ev_dc_fast_num": None, "ev_network": "A"},
        {"id": 2, "station_name": "planned", "latitude": 43.55, "longitude": -80.25, "status_code": "P",
         "access_code": "public", "ev_level2_evse_num": 2, "ev_dc_fast_num": 0, "ev_network": "A"},
        {"id": 3, "station_name": "private", "latitude": 43.55, "longitude": -80.25, "status_code": "E",
         "access_code": "private", "ev_level2_evse_num": 2, "ev_dc_fast_num": 0, "ev_network": "A"},
        {"id": 4, "station_name": "far", "latitude": 49.0, "longitude": -123.0, "status_code": "E",
         "access_code": "public", "ev_level2_evse_num": 1, "ev_dc_fast_num": 2, "ev_network": "B"},
    ]}
    f = tmp_path / "s.json"
    f.write_text(json.dumps(raw))
    s = load_stations(f, bbox=[43.4, -80.4, 43.7, -80.1])
    assert list(s["name"]) == ["ok"]
    assert s["ports"].iloc[0] == 2


def test_prepare_demand_on_mock_statcan_files(tmp_path):
    gaf = pd.DataFrame({"DAUID_ADIDU": ["35230001", "35230001", "35230002", "35990001"],
                        "DARPLAT_ADLAT": [43.55, 43.55, 43.53, 44.0],
                        "DARPLONG_ADLONG": [-80.25, -80.25, -80.22, -79.0],
                        "DAPOP_2021_ADPOP_2021": [500, 500, 700, 100],
                        "CSDUID_SDRIDU": ["3523008", "3523008", "3523008", "3599999"]})
    gaf.to_csv(tmp_path / "gaf.csv", index=False)
    rows = []
    for da, apt5, apt_lt5, total, renter, hh in [("35230001", 30, 20, 100, 60, 100), ("35230002", 0, 0, 200, 20, 200)]:
        rows += [(da, 41, "Total - Occupied private dwellings by structural type of dwelling - 100% data", total),
                 (da, 42, "  Single-detached house", total - apt5 - apt_lt5),
                 (da, 44, "  Apartment in a building that has five or more storeys", apt5),
                 (da, 47, "    Apartment in a building that has fewer than five storeys", apt_lt5),
                 (da, 1414, "Total - Private households by tenure - 25% sample data", hh),
                 (da, 1415, "  Owner", hh - renter),
                 (da, 1416, "  Renter", renter)]
    prof = pd.DataFrame(rows, columns=["ALT_GEO_CODE", "CHARACTERISTIC_ID", "CHARACTERISTIC_NAME", "C1_COUNT_TOTAL"])
    prof.to_csv(tmp_path / "profile.csv", index=False)
    out = tmp_path / "demand.csv"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "prepare_demand.py"), "--gaf", str(tmp_path / "gaf.csv"),
                    "--profile", str(tmp_path / "profile.csv"), "--csd", "3523008", "--out", str(out)], check=True)
    d = pd.read_csv(out, dtype={"id": str}).set_index("id")
    assert len(d) == 2
    assert d.loc["35230001", "apartment_share"] == pytest.approx(0.5)
    assert d.loc["35230001", "renter_share"] == pytest.approx(0.6)
    assert d.loc["35230002", "apartment_share"] == 0


def test_prepare_demand_real_2021_gaf_layout_sums_block_population(tmp_path):
    """The real 2021 GAF has no DA population column; DA population is the sum of block populations."""
    gaf = pd.DataFrame({"CSDUID_SDRIDU": ["3523008", "3523008", "3523008", "3599999"],
                        "DAUID_ADIDU": ["35230001", "35230001", "35230002", "35990001"],
                        "DARPLAT_ADLAT": [43.55, 43.55, 43.53, 44.0],
                        "DARPLONG_ADLONG": [-80.25, -80.25, -80.22, -79.0],
                        "DBUID_IDIDU": ["35230001001", "35230001002", "35230002001", "35990001001"],
                        "DBPOP2021_IDPOP2021": [300, 200, 700, 100]})
    gaf.to_csv(tmp_path / "gaf.csv", index=False)
    prof = pd.DataFrame([("35230001", 41, "Total - Occupied private dwellings by structural type of dwelling - 100% data", 10),
                         ("35230001", 45, "  Apartment or flat in a duplex", 4),
                         ("35230001", 1414, "Total - Private households by tenure - 25% sample data", 10),
                         ("35230001", 1416, "  Renter", 3)],
                        columns=["ALT_GEO_CODE", "CHARACTERISTIC_ID", "CHARACTERISTIC_NAME", "C1_COUNT_TOTAL"])
    prof.to_csv(tmp_path / "profile.csv", index=False)
    out = tmp_path / "demand.csv"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "prepare_demand.py"), "--gaf", str(tmp_path / "gaf.csv"),
                    "--profile", str(tmp_path / "profile.csv"), "--csd", "3523008", "--out", str(out)], check=True)
    d = pd.read_csv(out, dtype={"id": str}).set_index("id")
    assert len(d) == 2
    assert d.loc["35230001", "population"] == 500
    assert d.loc["35230002", "population"] == 700
    assert d.loc["35230001", "apartment_share"] == pytest.approx(0.4)
    assert d.loc["35230001", "renter_share"] == pytest.approx(0.3)
    assert d.loc["35230002", "apartment_share"] == 0  # no profile rows -> filled with 0
