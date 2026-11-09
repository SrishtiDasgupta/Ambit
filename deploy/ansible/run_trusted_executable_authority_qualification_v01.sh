#!/usr/bin/env bash
set -euo pipefail

if [[ "$#" -ne 16 ]]; then
    echo "usage: $0 QUALIFICATION_ID OWNER QUALIFIER QUALIFIER_SHA256 HANDOFF HANDOFF_SHA256 SUCCESSFUL_EXEC SUCCESSFUL_EXEC_SHA256 SUCCESSFUL_EXEC_BPF SUCCESSFUL_EXEC_BPF_SHA256 CGROUP_PROBE CGROUP_PROBE_SHA256 NONLEADER_WORKLOAD NONLEADER_WORKLOAD_SHA256 TRUE_SHA256 --confirm-exact-inputs" >&2
    exit 2
fi

qualification_id="$1"
owner="$2"
qualifier="$3"
qualifier_sha256="$4"
handoff="$5"
handoff_sha256="$6"
successful_exec="$7"
successful_exec_sha256="$8"
successful_exec_bpf="$9"
successful_exec_bpf_sha256="${10}"
cgroup_probe="${11}"
cgroup_probe_sha256="${12}"
nonleader_workload="${13}"
nonleader_workload_sha256="${14}"
true_sha256="${15}"

if [[ "${16}" != "--confirm-exact-inputs" ]]; then
    echo "final argument must be --confirm-exact-inputs" >&2
    exit 2
fi
if [[ ! "$qualification_id" =~ ^trusted-executable-authority-qualification-[0-9]{8}-[0-9]{3}$ ]]; then
    echo "invalid qualification ID: $qualification_id" >&2
    exit 2
fi
for digest in "$qualifier_sha256" "$handoff_sha256" "$successful_exec_sha256" "$successful_exec_bpf_sha256" "$cgroup_probe_sha256" "$nonleader_workload_sha256" "$true_sha256"; do
    [[ "$digest" =~ ^[0-9a-f]{64}$ ]] || { echo "invalid SHA-256 input" >&2; exit 2; }
done

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
playbook="$script_dir/trusted_executable_authority_qualification_v01.yml"
playbook_sha256="$(shasum -a 256 "$playbook" | awk '{print $1}')"
launcher_sha256="$(shasum -a 256 "${BASH_SOURCE[0]}" | awk '{print $1}')"
inputs="$(printf '%s\n' \
    "[{\"name\":\"qualifier\",\"path\":\"$qualifier\",\"sha256\":\"$qualifier_sha256\",\"modes\":[\"0500\",\"0550\",\"0555\"]}," \
    "{\"name\":\"handoff\",\"path\":\"$handoff\",\"sha256\":\"$handoff_sha256\",\"modes\":[\"0500\",\"0550\",\"0555\"]}," \
    "{\"name\":\"successful_exec\",\"path\":\"$successful_exec\",\"sha256\":\"$successful_exec_sha256\",\"modes\":[\"0500\",\"0550\",\"0555\"]}," \
    "{\"name\":\"successful_exec_bpf\",\"path\":\"$successful_exec_bpf\",\"sha256\":\"$successful_exec_bpf_sha256\",\"modes\":[\"0400\",\"0440\",\"0444\"]}," \
    "{\"name\":\"cgroup_probe\",\"path\":\"$cgroup_probe\",\"sha256\":\"$cgroup_probe_sha256\",\"modes\":[\"0500\",\"0550\",\"0555\"]}," \
    "{\"name\":\"nonleader_workload\",\"path\":\"$nonleader_workload\",\"sha256\":\"$nonleader_workload_sha256\",\"modes\":[\"0500\",\"0550\",\"0555\"]}]" | tr -d '\n')"
structured_extra_vars="$(printf \
    '{"ambit_exec_authority_inputs":%s,"ambit_exec_authority_watch_mounts":["/","/nfshome"]}' \
    "$inputs")"

AMBIT_ANSIBLE_LIMIT="white-lion-node3"
export AMBIT_ANSIBLE_LIMIT
exec "$script_dir/run_white_lion_ansible.sh" \
    "$playbook" \
    -e "ambit_exec_authority_qualification_id=$qualification_id" \
    -e "ambit_exec_authority_evidence_owner=$owner" \
    -e "ambit_exec_authority_playbook_sha256=$playbook_sha256" \
    -e "ambit_exec_authority_launcher_sha256=$launcher_sha256" \
    -e "ambit_exec_authority_true_sha256=$true_sha256" \
    -e "$structured_extra_vars"
