#!/usr/bin/env python3
"""Plot OVGU FIN → Wissenschaftshafen walk with sun/shadow-colored segments.

Matches the pre-fork campus bench: 30 Jun 2026 13:30 Europe/Berlin, buildings
only. Writes ``tests/artifacts/campus_route_shadows.png`` and prints ratios.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import osmnx as ox
from matplotlib.colors import to_rgb
from shapely.geometry import LineString, MultiLineString, box

from spatiotemporal_climate_model.shadow_map import compute_shadow_ratio
from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.compute_shadow_ratio import (
    _bbox_from_edges,
    _bbox_with_buffer,
)
from spatiotemporal_climate_model.shadow_map.config import (
    LOCAL_METRIC_CRS,
    SOURCE_CRS,
    get_settings,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.osm_routing import get_route_edges
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

# FIN OVGU Building 29 → Wissenschaftshafen Niels-Bohr-Straße 1
CAMPUS_START = {"lat": 52.13903912415957, "lon": 11.645740367527532}
CAMPUS_END = {"lat": 52.141256491832245, "lon": 11.655018884942024}
CAMPUS_DT_LOCAL = datetime(2026, 6, 30, 13, 30, tzinfo=ZoneInfo("Europe/Berlin"))

_SUN = "#4A90D9"
_SHADOW_ROUTE = "#C0392B"
_SHADOW_FILL = "#6E6E6E"
_BUILDING = "#CFC6B8"
_BUILDING_EDGE = "#7A736A"
_STREET = "#A8A49C"
_MAP_BG = "#FFFFFF"


def _as_lines(geom) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, MultiLineString):
        return list(geom.geoms)
    lines: list[LineString] = []
    try:
        for part in geom.geoms:
            lines.extend(_as_lines(part))
    except AttributeError:
        return []
    return lines


def _plot_lines(ax, geoms_wgs84, color: str, lw: float = 2.5, zorder: int = 3) -> None:
    for g in geoms_wgs84:
        for line in _as_lines(g):
            xs, ys = zip(*line.coords, strict=True)
            ax.plot(
                xs, ys, color=color, linewidth=lw, solid_capstyle="round", zorder=zorder
            )


def _expand_bbox(
    bbox: tuple[float, float, float, float], pad_m: float
) -> tuple[float, float, float, float]:
    """Pad a lon/lat bbox by ``pad_m`` metres on each side."""
    return _bbox_with_buffer(box(*bbox), pad_m)


def _fetch_walk_streets(bbox: tuple[float, float, float, float]) -> gpd.GeoDataFrame:
    """OSM walk network edges covering ``bbox`` (minx, miny, maxx, maxy)."""
    graph = ox.graph_from_bbox(bbox=bbox, network_type="walk")
    edges = ox.graph_to_gdfs(graph, nodes=False)
    return edges.set_crs(SOURCE_CRS) if edges.crs is None else edges.to_crs(SOURCE_CRS)


def plot_campus_route(
    output: Path,
    *,
    buffer_m: float = 50.0,
    map_pad_m: float = 120.0,
    buildings_only: bool = True,
) -> dict:
    """Compute static campus route shadows and write the coverage PNG.

    Returns
    -------
    dict
        ``compute_static_shadow`` result (includes ``overall_shadow_ratio``).
    """
    settings = get_settings()
    sm = ShadowMap(
        buildings_path=settings.buildings_path,
        trees_path=settings.trees_path,
    )
    dt = CAMPUS_DT_LOCAL

    result = compute_shadow_ratio.compute_static_shadow(
        CAMPUS_START,
        CAMPUS_END,
        dt,
        shadow_map=sm,
        buildings_only=buildings_only,
        bbox_buffer_m=buffer_m,
    )

    alt, az = get_sun_position(dt, CAMPUS_START["lon"], CAMPUS_START["lat"])
    alt_key, az_key = round_sun_position(alt, az)
    _, edges = get_route_edges(
        CAMPUS_START["lat"],
        CAMPUS_START["lon"],
        CAMPUS_END["lat"],
        CAMPUS_END["lon"],
        "walk",
    )
    route_bbox = _bbox_from_edges(edges, buffer_m=buffer_m)
    map_bbox = _expand_bbox(route_bbox, map_pad_m)
    sm._cache.clear()
    union = sm.get_shadow_union_metric(az_key, alt_key, route_bbox, buildings_only)

    buildings = gpd.read_file(settings.buildings_path, bbox=map_bbox)
    streets = _fetch_walk_streets(map_bbox)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 9), facecolor=_MAP_BG)
    ax.set_facecolor(_MAP_BG)
    ax.set_aspect("equal")
    ax.axis("off")

    # Basemap: streets, then translucent buildings/shadows (streets remain readable)
    if not streets.empty:
        streets.plot(
            ax=ax,
            color=_STREET,
            linewidth=0.8,
            alpha=1.0,
            zorder=0,
        )

    if not buildings.empty:
        buildings.plot(
            ax=ax,
            facecolor=(*to_rgb(_BUILDING), 0.4),
            edgecolor=_BUILDING_EDGE,
            linewidth=0.4,
            zorder=1,
        )

    if not streets.empty:
        # Light street overlay so the network stays visible through buildings
        streets.plot(
            ax=ax,
            color=_STREET,
            linewidth=0.45,
            alpha=0.35,
            zorder=2,
        )

    if union is not None and not union.is_empty:
        gpd.GeoSeries([union], crs=LOCAL_METRIC_CRS).to_crs(SOURCE_CRS).plot(
            ax=ax,
            facecolor=(*to_rgb(_SHADOW_FILL), 0.32),
            edgecolor="none",
            zorder=3,
        )

    sun_lines_wgs: list = []
    shadow_lines_wgs: list = []
    for e in edges:
        geom_m = reproject_geoms([e["geometry"]])[0]
        if union is None or union.is_empty:
            sun_lines_wgs.append(e["geometry"])
            continue
        shadowed_m = geom_m.intersection(union)
        sunlit_m = geom_m.difference(union)
        if not shadowed_m.is_empty:
            shadow_lines_wgs.extend(
                reproject_geoms(
                    _as_lines(shadowed_m),
                    source_crs=LOCAL_METRIC_CRS,
                    target_crs=SOURCE_CRS,
                )
            )
        if not sunlit_m.is_empty:
            sun_lines_wgs.extend(
                reproject_geoms(
                    _as_lines(sunlit_m),
                    source_crs=LOCAL_METRIC_CRS,
                    target_crs=SOURCE_CRS,
                )
            )

    _plot_lines(ax, sun_lines_wgs, _SUN, lw=3.2, zorder=4)
    _plot_lines(ax, shadow_lines_wgs, _SHADOW_ROUTE, lw=3.2, zorder=5)

    start_xy = (CAMPUS_START["lon"], CAMPUS_START["lat"])
    end_xy = (CAMPUS_END["lon"], CAMPUS_END["lat"])
    ax.scatter(*start_xy, s=90, c="#2ECC71", edgecolors="#1B7A40", zorder=6)
    ax.scatter(*end_xy, s=90, c="#E74C3C", edgecolors="#922B21", zorder=6)
    ax.annotate(
        "Start", start_xy, textcoords="offset points", xytext=(6, 6), fontsize=9
    )
    ax.annotate("End", end_xy, textcoords="offset points", xytext=(6, 6), fontsize=9)

    # Clip view to map extent (padded route corridor)
    minx, miny, maxx, maxy = map_bbox
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)

    shadow_pct = 100.0 * result["overall_shadow_ratio"]
    sun_pct = 100.0 - shadow_pct
    local_label = dt.strftime("%H:%M | %d %b %Y")
    info = (
        f"{local_label}\n"
        f"Magdeburg, Germany\n"
        f"Route: {result['total_length_m']:.0f} m\n"
        f"Sun: {sun_pct:.1f}%  |  Shadow: {shadow_pct:.1f}%"
    )
    ax.text(
        0.02,
        0.98,
        info,
        transform=ax.transAxes,
        va="top",
        ha="left",
        fontsize=10,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "alpha": 0.92},
        zorder=7,
    )
    ax.set_title("Shadow Coverage on Walking Route", fontsize=13, pad=10)
    ax.legend(
        handles=[
            plt.Line2D(
                [0], [0], color=_SUN, lw=3, label=f"Route in sun ({sun_pct:.1f}%)"
            ),
            plt.Line2D(
                [0],
                [0],
                color=_SHADOW_ROUTE,
                lw=3,
                label=f"Route in shadow ({shadow_pct:.1f}%)",
            ),
            mpatches.Patch(facecolor=_SHADOW_FILL, alpha=0.32, label="Building shadow"),
            mpatches.Patch(
                facecolor=_BUILDING,
                edgecolor=_BUILDING_EDGE,
                alpha=0.4,
                label="Building",
            ),
            plt.Line2D([0], [0], color=_STREET, lw=1.2, label="Street / way"),
        ],
        title="Shadow analysis",
        loc="lower right",
        fontsize=9,
        framealpha=0.92,
    )

    fig.tight_layout()
    fig.savefig(output, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--buffer-m", type=float, default=50.0)
    p.add_argument(
        "--output",
        type=Path,
        default=Path("tests/artifacts/campus_route_shadows.png"),
    )
    p.add_argument(
        "--with-trees",
        action="store_true",
        help="Include tree canopy shadows (default: buildings only)",
    )
    args = p.parse_args()

    result = plot_campus_route(
        args.output,
        buffer_m=args.buffer_m,
        buildings_only=not args.with_trees,
    )
    shadow_pct = 100.0 * result["overall_shadow_ratio"]
    print(
        f"campus route length={result['total_length_m']:.1f}m  "
        f"shadow={shadow_pct:.1f}%  sun={100.0 - shadow_pct:.1f}%  "
        f"edges={len(result['edges'])}"
    )
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
