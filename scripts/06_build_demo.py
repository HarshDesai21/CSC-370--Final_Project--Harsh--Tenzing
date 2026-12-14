"""Step 6: pack the results into one data file for the 3D map demo in demo/.

    python scripts/06_build_demo.py --city sf                 # main p = number of current stations
    python scripts/06_build_demo.py --city sf --p 44 --small 25 --day 2025-07-04

Then open the demo:
    python -m http.server -d demo 8000     # and go to http://localhost:8000
(or just double-click demo/index.html; it also works from the file system)

Writes demo/data/sf_demo.js (window.EMC_DATA = {...}). It holds:
    zones          500 m cells: position, 2025 calls, neighborhood
    sites          candidate sites (current stations first)
    scenarios      current stations, optimized p, fair p, and a smaller optimized fleet:
                   sites, expected coverage per zone, simulated coverage per neighborhood, KPIs
    day            every call of one 2025 day, per scenario: which ambulance went, how long it took
    curve          expected coverage vs number of ambulances (exact ILP) + current stations
    fairness       price of fairness for the main p
    methods        method comparison for the main p
    neighborhoods  simplified outlines (downloaded once from DataSF, cached in data/external)
"""
import argparse
import json
import re

import numpy as np
import pandas as pd
import requests

from emc.config import EXTERNAL, INTERIM, PROCESSED, RESULTS, ROOT, load_config
from emc.model.calibration import scenario_rows
from emc.simulation.placements import pick_placements

NBHD_DATASET = "j2bu-swwd"   # Analysis Neighborhoods (41), same names as the calls' neighborhood field


def zone_expected_coverage(sel, a, zi, frac, n_zones):
    """Expected coverage of each zone: share of delay scenarios in which a selected site is in time."""
    hit = a[:, sel].any(axis=1) * frac
    return np.bincount(zi, weights=hit, minlength=n_zones)


def neighborhoods_geojson(cfg, tolerance=0.00015):
    """Simplified neighborhood outlines as [{name, rings: [[[lon, lat], ...], ...]}]."""
    path = EXTERNAL / f"{cfg['city']}_neighborhoods.geojson"
    if not path.exists():
        url = f"https://{cfg['socrata_domain']}/resource/{NBHD_DATASET}.geojson"
        try:
            r = requests.get(url, params={"$limit": 1000}, timeout=60)
            r.raise_for_status()
            path.write_text(r.text)
            print("saved", path)
        except Exception as e:   # the demo still works without outlines
            print(f"could not download neighborhood outlines ({e}); skipping them")
            return []
    gj = json.loads(path.read_text())
    try:
        from shapely.geometry import mapping, shape
    except ImportError:
        shape = None
    out = []
    for f in gj["features"]:
        g = f["geometry"]
        if shape is not None:
            g = mapping(shape(g).simplify(tolerance, preserve_topology=True))
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        rings = [[[round(x, 5), round(y, 5)] for x, y in ring] for poly in polys for ring in poly[:1]]
        out.append({"name": f["properties"].get("nhood"), "rings": rings})
    return out


def r3(x):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else round(float(x), 4)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--p", type=int, help="main fleet size (default: number of current stations if simulated)")
    ap.add_argument("--small", type=int, help="smaller optimized fleet to show (default: smallest p that "
                                              "beats the current stations on paper, else the largest "
                                              "smaller p)")
    ap.add_argument("--day", help="2025 day to animate, YYYY-MM-DD (default: the busiest day)")
    args = ap.parse_args()
    cfg = load_config(args.city)
    sfx = "_sample" if args.sample else ""
    thr = cfg["coverage_minutes"]
    tables = RESULTS / "tables"

    zones = pd.read_csv(PROCESSED / f"{args.city}_zones{sfx}.csv")
    sites = pd.read_csv(PROCESSED / f"{args.city}_candidates{sfx}.csv")
    drive = np.load(INTERIM / f"{args.city}_drive_minutes{sfx}.npy")
    dm = np.load(INTERIM / f"{args.city}_delay_model{sfx}.npz")
    factor = float(dm["factor"])
    with open(tables / f"{args.city}_placements{sfx}.json") as f:
        placements = json.load(f)
    sim = pd.read_csv(tables / f"{args.city}_simulation{sfx}.csv").set_index("placement")
    sim_nb = pd.read_csv(tables / f"{args.city}_simulation_neighborhoods{sfx}.csv")
    sim_calls = pd.read_parquet(INTERIM / f"{args.city}_sim_calls{sfx}.parquet")
    methods = pd.read_csv(tables / f"{args.city}_methods{sfx}.csv")
    ref_path = tables / f"{args.city}_reference{sfx}.csv"
    pof_path = tables / f"{args.city}_price_of_fairness{sfx}.csv"
    cal_path = tables / f"{args.city}_response_calibration{sfx}.csv"

    n_st = int(sites["is_current_station"].sum())
    sim_p = sorted({int(m.group(1)) for k in sim.index if (m := re.match(r"optimized_p(\d+)$", k))})
    if not sim_p:
        raise SystemExit("no optimized placements in the simulation table: run step 5 first")
    p_main = args.p or (n_st if n_st in sim_p else max(sim_p))
    cur_static = sim.loc["current", "static_expected_cov"]
    if args.small:
        p_small = args.small
    else:
        beat = [p for p in sim_p if p < p_main and sim.loc[f"optimized_p{p}", "static_expected_cov"] >= cur_static]
        smaller = [p for p in sim_p if p < p_main]
        p_small = min(beat) if beat else (max(smaller) if smaller else None)
    keys = [("current", f"Today's {n_st} stations", "Every ambulance at a current fire station."),
            (f"optimized_p{p_main}", f"Optimized {p_main}",
             f"Same fleet size, sites picked by the exact solver to reach the most calls in {thr:g} min."),
            (f"fair_p{p_main}", f"Fair {p_main}",
             f"Optimized, but every neighborhood must expect at least "
             f"{cfg.get('fairness_min_level', 0.5):.0%} of its calls reached in time."),
            ]
    if p_small:
        keys.append((f"optimized_p{p_small}", f"Optimized {p_small}",
                     f"Only {p_small} ambulances, placed well."))
    keys = [k for k in keys if k[0] in sim.index]

    a, zi, frac = scenario_rows(drive, dm["delays"], factor, thr)
    id_to_row = pd.Series(np.arange(len(sites)), index=sites["site_id"])
    chosen = pick_placements(placements, methods, sim_p, cfg.get("fairness_min_level", 0.5), sites)

    # the day to animate
    calls = pd.read_parquet(INTERIM / f"{args.city}_calls_clean{sfx}.parquet",
                            columns=["call_id", "received_time", "lat", "lon", "priority", "split"])
    calls = calls[calls["split"].eq("test")]
    day_of = calls["received_time"].dt.normalize()
    day = pd.Timestamp(args.day) if args.day else day_of.value_counts().idxmax()
    day_calls = calls[day_of == day].set_index("call_id")
    print(f"animating {day.date()} ({len(day_calls)} calls)")

    scenarios, day_out = [], {}
    for key, title, blurb in keys:
        ids = chosen[key][1]
        sel = id_to_row.loc[ids].to_numpy()
        zc = zone_expected_coverage(sel, a, zi, frac, len(zones))
        s = sim.loc[key]
        nb = sim_nb[sim_nb["placement"] == key]
        scenarios.append({
            "key": key, "title": title, "blurb": blurb, "sites": [int(i) for i in sel],
            "zone_cov": [round(float(v), 3) for v in zc],
            "nbhd": {r.neighborhood: [r3(r.sim_cov), r3(r.static_expected_cov), int(r.calls)]
                     for r in nb.itertuples()},
            "kpi": {"p": int(s["p"]), "static": r3(s["static_expected_cov"]), "sim": r3(s["sim_cov"]),
                    "sim_p3": r3(s.get("sim_cov_p3")), "median": r3(s["median_min"]), "p90": r3(s["p90_min"]),
                    "worst": r3(s["worst_nbhd_sim"]), "worst_name": s["worst_nbhd"],
                    "nearest_busy": r3(s["share_nearest_busy"]), "waited": r3(s["share_waited"]),
                    "util": r3(s["utilization"])},
        })
        sc = sim_calls[(sim_calls["placement"] == key) & sim_calls["call_id"].isin(day_calls.index)]
        sc = sc.join(day_calls[["received_time", "lat", "lon", "priority"]], on="call_id")
        t_day = (sc["received_time"] - day).dt.total_seconds().to_numpy() / 60
        srow = id_to_row.loc[sc["site_id"]].to_numpy()
        travel = factor * drive[srow, sc["zone"].to_numpy()]
        day_out[key] = [[round(float(t), 2), round(float(la), 5), round(float(lo), 5), int(sr),
                         round(float(r), 2), round(float(tv), 2), int(pr == "3"), round(float(wt), 2),
                         round(float(sv), 1)]
                        for t, la, lo, sr, r, tv, pr, wt, sv in zip(
                            t_day, sc["lat"], sc["lon"], srow, sc["response_min"], travel, sc["priority"],
                            sc["wait_min"], sc["service_min"])]

    # coverage vs number of ambulances (exact ILP, plain coverage), with simulated points
    ilp = methods[(methods["objective"] == "coverage") & (methods["method"] == "ilp")]
    curve = [{"p": int(p), "static": r3(g["test_cov"].max()),
              "sim": r3(sim.loc[f"optimized_p{p}", "sim_cov"]) if f"optimized_p{p}" in sim.index else None}
             for p, g in ilp.groupby("p")]
    ref = pd.read_csv(ref_path) if ref_path.exists() else None
    pof = pd.read_csv(pof_path) if pof_path.exists() else None
    fairness = [] if pof is None else [
        {"min_level": r3(r.min_level), "cov": r3(getattr(r, "test_cov", np.nan)),
         "worst": r3(getattr(r, "worst_nbhd_test", np.nan))}
        for r in pof[pof["p"] == p_main].itertuples() if r.feasible]
    mt = methods[(methods["p"] == p_main) & (methods["objective"] == "coverage")]
    mt = mt.groupby("method").agg(test_cov=("test_cov", "mean"), runtime_s=("runtime_s", "mean"),
                                  evals=("evals", "mean")).reset_index()
    cal = pd.read_csv(cal_path).iloc[0] if cal_path.exists() else None

    data = {
        "city": args.city, "threshold": thr, "day": str(day.date()), "day_busiest": not args.day, "factor": factor,
        "center": [float(zones["lon"].mean()), float(zones["lat"].mean())],
        "test_calls": int(zones["test_calls"].sum()), "n_stations": n_st,
        "real_test_share": r3(cal["real_p3_share_within_test"]) if cal is not None else None,
        "zones": [[round(float(r.lon), 5), round(float(r.lat), 5), int(r.test_calls),
                   r.neighborhood if isinstance(r.neighborhood, str) else ""] for r in zones.itertuples()],
        "sites": [[round(float(r.lon), 5), round(float(r.lat), 5), int(bool(r.is_current_station)),
                   "" if pd.isna(r.station_id) else str(r.station_id).split(".")[0]] for r in sites.itertuples()],
        "scenarios": scenarios, "day_calls": day_out, "curve": curve,
        "current_static": r3(cur_static), "current_sim": r3(sim.loc["current", "sim_cov"]),
        "fairness": fairness,
        "methods": [{"method": r.method, "cov": r3(r.test_cov), "runtime": r3(r.runtime_s), "evals": int(r.evals)}
                    for r in mt.itertuples()],
        "neighborhoods": neighborhoods_geojson(cfg),
    }
    out = ROOT / "demo" / "data"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{args.city}_demo.js"
    path.write_text("window.EMC_DATA = " + json.dumps(data, separators=(",", ":")) + ";\n")
    print(f"saved {path} ({path.stat().st_size / 1e6:.1f} MB): {[k for k, *_ in keys]}")
