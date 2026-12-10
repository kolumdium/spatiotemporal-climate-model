"""Golden campus walk: OVGU FIN → Wissenschaftshafen vs pre-fork bench.

Pre-fork reference (30 Jun 2026 13:30 Europe/Berlin, buildings only):
~848 m route, ~29.6% in shadow / ~70.4% sun.
"""

from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from spatiotemporal_climate_model.shadow_map import compute_shadow_ratio
from spatiotemporal_climate_model.shadow_map.config import BUILDINGS_PATH, get_settings
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

pytestmark = pytest.mark.integration

_HAS_BUILDINGS = BUILDINGS_PATH.exists() and BUILDINGS_PATH.stat().st_size > 1000

skip_no_buildings = pytest.mark.skipif(
    not _HAS_BUILDINGS, reason=f"No buildings dataset at {BUILDINGS_PATH}"
)

# FIN OVGU Building 29 → Wissenschaftshafen Niels-Bohr-Straße 1
CAMPUS_START = {"lat": 52.13903912415957, "lon": 11.645740367527532}
CAMPUS_END = {"lat": 52.141256491832245, "lon": 11.655018884942024}
CAMPUS_DT_LOCAL = datetime(2026, 6, 30, 13, 30, tzinfo=ZoneInfo("Europe/Berlin"))

_REPO_ROOT = Path(__file__).resolve().parents[1]
_PLOT_SCRIPT = _REPO_ROOT / "scripts" / "plot_campus_route_shadows.py"

# Pre-fork bench targets (allow small OSM / geometry drift).
_BENCH_LENGTH_M = 848.0
_BENCH_SHADOW_RATIO = 0.296


def _load_plot_campus_route():
    """Load ``plot_campus_route`` from the demo script without treating scripts/ as a package."""
    spec = importlib.util.spec_from_file_location(
        "plot_campus_route_shadows", _PLOT_SCRIPT
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load plot script: {_PLOT_SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.plot_campus_route


@skip_no_buildings
def test_campus_route_matches_prefork_shadow_ratio():
    settings = get_settings()
    sm = ShadowMap(buildings_path=settings.buildings_path)
    result = compute_shadow_ratio.compute_static_shadow(
        CAMPUS_START,
        CAMPUS_END,
        CAMPUS_DT_LOCAL,
        shadow_map=sm,
        buildings_only=True,
        bbox_buffer_m=50.0,
    )

    assert result["total_length_m"] == pytest.approx(_BENCH_LENGTH_M, rel=0.05, abs=30)
    assert result["overall_shadow_ratio"] == pytest.approx(
        _BENCH_SHADOW_RATIO, abs=0.02
    )
    assert 0.0 < result["overall_shadow_ratio"] < 1.0
    assert len(result["edges"]) > 0


@skip_no_buildings
def test_campus_route_plot_writes_png(tmp_path):
    plot_campus_route = _load_plot_campus_route()
    out = tmp_path / "campus_route_shadows.png"
    result = plot_campus_route(out, buffer_m=50.0, buildings_only=True)
    assert out.exists()
    assert out.stat().st_size > 1000
    assert result["overall_shadow_ratio"] == pytest.approx(
        _BENCH_SHADOW_RATIO, abs=0.02
    )
