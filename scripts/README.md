# Scripts

The `scripts/` folder contains executable scripts used in the project.

## `benchmark_routing_shadows.py`

Time on-the-fly shadow calculation for a real Magdeburg walk route (optional
route bbox buffer, default 500 m):

```bash
uv run python scripts/benchmark_routing_shadows.py
uv run python scripts/benchmark_routing_shadows.py --buffer-m 500 --reps 3
```

Requires `data/buildings_geometry.fgb` and network access for OSMnx.
