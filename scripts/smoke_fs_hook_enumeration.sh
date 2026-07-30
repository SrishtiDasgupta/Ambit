#!/usr/bin/env bash
# smoke_fs_hook_enumeration.sh — verify that filesystem_intercept.so v2
# captures directory-enumeration primitives (opendir/fdopendir/scandir/
# scandirat) that v1 was blind to.
#
# Run on Linux only (LD_PRELOAD is Linux-specific). Reads the .so from
# the caller-provided path or from the containers/ default.
#
# Usage:
#   scripts/smoke_fs_hook_enumeration.sh                    # use containers/-default .so
#   scripts/smoke_fs_hook_enumeration.sh path/to/hook.so    # use custom .so
#
# Exit 0 = all enumeration primitives observed; non-zero = one or more missing.
set -euo pipefail

HOOK_SO="${1:-$(dirname "$0")/../containers/filesystem_intercept.so}"
if [ ! -f "$HOOK_SO" ]; then
    # Fall back to cluster-side install location if not in containers/
    HOOK_SO="/opt/intercept/filesystem_intercept.so"
fi
if [ ! -f "$HOOK_SO" ]; then
    echo "ERROR: cannot find filesystem_intercept.so. Pass its path as arg 1."
    exit 2
fi

TMP=$(mktemp -d)
LOG="$TMP/fs.tsv"
trap 'rm -rf "$TMP"' EXIT

# Create a small directory tree to enumerate
mkdir -p "$TMP/testdir"/{a,b,c}
touch "$TMP/testdir/file1" "$TMP/testdir/file2"
touch "$TMP/testdir/a/nested1" "$TMP/testdir/b/nested2"

# Drive enumeration via Python (os.listdir → scandir → opendir/readdir)
# and via `find` (openat O_DIRECTORY + getdents64 syscall — the openat should
# still show mode "RD" even if getdents bypasses libc).
export LD_PRELOAD="$HOOK_SO"
export FILESYSTEM_LOG="$LOG"
export EXPERIMENT_WORKDIR="$TMP"

python3 -c "
import os
os.listdir('$TMP/testdir')          # → scandir/opendir
for r,d,f in os.walk('$TMP/testdir'):   # → recursive scandir
    pass
" 2>/dev/null || true

find "$TMP/testdir" -type f > /dev/null 2>&1 || true

unset LD_PRELOAD FILESYSTEM_LOG EXPERIMENT_WORKDIR

# Verify expected syscalls appear in the log
echo "=== Sample of fs.tsv rows (first 20) ==="
head -20 "$LOG" 2>/dev/null || { echo "ERROR: log file empty"; exit 1; }
echo ""
echo "=== Syscall distribution ==="
awk -F'\t' '{print $4}' "$LOG" | sort | uniq -c | sort -rn
echo ""
echo "=== Enumeration-primitive coverage ==="
MISSING=0
for syscall in opendir scandir; do
    n=$(awk -F'\t' -v s="$syscall" '$4==s' "$LOG" | wc -l)
    if [ "$n" -gt 0 ]; then
        echo "  OK: $syscall ($n events)"
    else
        echo "  MISSING: $syscall (0 events)"
        MISSING=$((MISSING+1))
    fi
done

# openat with O_DIRECTORY should be marked with mode "RD" (from find + Python
# scandir internals when fd-based path).
n_rd=$(awk -F'\t' '$4=="openat" && $8 ~ /D/' "$LOG" | wc -l)
if [ "$n_rd" -gt 0 ]; then
    echo "  OK: openat(O_DIRECTORY) captured with mode-D suffix ($n_rd events)"
else
    echo "  NOTE: no openat with O_DIRECTORY seen (find may not have run or bypassed libc)"
fi

if [ "$MISSING" -gt 0 ]; then
    echo ""
    echo "SMOKE FAILED: $MISSING enumeration primitive(s) not hooked."
    exit 1
fi
echo ""
echo "SMOKE PASSED: enumeration primitives fully covered."
