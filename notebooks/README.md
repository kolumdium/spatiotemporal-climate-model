# Notebooks

| Notebook | Purpose |
| --- | --- |
| [`example_shadow_ratio.ipynb`](example_shadow_ratio.ipynb) | Static/dynamic route shadow ratios via `compute_shadow_ratio` |

For day GIFs and fixture plots prefer the Taskfile demos (`task plot:fixture`, `task plot:day`, `task plot:route`) instead of notebooks.

## Running notebooks

```bash
uv run --with jupyter jupyter lab
```

If Jupyter is launched outside the project environment (e.g. Open OnDemand), register the kernel:

```bash
uv run python -m ipykernel install --user --name=spatiotemporal_climate_model --display-name "Python [uv env: spatiotemporal_climate_model]"
```
