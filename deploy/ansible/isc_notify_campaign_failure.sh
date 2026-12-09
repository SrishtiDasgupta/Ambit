#!/bin/bash
# Run a local campaign command and notify the operator if it exits unsuccessfully.
set -u
label=${1:?campaign name is required}
log=${2:?campaign log path is required}
shift 2
if "$@"; then
    exit 0
else
    status=$?
fi
message="$label stopped with exit $status. See $log"
printf '%s %s\n' "$(date -u '+%FT%TZ')" "$message" >&2
if [[ $(uname -s) == Darwin ]]; then
    /usr/bin/osascript -e 'on run argv' \
        -e 'display notification (item 1 of argv) with title "White Lion experiment"' \
        -e 'end run' "$message" || true
fi
exit "$status"
