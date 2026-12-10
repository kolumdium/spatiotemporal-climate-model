"""Build the trees source dataset (TREES_PATH, trees_geometry.fgb) from the raw
tree inventory. Preprocessed before use.

Source data: Sachsen-Anhalt Geodatenportal (LVermGeo)
https://www.lvermgeo.sachsen-anhalt.de/de/gdp-geodaten-karten.html
Combines public and private tree records.

Raw records give each tree as a point with a trunk position, a crown
diameter ("Kronendurchmesser") and a height ("Baumhoehe"). This script
approximates each tree's canopy footprint as a circle (buffered point) using
the crown diameter, so it can go through the same shadow-projection code as
buildings.

Output schema: tree_id, height, geometry (EPSG:4326), one polygon per tree.
"""

from pathlib import Path

import geopandas as gpd
from loguru import logger

from spatiotemporal_climate_model.shadow_map.config import (
    LOCAL_METRIC_CRS,
    SOURCE_CRS,
    get_settings,
)
from spatiotemporal_climate_model.shadow_map.logging_setup import configure_logging


def build_trees_dataset(
    original_tree_path: str | Path | None = None,
    output_path: str | Path | None = None,
):
    """Write preprocessed tree canopy footprints from the raw inventory.

    Renames German attribute columns, drops incomplete rows, buffers trunk
    points by half of ``Kronendurchmesser`` in metric CRS, then reprojects to
    :data:`~.config.SOURCE_CRS`.

    Parameters
    ----------
    original_tree_path :
        Source FlatGeobuf of tree points. Defaults to
        :attr:`Settings.original_trees_path`.
    output_path :
        Destination FlatGeobuf with ``tree_id``, ``height``, ``geometry``.
        Defaults to :attr:`Settings.trees_path`.

    Returns
    -------
    None
        Side effect: writes ``output_path``.
    """
    settings = get_settings()
    original_tree_path = (
        Path(original_tree_path) if original_tree_path else settings.original_trees_path
    )
    output_path = Path(output_path) if output_path else settings.trees_path

    logger.info("Reading original trees from {path}", path=original_tree_path)
    trees = gpd.read_file(original_tree_path)
    trees = trees.rename(columns={"Baumhoehe": "height", "baumnummer": "tree_id"})

    # Check na: if True -> dropna
    trees = trees.dropna(subset=["geometry", "Kronendurchmesser", "height"])

    # Approximate canopy as a circle around the trunk point
    crown_radius_m = trees["Kronendurchmesser"] / 2
    trees = gpd.GeoDataFrame(
        trees, geometry=trees["geometry"].buffer(crown_radius_m), crs=LOCAL_METRIC_CRS
    )

    # Check invalid geometry
    invalid = trees.geometry.apply(lambda g: g is None or g.is_empty)
    if bool(invalid.any()):
        n_invalid = int(invalid.to_numpy().sum())
        logger.warning("Dropping {n} trees with invalid geometry", n=n_invalid)
        trees = trees[~invalid]

    trees = trees.to_crs(SOURCE_CRS)
    trees = trees[["tree_id", "height", "geometry"]]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    trees.to_file(output_path, driver="FlatGeobuf")
    logger.info("Saved {n} trees to {path}", n=len(trees), path=output_path)


if __name__ == "__main__":
    configure_logging()
    build_trees_dataset()
