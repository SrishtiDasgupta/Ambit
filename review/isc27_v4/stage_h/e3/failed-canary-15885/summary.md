# E3 canary job 15885

The eight-node job stopped at the readiness gate before its first `srun`. The sealed success archive contained a single native `sbatch` execution and its print of `15885`. The launch command placed the bare `--exclusive` flag in argv. The frozen E1 validator rejected that argv form and the workers withheld admission. The corrected launcher places `#SBATCH --exclusive` in the script and preserves the exact E1 checks.
