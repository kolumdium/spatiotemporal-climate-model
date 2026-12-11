"""FastAPI application factory for shadow coverage and CoolWalks routing."""

from __future__ import annotations

from fastapi import FastAPI

from spatiotemporal_climate_model.api.routers import route, shadow


def create_app() -> FastAPI:
    app = FastAPI(
        title="Spatiotemporal Climate Model API",
        description=(
            "Shadow coverage for lines/polygons/routes and CoolWalks-style "
            "shade-aware pedestrian routing."
        ),
        version="0.5.0",
    )
    app.include_router(shadow.router)
    app.include_router(route.router)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
