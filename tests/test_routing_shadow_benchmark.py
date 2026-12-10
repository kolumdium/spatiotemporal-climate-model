"""Routing shadow timing smoke: on-the-fly static route with bbox buffer.

Requires campus buildings LFS data and network access for OSMnx. Skipped
automatically when buildings data is missing.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from spatiotemporal_climate_model.shadow_map import compute_shadow_ratio
from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.compute_shadow_ratio import (
    _bbox_from_edges,
)
from spatiotemporal_climate_model.shadow_map.config import BUILDINGS_PATH, get_settings
from spatiotemporal_climate_model.shadow_map.osm_routing import get_route_edges
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

pytestmark = pytest.mark.integration

_HAS_BUILDINGS = BUILDINGS_PATH.exists() and BUILDINGS_PATH.stat().st_size > 1000

_ROUTE_START = {"lat": 52.13, "lon": 11.64}
_ROUTE_END = {"lat": 52.14, "lon": 11.65}
_QUERY_DT = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
_BUFFER_M = 500.0

skip_no_buildings = pytest.mark.skipif(
    not _HAS_BUILDINGS, reason=f"No buildings dataset at {BUILDINGS_PATH}"
)


@skip_no_buildings
@pytest.mark.benchmark
def test_routing_onthefly_static_shadow_smoke(capsys):
    """On-the-fly static route (+500 m buffer) returns a valid shadow ratio."""
    settings = get_settings()
    alt, az = get_sun_position(_QUERY_DT, _ROUTE_START["lon"], _ROUTE_START["lat"])
    alt_key, az_key = round_sun_position(alt, az)

    _, edges = get_route_edges(
        _ROUTE_START["lat"],
        _ROUTE_START["lon"],
        _ROUTE_END["lat"],
        _ROUTE_END["lon"],
        "walk",
    )
    assert edges, "expected an OSM walk route between test coordinates"
    bbox = _bbox_from_edges(edges, buffer_m=_BUFFER_M)

    sm = ShadowMap(buildings_path=settings.buildings_path)

    def e2e():
        sm._cache.clear()
        return compute_shadow_ratio.compute_static_shadow(
            _ROUTE_START,
            _ROUTE_END,
            _QUERY_DT,
            shadow_map=sm,
            buildings_only=True,
            bbox_buffer_m=_BUFFER_M,
        )

    def union_only():
        sm._cache.clear()
        return sm.get_shadow_union_metric(az_key, alt_key, bbox, True)

    e2e()  # warmup
    t0 = time.perf_counter()
    result = e2e()
    t_e2e = time.perf_counter() - t0

    union_only()
    t0 = time.perf_counter()
    union = union_only()
    t_union = time.perf_counter() - t0

    with capsys.disabled():
        print(
            f"\nrouting shadow smoke (buffer={_BUFFER_M}m, edges={len(edges)}):"
            f"\n  e2e={t_e2e:.3f}s  shadow_union={t_union:.3f}s"
            f"\n  sun az={az_key} alt={alt_key}  "
            f"ratio={result['overall_shadow_ratio']:.4f}"
        )

    assert result["edges"]
    assert result["total_length_m"] > 0
    assert 0.0 <= result["overall_shadow_ratio"] <= 1.0
    assert union is not None


@skip_no_buildings
def test_static_bbox_buffer_expands_coverage():
    """500 m buffer must not break the static route API."""
    settings = get_settings()
    sm = ShadowMap(buildings_path=settings.buildings_path)
    result = compute_shadow_ratio.compute_static_shadow(
        _ROUTE_START,
        _ROUTE_END,
        _QUERY_DT,
        shadow_map=sm,
        buildings_only=True,
        bbox_buffer_m=_BUFFER_M,
    )
    assert len(result["edges"]) > 0
    assert 0.0 <= result["overall_shadow_ratio"] <= 1.0
    assert result["total_length_m"] > 0
