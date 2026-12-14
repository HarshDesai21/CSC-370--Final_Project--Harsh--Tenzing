"""Step 5: replay every 2025 call with busy ambulances (nearest free ambulance dispatch).

    python scripts/05_simulate.py --city sf                  # every p found in step 4's placements
    python scripts/05_simulate.py --city sf --p 25 44 --reps 5

Step 4 scores placements as if the nearest ambulance were always home. This step replays
the real 2025 calls in time order: each call takes the closest FREE ambulance, which then
stays busy for as long as the real ambulance on that call did (on scene -> available).
Delays (call taking, dispatch, turnout) are drawn from the same 20 real delay scenarios
step 4 uses, so the only new thing is ambulances being busy.

Placements compared (one ambulance per site):
    current        every current station
    optimized_pP   best plain-coverage placement for p = P (from step 4)
    fair_pP        exact ILP with the strictest neighborhood floor that solved (price of
                   fairness table), or the best fairness-objective search result
    stations_pP    best P of the current stations (ILP)

Reads:  data/processed/sf_zones.csv, sf_candidates.csv, data/interim/sf_drive_minutes.npy,
        sf_delay_model.npz, sf_calls_clean.parquet, results/tables/sf_placements.json, sf_methods.csv
Writes: results/tables/sf_simulation.csv               one row per placement (mean over reps)
        results/tables/sf_simulation_neighborhoods.csv  coverage per placement x neighborhood
        data/interim/sf_sim_calls.parquet               every simulated call of rep 0 (for the demo)
"""
import argparse
import json
import re

import numpy as np
import pandas as pd

from emc.config import INTERIM, PROCESSED, RESULTS, load_config
from emc.model.calibration import scenario_rows
from emc.model.coverage import covered_demand, group_coverage
from emc.simulation.placements import pick_placements
from emc.simulation.replay import assign_zones, replay, service_times, summarize_replay


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--p", type=int, nargs="*", help="placement sizes to simulate (default: all in step 4)")
    ap.add_argument("--reps", type=int, default=None, help="replays per placement (random delays)")
    ap.add_argument("--units-per-site", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    cfg = load_config(args.city)
    sfx = "_sample" if args.sample else ""
    thr = cfg["coverage_minutes"]
    reps = args.reps or cfg.get("sim_reps", 3)
    min_level = cfg.get("fairness_min_level", 0.5)

    zones = pd.read_csv(PROCESSED / f"{args.city}_zones{sfx}.csv")
    sites = pd.read_csv(PROCESSED / f"{args.city}_candidates{sfx}.csv")
    drive = np.load(INTERIM / f"{args.city}_drive_minutes{sfx}.npy")
    dm = np.load(INTERIM / f"{args.city}_delay_model{sfx}.npz")
    delays, factor = dm["delays"], float(dm["factor"])
    tables = RESULTS / "tables"
    with open(tables / f"{args.city}_placements{sfx}.json") as f:
        placements = json.load(f)
    mpath = tables / f"{args.city}_methods{sfx}.csv"
    methods = pd.read_csv(mpath) if mpath.exists() else None
    if drive.shape != (len(sites), len(zones)):
        raise SystemExit(f"drive matrix {drive.shape} does not match {len(sites)} sites x {len(zones)} zones: "
                         "rerun steps 3 and 4 after step 2")
    top = max(max(v) for v in placements.values() if v)
    if top >= len(sites):
        raise SystemExit("placements name sites that are not in the candidates file: rerun step 4")

    p_found = sorted({int(m.group(1)) for k in placements if (m := re.match(r"coverage/p(\d+)/", k))})
    p_values = args.p or p_found
    chosen = pick_placements(placements, methods, p_values, min_level, sites)
    missing = [p for p in p_values if f"optimized_p{p}" not in chosen]
    if missing:
        print(f"no step 4 placements for p={missing}: run 04_run_methods.py --p {' '.join(map(str, missing))}")

    calls = pd.read_parquet(INTERIM / f"{args.city}_calls_clean{sfx}.parquet")
    calls = calls[calls["split"].eq("test")].sort_values("received_time").reset_index(drop=True)
    bbox = cfg["bbox"]
    zone = assign_zones(calls, zones, bbox["lat_min"], bbox["lon_min"], cfg["grid_cell_m"])
    calls, zone = calls[zone >= 0].reset_index(drop=True), zone[zone >= 0]
    t0 = calls["received_time"].min()
    t = (calls["received_time"] - t0).dt.total_seconds().to_numpy() / 60
    period = float(t[-1] - t[0]) or 1.0
    rng = np.random.default_rng(args.seed)
    service, how = service_times(calls, rng, cfg.get("sim_default_service_min", 60))
    p3 = pd.to_numeric(calls["priority"], errors="coerce").eq(3).to_numpy()
    nbhd = calls["neighborhood"].to_numpy(object)
    print(f"{len(calls):,} test calls over {period / 1440:.0f} days; service time: {how} "
          f"(median {np.median(service):.0f} min); response = delay + {factor:.2f} x drive")
    print(f"{len(chosen)} placements, {reps} replays each\n")

    # static expected coverage of each placement on the same calls, for the side-by-side
    a, zi, frac = scenario_rows(drive, delays, factor, thr)
    w_test = zones["test_calls"].to_numpy(float)[zi] * frac
    groups = zones["neighborhood"].to_numpy(object)[zi]

    id_to_row = pd.Series(np.arange(len(sites)), index=sites["site_id"])
    rows, nb_rows, keep = [], [], []
    for label, (desc, ids) in chosen.items():
        sel = id_to_row.loc[ids].to_numpy()
        static = covered_demand(sel, a, w_test)
        static_nb = group_coverage(sel, a, w_test, groups)
        outs, nb_cov = [], []
        for rep in range(reps):
            r_rng = np.random.default_rng([args.seed, rep])
            res = replay(t, zone, sel, drive, delay=r_rng.choice(delays, len(t)), factor=factor,
                         service_min=service, units_per_site=args.units_per_site)
            s = summarize_replay(res, thr, period)
            s["sim_cov_p3"] = float((res["response_min"][p3] <= thr).mean()) if p3.any() else np.nan
            within = pd.Series(res["response_min"] <= thr).groupby(nbhd).mean()
            nb_cov.append(within)
            outs.append(s)
            if rep == 0:
                keep.append(pd.DataFrame({"placement": label, "call_id": calls["call_id"],
                                          "t_min": t, "zone": zone, "site_id": sites["site_id"].to_numpy()[res["site"]],
                                          "response_min": res["response_min"].round(2),
                                          "wait_min": res["wait_min"].round(2),
                                          "service_min": np.round(service, 1),
                                          "nearest_busy": res["nearest_busy"]}))
        s = pd.DataFrame(outs).mean().to_dict()
        nb = pd.concat(nb_cov, axis=1).mean(axis=1)
        row = {"placement": label, "description": desc, "p": len(sel) * args.units_per_site,
               "static_expected_cov": static, **s,
               "busy_loss": static - s["sim_cov"],
               "worst_nbhd_sim": float(nb.min()), "worst_nbhd": nb.idxmin(),
               "worst_nbhd_static": min(static_nb.values())}
        rows.append(row)
        for g, v in nb.items():
            nb_rows.append({"placement": label, "neighborhood": g, "sim_cov": v,
                            "static_expected_cov": static_nb.get(g, np.nan),
                            "calls": int((nbhd == g).sum())})
        print(f"{label:14s} p={row['p']:3d}  static {static:6.1%}  simulated {s['sim_cov']:6.1%}  "
              f"p90 {s['p90_min']:5.1f} min  nearest busy {s['share_nearest_busy']:5.1%}  "
              f"waited {s['share_waited']:5.1%}  util {s['utilization']:4.0%}  "
              f"worst {row['worst_nbhd']} {row['worst_nbhd_sim']:.0%}")

    df = pd.DataFrame(rows)
    df.to_csv(tables / f"{args.city}_simulation{sfx}.csv", index=False)
    pd.DataFrame(nb_rows).to_csv(tables / f"{args.city}_simulation_neighborhoods{sfx}.csv", index=False)
    pd.concat(keep).to_parquet(INTERIM / f"{args.city}_sim_calls{sfx}.parquet", index=False)
    print("\nsaved", tables / f"{args.city}_simulation{sfx}.csv")
    print("saved", tables / f"{args.city}_simulation_neighborhoods{sfx}.csv")
    print("saved", INTERIM / f"{args.city}_sim_calls{sfx}.parquet")
