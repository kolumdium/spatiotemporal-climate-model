"""Animate precomputed building shadows over a day of sun positions."""

import math
from datetime import timedelta, timezone

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from loguru import logger
from matplotlib.animation import FuncAnimation
from matplotlib.collections import Collection
from suncalc import get_position

from spatiotemporal_climate_model.shadow_map.config import (
    ALT_MIN,
    LAT,
    LON,
    get_settings,
)

SHADOW_DIR = get_settings().precomputed_shadows_dir


def deg(radians: float) -> float:
    """Convert radians to degrees.

    Parameters
    ----------
    radians :
        Angle in radians.

    Returns
    -------
    float
        Angle in degrees.
    """
    return math.degrees(radians)


def compute_day_positions(start, end, step_minutes):
    """Sample sun positions over a time window and attach shadow parquet paths.

    Uses Magdeburg :data:`~.config.LAT` / :data:`~.config.LON`. Samples with
    altitude below :data:`~.config.ALT_MIN` are skipped. Missing parquet files
    are logged as warnings and omitted from the result.

    Parameters
    ----------
    start :
        Inclusive start datetime (timezone-aware preferred).
    end :
        Exclusive end datetime.
    step_minutes :
        Sampling step in minutes.

    Returns
    -------
    list of dict
        Each dict has:

        - ``time`` (str): ``"YYYY-MM-DD HH:MM"``
        - ``az_raw``, ``alt_raw`` (float): unrounded sun angles
        - ``az_key``, ``alt_key`` (int): 1° grid keys
        - ``parquet`` (pathlib.Path): expected precomputed shadow file
    """
    step = timedelta(minutes=step_minutes)

    positions = []
    current = start

    while current < end:
        current_utc = current.astimezone(timezone.utc)
        sun_pos = get_position(current_utc, LON, LAT)
        alt = deg(float(sun_pos["altitude"]))
        az = (deg(float(sun_pos["azimuth"])) + 180) % 360

        az_key = round(az)
        alt_key = round(alt)
        logger.debug(
            "Sun sample alt_key={alt} time={time}",
            alt=alt_key,
            time=current,
        )

        if alt >= ALT_MIN:
            file_path = SHADOW_DIR / f"shadow_az_{az_key}_alt_{alt_key}.parquet"

            if not file_path.exists():
                logger.warning(
                    "Missing shadow map {time} → az={az} alt={alt}",
                    time=current.strftime("%H:%M"),
                    az=az_key,
                    alt=alt_key,
                )
            else:
                positions.append({
                    "time": current.strftime("%Y-%m-%d %H:%M"),
                    "az_raw": round(az, 2),
                    "alt_raw": round(alt, 2),
                    "az_key": az_key,
                    "alt_key": alt_key,
                    "parquet": file_path,
                })

        current += step
    return positions


def create_shadow_slide(
    buildings, positions, file_path, interval_ms=0, figsize=(12, 10)
):
    """Render and save an animation of precomputed shadows over buildings.

    Pre-loads all referenced parquet files into memory, then writes a GIF
    (Pillow) or video (ffmpeg) depending on ``file_path`` suffix.

    Parameters
    ----------
    buildings :
        Building footprints GeoDataFrame plotted under the shadows.
    positions :
        Output of :func:`compute_day_positions` (or equivalent dicts with
        ``time``, ``az_key``, ``alt_key``, ``parquet``).
    file_path :
        Destination path. ``.gif`` uses the Pillow writer; otherwise ffmpeg.
    interval_ms :
        Frame interval in milliseconds (also used to derive fps as
        ``1000 // interval_ms``).
    figsize :
        Matplotlib figure size in inches (default ``(12, 10)``).

    Returns
    -------
    None
        Side effect: writes the animation to ``file_path``.
    """
    logger.info("Pre-loading shadow maps for {n} positions", n=len(positions))
    cache: dict[str, gpd.GeoDataFrame | None] = {}
    missing = []

    for p in positions:
        key = p["time"]
        if p["parquet"].exists():
            cache[key] = gpd.read_parquet(p["parquet"])
        else:
            missing.append(key)
            cache[key] = None

    loaded = sum(1 for v in cache.values() if v is not None)
    logger.info("Loaded {loaded} shadow maps", loaded=loaded)
    if missing:
        logger.warning("Missing {n} shadow maps", n=len(missing))

    bounds = buildings.total_bounds
    pad = (bounds[2] - bounds[0]) * 0.1  # %10 padding
    xlim = (bounds[0] - pad, bounds[2] + pad)
    ylim = (bounds[1] - pad, bounds[3] + pad)

    fig = plt.figure(figsize=figsize, facecolor="#FFFFFF")
    ax = fig.add_axes((0.0, 0.06, 1.0, 0.93))
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    ax.set_aspect("auto")
    ax.set_facecolor("#E8E4DC")
    ax.axis("off")

    buildings.plot(ax=ax, color="#4A90D9", edgecolor="#2C5F8A", linewidth=0.5, zorder=2)

    shadow_collection: list[Collection | None] = [None]

    # Info text
    fig.text(
        0.5,
        0.975,
        "Shadow Simulation - Magdeburg, June 30 2026",
        ha="center",
        va="top",
        fontsize=14,
        color="#222222",
    )
    sun_text = ax.text(
        0.01,
        0.99,
        "",
        transform=ax.transAxes,
        fontsize=11,
        va="top",
        ha="left",
        color="#333333",
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "white", "alpha": 0.85},
        zorder=10,
    )

    time_text = fig.text(
        0.5,
        0.055 if not file_path else 0.03,
        "",
        ha="center",
        va="center",
        fontsize=15,
        color="#222222",
    )

    # Legend
    legend_handles = [
        mpatches.Patch(facecolor="#4A90D9", edgecolor="#2C5F8A", label="Buildings"),
        mpatches.Patch(facecolor="#4A4A4A", alpha=0.45, label="Shadows"),
    ]

    ax.legend(
        handles=legend_handles,
        loc="lower right",
        fontsize=10,
        framealpha=0.85,
    )

    def draw_frame(frame_idx: int) -> None:
        frame_idx = int(frame_idx)
        p = positions[frame_idx]
        key = p["time"]
        gdf = cache.get(key)

        # Remove previous shadow layer
        if shadow_collection[0] is not None:
            shadow_collection[0].remove()
            shadow_collection[0] = None

        if gdf is not None and not gdf.empty:
            gdf.plot(ax=ax, color="#4A4A4A", alpha=0.45, zorder=1)
            shadow_collection[0] = ax.collections[-1]

        time_text.set_text(f"Time: {p['time']}")
        sun_text.set_text(f"az = {p['az_key']}° | alt = {p['alt_key']}°")

        fig.canvas.draw_idle()

    def update(frame_idx):
        draw_frame(frame_idx)
        return []

    anim = FuncAnimation(
        fig,
        update,
        frames=len(positions),
        interval=interval_ms,
        blit=False,
        repeat=True,
    )

    logger.info("Saving animation to {path}", path=file_path)
    if file_path.endswith(".gif"):
        anim.save(file_path, writer="pillow", fps=1000 // interval_ms)
    else:
        anim.save(file_path, writer="ffmpeg", fps=1000 // interval_ms)
    logger.info("Saved animation to {path}", path=file_path)
