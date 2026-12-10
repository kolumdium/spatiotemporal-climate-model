#!/usr/bin/env python3
"""Benchmark on-the-fly static routing shadow queries.

Times a real Magdeburg walk route with ``bbox_buffer_m`` (default 500 m):

* **end-to-end** — full ``compute_static_shadow`` (OSM route + shadow union)
* **shadow-only** — ``get_shadow_union_metric`` on the buffered route bbox
  after the route is already known

Usage (from repo root)::

    uv run python scripts/benchmark_routing_shadows.py
    uv run python scripts/benchmark_routing_shadows.py --buffer-m 500 --reps 3
"""

from __future__ import annotations

import argparse
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import TypeVar

import geopandas as gpd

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

# Same corridor as integration tests (campus / Magdeburg walk).
_ROUTE_START = {"lat": 52.13, "lon": 11.64}
_ROUTE_END = {"lat": 52.14, "lon": 11.65}
_QUERY_DT = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)

_T = TypeVar("_T")


def _time_calls(
    fn: Callable[[], _T], reps: int, *, warmup: bool = True
) -> tuple[float, float, _T]:
    """Return (min_s, avg_s, last_result)."""
    if reps < 1:
        raise ValueError("reps must be >= 1")
    if warmup:
        fn()
    times: list[float] = []
    result: _T | None = None
    for _ in range(reps):
        t0 = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - t0)
    if result is None:
        raise RuntimeError("timing loop produced no result")
    return min(times), sum(times) / len(times), result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--buffer-m", type=float, default=500.0)
    p.add_argument("--reps", type=int, default=3)
    args = p.parse_args()

    settings = get_settings()
    alt, az = get_sun_position(_QUERY_DT, _ROUTE_START["lon"], _ROUTE_START["lat"])
    alt_key, az_key = round_sun_position(alt, az)

    sm = ShadowMap(buildings_path=settings.buildings_path)

    t0 = time.perf_counter()
    _, edges = get_route_edges(
        _ROUTE_START["lat"],
        _ROUTE_START["lon"],
        _ROUTE_END["lat"],
        _ROUTE_END["lon"],
        "walk",
    )
    t_route = time.perf_counter() - t0
    if not edges:
        raise SystemExit("no route found")
    bbox = _bbox_from_edges(edges, buffer_m=args.buffer_m)
    n_buildings = len(gpd.read_file(settings.buildings_path, bbox=bbox))
    route_len = sum(e["length_m"] for e in edges)

    print(f"route {_ROUTE_START} -> {_ROUTE_END}")
    print(f"query {_QUERY_DT.isoformat()}  sun_cell az={az_key} alt={alt_key}")
    print(
        f"bbox_buffer_m={args.buffer_m}  edges={len(edges)}  "
        f"length_m={route_len:.0f}  buildings_in_bbox={n_buildings}"
    )
    print(f"OSM routing (one-shot): {t_route:.3f}s")
    print(f"reps={args.reps} (excl. warmup where noted)")

    def run_e2e():
        sm._cache.clear()
        return compute_shadow_ratio.compute_static_shadow(
            _ROUTE_START,
            _ROUTE_END,
            _QUERY_DT,
            shadow_map=sm,
            buildings_only=True,
            bbox_buffer_m=args.buffer_m,
        )

    e2e_min, e2e_avg, e2e_res = _time_calls(run_e2e, args.reps)

    def run_union():
        sm._cache.clear()
        return sm.get_shadow_union_metric(az_key, alt_key, bbox, True)

    u_min, u_avg, _ = _time_calls(run_union, args.reps)

    print("\n=== end-to-end compute_static_shadow (route + shadows) ===")
    print(
        f"on-the-fly:  min={e2e_min:.3f}s  avg={e2e_avg:.3f}s  "
        f"ratio={e2e_res['overall_shadow_ratio']:.4f}"
    )
    print("\n=== shadow union only (buffered route bbox, route excluded) ===")
    print(f"on-the-fly:  min={u_min:.3f}s  avg={u_avg:.3f}s")


if __name__ == "__main__":
    main()
