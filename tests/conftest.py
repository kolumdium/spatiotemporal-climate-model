from pathlib import Path

import geopandas as gpd
import pytest

from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

FIXTURES_DIR = Path(__file__).parent / "fixtures"
BUILDINGS_FIXTURE = FIXTURES_DIR / "buildings.geojson"
TREES_FIXTURE = FIXTURES_DIR / "trees.geojson"
BUILDINGS_ORIGINAL_FIXTURE = FIXTURES_DIR / "buildings_original.geojson"
TREES_ORIGINAL_FIXTURE = FIXTURES_DIR / "trees_original.geojson"


@pytest.fixture
def buildings_path() -> Path:
    return BUILDINGS_FIXTURE


@pytest.fixture
def trees_path() -> Path:
    return TREES_FIXTURE


@pytest.fixture
def buildings_gdf(buildings_path) -> gpd.GeoDataFrame:
    return gpd.read_file(buildings_path)


@pytest.fixture
def trees_gdf(trees_path) -> gpd.GeoDataFrame:
    return gpd.read_file(trees_path)


@pytest.fixture
def square_building(buildings_gdf) -> gpd.GeoDataFrame:
    return buildings_gdf[buildings_gdf["label"] == "square"].copy()


@pytest.fixture
def shadow_map(buildings_path, trees_path, tmp_path) -> ShadowMap:
    return ShadowMap(
        shadow_dir=tmp_path / "precomputed_shadows",
        buildings_path=buildings_path,
        trees_path=trees_path,
    )
