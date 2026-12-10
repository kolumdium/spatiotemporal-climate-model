"""Plot and animate building/tree footprints with on-the-fly cast shadows."""

from collections.abc import Sequence
from pathlib import Path

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.collections import Collection

from spatiotemporal_climate_model.shadow_map.shadow_geometry import calculate_shadow

_FOOTPRINT_FACE = "#4A90D9"
_FOOTPRINT_EDGE = "#2C5F8A"
_SHADOW_FACE = "#4A4A4A"


def plot_shadows(
    features: gpd.GeoDataFrame,
    az_deg: float,
    alt_deg: float,
    output_path: str | Path,
    id_col: str = "building_id",
    figsize: tuple[float, float] = (10, 8),
) -> Path:
    """Write a static PNG of footprints plus their shadows for one sun position.

    Shadows are computed on the fly via :func:`calculate_shadow` (no
    precomputed files). Optional ``label`` column is annotated at centroids.

    Parameters
    ----------
    features :
        Footprints with ``id_col``, ``height``, and ``geometry``.
    az_deg :
        Solar azimuth in degrees.
    alt_deg :
        Solar altitude in degrees.
    output_path :
        Destination PNG path (parent dirs are created).
    id_col :
        Feature id column name (default ``"building_id"``).
    figsize :
        Matplotlib figure size in inches (default ``(10, 8)``).

    Returns
    -------
    pathlib.Path
        Resolved path of the written PNG.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    shadows = calculate_shadow(features, az_deg, alt_deg, id_col=id_col)

    fig, ax = plt.subplots(figsize=figsize, facecolor="#FFFFFF")
    ax.set_facecolor("#E8E4DC")
    ax.set_aspect("equal")
    ax.axis("off")

    if not shadows.empty:
        shadows.plot(ax=ax, color=_SHADOW_FACE, alpha=0.45, zorder=1)
    features.plot(
        ax=ax, color=_FOOTPRINT_FACE, edgecolor=_FOOTPRINT_EDGE, linewidth=0.8, zorder=2
    )

    if "label" in features.columns:
        for _, row in features.iterrows():
            c = row.geometry.centroid
            ax.annotate(
                str(row["label"]),
                (c.x, c.y),
                ha="center",
                va="center",
                fontsize=8,
                color="#1a1a1a",
                zorder=3,
            )

    ax.set_title(f"Shadows  az={az_deg:g}°  alt={alt_deg:g}°", fontsize=12)
    ax.legend(
        handles=[
            mpatches.Patch(
                facecolor=_FOOTPRINT_FACE, edgecolor=_FOOTPRINT_EDGE, label="Footprints"
            ),
            mpatches.Patch(facecolor=_SHADOW_FACE, alpha=0.45, label="Shadows"),
        ],
        loc="lower right",
        fontsize=9,
        framealpha=0.85,
    )

    fig.tight_layout()
    fig.savefig(output_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return output_path


def animate_shadows(
    features: gpd.GeoDataFrame,
    sun_positions: Sequence[tuple[float, float]],
    output_path: str | Path,
    id_col: str = "building_id",
    interval_ms: int = 400,
    figsize: tuple[float, float] = (10, 8),
    labels: Sequence[str] | None = None,
) -> Path:
    """Write a GIF of footprints with shadows over a sequence of sun positions.

    Each frame recomputes shadows via :func:`calculate_shadow`.

    Parameters
    ----------
    features :
        Footprints with ``id_col``, ``height``, and ``geometry``.
    sun_positions :
        Sequence of ``(azimuth_deg, altitude_deg)`` pairs (must be non-empty).
    output_path :
        Destination GIF path (parent dirs are created).
    id_col :
        Feature id column name (default ``"building_id"``).
    interval_ms :
        Frame interval in milliseconds (default 400); also sets GIF fps.
    figsize :
        Matplotlib figure size in inches (default ``(10, 8)``).
    labels :
        Optional per-frame label strings (same length as ``sun_positions``).
        If omitted, frames are labeled ``frame i/n``.

    Returns
    -------
    pathlib.Path
        Resolved path of the written GIF.

    Raises
    ------
    ValueError
        If ``sun_positions`` is empty.
    """
    if not sun_positions:
        raise ValueError("sun_positions must not be empty")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    frame_shadows = [
        calculate_shadow(features, az, alt, id_col=id_col) for az, alt in sun_positions
    ]

    bounds = features.total_bounds
    # Expand bounds to cover the longest shadows in the sequence.
    for shadows in frame_shadows:
        if not shadows.empty:
            sb = shadows.total_bounds
            bounds = (
                min(bounds[0], sb[0]),
                min(bounds[1], sb[1]),
                max(bounds[2], sb[2]),
                max(bounds[3], sb[3]),
            )
    pad_x = max((bounds[2] - bounds[0]) * 0.08, 1e-6)
    pad_y = max((bounds[3] - bounds[1]) * 0.08, 1e-6)
    xlim = (bounds[0] - pad_x, bounds[2] + pad_x)
    ylim = (bounds[1] - pad_y, bounds[3] + pad_y)

    fig = plt.figure(figsize=figsize, facecolor="#FFFFFF")
    ax = fig.add_axes((0.02, 0.08, 0.96, 0.86))
    ax.set_xlim(xlim)
    ax.set_ylim(ylim)
    ax.set_aspect("equal")
    ax.set_facecolor("#E8E4DC")
    ax.axis("off")

    features.plot(
        ax=ax, color=_FOOTPRINT_FACE, edgecolor=_FOOTPRINT_EDGE, linewidth=0.8, zorder=2
    )

    shadow_artist: list[Collection | None] = [None]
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
    label_text = fig.text(
        0.5,
        0.03,
        "",
        ha="center",
        va="center",
        fontsize=12,
        color="#222222",
    )
    ax.legend(
        handles=[
            mpatches.Patch(
                facecolor=_FOOTPRINT_FACE, edgecolor=_FOOTPRINT_EDGE, label="Footprints"
            ),
            mpatches.Patch(facecolor=_SHADOW_FACE, alpha=0.45, label="Shadows"),
        ],
        loc="lower right",
        fontsize=9,
        framealpha=0.85,
    )

    def update(frame_idx: int):
        az, alt = sun_positions[frame_idx]
        if shadow_artist[0] is not None:
            shadow_artist[0].remove()
            shadow_artist[0] = None

        shadows = frame_shadows[frame_idx]
        if not shadows.empty:
            shadows.plot(ax=ax, color=_SHADOW_FACE, alpha=0.45, zorder=1)
            shadow_artist[0] = ax.collections[-1]

        sun_text.set_text(f"az = {az:g}° | alt = {alt:g}°")
        if labels is not None:
            label_text.set_text(labels[frame_idx])
        else:
            label_text.set_text(f"frame {frame_idx + 1}/{len(sun_positions)}")
        return []

    fps = max(1, 1000 // interval_ms)
    anim = FuncAnimation(
        fig,
        update,
        frames=len(sun_positions),
        interval=interval_ms,
        blit=False,
        repeat=True,
    )
    anim.save(str(output_path), writer="pillow", fps=fps)
    plt.close(fig)
    return output_path
