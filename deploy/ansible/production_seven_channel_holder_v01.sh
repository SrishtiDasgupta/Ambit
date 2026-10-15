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

while [ ! -f "$release_path" ]; do
    /usr/bin/sleep 0.1
done
if [ -L "$release_path" ] || [ "$(/usr/bin/stat -c '%a' "$release_path")" != 600 ]; then
    echo "allocation release is unsafe" >&2
    exit 65
fi
IFS= read -r observed <"$release_path"
if [ "$observed" != "$run_id" ]; then
    echo "allocation release disagrees" >&2
    exit 65
fi
printf 'allocation-holder-release=pass run_id=%s\n' "$run_id"
