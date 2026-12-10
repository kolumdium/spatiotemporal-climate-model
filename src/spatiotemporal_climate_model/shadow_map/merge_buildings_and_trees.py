"""Concatenate preprocessed building and tree footprints into one layer."""

from pathlib import Path

import geopandas as gpd
import pandas as pd
from loguru import logger

from spatiotemporal_climate_model.shadow_map.config import get_settings
from spatiotemporal_climate_model.shadow_map.logging_setup import configure_logging


def merge_buildings_and_trees(
    buildings_path=None,
    trees_path=None,
    output_path=None,
):
    """Merge building and tree footprints into a single FlatGeobuf.

    Renames ``building_id`` / ``tree_id`` to a shared ``id`` column and
    concatenates rows.

    Parameters
    ----------
    buildings_path :
        Buildings FlatGeobuf. Defaults to :attr:`Settings.buildings_path`.
    trees_path :
        Trees FlatGeobuf. Defaults to :attr:`Settings.trees_path`.
    output_path :
        Destination path. Defaults to
        :attr:`Settings.merged_buildings_and_trees_path`.

    Returns
    -------
    None
        Side effect: writes a GeoDataFrame with columns
        ``id``, ``height``, ``geometry``.
    """
    settings = get_settings()
    buildings_path = Path(buildings_path) if buildings_path else settings.buildings_path
    trees_path = Path(trees_path) if trees_path else settings.trees_path
    output_path = (
        Path(output_path) if output_path else settings.merged_buildings_and_trees_path
    )

    logger.info("Merging buildings={b} trees={t}", b=buildings_path, t=trees_path)
    buildings = gpd.read_file(buildings_path).rename(columns={"building_id": "id"})
    trees = gpd.read_file(trees_path).rename(columns={"tree_id": "id"})

    merged = pd.concat([buildings, trees], ignore_index=True)
    merged = gpd.GeoDataFrame(merged, geometry="geometry", crs=buildings.crs)
    merged = merged[["id", "height", "geometry"]]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_file(output_path)
    logger.info(
        "Saved {n} rows ({nb} buildings + {nt} trees) to {path}",
        n=len(merged),
        nb=len(buildings),
        nt=len(trees),
        path=output_path,
    )


if __name__ == "__main__":
    configure_logging()
    merge_buildings_and_trees()
