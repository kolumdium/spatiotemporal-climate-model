"""Build a local OSMnx walk graph for CoolWalks between two points."""

from __future__ import annotations

import networkx as nx
import osmnx as ox
from shapely.geometry import LineString

from spatiotemporal_climate_model.shadow_map.osm_routing import (
    PAD_DEG_DEFAULT,
    WALK_SPEED_KPH_DEFAULT,
)


def walk_graph_between(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    *,
    pad_deg: float = PAD_DEG_DEFAULT,
    walk_speed_kph: float = WALK_SPEED_KPH_DEFAULT,
) -> tuple[nx.Graph, int, int]:
    """Download an OSM walk graph and return ``(undirected Graph, start_node, end_node)``.

    Edge attributes: ``length`` (m), ``geometry`` (LineString WGS84),
    ``travel_time_s``.
    """
    bbox = (
        min(start_lon, end_lon) - pad_deg,
        min(start_lat, end_lat) - pad_deg,
        max(start_lon, end_lon) + pad_deg,
        max(start_lat, end_lat) + pad_deg,
    )
    G_dir = ox.graph_from_bbox(bbox=bbox, network_type="walk")
    for _, _, data in G_dir.edges(data=True):
        data["speed_kph"] = walk_speed_kph
        data["travel_time"] = data["length"] / (walk_speed_kph * 1000 / 3600)

    start_node = ox.distance.nearest_nodes(G_dir, start_lon, start_lat)
    end_node = ox.distance.nearest_nodes(G_dir, end_lon, end_lat)

    # CoolWalks uses an undirected simple Graph with LineString geometries.
    Gu = nx.Graph()
    for nid, data in G_dir.nodes(data=True):
        Gu.add_node(nid, x=data["x"], y=data["y"])

    for u, v, data in G_dir.edges(data=True):
        geom = data.get("geometry")
        if geom is None:
            geom = LineString([
                (G_dir.nodes[u]["x"], G_dir.nodes[u]["y"]),
                (G_dir.nodes[v]["x"], G_dir.nodes[v]["y"]),
            ])
        length = float(data["length"])
        travel = float(data.get("travel_time", length / (walk_speed_kph * 1000 / 3600)))
        if Gu.has_edge(u, v) and length >= Gu.edges[u, v]["length"]:
            continue
        Gu.add_edge(
            u,
            v,
            length=length,
            geometry=geom,
            travel_time_s=travel,
        )

    return Gu, start_node, end_node
