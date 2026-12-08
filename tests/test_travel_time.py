"""Drive-time helpers on a toy directed graph (no internet needed)."""
import networkx as nx
import numpy as np
import pytest
import pandas as pd

from emc.model.travel_time import minutes_from_nodes, straight_line_minutes


def test_minutes_from_nodes_one_way_street():
    G = nx.DiGraph()
    G.add_edge("s", "a", travel_time=120)   # seconds
    G.add_edge("a", "b", travel_time=180)
    G.add_edge("b", "s", travel_time=60)
    G.add_node("island")                    # unreachable
    m = minutes_from_nodes(G, ["s", "b"], ["a", "b", "island"])
    assert np.allclose(m[0, :2], [2, 5])
    assert np.allclose(m[1, :2], [3, 0])      # b -> s -> a
    assert np.isinf(m[0, 2])


def test_cutoff_marks_far_zones_unreachable():
    G = nx.DiGraph()
    G.add_edge(0, 1, travel_time=300)
    G.add_edge(1, 2, travel_time=600)
    m = minutes_from_nodes(G, [0], [1, 2], cutoff_s=400)
    assert m[0, 0] == 5 and np.isinf(m[0, 1])


def test_straight_line_fallback_scale():
    sites = pd.DataFrame({"lat": [37.75], "lon": [-122.45]})
    zones = pd.DataFrame({"lat": [37.75, 37.759], "lon": [-122.45, -122.45]})  # 0 m and ~1 km
    m = straight_line_minutes(sites, zones, speed_kph=30, detour=1.0)
    assert m[0, 0] == 0 and 1.9 < m[0, 1] < 2.1


def test_drive_time_matrix_with_osmnx_toy_graph():
    """Same code path as the real SF run, on a 3-node street (needs osmnx + scikit-learn)."""
    ox = pytest.importorskip("osmnx")
    pytest.importorskip("sklearn")
    from emc.model.travel_time import drive_time_matrix

    G = nx.MultiDiGraph(crs="epsg:4326")
    for n, lat in {1: 37.750, 2: 37.755, 3: 37.760}.items():
        G.add_node(n, y=lat, x=-122.45)
    for u, v in [(1, 2), (2, 1), (2, 3), (3, 2)]:
        G.add_edge(u, v, 0, length=556.0, highway="residential", maxspeed="25 mph")
    G = ox.add_edge_travel_times(ox.add_edge_speeds(G))
    sites = pd.DataFrame({"site_id": [0], "lat": [37.7501], "lon": [-122.4501]})
    zones = pd.DataFrame({"zone_id": [0, 1], "lat": [37.755, 37.7601], "lon": [-122.45, -122.45]})
    m, info = drive_time_matrix(G, sites, zones)
    assert np.allclose(m[0], [0.83, 1.66], atol=0.02)      # 556 m at 25 mph per block
    assert info["zones"]["node"].tolist() == [2, 3]
