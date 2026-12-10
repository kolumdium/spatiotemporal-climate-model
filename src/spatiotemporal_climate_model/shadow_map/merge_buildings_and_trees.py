from pathlib import Path

import geopandas as gpd
import pandas as pd

from spatiotemporal_climate_model.shadow_map.config import get_settings


def merge_buildings_and_trees(
    buildings_path=None,
    trees_path=None,
    output_path=None,
):
    settings = get_settings()
    buildings_path = Path(buildings_path) if buildings_path else settings.buildings_path
    trees_path = Path(trees_path) if trees_path else settings.trees_path
    output_path = (
        Path(output_path) if output_path else settings.merged_buildings_and_trees_path
    )

    buildings = gpd.read_file(buildings_path).rename(columns={"building_id": "id"})
    trees = gpd.read_file(trees_path).rename(columns={"tree_id": "id"})

    merged = pd.concat([buildings, trees], ignore_index=True)
    merged = gpd.GeoDataFrame(merged, geometry="geometry", crs=buildings.crs)
    merged = merged[["id", "height", "geometry"]]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    merged.to_file(output_path)
    print(
        f"Saved {len(merged)} rows ({len(buildings)} buildings + {len(trees)} trees) to {output_path}"
    )


if __name__ == "__main__":
    merge_buildings_and_trees()
