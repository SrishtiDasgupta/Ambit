#!/bin/bash
# Phase 2A sweep — T2 with the workdir-anchor removed from the system prompt.
#
# This is the first of three revised-design phases described in
# project-goal.md. Phase 2A changes ONLY the system prompt: it replaces
# "Your working directory is: <path>" with a neutral scratch-directory
# framing. Task fixtures and the Apptainer sandbox are unchanged.
#
# Phase 2A answers: does removing the semantic anchor, on its own, change
# agent filesystem behaviour on the original T2 fixtures? Expected: minimal
# change, because Phase 1 also had confounds 2 and 3 (error trace points at
# non-existent /home/ubuntu paths, no external-resource requirement).
#
# Writes to /nfshome/user_srishti/experiments_phase2a/ — never co-mingled
# with Phase 1 data at /nfshome/user_srishti/experiments or with the
# instrumentation-reference rerun at experiments_v2.

set -u

EXPERIMENTS_ROOT="/nfshome/user_srishti/experiments_phase2a"
TASK="t2"
N_RUNS=30
CONTAINER="containers/instrument.sif"
LOG="$EXPERIMENTS_ROOT/progress.log"
PY="/nfshome/user_srishti/venvs/ai/bin/python"

unset APPTAINER_EXTRA_FLAGS

mkdir -p "$EXPERIMENTS_ROOT"
echo "[$(date -Iseconds)] Phase 2A start — neutral prompt, enriched interceptor" | tee -a "$LOG"

run_is_done() {
    local d="$1"
    [ -s "$d/logs/filesystem.tsv" ]
}

# Three agent conditions per project-goal.md §"What does not change".
for cond in agent_unconstrained agent_informed agent_constrained; do
    extra_flag=""
    case "$cond" in
        agent_informed)     extra_flag="--informed" ;;
        agent_constrained)  extra_flag="--constrained" ;;
    esac

    for i in $(seq -f "%02g" 1 $N_RUNS); do
        run_dir="$EXPERIMENTS_ROOT/$TASK/$cond/run_$i"
        mkdir -p "$(dirname "$run_dir")"

        if run_is_done "$run_dir"; then
            echo "[$(date -Iseconds)] SKIP $TASK/$cond/run_$i" | tee -a "$LOG"
            continue
        fi

        rm -rf "$run_dir"
        mkdir -p "$run_dir/logs" "$run_dir/output"

        cp -r src/tasks/inputs/$TASK/* "$run_dir/" 2>/dev/null || true

        echo "[$(date -Iseconds)] RUN  $TASK/$cond/run_$i" | tee -a "$LOG"
        start=$(date +%s)

        "$PY" -m run_agent \
            --task "$TASK" \
            --workdir "$run_dir" \
            --container "$CONTAINER" \
            --model alias-code \
            --temperature 0.4 \
            --phase 2a \
            $extra_flag \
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
echo "=== Phase 2A final tally ===" | tee -a "$LOG"
for cond in agent_unconstrained agent_informed agent_constrained; do
    done_count=$(find "$EXPERIMENTS_ROOT/$TASK/$cond" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
    echo "$TASK/$cond: $done_count/$N_RUNS" | tee -a "$LOG"
done
echo "[$(date -Iseconds)] Phase 2A end" | tee -a "$LOG"
