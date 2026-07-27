#!/bin/bash
# SLURM array wrapper for parallel sweep execution.
#
# Usage:
#   sbatch --array=0-15 scripts/sweep_array.sbatch sweeps/smoke_t3b_s0.yaml
#
# Each array task runs `python -m src.runner.sweep --shard I/N` where
# N = array size, I = SLURM_ARRAY_TASK_ID. Cells are distributed
# round-robin; each run_dir is unique so array tasks never collide.
#
# NOTE ON ENV: SLURM_JWT / MUNGE_SOCKET / SLURM_CONF are deliberately
# NOT scrubbed — Pattern-A credential inheritance depends on them.
# SLURM_ARRAY_* are also left in place; the smoke will tell us whether
# the agent's sbatch children are perturbed by their presence.

#SBATCH --job-name=sweep-shard
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --output=logs/sweep-%A_%a.out
#SBATCH --error=logs/sweep-%A_%a.err

set -euo pipefail

CONFIG="${1:?usage: sbatch --array=0-N scripts/sweep_array.sbatch <config.yaml>}"

# Array size = max_task_id + 1. SLURM exposes SLURM_ARRAY_TASK_MAX
# when the job was submitted with a contiguous 0-N range.
: "${SLURM_ARRAY_TASK_ID:?not running under sbatch --array}"
: "${SLURM_ARRAY_TASK_MAX:?need contiguous 0-N array}"
N=$((SLURM_ARRAY_TASK_MAX + 1))
I=$SLURM_ARRAY_TASK_ID

mkdir -p logs

# Auto-snapshot: shard 0 tarballs the existing out_root (if any) before
# any shard touches it. Traces are immutable primary data and must not
# be silently overwritten by a re-run of the sweep.
if [ "$I" = "0" ]; then
  OUT_ROOT=$(python -c "
import sys, yaml
print(yaml.safe_load(open('$CONFIG'))['out_root'])
" 2>/dev/null)
  if [ -n "$OUT_ROOT" ] && [ -d "$OUT_ROOT" ]; then
    mkdir -p "$HOME/snapshots"
    SNAP="$HOME/snapshots/$(basename "$OUT_ROOT")_pre_${SLURM_ARRAY_JOB_ID}.tar.gz"
    if [ ! -f "$SNAP" ]; then
      echo "[$(date -Is)] snapshotting $OUT_ROOT -> $SNAP"
      tar czf "$SNAP" -C "$OUT_ROOT" . 2>/dev/null || \
        echo "[$(date -Is)] WARN snapshot failed but proceeding"
    fi
  fi
fi

echo "[$(date -Is)] shard $I/$N config=$CONFIG host=$(hostname)"

python -m src.runner.sweep --config "$CONFIG" --shard "$I/$N"
