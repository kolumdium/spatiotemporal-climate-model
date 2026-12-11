"""Shade-aware routing (CoolWalks-style weighted shortest paths)."""

from spatiotemporal_climate_model.routing.coolwalks import (
    coolwalks_route,
    load_fixture_graph,
    stamp_edge_shade,
)

__all__ = [
    "coolwalks_route",
    "load_fixture_graph",
    "stamp_edge_shade",
]
