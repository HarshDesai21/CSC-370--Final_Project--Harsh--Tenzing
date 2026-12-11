"""Step 3: drive-time matrix from every candidate site to every demand zone.

    python scripts/03_build_travel_times.py --city sf
    python scripts/03_build_travel_times.py --city sf --straight-line   # rough offline fallback

Downloads the drive network with OSMnx the first time (cached in ./cache and
data/interim/sf_drive.graphml), then runs one Dijkstra per site.

Writes:
    data/interim/sf_drive_minutes.npy        minutes[site, zone]
    data/processed/sf_snap.csv               snapped OSM node and snap distance per site/zone
    results/tables/sf_drive_time_check.csv   modeled drive time from each zone's home station
                                             vs. real median first-unit response (priority 3)
"""
import argparse

import numpy as np
import pandas as pd

from emc.config import INTERIM, PROCESSED, RESULTS, load_config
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
        rows.append({"zone_id": z["zone_id"], "station_area": z["station_area"],
                     "train_p3_calls": z["train_p3"], "modeled_drive_min": minutes[j, zi],
                     "real_first_unit_med_min": z["train_p3_first_unit_med"]})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", default="sf")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--straight-line", action="store_true",
                    help="skip OSM; crow-flies x 1.4 at 30 km/h (sanity checks only)")
    args = ap.parse_args()
    cfg = load_config(args.city)
    suffix = "_sample" if args.sample else ""
    zones = pd.read_csv(PROCESSED / f"{args.city}_zones{suffix}.csv")
    sites = pd.read_csv(PROCESSED / f"{args.city}_candidates{suffix}.csv")

    if args.straight_line:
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

    out = INTERIM / f"{args.city}_drive_minutes{suffix}.npy"
    np.save(out, minutes)
    print("saved", out, minutes.shape)

    thr = cfg["coverage_minutes"]
    w = zones["train_calls"].to_numpy(float)
    best = minutes.min(axis=0)
    st = sites["is_current_station"].to_numpy()
    print(f"unreachable zones: {int(np.isinf(best).sum())}")
    print(f"calls within {thr} min of ANY candidate: {w[best <= thr].sum() / w.sum():.1%}")
    print(f"calls within {thr} min of ANY current station: "
          f"{w[minutes[st].min(axis=0) <= thr].sum() / w.sum():.1%}")

    check = check_against_real(zones, sites, minutes)
    if check is not None and len(check):
        (RESULTS / "tables").mkdir(parents=True, exist_ok=True)
        path = RESULTS / "tables" / f"{args.city}_drive_time_check{suffix}.csv"
        check.to_csv(path, index=False)
        diff = check["real_first_unit_med_min"] - check["modeled_drive_min"]
        corr = check[["modeled_drive_min", "real_first_unit_med_min"]].corr().iloc[0, 1]
        print(f"real minus modeled (median over zones): {diff.median():.1f} min, correlation {corr:.2f}")
        print("saved", path)
