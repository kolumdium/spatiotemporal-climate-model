"""Build the buildings source dataset (BUILDINGS_PATH, buildings_geometry.fgb)
from raw CityGML (.gml) building files. Buildings are preprocessed before use.

Source data: Sachsen-Anhalt Geodatenportal (LVermGeo)
https://www.lvermgeo.sachsen-anhalt.de/de/gdp-geodaten-karten.html

Output schema: building_id, height, geometry (EPSG:4326), one polygon per
building. Buildings originally split into multiple height-differentiated
parts are grouped and dissolved (see group_buildings_from_height).
"""

from pathlib import Path

import geopandas as gpd
from loguru import logger
from lxml import etree  # pyright: ignore[reportAttributeAccessIssue]
from shapely.geometry import Polygon

from spatiotemporal_climate_model.shadow_map.config import (
    LOCAL_METRIC_CRS,
    SOURCE_CRS,
    get_settings,
)
from spatiotemporal_climate_model.shadow_map.logging_setup import configure_logging

# CityGML building models from the LVermGeo portal are delivered in ETRS89 / UTM 32N.
_SOURCE_CRS_GML = LOCAL_METRIC_CRS

NS = {
    "bldg": "http://www.opengis.net/citygml/building/1.0",
    "gml": "http://www.opengis.net/gml",
}


def build_buildings_dataset(
    input_folder: str | Path | None = None,
    output_path: Path | None = None,
    original_buildings_path: Path | None = None,
):
    """Write preprocessed building footprints FlatGeobuf from the original file.

    Currently reads :attr:`Settings.original_buildings_path` (or
    ``original_buildings_path``), groups height parts via
    :func:`group_buildings_from_height`, reprojects to
    :data:`~.config.SOURCE_CRS`, and writes FlatGeobuf.

    Parameters
    ----------
    input_folder :
        Unused legacy parameter (CityGML folder path). Kept for API
        compatibility; GML parsing is commented out.
    output_path :
        Destination FlatGeobuf. Defaults to :attr:`Settings.buildings_path`.
    original_buildings_path :
        Source FlatGeobuf before height grouping. Defaults to
        :attr:`Settings.original_buildings_path`.

    Returns
    -------
    None
        Side effect: writes ``output_path``.

    Notes
    -----
    CityGML ``.gml`` parsing via :func:`extract_building_information` is
    retained for reference but not used: the original buildings file is
    already available as FlatGeobuf.
    """
    settings = get_settings()
    output_path = Path(output_path) if output_path else settings.buildings_path
    original_buildings_path = (
        Path(original_buildings_path)
        if original_buildings_path
        else settings.original_buildings_path
    )

    logger.info("Reading original buildings from {path}", path=original_buildings_path)
    buildings = gpd.read_file(original_buildings_path)
    merged = group_buildings_from_height(buildings)
    merged = merged[["building_id", "height", "geometry"]].to_crs(SOURCE_CRS)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_file(output_path, driver="FlatGeobuf")
    logger.info("Saved {n} buildings to {path}", n=len(merged), path=output_path)


def extract_building_information(file_path):
    """Parse a CityGML building file into a GeoDataFrame of parts.

    Parameters
    ----------
    file_path :
        Path to a ``.gml`` CityGML file.

    Returns
    -------
    geopandas.GeoDataFrame
        Columns ``building_id``, ``height``, ``geometry`` in
        :data:`~.config.LOCAL_METRIC_CRS` (ETRS89 / UTM 32N). One row per
        valid ground-floor polygon part.
    """
    root = etree.parse(file_path).getroot()
    building_ids, heights, geometries = [], [], []

    for building in root.findall(".//bldg:Building", NS):
        building_id = building.get("{http://www.opengis.net/gml}id")
        parts = building.findall(".//bldg:BuildingPart", NS) or [building]

        for part in parts:
            h_el = part.find(".//bldg:measuredHeight", NS)
            height = float(h_el.text.strip()) if h_el is not None else None

            for pos_el in part.findall(".//gml:posList", NS):
                vals = list(map(float, pos_el.text.split()))
                coords = [(vals[i], vals[i + 1]) for i in range(0, len(vals), 3)]
                if len(coords) < 3:
                    continue
                poly = Polygon(coords)
                if not poly.is_valid or poly.area <= 0:
                    continue
                building_ids.append(building_id)
                heights.append(height)
                geometries.append(poly)

    return gpd.GeoDataFrame(
        {"building_id": building_ids, "height": heights},
        geometry=geometries,
        crs=_SOURCE_CRS_GML,
    )


def group_buildings_from_height(gdf):
    """Dissolve co-located building parts that share rounded height.

    Steps:

    1. Round building height to the nearest 0.5 m.
    2. Dissolve polygons sharing the same ``building_id`` and rounded height.
    3. Explode multi-parts and assign a fresh sequential ``building_id``.

    Parameters
    ----------
    gdf :
        GeoDataFrame with ``building_id``, ``height``, and ``geometry``.

    Returns
    -------
    geopandas.GeoDataFrame
        One row per dissolved polygon with unique ``building_id``.
    """
    gdf = gdf.copy()
    gdf["height"] = (gdf["height"] / 0.5).round() * 0.5

    grouped = gdf.groupby(["building_id", "height"], as_index=False).agg(
        geometry=("geometry", lambda x: x.union_all())
    )
    grouped = (
        gpd
        .GeoDataFrame(grouped, geometry="geometry", crs=gdf.crs)
        .explode(index_parts=False)
        .reset_index(drop=True)
    )
    grouped["building_id"] = range(len(grouped))
    return grouped


if __name__ == "__main__":
    configure_logging()
    settings = get_settings()
    logger.info(
        "Original buildings path: {path}", path=settings.original_buildings_path
    )
    build_buildings_dataset()
