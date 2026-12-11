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


@router.post(
    "/line",
    summary="Shade coverage along a line",
    response_description="Length stats and building/shadow/sun segments",
)
def shadow_line(
    body: LineShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Classify shade along an arbitrary WGS84 line at the given datetime.

    Casts shadows for footprints near the line (buffered bbox), then splits the
    line into contiguous segments labelled ``building``, ``shadow``, or ``sun``.
    Building footprint intersection wins over cast shadow. MultiLineString input
    is concatenated into a single LineString before analysis.

    Returns length totals, ``shadow_ratio``, sun angles, the query bbox, and a
    ``segments`` list (each with ``kind``, ``shaded``, ``length_m``, GeoJSON
    ``geometry``).
    """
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


@router.post(
    "/polygon",
    summary="Shade coverage over a polygon",
    response_description="Area stats and building/shadow/sun regions",
)
def shadow_polygon(
    body: PolygonShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Split a WGS84 polygon into building / outdoor-shadow / sun regions.

    Useful for parks, plazas, or campus footprints. Outdoor ``shadow_ratio`` is
    shadow area divided by (total area minus building area). Building footprints
    take priority over cast shadow.

    Returns area totals, ``shadow_ratio``, sun angles, ``regions`` (kind,
    area_m2, GeoJSON), and an ``intersection`` GeoJSON of the outdoor shadow
    region for map overlays.
    """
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


@router.post(
    "/route",
    summary="Shade stats for a precomputed route",
    response_description="Per-edge and aggregate shade metrics",
)
def shadow_route(
    body: RouteShadowRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Compute shade metrics for a route you already have as GeoJSON lines.

    Accepts a LineString or MultiLineString (e.g. edges from an external router).
    ``mode=static`` (default) uses one sun position for ``datetime``.
    ``mode=dynamic`` advances sun along edges at ``walk_speed_kph`` from
    departure ``datetime``. This does **not** find a path — use ``/v1/route/*``.

    Returns aggregate ``total_length_m``, ``shadow_length_m``, ``shadow_ratio``,
    sun angles, bbox, and an ``edges`` list with per-segment metrics (including
    ``eval_datetime`` when dynamic).
    """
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
        mode=body.mode,
        walk_speed_kph=body.walk_speed_kph,
    )


@router.post(
    "/polygon-export",
    summary="Export cast-shadow polygon for a bbox",
    response_description="Shadow union GeoJSON clipped to the bbox",
)
def shadow_export(
    body: ShadowExportRequest,
    shadow_map: ShadowMap = Depends(get_shadow_map),
) -> dict:
    """Export the union of cast shadows inside a required WGS84 bounding box.

    Intended for map overlays: returns the merged shadow geometry (optionally
    simplified with ``simplify_m`` Douglas-Peucker in metres). The bbox must have
    positive width and height; city-wide export without a bbox is not supported.

    Returns sun angles, the bbox, and GeoJSON ``geometry`` for the shadow union
    (empty/null-like when the sun is below the altitude threshold).
    """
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
