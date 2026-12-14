"""Step 3: drive-time matrix from every candidate site to every demand zone.

    python scripts/03_build_travel_times.py --city sf
    python scripts/03_build_travel_times.py --city sf --reuse          # skip OSM, recalibrate only
    python scripts/03_build_travel_times.py --city sf --straight-line   # rough offline fallback

Downloads the drive network with OSMnx the first time (cached in ./cache and
data/interim/sf_drive.graphml), then runs one Dijkstra per site.

Then it turns drive time into response time: response = delay + factor * drive, with
delay and factor fitted on train-year (2023-2024) zones against the real median
first-unit time of priority 3 calls (see emc/model/calibration.py). 2025 zones are only
used to report how well the fit holds up.

Because one median delay hides the spread (a quarter of real priority 3 calls take over
8 minutes), step 4 scores EXPECTED coverage: 20 equally likely delays taken from the real
train-year calls, so a call counts by its chance of being reached in time. This script
checks that idea by comparing the current stations' expected coverage to the real share
of priority 3 calls reached within the threshold, for 2023-24 and for 2025.

Writes:
    data/interim/sf_drive_minutes.npy        free-flow drive minutes[site, zone]
    data/interim/sf_response_minutes.npy     median-delay response minutes[site, zone] (for mean/p90 times)
    data/interim/sf_delay_model.npz          20 delay scenarios + factor (step 4 coverage uses this)
    data/processed/sf_snap.csv               snapped OSM node and snap distance per site/zone
    results/tables/sf_drive_time_check.csv   per zone: home-station drive time, calibrated response
                                             time, real median first-unit / first-ambulance times
    results/tables/sf_response_calibration.csv   fitted delay and factor, train/test error, coverage
"""
import argparse

import numpy as np
import pandas as pd

from emc.config import INTERIM, PROCESSED, RESULTS, load_config
from emc.data.demand import to_xy
from emc.model.calibration import (apply_response_model, calibration_table, delay_scenarios,
                                   fit_response_model, scenario_rows, score_fit)
from emc.model.coverage import covered_demand
from emc.model.travel_time import drive_time_matrix, load_drive_graph, straight_line_minutes


def _sid(x) -> str:
    """Station ids come back as 1, "01" or 1.0 depending on the CSV; normalize to "1"."""
    return str(x).split(".")[0].lstrip("0")


def check_against_real(zones, sites, minutes):
    """Modeled minutes from the zone's own station (station_area) vs. real first-unit times."""
    if "train_p3_first_unit_med" not in zones or "station_area" not in zones:
        return None
    st = sites[sites["is_current_station"]].copy()
    col_of = {_sid(sid): i for i, sid in zip(st.index, st["station_id"])}
    rows = []
    for zi, z in zones.iterrows():
        j = col_of.get(_sid(z["station_area"]))
        if j is None or pd.isna(z["train_p3_first_unit_med"]):
            continue
        row = {"zone_id": z["zone_id"], "station_area": z["station_area"],
               "train_p3_calls": z["train_p3"], "test_p3_calls": z.get("test_p3", np.nan),
               "modeled_drive_min": minutes[j, zi],
               "real_first_unit_med_min": z["train_p3_first_unit_med"]}
        for col in ("test_p3_first_unit_med", "train_p3_first_amb_med", "test_p3_first_amb_med"):
            row[col] = z.get(col, np.nan)
        rows.append(row)
    return pd.DataFrame(rows)


def call_residuals(calls, zones, check, cfg, factor, split, target_col):
    """Per priority 3 call: real time - factor * drive time from its zone's home station."""
    c = calls[calls["split"].eq(split) & pd.to_numeric(calls["priority"], errors="coerce").eq(3)]
    c = c.dropna(subset=["lat", "lon", target_col])
    x, y = to_xy(c["lat"], c["lon"], cfg["bbox"]["lat_min"], cfg["bbox"]["lon_min"])
    key = pd.DataFrame({"row": np.floor(y / cfg["grid_cell_m"]).astype(int),
                        "col": np.floor(x / cfg["grid_cell_m"]).astype(int)})
    zid = key.merge(zones[["row", "col", "zone_id"]], how="left", on=["row", "col"])["zone_id"]
    drive = zid.map(check.set_index("zone_id")["modeled_drive_min"]).to_numpy(float)
    return c[target_col].to_numpy(float) - factor * drive


def share_within(minutes, w, thr):
    best = minutes.min(axis=0)
    return w[best <= thr].sum() / w.sum()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--straight-line", action="store_true",
                    help="skip OSM; crow-flies x 1.4 at 30 km/h (sanity checks only)")
    ap.add_argument("--reuse", action="store_true",
                    help="load the saved drive-time matrix instead of recomputing it")
    args = ap.parse_args()
    cfg = load_config(args.city)
    suffix = "_sample" if args.sample else ""
    zones = pd.read_csv(PROCESSED / f"{args.city}_zones{suffix}.csv")
    sites = pd.read_csv(PROCESSED / f"{args.city}_candidates{suffix}.csv")

    out = INTERIM / f"{args.city}_drive_minutes{suffix}.npy"
    if args.reuse:
        minutes = np.load(out)
        print("reusing", out, minutes.shape)
    elif args.straight_line:
        minutes = straight_line_minutes(sites, zones)
        print("WARNING: straight-line fallback, not real drive times")
    else:
        import osmnx as ox

        gpath = INTERIM / f"{args.city}_drive.graphml"
        if gpath.exists():
            G = ox.load_graphml(gpath)
        else:
            print("downloading drive network for", cfg["place_name"])
            G = load_drive_graph(cfg["place_name"], speed_factor=cfg.get("speed_factor", 1.0))
            ox.save_graphml(G, gpath)
        print(f"graph: {len(G):,} nodes, {G.number_of_edges():,} edges")
        minutes, info = drive_time_matrix(G, sites, zones, cutoff_min=cfg.get("drive_cutoff_min", 60))
        snap = pd.concat([info["sites"].assign(kind="site").rename(columns={"site_id": "id"}),
                          info["zones"].assign(kind="zone").rename(columns={"zone_id": "id"})])
        snap.to_csv(PROCESSED / f"{args.city}_snap{suffix}.csv", index=False)
        far = info["zones"][info["zones"]["snap_m"] > cfg.get("max_snap_m", 300)]
        if len(far):
            print(f"{len(far)} zones snap more than {cfg.get('max_snap_m', 300)} m to a road "
                  f"(ids {far['zone_id'].tolist()[:10]}...) - check them on a map")

    if not args.reuse:
        np.save(out, minutes)
        print("saved", out, minutes.shape)

    thr = cfg["coverage_minutes"]
    w = zones["train_calls"].to_numpy(float)
    st = sites["is_current_station"].to_numpy()
    print(f"unreachable zones: {int(np.isinf(minutes.min(axis=0)).sum())}")
    print(f"DRIVE time only: calls within {thr} min of ANY candidate {share_within(minutes, w, thr):.1%}, "
          f"of ANY current station {share_within(minutes[st], w, thr):.1%}")

    check = check_against_real(zones, sites, minutes)
    if check is None or not len(check):
        print("no real response times in the zones file; skipping calibration")
        raise SystemExit
    tables = RESULTS / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    diff = check["real_first_unit_med_min"] - check["modeled_drive_min"]
    corr = check[["modeled_drive_min", "real_first_unit_med_min"]].corr().iloc[0, 1]
    print(f"real minus modeled (median over zones): {diff.median():.1f} min, correlation {corr:.2f}")

    # --- drive time -> response time, fitted on train years only -------------------------
    target = cfg.get("calibration_target", "first_unit")       # first_unit | first_amb
    train_col = "real_first_unit_med_min" if target == "first_unit" else "train_p3_first_amb_med"
    test_col = f"test_p3_{target}_med"
    min_calls = cfg.get("calibration_min_calls", 20)
    fit_rows = calibration_table(check, train_col, "train_p3_calls", min_calls)
    model = fit_response_model(fit_rows["modeled_drive_min"], fit_rows[train_col],
                               weights=fit_rows["train_p3_calls"])
    tr = score_fit(model, fit_rows["modeled_drive_min"], fit_rows[train_col], fit_rows["train_p3_calls"])
    te_rows = calibration_table(check, test_col, "test_p3_calls", min_calls)
    te = score_fit(model, te_rows["modeled_drive_min"], te_rows[test_col], te_rows["test_p3_calls"]) \
        if len(te_rows) > 2 else {"mae": np.nan, "bias": np.nan, "corr": np.nan, "n": 0}
    print(f"response = {model['delay']:.2f} min + {model['factor']:.2f} x drive  "
          f"(fit on {model['n']} train zones, target={target})")
    print(f"  train zones: MAE {tr['mae']:.2f} min, bias {tr['bias']:+.2f}, corr {tr['corr']:.2f}")
    print(f"  test zones (2025): MAE {te['mae']:.2f} min, bias {te['bias']:+.2f}, corr {te['corr']:.2f}")

    resp = apply_response_model(minutes, model["delay"], model["factor"])
    rpath = INTERIM / f"{args.city}_response_minutes{suffix}.npy"
    np.save(rpath, resp)
    print("saved", rpath)
    cov_any, cov_st = share_within(resp, w, thr), share_within(resp[st], w, thr)
    print(f"MEDIAN-delay response time: calls within {thr} min of ANY candidate {cov_any:.1%}, "
          f"of ANY current station {cov_st:.1%}")

    # --- expected coverage: delay scenarios from call-level residuals (train years only) -----
    k = cfg.get("delay_scenarios", 20)
    sfx_calls = "_sample" if args.sample else ""
    calls = pd.read_parquet(INTERIM / f"{args.city}_calls_clean{sfx_calls}.parquet")
    target_call_col = "first_unit_min" if target == "first_unit" else "first_amb_min"
    resid = call_residuals(calls, zones, check, cfg, model["factor"], "train", target_call_col)
    delays = delay_scenarios(resid, k=k)
    np.savez(INTERIM / f"{args.city}_delay_model{suffix}.npz", delays=delays, factor=model["factor"])
    print(f"delay scenarios: {k} from {np.isfinite(resid).sum():,} train calls; "
          f"median {np.median(delays):.2f} min, 10-90% {np.quantile(delays, 0.1):.2f}-"
          f"{np.quantile(delays, 0.9):.2f} min")
    a_s, zi, frac = scenario_rows(minutes, delays, model["factor"], thr)
    st_idx = np.flatnonzero(st)
    exp_cov = {}
    for split in ("train", "test"):
        wp3 = zones[f"{split}_p3"].to_numpy(float)[zi] * frac
        exp_cov[split] = covered_demand(st_idx, a_s, wp3)
        c = calls[calls["split"].eq(split) & pd.to_numeric(calls["priority"], errors="coerce").eq(3)]
        real = (c[target_call_col].dropna() <= thr).mean()
        exp_cov[f"real_{split}"] = real
        print(f"  {split}: expected P3 coverage of the current stations {exp_cov[split]:.1%}, "
              f"real share of P3 calls within {thr} min {real:.1%}")
    exp_any = covered_demand(range(len(sites)), a_s, zones["train_calls"].to_numpy(float)[zi] * frac)
    print(f"EXPECTED coverage with every candidate open: {exp_any:.1%}")

    check["calibrated_response_min"] = apply_response_model(check["modeled_drive_min"],
                                                            model["delay"], model["factor"])
    path = tables / f"{args.city}_drive_time_check{suffix}.csv"
    check.to_csv(path, index=False)
    print("saved", path)
    calib = pd.DataFrame([{"target": target, "delay_min": model["delay"], "factor": model["factor"],
                           "train_zones": tr["n"], "train_mae": tr["mae"], "train_bias": tr["bias"],
                           "train_corr": tr["corr"], "test_zones": te["n"], "test_mae": te["mae"],
                           "test_bias": te["bias"], "test_corr": te["corr"], "threshold_min": thr,
                           "drive_cov_any_candidate": share_within(minutes, w, thr),
                           "drive_cov_current_stations": share_within(minutes[st], w, thr),
                           "response_cov_any_candidate": cov_any,
                           "response_cov_current_stations": cov_st,
                           "delay_scenarios": k, "delay_median": float(np.median(delays)),
                           "expected_cov_any_candidate": exp_any,
                           "expected_p3_cov_current_stations_train": exp_cov["train"],
                           "real_p3_share_within_train": exp_cov["real_train"],
                           "expected_p3_cov_current_stations_test": exp_cov["test"],
                           "real_p3_share_within_test": exp_cov["real_test"]}])
    path = tables / f"{args.city}_response_calibration{suffix}.csv"
    calib.to_csv(path, index=False)
    print("saved", path)
