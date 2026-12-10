"""CRS helpers for shapely geometries and GeoDataFrames."""

import geopandas as gpd

from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS, SOURCE_CRS


def reproject_geoms(geoms, source_crs=SOURCE_CRS, target_crs=LOCAL_METRIC_CRS):
    """Reproject an iterable of shapely geometries.

    Parameters
    ----------
    geoms :
        Iterable of shapely geometries.
    source_crs :
        Source CRS (default :data:`~.config.SOURCE_CRS`, ``EPSG:4326``).
    target_crs :
        Target CRS (default :data:`~.config.LOCAL_METRIC_CRS`, ``EPSG:25832``).

    Returns
    -------
    list
        Reprojected shapely geometries in the same order as ``geoms``.
    """
    gs = gpd.GeoSeries(list(geoms), crs=source_crs).to_crs(target_crs)
    return list(gs)


def reproject_gdf(gdf, target_crs=LOCAL_METRIC_CRS):
    """Reproject a GeoDataFrame to a target CRS.

    Parameters
    ----------
    gdf :
        Input GeoDataFrame. If ``crs`` is unset, assumes
        :data:`~.config.SOURCE_CRS`.
    target_crs :
        Destination CRS string (default ``EPSG:25832``).

    Returns
    -------
    geopandas.GeoDataFrame
        Reprojected frame, or the original if already in ``target_crs``.
    """
    if gdf.crs is None:
        gdf = gdf.set_crs(SOURCE_CRS)
    if str(gdf.crs) != target_crs:
        gdf = gdf.to_crs(target_crs)
    return gdf
