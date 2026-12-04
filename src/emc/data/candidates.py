"""Candidate ambulance sites: current stations plus extra points."""
import pandas as pd


def build_candidates(stations: pd.DataFrame, zones: pd.DataFrame, n_extra: int = 100) -> pd.DataFrame:
    """Return site_id, lat, lon, is_current_station.

    TODO: decide extra candidates (e.g. sampled zone centroids, or road intersections),
    snap all sites to the nearest drivable OSM node later in travel_time.py.
    """
    raise NotImplementedError
