"""Run the full ChargeGap comparison for one city.

Real data:
    python scripts/run_analysis.py --city config/guelph.json
Synthetic demo (no downloads needed; numbers are NOT findings):
    python scripts/run_analysis.py --synthetic
"""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chargegap.model import Params, add_need, evaluate, simulate_outages  # noqa: E402
from chargegap.placement import compare, METHODS  # noqa: E402
from chargegap.data import load_stations, load_demand, candidates_from_demand, synthetic_city  # noqa: E402
from chargegap.report import write_geojson, write_map  # noqa: E402


def sensitivity(demand, existing, candidates, k, p):
    """Does the ranking of methods hold when the uncertain assumptions change?"""
    rows = []
    for uptime in (0.65, 0.75, 0.85, 0.95):
        for radius in (0.8, 1.0, 1.5):
            q = replace(p, port_uptime=uptime, radius_km=radius)
            d = add_need(demand, q)
            table, _ = compare(d, existing, candidates, k, q)
            for _, r in table.iterrows():
                rows.append({"port_uptime": uptime, "radius_km": radius, "method": r["method"],
                             "need_reliably_covered": r["need_reliably_covered"],
                             "need_resilient_n1": r["need_resilient_n1"]})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", help="city config JSON (see config/guelph.json)")
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--k", type=int, default=None, help="number of new sites")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.synthetic:
        cfg = {"name": "Synthetic test city", "slug": "synthetic", "k": 8, "params": {}}
        demand, existing = synthetic_city()
    else:
        cfg = json.loads(Path(args.city).read_text())
        bbox = cfg.get("bbox")
        demand = load_demand(ROOT / cfg["demand_file"], bbox)
        existing = load_stations(ROOT / cfg["stations_file"], bbox)

    p = Params(**cfg.get("params", {}))
    k = args.k or cfg.get("k", 8)
    out = Path(args.out or ROOT / "outputs" / cfg["slug"])
    out.mkdir(parents=True, exist_ok=True)

    demand = add_need(demand, p)
    candidates = candidates_from_demand(demand)
    print(f"{cfg['name']}: {len(demand)} demand points, {len(existing)} existing sites "
          f"({int(existing['ports'].sum())} ports), {len(candidates)} candidates, k={k}")

    table, picks = compare(demand, existing, candidates, k, p)

    # bad-day view: 5th percentile of need covered under random outages
    combos = {"existing only": existing}
    combos.update({m: pd.concat([existing, picks[m]], ignore_index=True) for m in METHODS})
    p05, mean = {}, {}
    for m, sites in combos.items():
        sims = simulate_outages(demand, sites, p)
        p05[m], mean[m] = float(np.percentile(sims, 5)), float(sims.mean())
    table["outage_sim_mean"] = table["method"].map(mean)
    table["outage_sim_p05"] = table["method"].map(p05)
    table.to_csv(out / "results.csv", index=False)

    sens = sensitivity(demand, existing, candidates, k, p)
    sens.to_csv(out / "sensitivity.csv", index=False)

    reliability = {"existing": evaluate(demand, existing, p)["per_point_reliability"]}
    for m in METHODS:
        reliability[m] = evaluate(demand, combos[m], p)["per_point_reliability"]
    demand_out = demand.copy()
    for m, r in reliability.items():
        demand_out[f"rel_{m}"] = r
    demand_out.to_csv(out / "demand_scored.csv", index=False)

    write_geojson(out / "demand_points.geojson", demand_out,
                  ["id", "population", "apartment_share", "renter_share", "gap", "need"] + [f"rel_{m}" for m in reliability])
    write_geojson(out / "existing_stations.geojson", existing, ["id", "name", "ports", "l2_ports", "dcfc_ports", "network"])
    for m, df in picks.items():
        write_geojson(out / f"proposed_{m}.geojson", df, ["id", "rank", "ports", "source"])
    write_map(out / "map.html", cfg["name"], demand, existing, picks, reliability, table, p, synthetic=args.synthetic)
    (out / "run_settings.json").write_text(json.dumps({"city": cfg, "k": k, "params": p.to_dict()}, indent=2))

    pd.set_option("display.width", 200)
    show = table[["method", "k", "population_covered", "need_covered", "need_reliably_covered",
                  "need_resilient_n1", "need_reliably_covered_high_gap", "outage_sim_p05"]].copy()
    for c in show.columns[2:]:
        show[c] = (show[c] * 100).round(1)
    print(show.to_string(index=False))
    print(f"\nOutputs written to {out}")


if __name__ == "__main__":
    main()
