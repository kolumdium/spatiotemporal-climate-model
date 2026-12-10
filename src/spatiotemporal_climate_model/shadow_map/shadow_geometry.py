"""Vectorized cast-shadow projection for extruded polygonal footprints."""

import geopandas as gpd
import numpy as np
import shapely

from spatiotemporal_climate_model.shadow_map.config import LAT

_LAT_RAD = np.radians(LAT)
_M_PER_DEG_LON = 111320 * np.cos(_LAT_RAD)
_M_PER_DEG_LAT = 110540


def _project_shadows_vectorized(geoms, heights, ox, oy, *, union_parts: bool = False):
    """
    Build one shadow geometry per input polygon, vectorized over *all* features.

    The shadow of an extruded footprint is the union of
      - the footprint,
      - the footprint translated by (ox, oy) * height,
      - one parallelogram per footprint edge sweeping from the edge to its
        translated copy.

    By default parts are stored as a GeometryCollection without a topological
    union (fast; overlapping MultiPolygons would be invalid). Pass
    ``union_parts=True`` to dissolve parts per feature (slow, used for
    equivalence checks / legacy single-polygon output).

    geoms   : array-like of shapely Polygons (only the exterior ring is used)
    heights : (n,) array of feature heights in metres
    ox, oy  : offset per metre of height, already in degrees
    Returns an object ndarray of n shapely geometries.
    """
    n = len(geoms)
    rings = shapely.get_exterior_ring(geoms)
    # Closed rings: the last vertex repeats the first, so consecutive vertex
    # pairs within the same ring are exactly the polygon edges.
    coords, ring_idx = shapely.get_coordinates(rings, return_index=True)

    offsets = np.column_stack([heights * ox, heights * oy])  # (n, 2)
    shifted = coords + offsets[ring_idx]

    footprints = shapely.polygons(shapely.linearrings(coords, indices=ring_idx))
    shifted_footprints = shapely.polygons(
        shapely.linearrings(shifted, indices=ring_idx)
    )

    is_edge = ring_idx[:-1] == ring_idx[1:]
    p0 = coords[:-1][is_edge]
    p1 = coords[1:][is_edge]
    quad_owner = ring_idx[:-1][is_edge]
    quad_offset = offsets[quad_owner]
    quads = shapely.polygons(
        np.stack([p0, p1, p1 + quad_offset, p0 + quad_offset], axis=1)
    )  # (m, 4, 2)

    # Group all parts by owning feature.
    parts = np.concatenate([
        np.asarray(footprints),
        np.asarray(shifted_footprints),
        np.asarray(quads),
    ])
    owner = np.concatenate([np.arange(n), np.arange(n), quad_owner])
    order = np.argsort(owner, kind="stable")
    parts = parts[order]
    bounds = np.searchsorted(owner[order], np.arange(n + 1))

    result = np.empty(n, dtype=object)
    for k in range(n):
        chunk = parts[bounds[k] : bounds[k + 1]]
        if union_parts:
            result[k] = shapely.union_all(chunk)
        elif len(chunk) == 1:
            result[k] = chunk[0]
        else:
            # GeometryCollection allows overlapping parts; MultiPolygon does not.
            result[k] = shapely.geometrycollections(chunk)
    return result


def calculate_shadow(
    features: gpd.GeoDataFrame,
    az_deg: float,
    alt_deg: float,
    id_col: str,
    *,
    union_parts: bool = False,
    dissolve: bool | None = None,
) -> gpd.GeoDataFrame:
    """Project cast shadows for every feature at a given sun position.

    Works identically for buildings or trees. Extrusion uses each feature's
    ``height`` (metres) and the local metres-per-degree scale at Magdeburg
    latitude from :mod:`config`.

    Parameters
    ----------
    features :
        GeoDataFrame with columns ``[id_col, "height", "geometry"]``.
        Empty input returns an empty GeoDataFrame with the same CRS.
    az_deg :
        Solar azimuth in degrees (0° = north, clockwise).
    alt_deg :
        Solar altitude in degrees above the horizon.
    id_col :
        Name of the feature identifier column (e.g. ``"building_id"``).
    union_parts :
        If True, topologically union extrusion pieces per feature (slow).
        Default False stores a GeometryCollection of parts; callers that need
        clean coverage should union at use time (e.g. :class:`ShadowMap`).
    dissolve :
        If True, merge rows that share ``id_col``. If ``None`` (default),
        dissolve only when ``id_col`` has duplicates.

    Returns
    -------
    geopandas.GeoDataFrame
        Columns ``[id_col, "height", "geometry"]`` in the same CRS as
        ``features``.
    """
    if features.empty:
        return gpd.GeoDataFrame(
            columns=[id_col, "height", "geometry"],
            geometry="geometry",
            crs=features.crs,
        )

    scale = 1.0 / np.tan(np.radians(alt_deg))
    dx_per_m = -np.sin(np.radians(az_deg)) * scale / _M_PER_DEG_LON
    dy_per_m = -np.cos(np.radians(az_deg)) * scale / _M_PER_DEG_LAT

    heights = features["height"].to_numpy()
    shadow_geoms = _project_shadows_vectorized(
        features.geometry.to_numpy(),
        heights.astype(float),
        dx_per_m,
        dy_per_m,
        union_parts=union_parts,
    )

    shadows = gpd.GeoDataFrame(
        {
            id_col: features[id_col].to_numpy(),
            "height": heights,
            "geometry": shadow_geoms,
        },
        crs=features.crs,
    )

    if dissolve is None:
        # bool(): pandas stubs type nunique comparisons loosely (Series | bool).
        dissolve = bool(features[id_col].nunique() != len(features))
    if dissolve:
        return _dissolve_by_id(shadows, id_col)
    return shadows


def _dissolve_by_id(shadows: gpd.GeoDataFrame, id_col: str) -> gpd.GeoDataFrame:
    """Merge shadow pieces that belong to the same feature id into one polygon."""
    gdf = shadows.dissolve(by=id_col, aggfunc={"height": "first"})
    gdf.index.name = id_col
    return gpd.GeoDataFrame(gdf.reset_index())
