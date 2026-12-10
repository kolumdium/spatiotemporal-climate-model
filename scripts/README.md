# Scripts

Runnable demos invoked by Taskfile `plot:*` / `demo:all` (from the repository root).

| Script | Task | Purpose |
| --- | --- | --- |
| [`plot_fixture_shadows.py`](plot_fixture_shadows.py) | `task plot:fixture` | Fixture PNG + Magdeburg-season GIF → `tests/artifacts/` |
| [`plot_day_shadows.py`](plot_day_shadows.py) | `task plot:day` | Campus-bbox day shadow GIF (needs `data/buildings_geometry.fgb`) |
| [`demo_route_shadow_ratios.py`](demo_route_shadow_ratios.py) | `task plot:route` | Static/dynamic walk shadow % + route sketch PNG (needs data + network) |
| [`plot_campus_route_shadows.py`](plot_campus_route_shadows.py) | `task plot:campus-route` | OVGU FIN → Wissenschaftshafen sun/shadow PNG (pre-fork golden) |

```bash
task plot:fixture
task plot:day
task plot:route
task plot:campus-route
task demo:all   # preprocess:cheap then all plot:* tasks
```
