"""Load or compute cast-shadow coverage and measure edge shadow ratios."""

import os
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from spatiotemporal_climate_model.shadow_map.config import (
    LOCAL_METRIC_CRS,
    SOURCE_CRS,
    get_settings,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import (
    reproject_gdf,
    reproject_geoms,
)
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow


class MissingShadowFileError(Exception):
    """Raised when a required precomputed shadow parquet is missing."""

    pass


class ShadowMap:
    """Facade over precomputed and on-the-fly cast-shadow geometries.

    Prefer precomputed building shadow parquets when they fully cover the
    requested bbox; otherwise compute from building footprints. Tree shadows
    are always computed on the fly.

    Parameters
    ----------
    shadow_dir :
        Directory of ``shadow_az_{az}_alt_{alt}.parquet`` files. Defaults to
        :attr:`Settings.precomputed_shadows_dir`.
    buildings_path :
        FlatGeobuf of building footprints. Defaults to settings.
    trees_path :
        FlatGeobuf of tree canopy footprints. Defaults to settings.
    metric_crs :
        Projected CRS used for length/intersection math
        (default ``EPSG:25832``).
    source_crs :
        Geographic CRS of stored geometry (default ``EPSG:4326``).
    """

    def __init__(
        self,
        shadow_dir=None,
        buildings_path=None,
        trees_path=None,
        metric_crs=LOCAL_METRIC_CRS,
        source_crs=SOURCE_CRS,
    ):
        settings = get_settings()
        self.shadow_dir = (
            Path(shadow_dir) if shadow_dir else settings.precomputed_shadows_dir
        )
        self.buildings_path = (
            Path(buildings_path) if buildings_path else settings.buildings_path
        )
        self.trees_path = Path(trees_path) if trees_path else settings.trees_path
        self.metric_crs = metric_crs
        self.source_crs = source_crs

        self._cache: dict = {}  # (az_key, alt_key, bbox, buildings_only) -> metric union geometry

    def get_shadow_union_metric(
        self,
        az_key: int,
        alt_key: int,
        bbox: tuple[float, float, float, float],
        buildings_only: bool = True,  # Considers only geometry of buildings, no trees
    ):
        """Return unified shadow coverage in metric CRS for a bbox and sun cell.

        Results are cached per ``(az_key, alt_key, bbox, buildings_only)``.

        Parameters
        ----------
        az_key :
            Integer solar azimuth grid cell (degrees).
        alt_key :
            Integer solar altitude grid cell (degrees).
        bbox :
            Bounding box in ``source_crs`` as
            ``(minx, miny, maxx, maxy)``.
        buildings_only :
            If True (default), only building shadows are included. If False,
            tree canopy shadows are unioned in as well.

        Returns
        -------
        shapely.geometry.base.BaseGeometry or None
            Single geometry of all shadow coverage intersecting the bbox in
            ``metric_crs``, or ``None`` if there is no coverage.
        """
        cache_key = (az_key, alt_key, bbox, buildings_only)
        if cache_key in self._cache:
            return self._cache[cache_key]

        building_shadows = self._get_building_shadows_metric(az_key, alt_key, bbox)
        pieces = [building_shadows] if building_shadows is not None else []

        if not buildings_only:
            tree_shadows = self._get_tree_shadows_metric(az_key, alt_key, bbox)
            if tree_shadows is not None:
                pieces.append(tree_shadows)

        union = self._union_within_bbox(pieces, bbox)
        self._cache[cache_key] = union
        return union

    def shadow_ratio(self, edge_geom_metric, union_metric) -> float:
        """Fraction of an edge length that intersects shadow coverage.

        Parameters
        ----------
        edge_geom_metric :
            Edge LineString (or MultiLineString) already in ``metric_crs``.
        union_metric :
            Unified shadow geometry in ``metric_crs``, or ``None``.

        Returns
        -------
        float
            Shadowed length / total length in ``[0, 1]``. Returns ``0.0`` if
            the edge has zero length or ``union_metric`` is ``None``.
        """
        total_len = edge_geom_metric.length
        if total_len == 0 or union_metric is None:
            return 0.0
        return edge_geom_metric.intersection(union_metric).length / total_len

    def _get_building_shadows_metric(
        self,
        az_key: int,
        alt_key: int,
        bbox: tuple[float, float, float, float],
        id_col="building_id",
    ):
        """Precomputed file if it covers bbox, else compute on the fly from buildings_path."""
        path = self._precomputed_path(az_key, alt_key)
        shadows = None

        if os.path.exists(path):
            precomputed = gpd.read_parquet(path)
            if not precomputed.empty:
                minx, miny, maxx, maxy = precomputed.total_bounds
                if box(minx, miny, maxx, maxy).contains(box(*bbox)):
                    shadows = precomputed

        if shadows is None:
            buildings = gpd.read_file(self.buildings_path, bbox=bbox)
            shadows = calculate_shadow(buildings, az_key, alt_key, id_col=id_col)

        if shadows.empty:
            return None
        return reproject_gdf(shadows, self.metric_crs)

    def _precomputed_path(self, az_key: int, alt_key: int) -> Path:
        return self.shadow_dir / f"shadow_az_{az_key}_alt_{alt_key}.parquet"

    def _get_tree_shadows_metric(
        self, az_key: int, alt_key: int, bbox: tuple[float, float, float, float]
    ):
        """Trees are not precomputed -> always compute on the fly from trees_path."""
        trees = gpd.read_file(self.trees_path, bbox=bbox)
        if trees.empty:
            return None
        shadows = calculate_shadow(trees, az_key, alt_key, id_col="tree_id")
        if shadows.empty:
            return None
        return reproject_gdf(shadows, self.metric_crs)

    def _union_within_bbox(self, shadow_gdfs, bbox: tuple[float, float, float, float]):
        if not shadow_gdfs:
            return None

        bbox_metric = reproject_geoms([box(*bbox)], target_crs=self.metric_crs)[0]

        candidates = []
        for gdf in shadow_gdfs:
            idx = list(gdf.sindex.query(bbox_metric, predicate="intersects"))
            if idx:
                candidates.append(gdf.iloc[idx].geometry)

        if not candidates:
            return None

        return pd.concat(candidates).union_all()
