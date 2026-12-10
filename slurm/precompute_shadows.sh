#!/bin/bash
# Precompute building shadow maps on a single large node.
# Submit from the repository root:
#   sbatch --account=<account> --mail-user=<email> slurm/precompute_shadows.sh
#
# Adjust partition/qos/time for your site. Defaults target ~128-core / high-RAM nodes.
#SBATCH --job-name=precompute-shadows
#SBATCH --cpus-per-task=96
#SBATCH --mem=0
#SBATCH --time=2:00:00
#SBATCH --output=logs/precompute_shadows_%j.o
#SBATCH --error=logs/precompute_shadows_%j.e
#SBATCH --mail-type=END,FAIL,TIME_LIMIT
# Optional: add `#SBATCH --mail-user=...` and `#SBATCH --qos=...` locally;
# do not commit personal addresses.

set -euo pipefail

mkdir -p logs

# Optional path overrides (e.g. data / output on scratch):
# export SCM_DATA_DIR=/path/to/shadow_map/data
# export SCM_PRECOMPUTED_SHADOWS_DIR=/path/to/precomputed_shadows
export SCM_LOG_LEVEL="${SCM_LOG_LEVEL:-INFO}"

# One process pool sized to the allocated CPUs. Default CLI max_workers is 1
# (laptop-safe); HPC must pass this explicitly.
uv run python -m spatiotemporal_climate_model.shadow_map.precompute_shadows \
  --max-workers "${SLURM_CPUS_PER_TASK}" \
  --log-level "${SCM_LOG_LEVEL}"
