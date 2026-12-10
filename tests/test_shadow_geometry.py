import math

import geopandas as gpd
import pytest
import shapely
from shapely.geometry import LineString, Point

from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS, SOURCE_CRS
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_gdf
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow
from tests.sun_positions import (
    ALL_SUN_POSITIONS,
    ANALYTIC_CARDINALS,
    MAGDEBURG_SEASONAL,
    SHADOW_BEARING_DEG,
)


def _coverage(geom) -> float:
    """Topological coverage area (multipart shadows may overlap internally)."""
    if geom is None or geom.is_empty:
        return 0.0
    parts = shapely.get_parts(geom)
    return float(shapely.union_all(parts).area) if len(parts) else 0.0


def _coverage_geom(geom):
    """Return a single geometry covering the same area as geom (never None)."""
    if geom is None or geom.is_empty:
        return shapely.GeometryCollection()
    parts = shapely.get_parts(geom)
    return shapely.union_all(parts) if len(parts) else geom


def test_calculate_shadow_empty_input():
    empty = gpd.GeoDataFrame(
        columns=["building_id", "height", "geometry"],
        geometry="geometry",
        crs=SOURCE_CRS,
    )
    result = calculate_shadow(empty, az_deg=90, alt_deg=45, id_col="building_id")
    assert result.empty


@pytest.mark.parametrize(
    "label", ["square", "triangle", "circle", "cylinder", "irregular"]
)
@pytest.mark.parametrize(
    "name,az,alt", ALL_SUN_POSITIONS, ids=[p[0] for p in ALL_SUN_POSITIONS]
)
def test_shadow_covers_footprint_and_grows(buildings_gdf, label, name, az, alt):
    feature = buildings_gdf[buildings_gdf["label"] == label]
    shadow = calculate_shadow(feature, az_deg=az, alt_deg=alt, id_col="building_id")
    assert len(shadow) == 1

    feature_m = reproject_gdf(feature, LOCAL_METRIC_CRS)
    shadow_m = reproject_gdf(shadow, LOCAL_METRIC_CRS)
    foot = feature_m.geometry.iloc[0]
    sh = _coverage_geom(shadow_m.geometry.iloc[0])

    assert _coverage(sh) > foot.area
    # Footprint should lie inside (or nearly inside) its shadow.
    assert foot.difference(sh).area / foot.area < 1e-3


@pytest.mark.parametrize(
    "name,az,alt", ANALYTIC_CARDINALS, ids=[p[0] for p in ANALYTIC_CARDINALS]
)
def test_square_shadow_offset_length_at_45deg(square_building, name, az, alt):
    """At alt=45°, ground offset equals building height along the anti-sun bearing."""
    height = float(square_building["height"].iloc[0])
    shadow = calculate_shadow(
        square_building, az_deg=az, alt_deg=alt, id_col="building_id"
    )

    foot_m = reproject_gdf(square_building, LOCAL_METRIC_CRS).geometry.iloc[0]
    shadow_m = _coverage_geom(reproject_gdf(shadow, LOCAL_METRIC_CRS).geometry.iloc[0])
    cast = shadow_m.difference(foot_m)
    assert not cast.is_empty

    dx = cast.centroid.x - foot_m.centroid.x
    dy = cast.centroid.y - foot_m.centroid.y
    bearing = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    expected = SHADOW_BEARING_DEG[az]
    # Allow generous tolerance: cast region centroid is not exactly at tip.
    angle_err = min(abs(bearing - expected), 360 - abs(bearing - expected))
    assert angle_err < 25

    # Tip of the translated footprint is height metres opposite the sun.
    scale = 1.0 / math.tan(math.radians(alt))
    expected_len = height * scale
    tip = Point(
        foot_m.centroid.x - math.sin(math.radians(az)) * expected_len,
        foot_m.centroid.y - math.cos(math.radians(az)) * expected_len,
    )
    assert shadow_m.buffer(0.5).contains(tip)


@pytest.mark.parametrize(
    "label", ["square", "triangle", "circle", "cylinder", "irregular"]
)
def test_low_altitude_shadow_longer_than_summer_max(buildings_gdf, label):
    feature = buildings_gdf[buildings_gdf["label"] == label]
    high = calculate_shadow(feature, az_deg=180, alt_deg=61, id_col="building_id")
    low = calculate_shadow(feature, az_deg=180, alt_deg=4, id_col="building_id")

    high_m = reproject_gdf(high, LOCAL_METRIC_CRS).geometry.iloc[0]
    low_m = reproject_gdf(low, LOCAL_METRIC_CRS).geometry.iloc[0]
    assert _coverage(low_m) > _coverage(high_m) * 2


def test_cylinder_casts_longer_shadow_than_circle(buildings_gdf):
    circle = buildings_gdf[buildings_gdf["label"] == "circle"]
    cylinder = buildings_gdf[buildings_gdf["label"] == "cylinder"]
    az, alt = 90, 45

    circle_s = reproject_gdf(
        calculate_shadow(circle, az, alt, id_col="building_id"), LOCAL_METRIC_CRS
    )
    cylinder_s = reproject_gdf(
        calculate_shadow(cylinder, az, alt, id_col="building_id"), LOCAL_METRIC_CRS
    )
    assert _coverage(cylinder_s.geometry.iloc[0]) > _coverage(circle_s.geometry.iloc[0])


def test_tree_id_col_path(trees_gdf):
    shadow = calculate_shadow(trees_gdf, az_deg=180, alt_deg=30, id_col="tree_id")
    assert len(shadow) == len(trees_gdf)
    assert "tree_id" in shadow.columns
    assert shadow["tree_id"].iloc[0] == trees_gdf["tree_id"].iloc[0]
    assert _coverage(shadow.geometry.iloc[0]) > 0


def test_multipart_matches_dissolved_coverage(square_building):
    """Phase 1 gate: skipping per-feature union_all must not change covered area."""
    az, alt = 90, 45
    dissolved = calculate_shadow(
        square_building, az, alt, id_col="building_id", union_parts=True
    )
    multipart = calculate_shadow(
        square_building, az, alt, id_col="building_id", union_parts=False
    )

    dissolved_m = reproject_gdf(dissolved, LOCAL_METRIC_CRS).geometry.union_all()
    multipart_m = reproject_gdf(multipart, LOCAL_METRIC_CRS).geometry.union_all()
    # Multipart may still have internal overlaps until union_all on the series.
    multipart_m = _coverage_geom(multipart_m)

    sym = dissolved_m.symmetric_difference(multipart_m)
    assert sym.area / dissolved_m.area < 1e-6


@pytest.mark.parametrize(
    "name,az,alt", MAGDEBURG_SEASONAL, ids=[p[0] for p in MAGDEBURG_SEASONAL]
)
def test_all_shapes_produce_valid_shadows_for_magdeburg_suns(
    buildings_gdf, name, az, alt
):
    shadow = calculate_shadow(
        buildings_gdf, az_deg=az, alt_deg=alt, id_col="building_id"
    )
    shadow_m = reproject_gdf(shadow, LOCAL_METRIC_CRS)
    assert len(shadow_m) == len(buildings_gdf)
    assert shadow_m.geometry.is_valid.all()
    assert (shadow_m.geometry.area > 0).all()


def test_shadow_ratio_edge_goldens_on_square(square_building, trees_path, tmp_path):
    """Use a square-only building file so neighboring fixture shadows cannot interfere."""
    buildings_only = tmp_path / "square_only.geojson"
    square_building.to_file(buildings_only, driver="GeoJSON")
    shadow_map = ShadowMap(
        shadow_dir=tmp_path / "precomputed",
        buildings_path=buildings_only,
        trees_path=trees_path,
    )

    az, alt = 90, 45
    feature_m = reproject_gdf(square_building, LOCAL_METRIC_CRS)
    foot = feature_m.geometry.iloc[0]
    minx, miny, maxx, maxy = foot.bounds
    height = float(square_building["height"].iloc[0])

    bbox = tuple(square_building.total_bounds)
    pad = 0.001
    bbox = (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad)
    union = shadow_map.get_shadow_union_metric(az, alt, bbox, buildings_only=True)
    assert union is not None

    # Edge fully inside footprint → fully shadowed (footprint is part of shadow).
    inside = LineString([(minx + 1, (miny + maxy) / 2), (maxx - 1, (miny + maxy) / 2)])
    assert shadow_map.shadow_ratio(inside, union) == pytest.approx(1.0, abs=1e-6)

    # Edge east of building (sun east → shadow west) → no coverage.
    outside = LineString([
        (maxx + height + 20, miny),
        (maxx + height + 30, maxy),
    ])
    assert shadow_map.shadow_ratio(outside, union) == pytest.approx(0.0, abs=1e-6)

    assert shadow_map.shadow_ratio(inside, None) == 0.0
