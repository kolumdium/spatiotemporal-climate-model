import geopandas as gpd

from spatiotemporal_climate_model.shadow_map import precompute_shadows


def test_precompute_shadows_writes_and_skips(buildings_gdf, tmp_path, monkeypatch):
    monkeypatch.setattr(precompute_shadows, "PRECOMPUTED_SHADOWS_DIR", tmp_path)

    sun_positions = [(90, 45), (180, 30)]
    precompute_shadows.precompute_shadows(buildings_gdf, sun_positions, max_workers=1)

    for az, alt in sun_positions:
        f = tmp_path / f"shadow_az_{az}_alt_{alt}.parquet"
        assert f.exists()
        gdf = gpd.read_parquet(f)
        assert len(gdf) == len(buildings_gdf)
        assert "building_id" in gdf.columns

    precompute_shadows.precompute_shadows(buildings_gdf, sun_positions, max_workers=1)
    assert len(list(tmp_path.glob("shadow_*.parquet"))) == 2
