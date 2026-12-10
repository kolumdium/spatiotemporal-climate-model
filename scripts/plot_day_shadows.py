#!/usr/bin/env python3
"""Render a campus-bbox day shadow GIF (on-the-fly) under tests/artifacts/.

Uses Magdeburg LAT/LON from config, a half-size bbox (default 400 m), and a
single summer day sampled every ``--step-minutes`` (default 30) to keep runtime
reasonable versus a full-city / 1-minute animation.
"""

from __future__ import annotations

import argparse
import math
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd

from spatiotemporal_climate_model.shadow_map.config import LAT, LON, get_settings
from spatiotemporal_climate_model.shadow_map.create_shadow_slide_visualization import (
    compute_day_positions,
    create_shadow_slide,
)


def _bbox_around(
    lon: float, lat: float, half_m: float
) -> tuple[float, float, float, float]:
    dlat = half_m / 110540
    dlon = half_m / (111320 * abs(math.cos(math.radians(lat))))
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--half-m", type=float, default=400.0, help="Half bbox size in metres"
    )
    p.add_argument("--step-minutes", type=int, default=30)
    p.add_argument("--interval-ms", type=int, default=250)
    p.add_argument(
        "--date",
        default="2026-06-30",
        help="UTC calendar day YYYY-MM-DD (sunrise-sunset window via ALT_MIN)",
    )
    p.add_argument(
        "--output",
        type=Path,
        default=Path("tests/artifacts/day_shadows.gif"),
    )
    args = p.parse_args()

    day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start = day.replace(hour=4, minute=0)
    end = day.replace(hour=21, minute=0)

    settings = get_settings()
    bbox = _bbox_around(LON, LAT, args.half_m)
    buildings = gpd.read_file(settings.buildings_path, bbox=bbox)
    if buildings.empty:
        raise SystemExit(f"no buildings in campus bbox {bbox}")

    positions = compute_day_positions(start, end, args.step_minutes)
    if not positions:
        raise SystemExit("no sun positions above ALT_MIN for this window")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    create_shadow_slide(
        buildings,
        positions,
        str(args.output),
        interval_ms=args.interval_ms,
    )
    print(
        f"wrote {args.output}  buildings={len(buildings)}  "
        f"frames={len(positions)}  bbox_half_m={args.half_m}"
    )


if __name__ == "__main__":
    main()
