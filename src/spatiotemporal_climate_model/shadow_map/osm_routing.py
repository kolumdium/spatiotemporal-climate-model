"""OSMnx helpers to fetch a shortest path and its edge geometries."""

import networkx as nx
import osmnx as ox

WALK_SPEED_KPH_DEFAULT = 5.0
PAD_DEG_DEFAULT = 0.005


def get_route_edges(
    start_lat,
    start_lon,
    end_lat,
    end_lon,
    network_type="walk",
    walk_speed_kph=WALK_SPEED_KPH_DEFAULT,
    pad_deg=PAD_DEG_DEFAULT,
):
    """Compute a shortest path on an OSM network and return edge records.

    Downloads a graph for a padded bbox around the start/end points, attaches
    travel times (driving speeds from OSMnx, or constant walk speed), then
    finds the length-weighted shortest path.

    Parameters
    ----------
    start_lat, start_lon :
        Origin coordinates in WGS84 degrees.
    end_lat, end_lon :
        Destination coordinates in WGS84 degrees.
    network_type :
        OSMnx network type (default ``"walk"``). Use ``"drive"`` for car
        speeds and travel times.
    walk_speed_kph :
        Assumed walking speed when ``network_type != "drive"``
        (default 5.0 km/h).
    pad_deg :
        Degrees of padding added around the start/end bbox when downloading
        the graph (default 0.005).

    Returns
    -------
    tuple
        ``(route, edges)`` where:

        - ``route`` is the list of OSM node IDs along the path, or ``None``
          if the path has fewer than two nodes.
        - ``edges`` is a list of dicts (empty if no route), each with:

          - ``u``, ``v``: OSM node IDs
          - ``geometry``: shapely LineString in WGS84
          - ``length_m`` (float): edge length in metres
          - ``travel_time_s`` (float): estimated travel time in seconds
    """
    bbox = (
        min(start_lon, end_lon) - pad_deg,
        min(start_lat, end_lat) - pad_deg,
        max(start_lon, end_lon) + pad_deg,
        max(start_lat, end_lat) + pad_deg,
    )
    G = ox.graph_from_bbox(bbox=bbox, network_type=network_type)

    if network_type == "drive":
        G = ox.routing.add_edge_speeds(G)
        G = ox.routing.add_edge_travel_times(G)
    else:
        for _, _, data in G.edges(data=True):
            data["speed_kph"] = walk_speed_kph
            data["travel_time"] = data["length"] / (walk_speed_kph * 1000 / 3600)

    start_node = ox.distance.nearest_nodes(G, start_lon, start_lat)
    end_node = ox.distance.nearest_nodes(G, end_lon, end_lat)

    route = nx.shortest_path(G, start_node, end_node, weight="length")
    if not route or len(route) < 2:
        return None, []

    edges_gdf = ox.routing.route_to_gdf(G, route).reset_index()

    edges = [
        {
            "u": row["u"],
            "v": row["v"],
            "geometry": row["geometry"],
            "length_m": row["length"],
            "travel_time_s": row["travel_time"],
        }
        for row in edges_gdf.to_dict("records")
    ]
    return route, edges
