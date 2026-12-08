"""Grid zones and candidate sites on tiny hand-made inputs."""
import numpy as np
import pandas as pd

from emc.data.candidates import build_candidates
from emc.data.demand import build_grid_zones, haversine_m, to_latlon, to_xy

LAT0, LON0 = 37.70, -122.53


def toy_calls():
    # three calls in one cell near the origin, one call ~1.2 km east; one night call
    lat = [37.7010, 37.7012, 37.7011, 37.7010]
    lon = [-122.5290, -122.5289, -122.5291, -122.5160]
    return pd.DataFrame({
        "lat": lat, "lon": lon,
        "received_time": pd.to_datetime(["2023-01-01 10:00", "2024-05-01 23:30",
                                         "2025-02-01 12:00", "2023-03-01 09:00"]),
        "split": ["train", "train", "test", "train"],
        "priority": [3, 2, 3, 3],
        "neighborhood": ["A", "A", "A", "B"],
        "station_area": ["1", "1", "1", "2"],
    })


def test_projection_round_trip():
    x, y = to_xy(37.75, -122.45, LAT0, LON0)
    lat, lon = to_latlon(x, y, LAT0, LON0)
    assert np.isclose(lat, 37.75) and np.isclose(lon, -122.45)
    # flat projection agrees with haversine to well under 1% at city scale
    assert abs(np.hypot(x, y) - haversine_m(LAT0, LON0, 37.75, -122.45)) / np.hypot(x, y) < 0.005


def test_grid_zones_counts():
    z = build_grid_zones(toy_calls(), cell_m=500, origin=(LAT0, LON0))
    assert len(z) == 2
    first = z.iloc[0]
    assert (first.train_calls, first.test_calls) == (2, 1)
    assert (first.train_day, first.train_night) == (1, 1)
    assert first.train_p3 == 1 and first.neighborhood == "A"
    assert z.train_calls.sum() == 3 and z.test_calls.sum() == 1
    assert list(z.zone_id) == [0, 1]


def test_candidates_stations_plus_extras():
    z = build_grid_zones(toy_calls(), cell_m=500, origin=(LAT0, LON0))
    stations = pd.DataFrame({"station_id": [1, 35], "lat": [37.7011, 37.80], "lon": [-122.5290, -122.40]})
    c = build_candidates(stations, z, cell_m=500, spacing_m=1000, min_gap_m=400, exclude_station_ids=[35])
    # station 35 dropped; zone next to station 1 skipped; the east zone becomes an extra site
    assert c.is_current_station.tolist() == [True, False]
    assert c.station_id.iloc[0] == "1"
    assert list(c.site_id) == [0, 1]
