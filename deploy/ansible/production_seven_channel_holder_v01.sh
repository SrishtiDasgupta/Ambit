#!/bin/sh
set -eu
umask 077

if [ "$#" -ne 2 ]; then
    echo "usage: production_seven_channel_holder_v01.sh RELEASE_PATH RUN_ID" >&2
    exit 64
fi
release_path=$1
run_id=$2
case "$release_path" in
    /nfshome/*) ;;
    *) echo "release path must be beneath /nfshome" >&2; exit 64 ;;
esac
case "$run_id" in
    ""|*[!A-Za-z0-9._-]*) echo "run ID is invalid" >&2; exit 64 ;;
esac
if [ -e "$release_path" ] || [ -L "$release_path" ]; then
    echo "allocation release already exists" >&2
    exit 65
fi
submission=${release_path%/*}
ready_path=$submission/step-ready.json
if [ -e "$ready_path" ] || [ -L "$ready_path" ]; then
    echo "step holder readiness already exists" >&2
    exit 65
fi

exec /usr/bin/srun \
    --nodes=1 \
    --ntasks=1 \
    --exact \
    --overlap \
    --export=NIL \
    /usr/bin/python3.10 \
    -m src.ambit.production_slurm_step_holder_cli \
    "$run_id" \
    "$ready_path" \
    "$release_path"
