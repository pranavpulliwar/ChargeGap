"""Three ways to choose k new charger sites from a list of candidate locations.

A. farthest    Baseline from common practice: fill the biggest geographic gap first.
B. max_cover   Classic Maximal Covering Location Problem (Church & ReVelle, 1974), solved greedily:
               cover the most residents who currently have no charger within reach.
C. chargegap   Proposed method: maximize the expected need that can reach a WORKING charger.
               Weights demand by home-charging gap and counts partial credit for unreliable existing supply,
               so a neighbourhood with one flaky charger still attracts new sites.

All three are greedy. For B and C the objective is monotone submodular, so greedy selection is guaranteed
to reach at least (1 - 1/e), about 63%, of the optimum (Nemhauser, Wolsey & Fisher, 1978).
"""

import numpy as np
import pandas as pd

from .geo import haversine_matrix
from .model import Params, reach_matrix, site_availability, evaluate


def _pick(candidates, idx, p: Params, method):
    chosen = candidates.iloc[idx].copy()
    chosen["ports"] = p.new_site_ports
    chosen["source"] = f"proposed:{method}"
    chosen["rank"] = np.arange(1, len(idx) + 1)
    return chosen.reset_index(drop=True)


def farthest(demand, existing, candidates, k, p: Params):
    dist_c_e = (haversine_matrix(candidates["lat"], candidates["lon"], existing["lat"], existing["lon"]).min(axis=1)
                if len(existing) else np.full(len(candidates), np.inf))
    nearest = dist_c_e.copy()
    chosen = []
    for _ in range(min(k, len(candidates))):
        j = int(np.argmax(np.where(np.isin(np.arange(len(candidates)), chosen), -1, nearest)))
        chosen.append(j)
        d_new = haversine_matrix(candidates["lat"], candidates["lon"],
                                 candidates["lat"].iloc[[j]], candidates["lon"].iloc[[j]])[:, 0]
        nearest = np.minimum(nearest, d_new)
    return _pick(candidates, chosen, p, "farthest")


def max_cover(demand, existing, candidates, k, p: Params):
    pop = demand["population"].to_numpy(float)
    covered = reach_matrix(demand, existing, p.radius_km).any(axis=1) if len(existing) else np.zeros(len(demand), bool)
    reach_c = reach_matrix(demand, candidates, p.radius_km)  # [demand, candidate]
    chosen = []
    for _ in range(min(k, len(candidates))):
        gain = ((pop * ~covered)[:, None] * reach_c).sum(axis=0)
        gain[chosen] = -1
        j = int(np.argmax(gain))
        if gain[j] <= 0:
            break
        chosen.append(j)
        covered |= reach_c[:, j]
    return _pick(candidates, chosen, p, "max_cover")


def chargegap(demand, existing, candidates, k, p: Params):
    need = demand["need"].to_numpy(float)
    reliab = evaluate(demand, existing, p)["per_point_reliability"] if len(existing) else np.zeros(len(demand))
    a_new = float(site_availability([p.new_site_ports], p)[0])
    reach_c = reach_matrix(demand, candidates, p.radius_km)
    chosen = []
    for _ in range(min(k, len(candidates))):
        gain = ((need * (1 - reliab) * a_new)[:, None] * reach_c).sum(axis=0)
        gain[chosen] = -1
        j = int(np.argmax(gain))
        if gain[j] <= 0:
            break
        chosen.append(j)
        hit = reach_c[:, j]
        reliab[hit] = 1 - (1 - reliab[hit]) * (1 - a_new)
    return _pick(candidates, chosen, p, "chargegap")


METHODS = {"farthest": farthest, "max_cover": max_cover, "chargegap": chargegap}


def compare(demand, existing, candidates, k, p: Params):
    """Run every method, evaluate each result on every metric. Returns (table, {method: chosen_sites})."""
    rows, picks = [], {}
    base = evaluate(demand, existing, p)
    rows.append({"method": "existing only", "k": 0, **_scalars(base)})
    for name, fn in METHODS.items():
        chosen = fn(demand, existing, candidates, k, p)
        picks[name] = chosen
        combined = pd.concat([existing, chosen], ignore_index=True)
        rows.append({"method": name, "k": len(chosen), **_scalars(evaluate(demand, combined, p))})
    return pd.DataFrame(rows), picks


def _scalars(m):
    return {k: v for k, v in m.items() if not isinstance(v, np.ndarray)}
