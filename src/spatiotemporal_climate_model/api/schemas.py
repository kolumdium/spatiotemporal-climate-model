"""Pydantic request/response models for the shadow API."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, model_validator


class SunOverride(BaseModel):
    """Optional fixed sun angles (skips ephemeris; useful for tests)."""

    altitude_deg: float | None = Field(
        default=None,
        description="Solar altitude in degrees above the horizon",
    )
    azimuth_deg: float | None = Field(
        default=None,
        description="Solar azimuth in degrees (must be paired with altitude_deg)",
    )

    @model_validator(mode="after")
    def both_or_neither(self) -> SunOverride:
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class ShadowOptions(BaseModel):
    """Shared sun/shadow query options for coverage and routing endpoints."""

    datetime: Annotated[
        datetime,
        Field(description="Evaluation time; naive values are treated as UTC"),
    ]
    buildings_only: bool = Field(
        default=True,
        description="If true, ignore tree canopy and use building shadows only",
    )
    bbox_buffer_m: float = Field(
        default=50.0,
        ge=0.0,
        description="Metres of padding around the query bbox when loading footprints",
    )
    altitude_deg: float | None = Field(
        default=None,
        description="Optional fixed solar altitude (degrees); set with azimuth_deg",
    )
    azimuth_deg: float | None = Field(
        default=None,
        description="Optional fixed solar azimuth (degrees); set with altitude_deg",
    )

    @model_validator(mode="after")
    def both_or_neither(self) -> ShadowOptions:
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class LineShadowRequest(ShadowOptions):
    """Request body for ``POST /v1/shadow/line``."""

    geometry: dict[str, Any] = Field(
        description="GeoJSON LineString or MultiLineString (WGS84 lon/lat)"
    )


class PolygonShadowRequest(ShadowOptions):
    """Request body for ``POST /v1/shadow/polygon``."""

    geometry: dict[str, Any] = Field(
        description="GeoJSON Polygon or MultiPolygon (WGS84 lon/lat)"
    )


class RouteShadowRequest(ShadowOptions):
    """Request body for ``POST /v1/shadow/route`` (precomputed path geometry)."""

    geometry: dict[str, Any] = Field(
        description="GeoJSON MultiLineString or LineString (WGS84 lon/lat)"
    )


class ShadowExportRequest(BaseModel):
    """Request body for ``POST /v1/shadow/polygon-export``."""

    bbox: tuple[float, float, float, float] = Field(
        description="Required WGS84 bounding box: (min_lon, min_lat, max_lon, max_lat)",
    )
    datetime: Annotated[
        datetime,
        Field(description="Evaluation time; naive values are treated as UTC"),
    ]
    buildings_only: bool = Field(
        default=True,
        description="If true, ignore tree canopy and use building shadows only",
    )
    simplify_m: float = Field(
        default=0.0,
        ge=0.0,
        description="Optional Douglas-Peucker tolerance in metres before WGS84 export",
    )
    altitude_deg: float | None = Field(
        default=None,
        description="Optional fixed solar altitude (degrees); set with azimuth_deg",
    )
    azimuth_deg: float | None = Field(
        default=None,
        description="Optional fixed solar azimuth (degrees); set with altitude_deg",
    )

    @model_validator(mode="after")
    def validate_bbox_and_sun(self) -> ShadowExportRequest:
        minx, miny, maxx, maxy = self.bbox
        if maxx <= minx or maxy <= miny:
            raise ValueError("bbox must have positive width and height")
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class LatLon(BaseModel):
    """WGS84 point used as a route origin or destination."""

    lat: float = Field(description="Latitude in degrees")
    lon: float = Field(description="Longitude in degrees")


class RouteRequest(ShadowOptions):
    """Request body for ``POST /v1/route/shortest``."""

    origin: LatLon = Field(
        description="Walk start; snapped to the nearest network node"
    )
    destination: LatLon = Field(
        description="Walk end; snapped to the nearest network node",
    )
    mode: Literal["static", "dynamic"] = Field(
        default="static",
        description=(
            "static: one sun position for the whole graph; "
            "dynamic: advance sun along the walk at walking speed"
        ),
    )
    network: Literal["fixture", "osm"] = Field(
        default="fixture",
        description="fixture: bundled demo city graph; osm: live OpenStreetMap walk graph",
    )
    alpha: float = Field(
        default=1.0,
        ge=1.0,
        description="CoolWalks sun penalty (>=1); 1.0 is length-equivalent",
    )


class CoolWalksRequest(RouteRequest):
    """Request body for ``POST /v1/route/coolwalks``."""

    alpha: float = Field(
        default=2.0,
        ge=1.0,
        description=(
            "Sun exposure penalty in edge cost shade_len + alpha * sun_len; "
            "larger values prefer longer shaded detours (default 2.0)"
        ),
    )
