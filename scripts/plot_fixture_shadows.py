#!/usr/bin/env python3
"""Render fixture shadow PNG + Magdeburg-season GIF under tests/artifacts/."""

from __future__ import annotations

import sys
from pathlib import Path

import geopandas as gpd

from spatiotemporal_climate_model.shadow_map.shadow_visualization import (
    animate_shadows,
    plot_shadows,
)

# Allow importing tests.sun_positions when run as a script from the repo root.
_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tests.sun_positions import MAGDEBURG_SEASONAL  # noqa: E402


def main() -> None:
    out = Path("tests/artifacts")
    out.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file("tests/fixtures/buildings.geojson")

    png = plot_shadows(gdf, 90, 45, out / "fixture_shadows_az90_alt45.png")
    gif = animate_shadows(
        gdf,
        [(az, alt) for _, az, alt in MAGDEBURG_SEASONAL],
        out / "fixture_shadows_magdeburg.gif",
        labels=[name for name, _, _ in MAGDEBURG_SEASONAL],
    )
    print(f"wrote {png}")
    print(f"wrote {gif}")


if __name__ == "__main__":
    main()
