"""Regenerate tests/fixtures/city synthetic buildings + walk network.

- 10 mixed regular/irregular footprints on a ~400 x 280 m block.
- Fine walk grid (15 m) with nodes/edges that intersect buildings removed
  so CoolWalks paths cannot clip footprints.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import networkx as nx
from pyproj import Transformer
from shapely import transform as shapely_transform
from shapely.geometry import LineString, Point, Polygon, box, mapping
from shapely.ops import unary_union

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "tests" / "fixtures" / "city"

ORIGIN_LON, ORIGIN_LAT = 11.6456, 52.1390
GRID_STEP_M = 15.0
# Clearance so path edges do not graze facades.
BUILDING_CLEARANCE_M = 1.5

SEASONS = [
    {
        "name": "summer",
        "azimuth_deg": 180,
        "altitude_deg": 45,
        "note": "south sun, mid corridor shaded",
    },
    {
        "name": "equinox",
        "azimuth_deg": 173,
        "altitude_deg": 37,
        "note": "near-south, longer casts",
    },
    {
        "name": "winter",
        "azimuth_deg": 180,
        "altitude_deg": 14,
        "note": "low south sun, long north casts",
    },
]


def _l_shape(
    x0: float, y0: float, w: float, h: float, arm_w: float, arm_h: float
) -> Polygon:
    return Polygon([
        (x0, y0),
        (x0 + w, y0),
        (x0 + w, y0 + arm_h),
        (x0 + arm_w, y0 + arm_h),
        (x0 + arm_w, y0 + h),
        (x0, y0 + h),
        (x0, y0),
    ])


def _u_shape(x0: float, y0: float, w: float, h: float, wall: float) -> Polygon:
    return Polygon([
        (x0, y0),
        (x0 + w, y0),
        (x0 + w, y0 + h),
        (x0 + w - wall, y0 + h),
        (x0 + w - wall, y0 + wall),
        (x0 + wall, y0 + wall),
        (x0 + wall, y0 + h),
        (x0, y0 + h),
        (x0, y0),
    ])


def _t_shape(
    x0: float, y0: float, stem_w: float, stem_h: float, top_w: float, top_h: float
) -> Polygon:
    cx = x0 + top_w / 2
    stem = box(cx - stem_w / 2, y0, cx + stem_w / 2, y0 + stem_h + top_h)
    bar = box(x0, y0 + stem_h, x0 + top_w, y0 + stem_h + top_h)
    merged = stem.union(bar)
    if not isinstance(merged, Polygon):
        raise TypeError(f"T-shape union must be a Polygon, got {type(merged)}")
    return merged


def _parallelogram(x0: float, y0: float, w: float, h: float, skew: float) -> Polygon:
    return Polygon([
        (x0, y0),
        (x0 + w, y0),
        (x0 + w + skew, y0 + h),
        (x0 + skew, y0 + h),
        (x0, y0),
    ])


def _triangle(x0: float, y0: float, w: float, h: float) -> Polygon:
    return Polygon([(x0, y0), (x0 + w, y0), (x0 + w / 2, y0 + h), (x0, y0)])


def _irregular(x0: float, y0: float) -> Polygon:
    return Polygon([
        (x0, y0),
        (x0 + 28, y0 + 4),
        (x0 + 35, y0 + 18),
        (x0 + 22, y0 + 32),
        (x0 + 8, y0 + 36),
        (x0 - 5, y0 + 22),
        (x0, y0),
    ])


def _rounded_rect(x0: float, y0: float, w: float, h: float, n: int = 24) -> Polygon:
    buffered = box(x0 + 4, y0 + 4, x0 + w - 4, y0 + h - 4).buffer(4, resolution=n // 4)
    if not isinstance(buffered, Polygon):
        raise TypeError(f"rounded rect must be a Polygon, got {type(buffered)}")
    return buffered


def _courtyard(x0: float, y0: float, w: float, h: float, hole: float) -> Polygon:
    outer = box(x0, y0, x0 + w, y0 + h)
    inner = box(
        x0 + (w - hole) / 2,
        y0 + (h - hole) / 2,
        x0 + (w + hole) / 2,
        y0 + (h + hole) / 2,
    )
    diff = outer.difference(inner)
    if not isinstance(diff, Polygon):
        raise TypeError(f"courtyard difference must be a Polygon, got {type(diff)}")
    return diff


def _nearest_node(
    nodes_rel: dict[str, tuple[float, float]], target: tuple[float, float]
) -> str:
    tx, ty = target
    return min(
        nodes_rel,
        key=lambda nid: (nodes_rel[nid][0] - tx) ** 2 + (nodes_rel[nid][1] - ty) ** 2,
    )


def main() -> None:  # noqa: C901
    OUT.mkdir(parents=True, exist_ok=True)
    to_metric = Transformer.from_crs("EPSG:4326", "EPSG:25832", always_xy=True)
    to_wgs = Transformer.from_crs("EPSG:25832", "EPSG:4326", always_xy=True)
    ox, oy = to_metric.transform(ORIGIN_LON, ORIGIN_LAT)

    def m_to_wgs(geom):
        def _f(coords):
            out = coords.copy()
            for i in range(len(coords)):
                lon, lat = to_wgs.transform(coords[i, 0], coords[i, 1])
                out[i, 0] = lon
                out[i, 1] = lat
            return out

        return shapely_transform(geom, _f)

    def abs_geom(geom: Polygon) -> Polygon:
        # Preserve holes if present.
        if geom.interiors:
            exterior = [(ox + x, oy + y) for x, y in geom.exterior.coords]
            holes = [
                [(ox + x, oy + y) for x, y in ring.coords] for ring in geom.interiors
            ]
            return Polygon(exterior, holes)
        return Polygon([(ox + x, oy + y) for x, y in geom.exterior.coords])

    # Relative-metre footprints. shade_block still shades y≈50 under summer south sun.
    building_specs: list[tuple[int, str, float, Polygon]] = [
        (1, "shade_block", 20.0, box(80, 25, 180, 45)),
        (2, "east_tower", 32.0, box(280, 15, 310, 110)),
        (3, "l_warehouse", 14.0, _l_shape(15, 110, 70, 60, 22, 20)),
        (4, "u_courtyard", 12.0, _u_shape(220, 130, 70, 55, 14)),
        (5, "t_clinic", 18.0, _t_shape(100, 125, 16, 35, 60, 16)),
        (6, "triangle_shed", 8.0, _triangle(25, -40, 50, 35)),
        (7, "skew_office", 22.0, _parallelogram(190, -35, 55, 35, 22)),
        (8, "irregular_hall", 16.0, _irregular(330, 50)),
        (9, "round_tank", 10.0, _rounded_rect(350, 150, 40, 40)),
        (10, "ring_plaza", 15.0, _courtyard(350, -30, 55, 50, 20)),
    ]

    rows = []
    rel_polys = []
    for bid, label, height, geom_rel in building_specs:
        rel_polys.append(geom_rel)
        rows.append({
            "building_id": bid,
            "label": label,
            "height": height,
            "geometry": m_to_wgs(abs_geom(geom_rel)),
        })
    gpd.GeoDataFrame(rows, crs="EPSG:4326").to_file(
        OUT / "buildings.geojson", driver="GeoJSON"
    )
    (OUT / "trees.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": []})
    )

    blocked = unary_union(rel_polys).buffer(BUILDING_CLEARANCE_M)

    # Fine orthogonal grid over the city extent.
    x_min, x_max = 0.0, 420.0
    y_min, y_max = -50.0, 220.0
    xs = [
        x_min + i * GRID_STEP_M for i in range(int((x_max - x_min) / GRID_STEP_M) + 1)
    ]
    ys = [
        y_min + i * GRID_STEP_M for i in range(int((y_max - y_min) / GRID_STEP_M) + 1)
    ]

    candidates: dict[str, tuple[float, float]] = {}
    for iy, y in enumerate(ys):
        for ix, x in enumerate(xs):
            if blocked.covers(Point(x, y)) or blocked.intersects(Point(x, y)):
                continue
            candidates[f"g{ix}_{iy}"] = (float(x), float(y))

    # 4-connected edges that do not cross building clearance.
    edges: list[tuple[str, str]] = []
    for nid, (x, y) in candidates.items():
        ix = round((x - x_min) / GRID_STEP_M)
        iy = round((y - y_min) / GRID_STEP_M)
        for dix, diy in ((1, 0), (0, 1)):
            neighbour = f"g{ix + dix}_{iy + diy}"
            if neighbour not in candidates:
                continue
            nx_, ny_ = candidates[neighbour]
            segment = LineString([(x, y), (nx_, ny_)])
            if blocked.intersects(segment):
                continue
            edges.append((nid, neighbour))

    nodes_rel = candidates
    G = nx.Graph()
    node_features = []
    for nid, (rx, ry) in nodes_rel.items():
        mx, my = ox + rx, oy + ry
        lon, lat = to_wgs.transform(mx, my)
        G.add_node(nid, x=lon, y=lat)
        node_features.append({
            "type": "Feature",
            "properties": {
                "id": nid,
                "metric_x": mx,
                "metric_y": my,
                "rel_x": rx,
                "rel_y": ry,
            },
            "geometry": mapping(Point(lon, lat)),
        })

    edge_features = []
    for u, v in edges:
        x0, y0 = G.nodes[u]["x"], G.nodes[u]["y"]
        x1, y1 = G.nodes[v]["x"], G.nodes[v]["y"]
        rx0, ry0 = nodes_rel[u]
        rx1, ry1 = nodes_rel[v]
        length = math.hypot(rx1 - rx0, ry1 - ry0)
        line_wgs = LineString([(x0, y0), (x1, y1)])
        G.add_edge(u, v, length=length)
        edge_features.append({
            "type": "Feature",
            "properties": {"u": u, "v": v, "length_m": length},
            "geometry": mapping(line_wgs),
        })

    # Keep largest connected component so routing always works.
    if G.number_of_nodes() and not nx.is_connected(G):
        keep = max(nx.connected_components(G), key=len)
        drop = set(G.nodes) - keep
        G.remove_nodes_from(drop)
        nodes_rel = {k: v for k, v in nodes_rel.items() if k in keep}
        node_features = [f for f in node_features if f["properties"]["id"] in keep]
        edge_features = [
            f
            for f in edge_features
            if f["properties"]["u"] in keep and f["properties"]["v"] in keep
        ]

    nx.write_graphml(G, OUT / "network.graphml")
    (OUT / "nodes.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": node_features})
    )
    (OUT / "edges.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": edge_features})
    )

    # CoolWalks ODs share start south of L-warehouse.
    # Primary end: north of skew_office (shaded mid strip vs sunny south).
    # Secondary end: just east of round_tank.
    start = _nearest_node(nodes_rel, (60.0, 85.0))
    end_skew = _nearest_node(nodes_rel, (195.0, 10.0))
    end_tank = _nearest_node(nodes_rel, (400.0, 170.0))
    coolwalks_routes = [
        {
            "start": start,
            "end": end_skew,
            "from": "l_warehouse",
            "to": "skew_office",
        },
        {
            "start": start,
            "end": end_tank,
            "from": "l_warehouse",
            "to": "round_tank",
        },
    ]
    # Diagonal line that crosses shade_block for building/shadow/sun segmentation.
    diagonal = {
        "start_rel": [60.0, 5.0],
        "end_rel": [200.0, 80.0],
    }
    # Query polygons for /v1/shadow/polygon coverage demos (relative metres).
    query_polygons = {
        "square": {"type": "square", "center_rel": [130.0, 55.0], "size_m": 28.0},
        "rectangle": {
            "type": "rectangle",
            "center_rel": [250.0, 40.0],
            "width_m": 50.0,
            "height_m": 22.0,
        },
        "circle": {"type": "circle", "center_rel": [100.0, 20.0], "radius_m": 18.0},
    }

    scenarios = {
        "origin_lon": ORIGIN_LON,
        "origin_lat": ORIGIN_LAT,
        "origin_metric_x": ox,
        "origin_metric_y": oy,
        "grid_step_m": GRID_STEP_M,
        "building_clearance_m": BUILDING_CLEARANCE_M,
        "seasons": SEASONS,
        "sun_static": SEASONS[0],
        # Primary OD kept for backward-compatible tests / smoke.
        "coolwalks": coolwalks_routes[0],
        "coolwalks_routes": coolwalks_routes,
        "diagonal_line_rel": diagonal,
        "query_polygons": query_polygons,
        "probe_points_metric_rel": {
            "in_cast_shadow_north_of_building": [130, 55],
            "north_of_cast_sunny": [130, 85],
            "inside_building_footprint": [130, 35],
            "south_of_building_sunny": [130, 5],
        },
    }
    (OUT / "scenarios.json").write_text(json.dumps(scenarios, indent=2))
    print(
        f"Wrote {len(building_specs)} buildings, {G.number_of_nodes()} nodes, "
        f"{G.number_of_edges()} edges (step={GRID_STEP_M} m) → {OUT}"
    )
    for route in coolwalks_routes:
        print(f"CoolWalks OD: {route['start']} -> {route['end']} ({route['to']})")


if __name__ == "__main__":
    main()
