"""FastAPI TestClient checks against the synthetic fixture city."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

CITY = Path(__file__).parent / "fixtures" / "city"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SCM_USE_FIXTURE_CITY", "1")
    monkeypatch.setenv("SCM_FIXTURE_CITY", str(CITY))
    from spatiotemporal_climate_model.api import deps
    from spatiotemporal_climate_model.api.app import create_app

    deps.get_shadow_map.cache_clear()
    deps.get_fixture_graph.cache_clear()
    return TestClient(create_app())


@pytest.fixture
def scenarios() -> dict:
    return json.loads((CITY / "scenarios.json").read_text())


def _rel_to_lonlat(scenarios: dict, rx: float, ry: float) -> list[float]:
    from pyproj import Transformer

    t = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)
    lon, lat = t.transform(
        scenarios["origin_metric_x"] + rx,
        scenarios["origin_metric_y"] + ry,
    )
    return [lon, lat]


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_shadow_line_cast_corridor(client, scenarios):
    c0 = _rel_to_lonlat(scenarios, 90, 55)
    c1 = _rel_to_lonlat(scenarios, 170, 55)
    body = {
        "geometry": {"type": "LineString", "coordinates": [c0, c1]},
        "datetime": "2026-06-21T11:00:00Z",
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    r = client.post("/v1/shadow/line", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["shadow_ratio"] > 0.8
    assert data["segments"]
    assert all("kind" in s for s in data["segments"])


def test_shadow_line_diagonal_building_priority(client, scenarios):
    diag = scenarios["diagonal_line_rel"]
    c0 = _rel_to_lonlat(scenarios, *diag["start_rel"])
    c1 = _rel_to_lonlat(scenarios, *diag["end_rel"])
    body = {
        "geometry": {"type": "LineString", "coordinates": [c0, c1]},
        "datetime": "2026-06-21T11:00:00Z",
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    r = client.post("/v1/shadow/line", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    kinds = {s["kind"] for s in data["segments"]}
    assert "building" in kinds
    assert data["building_length_m"] > 0


def test_shadow_polygon_export_requires_bbox(client, scenarios):
    nodes = json.loads((CITY / "nodes.geojson").read_text())
    xs = [f["geometry"]["coordinates"][0] for f in nodes["features"]]
    ys = [f["geometry"]["coordinates"][1] for f in nodes["features"]]
    body = {
        "bbox": [min(xs), min(ys), max(xs), max(ys)],
        "datetime": "2026-06-21T11:00:00Z",
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    r = client.post("/v1/shadow/polygon-export", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["geometry"]["type"]


def test_route_coolwalks_fixture(client, scenarios):
    nodes = {
        f["properties"]["id"]: f["geometry"]["coordinates"]
        for f in json.loads((CITY / "nodes.geojson").read_text())["features"]
    }
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    o = nodes[start]
    d = nodes[end]
    body = {
        "origin": {"lon": o[0], "lat": o[1]},
        "destination": {"lon": d[0], "lat": d[1]},
        "datetime": "2026-06-21T11:00:00Z",
        "network": "fixture",
        "alpha": 8.0,
        "preference": "shade",
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    r = client.post("/v1/route/coolwalks", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["preference"] == "shade"
    assert "coolwalks" in data and "shortest" in data
    assert data["coolwalks"]["sun_length_m"] <= data["shortest"]["sun_length_m"] + 1e-3


def test_route_coolwalks_sun_preference(client, scenarios):
    nodes = {
        f["properties"]["id"]: f["geometry"]["coordinates"]
        for f in json.loads((CITY / "nodes.geojson").read_text())["features"]
    }
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    o = nodes[start]
    d = nodes[end]
    base = {
        "origin": {"lon": o[0], "lat": o[1]},
        "destination": {"lon": d[0], "lat": d[1]},
        "datetime": "2026-06-21T11:00:00Z",
        "network": "fixture",
        "alpha": 8.0,
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    shade = client.post("/v1/route/coolwalks", json={**base, "preference": "shade"})
    sun = client.post("/v1/route/coolwalks", json={**base, "preference": "sun"})
    assert shade.status_code == 200, shade.text
    assert sun.status_code == 200, sun.text
    shade_data = shade.json()
    sun_data = sun.json()
    assert sun_data["preference"] == "sun"
    assert (
        sun_data["coolwalks"]["sun_length_m"] > shade_data["coolwalks"]["sun_length_m"]
    )


def test_shadow_route_dynamic_mode(client, scenarios):
    c0 = _rel_to_lonlat(scenarios, 90, 55)
    c1 = _rel_to_lonlat(scenarios, 130, 55)
    c2 = _rel_to_lonlat(scenarios, 170, 55)
    body = {
        "geometry": {
            "type": "MultiLineString",
            "coordinates": [[c0, c1], [c1, c2]],
        },
        "datetime": "2026-06-21T11:00:00Z",
        "mode": "dynamic",
        "walk_speed_kph": 5.0,
        "altitude_deg": 45,
        "azimuth_deg": 180,
    }
    r = client.post("/v1/shadow/route", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] == "dynamic"
    assert len(data["edges"]) == 2
    assert data["edges"][1]["eval_datetime"] > data["edges"][0]["eval_datetime"]
