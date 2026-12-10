import geopandas as gpd
from shapely.geometry import LineString

from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_gdf


def _bbox_around(gdf, pad_deg=0.002):
    minx, miny, maxx, maxy = gdf.total_bounds
    return (minx - pad_deg, miny - pad_deg, maxx + pad_deg, maxy + pad_deg)


def test_shadow_map_computes_union_from_fixtures(shadow_map, square_building):
    bbox = _bbox_around(square_building)
    union = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    assert union is not None
    assert union.area > 0


def test_trees_increase_shadow_coverage(shadow_map, buildings_gdf, trees_gdf):
    combined = gpd.GeoDataFrame(
        {"geometry": list(buildings_gdf.geometry) + list(trees_gdf.geometry)},
        geometry="geometry",
        crs=buildings_gdf.crs,
    )
    bbox = _bbox_around(combined)

    buildings_only = shadow_map.get_shadow_union_metric(
        90, 45, bbox, buildings_only=True
    )
    with_trees = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=False)

    assert buildings_only is not None
    assert with_trees is not None
    assert with_trees.area >= buildings_only.area


def test_shadow_map_cache_hit(shadow_map, square_building):
    bbox = _bbox_around(square_building)
    first = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    second = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    assert first is second  # same cached object


def test_empty_bbox_returns_none(shadow_map):
    # Far from Magdeburg fixtures
    bbox = (0.0, 0.0, 0.001, 0.001)
    union = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    assert union is None


def test_shadow_ratio_zero_length_edge(shadow_map, square_building):
    bbox = _bbox_around(square_building)
    union = shadow_map.get_shadow_union_metric(90, 45, bbox, buildings_only=True)
    foot = reproject_gdf(square_building, LOCAL_METRIC_CRS).geometry.iloc[0]
    pt = foot.centroid
    zero = LineString([pt, pt])
    assert shadow_map.shadow_ratio(zero, union) == 0.0
