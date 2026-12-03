"""Download every public EV charging station in Canada (or one province) from the NREL/AFDC API,
which carries Natural Resources Canada's station data.

    python scripts/fetch_stations.py                     # all of Canada
    python scripts/fetch_stations.py --province ON       # Ontario only
    NREL_API_KEY=yourkey python scripts/fetch_stations.py

DEMO_KEY works for a few calls per hour. A free personal key: https://developer.nlr.gov/signup/
"""

import argparse
import json
import os
from datetime import date
from pathlib import Path

import requests

API = "https://developer.nlr.gov/api/alt-fuel-stations/v1.json"
ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--province", help="two-letter code, e.g. ON")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    params = {
        "api_key": os.environ.get("NREL_API_KEY", "DEMO_KEY"),
        "fuel_type": "ELEC",
        "country": "CA",
        "status": "all",     # keep planned/temporarily unavailable; filtering happens in the analysis
        "access": "all",
        "limit": "all",
    }
    if args.province:
        params["state"] = args.province.upper()

    r = requests.get(API, params=params, timeout=120)
    r.raise_for_status()
    data = r.json()
    data["_fetched"] = date.today().isoformat()
    data["_source"] = "NREL Alternative Fuel Stations API (NRCan data for Canada)"

    tag = args.province.upper() if args.province else "CA"
    out = Path(args.out or ROOT / "data" / f"stations_{tag}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data))
    st = data.get("fuel_stations", [])
    print(f"Saved {len(st)} stations to {out}")


if __name__ == "__main__":
    main()
