"""Buffered bbox shadow coverage for lines, polygons, and routes.

Geometry queries load footprints only for a padded request bbox, cast shadows
for the sun cell, then classify coverage as ``building`` / ``shadow`` / ``sun``
(building wins over cast shadow).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from shapely.geometry import LineString, MultiLineString, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge, substring

from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.config import (
    ALT_MIN,
    SOURCE_CRS,
    WALK_SPEED_KPH_DEFAULT,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

DEFAULT_BBOX_BUFFER_M = 50.0


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes to UTC; convert aware datetimes to UTC."""
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def bbox_with_buffer(
    geom: BaseGeometry,
    buffer_m: float,
    *,
    source_crs: str = SOURCE_CRS,
    metric_crs: str | None = None,
) -> tuple[float, float, float, float]:
    """Lon/lat bbox around ``geom``, padded by ``buffer_m`` metres."""
    from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS

    metric_crs = metric_crs or LOCAL_METRIC_CRS
    geom_metric = reproject_geoms([geom], source_crs=source_crs, target_crs=metric_crs)[
        0
    ]
    buffered = geom_metric.buffer(buffer_m) if buffer_m > 0 else geom_metric
    buffered_source = reproject_geoms(
        [buffered], source_crs=metric_crs, target_crs=source_crs
    )[0]
    return buffered_source.bounds


def resolve_sun(
    query_datetime: datetime,
    lon: float,
    lat: float,
    *,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> tuple[float, float]:
    """Return ``(altitude, azimuth)``, using overrides when both are provided."""
    if altitude_deg is not None and azimuth_deg is not None:
        return float(altitude_deg), float(azimuth_deg)
    query_datetime = ensure_utc(query_datetime)
    return get_sun_position(query_datetime, lon, lat)


def shadow_union_for_geom(
    geom: BaseGeometry,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap | None = None,
    buildings_only: bool = True,
    bbox_buffer_m: float = DEFAULT_BBOX_BUFFER_M,
    lon: float | None = None,
    lat: float | None = None,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> tuple[BaseGeometry | None, float, float, tuple[float, float, float, float]]:
    """Compute metric-CRS shadow union for a geometry's buffered bbox.

    Returns
    -------
    union_metric, altitude_deg, azimuth_deg, bbox_wgs84
    """
    shadow_map = shadow_map or ShadowMap()

    if lon is None or lat is None:
        c = geom.centroid
        lon, lat = float(c.x), float(c.y)

    altitude, azimuth = resolve_sun(
        query_datetime,
        lon,
        lat,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )
    bbox = bbox_with_buffer(geom, bbox_buffer_m)

    if altitude < ALT_MIN:
        return None, altitude, azimuth, bbox

    alt_key, az_key = round_sun_position(altitude, azimuth)
    union = shadow_map.get_shadow_union_metric(
        az_key, alt_key, bbox, buildings_only=buildings_only
    )
    return union, altitude, azimuth, bbox


def _as_lines(geom: BaseGeometry) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom] if geom.length > 0 else []
    if isinstance(geom, MultiLineString):
        return [g for g in geom.geoms if g.length > 0]
    if geom.geom_type in {"MultiLineString", "GeometryCollection", "LineString"}:
        merged = linemerge(geom)  # type: ignore[arg-type]
    else:
        return []
    if isinstance(merged, LineString):
        return [merged] if merged.length > 0 else []
    if isinstance(merged, MultiLineString):
        return [g for g in merged.geoms if g.length > 0]
    return []


def _piece_span(
    line_metric: LineString, part: LineString
) -> tuple[float, float] | None:
    """Return ``(start, end)`` distances along ``line_metric`` for ``part``."""
    d0 = line_metric.project(part.interpolate(0.0, normalized=True))
    d1 = line_metric.project(part.interpolate(1.0, normalized=True))
    start, end = (d0, d1) if d0 <= d1 else (d1, d0)
    if end - start <= 1e-9:
        return None
    return start, end


def _merge_labeled_pieces(
    line_metric: LineString,
    pieces: list[tuple[float, float, str, LineString]],
) -> list[dict]:
    """Sort labeled pieces along the line, fill gaps as sun, merge neighbours."""
    total = line_metric.length
    pieces.sort(key=lambda t: (t[0], t[1]))
    segments: list[dict] = []
    cursor = 0.0

    def _append(kind: str, geom: LineString) -> None:
        if geom is None or geom.is_empty or geom.length <= 1e-9:
            return
        if segments and segments[-1]["kind"] == kind:
            prev = segments[-1]["geometry_metric"]
            merged = linemerge([prev, geom])
            if isinstance(merged, LineString):
                segments[-1]["geometry_metric"] = merged
                segments[-1]["length_m"] = float(merged.length)
                return
        segments.append({
            "kind": kind,
            "shaded": kind == "shadow",
            "length_m": float(geom.length),
            "geometry_metric": geom,
        })

    for start, end, kind, part in pieces:
        if start > cursor + 1e-6:
            gap = substring(line_metric, cursor, start)
            if isinstance(gap, LineString):
                _append("sun", gap)
        _append(kind, part)
        cursor = max(cursor, end)

    if cursor < total - 1e-6:
        gap = substring(line_metric, cursor, total)
        if isinstance(gap, LineString):
            _append("sun", gap)

    return segments


def _line_segments_metric(
    line_metric: LineString,
    shadow_union_metric: BaseGeometry | None,
    buildings_union_metric: BaseGeometry | None = None,
) -> list[dict]:
    """Split a metric LineString into ordered ``building`` / ``shadow`` / ``sun``.

    Building coverage wins over shadow. Shadow is only evaluated on the
    remainder after buildings are removed.
    """
    total = line_metric.length
    if total == 0:
        return []

    pieces: list[tuple[float, float, str, LineString]] = []

    remainder = line_metric
    if buildings_union_metric is not None and not buildings_union_metric.is_empty:
        for part in _as_lines(line_metric.intersection(buildings_union_metric)):
            span = _piece_span(line_metric, part)
            if span is None:
                continue
            pieces.append((*span, "building", part))
        remainder = line_metric.difference(buildings_union_metric)

    remainder_lines = _as_lines(remainder)
    if not remainder_lines and not pieces:
        return [
            {
                "kind": "sun",
                "shaded": False,
                "length_m": total,
                "geometry_metric": line_metric,
            }
        ]

    for rem in remainder_lines:
        if shadow_union_metric is None or shadow_union_metric.is_empty:
            span = _piece_span(line_metric, rem)
            if span is not None:
                pieces.append((*span, "sun", rem))
            continue
        for part in _as_lines(rem.intersection(shadow_union_metric)):
            span = _piece_span(line_metric, part)
            if span is not None:
                pieces.append((*span, "shadow", part))
        for part in _as_lines(rem.difference(shadow_union_metric)):
            span = _piece_span(line_metric, part)
            if span is not None:
                pieces.append((*span, "sun", part))

    if not pieces:
        return [
            {
                "kind": "sun",
                "shaded": False,
                "length_m": total,
                "geometry_metric": line_metric,
            }
        ]

    return _merge_labeled_pieces(line_metric, pieces)


def buildings_union_metric_for_bbox(
    shadow_map: ShadowMap,
    bbox: tuple[float, float, float, float],
) -> BaseGeometry | None:
    """Load building footprints for ``bbox`` and return their metric union."""
    import geopandas as gpd

    from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_gdf

    buildings = gpd.read_file(shadow_map.buildings_path, bbox=bbox)
    if buildings.empty:
        return None
    metric = reproject_gdf(buildings, shadow_map.metric_crs)
    return metric.geometry.union_all()


def analyze_line(
    line: LineString | MultiLineString,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap | None = None,
    buildings_only: bool = True,
    bbox_buffer_m: float = DEFAULT_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> dict:
    """Coverage along an arbitrary line: building / shadow / sun segments.

    Building footprint intersection takes priority over cast shadow. The line
    does not need to follow a street grid.

    Parameters
    ----------
    line :
        LineString or MultiLineString in WGS84.
    query_datetime :
        Evaluation time (static sun position).
    altitude_deg, azimuth_deg :
        Optional fixed sun angles (skip ephemeris). Useful for fixtures.

    Returns
    -------
    dict
        Length stats plus ``segments`` each with ``kind``
        (``building`` | ``shadow`` | ``sun``), ``shaded`` (True only for
        shadow), ``length_m``, and WGS84 ``geometry``.
    """
    shadow_map = shadow_map or ShadowMap()
    if isinstance(line, MultiLineString):
        coords = [c for g in line.geoms for c in g.coords]
        line = LineString(coords) if len(coords) >= 2 else LineString()

    union, alt, az, bbox = shadow_union_for_geom(
        line,
        query_datetime,
        shadow_map=shadow_map,
        buildings_only=buildings_only,
        bbox_buffer_m=bbox_buffer_m,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )

    line_metric = reproject_geoms([line])[0]
    buildings_union = buildings_union_metric_for_bbox(shadow_map, bbox)
    raw_segments = _line_segments_metric(line_metric, union, buildings_union)

    segments_out = []
    shadow_len = 0.0
    building_len = 0.0
    sun_len = 0.0
    for seg in raw_segments:
        geom_wgs = reproject_geoms(
            [seg["geometry_metric"]],
            source_crs=shadow_map.metric_crs,
            target_crs=shadow_map.source_crs,
        )[0]
        kind = seg["kind"]
        if kind == "shadow":
            shadow_len += seg["length_m"]
        elif kind == "building":
            building_len += seg["length_m"]
        else:
            sun_len += seg["length_m"]
        segments_out.append({
            "kind": kind,
            "shaded": kind == "shadow",
            "length_m": seg["length_m"],
            "geometry": mapping(geom_wgs),
        })

    total = float(line_metric.length)
    outdoor = max(total - building_len, 0.0)
    return {
        "total_length_m": total,
        "building_length_m": building_len,
        "shadow_length_m": shadow_len,
        "sun_length_m": sun_len,
        "shadow_ratio": (shadow_len / outdoor if outdoor else 0.0),
        "altitude_deg": alt,
        "azimuth_deg": az,
        "bbox": bbox,
        "segments": segments_out,
    }


def _polygon_regions_metric(
    poly_metric: BaseGeometry,
    shadow_union_metric: BaseGeometry | None,
    buildings_union_metric: BaseGeometry | None,
) -> list[dict]:
    """Split a polygon into ``building`` / ``shadow`` / ``sun`` regions.

    Building coverage wins over cast shadow (same priority as line segments).
    """
    from shapely.geometry import GeometryCollection

    empty = GeometryCollection()
    regions: list[dict] = []

    building_part = empty
    remainder = poly_metric
    if buildings_union_metric is not None and not buildings_union_metric.is_empty:
        building_part = poly_metric.intersection(buildings_union_metric)
        remainder = poly_metric.difference(buildings_union_metric)

    if building_part is not None and not building_part.is_empty:
        regions.append({"kind": "building", "geometry_metric": building_part})

    if remainder is None or remainder.is_empty:
        return regions

    if shadow_union_metric is None or shadow_union_metric.is_empty:
        regions.append({"kind": "sun", "geometry_metric": remainder})
        return regions

    shadow_part = remainder.intersection(shadow_union_metric)
    sun_part = remainder.difference(shadow_union_metric)
    if shadow_part is not None and not shadow_part.is_empty:
        regions.append({"kind": "shadow", "geometry_metric": shadow_part})
    if sun_part is not None and not sun_part.is_empty:
        regions.append({"kind": "sun", "geometry_metric": sun_part})
    return regions


def analyze_polygon(
    polygon: BaseGeometry,
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap | None = None,
    buildings_only: bool = True,
    bbox_buffer_m: float = DEFAULT_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> dict:
    """Split a polygon into building / shadow / sun regions at ``query_datetime``.

    Building footprint intersection takes priority over cast shadow. Outdoor
    ``shadow_ratio`` is ``shadow_area / (total - building)``.

    Returns
    -------
    dict
        Area stats plus ``regions`` (each with ``kind``, ``area_m2``, WGS84
        ``geometry``). ``intersection`` remains the outdoor shadow region
        GeoJSON for backward compatibility with map overlays.
    """
    from shapely.geometry import GeometryCollection

    shadow_map = shadow_map or ShadowMap()
    union, alt, az, bbox = shadow_union_for_geom(
        polygon,
        query_datetime,
        shadow_map=shadow_map,
        buildings_only=buildings_only,
        bbox_buffer_m=bbox_buffer_m,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )

    poly_metric = reproject_geoms([polygon])[0]
    total_area = float(poly_metric.area)
    buildings_union = buildings_union_metric_for_bbox(shadow_map, bbox)
    raw_regions = _polygon_regions_metric(poly_metric, union, buildings_union)

    regions_out = []
    building_area = 0.0
    shadow_area = 0.0
    sun_area = 0.0
    shadow_geom = GeometryCollection()
    for reg in raw_regions:
        geom_wgs = reproject_geoms(
            [reg["geometry_metric"]],
            source_crs=shadow_map.metric_crs,
            target_crs=shadow_map.source_crs,
        )[0]
        area = float(reg["geometry_metric"].area)
        kind = reg["kind"]
        if kind == "building":
            building_area += area
        elif kind == "shadow":
            shadow_area += area
            shadow_geom = reg["geometry_metric"]
        else:
            sun_area += area
        regions_out.append({
            "kind": kind,
            "area_m2": area,
            "geometry": mapping(geom_wgs),
        })

    outdoor = max(total_area - building_area, 0.0)
    intersection_wgs = reproject_geoms(
        [shadow_geom],
        source_crs=shadow_map.metric_crs,
        target_crs=shadow_map.source_crs,
    )[0]

    return {
        "total_area_m2": total_area,
        "building_area_m2": building_area,
        "shadow_area_m2": shadow_area,
        "sun_area_m2": sun_area,
        "shadow_ratio": (shadow_area / outdoor if outdoor else 0.0),
        "altitude_deg": alt,
        "azimuth_deg": az,
        "bbox": bbox,
        "regions": regions_out,
        "intersection": mapping(intersection_wgs),
    }


def export_shadow_polygon(
    bbox: tuple[float, float, float, float],
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap | None = None,
    buildings_only: bool = True,
    lon: float | None = None,
    lat: float | None = None,
    simplify_m: float = 0.0,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
) -> dict:
    """Export shadow union GeoJSON for a required WGS84 bbox.

    Parameters
    ----------
    bbox :
        ``(minx, miny, maxx, maxy)`` in WGS84 - required (no city-wide export).
    simplify_m :
        Optional metric Douglas-Peucker tolerance before reprojecting to WGS84.
    """
    from shapely.geometry import box

    shadow_map = shadow_map or ShadowMap()
    minx, miny, maxx, maxy = bbox
    if maxx <= minx or maxy <= miny:
        raise ValueError("bbox must have positive width and height")

    if lon is None:
        lon = (minx + maxx) / 2.0
    if lat is None:
        lat = (miny + maxy) / 2.0

    altitude, azimuth = resolve_sun(
        query_datetime,
        lon,
        lat,
        altitude_deg=altitude_deg,
        azimuth_deg=azimuth_deg,
    )
    if altitude < ALT_MIN:
        from shapely.geometry import GeometryCollection

        return {
            "altitude_deg": altitude,
            "azimuth_deg": azimuth,
            "bbox": bbox,
            "geometry": mapping(GeometryCollection()),
        }

    alt_key, az_key = round_sun_position(altitude, azimuth)
    union = shadow_map.get_shadow_union_metric(
        az_key, alt_key, bbox, buildings_only=buildings_only
    )

    if union is None or union.is_empty:
        from shapely.geometry import GeometryCollection

        geom_wgs = GeometryCollection()
    else:
        # Clip to bbox in metric space for a clean map overlay.
        bbox_metric = reproject_geoms([box(*bbox)])[0]
        clipped = union.intersection(bbox_metric)
        if simplify_m > 0:
            clipped = clipped.simplify(simplify_m, preserve_topology=True)
        geom_wgs = reproject_geoms(
            [clipped],
            source_crs=shadow_map.metric_crs,
            target_crs=shadow_map.source_crs,
        )[0]

    return {
        "altitude_deg": altitude,
        "azimuth_deg": azimuth,
        "bbox": bbox,
        "geometry": mapping(geom_wgs),
    }


def analyze_route_lines(
    lines: list[LineString],
    query_datetime: datetime,
    *,
    shadow_map: ShadowMap | None = None,
    buildings_only: bool = True,
    bbox_buffer_m: float = DEFAULT_BBOX_BUFFER_M,
    altitude_deg: float | None = None,
    azimuth_deg: float | None = None,
    mode: Literal["static", "dynamic"] = "static",
    walk_speed_kph: float = WALK_SPEED_KPH_DEFAULT,
) -> dict:
    """Shadow stats for a sequence of edge LineStrings (WGS84).

    ``mode=static`` uses one sun position for the whole route.
    ``mode=dynamic`` advances evaluation time along edges at ``walk_speed_kph``
    from ``query_datetime`` (departure).
    """
    from shapely.geometry import GeometryCollection

    if mode not in {"static", "dynamic"}:
        raise ValueError("mode must be 'static' or 'dynamic'")
    if walk_speed_kph <= 0:
        raise ValueError("walk_speed_kph must be > 0")

    shadow_map = shadow_map or ShadowMap()
    query_datetime = ensure_utc(query_datetime)
    if not lines:
        return {
            "total_length_m": 0.0,
            "building_length_m": 0.0,
            "shadow_length_m": 0.0,
            "shadow_ratio": 0.0,
            "altitude_deg": 0.0,
            "azimuth_deg": 0.0,
            "mode": mode,
            "bbox": (0.0, 0.0, 0.0, 0.0),
            "edges": [],
        }

    collection = GeometryCollection(lines)
    route = MultiLineString(lines)
    route_geom = route if not route.is_empty else collection
    route_bbox = bbox_with_buffer(route_geom, bbox_buffer_m)
    buildings_union = buildings_union_metric_for_bbox(shadow_map, route_bbox)

    walk_speed_mps = walk_speed_kph * 1000 / 3600
    edges_out = []
    total_len = 0.0
    shadow_len = 0.0
    building_len = 0.0
    cumulative_s = 0.0
    previous_sun_key = None
    previous_union = None
    summary_alt = 0.0
    summary_az = 0.0

    static_union = None
    if mode == "static":
        static_union, summary_alt, summary_az, _ = shadow_union_for_geom(
            route_geom,
            query_datetime,
            shadow_map=shadow_map,
            buildings_only=buildings_only,
            bbox_buffer_m=bbox_buffer_m,
            altitude_deg=altitude_deg,
            azimuth_deg=azimuth_deg,
        )

    for line in lines:
        line_metric = reproject_geoms([line])[0]
        length = float(line_metric.length)
        eval_time = query_datetime + (
            timedelta(seconds=cumulative_s) if mode == "dynamic" else timedelta(0)
        )

        if mode == "static":
            alt, az = summary_alt, summary_az
            union = static_union
        else:
            mid = line.interpolate(0.5, normalized=True)
            alt, az = resolve_sun(
                eval_time,
                mid.x,
                mid.y,
                altitude_deg=altitude_deg,
                azimuth_deg=azimuth_deg,
            )
            if not edges_out:
                summary_alt, summary_az = alt, az
            union = None
            if alt >= ALT_MIN:
                alt_key, az_key = round_sun_position(alt, az)
                sun_key = (az_key, alt_key)
                if sun_key != previous_sun_key:
                    edge_bbox = bbox_with_buffer(line, bbox_buffer_m)
                    previous_union = shadow_map.get_shadow_union_metric(
                        az_key, alt_key, edge_bbox, buildings_only=buildings_only
                    )
                    previous_sun_key = sun_key
                union = previous_union

        segs = _line_segments_metric(line_metric, union, buildings_union)
        seg_out = []
        edge_shadow = 0.0
        edge_building = 0.0
        for seg in segs:
            geom_wgs = reproject_geoms(
                [seg["geometry_metric"]],
                source_crs=shadow_map.metric_crs,
                target_crs=shadow_map.source_crs,
            )[0]
            if seg["kind"] == "shadow":
                edge_shadow += seg["length_m"]
            elif seg["kind"] == "building":
                edge_building += seg["length_m"]
            seg_out.append({
                "kind": seg["kind"],
                "shaded": seg["kind"] == "shadow",
                "length_m": seg["length_m"],
                "geometry": mapping(geom_wgs),
            })
        outdoor = max(length - edge_building, 0.0)
        total_len += length
        shadow_len += edge_shadow
        building_len += edge_building
        edges_out.append({
            "length_m": length,
            "building_length_m": edge_building,
            "shadow_length_m": edge_shadow,
            "shadow_ratio": (edge_shadow / outdoor if outdoor else 0.0),
            "altitude_deg": alt,
            "azimuth_deg": az,
            "eval_datetime": eval_time.isoformat(),
            "segments": seg_out,
            "geometry": mapping(line),
        })
        cumulative_s += length / walk_speed_mps

    outdoor_total = max(total_len - building_len, 0.0)
    return {
        "total_length_m": total_len,
        "building_length_m": building_len,
        "shadow_length_m": shadow_len,
        "shadow_ratio": (shadow_len / outdoor_total if outdoor_total else 0.0),
        "altitude_deg": summary_alt,
        "azimuth_deg": summary_az,
        "mode": mode,
        "walk_speed_kph": walk_speed_kph,
        "bbox": route_bbox,
        "edges": edges_out,
    }
