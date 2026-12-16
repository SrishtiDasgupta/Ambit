#!/bin/bash
set -eu
here=$(cd "$(dirname "$0")" && pwd)
suite="$here/../delegation_suite/final"
run=./deploy/ansible/run_white_lion_ansible.sh
AMBIT_ANSIBLE_LIMIT=white-lion-login "$run" "$here/preflight.yml" > "$here/preflight.log"
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node1:white-lion-node2:white-lion-node3:white-lion-node4 "$run" "$suite/rotate.yml" > "$here/rotation.log"
AMBIT_ANSIBLE_LIMIT=head:login:compute "$run" "$suite/storage.yml" > "$here/storage.log"
