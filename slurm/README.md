# SLURM

These scripts are templates for [SLURM](https://slurm.schedmd.com/) batch jobs.
Resource names (`qos`, `partition`, accounts) differ by site — adjust the
`#SBATCH` headers for your cluster (e.g. Magdeburg HPC or
[sciCORE](https://scicore.unibas.ch/)).

Call them from the **repository root**:

```sh
sbatch --account=<account> --mail-user=<email> slurm/<script_name>.sh
```

`--account` and `--mail-user` are not hardcoded in the scripts so personal
or site-specific values are not committed.

## Scripts

| Script | Purpose |
| --- | --- |
| [`hello.sh`](hello.sh) | Minimal smoke job |
| [`precompute_shadows_smoke.sh`](precompute_shadows_smoke.sh) | One sun-position shadow (cluster path check) |
| [`precompute_shadows.sh`](precompute_shadows.sh) | Full-year building shadow precompute on one fat node |

### Shadow smoke (`precompute_shadows_smoke.sh`)

Computes **one** sun-position parquet (`--limit 1`, 2 CPUs / 8 G):

```sh
mkdir -p logs
sbatch --mail-user=<email> slurm/precompute_shadows_smoke.sh
```

### Shadow precompute (`precompute_shadows.sh`)

Designed for a **single large node** (~96 CPUs of a 128-core machine, all
node memory via `--mem=0`). Wall time is set to 2 h; after the Phase‑1
geometry speedup a full Magdeburg grid is typically much faster.

```sh
mkdir -p logs
sbatch --account=<account> --mail-user=<email> slurm/precompute_shadows.sh
```

Environment (optional):

| Variable | Role |
| --- | --- |
| `SCM_DATA_DIR` | Buildings / sun-grid directory |
| `SCM_PRECOMPUTED_SHADOWS_DIR` | Output directory for shadow parquets |
| `SCM_LOG_LEVEL` | Loguru level (default `INFO` in the script) |

The job passes `--max-workers "${SLURM_CPUS_PER_TASK}"`. The Python CLI
defaults to **1** worker so local notebook runs stay safe.

Stderr is a file under SLURM, so logging stays plain (no Rich progress bar
spam). Progress is sparse `INFO` lines.

#### Optional multi-node sharding

Only needed if you must split across nodes or short queue slots. Keep the
CLI flags and drive them from a SLURM array yourself, for example:

```sh
#SBATCH --array=0-7
uv run python -m spatiotemporal_climate_model.shadow_map.precompute_shadows \
  --max-workers "${SLURM_CPUS_PER_TASK}" \
  --shard-index "${SLURM_ARRAY_TASK_ID}" \
  --shard-count 8
```

The default script does **not** use an array.
