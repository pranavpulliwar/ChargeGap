"""Core model: who needs public charging, how reliable the nearby supply is, and how to measure coverage.

Three ideas set ChargeGap apart from plain "distance to nearest charger" studies:

1. Need-weighting. Residents of apartments (and, to a lesser degree, renters) usually cannot install a
   home charger, so they depend on public charging. Demand is weighted by that share, not population alone.
2. Reliability-awareness. Public chargers are often broken: Rempel et al. (2023) found only 73.3% of 655
   fast-charging connectors in the San Francisco Bay Area working. A neighbourhood near one single-port
   charger is not really covered, so coverage is computed as the probability that at least one working
   port is reachable.
3. Redundancy (N-1). A neighbourhood is "resilient" if it would still be covered after any one site fails,
   meaning at least two separate sites are within reach.
"""

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .geo import haversine_matrix


@dataclass
class Params:
    radius_km: float = 1.0          # reach for "charging near home" (Level 2 use case)
    port_uptime: float = 0.75        # chance a single port works; grounded in Rempel et al. (2023)
    site_uptime: float = 0.95        # chance the whole site is usable (power, network, access)
    base_need: float = 0.20          # share of people who use public charging even with a driveway
    renter_factor: float = 0.50      # how much renting (outside apartments) lowers home-charging access
    new_site_ports: int = 2          # ports at each proposed site
    monte_carlo_runs: int = 2000
    seed: int = 4900

    def to_dict(self):
        return asdict(self)


# ---------- demand ----------

def home_charging_gap(apartment_share, renter_share, renter_factor):
    """Share of households likely to lack home charging.
    Apartments are assumed to lack it; non-apartment renters lack it with probability renter_factor."""
    apt = np.clip(np.asarray(apartment_share, float), 0, 1)
    rent = np.clip(np.asarray(renter_share, float), 0, 1)
    non_apt_renters = np.clip(rent - apt, 0, None)  # renters not already counted as apartment dwellers
    return np.clip(apt + renter_factor * non_apt_renters, 0, 1)


def add_need(demand: pd.DataFrame, p: Params) -> pd.DataFrame:
    """Add `gap` (home-charging gap share) and `need` (people relying on public charging) columns."""
    d = demand.copy()
    d["gap"] = home_charging_gap(d["apartment_share"], d["renter_share"], p.renter_factor)
    d["need"] = d["population"] * (p.base_need + (1 - p.base_need) * d["gap"])
    return d


# ---------- supply ----------

def site_availability(ports, p: Params):
    """Probability that a site has at least one working port."""
    ports = np.maximum(np.asarray(ports, float), 1)
    return p.site_uptime * (1 - (1 - p.port_uptime) ** ports)


def reach_matrix(demand, sites, radius_km):
    """Boolean matrix [demand, site]: is the site within reach of the demand point?"""
    if len(sites) == 0:
        return np.zeros((len(demand), 0), dtype=bool)
    dist = haversine_matrix(demand["lat"], demand["lon"], sites["lat"], sites["lon"])
    return dist <= radius_km


# ---------- metrics ----------

def evaluate(demand: pd.DataFrame, sites: pd.DataFrame, p: Params) -> dict:
    """Coverage metrics for a set of sites (existing plus any proposed)."""
    reach = reach_matrix(demand, sites, p.radius_km)
    pop = demand["population"].to_numpy(float)
    need = demand["need"].to_numpy(float)
    avail = site_availability(sites["ports"], p) if len(sites) else np.zeros(0)

    n_in_reach = reach.sum(axis=1)
    covered = n_in_reach >= 1
    resilient = n_in_reach >= 2
    # chance that at least one reachable site works (sites treated as independent)
    fail_all = np.prod(np.where(reach, 1 - avail[None, :], 1.0), axis=1)
    reliable = 1 - fail_all

    high_gap = demand["gap"].to_numpy() >= np.median(demand["gap"])

    def share(mask_or_prob, weights, subset=None):
        w = weights if subset is None else weights * subset
        return float((w * mask_or_prob).sum() / w.sum()) if w.sum() > 0 else 0.0

    return {
        "population_covered": share(covered, pop),
        "need_covered": share(covered, need),
        "need_reliably_covered": share(reliable, need),
        "need_resilient_n1": share(resilient, need),
        "need_reliably_covered_high_gap": share(reliable, need, high_gap),
        "need_reliably_covered_low_gap": share(reliable, need, ~high_gap),
        "per_point_reliability": reliable,
        "per_point_sites_in_reach": n_in_reach,
    }


def scalar_metrics(m: dict) -> dict:
    return {k: v for k, v in m.items() if not isinstance(v, np.ndarray)}


def simulate_outages(demand, sites, p: Params, runs=None):
    """Monte Carlo: randomly knock out ports and sites, return the need covered in each run.
    Shows the bad-day picture, not just the average."""
    runs = runs or p.monte_carlo_runs
    rng = np.random.default_rng(p.seed)
    reach = reach_matrix(demand, sites, p.radius_km)
    need = demand["need"].to_numpy(float)
    ports = np.maximum(sites["ports"].to_numpy(int), 1)
    out = np.empty(runs)
    for r in range(runs):
        site_ok = rng.random(len(sites)) < p.site_uptime
        any_port = rng.binomial(ports, p.port_uptime) > 0
        working = site_ok & any_port
        covered = (reach & working[None, :]).any(axis=1)
        out[r] = (need * covered).sum() / need.sum()
    return out
