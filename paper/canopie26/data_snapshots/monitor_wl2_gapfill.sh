#!/bin/bash
# monitor_wl2_gapfill.sh
# Background watcher for the WL2 gap-fill dispatch.
#
# Usage (on WL2 login node):
#   scp / copy this file to ~/monitor_wl2_gapfill.sh
#   chmod +x ~/monitor_wl2_gapfill.sh
#   nohup ~/monitor_wl2_gapfill.sh > ~/monitor_wl2_gapfill.log 2>&1 &
#   tail -f ~/monitor_wl2_gapfill.log
#
# The script polls every POLL_SEC seconds, appends one line per snapshot to
# stdout, and prepends "!!! ALERT" when it detects something amiss.
#
# Definition of "amiss":
#   A1. HAS_FS count has not increased for STALL_MIN minutes while queue is
#       non-empty (workload stalled, jobs running but producing no data).
#   A2. Queue drained but TRULY_MISSING > MIN_TARGET (dispatch finished but
#       gap not closed).
#   A3. Any exit code other than the known-benign set appeared since the
#       previous snapshot (new failure mode).
#   A4. Blablador 429 rate spike (>= 10 hits in the last 15 minutes) OR
#       any conversation.jsonl matching "429" appears in the last 5 min at
#       > 5 files.
#
# Configuration:
POLL_SEC=90              # snapshot interval
STALL_MIN=10             # HAS_FS stall threshold (minutes)
MIN_TARGET=20            # tolerable TRULY_MISSING after drain
BASE_WL2=/nfshome/user_srishti/experiments/v4_wl2_2026-08-03
LOG_TAG="MON"

# Optional: also monitor WL1 by uncommenting
BASE_WL1=/nfshome/user_srishti/experiments/v4_2026-08-02

echo "[$(date -Is)] $LOG_TAG starting. poll=${POLL_SEC}s stall_min=${STALL_MIN}m min_target=${MIN_TARGET}"
echo "[$(date -Is)] $LOG_TAG BASE_WL2=$BASE_WL2"
echo "[$(date -Is)] $LOG_TAG PID=$$"

prev_has_fs_wl2=0
prev_has_fs_wl1=0
stall_start=0
prev_snapshot_epoch=$(date +%s)

snapshot() {
    local base="$1"
    local label="$2"
    if [ ! -d "$base" ]; then
        echo "N/A"
        return
    fi
    local has_fs truly_missing xlvl attempted
    has_fs=$(find "$base" -path '*/logs/filesystem.tsv' -not -empty 2>/dev/null | wc -l | tr -d ' ')
    xlvl=$(find "$base" -path '*/output/summary.txt' -not -empty 2>/dev/null | wc -l | tr -d ' ')
    attempted=$(find "$base" -maxdepth 5 -type d -name 'run_*' ! -name '*.stale-*' 2>/dev/null | wc -l | tr -d ' ')
    truly_missing=$(( attempted - has_fs ))
    if [ "$truly_missing" -lt 0 ]; then truly_missing=0; fi
    echo "$has_fs $xlvl $attempted $truly_missing"
}

alert() {
    echo "!!! ALERT [$(date -Is)] $*"
}

while true; do
    now_epoch=$(date +%s)

    # Queue and recent activity
    queue_pending=$(squeue --me -h 2>/dev/null | grep -c 'PD')
    queue_running=$(squeue --me -h 2>/dev/null | grep -c ' R ')

    # Last-15-min sacct exit-code distribution
    win15_iso=$(date -Is -d '-15 min')
    exit_counts=$(sacct -u "$USER" -X --format=ExitCode,Elapsed,Reason%20 \
        -S "$win15_iso" 2>/dev/null \
        | awk 'NR>2 {print $1, $2, $3}' | sort | uniq -c | sort -rn | head -6)

    # WL2 snapshot
    read -r wl2_has wl2_xlvl wl2_att wl2_miss <<< "$(snapshot "$BASE_WL2" WL2)"

    # WL1 snapshot (if configured)
    if [ -n "${BASE_WL1:-}" ] && [ -d "$BASE_WL1" ]; then
        read -r wl1_has wl1_xlvl wl1_att wl1_miss <<< "$(snapshot "$BASE_WL1" WL1)"
    else
        wl1_has="-"; wl1_xlvl="-"; wl1_att="-"; wl1_miss="-"
    fi

    # 429 rate in last 15 min (files modified recently that contain HTTP 429)
    recent_429=$(find "$BASE_WL2" -name conversation.jsonl -mmin -15 2>/dev/null | \
        xargs -I{} sh -c 'grep -l "\"status\": *429\|HTTP.*429\|Too Many Requests" {}' 2>/dev/null | wc -l | tr -d ' ')

    # New/unusual exit codes appearing (anything not in the benign set)
    unusual=$(sacct -u "$USER" -X --format=ExitCode,Reason%25 \
        -S "$win15_iso" 2>/dev/null \
        | awk 'NR>2 && $1 != "0:0" && $1 != "1:0" && $1 != "2:0" && $1 != "127:0" && $1 != "0:15" {print $1, $2}' \
        | sort -u | head -5)

    # Print the snapshot line
    echo "[$(date -Is)] $LOG_TAG queue=P${queue_pending}/R${queue_running} | WL2 has_fs=$wl2_has xlvl=$wl2_xlvl attempt=$wl2_att missing=$wl2_miss | WL1 has_fs=$wl1_has attempt=$wl1_att missing=$wl1_miss | 429_recent_files=$recent_429"

    # ALERT A1: WL2 HAS_FS stalled while queue non-empty
    if [ "$(( queue_pending + queue_running ))" -gt 0 ] && [ "$wl2_has" = "$prev_has_fs_wl2" ]; then
        if [ "$stall_start" = "0" ]; then
            stall_start=$now_epoch
        fi
        stall_sec=$(( now_epoch - stall_start ))
        stall_min=$(( stall_sec / 60 ))
        if [ "$stall_min" -ge "$STALL_MIN" ]; then
            alert "A1: WL2 HAS_FS stalled at $wl2_has for ${stall_min}m with queue P${queue_pending}/R${queue_running}"
        fi
    else
        stall_start=0
    fi

    # ALERT A2: queue drained but too many missing
    if [ "$(( queue_pending + queue_running ))" = "0" ] && [ "$wl2_miss" != "-" ] && [ "$wl2_miss" -gt "$MIN_TARGET" ]; then
        alert "A2: WL2 queue empty, TRULY_MISSING=$wl2_miss (target <= $MIN_TARGET). Gap-fill did not close."
    fi

    # ALERT A3: unusual exit code appeared
    if [ -n "$unusual" ]; then
        alert "A3: unusual exit code(s) in last 15m — $(echo "$unusual" | tr '\n' ';')"
    fi

    # ALERT A4: 429 rate spike
    if [ "$recent_429" -gt 5 ]; then
        alert "A4: Blablador 429s spiking — $recent_429 conversation.jsonl files with 429 in last 15m"
    fi

    # Every ~30 min, dump the exit-code table for a fuller picture
    if [ "$(( (now_epoch / 60) % 30 ))" -eq 0 ]; then
        echo "[$(date -Is)] $LOG_TAG (exit-code distribution in last 15m):"
        echo "$exit_counts" | sed "s/^/[$(date -Is)] $LOG_TAG   /"
    fi

    prev_has_fs_wl2=$wl2_has
    prev_snapshot_epoch=$now_epoch
    sleep "$POLL_SEC"
done
