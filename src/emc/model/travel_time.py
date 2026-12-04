"""Drive-time matrix (sites x zones) with OSMnx."""
import numpy as np


def drive_time_matrix(place_name: str, sites, zones) -> np.ndarray:
    """Return minutes[site, zone].

    TODO:
    - G = ox.graph_from_place(place_name, network_type="drive"); add speeds and travel times
    - snap sites and zones with ox.distance.nearest_nodes
    - one Dijkstra per site (nx.single_source_dijkstra_path_length, weight="travel_time")
    - cache the result in data/interim/
    """
    raise NotImplementedError
