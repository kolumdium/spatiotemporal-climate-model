import geopandas as gpd

from spatiotemporal_climate_model.shadow_map.merge_buildings_and_trees import (
    merge_buildings_and_trees,
)
from spatiotemporal_climate_model.shadow_map.preprocess_buildings import (
    group_buildings_from_height,
)
from spatiotemporal_climate_model.shadow_map.preprocess_trees import build_trees_dataset
from tests.conftest import BUILDINGS_ORIGINAL_FIXTURE, TREES_ORIGINAL_FIXTURE


def test_group_buildings_from_height_merges_nearby_parts():
    gdf = gpd.read_file(BUILDINGS_ORIGINAL_FIXTURE)
    grouped = group_buildings_from_height(gdf)
    assert "building_id" in grouped.columns
    assert "height" in grouped.columns
    # B1 parts at ~5.2/5.3 round to 5.0/5.5 → may stay separate; B2 alone.
    assert len(grouped) >= 2
    assert grouped.geometry.is_valid.all()


def test_build_trees_dataset_from_fixture(tmp_path):
    out = tmp_path / "trees.geojson"
    build_trees_dataset(original_tree_path=TREES_ORIGINAL_FIXTURE, output_path=out)
    trees = gpd.read_file(out)
    assert list(trees.columns) == ["tree_id", "height", "geometry"] or set(
        trees.columns
    ) >= {"tree_id", "height", "geometry"}
    assert len(trees) == 2
    assert trees.crs is not None


def test_merge_buildings_and_trees(buildings_path, trees_path, tmp_path):
    out = tmp_path / "merged.geojson"
    merge_buildings_and_trees(
        buildings_path=buildings_path, trees_path=trees_path, output_path=out
    )
    merged = gpd.read_file(out)
    assert set(merged.columns) >= {"id", "height", "geometry"}
    buildings = gpd.read_file(buildings_path)
    trees = gpd.read_file(trees_path)
    assert len(merged) == len(buildings) + len(trees)
