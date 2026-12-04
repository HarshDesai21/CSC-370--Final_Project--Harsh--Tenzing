"""Aggregate calls onto a square grid of demand zones."""
import pandas as pd


def build_grid_zones(calls: pd.DataFrame, cell_m: int = 500) -> pd.DataFrame:
    """Return one row per non-empty grid cell: zone_id, lat, lon (centroid), train_calls, test_calls.

    TODO:
    - project to a metric CRS (SF: EPSG:7131 or UTM 10N, EPSG:32610)
    - floor x/y by cell_m, group, count calls per split
    - zone point = cell centroid (or call-weighted mean), back to lat/lon
    """
    raise NotImplementedError
