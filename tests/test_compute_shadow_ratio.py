from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from shapely.geometry import LineString

from spatiotemporal_climate_model.shadow_map import compute_shadow_ratio


def _fake_edges():
    # Short edges near Magdeburg fixture cluster (lon, lat).
    g1 = LineString([(11.6457, 52.13895), (11.6459, 52.13895)])
    g2 = LineString([(11.6459, 52.13895), (11.6461, 52.13895)])
    return None, [
        {
            "u": 1,
            "v": 2,
            "geometry": g1,
            "length_m": 10.0,
            "travel_time_s": 7.2,
        },
        {
            "u": 2,
            "v": 3,
            "geometry": g2,
            "length_m": 10.0,
            "travel_time_s": 7.2,
        },
    ]


_EXPECTED_EDGE_FIELDS = {
    "length_m",
    "shadow_ratio",
    "altitude_deg",
    "azimuth_deg",
    "eval_datetime",
}


def test_compute_static_shadow_with_mocked_route(shadow_map):
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    start = {"lat": 52.139, "lon": 11.646}
    end = {"lat": 52.139, "lon": 11.647}

    with patch.object(
        compute_shadow_ratio,
        "get_route_edges",
        side_effect=lambda *a, **k: _fake_edges(),
    ):
        result = compute_shadow_ratio.compute_static_shadow(
            start, end, query_dt, shadow_map=shadow_map
        )

    assert len(result["edges"]) == 2
    assert set(result["edges"][0].keys()) == _EXPECTED_EDGE_FIELDS
    assert 0.0 <= result["overall_shadow_ratio"] <= 1.0
    assert all(e["eval_datetime"] == query_dt.isoformat() for e in result["edges"])


def test_compute_static_shadow_accepts_bbox_buffer(shadow_map):
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    start = {"lat": 52.139, "lon": 11.646}
    end = {"lat": 52.139, "lon": 11.647}

    with patch.object(
        compute_shadow_ratio,
        "get_route_edges",
        side_effect=lambda *a, **k: _fake_edges(),
    ):
        result = compute_shadow_ratio.compute_static_shadow(
            start,
            end,
            query_dt,
            shadow_map=shadow_map,
            bbox_buffer_m=500.0,
        )

    assert len(result["edges"]) == 2
    assert 0.0 <= result["overall_shadow_ratio"] <= 1.0


def test_compute_dynamic_shadow_timestamps_nondecreasing(shadow_map):
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    start = {"lat": 52.139, "lon": 11.646}
    end = {"lat": 52.139, "lon": 11.647}

    with patch.object(
        compute_shadow_ratio,
        "get_route_edges",
        side_effect=lambda *a, **k: _fake_edges(),
    ):
        result = compute_shadow_ratio.compute_dynamic_shadow(
            start, end, query_dt, shadow_map=shadow_map
        )

    assert len(result["edges"]) == 2
    times = [datetime.fromisoformat(e["eval_datetime"]) for e in result["edges"]]
    assert times == sorted(times)
    assert times[1] > times[0]


def test_compute_dynamic_reuses_union_per_sun_key(shadow_map):
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    start = {"lat": 52.139, "lon": 11.646}
    end = {"lat": 52.139, "lon": 11.647}

    call_count = {"n": 0}
    original = shadow_map.get_shadow_union_metric

    def counting_wrapper(*args, **kwargs):
        call_count["n"] += 1
        return original(*args, **kwargs)

    shadow_map.get_shadow_union_metric = counting_wrapper

    with patch.object(
        compute_shadow_ratio,
        "get_route_edges",
        side_effect=lambda *a, **k: _fake_edges(),
    ):
        result = compute_shadow_ratio.compute_dynamic_shadow(
            start, end, query_dt, shadow_map=shadow_map
        )

    assert call_count["n"] <= len(result["edges"])


def test_static_raises_when_no_route(shadow_map):
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    with (
        patch.object(compute_shadow_ratio, "get_route_edges", return_value=(None, [])),
        pytest.raises(ValueError, match="No route found"),
    ):
        compute_shadow_ratio.compute_static_shadow(
            {"lat": 52.13, "lon": 11.64},
            {"lat": 52.14, "lon": 11.65},
            query_dt,
            shadow_map=shadow_map,
        )
