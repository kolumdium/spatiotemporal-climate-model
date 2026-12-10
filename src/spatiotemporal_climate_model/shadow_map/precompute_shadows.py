"""Precompute building cast-shadow parquets for a sun-position grid.

For every ``(azimuth, altitude)`` pair that occurs above the horizon over a
year (see :func:`~spatiotemporal_climate_model.shadow_map.calculate_sun_position.build_sun_position_grid`),
writes one FlatGeobuf/parquet shadow map for a fixed area of interest.

Sun positions are independent of each other, so they are computed in parallel
in separate processes (GEOS work is CPU bound).
"""

from __future__ import annotations

import argparse
import pickle
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import geopandas as gpd
from loguru import logger
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    TimeElapsedColumn,
    TimeRemainingColumn,
)

from spatiotemporal_climate_model.shadow_map.config import get_settings
from spatiotemporal_climate_model.shadow_map.logging_setup import (
    configure_logging,
    get_console,
    stderr_is_tty,
)
from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow

# Set once per worker process by _init_worker so the buildings are not
# re-pickled for every task.
_WORKER_BUILDINGS: gpd.GeoDataFrame | None = None

# Submit futures in batches to avoid holding ~10k Future objects at once.
_SUBMIT_CHUNK = 256

# Non-TTY: log progress every this many completed cells (and always on the last).
_LOG_EVERY_N = 50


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


def _resolve_max_workers(max_workers: int | None, n_tasks: int) -> int:
    """Default to 1 worker (laptop-safe); never exceed the number of tasks."""
    workers = 1 if max_workers is None else max_workers
    if workers < 1:
        raise ValueError(f"max_workers must be >= 1, got {workers}")
    return min(workers, n_tasks)


def precompute_shadows(
    buildings: gpd.GeoDataFrame,
    sun_positions: list[tuple[int, int]],
    max_workers: int | None = None,
    output_dir: Path | None = None,
    shard_index: int | None = None,
    shard_count: int | None = None,
):
    """Compute and write one shadow parquet per sun-position grid cell.

    Existing output files are skipped (resume-friendly). Writes use a
    ``.tmp`` rename so interrupted runs do not leave partial parquets.

    Parameters
    ----------
    buildings :
        Building footprints with ``building_id``, ``height``, ``geometry``.
    sun_positions :
        ``(azimuth_deg, altitude_deg)`` integer grid cells to compute.
    max_workers :
        Process-pool size. ``None`` (default) uses **1** worker. Pass a higher
        value on HPC (e.g. ``SLURM_CPUS_PER_TASK``).
    output_dir :
        Directory for ``shadow_az_{az}_alt_{alt}.parquet`` files. Defaults to
        settings / ``SCM_PRECOMPUTED_SHADOWS_DIR``.
    shard_index :
        Optional 0-based shard index when splitting work across nodes.
    shard_count :
        Optional total shard count; keeps positions where
        ``i % shard_count == shard_index``.

    Returns
    -------
    None
        Side effect: writes parquet files under ``output_dir``.

    Raises
    ------
    ValueError
        If ``shard_count`` is set without a valid ``shard_index``, or if
        ``max_workers < 1``.

    Notes
    -----
    Progress uses a Rich bar on TTY stderr; otherwise periodic loguru lines.
    """
    output_dir = (
        Path(output_dir) if output_dir else get_settings().precomputed_shadows_dir
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    sun_positions = _apply_shard(sun_positions, shard_index, shard_count)
    n_total = len(sun_positions)

    todo = []
    for az, alt in sun_positions:
        output_path = output_dir / f"shadow_az_{az}_alt_{alt}.parquet"
        # Skip existing files; TODO: also check bbox coverage of stored vs requested.
        if output_path.exists():
            continue
        todo.append((az, alt, output_path))

    skipped = n_total - len(todo)
    shard_msg = (
        f" [shard {shard_index}/{shard_count}]" if shard_count is not None else ""
    )
    logger.info(
        "{todo}/{total} shadows to compute ({skipped} already exist){shard} → {out}",
        todo=len(todo),
        total=n_total,
        skipped=skipped,
        shard=shard_msg,
        out=output_dir,
    )
    if not todo:
        return

    workers = _resolve_max_workers(max_workers, len(todo))
    logger.info("Using {workers} worker process(es)", workers=workers)

    started = time.perf_counter()
    done = _run_pool(buildings, todo, workers)
    elapsed = time.perf_counter() - started
    logger.info(
        "Finished {done} shadows in {elapsed:.1f}s → {out}",
        done=done,
        elapsed=elapsed,
        out=output_dir,
    )


def _run_pool(
    buildings: gpd.GeoDataFrame,
    todo: list[tuple[int, int, Path]],
    workers: int,
) -> int:
    """Submit shadow tasks in chunks; return number completed."""
    use_progress = stderr_is_tty()
    done = 0
    total = len(todo)

    def on_done() -> None:
        nonlocal done
        done += 1
        if not use_progress and (done % _LOG_EVERY_N == 0 or done == total):
            logger.info("Progress {done}/{total}", done=done, total=total)

    with ProcessPoolExecutor(
        max_workers=workers, initializer=_init_worker, initargs=(buildings,)
    ) as pool:
        if use_progress:
            with Progress(
                "{task.description}",
                BarColumn(),
                MofNCompleteColumn(),
                TimeElapsedColumn(),
                TimeRemainingColumn(),
                console=get_console(),
            ) as progress:
                task_id = progress.add_task("Precomputing shadows", total=total)

                def advance() -> None:
                    on_done()
                    progress.advance(task_id)

                _submit_chunks(pool, todo, advance)
        else:
            _submit_chunks(pool, todo, on_done)
    return done


def _submit_chunks(
    pool: ProcessPoolExecutor, todo: list[tuple[int, int, Path]], on_done
):
    for start in range(0, len(todo), _SUBMIT_CHUNK):
        chunk = todo[start : start + _SUBMIT_CHUNK]
        futures = [
            pool.submit(_compute_and_store, az, alt, path) for az, alt, path in chunk
        ]
        for future in as_completed(futures):
            future.result()
            on_done()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Precompute building shadow parquets")
    p.add_argument(
        "--max-workers",
        type=int,
        default=1,
        help="Process pool size (default: 1; use SLURM_CPUS_PER_TASK on HPC)",
    )
    p.add_argument(
        "--log-level",
        type=str,
        default=None,
        help="Log level (default: SCM_LOG_LEVEL or INFO)",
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
        help="0-based shard index (optional multi-node split)",
    )
    p.add_argument(
        "--shard-count",
        type=int,
        default=None,
        help="Total number of shards (keep every N-th sun position)",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only process the first N sun positions (smoke / debug)",
    )
    return p.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    configure_logging(args.log_level)
    settings = get_settings()
    buildings_path = args.buildings or settings.buildings_path
    sun_grid_path = args.sun_grid or settings.sun_position_grid_path

    logger.info("Loading buildings from {path}", path=buildings_path)
    buildings = gpd.read_file(buildings_path)
    logger.info("Loaded {n} buildings (CRS={crs})", n=len(buildings), crs=buildings.crs)

    logger.info("Loading sun-position grid from {path}", path=sun_grid_path)
    with open(sun_grid_path, "rb") as f:
        list_sun_pos = pickle.load(f)  # noqa: S301 - file is generated by this project
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be >= 1")
        list_sun_pos = list_sun_pos[: args.limit]
        logger.info("Limited to first {n} sun position(s)", n=len(list_sun_pos))
    else:
        logger.info("{n} sun positions in grid", n=len(list_sun_pos))

    precompute_shadows(
        buildings,
        list_sun_pos,
        max_workers=args.max_workers,
        output_dir=args.output_dir,
        shard_index=args.shard_index,
        shard_count=args.shard_count,
    )
