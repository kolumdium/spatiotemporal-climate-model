"""Shared FastAPI dependencies: ShadowMap and optional fixture walk graph."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import networkx as nx

from spatiotemporal_climate_model.routing.coolwalks import load_fixture_graph
from spatiotemporal_climate_model.shadow_map.config import get_settings
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap


def fixture_city_dir() -> Path:
    """Resolve the synthetic city fixtures directory.

    Prefer ``SCM_FIXTURE_CITY``. Otherwise use the repo-relative path when the
    package is installed editable from a checkout.
    """
    if env := os.environ.get("SCM_FIXTURE_CITY"):
        return Path(env)
    candidate = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "city"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(
        "Fixture city not found. Set SCM_FIXTURE_CITY to tests/fixtures/city "
        "(or the path baked into the Docker image)."
    )


@lru_cache(maxsize=1)
def get_shadow_map() -> ShadowMap:
    """ShadowMap using ``SCM_DATA_DIR`` / settings, or fixture city if forced."""
    use_fixture = os.environ.get("SCM_USE_FIXTURE_CITY", "").lower() in {
        "1",
        "true",
        "yes",
    }
    if use_fixture:
        city = fixture_city_dir()
        return ShadowMap(
            buildings_path=city / "buildings.geojson",
            trees_path=city / "trees.geojson",
        )

    # get_settings() already honours SCM_DATA_DIR.
    settings = get_settings()
    buildings = settings.buildings_path
    # Fall back to fixture city when Magdeburg FGB is missing (local/dev).
    if not buildings.exists():
        city = fixture_city_dir()
        return ShadowMap(
            buildings_path=city / "buildings.geojson",
            trees_path=city / "trees.geojson",
        )
    return ShadowMap(buildings_path=buildings, trees_path=settings.trees_path)


@lru_cache(maxsize=1)
def get_fixture_graph() -> nx.Graph:
    city = fixture_city_dir()
    return load_fixture_graph(city / "edges.geojson", city / "nodes.geojson")


def nearest_fixture_node(G: nx.Graph, lon: float, lat: float) -> str:
    """Pick the fixture node closest to a WGS84 point."""
    best = None
    best_d2 = float("inf")
    for nid, data in G.nodes(data=True):
        dx = float(data["x"]) - lon
        dy = float(data["y"]) - lat
        d2 = dx * dx + dy * dy
        if d2 < best_d2:
            best_d2 = d2
            best = nid
    if best is None:
        raise ValueError("fixture graph has no nodes")
    return best
