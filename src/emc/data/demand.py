"""Aggregate cleaned calls onto a square grid of demand zones.

We use a local flat projection (meters east/north of a fixed origin). Over a city the
size of SF (about 12 km across) the error versus a proper UTM projection is well under
1%, which is much smaller than a 500 m cell, and it keeps this step free of pyproj.
"""
import numpy as np
import pandas as pd

EARTH_R = 6_371_000.0
DAY_HOURS = range(7, 19)   # 07:00-18:59 counts as "day", the rest as "night"


def to_xy(lat, lon, lat0: float, lon0: float):
    """Lat/lon (degrees) -> meters east (x) and north (y) of (lat0, lon0)."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    x = np.radians(lon - lon0) * EARTH_R * np.cos(np.radians(lat0))
    y = np.radians(lat - lat0) * EARTH_R
    return x, y


def to_latlon(x, y, lat0: float, lon0: float):
    """Inverse of `to_xy`."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    lat = lat0 + np.degrees(y / EARTH_R)
    lon = lon0 + np.degrees(x / (EARTH_R * np.cos(np.radians(lat0))))
    return lat, lon


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in meters (broadcasts)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(np.asarray(lon2) - np.asarray(lon1))
    h = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(h))


def _mode(s: pd.Series):
    s = s.dropna()
    return s.mode().iloc[0] if len(s) else None


def build_grid_zones(calls: pd.DataFrame, cell_m: int = 500, origin=None) -> pd.DataFrame:
    """Return one row per non-empty grid cell.

    Columns:
        zone_id, row, col, lat, lon              cell id, grid position, cell centroid
        train_calls, test_calls                  demand weights for fitting / evaluation
        train_day, train_night, test_day, test_night   same, split by time of day
        train_p3, test_p3                        priority 3 (lights and sirens) train / test calls
        neighborhood, station_area               most common value among the zone's calls
        train_p3_first_unit_med                  median real minutes (received -> first unit on
                                                 scene) for train priority 3 calls, if available
        test_p3_first_unit_med                   same for test calls (only to check the step 3 fit)
        train_p3_first_amb_med, test_p3_first_amb_med   same for the first ambulance

    `origin` is (lat0, lon0), the grid's lower-left corner. It defaults to the min
    lat/lon of the calls (pass the city bbox corner to get the same grid every run).
    """
    df = calls.dropna(subset=["lat", "lon"]).copy()
    lat0, lon0 = origin if origin is not None else (df["lat"].min(), df["lon"].min())
    x, y = to_xy(df["lat"], df["lon"], lat0, lon0)
    df["col"] = np.floor(x / cell_m).astype(int)
    df["row"] = np.floor(y / cell_m).astype(int)

    is_day = pd.to_datetime(df["received_time"]).dt.hour.isin(DAY_HOURS)
    is_train = df["split"].eq("train")
    is_test = df["split"].eq("test")
    if "priority" in df:
        pr = pd.to_numeric(df["priority"], errors="coerce")
    else:
        pr = pd.Series(np.nan, index=df.index)
    df["train_calls"] = is_train.astype(int)
    df["test_calls"] = is_test.astype(int)
    df["train_day"] = (is_train & is_day).astype(int)
    df["train_night"] = (is_train & ~is_day).astype(int)
    df["test_day"] = (is_test & is_day).astype(int)
    df["test_night"] = (is_test & ~is_day).astype(int)
    df["train_p3"] = (is_train & pr.eq(3)).astype(int)
    df["test_p3"] = (is_test & pr.eq(3)).astype(int)

    count_cols = ["train_calls", "test_calls", "train_day", "train_night",
                  "test_day", "test_night", "train_p3", "test_p3"]
    g = df.groupby(["row", "col"])
    zones = g[count_cols].sum()
    for col in ("neighborhood", "station_area"):
        if col in df:
            zones[col] = g[col].agg(_mode)
    for split, mask in (("train", is_train), ("test", is_test)):
        p3 = df[mask & pr.eq(3)]
        for src, name in (("first_unit_min", "first_unit"), ("first_amb_min", "first_amb")):
            if src in df:
                zones[f"{split}_p3_{name}_med"] = p3.groupby(["row", "col"])[src].median()
    zones = zones.reset_index().sort_values(["row", "col"]).reset_index(drop=True)

    zones["lat"], zones["lon"] = to_latlon((zones["col"] + 0.5) * cell_m,
                                           (zones["row"] + 0.5) * cell_m, lat0, lon0)
    zones.insert(0, "zone_id", np.arange(len(zones)))
    front = ["zone_id", "row", "col", "lat", "lon"]
    return zones[front + [c for c in zones.columns if c not in front]]
