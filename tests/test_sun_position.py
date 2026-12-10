from datetime import datetime, timezone
from pathlib import Path

from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    build_sun_position_grid,
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.config import LAT, LON


def test_get_and_round_sun_position():
    dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    alt, az = get_sun_position(dt, LON, LAT)
    assert alt > 0
    assert 0 <= az <= 360

    alt_key, az_key = round_sun_position(alt, az)
    assert alt_key == round(alt)
    assert az_key == round(az) % 360


def test_magdeburg_summer_noon_altitude_band():
    dt = datetime(2026, 6, 21, 11, 15, tzinfo=timezone.utc)
    alt, az = get_sun_position(dt, LON, LAT)
    assert 59 <= alt <= 63
    assert 175 <= az <= 185


def test_magdeburg_winter_noon_altitude_band():
    dt = datetime(2026, 12, 21, 11, 12, tzinfo=timezone.utc)
    alt, az = get_sun_position(dt, LON, LAT)
    assert 12 <= alt <= 16
    assert 175 <= az <= 185


def test_build_sun_position_grid_writes_pickle(tmp_path, monkeypatch):
    import spatiotemporal_climate_model.shadow_map.calculate_sun_position as mod

    fake_table = {
        "2026-06-21 12:00": (180.2, 61.1),
        "2026-06-21 12:01": (180.4, 61.0),
        "2026-12-21 11:00": (177.1, 14.2),
    }
    monkeypatch.setattr(mod, "sample_year_positions", lambda *a, **k: fake_table)

    out = tmp_path / "grid_sun_pos.pkl"
    grid = build_sun_position_grid(output_path=out)

    assert out.exists()
    assert (180, 61) in grid
    assert (177, 14) in grid
    assert Path(out).stat().st_size > 0
