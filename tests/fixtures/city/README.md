# Synthetic test city

Magdeburg-area fixture for coverage / CoolWalks / API goldens (~420×270 m).

## Buildings (10)

Mix of regular and irregular footprints (heights 8–32 m): rectangle, L, U, T,
triangle, parallelogram, irregular, soft rectangle, courtyard, tall tower.

`shade_block` still shades the mid north-of-building strip under summer south
sun (az=180, alt=45) so CoolWalks goldens stay meaningful.

## Walk network

Fine **15 m** orthogonal grid. Nodes inside buildings (plus 1.5 m clearance)
and edges that cross footprints are removed, so routes never clip buildings.

## Seasons (`scenarios.json`)

| name | az | alt |
| --- | --- | --- |
| summer | 180 | 45 |
| equinox | 173 | 37 |
| winter | 180 | 14 |

`diagonal_line_rel` is an arbitrary (non-grid) line used to test
building / shadow / sun segmentation (building wins).

`coolwalks` (and `coolwalks_routes[0]`) is **l_warehouse → skew_office**.
`coolwalks_routes[1]` is the same start to a node just east of **round_tank**.
High-alpha shade-preferring CoolWalks on the skew_office OD takes the shaded mid
strip; sun-preferring CoolWalks and shortest stay sunnier south.

`query_polygons` holds square / rectangle / circle specs for
`/v1/shadow/polygon` coverage demos (`task plot:city` → `city_polygons.png`).

```sh
uv run python scripts/generate_city_fixtures.py
task plot:city
```
