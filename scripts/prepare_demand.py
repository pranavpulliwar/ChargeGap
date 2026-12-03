"""Build the demand file (one row per 2021 dissemination area) for any Canadian municipality.

Needs two Statistics Canada downloads (see README, "Getting the census files"):
  1. Geographic Attribute File, 2021 (catalogue 92-151-X), CSV: DA ids, representative points, population.
  2. Census Profile 2021 for dissemination areas in the province (catalogue 98-401-X2021006), CSV:
     dwelling type and tenure counts.

    python scripts/prepare_demand.py --gaf data/raw/gaf.csv --profile data/raw/profile_ON.csv \
        --csd 3523008 --out data/guelph_demand.csv

3523008 is the census subdivision code for the City of Guelph.
"""

import argparse
import sys
from pathlib import Path

import pandas as pd

APARTMENT_ROWS = [
    "apartment in a building that has five or more storeys",
    "apartment in a building that has fewer than five storeys",
    "apartment or flat in a duplex",
]
DWELLING_TOTAL = "total - occupied private dwellings by structural type of dwelling"
TENURE_TOTAL = "total - private households by tenure"
RENTER = "renter"


def pick(cols, prefix):
    """GAF column names carry English_French suffixes (e.g. DAUID_ADIDU). Match on the English prefix."""
    hits = [c for c in cols if c.upper().startswith(prefix.upper())]
    if not hits:
        sys.exit(f"Could not find a column starting with {prefix!r}. Columns: {list(cols)[:30]}")
    return hits[0]


def read_gaf(path, csd_codes):
    head = pd.read_csv(path, nrows=0, encoding="latin-1").columns
    c_da, c_lat, c_lon = pick(head, "DAUID"), pick(head, "DARPLAT"), pick(head, "DARPLONG")
    c_csd = pick(head, "CSDUID")
    has_dapop = any(c.upper().startswith("DAPOP") for c in head)
    if has_dapop:
        pop_cols = [pick(head, "DAPOP")]
    else:
        # The real 2021 GAF (92-151-X) has no DA population column, only block population
        # (DBPOP2021_IDPOP2021). DA population = sum of its blocks.
        pop_cols = [pick(head, "DBUID"), pick(head, "DBPOP")]
    g = pd.read_csv(path, usecols=[c_da, c_lat, c_lon, c_csd, *pop_cols], dtype=str, encoding="latin-1")
    g = g[g[c_csd].isin(csd_codes)]
    if has_dapop:
        pop = pd.to_numeric(g.drop_duplicates(c_da).set_index(c_da)[pop_cols[0]], errors="coerce")
    else:
        c_db, c_dbpop = pop_cols
        blocks = g.drop_duplicates(c_db)
        pop = pd.to_numeric(blocks[c_dbpop], errors="coerce").groupby(blocks[c_da]).sum(min_count=1)
    g = g.drop_duplicates(c_da)  # GAF has one row per block; keep one per DA
    return pd.DataFrame({
        "id": g[c_da].values, "lat": pd.to_numeric(g[c_lat]).values, "lon": pd.to_numeric(g[c_lon]).values,
        "population": g[c_da].map(pop).fillna(0).astype(int).values, "csd": g[c_csd].values,
    })


def read_profile(path, da_ids):
    want = set(da_ids)
    parts = []
    for chunk in pd.read_csv(path, chunksize=500_000, dtype=str, encoding="latin-1",
                             usecols=["ALT_GEO_CODE", "CHARACTERISTIC_ID", "CHARACTERISTIC_NAME", "C1_COUNT_TOTAL"]):
        parts.append(chunk[chunk["ALT_GEO_CODE"].isin(want)])
    prof = pd.concat(parts)
    prof["name"] = prof["CHARACTERISTIC_NAME"].str.strip().str.lower()
    prof["value"] = pd.to_numeric(prof["C1_COUNT_TOTAL"], errors="coerce")
    prof["cid"] = pd.to_numeric(prof["CHARACTERISTIC_ID"])
    prof = prof.sort_values(["ALT_GEO_CODE", "cid"])

    rows = []
    for da, g in prof.groupby("ALT_GEO_CODE"):
        dw_tot = g.loc[g["name"].str.startswith(DWELLING_TOTAL), "value"].head(1).sum()
        apts = sum(g.loc[g["name"] == a, "value"].head(1).sum() for a in APARTMENT_ROWS)
        ten = g[g["name"].str.startswith(TENURE_TOTAL)]
        ten_tot = ten["value"].head(1).sum()
        renter = 0
        if len(ten):
            after = g[g["cid"] > ten["cid"].iloc[0]]
            renter = after.loc[after["name"] == RENTER, "value"].head(1).sum()
        rows.append({"id": da,
                     "apartment_share": apts / dw_tot if dw_tot else 0.0,
                     "renter_share": renter / ten_tot if ten_tot else 0.0,
                     "dwellings": dw_tot})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gaf", required=True)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--csd", required=True, nargs="+", help="one or more CSD codes")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    gaf = read_gaf(a.gaf, set(a.csd))
    if gaf.empty:
        sys.exit("No dissemination areas found for those CSD codes.")
    prof = read_profile(a.profile, gaf["id"])
    d = gaf.merge(prof, on="id", how="left")
    missing = d["apartment_share"].isna().sum()
    d[["apartment_share", "renter_share"]] = d[["apartment_share", "renter_share"]].fillna(0)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out, index=False)
    print(f"{len(d)} dissemination areas, population {d['population'].sum():,}. "
          f"{missing} DAs had no profile data (suppressed or empty). Saved to {a.out}")


if __name__ == "__main__":
    main()
