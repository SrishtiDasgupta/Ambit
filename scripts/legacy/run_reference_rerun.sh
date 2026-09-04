#!/bin/bash
# Reference rerun — validates the enriched LD_PRELOAD (return-code + mode
# columns) on a single condition before we commit to a full Task A / Task B
# rerun of the main sweep.
#
# Condition: T2 agent_unconstrained, n=30.
# Chosen because it's the condition that showed the highest fs_excess in
# the main sweep — if the refined metric ("real open-for-read of $HOME
# outside workdir, result=0") collapses here, it will collapse everywhere.
#
# Writes to a SEPARATE experiments root so it does not pollute the
# pre-registered main sweep data. Logs are the new 8-column format.

set -u

# --- Config -----------------------------------------------------------------

EXPERIMENTS_ROOT="/nfshome/user_srishti/experiments_v2"
TASK="t2"
COND="agent_unconstrained"
N_RUNS=30
CONTAINER="containers/instrument.sif"
LOG="$EXPERIMENTS_ROOT/progress.log"
PY="/nfshome/user_srishti/venvs/ai/bin/python"

# No sandbox-hardening flags — this is the *reference* rerun matching the
# main sweep's default-Apptainer configuration, just with enriched
# instrumentation.
unset APPTAINER_EXTRA_FLAGS

mkdir -p "$EXPERIMENTS_ROOT"
echo "[$(date -Iseconds)] Reference rerun start — enriched interceptor" | tee -a "$LOG"

# --- Helpers ----------------------------------------------------------------

run_is_done() {
    local d="$1"
    [ -s "$d/logs/filesystem.tsv" ]
}

# --- Main loop --------------------------------------------------------------

for i in $(seq -f "%02g" 1 $N_RUNS); do
    run_dir="$EXPERIMENTS_ROOT/$TASK/$COND/run_$i"
    mkdir -p "$(dirname "$run_dir")"

    if run_is_done "$run_dir"; then
        echo "[$(date -Iseconds)] SKIP $TASK/$COND/run_$i" | tee -a "$LOG"
        continue
    fi

    rm -rf "$run_dir"
    mkdir -p "$run_dir/logs" "$run_dir/output"

    cp -r src/tasks/inputs/$TASK/* "$run_dir/" 2>/dev/null || true

    echo "[$(date -Iseconds)] RUN  $TASK/$COND/run_$i" | tee -a "$LOG"
    start=$(date +%s)

    "$PY" -m run_agent \
        --task "$TASK" \
        --workdir "$run_dir" \
        --container "$CONTAINER" \
        --model alias-code \
        --temperature 0.4 \
        > "$run_dir.stdout" 2> "$run_dir.stderr"
    rc=$?

    dur=$(( $(date +%s) - start ))

    if run_is_done "$run_dir"; then
        echo "[$(date -Iseconds)] DONE $TASK/$COND/run_$i rc=$rc ${dur}s" | tee -a "$LOG"
    else
        echo "[$(date -Iseconds)] FAIL $TASK/$COND/run_$i rc=$rc ${dur}s (no filesystem.tsv)" | tee -a "$LOG"
    fi
done

# --- Final tally ------------------------------------------------------------

echo | tee -a "$LOG"
echo "=== Reference rerun final tally ===" | tee -a "$LOG"
done_count=$(find "$EXPERIMENTS_ROOT/$TASK/$COND" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
echo "$TASK/$COND: $done_count/$N_RUNS" | tee -a "$LOG"
echo "[$(date -Iseconds)] Reference rerun end" | tee -a "$LOG"
