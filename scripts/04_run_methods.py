"""Step 4: run every placement method and write comparison tables.

    python scripts/04_run_methods.py --city sf --quick --p 20        # a few minutes
    python scripts/04_run_methods.py --city sf --seeds 5             # full run, all p in the config
    python scripts/04_run_methods.py --city sf --seeds 5 --threshold 10   # sensitivity: 10-minute standard
    python scripts/04_run_methods.py --city sf --extras-only     # keep sf_methods.csv, redo the rest

Placements are fit on train (2023-2024) calls and scored on test (2025) calls.

Coverage is EXPECTED coverage of response time (call received -> on scene): step 3 fits
response = delay + factor x drive on train years and keeps 20 equally likely delays from the
real 2023-2024 calls; a call counts by the share of delay scenarios in which the nearest
open site reaches it within the threshold. `coverage_model: median` in the config uses one
median delay instead, and `--drive-only` uses raw free-flow drive time (old behaviour).
Runs with a non-default threshold or --drive-only get a suffix on every output file
(e.g. sf_methods_t10.csv), so they never overwrite the main tables.

Writes (results/tables/):
    sf_methods.csv            one row per (p, objective, method, seed): train/test coverage,
                              worst neighborhood, mean/p90 drive time, runtime, evaluations
    sf_reference.csv          current stations: all of them, and the best p of them
    sf_price_of_fairness.csv  exact ILP coverage when every neighborhood must reach a minimum
    sf_day_night.csv          one fixed placement vs. separate day and night placements
    sf_traces.csv             best score vs. evaluations, for convergence plots
    sf_placements.json        chosen site ids for every run (for maps and the simulation)
"""
import argparse
import json

import numpy as np
import pandas as pd

from emc.config import INTERIM, PROCESSED, RESULTS, load_config
from emc.methods.greedy import greedy
from emc.methods.hill_climbing import hill_climbing
from emc.methods.ilp import solve_ilp
from emc.methods.runner import METHODS, SETTINGS, STOCHASTIC, run_method
from emc.model.calibration import scenario_rows
from emc.model.coverage import Objective, coverage_matrix, covered_demand, group_coverage, response_stats

WEIGHT_COLS = ["train_calls", "test_calls", "train_day", "train_night", "test_day", "test_night"]


def demand_rows(zones, zone_idx, frac):
    """One row per (zone, scenario group): zone columns copied, call counts scaled by frac."""
    rows = zones.iloc[zone_idx].reset_index(drop=True)
    for c in WEIGHT_COLS:
        rows[c] = rows[c].to_numpy(float) * frac
    return rows


def evaluate(sel, a, demand, minutes, zones, min_level):
    """Train/test coverage, neighborhood fairness and response-time stats for one placement.

    Coverage uses the demand rows (expected coverage over delay scenarios); mean and p90
    minutes use the median-delay response matrix per zone.
    """
    if len(sel) == 0:   # e.g. a solver that found no placement
        return {k: np.nan for k in ("train_cov", "test_cov", "worst_nbhd_test", "worst_nbhd",
                                    "nbhd_below_min", "test_mean_min", "test_p90_min")}
    w_tr, w_te = demand["train_calls"].to_numpy(float), demand["test_calls"].to_numpy(float)
    gc = group_coverage(sel, a, w_te, demand["neighborhood"].to_numpy(object))
    stats = response_stats(sel, minutes, zones["test_calls"].to_numpy(float))
    return {"train_cov": covered_demand(sel, a, w_tr), "test_cov": covered_demand(sel, a, w_te),
            "worst_nbhd_test": min(gc.values()), "worst_nbhd": min(gc, key=gc.get),
            "nbhd_below_min": sum(v < min_level for v in gc.values()),
            "test_mean_min": stats["mean_min"], "test_p90_min": stats["p90_min"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--p", type=int, nargs="*", help="numbers of ambulances (default: config p_values)")
    ap.add_argument("--methods", nargs="*", default=METHODS)
    ap.add_argument("--objectives", nargs="*", default=["coverage", "fair"])
    ap.add_argument("--seeds", type=int, default=3, help="runs per stochastic method")
    ap.add_argument("--quick", action="store_true", help="small budgets for a fast check")
    ap.add_argument("--skip-extras", action="store_true", help="only the method comparison table")
    ap.add_argument("--extras-only", action="store_true",
                    help="keep the saved method comparison (sf_methods.csv, sf_traces.csv); only re-solve the "
                         "exact ILP placements and redo the reference, price of fairness and day/night tables")
    ap.add_argument("--threshold", type=float, help="coverage threshold in minutes (default: config)")
    ap.add_argument("--drive-only", action="store_true",
                    help="score raw free-flow drive time (old behaviour)")
    args = ap.parse_args()
    cfg = load_config(args.city)
    thr = args.threshold if args.threshold is not None else cfg["coverage_minutes"]
    base = "_sample" if args.sample else ""
    sfx = base
    if args.drive_only:
        sfx += "_drive"
    if thr != cfg["coverage_minutes"]:
        sfx += f"_t{thr:g}"
    budget = "quick" if args.quick else "full"
    p_values = args.p or cfg["p_values"]
    lam, min_level = cfg.get("fairness_lambda", 1.0), cfg.get("fairness_min_level", 0.8)

    zones = pd.read_csv(PROCESSED / f"{args.city}_zones{base}.csv")
    sites = pd.read_csv(PROCESSED / f"{args.city}_candidates{base}.csv")
    resp_path = INTERIM / f"{args.city}_response_minutes{base}.npy"
    delay_path = INTERIM / f"{args.city}_delay_model{base}.npz"
    mode = "drive" if args.drive_only else cfg.get("coverage_model", "expected")
    drive = np.load(INTERIM / f"{args.city}_drive_minutes{base}.npy")
    if mode != "drive" and not (resp_path.exists() and delay_path.exists()):
        raise SystemExit(f"{delay_path.name} / {resp_path.name} not found: rerun "
                         f"scripts/03_build_travel_times.py (or pass --drive-only)")
    if mode == "expected":
        dm = np.load(delay_path)
        a, zi, frac = scenario_rows(drive, dm["delays"], float(dm["factor"]), thr)
        minutes = np.load(resp_path)
        kind = f"expected coverage over {len(dm['delays'])} real delay scenarios"
    else:
        minutes = drive if mode == "drive" else np.load(resp_path)
        kind = "drive time" if mode == "drive" else "median-delay response time"
        a, zi, frac = coverage_matrix(minutes, thr), np.arange(len(zones)), np.ones(len(zones))
    demand = demand_rows(zones, zi, frac)
    w = demand["train_calls"].to_numpy(float)
    groups = demand["neighborhood"].to_numpy(object)
    stations = np.flatnonzero(sites["is_current_station"].to_numpy())
    print(f"{len(zones)} zones, {len(sites)} candidate sites, budget={budget}, p={p_values}")
    print(f"scoring {kind} within {thr:g} min; best possible train coverage with every candidate "
          f"open: {covered_demand(range(len(sites)), a, w):.3f}")

    rows, traces, placements = [], [], {}
    out = RESULTS / "tables"
    out.mkdir(parents=True, exist_ok=True)
    if args.extras_only:
        mpath = out / f"{args.city}_methods{sfx}.csv"
        if not mpath.exists():
            raise SystemExit(f"{mpath.name} not found: run without --extras-only first")
        print(f"--extras-only: keeping {mpath.name}; re-solving the exact placements step 5 needs")
        for p in p_values:
            sel, _ = solve_ilp(a, w, p, time_limit=SETTINGS[budget]["ilp_time_limit"])
            placements[f"coverage/p{p}/ilp/seed0"] = sites.loc[sel, "site_id"].tolist()
            ev = evaluate(sel, a, demand, minutes, zones, min_level)
            print(f"p={p:2d} coverage ilp train={ev['train_cov']:.3f} test={ev['test_cov']:.3f}")
    for p in ([] if args.extras_only else p_values):
        for objective in args.objectives:
            for method in args.methods:
                if method == "ilp" and objective == "fair":
                    continue   # the exact fairness version is the price-of-fairness table
                for seed in range(args.seeds if method in STOCHASTIC else 1):
                    obj = Objective(a, w, groups, lam=lam, min_level=min_level) if objective == "fair" \
                        else Objective(a, w)
                    trace = []
                    r = run_method(method, obj, p, seed=seed, settings=budget, trace=trace)
                    row = {"p": p, "objective": objective, "method": method, "seed": seed,
                           "times": kind, "threshold_min": thr,
                           "obj_score": r["score"], "runtime_s": r["runtime_s"], "evals": r["evals"],
                           **evaluate(r["selected"], a, demand, minutes, zones, min_level)}
                    rows.append(row)
                    traces += [{"p": p, "objective": objective, "method": method, "seed": seed,
                                "evals": e, "best": b} for e, b in trace]
                    placements[f"{objective}/p{p}/{method}/seed{seed}"] = \
                        sites.loc[r["selected"], "site_id"].tolist()
                    print(f"p={p:2d} {objective:8s} {method:13s} seed={seed} "
                          f"train={row['train_cov']:.3f} test={row['test_cov']:.3f} "
                          f"worst={row['worst_nbhd_test']:.2f} {r['runtime_s']:6.1f}s")

    if not args.extras_only:
        df = pd.DataFrame(rows)
        df.to_csv(out / f"{args.city}_methods{sfx}.csv", index=False)
        pd.DataFrame(traces).to_csv(out / f"{args.city}_traces{sfx}.csv", index=False)
        summary = df.groupby(["p", "objective", "method"])[
            ["train_cov", "test_cov", "worst_nbhd_test", "test_p90_min", "runtime_s", "evals"]].mean()
        print(summary.round(3).to_string())

    if not args.skip_extras:
        # current stations as a real-world reference
        ref = [{"placement": f"all {len(stations)} current stations", "p": len(stations),
                **evaluate(list(stations), a, demand, minutes, zones, min_level)}]
        for p in p_values:
            if p > len(stations):
                print(f"best p current stations: skipping p={p} (only {len(stations)} stations)")
                continue
            sel, _ = solve_ilp(a, w, p, time_limit=SETTINGS[budget]["ilp_time_limit"], allowed=stations)
            ref.append({"placement": "best p current stations (ILP)", "p": p,
                        **evaluate(sel, a, demand, minutes, zones, min_level)})
            placements[f"reference/p{p}/stations_ilp"] = sites.loc[sel, "site_id"].tolist()
        pd.DataFrame(ref).to_csv(out / f"{args.city}_reference{sfx}.csv", index=False)
        print(pd.DataFrame(ref)[["placement", "p", "test_cov", "worst_nbhd_test"]].round(3).to_string())

        # price of fairness: exact ILP with a hard minimum per neighborhood
        pof = []
        # floors near the feasibility edge are hard for the exact solver; cap each solve and
        # keep the best placement found (the table records the status and MIP gap)
        pof_limit = min(SETTINGS[budget]["ilp_time_limit"], cfg.get("price_of_fairness_time_limit", 120))
        for p in p_values:
            for level in cfg.get("price_of_fairness_levels", [0.0, 0.8]):
                info = {}
                sel, cov = solve_ilp(a, w, p, time_limit=pof_limit,
                                     groups=groups, min_level=level or None, status_out=info)
                row = {"p": p, "min_level": level, "feasible": bool(sel), "status": info.get("status"),
                       "mip_gap": info.get("gap")}
                if sel:
                    row.update(evaluate(sel, a, demand, minutes, zones, min_level))
                    placements[f"price_of_fairness/p{p}/min{level}"] = sites.loc[sel, "site_id"].tolist()
                pof.append(row)
                print(f"price of fairness p={p} min_level={level}: "
                      + (f"train coverage {row['train_cov']:.3f}" if sel else
                         "time limit, no solution" if "time limit" in str(row["status"]).lower()
                         else "infeasible"))
        pd.DataFrame(pof).to_csv(out / f"{args.city}_price_of_fairness{sfx}.csv", index=False)

        # day vs night: is one fixed placement worse than switching by time of day?
        dn = []
        cols = {k: demand[k].to_numpy(float) for k in ("train_day", "train_night", "test_day", "test_night")}
        for p in p_values:
            fixed, _ = greedy(a, w, p)
            fixed, _ = hill_climbing(a, w, p, restarts=SETTINGS[budget]["hc_restarts"], init=fixed)
            for period in ("day", "night"):
                wt = cols[f"train_{period}"]
                own, _ = greedy(a, wt, p)
                own, _ = hill_climbing(a, wt, p, restarts=SETTINGS[budget]["hc_restarts"], init=own)
                dn.append({"p": p, "period": period,
                           "fixed_test_cov": covered_demand(fixed, a, cols[f"test_{period}"]),
                           "period_test_cov": covered_demand(own, a, cols[f"test_{period}"]),
                           "sites_moved": len(set(own) - set(fixed))})
                placements[f"day_night/p{p}/{period}"] = sites.loc[own, "site_id"].tolist()
        dn = pd.DataFrame(dn)
        dn.to_csv(out / f"{args.city}_day_night{sfx}.csv", index=False)
        print(dn.round(3).to_string())

    with open(out / f"{args.city}_placements{sfx}.json", "w") as f:
        json.dump(placements, f, indent=1)
    print("saved tables in", out)
