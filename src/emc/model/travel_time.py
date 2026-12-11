"""Drive-time matrix (sites x zones) over the OpenStreetMap road network.

Main path (needs internet the first time; OSMnx caches downloads in ./cache):
    G = load_drive_graph(place_name)          # OSMnx drive network with travel_time on edges
    minutes, info = drive_time_matrix(G, sites, zones)

`minutes[s, z]` is the free-flow drive time in minutes from site s to zone z. Each site
and zone centroid is snapped to its nearest graph node; `info` keeps the snapped node
and the snap distance so we can spot zones whose centroid sits in the water or a park.

`straight_line_minutes` is a rough fallback (crow-flies distance x detour factor at a
fixed speed). It is only for quick checks when OSM cannot be reached, not for results.
"""
import numpy as np
import pandas as pd

from emc.data.demand import haversine_m

UNREACHABLE = np.inf


def load_drive_graph(place_name: str, speed_factor: float = 1.0, extra_places=()):
    """Download the drive network, keep the largest strongly connected piece, add travel times.

    `speed_factor` scales OSM speeds (e.g. 1.2 for lights-and-sirens driving).
    `extra_places` are more place names to merge in (e.g. Treasure Island if the
    city polygon misses it).
    """
    import networkx as nx
    import osmnx as ox

    G = ox.graph_from_place(place_name, network_type="drive")
    for extra in extra_places:
        G = nx.compose(G, ox.graph_from_place(extra, network_type="drive"))
    G = ox.truncate.largest_component(G, strongly=True)
    G = ox.add_edge_speeds(G)
    if speed_factor != 1.0:
        for _, _, d in G.edges(data=True):
            d["speed_kph"] = d["speed_kph"] * speed_factor
    G = ox.add_edge_travel_times(G)
    return G


def snap_points(G, lat, lon):
    """Nearest graph node and snap distance (m) for each point."""
    import osmnx as ox

    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    nodes, dist = ox.distance.nearest_nodes(G, X=lon, Y=lat, return_dist=True)
    return np.asarray(nodes), np.asarray(dist, float)


def minutes_from_nodes(G, site_nodes, zone_nodes, weight: str = "travel_time",
                       cutoff_s: float | None = None) -> np.ndarray:
    """Run one Dijkstra per site and read off seconds to every zone node, in minutes.

    Pure networkx, so it works on any directed graph whose edges carry `weight`
    in seconds (handy for unit tests). Unreached zones get np.inf.
    """
    import networkx as nx

    zone_nodes = list(zone_nodes)
    out = np.full((len(site_nodes), len(zone_nodes)), UNREACHABLE)
    cache = {}
    for i, s in enumerate(site_nodes):
        if s not in cache:
            cache[s] = nx.single_source_dijkstra_path_length(G, s, cutoff=cutoff_s, weight=weight)
        dist = cache[s]
        out[i] = [dist.get(z, UNREACHABLE) for z in zone_nodes]
    return out / 60.0


def drive_time_matrix(G, sites: pd.DataFrame, zones: pd.DataFrame, cutoff_min: float = 60):
    """Return (minutes[site, zone], info) where info has the snapped nodes and distances."""
    s_nodes, s_dist = snap_points(G, sites["lat"], sites["lon"])
    z_nodes, z_dist = snap_points(G, zones["lat"], zones["lon"])
    minutes = minutes_from_nodes(G, s_nodes, z_nodes, cutoff_s=cutoff_min * 60)
    info = {
        "sites": pd.DataFrame({"site_id": sites["site_id"].values, "node": s_nodes, "snap_m": s_dist}),
        "zones": pd.DataFrame({"zone_id": zones["zone_id"].values, "node": z_nodes, "snap_m": z_dist}),
    }
    return minutes, info


def straight_line_minutes(sites: pd.DataFrame, zones: pd.DataFrame, speed_kph: float = 30,
                          detour: float = 1.4) -> np.ndarray:
    """Rough fallback: crow-flies distance x detour factor at a fixed speed, in minutes."""
    d = haversine_m(sites["lat"].values[:, None], sites["lon"].values[:, None],
                    zones["lat"].values[None, :], zones["lon"].values[None, :])
    return d * detour / (speed_kph * 1000 / 60)
