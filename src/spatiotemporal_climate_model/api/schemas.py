"""Pydantic request/response models for the shadow API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class SunOverride(BaseModel):
    """Optional fixed sun angles (skips ephemeris; useful for tests)."""

    altitude_deg: float | None = None
    azimuth_deg: float | None = None

    @model_validator(mode="after")
    def both_or_neither(self) -> SunOverride:
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class ShadowOptions(BaseModel):
    datetime: datetime
    buildings_only: bool = True
    bbox_buffer_m: float = Field(default=50.0, ge=0.0)
    altitude_deg: float | None = None
    azimuth_deg: float | None = None

    @model_validator(mode="after")
    def both_or_neither(self) -> ShadowOptions:
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class LineShadowRequest(ShadowOptions):
    geometry: dict[str, Any] = Field(
        description="GeoJSON LineString or MultiLineString (WGS84)"
    )


class PolygonShadowRequest(ShadowOptions):
    geometry: dict[str, Any] = Field(
        description="GeoJSON Polygon or MultiPolygon (WGS84)"
    )


class RouteShadowRequest(ShadowOptions):
    geometry: dict[str, Any] = Field(
        description="GeoJSON MultiLineString or LineString (WGS84)"
    )


class ShadowExportRequest(BaseModel):
    bbox: tuple[float, float, float, float] = Field(
        description="(min_lon, min_lat, max_lon, max_lat) required"
    )
    datetime: datetime
    buildings_only: bool = True
    simplify_m: float = Field(default=0.0, ge=0.0)
    altitude_deg: float | None = None
    azimuth_deg: float | None = None

    @model_validator(mode="after")
    def validate_bbox_and_sun(self) -> ShadowExportRequest:
        minx, miny, maxx, maxy = self.bbox
        if maxx <= minx or maxy <= miny:
            raise ValueError("bbox must have positive width and height")
        if (self.altitude_deg is None) ^ (self.azimuth_deg is None):
            raise ValueError("altitude_deg and azimuth_deg must be set together")
        return self


class LatLon(BaseModel):
    lat: float
    lon: float


class RouteRequest(ShadowOptions):
    origin: LatLon
    destination: LatLon
    mode: Literal["static", "dynamic"] = "static"
    network: Literal["fixture", "osm"] = "fixture"
    alpha: float = Field(default=1.0, ge=1.0)


class CoolWalksRequest(RouteRequest):
    alpha: float = Field(default=2.0, ge=1.0)
