# Spatiotemporal Environmental Framework for Urban Digital Twins

[![project-badge](https://img.shields.io/badge/project%20status-ongoing-green)][repository]
[![pipeline-badge](https://github.com/kolumdium/spatiotemporal-climate-model/actions/workflows/ci.yml/badge.svg)][pipelines]
[![coverage-badge](https://kolumdium.github.io/spatiotemporal-climate-model/coverage.svg)][pipelines]
[![release-badge](https://img.shields.io/github/v/release/kolumdium/spatiotemporal-climate-model)][releases]
[![semantic-release-badge](https://img.shields.io/badge/semantic--release-python-e10079?logo=semantic-release)][semantic-release]
[![docs-badge](https://img.shields.io/badge/docs-pages-blue)][docs]
[![license-badge](https://img.shields.io/badge/open--source-green)](LICENSE)
[![python-versions-badge](https://img.shields.io/badge/python-3.12_%7C_3.13-blue?labelColor=grey&color=blue)][project-config]

Part of the [IMIQ project](https://github.com/imiq-project/).

## 1. Overview

This project initially develops a spatiotemporal framework that provides environmental data to an urban digital twin (DT). It is under active development and is distributed as the Python package `spatiotemporal_climate_model`, which currently consists of two independent components:

1. **Shadow Model** (`spatiotemporal_climate_model.shadow_map`) — computes where shadows fall over time, and the proportion of shadow coverage along a given route.
2. **Thermal Comfort** (`spatiotemporal_climate_model.thermal_comfort`) — estimates outdoor thermal comfort (UTCI) from meteorological inputs.

These components are intended to support the following applications:

- A shadow map layer for visualization in a digital twin dashboard.
- Shadow-ratio-aware personalized route recommendations for pedestrians and cyclists.
- Heat-aware navigation input for autonomous systems.

The two components are independent at present, but share a single package, a single `pyproject.toml`, and a single `uv`-managed environment. They are documented separately in the sections below.

---

## 2. Installation and Project Setup

### 2.1 Requirements

- Python `>=3.12` (see `requires-python` in `pyproject.toml`).
- [uv](https://docs.astral.sh/uv/) for environment and dependency management.
- [Taskfile](https://taskfile.dev/) to run the project's `task` commands (see Section 2.5).

### 2.2 In its own environment

First, clone this repository. Then, from the repository root, install the package and its dependencies:

```sh
task install
```

This runs `uv sync` (creating `.venv/` and installing the runtime dependencies plus the `dev` group, exactly as pinned in `uv.lock`) and installs the prek git hooks. If you only want the environment, run `uv sync` directly. There is no need to create or activate a virtual environment manually: all `task` commands run inside the project environment via `uv run`.

### 2.3 In another environment

If you are working in another environment, you can install the package directly from github.com:

```sh
uv add git+https://github.com/kolumdium/spatiotemporal-climate-model
```

The runtime dependencies are declared in `[project].dependencies` and are installed automatically.

### 2.4 Repository layout

The project follows the standard `uv` `src/` layout:

```
spatiotemporal-climate-model/
├── src/spatiotemporal_climate_model/   the installable package
│   ├── shadow_map/                     Shadow Model (see Section 3)
│   └── thermal_comfort/                Thermal Comfort (see Section 4)
├── tests/                              tests (run by pytest / `task test`), e.g. test_shadow_model.py
├── notebooks/                          example and exploration notebooks
├── scripts/                            executable scripts
├── slurm/                              SLURM job scripts
├── docs/                               MkDocs documentation sources
├── precomputed_shadows/                generated shadow maps (runtime output, see Section 3.1)
├── pyproject.toml                      project metadata, dependencies, tool configuration
├── uv.lock                             locked dependency versions
├── Taskfile.yml                        development tasks
├── mkdocs.yml                          documentation configuration
└── CONTRIBUTING.md
```

### 2.5 Development tasks

The proper way to run things in this repository is through `task`. All workflows are defined in `Taskfile.yml` and run inside the `uv`-managed environment, so you do not call `uv run`, `pytest`, or `python -m ...` by hand. Run `task` (or `task --list`) to list all available tasks.

**Development**

| Command           | Description                                                                |
| ----------------- | -------------------------------------------------------------------------- |
| `task install`    | Sync the virtual environment and install the prek hooks                    |
| `task check`      | Run the lock check, code quality hooks (ruff, gitleaks, ...), and `deptry` |
| `task type-check` | Run static type checking (`basedpyright`)                                  |
| `task test`       | Run the tests in `tests/` with coverage                                    |
| `task docs`       | Build the documentation                                                    |
| `task docs-serve` | Build and serve the documentation                                          |

**Shadow Model data preparation** (see Section 3.3.1)

| Command               | Description                                                       |
| --------------------- | ----------------------------------------------------------------- |
| `task preprocess`     | Preprocess raw buildings and trees into `data/buildings_geometry.fgb` and `data/trees_geometry.fgb` |
| `task data:merge`     | (Optional) Build the archival merged buildings and trees dataset  |
| `task data:sun-grid`  | Precompute the sun-position grid (`data/grid_sun_pos.pkl`)        |
| `task data:shadows`   | Precompute building shadow maps for every sun-position grid cell  |

### 2.6 Additional steps

There may be additional steps to run the notebooks and scripts in this repository. Refer to the READMEs in the [`notebooks/`][notebooks] and [`scripts/`][scripts] folders for further instructions. Notebooks are not wrapped in a task; launch Jupyter Lab inside the project environment with:

```sh
uv run --with jupyter jupyter lab
```

---

## 3. Shadow Model (`spatiotemporal_climate_model.shadow_map`)

### 3.1 Module layout

```
src/spatiotemporal_climate_model/shadow_map/
├── data/
│   ├── buildings_geometry_original.fgb       raw building source (before preprocessing)
│   ├── buildings_campus_sp_simplified.fgb    simplified buildings, for bulk shadow precomputation only
│   ├── buildings_geometry.fgb                processed buildings (used at request time)
│   ├── trees_geometry_original.fgb           raw tree source (before preprocessing)
│   ├── trees_geometry.fgb                    processed trees (used at request time)
│   ├── merged_buildings_and_trees.fgb        archival combination of the two processed datasets
│   └── grid_sun_pos.pkl                      precomputed sun-position grid
├── plot_examples/                            example output images and animations
├── calculate_sun_position.py
├── compute_shadow_ratio.py
├── config.py
├── create_shadow_slide_visualization.py
├── geo_utils.py
├── merge_buildings_and_trees.py
├── osm_routing.py
├── precompute_shadows.py
├── preprocess_buildings.py
├── preprocess_trees.py
├── shadow_class.py
└── shadow_geometry.py
```

The modules form a regular Python subpackage and import one another by their
full package path, e.g.
`from spatiotemporal_climate_model.shadow_map.config import ...`. They can
therefore be imported from anywhere once the environment is set up. The
`task preprocess` and `task data:*` commands (Section 3.3.1) wrap the runnable modules.

**Run all `task` commands from the repository root.** The paths in `config.py`
(`DATA_DIR`, `PRECOMPUTED_SHADOWS_DIR`, ...) are relative to the current working directory
and assume the repository root.

`precompute_shadows.py` writes its output to `precomputed_shadows/` in the
repository root (see `PRECOMPUTED_SHADOWS_DIR` in `config.py`). It is
generated at runtime rather than checked-in source.

`preprocess_buildings.py` and `preprocess_trees.py` read the raw
`buildings_geometry_original.fgb` and `trees_geometry_original.fgb`
(`ORIGINAL_BUILDINGS_PATH` and `ORIGINAL_TREES_PATH` in `config.py`) and write
the processed datasets used at request time. These raw files are sourced from
the upstream CityGML building models and tree inventories (Section 3.4.1).

The notebooks that go with the Shadow Model live in the top-level
[`notebooks/`][notebooks] folder: `calculate_sun_positions.ipynb`,
`generate_shadow_buildings_trees.ipynb`, `read_precomputed_shadows.ipynb`, and
`example_shadow_ratio.ipynb`. The latter is a usage example that demonstrates
the same entry points listed in Section 3.3.2 below.

### 3.2 Installation

No separate installation is required; the Shadow Model is installed with the
package (see Section 2). Its dependencies (`geopandas`, `shapely`, `pyogrio`,
`pyarrow`, `osmnx`, `networkx`, `suncalc`, `lxml`, `matplotlib`, ...) are declared in
`pyproject.toml` and locked in `uv.lock`.

### 3.3 Usage

All commands below are run from the repository root.

#### 3.3.1 One-time data preparation

The following steps convert raw source data into the form consumed by the rest of the codebase. They should be re-run only when the underlying data changes (e.g., new buildings or trees delivered, or a change of city or
year) rather than on every request.

```bash
# a. Preprocess raw sources into data/
task preprocess       # data/*_original.fgb -> data/buildings_geometry.fgb and data/trees_geometry.fgb

# b. (Optional) Build the archival combined dataset. This is not used by
#    the live request path; it is a convenience artifact for offline
#    analysis.
task data:merge       # -> data/merged_buildings_and_trees.fgb

# c. Precompute the sun-position grid for the reference year (see Section
#    3.5.1 for the rationale).
task data:sun-grid
# -> data/grid_sun_pos.pkl
# For Magdeburg, 2026, this reduces 525,600 sampled minutes to 9,553
# distinct (azimuth, altitude) grid cells, which is the number of shadow
# maps step (d) computes.

# d. Precompute building shadow maps for every (azimuth, altitude) pair in
#    the grid produced above.
task data:shadows
# -> precomputed_shadows/shadow_az_{az}_alt_{alt}.parquet, one file per
#    grid cell.
```

#### 3.3.2 Runtime usage — entry points

Once `data/` and `precomputed_shadows/` are populated, the following are
the primary entry points for day-to-day use.

**Retrieving shadow coverage for an area at a given sun position:**

```python
from spatiotemporal_climate_model.shadow_map.shadow_class import ShadowMap
from spatiotemporal_climate_model.shadow_map.calculate_sun_position import (
    get_sun_position,
    round_sun_position,
)
from datetime import datetime, timezone

shadow_map = ShadowMap()

dt = datetime(2026, 6, 21, 15, 0, tzinfo=timezone.utc)
lon, lat = 11.6456, 52.1390
altitude, azimuth = get_sun_position(dt, lon, lat)
alt_key, az_key = round_sun_position(altitude, azimuth)

# bbox = (minx, miny, maxx, maxy), in longitude/latitude degrees
bbox = (11.640, 52.135, 11.650, 52.145)

union = shadow_map.get_shadow_union_metric(az_key, alt_key, bbox, buildings_only=True)
# Returns a single shapely geometry (in EPSG:25832) representing all shadow
# coverage within the given bbox at the given sun position, or None if
# there is no coverage. Set buildings_only=False to include tree shadows.
```

**Computing the shadow ratio of a specific line (e.g., one street edge):**

```python
ratio = shadow_map.shadow_ratio(edge_geom_metric, union)
# Returns a float in [0, 1]: the fraction of edge_geom_metric's length that
# is shaded. edge_geom_metric must be in the same metric CRS as `union`
# (EPSG:25832); see geo_utils.reproject_geoms / reproject_gdf.
```

**Computing the shadow ratio of an entire walking or driving route:**

```python
from spatiotemporal_climate_model.shadow_map.compute_shadow_ratio import (
    compute_static_shadow,
    compute_dynamic_shadow,
)

start = {"lat": 52.1390, "lon": 11.6456}
end = {"lat": 52.1410, "lon": 11.6480}
query_dt = datetime(2026, 6, 21, 15, 0, tzinfo=timezone.utc)

# A single sun position for the entire route. Appropriate for short trips.
result = compute_static_shadow(start, end, query_dt, network_type="walk")

# Sun position re-evaluated per edge, at that edge's own estimated arrival
# time. More accurate for longer trips; the shadow is only recomputed when
# the sun's (azimuth, altitude) grid cell changes between edges.
result = compute_dynamic_shadow(start, end, query_dt, network_type="walk")

# Both functions return the same structure:
# {
#     "total_length_m": float,
#     "overall_shadow_ratio": float,   # length-weighted average, in [0, 1]
#     "edges": [
#         {
#             "length_m": float,
#             "shadow_ratio": float,
#             "altitude_deg": float,
#             "azimuth_deg": float,
#             "eval_datetime": str,
#         },
#         ...
#     ],
# }
```

**Visualizing precomputed shadows over the course of a day** (for
demonstration and quality assurance; not part of the request-serving path):
see `create_shadow_slide_visualization.py`, which reads directly from
`precomputed_shadows/` and renders an animated GIF. Example outputs are in
`shadow_map/plot_examples/`.

#### 3.3.3 Tests

```bash
task test
```

This runs all tests in `tests/` (currently `tests/test_shadow_model.py`) with a coverage report.

Tests that require real data (most of those covering `shadow_class`,
`shadow_geometry`, and `compute_shadow_ratio`) read directly from the paths
defined in `config.py`. They are skipped, rather than failed, when the
corresponding data is not present.

### 3.4 Data

#### 3.4.1 Sources

- **Buildings**: [Sachsen-Anhalt Geodatenportal](https://www.lvermgeo.sachsen-anhalt.de/de/gdp-geodaten-karten.html)
  (CityGML building models).
- **Trees**: the same portal, combining public and private tree
  inventories.

#### 3.4.2 Before preprocessing

| File                              | Columns                                                                                                                                                  | CRS        |
| --------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- |
| `buildings_geometry_original.fgb` | `building_id`, `part_id`, `height`, `geometry`                                                                                                           | EPSG:25832 |
| `trees_geometry_original.fgb`     | `Gattung lang`, `Stammumfang`, `Baumhoehe`, `Kronendurchmesser`, `Pflanzjahr`, `Objektbezeichnung`, `Objektart lang`, `baumnummer`, `geometry`, `source` | EPSG:25832 |

The raw tree columns are delivered in German: species (`Gattung lang`),
trunk circumference (`Stammumfang`), tree height (`Baumhoehe`), crown
diameter (`Kronendurchmesser`), planting year (`Pflanzjahr`), and object
description/type (`Objektbezeichnung`, `Objektart lang`). `preprocess_trees.py`
retains only `baumnummer`, `Baumhoehe`, `Kronendurchmesser`, and `geometry`;
the remaining fields are dropped when producing `trees_geometry.fgb`, as
they are not currently used downstream. If this metadata is required in the
future (for example, species-specific canopy density), `preprocess_trees.py`
must be modified to carry it through explicitly.

#### 3.4.3 After preprocessing

| File                             | Columns                             | CRS       |
| -------------------------------- | ----------------------------------- | --------- |
| `buildings_geometry.fgb`         | `building_id`, `height`, `geometry` | EPSG:4326 |
| `trees_geometry.fgb`             | `tree_id`, `height`, `geometry`     | EPSG:4326 |
| `merged_buildings_and_trees.fgb` | `id`, `height`, `geometry`          | EPSG:4326 |

The `part_id` column in `buildings_geometry_original.fgb` (distinguishing
multiple polygon parts belonging to one building, e.g., where roof height
differs across sections) is consumed by the height-based
grouping/dissolving step in `preprocess_buildings.py`.

`merged_buildings_and_trees.fgb` is a static combination
of the two processed datasets, produced by `merge_buildings_and_trees.py`.

### 3.5 Design

#### 3.5.1 Precomputation strategy

Shadow geometry depends only on the sun's position (azimuth and altitude),
not on the calendar date directly. Computing a full shadow polygon set for
a city area is computationally expensive; however, when snapped to a 1°×1°
grid, the sun occupies a limited number of distinct positions over the
course of a year, and the same (azimuth, altitude) pair recurs on multiple
dates (the sun revisits similar positions at different times of year, for
example symmetrically around the solstices). Consequently, shadows are
precomputed per sun position rather than per date or time:

1. Sample the sun's position at one-minute resolution over a full year at
   the reference location (`build_sun_position_grid`).
2. Discard positions with altitude below `ALT_MIN` (2°), since shadow
   projections for the sun this low on the horizon are unbounded and
   unreliable.
3. Snap each remaining sample to a 1°×1° (azimuth, altitude) grid cell and
   retain only the set of distinct cells that occur.
4. Precompute and store one shadow map per distinct cell
   (`precompute_shadows.py`), for a fixed area of interest (currently the
   Magdeburg area, buildings only).

At request time, only the current (azimuth, altitude) is required; it is
snapped to the grid and used to look up (or, if outside the precomputed
area, compute) the corresponding shadow map. No per-request date awareness
is necessary.

#### 3.5.2 Asymmetric treatment of buildings and trees

Buildings are precomputed, since precomputation cost is substantial for a
large feature set covering a wide area and the geometry is static. Trees
are not precomputed.

Both source datasets are stored as FlatGeobuf (`.fgb`) rather than Parquet,
because FlatGeobuf supports genuine bounding-box-limited reads via GDAL
(`gpd.read_file(path, bbox=...)` reads only the relevant spatial extent).
GeoParquet bounding-box pushdown is not reliably available across the
project's geopandas version, so a Parquet source would require
loading the entire file per request. Precomputed shadow outputs, by
contrast, are small per-(azimuth, altitude) files and are stored as
Parquet for compact, columnar storage and fast full-file reads.

---

## 4. Thermal Comfort (`spatiotemporal_climate_model.thermal_comfort`)

### 4.1 Module layout

```
src/spatiotemporal_climate_model/thermal_comfort/
├── __init__.py
├── thermal_comfort.py
└── get_thermal_comfort.py
```

### 4.2 Description

This module estimates the Universal Thermal Climate Index (UTCI, Bröde
et al., 2012) from available environmental sensor or
forecast inputs: air temperature, relative humidity, wind speed, and,
optionally, wet-bulb globe temperature or globe temperature. Wind speed is
adjusted to the 10 m reference height using a logarithmic wind profile
prior to UTCI computation.

This module is currently independent of the Shadow Model.

### 4.3 Installation

No separate installation is required; the module is installed with the
package (see Section 2). Its dependencies (`pythermalcomfort`, `thermofeel`,
`numpy`) are declared in `pyproject.toml` and locked in `uv.lock`.

### 4.4 Usage

```python
from spatiotemporal_climate_model.thermal_comfort.get_thermal_comfort import (
    get_thermal_comfort,
)

result = get_thermal_comfort(
    ta=28.0,  # air temperature, degrees Celsius
    rh=55.0,  # relative humidity, percent
    ws=3.0,  # wind speed, m/s
    wbgt=None,  # wet-bulb globe or globe temperature, °C; None estimates it from ta/rh
    height=3.5,  # measurement height of the inputs, m
)
# Returns {"utci": <float, °C>, "stress_category": <str>}
```

The underlying `ThermalComfort` class, in `thermal_comfort.py`, provides
direct access to intermediate values (mean radiant temperature, globe
temperature, etc.) for cases requiring more than the simplified dictionary
returned by `get_thermal_comfort()`.

---

## 5. Documentation

The documentation for this project is available at [kolumdium.github.io/spatiotemporal-climate-model/][docs]. To build and preview it locally, run `task docs-serve`.

The notebooks in [`notebooks/`][notebooks] are meant to highlight package functionality while answering specific questions within the context of the project. They can be seen as an examples gallery, usually going from more basic to more advanced topics, hence the numeration.

## 6. Contributing

Contributions are very much welcomed, see [CONTRIBUTING][contributing] for instructions.

## 7. References

- Bröde, P., et al. (2012). Deriving the operational procedure for the
  Universal Thermal Climate Index (UTCI). _International Journal of
  Biometeorology_, 56(3), 481–494.
- Sachsen-Anhalt Geodatenportal (LVermGeo).
  https://www.lvermgeo.sachsen-anhalt.de/de/gdp-geodaten-karten.html
- Boeing, G. OSMnx: New methods for acquiring, constructing, analyzing, and
  visualizing complex street networks.

## 8. Authors and Acknowledgments

This work is part of the [IMIQ project](https://github.com/imiq-project/).

This repository was initialized from the [ceda-project-copier][ceda-project-copier] template.

## 9. Citing

If you find this work useful or inspiring in your research, consider citing our work:

```bibtex

```

## 10. Contact

Questions, feedback, and collaboration inquiries are welcome by [email](mailto:martin.plank@ovgu.de).

## License

See [LICENSE][license].

[ceda-project-copier]: https://ceda-unibas.gitlab.io/ceda-project-copier/
[docs]: https://kolumdium.github.io/spatiotemporal-climate-model/
[contributing]: CONTRIBUTING.md
[research-group]: https://www.unibas.ch/
[license]: LICENSE
[repository]: https://github.com/kolumdium/spatiotemporal-climate-model
[notebooks]: https://github.com/kolumdium/spatiotemporal-climate-model/tree/main/notebooks
[scripts]: https://github.com/kolumdium/spatiotemporal-climate-model/tree/main/scripts
[project-config]: https://github.com/kolumdium/spatiotemporal-climate-model/blob/main/pyproject.toml
[pipelines]: https://github.com/kolumdium/spatiotemporal-climate-model/actions/workflows/ci.yml
[releases]: https://github.com/kolumdium/spatiotemporal-climate-model/releases
[semantic-release]: https://python-semantic-release.readthedocs.io/
