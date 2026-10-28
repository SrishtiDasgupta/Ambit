#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 3 ]; then
    echo "usage: production_distributed_smoke_holder_v01.sh RELEASE_PATH RUN_ID NODE_COUNT" >&2
    exit 64
fi
release_path=$1
run_id=$2
node_count=$3
case "$release_path" in
    /nfshome/*/allocation-release) ;;
    *) echo "release path must be an allocation-release beneath /nfshome" >&2; exit 64 ;;
esac
case "$run_id" in
    ""|*[!A-Za-z0-9._-]*) echo "run ID is invalid" >&2; exit 64 ;;
esac
case "$node_count" in
    1|2|4|8|16) ;;
    *) echo "node count is invalid" >&2; exit 64 ;;
esac
: "${SLURM_JOB_ID:?missing scheduler job identity}"
: "${SLURM_JOB_NODELIST:?missing scheduler allocation identity}"

submission=${release_path%/*}
ready_path=$submission/holder-ready
if [ -e "$ready_path" ] || [ -L "$ready_path" ]; then
    echo "holder readiness already exists" >&2
    exit 65
fi
(
    set -C
    printf 'run_id=%s\njob_id=%s\nnode_list=%s\nnode_count=%s\n' \
        "$run_id" "$SLURM_JOB_ID" "$SLURM_JOB_NODELIST" "$node_count" \
        > "$ready_path"
)
chmod 0600 "$ready_path"

elapsed=0
while [ ! -e "$release_path" ]; do
    if [ -L "$release_path" ]; then
        echo "allocation release is a symbolic link" >&2
        exit 65
    fi
    if [ "$elapsed" -ge 840 ]; then
        echo "allocation release timed out" >&2
        exit 75
    fi
    /usr/bin/sleep 1
    elapsed=$((elapsed + 1))
done
if [ ! -f "$release_path" ] || [ -L "$release_path" ]; then
    echo "allocation release is unsafe" >&2
    exit 65
fi
release_value=$(/usr/bin/sed -n '1p' "$release_path")
if [ "$release_value" != "$run_id" ]; then
    echo "allocation release disagrees" >&2
    exit 65
fi

exec /usr/bin/srun \
    --nodes="$node_count" \
    --ntasks="$node_count" \
    --ntasks-per-node=1 \
    --exact \
    --export=NIL \
    /usr/bin/sleep 5
