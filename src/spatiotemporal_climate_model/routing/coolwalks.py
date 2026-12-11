"""CoolWalks-style shade-aware pathfinding on NetworkX graphs.

Edge cost (shade preference): ``w = shade_len + alpha * sun_len`` where
``shade_len = length * shade_fraction`` and ``sun_len = length - shade_len``.

With sun preference the sides swap: ``w = sun_len + alpha * shade_len``.

``alpha = 1`` recovers length-shortest paths (up to ties). Larger ``alpha``
penalizes the disliked condition (sun or shade) and accepts longer detours.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Literal

import geopandas as gpd
import networkx as nx
from shapely.geometry import LineString, mapping

from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.config import (
    ALT_MIN,
    EDGE_BBOX_BUFFER_M,
    WALK_SPEED_KPH_DEFAULT,
)
from spatiotemporal_climate_model.shadow_map.coverage import (
    bbox_with_buffer,
    ensure_utc,
    resolve_sun,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

WALK_SPEED_MPS = WALK_SPEED_KPH_DEFAULT * 1000 / 3600


def load_fixture_graph(
    edges_path: Path | str,
    nodes_path: Path | str | None = None,
) -> nx.Graph:
    """Load an undirected walk graph from fixture GeoJSON edges (+ optional nodes)."""
    edges = gpd.read_file(edges_path)
    G = nx.Graph()

    if nodes_path is not None:
        nodes = gpd.read_file(nodes_path)
        for _, row in nodes.iterrows():
            nid = row["id"]
            G.add_node(nid, x=float(row.geometry.x), y=float(row.geometry.y))

    for _, row in edges.iterrows():
        u = str(row["u"])
        v = str(row["v"])
        geom = row.geometry
        length = float(edges.loc[row.name, "length_m"])  # type: ignore[arg-type]
        coords = list(geom.coords)
        if u not in G:
            G.add_node(u, x=float(coords[0][0]), y=float(coords[0][1]))
        if v not in G:
            G.add_node(v, x=float(coords[-1][0]), y=float(coords[-1][1]))
        G.add_edge(u, v, length=length, geometry=geom)

    return G


def stamp_edge_shade(
    G: nx.Graph,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap,
    buildings_only: bool = True,
    mode: str = "static",
    bbox_buffer_m: float = EDGE_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> nx.Graph:
    """Copy ``G`` and attach ``shade_fraction`` / ``sun_length`` / ``shade_length``.

    Parameters
    ----------
    mode :
        ``"static"`` — one sun position and one shadow union for the graph bbox.
        ``"dynamic"`` — advance time along a BFS spanning tree from an arbitrary
        node is *not* used; instead each edge is evaluated at ``query_datetime``
        independently for stamping before routing. For path evaluation after
        routing, use :func:`path_shadow_stats` with dynamic mode.
    """
    if mode not in {"static", "dynamic"}:
        raise ValueError("mode must be 'static' or 'dynamic'")

    query_datetime = ensure_utc(query_datetime)
    H = G.copy()
    if H.number_of_edges() == 0:
        return H

    geoms = [data["geometry"] for _, _, data in H.edges(data=True)]
    from shapely.geometry import MultiLineString

    route = MultiLineString(geoms)
    bbox = bbox_with_buffer(route, bbox_buffer_m)

    if mode == "static":
        c = route.centroid
        altitude, azimuth = resolve_sun(
            query_datetime,
            c.x,
            c.y,
            altitude_deg=altitude_deg,
            azimuth_deg=azimuth_deg,
        )
        union = None
        if altitude >= ALT_MIN:
            alt_key, az_key = round_sun_position(altitude, azimuth)
            union = shadow_map.get_shadow_union_metric(
                az_key, alt_key, bbox, buildings_only=buildings_only
            )
        for _u, _v, data in H.edges(data=True):
            geom_m = reproject_geoms([data["geometry"]])[0]
            ratio = shadow_map.shadow_ratio(geom_m, union)
            length = float(data["length"])
            data["shade_fraction"] = ratio
            data["shade_length"] = ratio * length
            data["sun_length"] = (1.0 - ratio) * length
            data["travel_time_s"] = length / WALK_SPEED_MPS
        return H

    # dynamic: per-edge sun at query_datetime (departure); path-level dynamic
    # re-evaluation happens in path_shadow_stats after a route is chosen.
    for _u, _v, data in H.edges(data=True):
        geom = data["geometry"]
        mid = geom.interpolate(0.5, normalized=True)
        altitude, azimuth = resolve_sun(
            query_datetime,
            mid.x,
            mid.y,
            altitude_deg=altitude_deg,
            azimuth_deg=azimuth_deg,
        )
        length = float(data["length"])
        ratio = 0.0
        if altitude >= ALT_MIN:
            alt_key, az_key = round_sun_position(altitude, azimuth)
            edge_bbox = bbox_with_buffer(geom, bbox_buffer_m)
            union = shadow_map.get_shadow_union_metric(
                az_key, alt_key, edge_bbox, buildings_only=buildings_only
            )
            geom_m = reproject_geoms([geom])[0]
            ratio = shadow_map.shadow_ratio(geom_m, union)
        data["shade_fraction"] = ratio
        data["shade_length"] = ratio * length
        data["sun_length"] = (1.0 - ratio) * length
        data["travel_time_s"] = length / WALK_SPEED_MPS
    return H


def _coolwalks_weight(
    u,
    v,
    data,
    alpha: float,
    preference: Literal["shade", "sun"] = "shade",
) -> float:
    shade_len = float(data.get("shade_length", 0.0))
    sun_len = float(data.get("sun_length", data.get("length", 1.0)))
    if preference == "sun":
        return sun_len + alpha * shade_len
    return shade_len + alpha * sun_len


def path_to_edges(G: nx.Graph, node_path: list) -> list[dict]:
    """Materialize edge records along a node path."""
    edges = []
    for u, v in pairwise(node_path):
        data = G.edges[u, v]
        geom = data["geometry"]
        edges.append({
            "u": u,
            "v": v,
            "length_m": float(data["length"]),
            "shade_fraction": float(data.get("shade_fraction", 0.0)),
            "sun_length_m": float(data.get("sun_length", data["length"])),
            "shade_length_m": float(data.get("shade_length", 0.0)),
            "geometry": mapping(geom) if not isinstance(geom, dict) else geom,
        })
    return edges


def path_metrics(edges: list[dict]) -> dict:
    total = sum(e["length_m"] for e in edges)
    shade = sum(e["shade_length_m"] for e in edges)
    sun = sum(e["sun_length_m"] for e in edges)
    return {
        "length_m": total,
        "shade_length_m": shade,
        "sun_length_m": sun,
        "shadow_ratio": (shade / total if total else 0.0),
        "node_count": len(edges) + 1 if edges else 0,
    }


def path_geometry(edges: list[dict]) -> dict:
    from shapely import geometry as sgeom
    from shapely.geometry import MultiLineString

    lines = []
    for e in edges:
        g = e["geometry"]
        if isinstance(g, dict):
            lines.append(sgeom.shape(g))
        else:
            lines.append(g)
    if not lines:
        return mapping(LineString())
    if len(lines) == 1:
        return mapping(lines[0])
    return mapping(MultiLineString(lines))


def path_shadow_stats(
    G: nx.Graph,
    node_path: list,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap,
    buildings_only: bool = True,
    mode: str = "static",
    bbox_buffer_m: float = EDGE_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> dict:
    """Recompute shadow metrics along a path (supports dynamic arrival times)."""
    query_datetime = ensure_utc(query_datetime)
    edges_out = []
    cumulative_s = 0.0
    total_len = 0.0
    shadow_len = 0.0

    previous_sun_key = None
    previous_union = None

    for u, v in pairwise(node_path):
        data = G.edges[u, v]
        geom = data["geometry"]
        length = float(data["length"])
        travel_s = float(data.get("travel_time_s", length / WALK_SPEED_MPS))

        eval_time = query_datetime + (
            timedelta(seconds=cumulative_s) if mode == "dynamic" else timedelta(0)
        )
        mid = geom.interpolate(0.5, normalized=True)
        # Fixed sun overrides apply to static mode; dynamic still advances time
        # unless both overrides are set (fixture determinism).
        altitude, azimuth = resolve_sun(
            eval_time,
            mid.x,
            mid.y,
            altitude_deg=altitude_deg,
            azimuth_deg=azimuth_deg,
        )
        ratio = 0.0
        if altitude >= ALT_MIN:
            alt_key, az_key = round_sun_position(altitude, azimuth)
            sun_key = (az_key, alt_key)
            if mode == "static":
                if previous_union is None:
                    lines = [G.edges[a, b]["geometry"] for a, b in pairwise(node_path)]
                    from shapely.geometry import MultiLineString

                    bbox = bbox_with_buffer(MultiLineString(lines), bbox_buffer_m)
                    previous_union = shadow_map.get_shadow_union_metric(
                        az_key, alt_key, bbox, buildings_only=buildings_only
                    )
                    previous_sun_key = sun_key
                union = previous_union
            else:
                if sun_key != previous_sun_key:
                    previous_union = shadow_map.get_shadow_union_metric(
                        az_key,
                        alt_key,
                        bbox_with_buffer(geom, bbox_buffer_m),
                        buildings_only=buildings_only,
                    )
                    previous_sun_key = sun_key
                union = previous_union
            geom_m = reproject_geoms([geom])[0]
            ratio = shadow_map.shadow_ratio(geom_m, union)

        shade_l = ratio * length
        sun_l = (1.0 - ratio) * length
        total_len += length
        shadow_len += shade_l
        edges_out.append({
            "u": u,
            "v": v,
            "length_m": length,
            "shade_fraction": ratio,
            "shade_length_m": shade_l,
            "sun_length_m": sun_l,
            "altitude_deg": altitude,
            "azimuth_deg": azimuth,
            "eval_datetime": eval_time.isoformat(),
            "geometry": mapping(geom),
        })
        cumulative_s += travel_s

    return {
        "nodes": node_path,
        "edges": edges_out,
        "length_m": total_len,
        "shade_length_m": shadow_len,
        "sun_length_m": total_len - shadow_len,
        "shadow_ratio": (shadow_len / total_len if total_len else 0.0),
        "geometry": path_geometry(edges_out),
    }


def coolwalks_route(
    G: nx.Graph,
    source,
    target,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap,
    alpha: float = 1.0,
    preference: Literal["shade", "sun"] = "shade",
    buildings_only: bool = True,
    mode: str = "static",
    bbox_buffer_m: float = EDGE_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> dict:
    """Find CoolWalks path and length-shortest reference on a stamped graph.

    Returns both routes with comparable sun/shade metrics.

    Notes
    -----
    ``mode`` only affects shadow **metrics** along the chosen paths
    (``path_shadow_stats``). Pathfinding always uses edge shade fractions
    stamped at ``query_datetime`` (departure); it is not a time-dependent
    search.
    """
    if alpha < 1.0:
        raise ValueError("alpha must be >= 1.0 (1.0 = length-equivalent weighting)")
    if preference not in {"shade", "sun"}:
        raise ValueError("preference must be 'shade' or 'sun'")

    stamped = stamp_edge_shade(
        G,
        query_datetime,
        shadow_map=shadow_map,
        buildings_only=buildings_only,
        mode=mode,
        bbox_buffer_m=bbox_buffer_m,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )

    def weight_len(u, v, data):
        return float(data["length"])

    def weight_cw(u, v, data):
        return _coolwalks_weight(u, v, data, alpha, preference)

    shortest_nodes = nx.shortest_path(stamped, source, target, weight=weight_len)
    cool_nodes = nx.shortest_path(stamped, source, target, weight=weight_cw)

    shortest = path_shadow_stats(
        stamped,
        shortest_nodes,
        query_datetime,
        shadow_map=shadow_map,
        buildings_only=buildings_only,
        mode=mode,
        bbox_buffer_m=bbox_buffer_m,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )
    cool = path_shadow_stats(
        stamped,
        cool_nodes,
        query_datetime,
        shadow_map=shadow_map,
        buildings_only=buildings_only,
        mode=mode,
        bbox_buffer_m=bbox_buffer_m,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )

    sun_delta = shortest["sun_length_m"] - cool["sun_length_m"]
    return {
        "alpha": alpha,
        "preference": preference,
        "mode": mode,
        "coolwalks": cool,
        "shortest": shortest,
        "length_vs_shortest": (
            cool["length_m"] / shortest["length_m"] if shortest["length_m"] else None
        ),
        "sun_saved_vs_shortest_m": sun_delta,
        "shade_saved_vs_shortest_m": -sun_delta,
    }
