import geopandas as gpd

from spatiotemporal_climate_model.shadow_map import precompute_shadows


def test_precompute_shadows_writes_and_skips(buildings_gdf, tmp_path):
    sun_positions = [(90, 45), (180, 30)]
    precompute_shadows.precompute_shadows(
        buildings_gdf, sun_positions, max_workers=1, output_dir=tmp_path
    )

    for az, alt in sun_positions:
        f = tmp_path / f"shadow_az_{az}_alt_{alt}.parquet"
        assert f.exists()
        gdf = gpd.read_parquet(f)
        assert len(gdf) == len(buildings_gdf)
        assert "building_id" in gdf.columns

    precompute_shadows.precompute_shadows(
        buildings_gdf, sun_positions, max_workers=1, output_dir=tmp_path
    )
    assert len(list(tmp_path.glob("shadow_*.parquet"))) == 2


def test_precompute_shadows_shard(buildings_gdf, tmp_path):
    sun_positions = [(90, 45), (180, 30), (270, 20), (0, 40)]
    precompute_shadows.precompute_shadows(
        buildings_gdf,
        sun_positions,
        max_workers=1,
        output_dir=tmp_path,
        shard_index=0,
        shard_count=2,
    )
    # Indices 0 and 2
    assert (tmp_path / "shadow_az_90_alt_45.parquet").exists()
    assert (tmp_path / "shadow_az_270_alt_20.parquet").exists()
    assert not (tmp_path / "shadow_az_180_alt_30.parquet").exists()
    assert not (tmp_path / "shadow_az_0_alt_40.parquet").exists()
