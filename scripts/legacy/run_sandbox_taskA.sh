#!/bin/bash
# Task A — Sandbox control experiment for T2.
#
# Re-runs T2 agent_unconstrained with apptainer --containall --no-home.
# Hypothesis: fs_home (the dominant excess zone in the main sweep) collapses
# toward zero, while fs_software / fs_workdir are unchanged. If confirmed,
# this attributes the default-Apptainer agent amplification to the permissive
# bind-mount policy specifically, closing the causal loop on the original
# research question.
#
# Writes to a SEPARATE experiments root so it does not pollute the
# pre-registered main sweep data.
#
# See: docs/sandbox_configuration_todo.md, docs/results_summary.md §Caveats 2.

set -u

# --- Config -----------------------------------------------------------------

EXPERIMENTS_ROOT="/nfshome/user_srishti/experiments_sandboxA"
TASK="t2"
COND="agent_unconstrained_contained"
N_RUNS=30
CONTAINER="containers/instrument.sif"
LOG="$EXPERIMENTS_ROOT/progress.log"
# Use the venv Python that has openai installed; activating is not
# enough when the calling shell is in the EESSI module environment.
PY="/nfshome/user_srishti/venvs/ai/bin/python"

# The one thing that makes this run different from the main sweep:
export APPTAINER_EXTRA_FLAGS="--containall --no-home"

mkdir -p "$EXPERIMENTS_ROOT"
echo "[$(date -Iseconds)] Task A start — APPTAINER_EXTRA_FLAGS='$APPTAINER_EXTRA_FLAGS'" | tee -a "$LOG"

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

    # Copy task inputs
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
echo "=== Task A final tally ===" | tee -a "$LOG"
done_count=$(find "$EXPERIMENTS_ROOT/$TASK/$COND" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
echo "$TASK/$COND: $done_count/$N_RUNS" | tee -a "$LOG"
echo "[$(date -Iseconds)] Task A end" | tee -a "$LOG"
