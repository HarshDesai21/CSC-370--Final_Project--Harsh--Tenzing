"""Step 2: grid demand zones and candidate ambulance sites.

    python scripts/02_build_demand.py --city sf

Reads:
    data/interim/sf_calls_clean.parquet   (from step 1)
    data/external/sf_stations.csv
Writes:
    data/processed/sf_zones.csv           one row per 500 m cell with calls
    data/processed/sf_candidates.csv      current stations + extra demand-driven sites
"""
import argparse

import pandas as pd

from emc.config import INTERIM, PROCESSED, ROOT, load_config
from emc.data.candidates import build_candidates
from emc.data.demand import build_grid_zones

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true", help="use the --limit sample from step 1")
    args = ap.parse_args()
    cfg = load_config(args.city)
    suffix = "_sample" if args.sample else ""

    calls = pd.read_parquet(INTERIM / f"{args.city}_calls_clean{suffix}.parquet")
    bbox = cfg["bbox"]
    zones = build_grid_zones(calls, cell_m=cfg["grid_cell_m"], origin=(bbox["lat_min"], bbox["lon_min"]))

    stations = pd.read_csv(ROOT / cfg["stations_file"])
    sites = build_candidates(stations, zones, cell_m=cfg["grid_cell_m"],
                             spacing_m=cfg.get("candidate_spacing_m", 1000),
                             min_gap_m=cfg.get("candidate_min_gap_m", 400),
                             exclude_station_ids=cfg.get("exclude_station_ids", []))

    PROCESSED.mkdir(parents=True, exist_ok=True)
    zones.to_csv(PROCESSED / f"{args.city}_zones{suffix}.csv", index=False)
    sites.to_csv(PROCESSED / f"{args.city}_candidates{suffix}.csv", index=False)

    tr = zones["train_calls"]
    top10 = tr.sort_values(ascending=False).head(int(len(zones) * 0.1)).sum() / tr.sum()
    print(f"zones: {len(zones)} cells of {cfg['grid_cell_m']} m with at least one call")
    print(f"train calls {tr.sum():,}, test calls {zones['test_calls'].sum():,}")
    print(f"busiest 10% of zones hold {top10:.0%} of train calls")
    print(f"neighborhoods: {zones['neighborhood'].nunique()}")
    print(f"candidate sites: {len(sites)} ({sites['is_current_station'].sum()} stations, "
          f"{(~sites['is_current_station']).sum()} extra)")
    print("saved", PROCESSED / f"{args.city}_zones{suffix}.csv")
    print("saved", PROCESSED / f"{args.city}_candidates{suffix}.csv")
