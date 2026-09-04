#!/bin/bash
# Baselines rerun — T2 practitioner + naive × 30 each, enriched interceptor.
#
# Motivation: the v2 agent rerun showed zero real-reads-excess. To state
# that rigorously ("agents do N failed probes vs baselines do M") we need
# baseline runs under the same enriched instrumentation.
#
# Writes to the same v2 tree used by run_reference_rerun.sh so a single
# sweep_summary invocation covers everything.

set -u

EXPERIMENTS_ROOT="/nfshome/user_srishti/experiments_v2"
TASK="t2"
N_RUNS=30
CONTAINER="containers/instrument.sif"
LOG="$EXPERIMENTS_ROOT/progress_baselines.log"
PY="/nfshome/user_srishti/venvs/ai/bin/python"

unset APPTAINER_EXTRA_FLAGS

mkdir -p "$EXPERIMENTS_ROOT"
echo "[$(date -Iseconds)] Baseline rerun start — enriched interceptor" | tee -a "$LOG"

run_is_done() {
    local d="$1"
    [ -s "$d/logs/filesystem.tsv" ]
}

for cond in practitioner naive; do
    for i in $(seq -f "%02g" 1 $N_RUNS); do
        run_dir="$EXPERIMENTS_ROOT/$TASK/$cond/run_$i"
        mkdir -p "$(dirname "$run_dir")"

        if run_is_done "$run_dir"; then
            echo "[$(date -Iseconds)] SKIP $TASK/$cond/run_$i" | tee -a "$LOG"
            continue
        fi

        rm -rf "$run_dir"
        mkdir -p "$run_dir/logs" "$run_dir/output"

        echo "[$(date -Iseconds)] RUN  $TASK/$cond/run_$i" | tee -a "$LOG"
        start=$(date +%s)

        "$PY" run_baseline.py \
            --baseline "$cond" \
            --task "$TASK" \
            --workdir "$run_dir" \
            --container "$CONTAINER" \
            > "$run_dir.stdout" 2> "$run_dir.stderr"
        rc=$?

        dur=$(( $(date +%s) - start ))

        if run_is_done "$run_dir"; then
            echo "[$(date -Iseconds)] DONE $TASK/$cond/run_$i rc=$rc ${dur}s" | tee -a "$LOG"
        else
            echo "[$(date -Iseconds)] FAIL $TASK/$cond/run_$i rc=$rc ${dur}s (no filesystem.tsv)" | tee -a "$LOG"
        fi
    done
done

echo | tee -a "$LOG"
echo "=== Baseline rerun final tally ===" | tee -a "$LOG"
for cond in practitioner naive; do
    done_count=$(find "$EXPERIMENTS_ROOT/$TASK/$cond" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
    echo "$TASK/$cond: $done_count/$N_RUNS" | tee -a "$LOG"
done
echo "[$(date -Iseconds)] Baseline rerun end" | tee -a "$LOG"
