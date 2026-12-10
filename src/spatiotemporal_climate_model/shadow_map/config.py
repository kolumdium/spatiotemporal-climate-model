"""Shadow-map configuration: geographic constants and resolvable data paths.

Data paths default to the package ``data/`` directory (independent of CWD).
Override with environment variables:

- ``SCM_DATA_DIR`` — directory with buildings/trees/sun-grid files
- ``SCM_PRECOMPUTED_SHADOWS_DIR`` — directory for precomputed shadow parquets
  (default: ``./precomputed_shadows`` under the current working directory)
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

# Coordinates Magdeburg and reference year
LAT = 52.13896498167249
LON = 11.645601397328756
YEAR = 2026

# Sun altitudes below this (degrees) are not computed: too low in the horizon
ALT_MIN = 2

# Coordinate reference systems
SOURCE_CRS = "EPSG:4326"  # lon/lat, used for all stored geometry files
LOCAL_METRIC_CRS = "EPSG:25832"  # ETRS89 / UTM 32N, used for length/area math

# Routing defaults
WALK_SPEED_KPH_DEFAULT = 5.0
EDGE_BBOX_BUFFER_M = 50

_PACKAGE_DIR = Path(__file__).resolve().parent
_DEFAULT_DATA_DIR = _PACKAGE_DIR / "data"


@dataclass(frozen=True)
class Settings:
    """Resolved filesystem paths for shadow-map inputs and outputs.

    Attributes
    ----------
    data_dir :
        Directory containing buildings, trees, and sun-grid files.
    precomputed_shadows_dir :
        Directory for ``shadow_az_*_alt_*.parquet`` files.
    """

    data_dir: Path
    precomputed_shadows_dir: Path

    @property
    def buildings_path(self) -> Path:
        """Path to preprocessed building footprints FlatGeobuf."""
        return self.data_dir / "buildings_geometry.fgb"

    @property
    def original_buildings_path(self) -> Path:
        """Path to original (pre-grouping) building footprints FlatGeobuf."""
        return self.data_dir / "buildings_geometry_original.fgb"

    @property
    def trees_path(self) -> Path:
        """Path to preprocessed tree canopy footprints FlatGeobuf."""
        return self.data_dir / "trees_geometry.fgb"

    @property
    def original_trees_path(self) -> Path:
        """Path to original tree inventory FlatGeobuf (points + attributes)."""
        return self.data_dir / "trees_geometry_original.fgb"

    @property
    def merged_buildings_and_trees_path(self) -> Path:
        """Path to concatenated buildings+trees FlatGeobuf."""
        return self.data_dir / "merged_buildings_and_trees.fgb"

    @property
    def sun_position_grid_path(self) -> Path:
        """Path to pickled list of ``(azimuth_deg, altitude_deg)`` grid cells."""
        return self.data_dir / "grid_sun_pos.pkl"


def _path_from_env(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    return Path(raw).expanduser().resolve() if raw else default.resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return path settings from the environment (cached).

    Reads ``SCM_DATA_DIR`` and ``SCM_PRECOMPUTED_SHADOWS_DIR``. Call
    :func:`clear_settings_cache` in tests after changing env vars.

    Returns
    -------
    Settings
        Frozen dataclass of resolved directories and derived file paths.
    """
    return Settings(
        data_dir=_path_from_env("SCM_DATA_DIR", _DEFAULT_DATA_DIR),
        precomputed_shadows_dir=_path_from_env(
            "SCM_PRECOMPUTED_SHADOWS_DIR",
            Path.cwd() / "precomputed_shadows",
        ),
    )


def clear_settings_cache() -> None:
    """Drop cached settings so the next ``get_settings()`` re-reads the environment."""
    get_settings.cache_clear()


# Backward-compatible module-level path names (resolved lazily via __getattr__).
_PATH_ATTRS = {
    "DATA_DIR": "data_dir",
    "PRECOMPUTED_SHADOWS_DIR": "precomputed_shadows_dir",
    "BUILDINGS_PATH": "buildings_path",
    "ORIGINAL_BUILDINGS_PATH": "original_buildings_path",
    "TREES_PATH": "trees_path",
    "ORIGINAL_TREES_PATH": "original_trees_path",
    "MERGED_BUILDINGS_AND_TREES_PATH": "merged_buildings_and_trees_path",
    "SUN_POSITION_GRID_PATH": "sun_position_grid_path",
}


def __getattr__(name: str):
    attr = _PATH_ATTRS.get(name)
    if attr is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(get_settings(), attr)
