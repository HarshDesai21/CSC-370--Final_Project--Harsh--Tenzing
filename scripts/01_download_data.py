"""Step 1: download a sample of medical 911 calls for a city.

    python scripts/01_download_data.py --city sf --limit 1000
"""
import argparse

from emc.config import load_config
from emc.data.download import download_calls

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--limit", type=int, default=1000)
    args = ap.parse_args()
    cfg = load_config(args.city)
    start = f"{min(cfg['train_years'])}-01-01T00:00:00"
    end = f"{max(cfg['test_years'])}-12-31T23:59:59"
    out = download_calls(cfg["socrata_domain"], cfg["dataset_id"], start, end,
                         limit=args.limit, out_name=f"{args.city}_calls_sample.csv")
    print("saved", out)
