"""Optional tests against campus LFS datasets. Skipped when data is absent (CI)."""

from datetime import datetime, timezone

import geopandas as gpd
import pandas as pd
import pytest

from spatiotemporal_climate_model.shadow_map import (
    compute_shadow_ratio,
    precompute_shadows,
)
from spatiotemporal_climate_model.shadow_map.config import (
    BUILDINGS_PATH,
    LAT,
    LOCAL_METRIC_CRS,
    LON,
    SOURCE_CRS,
    TREES_PATH,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_gdf
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow

_HAS_BUILDINGS = BUILDINGS_PATH.exists() and BUILDINGS_PATH.stat().st_size > 1000
_HAS_TREES = TREES_PATH.exists() and TREES_PATH.stat().st_size > 1000

pytestmark = pytest.mark.integration

skip_no_buildings = pytest.mark.skipif(
    not _HAS_BUILDINGS, reason=f"No buildings dataset at {BUILDINGS_PATH}"
)
skip_no_trees = pytest.mark.skipif(
    not _HAS_TREES, reason=f"No trees dataset at {TREES_PATH}"
)


def _load_buildings(n=1):
    return gpd.read_file(BUILDINGS_PATH, rows=n)


def _load_trees(n=1):
    return gpd.read_file(TREES_PATH, rows=n)


def bbox_around(gdf, pad_m=20):
    pad_deg = pad_m / 111_000
    minx, miny, maxx, maxy = gdf.total_bounds
    return (minx - pad_deg, miny - pad_deg, maxx + pad_deg, maxy + pad_deg)


@skip_no_buildings
def test_reproject_roundtrip_preserves_shape():
    building = _load_buildings(1)
    metric = reproject_gdf(building, LOCAL_METRIC_CRS)
    roundtrip = reproject_gdf(metric.to_crs(SOURCE_CRS), LOCAL_METRIC_CRS)
    assert roundtrip.geometry.iloc[0].area == pytest.approx(
        metric.geometry.iloc[0].area, rel=1e-6
    )


@skip_no_buildings
def test_calculate_shadow_extends_footprint():
    building = _load_buildings(1)
    shadow = calculate_shadow(building, az_deg=90, alt_deg=45, id_col="building_id")
    assert list(shadow["building_id"]) == list(building["building_id"])
    shadow_metric = reproject_gdf(shadow, LOCAL_METRIC_CRS)
    building_metric = reproject_gdf(building, LOCAL_METRIC_CRS)
    assert shadow_metric.geometry.iloc[0].area > building_metric.geometry.iloc[0].area


@skip_no_buildings
def test_precompute_shadows(tmp_path, monkeypatch):
    monkeypatch.setattr(precompute_shadows, "PRECOMPUTED_SHADOWS_DIR", tmp_path)
    buildings = _load_buildings(5)
    sun_positions = [(90, 45), (180, 30)]
    precompute_shadows.precompute_shadows(buildings, sun_positions, max_workers=1)
    assert len(list(tmp_path.glob("shadow_*.parquet"))) == 2


@skip_no_buildings
def test_shadow_map_computes_on_the_fly_from_real_buildings():
    shadow_map = ShadowMap()
    building = _load_buildings(1)
    bbox = bbox_around(building)
    union = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    assert union is not None
    assert union.area > 0


@skip_no_buildings
@skip_no_trees
def test_shadow_map_buildings_only_false_adds_tree_coverage():
    shadow_map = ShadowMap()
    buildings = _load_buildings(5)
    trees = _load_trees(5)
    bbox = bbox_around(pd.concat([buildings, trees]))

    buildings_only_union = shadow_map.get_shadow_union_metric(
        90, 45, bbox, buildings_only=True
    )
    combined_union = shadow_map.get_shadow_union_metric(
        90, 45, bbox, buildings_only=False
    )
    if buildings_only_union is None:
        pytest.skip("no building shadow coverage in this bbox to compare against")
    assert combined_union.area >= buildings_only_union.area


@skip_no_buildings
def test_shadow_ratio_bounds():
    shadow_map = ShadowMap()
    building = _load_buildings(1)
    bbox = bbox_around(building)
    union = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    building_metric = reproject_gdf(building, LOCAL_METRIC_CRS)
    edge_through_building = building_metric.geometry.iloc[0].boundary
    ratio = shadow_map.shadow_ratio(edge_through_building, union)
    assert 0.0 <= ratio <= 1.0


_EXPECTED_EDGE_FIELDS = {
    "length_m",
    "shadow_ratio",
    "altitude_deg",
    "azimuth_deg",
    "eval_datetime",
}
_ROUTE_START = {"lat": 52.13, "lon": 11.64}
_ROUTE_END = {"lat": 52.14, "lon": 11.65}


@skip_no_buildings
def test_compute_static_shadow_real_route():
    shadow_map = ShadowMap()
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    result = compute_shadow_ratio.compute_static_shadow(
        _ROUTE_START, _ROUTE_END, query_dt, shadow_map=shadow_map
    )
    assert len(result["edges"]) > 0
    assert set(result["edges"][0].keys()) == _EXPECTED_EDGE_FIELDS
    assert 0.0 <= result["overall_shadow_ratio"] <= 1.0


@skip_no_buildings
def test_compute_dynamic_shadow_real_route():
    shadow_map = ShadowMap()
    query_dt = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
    result = compute_shadow_ratio.compute_dynamic_shadow(
        _ROUTE_START, _ROUTE_END, query_dt, shadow_map=shadow_map
    )
    assert len(result["edges"]) > 0
    times = [datetime.fromisoformat(e["eval_datetime"]) for e in result["edges"]]
    assert times == sorted(times)


@skip_no_buildings
def test_sun_position_matches_campus_coords():
    from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
        get_sun_position,
    )

    alt, _az = get_sun_position(
        datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc), LON, LAT
    )
    assert alt > 50
