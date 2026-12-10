import geopandas as gpd
import pytest
from shapely.geometry import box

from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS, SOURCE_CRS
from spatiotemporal_climate_model.shadow_map.geo_utils import (
    reproject_gdf,
    reproject_geoms,
)


def test_reproject_gdf_roundtrip_preserves_area(buildings_gdf):
    metric = reproject_gdf(buildings_gdf, LOCAL_METRIC_CRS)
    roundtrip = reproject_gdf(metric.to_crs(SOURCE_CRS), LOCAL_METRIC_CRS)
    for a, b in zip(metric.geometry, roundtrip.geometry, strict=True):
        assert b.area == pytest.approx(a.area, rel=1e-6)


def test_reproject_geoms_list():
    poly = box(11.64, 52.13, 11.6401, 52.1301)
    metric = reproject_geoms([poly], source_crs=SOURCE_CRS, target_crs=LOCAL_METRIC_CRS)
    assert len(metric) == 1
    assert metric[0].area > 0


def test_reproject_gdf_sets_crs_when_missing():
    gdf = gpd.GeoDataFrame(
        {"geometry": [box(11.64, 52.13, 11.6401, 52.1301)]},
        geometry="geometry",
        crs=None,
    )
    out = reproject_gdf(gdf, LOCAL_METRIC_CRS)
    assert out.crs is not None
    assert str(out.crs) == LOCAL_METRIC_CRS
