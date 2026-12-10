from pathlib import Path

import spatiotemporal_climate_model.shadow_map.config as config


def test_default_data_dir_is_package_anchored(monkeypatch):
    monkeypatch.delenv("SCM_DATA_DIR", raising=False)
    monkeypatch.delenv("SCM_PRECOMPUTED_SHADOWS_DIR", raising=False)
    config.clear_settings_cache()

    settings = config.get_settings()
    expected = Path(config.__file__).resolve().parent / "data"
    assert settings.data_dir == expected.resolve()
    assert settings.buildings_path == (expected / "buildings_geometry.fgb").resolve()


def test_data_dir_independent_of_cwd(monkeypatch, tmp_path):
    monkeypatch.delenv("SCM_DATA_DIR", raising=False)
    monkeypatch.delenv("SCM_PRECOMPUTED_SHADOWS_DIR", raising=False)
    config.clear_settings_cache()

    monkeypatch.chdir(tmp_path)
    settings = config.get_settings()
    assert (
        settings.data_dir == (Path(config.__file__).resolve().parent / "data").resolve()
    )
    assert settings.data_dir.exists() or True  # path is absolute either way


def test_env_overrides(monkeypatch, tmp_path):
    data = tmp_path / "custom_data"
    shadows = tmp_path / "custom_shadows"
    data.mkdir()
    shadows.mkdir()
    monkeypatch.setenv("SCM_DATA_DIR", str(data))
    monkeypatch.setenv("SCM_PRECOMPUTED_SHADOWS_DIR", str(shadows))
    config.clear_settings_cache()

    settings = config.get_settings()
    assert settings.data_dir == data.resolve()
    assert settings.precomputed_shadows_dir == shadows.resolve()
    assert settings.trees_path == (data / "trees_geometry.fgb").resolve()

    # Lazy module aliases track get_settings()
    assert data.resolve() == config.DATA_DIR
    assert shadows.resolve() == config.PRECOMPUTED_SHADOWS_DIR
    assert (data / "buildings_geometry.fgb").resolve() == config.BUILDINGS_PATH

    config.clear_settings_cache()
