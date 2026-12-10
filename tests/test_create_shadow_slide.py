"""Tests for day-position sampling and create_shadow_slide smoke."""

from datetime import datetime, timezone

import pytest

from spatiotemporal_climate_model.shadow_map.config import ALT_MIN
from spatiotemporal_climate_model.shadow_map.create_shadow_slide_visualization import (
    compute_day_positions,
    create_shadow_slide,
    deg,
)


def test_deg_converts_radians():
    assert deg(0.0) == 0.0
    assert deg(3.141592653589793) == pytest.approx(180.0, abs=1e-6)


def test_compute_day_positions_filters_low_altitude():
    # Magdeburg midwinter night → empty; summer midday window → some samples.
    night_start = datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)
    night_end = datetime(2026, 12, 21, 3, 0, tzinfo=timezone.utc)
    assert compute_day_positions(night_start, night_end, step_minutes=30) == []

    day_start = datetime(2026, 6, 21, 8, 0, tzinfo=timezone.utc)
    day_end = datetime(2026, 6, 21, 16, 0, tzinfo=timezone.utc)
    positions = compute_day_positions(day_start, day_end, step_minutes=60)
    assert positions
    assert all(p["alt_raw"] >= ALT_MIN for p in positions)
    assert all(
        {"time", "az_key", "alt_key", "az_raw", "alt_raw"} <= p.keys()
        for p in positions
    )


def test_create_shadow_slide_writes_gif(buildings_gdf, tmp_path):
    positions = [
        {
            "time": "2026-06-21 12:00",
            "az_raw": 180.0,
            "alt_raw": 45.0,
            "az_key": 180,
            "alt_key": 45,
        },
        {
            "time": "2026-06-21 13:00",
            "az_raw": 200.0,
            "alt_raw": 40.0,
            "az_key": 200,
            "alt_key": 40,
        },
    ]
    out = tmp_path / "slide.gif"
    create_shadow_slide(
        buildings_gdf,
        positions,
        str(out),
        interval_ms=200,
        figsize=(4, 4),
    )
    assert out.exists()
    assert out.stat().st_size > 0
