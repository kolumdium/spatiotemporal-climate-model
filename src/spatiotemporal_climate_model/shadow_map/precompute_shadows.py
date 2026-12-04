"""
Precompute a building shadow map for every (azimuth, altitude) pair that
occurs above the horizon over a year (see sun_position.build_sun_position_grid),
for a fixed area of interest.

Sun positions are independent of each other, so they are computed in parallel
in separate processes (GEOS polygon unions are CPU bound).
"""

import os
import pickle
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import geopandas as gpd

from spatiotemporal_climate_model.shadow_map.config import BUILDINGS_PATH, PRECOMPUTED_SHADOWS_DIR, SUN_POSITION_GRID_PATH
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow

# Set once per worker process by _init_worker so the buildings are not
# re-pickled for every task.
_WORKER_BUILDINGS: gpd.GeoDataFrame | None = None


def _init_worker(buildings: gpd.GeoDataFrame):
    global _WORKER_BUILDINGS
    _WORKER_BUILDINGS = buildings


def _compute_and_store(az: int, alt: int, output_path: Path) -> tuple[int, int]:
    shadows = calculate_shadow(_WORKER_BUILDINGS, az, alt, id_col="building_id")
    # Write to a temp file first so an interrupted run never leaves a partial
    # parquet file that would be skipped as "already computed" next time.
    tmp_path = output_path.with_name(output_path.name + ".tmp")
    shadows.to_parquet(tmp_path, compression="snappy", index=False)
    tmp_path.replace(output_path)
    return az, alt


def precompute_shadows(buildings: gpd.GeoDataFrame, sun_positions: list[tuple[int, int]], max_workers: int | None = None):
    PRECOMPUTED_SHADOWS_DIR.mkdir(parents=True, exist_ok=True)

    todo = []
    for az, alt in sun_positions:
        output_path = PRECOMPUTED_SHADOWS_DIR / f"shadow_az_{az}_alt_{alt}.parquet"
        if output_path.exists():    # if file exist already, it doesnt compute again -> TODO: check the bbox coverage requested and already computed
            continue
        todo.append((az, alt, output_path))

    print(f"{len(todo)}/{len(sun_positions)} shadows to compute ({len(sun_positions) - len(todo)} already exist).")
    if not todo:
        return

    max_workers = min(max_workers or os.cpu_count() or 1, len(todo))
    with ProcessPoolExecutor(max_workers=max_workers, initializer=_init_worker, initargs=(buildings,)) as pool:
        futures = [pool.submit(_compute_and_store, az, alt, path) for az, alt, path in todo]
        for done, future in enumerate(as_completed(futures), start=1):
            az, alt = future.result()   # re-raises worker exceptions
            print(f"Shadow computed {done}/{len(todo)}: azimuth {az}°, altitude {alt}°.")

if __name__ == "__main__":
    print("Loading Buildings ...")
    buildings = gpd.read_file(BUILDINGS_PATH)
    print(f"\t{len(buildings)} buildings loaded, CRS: {buildings.crs}")

    print("Loading Sun Position List ...")
    with open(SUN_POSITION_GRID_PATH, "rb") as f:
        list_sun_pos = pickle.load(f)

    print(f"\t{len(list_sun_pos)} sun positios to compute")

    precompute_shadows(buildings, list_sun_pos)
