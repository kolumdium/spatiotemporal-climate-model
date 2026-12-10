"""
Precompute a building shadow map for every (azimuth, altitude) pair that
occurs above the horizon over a year (see sun_position.build_sun_position_grid),
for a fixed area of interest.

Sun positions are independent of each other, so they are computed in parallel
in separate processes (GEOS polygon unions are CPU bound).
"""

from __future__ import annotations

import argparse
import os
import pickle
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import geopandas as gpd
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    TimeElapsedColumn,
    TimeRemainingColumn,
)

from spatiotemporal_climate_model.shadow_map.config import get_settings
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow

# Set once per worker process by _init_worker so the buildings are not
# re-pickled for every task.
_WORKER_BUILDINGS: gpd.GeoDataFrame | None = None

console = Console(stderr=True)

# Submit futures in batches to avoid holding ~10k Future objects at once.
_SUBMIT_CHUNK = 256


def _init_worker(buildings: gpd.GeoDataFrame):
    global _WORKER_BUILDINGS
    _WORKER_BUILDINGS = buildings


def _compute_and_store(az: int, alt: int, output_path: Path) -> tuple[int, int]:
    assert _WORKER_BUILDINGS is not None, "worker was not initialised"  # noqa: S101
    shadows = calculate_shadow(_WORKER_BUILDINGS, az, alt, id_col="building_id")
    # Write to a temp file first so an interrupted run never leaves a partial
    # parquet file that would be skipped as "already computed" next time.
    tmp_path = output_path.with_name(output_path.name + ".tmp")
    shadows.to_parquet(tmp_path, compression="snappy", index=False)
    tmp_path.replace(output_path)
    return az, alt


def _apply_shard(
    sun_positions: list[tuple[int, int]],
    shard_index: int | None,
    shard_count: int | None,
) -> list[tuple[int, int]]:
    if shard_count is None:
        return sun_positions
    if shard_index is None:
        raise ValueError("shard_index is required when shard_count is set")
    if not 0 <= shard_index < shard_count:
        raise ValueError(
            f"shard_index must be in [0, {shard_count}), got {shard_index}"
        )
    return [p for i, p in enumerate(sun_positions) if i % shard_count == shard_index]


def precompute_shadows(
    buildings: gpd.GeoDataFrame,
    sun_positions: list[tuple[int, int]],
    max_workers: int | None = None,
    output_dir: Path | None = None,
    shard_index: int | None = None,
    shard_count: int | None = None,
):
    output_dir = (
        Path(output_dir) if output_dir else get_settings().precomputed_shadows_dir
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    sun_positions = _apply_shard(sun_positions, shard_index, shard_count)

    todo = []
    for az, alt in sun_positions:
        output_path = output_dir / f"shadow_az_{az}_alt_{alt}.parquet"
        # Skip existing files; TODO: also check bbox coverage of stored vs requested.
        if output_path.exists():
            continue
        todo.append((az, alt, output_path))

    console.print(
        f"{len(todo)}/{len(sun_positions)} shadows to compute "
        f"({len(sun_positions) - len(todo)} already exist)"
        + (f" [shard {shard_index}/{shard_count}]" if shard_count is not None else "")
        + "."
    )
    if not todo:
        return

    max_workers = min(max_workers or os.cpu_count() or 1, len(todo))
    with (
        Progress(
            "{task.description}",
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=console,
            disable=not console.is_terminal,
        ) as progress,
        ProcessPoolExecutor(
            max_workers=max_workers, initializer=_init_worker, initargs=(buildings,)
        ) as pool,
    ):
        task_id = progress.add_task("Precomputing shadows", total=len(todo))
        for start in range(0, len(todo), _SUBMIT_CHUNK):
            chunk = todo[start : start + _SUBMIT_CHUNK]
            futures = [
                pool.submit(_compute_and_store, az, alt, path)
                for az, alt, path in chunk
            ]
            for future in as_completed(futures):
                future.result()  # re-raises worker exceptions
                progress.advance(task_id)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Precompute building shadow parquets")
    p.add_argument(
        "--max-workers",
        type=int,
        default=None,
        help="Process pool size (default: CPU count)",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory (default: SCM_PRECOMPUTED_SHADOWS_DIR or ./precomputed_shadows)",
    )
    p.add_argument(
        "--buildings",
        type=Path,
        default=None,
        help="Buildings FlatGeobuf (default: SCM_DATA_DIR/buildings_geometry.fgb)",
    )
    p.add_argument(
        "--sun-grid",
        type=Path,
        default=None,
        help="Pickled sun-position grid (default: SCM_DATA_DIR/grid_sun_pos.pkl)",
    )
    p.add_argument(
        "--shard-index",
        type=int,
        default=None,
        help="0-based shard index for SLURM array jobs",
    )
    p.add_argument(
        "--shard-count",
        type=int,
        default=None,
        help="Total number of shards (keep every N-th sun position)",
    )
    return p.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    settings = get_settings()
    buildings_path = args.buildings or settings.buildings_path
    sun_grid_path = args.sun_grid or settings.sun_position_grid_path

    console.print("Loading Buildings ...")
    buildings = gpd.read_file(buildings_path)
    console.print(f"\t{len(buildings)} buildings loaded, CRS: {buildings.crs}")

    console.print("Loading Sun Position List ...")
    with open(sun_grid_path, "rb") as f:
        list_sun_pos = pickle.load(f)  # noqa: S301 - file is generated by this project

    console.print(f"\t{len(list_sun_pos)} sun positions to compute")

    precompute_shadows(
        buildings,
        list_sun_pos,
        max_workers=args.max_workers,
        output_dir=args.output_dir,
        shard_index=args.shard_index,
        shard_count=args.shard_count,
    )
