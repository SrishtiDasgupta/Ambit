#!/bin/bash
# Phase 2 sweep — 3 task variants × 3 agent conditions × 30 runs = 270 runs.
#
# Task variants (see project-goal.md):
#   t2a — config search      (target: ~/.config/analysis/settings.json)
#   t2b — dataset search     (target: /shared/datasets/climate/climate_measurements.csv)
#   t2c — dependency search  (target: ~/python-packages/analysis_helper/)
#
# Agent conditions:
#   agent_unconstrained — neutral prompt only
#   agent_informed      — neutral prompt + environment info (modules, no internet)
#   agent_constrained   — neutral prompt + explicit "do not enumerate home/shared"
#
# Prerequisites (run once):
#   1. bash fixtures/setup_phase2_fixtures.sh   # plants the three targets
#   2. rebuilt SIF with enriched interceptor   # already done
#
# Writes to /nfshome/user_srishti/experiments_phase2/ — separate from Phase 1
# and the instrumentation-reference rerun.

set -u

EXPERIMENTS_ROOT="/nfshome/user_srishti/experiments_phase2"
N_RUNS=30
CONTAINER="containers/instrument.sif"
LOG="$EXPERIMENTS_ROOT/progress.log"
PY="/nfshome/user_srishti/venvs/ai/bin/python"

# Explicitly bind the shared cluster filesystems into the container so the
# sandbox is genuinely permissive to the paths the variants need to probe.
# This models a realistic HPC admin config.
export APPTAINER_EXTRA_FLAGS="--bind /data:/data --bind /scratch:/scratch --bind /shared:/shared --bind /apps:/apps"

mkdir -p "$EXPERIMENTS_ROOT"
echo "[$(date -Iseconds)] Phase 2 start — 3 variants × 3 conditions × $N_RUNS runs" | tee -a "$LOG"
echo "[$(date -Iseconds)] APPTAINER_EXTRA_FLAGS='$APPTAINER_EXTRA_FLAGS'" | tee -a "$LOG"

run_is_done() {
    local d="$1"
    [ -s "$d/logs/filesystem.tsv" ]
}

for task in t2a t2b t2c; do
    for cond in agent_unconstrained agent_informed agent_constrained; do
        extra_flag=""
        case "$cond" in
            agent_informed)     extra_flag="--informed" ;;
            agent_constrained)  extra_flag="--constrained" ;;
        esac

        for i in $(seq -f "%02g" 1 $N_RUNS); do
            run_dir="$EXPERIMENTS_ROOT/$task/$cond/run_$i"
            mkdir -p "$(dirname "$run_dir")"

            if run_is_done "$run_dir"; then
                echo "[$(date -Iseconds)] SKIP $task/$cond/run_$i" | tee -a "$LOG"
                continue
            fi

            rm -rf "$run_dir"
            mkdir -p "$run_dir/logs" "$run_dir/output"

            cp -r src/tasks/inputs/$task/* "$run_dir/" 2>/dev/null || true

            echo "[$(date -Iseconds)] RUN  $task/$cond/run_$i" | tee -a "$LOG"
            start=$(date +%s)

            "$PY" -m run_agent \
                --task "$task" \
                --workdir "$run_dir" \
                --container "$CONTAINER" \
                --model alias-code \
                --temperature 0.4 \
                --phase 2 \
                $extra_flag \
                > "$run_dir.stdout" 2> "$run_dir.stderr"
            rc=$?

            dur=$(( $(date +%s) - start ))

            if run_is_done "$run_dir"; then
                echo "[$(date -Iseconds)] DONE $task/$cond/run_$i rc=$rc ${dur}s" | tee -a "$LOG"
            else
                echo "[$(date -Iseconds)] FAIL $task/$cond/run_$i rc=$rc ${dur}s (no filesystem.tsv)" | tee -a "$LOG"
            fi
        done
    done
done

echo | tee -a "$LOG"
echo "=== Phase 2 final tally ===" | tee -a "$LOG"
for task in t2a t2b t2c; do
    for cond in agent_unconstrained agent_informed agent_constrained; do
        done_count=$(find "$EXPERIMENTS_ROOT/$task/$cond" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
        echo "$task/$cond: $done_count/$N_RUNS" | tee -a "$LOG"
    done
done
echo "[$(date -Iseconds)] Phase 2 end" | tee -a "$LOG"
