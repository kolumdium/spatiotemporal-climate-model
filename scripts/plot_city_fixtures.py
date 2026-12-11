#!/usr/bin/env python3
"""Visualize the synthetic fixture city used by coverage / CoolWalks tests.

Writes under ``tests/artifacts/city/``:

- ``city_overview.png`` — rows per CoolWalks destination x seasonal columns with
  shortest + shade/sun CoolWalks (L-warehouse → skew_office / round_tank).
- ``city_line_segments.png`` — arbitrary diagonal line: building / shadow / sun.
- ``city_polygons.png`` — circle / square / rectangle shadow coverage per season.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from shapely.geometry import LineString, Point, box, mapping, shape

from spatiotemporal_climate_model.routing.coolwalks import (
    coolwalks_route,
    load_fixture_graph,
)
from spatiotemporal_climate_model.shadow_map.config import LOCAL_METRIC_CRS, SOURCE_CRS
from spatiotemporal_climate_model.shadow_map.coverage import (
    analyze_line,
    analyze_polygon,
    export_shadow_polygon,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

CITY = Path("tests/fixtures/city")
OUT = Path("tests/artifacts/city")
DT = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)

_MAP_BG = "#FFFFFF"
_BUILDING = "#CFC6B8"
_BUILDING_EDGE = "#7A736A"
_SHADOW_FILL = "#6E6E6E"
_STREET = "#B0AAA0"
_PROBE_IN = "#C0392B"
_PROBE_OUT = "#27AE60"
_SHORTEST = "#1F4E79"
_COOLWALKS = "#E67E22"
_SUNWALKS = "#F1C40F"
_SEG_BUILDING = "#2C3E50"
_SEG_SHADE = "#C0392B"
_SEG_SUN = "#4A90D9"
_POLY_OUTLINE = {
    "square": "#8E44AD",
    "rectangle": "#16A085",
    "circle": "#2980B9",
}
_POLY_SHADOW = "#E74C3C"
_POLY_BUILDING = "#2C3E50"
_POLY_SUN = "#F1C40F"


def _shadow_map() -> ShadowMap:
    return ShadowMap(
        buildings_path=CITY / "buildings.geojson",
        trees_path=CITY / "trees.geojson",
    )


def _load_scenarios() -> dict:
    return json.loads((CITY / "scenarios.json").read_text())


def _city_bbox(
    nodes: gpd.GeoDataFrame, pad: float = 0.0005
) -> tuple[float, float, float, float]:
    minx, miny, maxx, maxy = nodes.total_bounds
    return (minx - pad, miny - pad, maxx + pad, maxy + pad)


def _plot_base(
    ax, buildings, shadow_union_wgs, edges, *, label_buildings: bool
) -> None:
    ax.set_facecolor(_MAP_BG)
    ax.set_aspect("equal")
    ax.axis("off")

    if shadow_union_wgs is not None and not shadow_union_wgs.is_empty:
        gpd.GeoSeries([shadow_union_wgs], crs=SOURCE_CRS).plot(
            ax=ax,
            facecolor=(*to_rgb(_SHADOW_FILL), 0.35),
            edgecolor="none",
            zorder=1,
        )

    if not buildings.empty:
        buildings.plot(
            ax=ax,
            facecolor=(*to_rgb(_BUILDING), 0.85),
            edgecolor=_BUILDING_EDGE,
            linewidth=0.6,
            zorder=2,
        )
        if label_buildings:
            for _, row in buildings.iterrows():
                c = row.geometry.centroid
                ax.annotate(
                    str(row.get("label", "")),
                    (c.x, c.y),
                    ha="center",
                    va="center",
                    fontsize=5.5,
                    color="#333333",
                    zorder=3,
                )

    if not edges.empty:
        edges.plot(ax=ax, color=_STREET, linewidth=0.45, alpha=0.75, zorder=4)


def _draw_path_lines(
    ax, path: dict, color: str, lw: float, z: int, *, ls: str = "-"
) -> None:
    geom = shape(path["geometry"])
    if geom.geom_type == "LineString":
        lines = [geom]
    else:
        lines = list(getattr(geom, "geoms", []))
    for line in lines:
        xs, ys = zip(*line.coords, strict=True)
        ax.plot(
            xs,
            ys,
            color=color,
            linewidth=lw,
            linestyle=ls,
            zorder=z,
            solid_capstyle="round",
            alpha=0.95,
        )


def _mark_od(ax, G, start, end, *, end_label: str = "end") -> None:
    ax.scatter(
        [G.nodes[start]["x"]],
        [G.nodes[start]["y"]],
        c="#27AE60",
        s=70,
        zorder=10,
        edgecolors="white",
        linewidths=0.8,
        marker="o",
    )
    ax.scatter(
        [G.nodes[end]["x"]],
        [G.nodes[end]["y"]],
        c="#8E44AD",
        s=70,
        zorder=10,
        edgecolors="white",
        linewidths=0.8,
        marker="s",
    )
    ax.annotate(
        "start",
        (G.nodes[start]["x"], G.nodes[start]["y"]),
        textcoords="offset points",
        xytext=(-18, 8),
        fontsize=7,
        color="#196F3D",
    )
    ax.annotate(
        end_label,
        (G.nodes[end]["x"], G.nodes[end]["y"]),
        textcoords="offset points",
        xytext=(6, 8),
        fontsize=7,
        color="#6C3483",
    )


def _query_polygon_metric(spec: dict, ox: float, oy: float):
    """Build a metric-CRS shapely polygon from a scenarios query_polygons entry."""
    cx, cy = ox + spec["center_rel"][0], oy + spec["center_rel"][1]
    kind = spec["type"]
    if kind == "square":
        s = spec["size_m"] / 2.0
        return box(cx - s, cy - s, cx + s, cy + s)
    if kind == "rectangle":
        w, h = spec["width_m"] / 2.0, spec["height_m"] / 2.0
        return box(cx - w, cy - h, cx + w, cy + h)
    if kind == "circle":
        return Point(cx, cy).buffer(spec["radius_m"], resolution=48)
    raise ValueError(f"unknown polygon type {kind}")


def plot_overview(output: Path) -> Path:
    scenarios = _load_scenarios()
    seasons = scenarios.get("seasons") or [scenarios["sun_static"]]
    routes = scenarios.get("coolwalks_routes") or [scenarios["coolwalks"]]
    sm = _shadow_map()
    buildings = gpd.read_file(CITY / "buildings.geojson")
    nodes = gpd.read_file(CITY / "nodes.geojson")
    edges = gpd.read_file(CITY / "edges.geojson")
    G = load_fixture_graph(CITY / "edges.geojson", CITY / "nodes.geojson")
    bbox = _city_bbox(nodes)

    n_rows = len(routes)
    n_cols = len(seasons)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(
        n_rows,
        n_cols,
        figsize=(6.2 * n_cols, 6.4 * n_rows),
        facecolor=_MAP_BG,
        sharex=True,
        sharey=True,
        squeeze=False,
    )

    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    expect_in = {
        "in_cast_shadow_north_of_building",
        "inside_building_footprint",
    }

    for r_idx, route in enumerate(routes):
        start = route["start"]
        end = route["end"]
        dest_name = route.get("to", "end")
        for c_idx, season in enumerate(seasons):
            ax = axes[r_idx][c_idx]
            az = season["azimuth_deg"]
            alt = season["altitude_deg"]
            exported = export_shadow_polygon(
                bbox,
                DT,
                shadow_map=sm,
                altitude_deg=alt,
                azimuth_deg=az,
            )
            shadow_wgs = shape(exported["geometry"])
            _plot_base(
                ax,
                buildings,
                shadow_wgs,
                edges,
                label_buildings=(r_idx == 0 and c_idx == 0),
            )

            cw_shade = coolwalks_route(
                G,
                start,
                end,
                DT,
                shadow_map=sm,
                alpha=8.0,
                preference="shade",
                altitude_deg=alt,
                azimuth_deg=az,
            )
            cw_sun = coolwalks_route(
                G,
                start,
                end,
                DT,
                shadow_map=sm,
                alpha=8.0,
                preference="sun",
                altitude_deg=alt,
                azimuth_deg=az,
            )
            _draw_path_lines(ax, cw_shade["shortest"], _SHORTEST, 3.6, 6, ls="--")
            _draw_path_lines(ax, cw_shade["coolwalks"], _COOLWALKS, 2.8, 7, ls="-")
            _draw_path_lines(ax, cw_sun["coolwalks"], _SUNWALKS, 2.4, 8, ls="-")
            _mark_od(ax, G, start, end, end_label=dest_name)

            if r_idx == 0 and c_idx == 0:
                for name, (rx, ry) in scenarios["probe_points_metric_rel"].items():
                    p_m = Point(ox + rx, oy + ry)
                    p_wgs = reproject_geoms(
                        [p_m], source_crs=LOCAL_METRIC_CRS, target_crs=SOURCE_CRS
                    )[0]
                    covered = name in expect_in
                    ax.scatter(
                        [p_wgs.x],
                        [p_wgs.y],
                        c=_PROBE_IN if covered else _PROBE_OUT,
                        s=36,
                        zorder=8,
                        edgecolors="white",
                        linewidths=0.5,
                    )

            route_label = f"{route.get('from', 'start')} → {dest_name}"
            ax.set_title(
                f"{route_label}  |  {season['name']}  az={az:g}  alt={alt:g}\n"
                f"shortest sun {cw_shade['shortest']['sun_length_m']:.0f} m  |  "
                f"shade-pref sun {cw_shade['coolwalks']['sun_length_m']:.0f} m  |  "
                f"sun-pref sun {cw_sun['coolwalks']['sun_length_m']:.0f} m",
                fontsize=8,
            )

    axes[0][0].legend(
        handles=[
            mpatches.Patch(
                facecolor=_BUILDING, edgecolor=_BUILDING_EDGE, label="Buildings"
            ),
            mpatches.Patch(facecolor=_SHADOW_FILL, alpha=0.45, label="Cast shadow"),
            Line2D([0], [0], color=_STREET, lw=1.5, label="Walk grid"),
            Line2D([0], [0], color=_SHORTEST, lw=3, ls="--", label="Shortest"),
            Line2D(
                [0], [0], color=_COOLWALKS, lw=3, label="Shade-pref CoolWalks alpha=8"
            ),
            Line2D([0], [0], color=_SUNWALKS, lw=3, label="Sun-pref CoolWalks alpha=8"),
            Line2D(
                [0],
                [0],
                marker="o",
                color="w",
                markerfacecolor="#27AE60",
                markersize=8,
                label="Start (L-warehouse)",
            ),
            Line2D(
                [0],
                [0],
                marker="s",
                color="w",
                markerfacecolor="#8E44AD",
                markersize=8,
                label="Destination",
            ),
        ],
        loc="lower left",
        fontsize=7,
        framealpha=0.9,
    )

    dests = ", ".join(r.get("to", r["end"]) for r in routes)
    fig.suptitle(
        f"Synthetic city ({len(buildings)} buildings, "
        f"{scenarios.get('grid_step_m', '?')} m grid) — "
        f"l_warehouse → {dests}",
        fontsize=13,
        y=0.995,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    fig.savefig(output, dpi=140, bbox_inches="tight")
    plt.close(fig)
    return output


def plot_polygons(output: Path) -> Path:
    """Square / rectangle / circle query polygons with shadow intersection per season."""
    scenarios = _load_scenarios()
    seasons = scenarios.get("seasons") or [scenarios["sun_static"]]
    specs = scenarios["query_polygons"]
    sm = _shadow_map()
    buildings = gpd.read_file(CITY / "buildings.geojson")
    nodes = gpd.read_file(CITY / "nodes.geojson")
    edges = gpd.read_file(CITY / "edges.geojson")
    bbox = _city_bbox(nodes)
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]

    polys_wgs = {}
    for name, spec in specs.items():
        poly_m = _query_polygon_metric(spec, ox, oy)
        polys_wgs[name] = reproject_geoms(
            [poly_m], source_crs=LOCAL_METRIC_CRS, target_crs=SOURCE_CRS
        )[0]

    output.parent.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(
        1,
        len(seasons),
        figsize=(6.2 * len(seasons), 7.2),
        facecolor=_MAP_BG,
        sharex=True,
        sharey=True,
    )
    if len(seasons) == 1:
        axes = [axes]

    summary = {}
    for i, (ax, season) in enumerate(zip(axes, seasons, strict=True)):
        az, alt = season["azimuth_deg"], season["altitude_deg"]
        exported = export_shadow_polygon(
            bbox, DT, shadow_map=sm, altitude_deg=alt, azimuth_deg=az
        )
        shadow_wgs = shape(exported["geometry"])
        _plot_base(ax, buildings, shadow_wgs, edges, label_buildings=(i == 0))

        season_stats = {}
        region_colors = {
            "building": _POLY_BUILDING,
            "shadow": _POLY_SHADOW,
            "sun": _POLY_SUN,
        }
        for name, poly_wgs in polys_wgs.items():
            result = analyze_polygon(
                poly_wgs,
                DT,
                shadow_map=sm,
                altitude_deg=alt,
                azimuth_deg=az,
            )
            season_stats[name] = {
                "shadow_ratio": result["shadow_ratio"],
                "building_area_m2": result["building_area_m2"],
                "shadow_area_m2": result["shadow_area_m2"],
                "sun_area_m2": result["sun_area_m2"],
                "total_area_m2": result["total_area_m2"],
            }
            gpd.GeoSeries([poly_wgs], crs=SOURCE_CRS).plot(
                ax=ax,
                facecolor="none",
                edgecolor=_POLY_OUTLINE[name],
                linewidth=2.0,
                zorder=8,
            )
            for reg in result["regions"]:
                geom = shape(reg["geometry"])
                if geom.is_empty:
                    continue
                gpd.GeoSeries([geom], crs=SOURCE_CRS).plot(
                    ax=ax,
                    facecolor=(*to_rgb(region_colors[reg["kind"]]), 0.55),
                    edgecolor="none",
                    zorder=7,
                )

        summary[season["name"]] = season_stats
        ratios = "  ".join(
            f"{n[0]}={season_stats[n]['shadow_ratio']:.2f}" for n in specs
        )
        ax.set_title(
            f"{season['name']}  az={az:g}  alt={alt:g}\noutdoor shadow ratios: {ratios}",
            fontsize=10,
        )

    axes[0].legend(
        handles=[
            mpatches.Patch(facecolor=_SHADOW_FILL, alpha=0.45, label="Cast shadow"),
            mpatches.Patch(
                facecolor=(*to_rgb(_POLY_BUILDING), 0.55), label="Region: building"
            ),
            mpatches.Patch(
                facecolor=(*to_rgb(_POLY_SHADOW), 0.55), label="Region: shadow"
            ),
            mpatches.Patch(facecolor=(*to_rgb(_POLY_SUN), 0.55), label="Region: sun"),
            mpatches.Patch(
                facecolor="none", edgecolor=_POLY_OUTLINE["square"], label="Square"
            ),
            mpatches.Patch(
                facecolor="none",
                edgecolor=_POLY_OUTLINE["rectangle"],
                label="Rectangle",
            ),
            mpatches.Patch(
                facecolor="none", edgecolor=_POLY_OUTLINE["circle"], label="Circle"
            ),
        ],
        loc="lower left",
        fontsize=7,
        framealpha=0.9,
    )
    fig.suptitle(
        "Polygon coverage (building / shadow / sun) - square / rectangle / circle",
        fontsize=13,
        y=0.98,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(output, dpi=140, bbox_inches="tight")
    plt.close(fig)
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2))
    return output


def plot_line_segments(output: Path) -> Path:
    scenarios = _load_scenarios()
    summer = scenarios.get("seasons", [scenarios["sun_static"]])[0]
    az, alt = summer["azimuth_deg"], summer["altitude_deg"]
    diag = scenarios["diagonal_line_rel"]

    sm = _shadow_map()
    buildings = gpd.read_file(CITY / "buildings.geojson")
    nodes = gpd.read_file(CITY / "nodes.geojson")
    edges = gpd.read_file(CITY / "edges.geojson")

    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    line_m = LineString([
        (ox + diag["start_rel"][0], oy + diag["start_rel"][1]),
        (ox + diag["end_rel"][0], oy + diag["end_rel"][1]),
    ])
    line = reproject_geoms(
        [line_m], source_crs=LOCAL_METRIC_CRS, target_crs=SOURCE_CRS
    )[0]
    result = analyze_line(
        line,
        DT,
        shadow_map=sm,
        altitude_deg=alt,
        azimuth_deg=az,
    )

    bbox = _city_bbox(nodes)
    exported = export_shadow_polygon(
        bbox, DT, shadow_map=sm, altitude_deg=alt, azimuth_deg=az
    )
    shadow_wgs = shape(exported["geometry"])

    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 7.5), facecolor=_MAP_BG)
    _plot_base(ax, buildings, shadow_wgs, edges, label_buildings=True)

    colors = {
        "building": _SEG_BUILDING,
        "shadow": _SEG_SHADE,
        "sun": _SEG_SUN,
    }
    for seg in result["segments"]:
        geom = shape(seg["geometry"])
        xs, ys = zip(*geom.coords, strict=True)
        ax.plot(
            xs,
            ys,
            color=colors[seg["kind"]],
            linewidth=4.5,
            solid_capstyle="round",
            zorder=7,
        )

    ax.set_title(
        "Arbitrary diagonal line (not grid-aligned)  |  "
        f"building={result['building_length_m']:.1f} m  "
        f"shadow={result['shadow_length_m']:.1f} m  "
        f"sun={result['sun_length_m']:.1f} m",
        fontsize=11,
    )
    ax.legend(
        handles=[
            Line2D([0], [0], color=_SEG_BUILDING, lw=4, label="Building"),
            Line2D([0], [0], color=_SEG_SHADE, lw=4, label="Shadow"),
            Line2D([0], [0], color=_SEG_SUN, lw=4, label="Sun"),
            mpatches.Patch(facecolor=_SHADOW_FILL, alpha=0.45, label="Cast shadow"),
        ],
        loc="lower left",
        fontsize=8,
        framealpha=0.9,
    )
    fig.tight_layout()
    fig.savefig(output, dpi=140, bbox_inches="tight")
    plt.close(fig)

    summary = {
        "line": mapping(line),
        "building_length_m": result["building_length_m"],
        "shadow_length_m": result["shadow_length_m"],
        "sun_length_m": result["sun_length_m"],
        "shadow_ratio": result["shadow_ratio"],
        "n_segments": len(result["segments"]),
        "segment_kinds": [s["kind"] for s in result["segments"]],
    }
    output.with_suffix(".json").write_text(json.dumps(summary, indent=2))
    return output


def main() -> None:
    overview = plot_overview(OUT / "city_overview.png")
    segments = plot_line_segments(OUT / "city_line_segments.png")
    polygons = plot_polygons(OUT / "city_polygons.png")
    print(f"wrote {overview}")
    print(f"wrote {segments}")
    print(f"wrote {segments.with_suffix('.json')}")
    print(f"wrote {polygons}")
    print(f"wrote {polygons.with_suffix('.json')}")


if __name__ == "__main__":
    main()
