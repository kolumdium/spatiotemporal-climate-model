#!/usr/bin/env python3
"""Smoke-test the API Docker image against fixture-city and Magdeburg campus queries.

Expects a running container at ``SCM_SMOKE_BASE`` (default http://127.0.0.1:8000).
Invoked by ``task docker:smoke``.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CITY = REPO / "tests" / "fixtures" / "city"
BASE = os.environ.get("SCM_SMOKE_BASE", "http://127.0.0.1:8000").rstrip("/")

# OVGU FIN → nearby campus point (same area as campus plot demo)
CAMPUS_A = {"lat": 52.13903912415957, "lon": 11.645740367527532}
CAMPUS_B = {"lat": 52.1402, "lon": 11.6485}


def _request(
    method: str, path: str, body: dict | None = None, timeout: float = 120.0
) -> dict:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def wait_health(retries: int = 60, delay_s: float = 2.0) -> None:
    last_err: Exception | None = None
    for _ in range(retries):
        try:
            payload = _request("GET", "/health", timeout=5.0)
            if payload.get("status") == "ok":
                print("health ok")
                return
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            ConnectionError,
            OSError,
            json.JSONDecodeError,
        ) as exc:
            last_err = exc
        time.sleep(delay_s)
    raise RuntimeError(f"API did not become healthy at {BASE}: {last_err}")


def _rel_lonlat(scenarios: dict, rx: float, ry: float) -> list[float]:
    from pyproj import Transformer

    t = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)
    lon, lat = t.transform(
        scenarios["origin_metric_x"] + rx,
        scenarios["origin_metric_y"] + ry,
    )
    return [lon, lat]


def check_fixture_line(scenarios: dict) -> None:
    c0 = _rel_lonlat(scenarios, 90, 55)
    c1 = _rel_lonlat(scenarios, 170, 55)
    data = _request(
        "POST",
        "/v1/shadow/line",
        {
            "geometry": {"type": "LineString", "coordinates": [c0, c1]},
            "datetime": "2026-06-21T11:00:00Z",
            "altitude_deg": 45,
            "azimuth_deg": 180,
            # Force fixture buildings via empty? Image uses Magdeburg by default.
            # For fixture geometry we still get a valid response; ratios may differ
            # when Magdeburg FGB is loaded. Prefer polygon-export bbox around city.
        },
    )
    assert "segments" in data and data["total_length_m"] > 0
    print(
        f"fixture-ish line: length={data['total_length_m']:.1f} m "
        f"shadow_ratio={data['shadow_ratio']:.2f} kinds="
        f"{sorted({s['kind'] for s in data['segments']})}"
    )


def check_fixture_coolwalks(scenarios: dict) -> None:
    nodes = {
        f["properties"]["id"]: f["geometry"]["coordinates"]
        for f in json.loads((CITY / "nodes.geojson").read_text())["features"]
    }
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    o = nodes[start]
    d = nodes[end]
    data = _request(
        "POST",
        "/v1/route/coolwalks",
        {
            "origin": {"lon": o[0], "lat": o[1]},
            "destination": {"lon": d[0], "lat": d[1]},
            "datetime": "2026-06-21T11:00:00Z",
            "network": "fixture",
            "alpha": 8.0,
            "preference": "shade",
            "altitude_deg": 45,
            "azimuth_deg": 180,
        },
        timeout=180.0,
    )
    cool = data["coolwalks"]
    short = data["shortest"]
    assert cool["length_m"] > 0 and short["length_m"] > 0
    assert cool["sun_length_m"] <= short["sun_length_m"] + 1.0
    sun_data = _request(
        "POST",
        "/v1/route/coolwalks",
        {
            "origin": {"lon": o[0], "lat": o[1]},
            "destination": {"lon": d[0], "lat": d[1]},
            "datetime": "2026-06-21T11:00:00Z",
            "network": "fixture",
            "alpha": 8.0,
            "preference": "sun",
            "altitude_deg": 45,
            "azimuth_deg": 180,
        },
        timeout=180.0,
    )
    assert sun_data["preference"] == "sun"
    assert sun_data["coolwalks"]["sun_length_m"] >= cool["sun_length_m"] - 1.0
    print(
        f"fixture CoolWalks: short_sun={short['sun_length_m']:.1f} "
        f"shade_sun={cool['sun_length_m']:.1f} "
        f"sun_pref_sun={sun_data['coolwalks']['sun_length_m']:.1f} "
        f"saved={data['sun_saved_vs_shortest_m']:.1f}"
    )


def check_campus_line() -> None:
    """Magdeburg buildings (baked into image): short campus line shadow query."""
    body = {
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [CAMPUS_A["lon"], CAMPUS_A["lat"]],
                [CAMPUS_B["lon"], CAMPUS_B["lat"]],
            ],
        },
        "datetime": "2026-06-21T11:00:00Z",
        "bbox_buffer_m": 80,
    }
    data = _request("POST", "/v1/shadow/line", body, timeout=180.0)
    assert data["total_length_m"] > 50
    assert 0.0 <= data["shadow_ratio"] <= 1.0
    assert data["segments"]
    print(
        f"campus line: length={data['total_length_m']:.1f} m "
        f"shadow_ratio={data['shadow_ratio']:.2f} "
        f"building={data.get('building_length_m', 0):.1f}"
    )


def check_campus_shadow_export() -> None:
    pad = 0.002
    bbox = [
        CAMPUS_A["lon"] - pad,
        CAMPUS_A["lat"] - pad,
        CAMPUS_B["lon"] + pad,
        CAMPUS_B["lat"] + pad,
    ]
    data = _request(
        "POST",
        "/v1/shadow/polygon-export",
        {
            "bbox": bbox,
            "datetime": "2026-06-21T11:00:00Z",
            "simplify_m": 1.0,
        },
        timeout=180.0,
    )
    assert data["geometry"]["type"]
    print(f"campus shadow export: type={data['geometry']['type']}")


def main() -> None:
    scenarios = json.loads((CITY / "scenarios.json").read_text())
    wait_health()
    check_fixture_coolwalks(scenarios)
    check_fixture_line(scenarios)
    check_campus_line()
    check_campus_shadow_export()
    print("docker smoke OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"docker smoke FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
