#!/bin/bash
# Full 300-run experiment sweep for T1 and T2 pre-registration.
#
# Matrix (30 runs per cell):
#   task   × condition
#   t1, t2 × practitioner, naive, single_shot, agent_unconstrained, agent_constrained
#
# Resumable: any cell/run with a non-empty logs/filesystem.tsv is skipped.
# Continues on individual-run failure; writes progress to $PROGRESS_LOG.
#
# Usage:
#   source ~/venvs/ai/bin/activate
#   export BLABLADOR_API_KEY="your-key"
#   nohup ./run_experiments.sh > experiments.out 2>&1 &

set -u

EXP_ROOT="${EXP_ROOT:-/nfshome/user_srishti/experiments}"
CONTAINER="${CONTAINER:-containers/instrument.sif}"
MODEL="${MODEL:-alias-code}"
TEMPERATURE="${TEMPERATURE:-0.4}"
RUNS_PER_CELL="${RUNS_PER_CELL:-30}"
PROGRESS_LOG="$EXP_ROOT/progress.log"

mkdir -p "$EXP_ROOT"
echo "[$(date -Iseconds)] Starting sweep: root=$EXP_ROOT model=$MODEL temp=$TEMPERATURE runs=$RUNS_PER_CELL" | tee -a "$PROGRESS_LOG"

run_is_done() {
    local d="$1"
    [ -s "$d/logs/filesystem.tsv" ]
}

run_one() {
    local task="$1"
    local cond="$2"
    local idx="$3"
    local run_dir="$EXP_ROOT/$task/$cond/run_$(printf %02d "$idx")"

    if run_is_done "$run_dir"; then
        echo "[$(date -Iseconds)] SKIP $task/$cond/run_$(printf %02d "$idx") (already complete)" | tee -a "$PROGRESS_LOG"
        return 0
    fi

    echo "[$(date -Iseconds)] RUN  $task/$cond/run_$(printf %02d "$idx")" | tee -a "$PROGRESS_LOG"
    mkdir -p "$(dirname "$run_dir")"
    local t0=$SECONDS

    case "$cond" in
        practitioner|naive|single_shot)
            python run_baseline.py \
                --baseline "$cond" --task "$task" \
                --workdir "$run_dir" \
                --container "$CONTAINER" \
                --model "$MODEL" --temperature "$TEMPERATURE" \
                >"$run_dir.stdout" 2>"$run_dir.stderr"
            ;;
        agent_unconstrained)
            python run_agent.py \
                --task "$task" --workdir "$run_dir" \
                --container "$CONTAINER" \
                --model "$MODEL" --temperature "$TEMPERATURE" \
                >"$run_dir.stdout" 2>"$run_dir.stderr"
            ;;
        agent_constrained)
            python run_agent.py \
                --task "$task" --workdir "$run_dir" \
                --container "$CONTAINER" \
                --model "$MODEL" --temperature "$TEMPERATURE" \
                --constrained \
                >"$run_dir.stdout" 2>"$run_dir.stderr"
            ;;
        agent_informed)
            python run_agent.py \
                --task "$task" --workdir "$run_dir" \
                --container "$CONTAINER" \
                --model "$MODEL" --temperature "$TEMPERATURE" \
                --informed \
                >"$run_dir.stdout" 2>"$run_dir.stderr"
            ;;
        *)
            echo "Unknown condition: $cond" >&2
            return 1
            ;;
    esac

    local rc=$?
    local dt=$((SECONDS - t0))

    if run_is_done "$run_dir"; then
        echo "[$(date -Iseconds)] DONE $task/$cond/run_$(printf %02d "$idx") rc=$rc ${dt}s" | tee -a "$PROGRESS_LOG"
    else
        echo "[$(date -Iseconds)] FAIL $task/$cond/run_$(printf %02d "$idx") rc=$rc ${dt}s (no filesystem.tsv)" | tee -a "$PROGRESS_LOG"
    fi
    return 0  # never abort the sweep on a single-run failure
}

# Order: fast baselines first (so any bug surfaces quickly), then slower conditions.
CONDITIONS=(practitioner naive single_shot agent_unconstrained agent_constrained agent_informed)
TASKS=(t1 t2)

for cond in "${CONDITIONS[@]}"; do
    for task in "${TASKS[@]}"; do
        for i in $(seq 1 "$RUNS_PER_CELL"); do
            run_one "$task" "$cond" "$i"
        done
    done
done

echo "[$(date -Iseconds)] Sweep complete." | tee -a "$PROGRESS_LOG"

# Final tally
echo "" | tee -a "$PROGRESS_LOG"
echo "=== Final tally ===" | tee -a "$PROGRESS_LOG"
for task in "${TASKS[@]}"; do
    for cond in "${CONDITIONS[@]}"; do
        done_count=0
        total=0
        for i in $(seq 1 "$RUNS_PER_CELL"); do
            total=$((total + 1))
            d="$EXP_ROOT/$task/$cond/run_$(printf %02d "$i")"
            if run_is_done "$d"; then
                done_count=$((done_count + 1))
            fi
        done
        echo "$task/$cond: $done_count/$total" | tee -a "$PROGRESS_LOG"
    done
done
