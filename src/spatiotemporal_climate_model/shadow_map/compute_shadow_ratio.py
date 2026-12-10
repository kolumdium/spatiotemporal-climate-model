"""Compute static and dynamic shadow ratios along OSM routes."""

from datetime import datetime, timedelta, timezone

from shapely.geometry import box

from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.config import (
    ALT_MIN,
    EDGE_BBOX_BUFFER_M,
    LOCAL_METRIC_CRS,
    SOURCE_CRS,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.osm_routing import get_route_edges
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap


def compute_static_shadow(
    start,
    end,
    query_datetime,
    network_type="walk",
    shadow_map=None,
    buildings_only=True,
    bbox_buffer_m: float = 0.0,
) -> dict:
    """Shadow ratio for a whole route using one sun position (query time).

    Parameters
    ----------
    start :
        Dict with ``"lat"`` and ``"lon"`` (WGS84) for the route origin.
    end :
        Dict with ``"lat"`` and ``"lon"`` (WGS84) for the route destination.
    query_datetime :
        Evaluation time. Naive datetimes are treated as UTC; aware datetimes
        are converted to UTC.
    network_type :
        OSMnx network type passed to routing (default ``"walk"``).
    shadow_map :
        Optional :class:`ShadowMap` instance. Creates a default if omitted.
    buildings_only :
        If True, ignore tree canopy shadows (default True).
    bbox_buffer_m :
        Metres to pad the route bounding box before loading/computing shadows
        (default ``0``). Useful so long cast shadows near the route are not
        clipped.

    Returns
    -------
    dict
        Result with keys:

        - ``total_length_m`` (float): sum of edge lengths in metres.
        - ``overall_shadow_ratio`` (float): length-weighted mean shadow ratio
          over the route (0 if total length is 0).
        - ``edges`` (list of dict): one entry per route edge with

          - ``length_m`` (float)
          - ``shadow_ratio`` (float)
          - ``altitude_deg`` (float): sun altitude at ``query_datetime`` /
            start coords
          - ``azimuth_deg`` (float)
          - ``eval_datetime`` (str): ISO-8601 UTC timestamp

    Raises
    ------
    ValueError
        If sun altitude is below :data:`~.config.ALT_MIN`, or if no route is
        found between the given coordinates.
    """
    shadow_map = shadow_map or ShadowMap()
    query_datetime = _ensure_utc(query_datetime)

    altitude, azimuth = get_sun_position(query_datetime, start["lon"], start["lat"])
    if altitude < ALT_MIN:
        raise ValueError(
            f"sun altitude {altitude:.2f}° is below the minimum {ALT_MIN}°"
        )
    alt_key, az_key = round_sun_position(altitude, azimuth)

    _, edges = get_route_edges(
        start["lat"], start["lon"], end["lat"], end["lon"], network_type
    )
    if not edges:
        raise ValueError("No route found between the given coordinates")

    bbox = _bbox_from_edges(edges, buffer_m=bbox_buffer_m)
    edge_geoms_metric = reproject_geoms([e["geometry"] for e in edges])

    # One shadow union for the whole route -> reused for every edge
    union_metric = shadow_map.get_shadow_union_metric(
        az_key, alt_key, bbox, buildings_only
    )

    edge_results = []
    total_len, total_shadow_len = 0.0, 0.0

    for e, geom_metric in zip(edges, edge_geoms_metric, strict=True):
        ratio = shadow_map.shadow_ratio(geom_metric, union_metric)
        edge_results.append({
            "length_m": e["length_m"],
            "shadow_ratio": ratio,
            "altitude_deg": altitude,
            "azimuth_deg": azimuth,
            "eval_datetime": query_datetime.isoformat(),
        })
        total_len += e["length_m"]
        total_shadow_len += ratio * e["length_m"]

    return {
        "total_length_m": total_len,
        "overall_shadow_ratio": (total_shadow_len / total_len if total_len else 0.0),
        "edges": edge_results,
    }


def compute_dynamic_shadow(
    start,
    end,
    query_datetime,
    network_type="walk",
    shadow_map=None,
    buildings_only=True,
) -> dict:
    """Shadow ratio evaluated at each edge's estimated arrival time.

    Arrival time is ``query_datetime`` plus the cumulative travel time of
    preceding edges. Sun position is sampled at the edge midpoint. When
    altitude is below :data:`~.config.ALT_MIN`, that edge's ratio is 0.

    Parameters
    ----------
    start :
        Dict with ``"lat"`` and ``"lon"`` (WGS84) for the route origin.
    end :
        Dict with ``"lat"`` and ``"lon"`` (WGS84) for the route destination.
    query_datetime :
        Departure time. Naive datetimes are treated as UTC; aware datetimes
        are converted to UTC.
    network_type :
        OSMnx network type passed to routing (default ``"walk"``).
    shadow_map :
        Optional :class:`ShadowMap` instance. Creates a default if omitted.
    buildings_only :
        If True, ignore tree canopy shadows (default True).

    Returns
    -------
    dict
        Same schema as :func:`compute_static_shadow`:

        - ``total_length_m`` (float)
        - ``overall_shadow_ratio`` (float): length-weighted mean
        - ``edges`` (list of dict): each with ``length_m``, ``shadow_ratio``,
          ``altitude_deg``, ``azimuth_deg``, ``eval_datetime`` (ISO-8601 at
          that edge's arrival time; sun angles at the edge midpoint)

    Raises
    ------
    ValueError
        If no route is found between the given coordinates.

    Notes
    -----
    Shadow unions are recomputed only when the rounded ``(az_key, alt_key)``
    changes between edges. Each union uses a bbox buffered by
    :data:`~.config.EDGE_BBOX_BUFFER_M` around the current edge.
    """
    shadow_map = shadow_map or ShadowMap()
    query_datetime = _ensure_utc(query_datetime)

    _, edges = get_route_edges(
        start["lat"], start["lon"], end["lat"], end["lon"], network_type
    )
    if not edges:
        raise ValueError("No route found between the given coordinates")

    cumulative_s = 0.0
    edge_results = []
    total_len, total_shadow_len = 0.0, 0.0

    previous_sun_key = None
    previous_union_metric = None

    for e in edges:
        geom = e["geometry"]
        eval_time = query_datetime + timedelta(seconds=cumulative_s)
        mid = geom.interpolate(0.5, normalized=True)
        altitude, azimuth = get_sun_position(eval_time, mid.x, mid.y)

        ratio = 0.0
        if altitude >= ALT_MIN:
            alt_key, az_key = round_sun_position(altitude, azimuth)
            sun_key = (az_key, alt_key)

            if sun_key != previous_sun_key:
                bbox = _bbox_with_buffer(geom, EDGE_BBOX_BUFFER_M)  # buffer set to 50m
                previous_union_metric = shadow_map.get_shadow_union_metric(
                    az_key, alt_key, bbox, buildings_only
                )
                previous_sun_key = sun_key

            geom_metric = reproject_geoms([geom])[0]
            ratio = shadow_map.shadow_ratio(geom_metric, previous_union_metric)

        edge_results.append({
            "length_m": e["length_m"],
            "shadow_ratio": ratio,
            "altitude_deg": altitude,
            "azimuth_deg": azimuth,
            "eval_datetime": eval_time.isoformat(),
        })
        total_len += e["length_m"]
        total_shadow_len += ratio * e["length_m"]
        cumulative_s += e["travel_time_s"]

    return {
        "total_length_m": total_len,
        "overall_shadow_ratio": (total_shadow_len / total_len if total_len else 0.0),
        "edges": edge_results,
    }


def _ensure_utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _bbox_from_edges(edges: list[dict], buffer_m: float = 0.0):
    """Lon/lat bbox covering all edge geometries, optionally padded in metres."""
    xs = [c[0] for e in edges for c in e["geometry"].coords]
    ys = [c[1] for e in edges for c in e["geometry"].coords]
    bbox = (min(xs), min(ys), max(xs), max(ys))
    if buffer_m <= 0:
        return bbox
    return _bbox_with_buffer(box(*bbox), buffer_m)


def _bbox_with_buffer(geom, buffer_m: float):
    """
    Bounding box around geom, padded by buffer_m.
    """
    geom_metric = reproject_geoms(
        [geom], source_crs=SOURCE_CRS, target_crs=LOCAL_METRIC_CRS
    )[0]
    buffered_metric = geom_metric.buffer(buffer_m)
    buffered_source = reproject_geoms(
        [buffered_metric], source_crs=LOCAL_METRIC_CRS, target_crs=SOURCE_CRS
    )[0]
    return buffered_source.bounds
