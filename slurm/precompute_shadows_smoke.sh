#!/bin/bash
# Smoke-test: compute a single building shadow parquet on the cluster.
# Submit from the repository root (after pulling this change):
#   sbatch --mail-user=<email> slurm/precompute_shadows_smoke.sh
#
# Success: log shows "Limited to first 1" / "Finished 1 shadows", and a file
# under precomputed_shadows/shadow_az_*_alt_*.parquet
#SBATCH --job-name=precompute-shadows-smoke
#SBATCH --cpus-per-task=2
#SBATCH --mem=8G
#SBATCH --partition=all
#SBATCH --time=0:15:00
#SBATCH --output=logs/precompute_shadows_smoke_%j.o
#SBATCH --error=logs/precompute_shadows_smoke_%j.e
#SBATCH --mail-type=END,FAIL,TIME_LIMIT
# Optional: add `#SBATCH --mail-user=...` locally; do not commit personal addresses.

set -euo pipefail

cd "${SLURM_SUBMIT_DIR:-.}"
mkdir -p logs

export SCM_LOG_LEVEL="${SCM_LOG_LEVEL:-INFO}"

uv run python -m spatiotemporal_climate_model.shadow_map.precompute_shadows \
  --max-workers "${SLURM_CPUS_PER_TASK}" \
  --limit 1 \
  --log-level "${SCM_LOG_LEVEL}"
