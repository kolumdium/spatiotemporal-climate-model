"""FastAPI application factory for shadow coverage and CoolWalks routing."""

from __future__ import annotations

from fastapi import FastAPI

from spatiotemporal_climate_model.api.routers import route, shadow

OPENAPI_TAGS = [
    {
        "name": "shadow",
        "description": (
            "Classify outdoor shade from building (and optional tree) footprints "
            "at a given datetime. Coverage is reported as building / cast shadow / sun. "
            "Sun position is computed from the request time unless altitude/azimuth "
            "overrides are provided."
        ),
    },
    {
        "name": "route",
        "description": (
            "Pedestrian pathfinding on a walk network. Use the fixture city graph "
            "for local demos, or OSM for live street networks. CoolWalks weights "
            "edges as shade_len + alpha * sun_len (shade preference) or the swapped "
            "formula for sun preference (alpha=1 is length-shortest)."
        ),
    },
    {
        "name": "health",
        "description": "Process liveness probes.",
    },
]


def create_app() -> FastAPI:
    app = FastAPI(
        title="Spatiotemporal Climate Model API",
        description=(
            "HTTP API for spatiotemporal shade analysis and shade-aware walking routes.\n\n"
            "## Shadow coverage\n"
            "Given GeoJSON geometry and a datetime, endpoints cast building/tree "
            "shadows for the sun position and report how much of the query is in "
            "**building**, **shadow**, or **sun**. Building footprints take priority "
            "over cast shadow.\n\n"
            "## Routing\n"
            "Shortest-path and CoolWalks endpoints stamp shade fractions onto walk-graph "
            "edges, then return a path plus sun/shade length metrics. "
            "`network=fixture` snaps to the bundled demo city; `network=osm` builds "
            "a walk graph between the origin and destination via OpenStreetMap.\n\n"
            "## Common options\n"
            "- **datetime** — evaluation time (UTC if naive).\n"
            "- **buildings_only** — when true, ignore tree canopy shadows.\n"
            "- **bbox_buffer_m** — metres of padding around the query bbox when "
            "loading footprints.\n"
            "- **altitude_deg / azimuth_deg** — optional fixed sun angles (must be "
            "set together); skips ephemeris (useful in tests)."
        ),
        version="0.5.0",
        openapi_tags=OPENAPI_TAGS,
    )
    app.include_router(shadow.router)
    app.include_router(route.router)

    @app.get(
        "/health",
        summary="Liveness check",
        description="Returns `{status: ok}` when the process is up. Does not verify data loads.",
        tags=["health"],
    )
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
