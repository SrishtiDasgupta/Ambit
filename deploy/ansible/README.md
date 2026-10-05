# AMBIT pilot preflight deployment

This directory contains the temporary pilot-only Ansible boundary. It stages one
root-owned, run-specific preflight package on every host in the inventory group
`ambit_pilot_nodes`, independently checks the staged SHA-256 values and exact Python
interpreter, and runs the node preflight synchronously.

It does **not** submit a Slurm job, start a collector, release a gate, run Apptainer,
or delete staging or evidence. If any node fails, `ansible-playbook` returns failure
and the operator must not submit the pilot job.

## Required external variables

Supply these through a private variables file outside the repository. The target
group is optional and defaults to `ambit_pilot_nodes`; White Lion's FlexCluster
inventory uses `compute`:

```yaml
ambit_pilot_target_group: compute
ambit_pilot_run_id: ambit-pilot-001

ambit_pilot_source_harness: /absolute/controller/path/ambit-pilot-harness-v01.pyz
ambit_pilot_harness_sha256: 64-lowercase-hex

ambit_pilot_source_deployment_plan: /absolute/controller/path/pilot-harness-deployment-plan.json
ambit_pilot_deployment_plan_sha256: 64-lowercase-hex

ambit_pilot_source_batch_plan: /absolute/controller/path/pilot-batch-plan.json
ambit_pilot_batch_plan_sha256: 64-lowercase-hex

ambit_pilot_source_collector: /absolute/controller/path/ambit-process-collector-v01
ambit_pilot_collector_sha256: 64-lowercase-hex

ambit_pilot_source_bpf_object: /absolute/controller/path/process_lifecycle_v01.bpf.o
ambit_pilot_bpf_object_sha256: 64-lowercase-hex

ambit_pilot_python_interpreter_path: /usr/bin/python3.10
ambit_pilot_python_interpreter_sha256: 64-lowercase-hex
```

The deployment plan must declare the exact target paths used by the playbook:

```text
/var/lib/ambit/pilot/staging/<run-id>/ambit-pilot-harness-v01.pyz
/var/lib/ambit/pilot/staging/<run-id>/pilot-batch-plan.json
/var/lib/ambit/pilot/staging/<run-id>/ambit-process-collector-v01
/var/lib/ambit/pilot/staging/<run-id>/process_lifecycle_v01.bpf.o
```

Its evidence root must be the previously absent node-local path:

```text
/var/lib/ambit/pilot/evidence/<run-id>
```

## Invocation

Use a private inventory whose `ambit_pilot_nodes` group contains exactly the eligible
compute nodes declared by the deployment plan:

```bash
ansible-playbook \
  -i /absolute/private/path/pilot-inventory.ini \
  -e @/absolute/private/path/pilot-preflight-vars.yml \
  deploy/ansible/pilot_harness_preflight_v01.yml
```

Do not rerun with the same run ID. The playbook refuses an existing staging directory,
and the preflight evidence store refuses an existing evidence root. A retry requires a
new run ID, nonce, batch plan, deployment plan, and evidence root.
