"""Shortest-path and CoolWalks routing endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from spatiotemporal_climate_model.api.deps import (
    get_fixture_graph,
    get_shadow_map,
    nearest_fixture_node,
)
from spatiotemporal_climate_model.api.schemas import CoolWalksRequest, RouteRequest
from spatiotemporal_climate_model.routing.coolwalks import coolwalks_route
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

router = APIRouter(prefix="/v1/route", tags=["route"])


def _resolve_graph(body: RouteRequest):
    if body.network == "fixture":
        G = get_fixture_graph()
        source = nearest_fixture_node(G, body.origin.lon, body.origin.lat)
        target = nearest_fixture_node(G, body.destination.lon, body.destination.lat)
        return G, source, target

    from spatiotemporal_climate_model.routing.osm_graph import walk_graph_between

    try:
        return walk_graph_between(
            body.origin.lat,
            body.origin.lon,
            body.destination.lat,
            body.destination.lon,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"OSM graph failed: {exc}") from exc


@router.post(
    "/shortest",
    summary="Length-shortest walk with shade stats",
    response_description="Shortest path plus CoolWalks reference metrics",
)
def route_shortest(
    body: RouteRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Find the length-shortest pedestrian path and report sun/shade along it.

    Equivalent to CoolWalks with ``alpha=1`` (no extra penalty for sun). Origin
    and destination are snapped to the chosen network: ``fixture`` uses the
    bundled demo graph; ``osm`` downloads a walk graph between the points.

    ``mode=static`` stamps all edges with one sun position at ``datetime``;
    ``mode=dynamic`` advances sun position along the walk using a default walking
    speed. Always runs with ``alpha=1``. Response ``path`` is the length-shortest
    route; ``reference`` is the CoolWalks result at the same alpha (equivalent
    up to ties).
    """
    G, source, target = _resolve_graph(body)
    try:
        result = coolwalks_route(
            G,
            source,
            target,
            body.datetime,
            shadow_map=shadow_map,
            alpha=1.0,
            buildings_only=body.buildings_only,
            mode=body.mode,
            bbox_buffer_m=body.bbox_buffer_m,
            altitude_deg=body.altitude_deg,
            azimuth_deg=body.azimuth_deg,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "network": body.network,
        "mode": body.mode,
        "source": source,
        "target": target,
        "path": result["shortest"],
        "reference": result["coolwalks"],
    }


@router.post(
    "/coolwalks",
    summary="Shade-preferring CoolWalks route",
    response_description="CoolWalks path and length-shortest reference",
)
def route_coolwalks(
    body: CoolWalksRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Find a shade-preferring path using CoolWalks edge weights.

    Edge cost is ``shade_len + alpha * sun_len``. ``alpha=1`` recovers
    length-shortest routing; larger ``alpha`` (default 2) penalizes sun exposure
    and accepts longer shaded detours. Also returns the length-shortest path as
    a comparable reference with the same sun/shade metrics.

    Network and ``mode`` behave as on ``/v1/route/shortest``.
    """
    G, source, target = _resolve_graph(body)
    try:
        result = coolwalks_route(
            G,
            source,
            target,
            body.datetime,
            shadow_map=shadow_map,
            alpha=body.alpha,
            buildings_only=body.buildings_only,
            mode=body.mode,
            bbox_buffer_m=body.bbox_buffer_m,
            altitude_deg=body.altitude_deg,
            azimuth_deg=body.azimuth_deg,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "network": body.network,
        "mode": body.mode,
        "alpha": body.alpha,
        "source": source,
        "target": target,
        **result,
    }
