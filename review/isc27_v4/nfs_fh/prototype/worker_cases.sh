#!/bin/bash
set -euo pipefail
export LC_ALL=C
fixture=/nfshome/user_srishti/.ambit-nfs-fh-20261208
image=/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif
as_workload() { /usr/sbin/runuser -u user_srishti -- "$@"; }
create() {
    as_workload /bin/sh -c 'set -C; printf "%s\n" "$2" > "$1"' sh "$1" "$2"
}
observe() {
    /usr/bin/python3 -B qualify.py "$@"
}
test -r "$image"
as_workload mkdir -m 0700 "$fixture"
create "$fixture/shared-data" shared
create "$fixture/distinct-data" distinct
create "$fixture/rename-target" original
create "$fixture/rename-temporary" replacement
create "$fixture/recreated-data" old
observe worker-host "$fixture/shared-data"
observe worker-container "$fixture/shared-data" /usr/bin/apptainer exec --contain --cleanenv --no-home \
    --bind "$fixture:/mnt/ambit-nfs:ro" "$image" /bin/cat /mnt/ambit-nfs/shared-data
observe distinct "$fixture/distinct-data"
observe rename-before "$fixture/rename-target"
observe rename-temporary "$fixture/rename-temporary"
as_workload mv -T -- "$fixture/rename-temporary" "$fixture/rename-target"
observe rename-after "$fixture/rename-target"
observe recreate-before "$fixture/recreated-data"
as_workload unlink "$fixture/recreated-data"
create "$fixture/recreated-data" new
observe recreate-after "$fixture/recreated-data"
observe outside "$fixture/shared-data" --outside
observe missing "$fixture/never-created"
