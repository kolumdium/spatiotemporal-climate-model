"""Golden-ish tests on the synthetic Magdeburg-area fixture city."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point, box, shape

from spatiotemporal_climate_model.routing.coolwalks import (
    coolwalks_route,
    load_fixture_graph,
)
from spatiotemporal_climate_model.shadow_map.coverage import (
    analyze_line,
    analyze_polygon,
    analyze_route_lines,
    export_shadow_polygon,
)
from spatiotemporal_climate_model.shadow_map.geo_utils import reproject_geoms
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap

CITY = Path(__file__).parent / "fixtures" / "city"
DT = datetime(2026, 6, 21, 11, 0, tzinfo=timezone.utc)
AZ, ALT = 180.0, 45.0


@pytest.fixture
def city_shadow_map() -> ShadowMap:
    return ShadowMap(
        buildings_path=CITY / "buildings.geojson",
        trees_path=CITY / "trees.geojson",
    )


@pytest.fixture
def scenarios() -> dict:
    return json.loads((CITY / "scenarios.json").read_text())


@pytest.fixture
def city_graph():
    return load_fixture_graph(CITY / "edges.geojson", CITY / "nodes.geojson")


def _metric_point(scenarios: dict, rel_xy: list[float]) -> Point:
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    return Point(ox + rel_xy[0], oy + rel_xy[1])


def _rel_line_wgs(
    scenarios: dict, start_rel: list[float], end_rel: list[float]
) -> LineString:
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    line_m = LineString([
        (ox + start_rel[0], oy + start_rel[1]),
        (ox + end_rel[0], oy + end_rel[1]),
    ])
    return reproject_geoms([line_m], source_crs="EPSG:25832", target_crs="EPSG:4326")[0]


def test_walk_edges_do_not_intersect_buildings(city_graph, city_shadow_map, scenarios):
    import geopandas as gpd

    buildings = gpd.read_file(CITY / "buildings.geojson")
    buildings_m = buildings.to_crs("EPSG:25832")
    blocked = buildings_m.geometry.union_all().buffer(
        float(scenarios.get("building_clearance_m", 1.0))
    )
    for _, _, data in city_graph.edges(data=True):
        geom_m = reproject_geoms([data["geometry"]])[0]
        assert not blocked.intersects(geom_m)


def test_probe_points_in_expected_shadow(city_shadow_map, scenarios):
    probes = scenarios["probe_points_metric_rel"]
    nodes = json.loads((CITY / "nodes.geojson").read_text())
    xs = [f["geometry"]["coordinates"][0] for f in nodes["features"]]
    ys = [f["geometry"]["coordinates"][1] for f in nodes["features"]]
    bbox = (min(xs) - 0.001, min(ys) - 0.001, max(xs) + 0.001, max(ys) + 0.001)
    exported = export_shadow_polygon(
        bbox,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    union_wgs = shape(exported["geometry"])
    union_m = reproject_geoms([union_wgs])[0]

    expect_covered = {
        "in_cast_shadow_north_of_building": True,
        "north_of_cast_sunny": False,
        "inside_building_footprint": True,
        "south_of_building_sunny": False,
    }
    for name, expected in expect_covered.items():
        p = _metric_point(scenarios, probes[name])
        assert union_m.covers(p) is expected, name


def test_diagonal_line_has_building_shadow_and_sun(city_shadow_map, scenarios):
    """Arbitrary (non-grid) line: building wins over shadow."""
    diag = scenarios["diagonal_line_rel"]
    line = _rel_line_wgs(scenarios, diag["start_rel"], diag["end_rel"])
    result = analyze_line(
        line,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    kinds = {s["kind"] for s in result["segments"]}
    assert "building" in kinds
    assert result["building_length_m"] > 0
    # Cast shadow north of the block and/or sun south/north of it.
    assert "shadow" in kinds or "sun" in kinds
    # Building segments must not also be labeled shadow.
    assert all(
        not (s["kind"] == "building" and s["shaded"]) for s in result["segments"]
    )


def test_straight_line_through_cast_mostly_shaded(city_shadow_map, scenarios):
    # Horizontal line in cast shadow north of shade_block (no building clip).
    line = _rel_line_wgs(scenarios, [90, 55], [170, 55])
    result = analyze_line(
        line,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["building_length_m"] == pytest.approx(0.0, abs=0.1)
    assert result["shadow_ratio"] > 0.8
    assert any(s["kind"] == "shadow" for s in result["segments"])


def test_straight_line_north_mostly_sunny(city_shadow_map, scenarios):
    line = _rel_line_wgs(scenarios, [90, 85], [170, 85])
    result = analyze_line(
        line,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["shadow_ratio"] < 0.2


def test_polygon_intersection_nonzero(city_shadow_map, scenarios):
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    poly_m = box(ox + 100, oy + 50, ox + 160, oy + 60)
    poly_wgs = reproject_geoms(
        [poly_m],
        source_crs="EPSG:25832",
        target_crs="EPSG:4326",
    )[0]
    result = analyze_polygon(
        poly_wgs,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["shadow_ratio"] > 0.5
    assert result["shadow_area_m2"] > 0


def test_polygon_building_priority_over_shadow(city_shadow_map, scenarios):
    """Polygon overlapping shade_block footprint gets building region, not shadow."""
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    # Overlaps building (y 25-45) and cast north of it (y~50).
    poly_m = box(ox + 100, oy + 30, ox + 140, oy + 58)
    poly_wgs = reproject_geoms(
        [poly_m], source_crs="EPSG:25832", target_crs="EPSG:4326"
    )[0]
    result = analyze_polygon(
        poly_wgs,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    kinds = {r["kind"] for r in result["regions"]}
    assert "building" in kinds
    assert result["building_area_m2"] > 0
    # Outdoor shadow ratio excludes building area from the denominator.
    outdoor = result["total_area_m2"] - result["building_area_m2"]
    if outdoor > 0:
        assert result["shadow_ratio"] == pytest.approx(
            result["shadow_area_m2"] / outdoor, abs=1e-6
        )


def test_route_lines_shaded_vs_sunny(city_shadow_map, scenarios):
    mid = [_rel_line_wgs(scenarios, [90, 55], [170, 55])]
    north = [_rel_line_wgs(scenarios, [90, 85], [170, 85])]
    mid_r = analyze_route_lines(
        mid, DT, shadow_map=city_shadow_map, altitude_deg=ALT, azimuth_deg=AZ
    )
    north_r = analyze_route_lines(
        north, DT, shadow_map=city_shadow_map, altitude_deg=ALT, azimuth_deg=AZ
    )
    assert mid_r["shadow_ratio"] > north_r["shadow_ratio"]


def test_coolwalks_alpha1_matches_shortest(city_shadow_map, city_graph, scenarios):
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    result = coolwalks_route(
        city_graph,
        start,
        end,
        DT,
        shadow_map=city_shadow_map,
        alpha=1.0,
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["coolwalks"]["nodes"] == result["shortest"]["nodes"]
    assert result["coolwalks"]["length_m"] == pytest.approx(
        result["shortest"]["length_m"], abs=1e-6
    )


def test_coolwalks_high_alpha_prefers_shade(city_shadow_map, city_graph, scenarios):
    """Shade-maximizing CoolWalks (high alpha) vs length-shortest reference."""
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    result = coolwalks_route(
        city_graph,
        start,
        end,
        DT,
        shadow_map=city_shadow_map,
        alpha=8.0,
        preference="shade",
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["preference"] == "shade"
    assert result["coolwalks"]["sun_length_m"] < result["shortest"]["sun_length_m"]
    assert result["sun_saved_vs_shortest_m"] > 20.0
    assert result["coolwalks"]["nodes"] != result["shortest"]["nodes"]


def test_coolwalks_high_alpha_prefers_sun(city_shadow_map, city_graph, scenarios):
    """Sun-preferring CoolWalks takes more sun than shade-preferring CoolWalks."""
    start = scenarios["coolwalks"]["start"]
    end = scenarios["coolwalks"]["end"]
    shade = coolwalks_route(
        city_graph,
        start,
        end,
        DT,
        shadow_map=city_shadow_map,
        alpha=8.0,
        preference="shade",
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    sun = coolwalks_route(
        city_graph,
        start,
        end,
        DT,
        shadow_map=city_shadow_map,
        alpha=8.0,
        preference="sun",
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert sun["preference"] == "sun"
    assert sun["coolwalks"]["sun_length_m"] > shade["coolwalks"]["sun_length_m"]
    assert sun["coolwalks"]["shade_length_m"] < shade["coolwalks"]["shade_length_m"]
    assert sun["coolwalks"]["nodes"] != shade["coolwalks"]["nodes"]
    # Preferring sun should not increase shade vs the length-shortest reference.
    assert (
        sun["coolwalks"]["shade_length_m"] <= sun["shortest"]["shade_length_m"] + 1e-6
    )


def test_query_polygons_have_shadow_coverage(city_shadow_map, scenarios):
    ox = scenarios["origin_metric_x"]
    oy = scenarios["origin_metric_y"]
    for name, spec in scenarios["query_polygons"].items():
        cx = ox + spec["center_rel"][0]
        cy = oy + spec["center_rel"][1]
        if spec["type"] == "square":
            s = spec["size_m"] / 2
            poly_m = box(cx - s, cy - s, cx + s, cy + s)
        elif spec["type"] == "rectangle":
            w, h = spec["width_m"] / 2, spec["height_m"] / 2
            poly_m = box(cx - w, cy - h, cx + w, cy + h)
        else:
            poly_m = Point(cx, cy).buffer(spec["radius_m"])
        poly_wgs = reproject_geoms(
            [poly_m], source_crs="EPSG:25832", target_crs="EPSG:4326"
        )[0]
        result = analyze_polygon(
            poly_wgs,
            DT,
            shadow_map=city_shadow_map,
            altitude_deg=ALT,
            azimuth_deg=AZ,
        )
        assert result["total_area_m2"] > 0, name
        assert 0.0 <= result["shadow_ratio"] <= 1.0, name


def test_coolwalks_paths_avoid_buildings(city_shadow_map, city_graph, scenarios):
    import geopandas as gpd

    routes = scenarios.get("coolwalks_routes") or [scenarios["coolwalks"]]
    buildings = gpd.read_file(CITY / "buildings.geojson").to_crs("EPSG:25832")
    blocked = buildings.geometry.union_all().buffer(0.5)
    for route in routes:
        start, end = route["start"], route["end"]
        for preference in ("shade", "sun"):
            result = coolwalks_route(
                city_graph,
                start,
                end,
                DT,
                shadow_map=city_shadow_map,
                alpha=8.0,
                preference=preference,
                altitude_deg=ALT,
                azimuth_deg=AZ,
            )
            for path_key in ("shortest", "coolwalks"):
                for edge in result[path_key]["edges"]:
                    geom_m = reproject_geoms([shape(edge["geometry"])])[0]
                    assert not blocked.intersects(geom_m), (
                        f"{route.get('to')}/{preference}/{path_key}"
                    )


def test_coolwalks_round_tank_destination(city_shadow_map, city_graph, scenarios):
    """Second OD (east of round_tank) is routable and distinct from skew_office."""
    routes = {r["to"]: r for r in scenarios["coolwalks_routes"]}
    skew = routes["skew_office"]
    tank = routes["round_tank"]
    assert tank["start"] == skew["start"]
    assert tank["end"] != skew["end"]
    result = coolwalks_route(
        city_graph,
        tank["start"],
        tank["end"],
        DT,
        shadow_map=city_shadow_map,
        alpha=8.0,
        preference="shade",
        altitude_deg=ALT,
        azimuth_deg=AZ,
    )
    assert result["coolwalks"]["length_m"] > 0
    assert result["coolwalks"]["nodes"][-1] == tank["end"]
    assert result["shortest"]["nodes"][-1] == tank["end"]


def test_route_lines_dynamic_advances_eval_time(city_shadow_map, scenarios):
    """Dynamic route evaluation stamps increasing eval_datetime along edges."""
    mid = _rel_line_wgs(scenarios, [90, 55], [170, 55])
    # Split into two segments so travel time accumulates between edges.
    a, b = list(mid.coords)
    mid_pt = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    lines = [
        LineString([a, mid_pt]),
        LineString([mid_pt, b]),
    ]
    static = analyze_route_lines(
        lines,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
        mode="static",
    )
    dynamic = analyze_route_lines(
        lines,
        DT,
        shadow_map=city_shadow_map,
        altitude_deg=ALT,
        azimuth_deg=AZ,
        mode="dynamic",
        walk_speed_kph=5.0,
    )
    assert static["mode"] == "static"
    assert dynamic["mode"] == "dynamic"
    assert len(dynamic["edges"]) == 2
    assert dynamic["edges"][0]["eval_datetime"] == DT.isoformat()
    assert dynamic["edges"][1]["eval_datetime"] > dynamic["edges"][0]["eval_datetime"]
    # Fixed sun overrides keep ratios identical; eval times still advance.
    assert dynamic["shadow_ratio"] == pytest.approx(static["shadow_ratio"], abs=1e-9)
