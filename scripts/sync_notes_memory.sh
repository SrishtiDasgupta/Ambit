#!/bin/bash
# Sync Claude Code's project memory into notes/memory/ so it lands in git.
#
# Claude Code owns the writeable copy at ~/.claude/projects/<slug>/memory/.
# notes/memory/ is a read-only mirror we commit to survive tmp cleanup and
# for GitLab backup.
#
# Usage:
#   scripts/sync_notes_memory.sh
#   git add notes/memory && git commit -m "sync memory snapshot $(date +%F)"

set -euo pipefail

SRC="$HOME/.claude/projects/-Users-di54nuv-CodeBase-Container-Vulner/memory"
DST="$(cd "$(dirname "$0")/.." && pwd)/notes/memory"

if [ ! -d "$SRC" ]; then
    echo "ERROR: source dir does not exist: $SRC" >&2
    exit 1
fi

mkdir -p "$DST"

# --delete keeps notes/memory/ a true mirror: if a memory file is deleted in
# Claude, it is removed from the git snapshot too. If you want to preserve
# every historical memo forever, drop --delete.
rsync -a --delete --exclude '.*' "$SRC/" "$DST/"

echo "synced $(find "$DST" -type f -name '*.md' | wc -l | tr -d ' ') memory files → notes/memory/"
