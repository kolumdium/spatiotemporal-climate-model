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

Building cast shadows are computed on the fly at request time (bbox FlatGeobuf
read + `calculate_shadow`); there is no cluster shadow-precompute job.
