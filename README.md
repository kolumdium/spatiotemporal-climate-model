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

A FastAPI service (`spatiotemporal_climate_model.api`) exposes shadow coverage and CoolWalks routing over HTTP. Run locally with `task api:serve` (fixture city by default) or via Docker (Magdeburg buildings baked in); OpenAPI docs at `/docs`.

---

## 2. Installation and Project Setup

### 2.1 Requirements

- Python `>=3.12` (see `requires-python` in `pyproject.toml`).
- [uv](https://docs.astral.sh/uv/) for environment and dependency management.
- [Taskfile](https://taskfile.dev/) to run the project's `task` commands (see Section 2.5).
- [Git LFS](https://git-lfs.com/) for the large FlatGeobuf sources under repo-root `data/` (`*.fgb`).

### 2.2 In its own environment

First, clone this repository. Then, from the repository root, install the package and its dependencies:

```sh
task install
task lfs
```

`task install` runs `uv sync` (creating `.venv/` and installing the runtime dependencies plus the `dev` group, exactly as pinned in `uv.lock`) and installs the prek git hooks. `task lfs` runs `git lfs install` and `git lfs pull` so the tracked `.fgb` files are present locally. If you only want the environment, run `uv sync` directly. There is no need to create or activate a virtual environment manually: all `task` commands run inside the project environment via `uv run`.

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
│   ├── routing/                        CoolWalks shade-aware pathfinding
│   ├── api/                            FastAPI service (Docker / task api:serve)
│   └── thermal_comfort/                Thermal Comfort (see Section 4)
├── Dockerfile                          Magdeburg API image for GHCR
├── data/                               LFS FlatGeobuf + sun grid (see Section 3.4)
├── tests/                              pytest suite (`task test`)
├── notebooks/                          example notebooks (e.g. route shadow ratios)
├── scripts/                            plot/demo scripts (`task plot:*`)
├── slurm/                              SLURM job templates
├── docs/                               MkDocs documentation sources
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

| Command                 | Description                                                             |
| ----------------------- | ----------------------------------------------------------------------- |
| `task lfs`              | Install Git LFS hooks and pull LFS-tracked files (`*.fgb`)              |
| `task preprocess:cheap` | Pull LFS data, then run buildings, trees, merge, and sun-position steps |
| `task preprocess:all`   | Alias for `preprocess:cheap`                                            |

**Plots and demos**

| Command            | Description                                                              |
| ------------------ | ------------------------------------------------------------------------ |
| `task plot:fixture`| Fixture shadow PNG + Magdeburg-season GIF → `tests/artifacts/`           |
| `task plot:city`   | Synthetic city routes + line/polygon coverage plots → `tests/artifacts/city/` |
| `task plot:day`    | Campus-bbox day shadow GIF (needs `data/buildings_geometry.fgb`)         |
| `task plot:route`        | Magdeburg walk static/dynamic shadow % + route sketch PNG (needs network) |
| `task plot:campus-route` | OVGU FIN → Wissenschaftshafen sun/shadow PNG (pre-fork golden bench)      |
| `task demo:all`          | `preprocess:cheap` then all `plot:*` tasks                                |
| `task api:serve`         | FastAPI on `:8000` (sets `SCM_USE_FIXTURE_CITY=1` unless overridden)       |
| `task docker:build`      | Build API image with Magdeburg `data/*.fgb`                               |
| `task docker:run`        | Run local image on `:8000`                                                |
| `task docker:smoke`      | Build, run container, query fixture + campus routes, stop                 |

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
├── plot_examples/                            example output images and animations
├── calculate_sun_position.py
├── compute_shadow_ratio.py
├── config.py
├── create_shadow_slide_visualization.py
├── geo_utils.py
├── logging_setup.py
├── merge_buildings_and_trees.py
├── osm_routing.py
├── preprocess_buildings.py
├── preprocess_trees.py
├── shadow_class.py
├── shadow_geometry.py
└── shadow_visualization.py
```

Repo-root data (LFS):

```
data/
├── buildings_geometry_original.fgb       raw building source (before preprocessing)
├── buildings_geometry.fgb                processed buildings (used at request time)
├── trees_geometry_original.fgb           raw tree source (before preprocessing)
├── trees_geometry.fgb                    processed trees (used at request time)
├── merged_buildings_and_trees.fgb        archival combination of the two processed datasets
└── grid_sun_pos.pkl                      sun-position grid (distinct 1° cells over the year)
```

The modules form a regular Python subpackage and import one another by their
full package path, e.g.
`from spatiotemporal_climate_model.shadow_map.config import ...`.

**Data paths** are resolved by `get_settings()` in `config.py`:

- `SCM_DATA_DIR` — buildings/trees/sun-grid files (default: repository `data/`, CWD-independent)

Module aliases like `BUILDINGS_PATH` still work and follow those settings.

### 3.2 Installation

If you ran `task install` nothing needs to be done.

### 3.3 Usage

All commands below are run from the repository root.

#### 3.3.1 One-time data preparation

The following steps convert raw source data into the form consumed by the rest of the codebase. They should be re-run only when the underlying data changes (e.g., new buildings or trees delivered, or a change of city or
year) rather than on every request.

```bash
# Pull LFS-tracked FlatGeobuf sources, then preprocess raw buildings/trees,
# merge them, and build the sun-position grid.
task preprocess:cheap
# (same as task preprocess:all)
# data/*_original.fgb -> data/buildings_geometry.fgb, data/trees_geometry.fgb,
# data/merged_buildings_and_trees.fgb, and data/grid_sun_pos.pkl
#
# Building cast shadows are computed on the fly at request time
# (bbox FlatGeobuf read + calculate_shadow); no shadow parquet precompute.
```

#### 3.3.2 Plots and route demos

```bash
task plot:fixture   # offline fixtures
task plot:day       # campus day GIF (needs preprocess data)
task plot:route     # prints static/dynamic in-shadow % (needs network)
task demo:all       # preprocess + all plots
```

#### 3.3.3 Tests

```bash
task test
```

This runs the pytest suite under `tests/` with a coverage report.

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

#### 3.5.1 On-the-fly shadows

Shadow geometry depends only on the sun's position (azimuth and altitude),
not on the calendar date directly. At request time the sun position is
snapped to a 1° grid (`round_sun_position`) so dynamic routes can reuse the
same shadow union when consecutive edges share a sun cell.

Building and tree cast shadows are computed on the fly:

1. Read footprints for the query bbox from FlatGeobuf
   (`gpd.read_file(path, bbox=...)`).
2. Project shadows with `calculate_shadow` for the rounded sun cell.
3. Union coverage in metric CRS and measure edge shadow ratios.

A year-long sun-position grid (`build_sun_position_grid` →
`grid_sun_pos.pkl`) is still built during cheap preprocess for analysis;
it is not used to store shadow geometry.

#### 3.5.2 Why FlatGeobuf for footprints

Buildings and trees are stored as FlatGeobuf (`.fgb`) rather than Parquet
because FlatGeobuf supports genuine bounding-box-limited reads via GDAL.
GeoParquet bounding-box pushdown is not reliably available across the
project's geopandas version, so a Parquet source would require loading the
entire file per request.

---

## 4. HTTP API (`spatiotemporal_climate_model.api`)

FastAPI service over the shadow coverage and CoolWalks helpers. Interactive OpenAPI docs at `/docs` when the server is running.

### 4.1 Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness |
| `POST` | `/v1/shadow/line` | Arbitrary line → building / shadow / sun segments + ratios |
| `POST` | `/v1/shadow/polygon` | Polygon → building / shadow / sun regions + outdoor shadow ratio |
| `POST` | `/v1/shadow/route` | MultiLine / edge list coverage (`mode=static\|dynamic`) |
| `POST` | `/v1/shadow/polygon-export` | Shadow union GeoJSON for a **required** bbox (map overlay) |
| `POST` | `/v1/route/shortest` | Length-shortest path + shadow stats |
| `POST` | `/v1/route/coolwalks` | CoolWalks path (`preference` + `alpha`) + shortest reference |

CoolWalks edge cost with `preference=shade` (default) is `shade_len + alpha * sun_len`; with `preference=sun` the sides swap (`sun_len + alpha * shade_len`). `alpha = 1` recovers length-shortest. High `alpha` accepts longer detours but does **not** hard-cap path length.

Route `mode=dynamic` advances sun along the **chosen** path for metrics only; pathfinding still uses departure-time shade stamps. `/v1/shadow/route` with `mode=dynamic` evaluates a provided geometry at estimated arrival times (`walk_speed_kph`).

`network=fixture` routes on the synthetic city graph; `network=osm` downloads an OSMnx walk graph around the OD. Data paths honour `SCM_DATA_DIR`; set `SCM_USE_FIXTURE_CITY=1` to force fixture buildings.

### 4.2 Local and Docker

```sh
task api:serve          # fixture city → http://localhost:8000/docs
task docker:build
task docker:run         # Magdeburg buildings baked into the image
task docker:smoke       # build, run on :18080, query fixture + campus routes, stop
```

Synthetic city fixtures and plots: `tests/fixtures/city/`, `task plot:city`.

---

## 5. Thermal Comfort (`spatiotemporal_climate_model.thermal_comfort`)

### 5.1 Module layout

```
src/spatiotemporal_climate_model/thermal_comfort/
├── __init__.py
├── thermal_comfort.py
└── get_thermal_comfort.py
```

### 5.2 Description

This module estimates the Universal Thermal Climate Index (UTCI, Bröde
et al., 2012) from available environmental sensor or
forecast inputs: air temperature, relative humidity, wind speed, and,
optionally, wet-bulb globe temperature or globe temperature. Wind speed is
adjusted to the 10 m reference height using a logarithmic wind profile
prior to UTCI computation.

This module is a **standalone UTCI helper** today: it is not wired into
routing or shadow ratios, and it does not yet apply shade-adjusted mean
radiant temperature. Combining thermal comfort with `compute_*_shadow` is
planned later.

### 5.3 Installation

No separate installation is required; the module is installed with the
package (see Section 2). Its dependencies (`pythermalcomfort`, `thermofeel`,
`numpy`) are declared in `pyproject.toml` and locked in `uv.lock`.

---

## 6. Documentation

The documentation for this project is available at [kolumdium.github.io/spatiotemporal-climate-model/][docs]. To build and preview it locally, run `task docs-serve`.

The notebooks in [`notebooks/`][notebooks] are meant to highlight package functionality while answering specific questions within the context of the project. They can be seen as an examples gallery, usually going from more basic to more advanced topics, hence the numeration.

## 7. Contributing

Contributions are very much welcomed, see [CONTRIBUTING][contributing] for instructions.

## 8. References

- Bröde, P., et al. (2012). Deriving the operational procedure for the
  Universal Thermal Climate Index (UTCI). _International Journal of
  Biometeorology_, 56(3), 481–494.
- Sachsen-Anhalt Geodatenportal (LVermGeo).
  https://www.lvermgeo.sachsen-anhalt.de/de/gdp-geodaten-karten.html
- Boeing, G. OSMnx: New methods for acquiring, constructing, analyzing, and
  visualizing complex street networks.

## 9. Authors and Acknowledgments

This work is part of the [IMIQ project](https://github.com/imiq-project/).

This repository was initialized from the [ceda-project-copier][ceda-project-copier] template.

## 10. Citing

If you find this work useful or inspiring in your research, consider citing our work:

```bibtex

```

## 11. Contact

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
