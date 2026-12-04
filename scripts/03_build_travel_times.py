"""Step 03: build_travel_times (TODO)."""
import argparse

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--p", type=int, default=20)
    args = ap.parse_args()
    raise SystemExit("TODO: implement 03_build_travel_times")
