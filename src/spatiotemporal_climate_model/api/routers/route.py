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


@router.post("/shortest")
def route_shortest(
    body: RouteRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Length-shortest path with shadow stats (CoolWalks alpha=1)."""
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


@router.post("/coolwalks")
def route_coolwalks(
    body: CoolWalksRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """CoolWalks shade-preferring path plus shortest reference metrics."""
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
