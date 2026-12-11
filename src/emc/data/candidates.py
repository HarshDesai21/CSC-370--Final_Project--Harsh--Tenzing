"""Candidate ambulance sites: current fire stations plus demand-driven extra points.

Extra candidates come from a coarse lattice laid over the demand grid: inside each
`spacing_m` block we take the zone centroid with the most training calls. That spreads
candidates over the whole city (so quiet areas still have options) while putting each
one where the calls actually are. Extras closer than `min_gap_m` to a station are
skipped because the station already covers that spot.
"""
import numpy as np
import pandas as pd

from emc.data.demand import haversine_m


def build_candidates(stations: pd.DataFrame, zones: pd.DataFrame, cell_m: int = 500,
                     spacing_m: int = 1000, min_gap_m: float = 400,
                     exclude_station_ids=()) -> pd.DataFrame:
    """Return site_id, lat, lon, is_current_station, station_id, source.

    `stations` needs station_id, lat, lon. `zones` is the output of build_grid_zones.
    Sites are snapped to the road network later, in model/travel_time.py.
    """
    st = stations[~stations["station_id"].astype(str).isin({str(s) for s in exclude_station_ids})]
    st = pd.DataFrame({
        "lat": st["lat"].astype(float).values,
        "lon": st["lon"].astype(float).values,
        "is_current_station": True,
        "station_id": st["station_id"].astype(str).values,
        "source": "station",
    })

    k = max(1, int(round(spacing_m / cell_m)))
    z = zones[zones["train_calls"] > 0].copy()
    z["block"] = list(zip(z["row"] // k, z["col"] // k))
    best = z.sort_values("train_calls", ascending=False).drop_duplicates("block")

    if len(st):
        d = haversine_m(best["lat"].values[:, None], best["lon"].values[:, None],
                        st["lat"].values[None, :], st["lon"].values[None, :])
        best = best[d.min(axis=1) >= min_gap_m]
    extra = pd.DataFrame({
        "lat": best["lat"].values, "lon": best["lon"].values,
        "is_current_station": False, "station_id": None, "source": "zone",
    })

    sites = pd.concat([st, extra], ignore_index=True)
    sites.insert(0, "site_id", np.arange(len(sites)))
    return sites
