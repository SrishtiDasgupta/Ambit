#!/bin/bash
# Phase 2 sweep progress reporter.
# Reads experiments_phase2/ layout and progress.log to print:
#   - completed / 270 with a coarse ETA
#   - per-cell counts (3 tasks x 3 conditions x 30)
#   - whether the launcher process is still alive
#
# Usage:
#   bash phase2_progress.sh           # one-shot
#   watch -n 60 bash phase2_progress.sh   # live

set -u
ROOT="${EXPERIMENTS_ROOT:-/nfshome/user_srishti/experiments_phase2}"
N_RUNS=30
TOTAL=$((3 * 3 * N_RUNS))
LOG="$ROOT/progress.log"
PIDFILE="${PIDFILE:-/tmp/phase2.pid}"

if [ ! -d "$ROOT" ]; then
    echo "no experiments_phase2 directory at $ROOT — nothing to report"
    exit 0
fi

# 1) Total completed (non-empty filesystem.tsv files)
done_runs=$(find "$ROOT" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
pct=$(awk -v d="$done_runs" -v t="$TOTAL" 'BEGIN{ printf "%.1f", (d*100)/t }')

# 2) Liveness of the launcher
alive="unknown"
pid=""
if [ -f "$PIDFILE" ]; then
    pid=$(cat "$PIDFILE")
    if kill -0 "$pid" 2>/dev/null; then
        alive="alive"
    else
        alive="dead"
    fi
fi

# 3) Per-cell breakdown
printf '\n=== Phase 2 progress ===  %s\n' "$(date -Iseconds)"
printf 'Launcher: pid=%s status=%s\n' "${pid:-?}" "$alive"
printf 'Completed: %d / %d  (%s%%)\n\n' "$done_runs" "$TOTAL" "$pct"

printf '%-5s %-22s %5s\n' "task" "condition" "done/N"
printf '%-5s %-22s %5s\n' "----" "----------------------" "------"
for task in t2a t2b t2c; do
    for cond in agent_unconstrained agent_informed agent_constrained; do
        d=$(find "$ROOT/$task/$cond" -name filesystem.tsv -size +0 2>/dev/null | wc -l)
        printf '%-5s %-22s %3d/%d\n' "$task" "$cond" "$d" "$N_RUNS"
    done
done

# 4) ETA from average DONE-line timing in progress.log
if [ -f "$LOG" ] && [ "$done_runs" -gt 0 ]; then
    avg_secs=$(awk '/DONE/ { match($0,/([0-9]+)s/,a); if(a[1]){ s+=a[1]; n++ } }
                    END   { if(n) printf "%.0f", s/n; else print 0 }' "$LOG")
    if [ "$avg_secs" -gt 0 ]; then
        remaining=$((TOTAL - done_runs))
        eta_secs=$((remaining * avg_secs))
        eta_h=$((eta_secs / 3600))
        eta_m=$(((eta_secs % 3600) / 60))
        printf '\nAvg run: %ds  |  Remaining: %d  |  ETA: %dh%02dm\n' \
               "$avg_secs" "$remaining" "$eta_h" "$eta_m"
    fi
fi

# 5) Last 5 log lines so you see what it's currently doing
if [ -f "$LOG" ]; then
    printf '\n--- last 5 progress.log lines ---\n'
    tail -5 "$LOG"
fi
