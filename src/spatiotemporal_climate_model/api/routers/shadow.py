"""Shadow coverage endpoints (line / polygon / route / export)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from shapely.geometry import LineString, MultiLineString, shape

from spatiotemporal_climate_model.api.deps import get_shadow_map
from spatiotemporal_climate_model.api.schemas import (
    LineShadowRequest,
    PolygonShadowRequest,
    RouteShadowRequest,
    ShadowExportRequest,
)
from spatiotemporal_climate_model.shadow_map.coverage import (
    analyze_line,
    analyze_polygon,
    analyze_route_lines,
    export_shadow_polygon,
)
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

router = APIRouter(prefix="/v1/shadow", tags=["shadow"])


def _as_line(geom_dict) -> LineString | MultiLineString:
    geom = shape(geom_dict)
    if not isinstance(geom, (LineString, MultiLineString)):
        raise HTTPException(
            status_code=422, detail="geometry must be a LineString or MultiLineString"
        )
    return geom


@router.post("/line")
def shadow_line(
    body: LineShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    line = _as_line(body.geometry)
    if isinstance(line, MultiLineString):
        coords = [c for g in line.geoms for c in g.coords]
        line = LineString(coords)
    return analyze_line(
        line,
        body.datetime,
        shadow_map=shadow_map,
        buildings_only=body.buildings_only,
        bbox_buffer_m=body.bbox_buffer_m,
        altitude_deg=body.altitude_deg,
        azimuth_deg=body.azimuth_deg,
    )


@router.post("/polygon")
def shadow_polygon(
    body: PolygonShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    geom = shape(body.geometry)
    if geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise HTTPException(
            status_code=422, detail="geometry must be a Polygon or MultiPolygon"
        )
    return analyze_polygon(
        geom,
        body.datetime,
        shadow_map=shadow_map,
        buildings_only=body.buildings_only,
        bbox_buffer_m=body.bbox_buffer_m,
        altitude_deg=body.altitude_deg,
        azimuth_deg=body.azimuth_deg,
    )


@router.post("/route")
def shadow_route(
    body: RouteShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    geom = _as_line(body.geometry)
    lines = [geom] if isinstance(geom, LineString) else list(geom.geoms)
    return analyze_route_lines(
        lines,
        body.datetime,
        shadow_map=shadow_map,
        buildings_only=body.buildings_only,
        bbox_buffer_m=body.bbox_buffer_m,
        altitude_deg=body.altitude_deg,
        azimuth_deg=body.azimuth_deg,
    )


@router.post("/polygon-export")
def shadow_export(
    body: ShadowExportRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    try:
        return export_shadow_polygon(
            body.bbox,
            body.datetime,
            shadow_map=shadow_map,
            buildings_only=body.buildings_only,
            simplify_m=body.simplify_m,
            altitude_deg=body.altitude_deg,
            azimuth_deg=body.azimuth_deg,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
