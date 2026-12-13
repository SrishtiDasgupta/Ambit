#!/bin/sh
# Called only by root inside an unshared, non-propagating mount namespace.
set -eu
test "$(id -u)" = 0
test "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)"
slice=/sys/fs/cgroup/user.slice/user-39200065.slice
test "$(cat "$slice/cpu.max")" = '200000 100000'
test "$(cat "$slice/memory.max")" = '4294967296'
mkdir -p /sys/fs/cgroup/ambit-observed
mount --bind "$slice" /sys/fs/cgroup/ambit-observed
tag=${1%/*}
tag=${tag##*/isc-campaign-shell-}
case "$tag" in ''|*[!a-z0-9]*) exit 1 ;; esac
request=/var/lib/ambit-final-freeze/journals/$tag.namespace.json
if test -f "$request"; then
    /usr/bin/python3.10 -IB -c '
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
sys.path.insert(0, json.loads(p.read_bytes())["package"])
from src.ambit.isc_writable_roots import seal_supervisor_scope
seal_supervisor_scope(p)
' "$request"
fi
exec /usr/bin/python3.10 -I -S -B "$1"
