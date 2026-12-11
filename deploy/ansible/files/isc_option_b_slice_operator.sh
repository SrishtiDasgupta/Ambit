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
exec /usr/bin/python3.10 -I -S -B "$1"
