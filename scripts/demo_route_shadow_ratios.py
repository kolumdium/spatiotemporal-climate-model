#!/usr/bin/env python3
"""Print static and dynamic shadow percentages for a Magdeburg walk route.

Also writes a simple route+shadow sketch PNG under tests/artifacts/ unless
``--no-plot`` is set.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import matplotlib.pyplot as plt

from spatiotemporal_climate_model.shadow_map import compute_shadow_ratio
from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from spatiotemporal_climate_model.shadow_map.compute_shadow_ratio import (
    _bbox_from_edges,
)
from spatiotemporal_climate_model.shadow_map.config import get_settings
from spatiotemporal_climate_model.shadow_map.osm_routing import get_route_edges
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

_ROUTE_START = {"lat": 52.13, "lon": 11.64}
_ROUTE_END = {"lat": 52.14, "lon": 11.65}
_QUERY_DT = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)


def _plot_route_sketch(
    edges: list[dict],
    union,
    output: Path,
    title: str,
) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 8), facecolor="#FFFFFF")
    ax.set_facecolor("#E8E4DC")
    ax.set_aspect("equal")
    ax.axis("off")

    if union is not None and not union.is_empty:
        try:
            import geopandas as gpd

            gpd.GeoSeries([union], crs="EPSG:25832").to_crs("EPSG:4326").plot(
                ax=ax, color="#4A4A4A", alpha=0.45, zorder=1
            )
        except (TypeError, ValueError):
            pass

    for e in edges:
        xs, ys = zip(*e["geometry"].coords, strict=True)
        ax.plot(xs, ys, color="#C0392B", linewidth=2.0, zorder=2)

    ax.set_title(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(output, dpi=120, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--buffer-m", type=float, default=500.0)
    p.add_argument("--no-plot", action="store_true")
    p.add_argument(
        "--output",
        type=Path,
        default=Path("tests/artifacts/route_shadow_sketch.png"),
    )
    args = p.parse_args()

    settings = get_settings()
    sm = ShadowMap(buildings_path=settings.buildings_path)

    static = compute_shadow_ratio.compute_static_shadow(
        _ROUTE_START,
        _ROUTE_END,
        _QUERY_DT,
        shadow_map=sm,
        buildings_only=True,
        bbox_buffer_m=args.buffer_m,
    )
    dynamic = compute_shadow_ratio.compute_dynamic_shadow(
        _ROUTE_START,
        _ROUTE_END,
        _QUERY_DT,
        shadow_map=sm,
        buildings_only=True,
    )

    static_pct = 100.0 * static["overall_shadow_ratio"]
    dynamic_pct = 100.0 * dynamic["overall_shadow_ratio"]
    sunlit_static = 100.0 - static_pct
    sunlit_dynamic = 100.0 - dynamic_pct

    print(f"route {_ROUTE_START} -> {_ROUTE_END}")
    print(f"query {_QUERY_DT.isoformat()}  buffer_m={args.buffer_m}")
    print(
        f"static:  length_m={static['total_length_m']:.0f}  "
        f"edges={len(static['edges'])}  "
        f"in_shadow={static_pct:.1f}%  sunlit={sunlit_static:.1f}%"
    )
    print(
        f"dynamic: length_m={dynamic['total_length_m']:.0f}  "
        f"edges={len(dynamic['edges'])}  "
        f"in_shadow={dynamic_pct:.1f}%  sunlit={sunlit_dynamic:.1f}%"
    )

    if not args.no_plot:
        alt, az = get_sun_position(_QUERY_DT, _ROUTE_START["lon"], _ROUTE_START["lat"])
        alt_key, az_key = round_sun_position(alt, az)
        _, edges = get_route_edges(
            _ROUTE_START["lat"],
            _ROUTE_START["lon"],
            _ROUTE_END["lat"],
            _ROUTE_END["lon"],
            "walk",
        )
        bbox = _bbox_from_edges(edges, buffer_m=args.buffer_m)
        sm._cache.clear()
        union = sm.get_shadow_union_metric(az_key, alt_key, bbox, True)
        _plot_route_sketch(
            edges,
            union,
            args.output,
            title=(f"Static shadow {static_pct:.1f}%  (az={az_key}° alt={alt_key}°)"),
        )
        print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
