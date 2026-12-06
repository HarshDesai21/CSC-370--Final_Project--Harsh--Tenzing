"""Step 1: download medical 911 calls and station locations, then clean the calls.

    python scripts/01_download_data.py --city sf --limit 1000   # quick sample
    python scripts/01_download_data.py --city sf                # full 2023-2025 (~740k unit rows, a few minutes)
    python scripts/01_download_data.py --city sf --skip-download  # re-clean data/raw/sf_calls.csv

Writes:
    data/raw/sf_calls.csv              unit-level rows, medical calls only (not committed)
    data/interim/sf_calls_clean.parquet  one row per incident (not committed)
    data/external/sf_stations.csv      fire station coordinates (committed)
    results/tables/sf_calls_by_year.csv
"""
import argparse

import pandas as pd

from emc.config import EXTERNAL, INTERIM, RAW, RESULTS, load_config
from emc.data.clean import clean_calls, summarize
from emc.data.download import download_calls, download_sf_stations

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--limit", type=int, default=None, help="cap rows for a quick sample")
    ap.add_argument("--skip-download", action="store_true")
    args = ap.parse_args()
    cfg = load_config(args.city)
    years = cfg["train_years"] + cfg["test_years"]
    suffix = "_sample" if args.limit else ""
    raw_path = RAW / f"{args.city}_calls{suffix}.csv"

    if not args.skip_download:
        start, end = f"{min(years)}-01-01", f"{max(years) + 1}-01-01"
        print(f"downloading {args.city} medical calls {start} to {end}")
        download_calls(cfg, start, end, limit=args.limit, out_name=raw_path.name)
        print("saved", raw_path)
        if args.city == "sf":
            print("saved", download_sf_stations(cfg))

    raw = pd.read_csv(raw_path, dtype=str)
    calls = clean_calls(raw, cfg["train_years"], cfg["test_years"], bbox=cfg.get("bbox"))
    out = INTERIM / f"{args.city}_calls_clean{suffix}.parquet"
    calls.to_parquet(out, index=False)
    print("saved", out)

    table = summarize(calls)
    print(table.to_string())
    (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
    table.to_csv(RESULTS / "tables" / f"{args.city}_calls_by_year{suffix}.csv")
