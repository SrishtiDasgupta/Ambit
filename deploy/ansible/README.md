# AMBIT White Lion pilot orchestration

## Generic controller launch boundary

The locally implemented [controller capture interface](../../docs/ambit/33_controller_capture.md)
separates trusted site setup from ordinary workflow start. The neutral user CLI
selects one approved run ID through a root-authenticated socket; it neither needs
Ansible nor supplies collector configuration. A root-owned frozen launch profile,
registry and receiver remain site responsibilities. This increment has no new
deployment playbook or White Lion qualification; do not present its proposal
receipts as complete controller traces or state-aware measurements.

## All-step worker derivation and shared run merge

After all-step custody is qualified, the trusted host can invoke
`src.ambit.production_native_run_derivation_cli create DESTINATION` with
`--run-id`, `--registry-root`, `--source-run`, `--source-manifest-sha256`,
`--runtime`, `--runtime-sha256` and `--workers` (default 2). Independent `verify`
uses the same arguments except `--run-id`, deriving the identity from the retained
plan. As with ingestion, execute from outside the repository using only the pinned
archive on `PYTHONPATH`. All registered steps must be present. Neither a selected
step nor an old named-schema import is accepted as the complete input.

Each child retains generic canonical streams, rank evidence, execution/resource
observation streams and normalized resource operations. Generic task identity is
taken from the frozen imported plan. Missing executable captures or loss accounting
failures stop publication; a failed prefix is never labeled a complete run. The
runtime must be rebuilt for this code and v0.2 run evidence must use a fresh output.
Old artifacts and their pinned runtimes must be preserved.

`src.ambit.native_run_observation_federation_cli create OUTPUT` merges the entire
derived run with one shared run-level observation assembly. Required arguments are
`--run-id`, `--registry-root`, `--source-run`, `--source-manifest-sha256`,
`--derived-run`, `--derived-manifest-sha256`, `--shared-assembly`,
`--shared-manifest-sha256`, `--projector`, `--assembler`, `--runtime` and
`--runtime-sha256`; `--workers` defaults to 2. `verify` additionally requires
`--output-sha256`. The projector and assembler source files must match the
implementations loaded from the pinned archive. Retain the returned JSON report
with the merged stream; it records input/output digests and limited coverage.
Every replay rebuilds source semantics. The merged output preserves unknown
bindings and remains `stream-integrity-only`.

These interfaces submit no workload. Do not start another measured LAMMPS run to
exercise offline derivation. First qualify the retained sources; trusted
controller/state capture, policy/evaluator integration and reachability admission
remain necessary before a new matched experiment epoch. Scratch follows TMPDIR;
the trusted launcher must select a private directory on a filesystem with capacity
for concurrent replay and the SQLite spool, rather than filling the login root.

## Generic all-registered-step source custody

`src.ambit.production_native_run_evidence_cli` is a trusted offline host interface,
independent of Ansible. It submits no jobs and requires permission to read the
trusted registry and native transfer evidence. Ordinary measured users continue to
submit workflows through Slurm; this is an evidence-processing entry point.
Build a fresh complete runtime with `scripts/prepare_production_seven_channel_v01.sh`
after portable tests pass. Historical pinned runtimes cannot provide this new CLI.
Both commands require the archive path and expected digest and refuse dependencies
loaded from a checkout instead of that archive. Run from outside the repository
with `PYTHONPATH` set to the archive. The interpreter must be the admitted host
Python 3.10+ executable.

Interface template (all paths/digests must come from trusted build and run records):

```bash
cd /
PYTHONPATH="$AMBIT_RUNTIME" /usr/bin/python3.10 \
  -m src.ambit.production_native_run_evidence_cli create "$AMBIT_DESTINATION" \
  --run-id "$AMBIT_RUN_ID" --registry-root "$AMBIT_REGISTRY" \
  --source-root "$AMBIT_NATIVE_SOURCE" \
  --compatibility-manifest "$AMBIT_COMPATIBILITY" \
  --compatibility-sha256 "$AMBIT_COMPATIBILITY_SHA256" \
  --task-authority-contract "$AMBIT_AUTHORITY_CONTRACT" \
  --task-authority-contract-sha256 "$AMBIT_AUTHORITY_CONTRACT_SHA256" \
  --runtime "$AMBIT_RUNTIME" --runtime-sha256 "$AMBIT_RUNTIME_SHA256" --workers 2
```

Independent replay uses `verify` with the same arguments except `--run-id`; it
obtains the run identity from the sealed plan and checks it against the trusted
registry. Creation accepts no step selector. Every actual registered step must
pass. Select one worker when memory/storage capacity cannot accommodate two child
verifiers. Imports copy retained evidence, so check destination capacity first.
The `.partial` directory and any interrupted destination lacking `SHA256SUMS` are
inadmissible and must not be overwritten. A final package reports source custody,
not complete graph coverage, evaluation, or G9/G10 admission. Full-step authority
derivation and the shared controller/state sources remain subsequent integration.

## Replayed native observation federation

`lammps_native_observation_federation_v01.yml` consumes execution v0.3 and
resource-policy v0.1 packages through the generic source replay/federation engine.
This is offline derivation; it starts no controller or Slurm job. Portable tests and
a rebuilt immutable runtime must precede its first platform qualification.

The variables file must explicitly supply `ambit_federation_run_id`,
`ambit_federation_destination` (a fresh absolute `/nfshome/...` directory),
`ambit_federation_execution`, `ambit_federation_execution_manifest_sha256`,
`ambit_federation_resource_policy`,
`ambit_federation_resource_policy_manifest_sha256`, `ambit_federation_runtime`,
`ambit_federation_runtime_sha256`, `ambit_federation_python_sha256`,
`ambit_federation_normalizer`, and `ambit_federation_normalizer_sha256`.
The default interpreter is `/usr/bin/python3.10`. The playbook pins its sources,
checks `/var/tmp` capacity, runs creation and independent semantic replay through
bounded async polling, and publishes only matching results. A failed `.partial`
directory is preserved. It must not be reused as a successful output.
The subsequent concurrency increment exposes `ambit_federation_replay_workers`
(default 2) and `--replay-workers` in the underlying CLI. Independent sources run
in separate spawned processes, then the merge proceeds only if every source passes.
Select 1 on hosts whose memory or scratch budget cannot accommodate both verifiers.
This mode requires its own portable verification, rebuilt runtime, and White Lion
qualification before a speedup or platform-readiness claim.

From the Mac, invoke only through the fixed wrapper:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/lammps_native_observation_federation_v01.yml \
  -e @/absolute/path/to/pinned-federation-variables.yml
```

The result retains source and runtime bindings and reports
`coverage=stream-integrity-only`. It does not resolve missing identities or produce
an admitted task-authority measurement. Attribution, host-clock state evidence,
task-authority input integration, and reachability admission remain separate
requirements. Do not interpret this output's checksum manifest as a G9 receipt.

## Resumable LAMMPS measurement pipeline

The current pipeline selects attempt 1, step 0. It now inventories all bindings for
the run with `production_native_step_coverage_cli` before expensive derivation and
reports omitted steps and `workflow_graph_coverage=partial` in its checkpoint.
This diagnostic does not turn a selected-step run into whole-workflow evidence.
Qualification 027 has retained step 1 sources that must be separately replayed and
derived. Do not rerun this pipeline expecting it to enumerate and process every
step automatically; that orchestration and full graph admission remain open.
Execution-authority v0.3 requires paired executable capture and fresh derived
destinations. It must not be pointed at an existing v0.2 destination for reuse.

`run_lammps_measurement_pipeline_v01.sh` is the high-level deterministic LAMMPS
entry point. It optionally runs controller qualification and then derives the
actual job, allocation, and node-manifest selectors from the root-owned native run
binding. It checks login-host capacity, creates or independently replays the native
import, canonical stream, rank/process, same-run applicability, and same-job
non-stream authority-source packages, and retains one pipeline log. It also derives
and replays a topology-generic filesystem/network authority-observation package.
The stages independently replay applicability, scheduler operations, resource
observations, and the passing output-validated `U` record. It never supplies a
Slurm node placement override.

The runner requires a controller profile plus a private variables file binding the
qualified runtime zipapp, compatibility manifest, task-authority contract, Python
identity, scheduler normalizer, output owner/GID, and a minimum of at least 1 GiB
free on the login root.
Set `AMBIT_LAMMPS_PIPELINE_RESUME=1` only when the controller qualification already
exists; existing sealed stages are replayed rather than replaced. The current v0.1
checkpoint requires `native-resource-and-invocation-applicability-qualified` and
`native-resource-authority-observations-qualified`, and stops explicitly at
`process-container-scheduler-observation-assembly-pending`; it does not claim
R/G/A/E until those later sources are assembled and replayed. The runner requires
distinct `lammps-native-applicability-YYYYMMDD-NNN` and
`lammps-native-resource-authority-YYYYMMDD-NNN` package IDs.

These playbooks form the temporary administrator boundary for one deterministic
Slurm–Apptainer pilot. They deliberately separate five actions:

1. `pilot_harness_preflight_v01.yml` copies and verifies the frozen run inputs, then
   seals one node preflight on every selected compute node.
2. `pilot_harness_activate_v01.yml` starts one root coordinator on every selected
   node and returns only after all coordinators are waiting for the job.
3. `pilot_harness_wait_v01.yml` waits without writing evidence. It succeeds only
   when exactly one node reaches `completed` and every other node reaches
   `not-allocated`.
4. `pilot_harness_recovery_wait_v01.yml` is the separate read-only acceptance
   boundary for the frozen witness-digest rejection cell. It requires one allocated
   node to reject at sequence 7, every other node to be `not-allocated`, both sensor
   processes and the harness to be gone, retained failure-path evidence to remain
   private, and no success-only outcome or terminal-set file to exist.
5. `pilot_harness_harvest_v01.yml` verifies and copies each immutable node evidence
   tree to a new private directory on the Ansible controller.

No playbook submits the Slurm job. The ordinary user runs the exact frozen `sbatch`
command after activation succeeds. The root collector is a host process owned by the
coordinator on the allocated node; it is not a second Slurm job and consumes no
additional allocation.

The complete design and evidence semantics are in
[`docs/ambit/14_slurm_apptainer_identity_pilot.md`](../../docs/ambit/14_slurm_apptainer_identity_pilot.md).
The normative v0.2 protocol is in
[`docs/ambit/15_witness_qualified_apptainer_lifecycle.md`](../../docs/ambit/15_witness_qualified_apptainer_lifecycle.md).

Production launchers in this directory are separate from that frozen pilot. In
particular, `production_slurm_terminal_observer_v01.yml` runs only after the target
allocation has exited. It requires one host, an exact expected run/job identity, an
unused destination and `.partial` path, pinned Python/`scontrol`/`sacct` digests, and
an exact digest map for every observer control listed by the playbook. Creation runs
as the evidence owner; a separate root-launched process replays the completed
package before ownership is enforced. Use `consistent` as the expected disposition
for clean qualification. Deliberate incomplete/conflict cells must use their exact
expected disposition and separate fresh destinations.
After semantic replay succeeds, preserve that exact source with
`production_slurm_terminal_preservation_v01.yml`. The preservation launcher replays
the observer package first, archives it without changing source bytes, verifies the
archive against the source `SHA256SUMS`, and publishes only after the generic outer
envelope also passes independent verification.

The playbook filenames retain `v01` because the administrator deployment protocol
is still the temporary first-pilot protocol. Their validated variables select one
of two incompatible workload lifecycles:

```text
                    preflight on every eligible compute node
                                      |
                                      v
                         activate root coordinators
                                      |
                     user submits one frozen sbatch
                                      |
                 +--------------------+--------------------+
                 |                                         |
       v0.1 coordinate-job                      v0.2 coordinate-job-v02
       process collector only                   process + filesystem collectors
       9 successful transitions                 10 successful transitions
       no invocation evidence                   witness qualification required
                 |                                         |
                 +--------------------+--------------------+
                                      |
                        wait, verify, and harvest
```

## White Lion selection rule

White Lion's FlexCluster inventory is:

```text
/Users/di54nuv/CodeBase/flexcluster/ansible/inventory/inventory.py
```

The inventory group is `compute`. The pilot requires two logical CPUs so the
one-CPU host `white-lion-node-small` must be excluded independently in both places:

- omit it from every `--eligible-node` argument used to prepare the run; and
- add `--limit 'compute:!white-lion-node-small'` to every playbook command.

The batch script also contains `#SBATCH --mincpus=2`. These three independent checks
must agree. Do not run a playbook over all 17 compute nodes for this pilot.

## Private variable file

For v0.2, prepare the immutable run on `white-lion-login` as the ordinary user. All
paths must be absolute, the run parent must already be private (`0700`), and the run
ID must not already exist. Repeat `--eligible-node` once for each selected two-CPU
compute node; do not include `white-lion-node-small`.

```bash
cd /nfshome/user_srishti/Ambit/Ambit

/nfshome/user_srishti/Ambit/.venv/bin/python \
  -m src.ambit.pilot_preparation_v02_cli \
  --run-parent /nfshome/user_srishti/ambit-private-evidence \
  --run-id RUN_ID \
  --nonce 64_LOWERCASE_HEX \
  --cluster-name white-lion \
  --submitter-uid 39200065 \
  --eligible-node white-lion-node1 \
  --eligible-node white-lion-node2 \
  --gate-source /ABSOLUTE/PATH/ambit-pilot-gate-v01 \
  --gate-sha256 GATE_SHA256 \
  --sif-source /ABSOLUTE/PATH/pilot-csv-summary-witness-v02.sif \
  --sif-sha256 SIF_SHA256 \
  --witness-sha256 WITNESS_SHA256 \
  --invocation-ordinal 1 \
  --input-source /ABSOLUTE/PATH/input_v01.csv \
  --input-sha256 INPUT_SHA256 \
  --harness-source /ABSOLUTE/PATH/ambit-pilot-harness-v01.pyz \
  --harness-sha256 HARNESS_SHA256 \
  --collector-source /ABSOLUTE/PATH/ambit-process-collector-v01 \
  --collector-sha256 COLLECTOR_SHA256 \
  --bpf-object-source /ABSOLUTE/PATH/process_lifecycle_stress_formula_v01.bpf.o \
  --bpf-object-sha256 BPF_OBJECT_SHA256 \
  --python-interpreter-path /usr/bin/python3.10 \
  --python-interpreter-sha256 PYTHON_SHA256 \
  --scontrol-path /usr/bin/scontrol \
  --scontrol-sha256 SCONTROL_SHA256 \
  --sacct-path /usr/bin/sacct \
  --sacct-sha256 SACCT_SHA256 \
  --bpftool-path /usr/lib/linux-tools-5.15.0-194/bpftool \
  --bpftool-sha256 BPFTOOL_SHA256
```

The shortened two-node list above only illustrates the repeated option; the real
run must list every node selected by the Ansible limit. Continue only when the final
two lines are `lifecycle=v0.2` and `verification=pass`.

Create a private file outside the repository after preparing the run. Its values
must come from the fresh run and from hashes measured on White Lion; do not copy
digests from an older run.

```yaml
ambit_pilot_target_group: compute
ambit_pilot_run_id: ambit-identity-pilot-YYYYMMDD-001

ambit_pilot_source_harness: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/ansible-source/ambit-pilot-harness-v01.pyz
ambit_pilot_harness_sha256: 64-lowercase-hex
ambit_pilot_source_deployment_plan: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/ansible-source/pilot-harness-deployment-plan.json
ambit_pilot_deployment_plan_sha256: 64-lowercase-hex
ambit_pilot_source_batch_plan: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/ansible-source/pilot-batch-plan.json
ambit_pilot_batch_plan_sha256: 64-lowercase-hex
ambit_pilot_source_collector: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/ansible-source/ambit-process-collector-v01
ambit_pilot_collector_sha256: 64-lowercase-hex
ambit_pilot_source_bpf_object: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/ansible-source/process_lifecycle_v01.bpf.o
ambit_pilot_bpf_object_sha256: 64-lowercase-hex

ambit_pilot_python_interpreter_path: /usr/bin/python3.10
ambit_pilot_python_interpreter_sha256: 64-lowercase-hex

# Must be at least job_ready_timeout + workflow_timeout + 120.
# The recommended pilot value is deliberately larger than that lower bound.
ambit_pilot_activation_async_seconds: 1800
ambit_pilot_started_timeout_seconds: 60

ambit_pilot_completion_timeout_seconds: 1200
ambit_pilot_completion_poll_seconds: 5
```

Those defaults select the historical v0.1 lifecycle. For a witness-qualified v0.2
run, the same private file must additionally contain this exact, internally
consistent set:

```yaml
ambit_pilot_coordinate_command: coordinate-job-v02
ambit_pilot_transition_schema: ambit.pilot-harness-transition/v0.2
ambit_pilot_outcome_schema: ambit.pilot-harness-outcome/v0.2
ambit_pilot_completed_sequence_number: 10
ambit_pilot_invocation_ordinal: 1

# Exact filesystem bytes admitted by the qualified channel package.
ambit_pilot_source_filesystem_plan: /nfshome/user_srishti/ambit-private-evidence/RUN_ID/filesystem-channel/pilot-filesystem-channel-plan.json
ambit_pilot_filesystem_plan_sha256: 64-lowercase-hex
ambit_pilot_source_filesystem_collector: /nfshome/user_srishti/Ambit/Ambit/build/filesystem-sensor-wl-20261009-003/ambit-filesystem-collector-v01
ambit_pilot_filesystem_collector_sha256: 64-lowercase-hex
ambit_pilot_source_filesystem_bpf_object: /nfshome/user_srishti/Ambit/Ambit/build/filesystem-sensor-wl-20261009-003/filesystem_open_v01.bpf.o
ambit_pilot_filesystem_bpf_object_sha256: 64-lowercase-hex
```

Do not mix individual values from the two versions. Activation rejects a command and
transition-schema mismatch. Waiting rejects the wrong terminal sequence. Harvesting
also checks the outcome schema and hashes the exact
`apptainer-invocation-000001/manifest.json` named by the invocation ordinal.

Create the filesystem plan on `white-lion-login` after the base v0.2 preparation
has completed. The command creates a separately hashed companion plan; it does not
alter the sealed base deployment plan.

```bash
cd /nfshome/user_srishti/Ambit/Ambit

run_id=RUN_ID
run_root=/nfshome/user_srishti/ambit-private-evidence/$run_id
filesystem_root=$run_root/filesystem-channel
binding=/nfshome/user_srishti/ambit-private-evidence/filesystem-channel-binding-20261009-003
filesystem_build=/nfshome/user_srishti/Ambit/Ambit/build/filesystem-sensor-wl-20261009-003
deployment=$run_root/ansible-source/pilot-harness-deployment-plan.json
deployment_sha256=$(sha256sum "$deployment" | awk '{print $1}')

test ! -e "$filesystem_root" || {
  echo "STOP: $filesystem_root already exists"
  exit 1
}
mkdir -m 0700 "$filesystem_root"

PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3.10 \
  -m src.ambit.pilot_filesystem_channel_plan_cli \
  --deployment-plan "$deployment" \
  --deployment-plan-sha256 "$deployment_sha256" \
  --qualification-binding "$binding" \
  --harness-source "$run_root/ansible-source/ambit-pilot-harness-v01.pyz" \
  --collector-source "$filesystem_build/ambit-filesystem-collector-v01" \
  --bpf-object-source "$filesystem_build/filesystem_open_v01.bpf.o" \
  --output "$filesystem_root/pilot-filesystem-channel-plan.json"

sha256sum \
  "$filesystem_root/pilot-filesystem-channel-plan.json" \
  "$filesystem_build/ambit-filesystem-collector-v01" \
  "$filesystem_build/filesystem_open_v01.bpf.o"
```

Put those three digests into the v0.2 variable file. Preflight copies the files
without replacement to fixed root-owned paths and re-hashes them. Activation
re-hashes them again. Finally, `coordinate-job-v02` opens the plan without following
symlinks and requires its run ID, nonce, deployment digest, paths, and qualified
settings to match the trusted deployment before either collector can start.

For a v0.2 success, all of the following must hold:

- exactly one coordinator reaches sequence 10 `completed`;
- every other eligible node reaches `not-allocated`;
- the allocated-node journal contains `invocation-qualified` between
  `workload-released` and `workload-finished`;
- the invocation manifest is present, immutable, and matches the digest carried by
  the later transitions and final outcome;
- task validation and final Slurm accounting pass;
- terminal process evidence is clean and loss-free;
- terminal filesystem evidence is clean and loss-free;
- one immutable terminal-set record binds both terminal manifests; and
- harvest independently rechecks every bound digest before copying evidence.

The preflight copies from White Lion's shared `/nfshome` using `remote_src`; the Mac
Ansible controller does not need to read those source files. The staged destination
on each selected node is fixed at:

```text
/var/lib/ambit/pilot/staging/<run-id>/
```

The new node-local evidence root is fixed at:

```text
/var/lib/ambit/pilot/evidence/<run-id>/
```

## Required order

Run every White Lion playbook through `run_white_lion_ansible.sh` from the local
Mac. Do not invoke `ansible-playbook` directly: an activated executable alone does
not bind the FlexCluster `cluster.yml`, `ansible.cfg`, inventory interpreter, and
controller temporary directory. The wrapper establishes and validates that entire
environment on each invocation. `VARS` and `PLAYBOOK_ROOT` below are shell
variables for readability.

```bash
VARS=/absolute/private/path/RUN_ID-ansible-vars.yml
PLAYBOOK_ROOT=/Users/di54nuv/CodeBase/Container_Vulner/deploy/ansible
AMBIT_ANSIBLE=/Users/di54nuv/CodeBase/Container_Vulner/deploy/ansible/run_white_lion_ansible.sh
```

First syntax-check all five playbooks:

```bash
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_preflight_v01.yml" --syntax-check
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_activate_v01.yml" --syntax-check
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_wait_v01.yml" --syntax-check
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_recovery_wait_v01.yml" --syntax-check
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_harvest_v01.yml" --syntax-check
```

Then run preflight and activation over exactly the eligible nodes:

```bash
"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_preflight_v01.yml" \
  -e @"$VARS"

"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_activate_v01.yml" \
  -e @"$VARS"
```

Activation must finish with the message that all coordinators are ready. Only then,
on `white-lion-login`, submit the immutable script as the ordinary user:

```bash
run_root=/nfshome/user_srishti/ambit-private-evidence/RUN_ID
job_id=$(/usr/bin/sbatch --parsable "$run_root/input/pilot.sbatch")
printf '%s\n' "$job_id"
```

Keep that exact numeric job ID. Back on the Mac, wait for the verified cluster-wide
terminal state:

```bash
job_id=REPLACE_WITH_THE_NUMERIC_JOB_ID

"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_wait_v01.yml" \
  -e @"$VARS" \
  -e ambit_pilot_job_id="$job_id"
```

If the wait playbook fails, do not treat the run as successful and do not continue
with normal analysis. The harvester may still be invoked deliberately to preserve
terminal failure evidence. Never reactivate or overwrite that run ID.

After a successful wait, choose a previously absent private directory on the Mac and
harvest:

```bash
controller_destination=/Users/di54nuv/AmbitEvidence/RUN_ID/node-evidence

"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_harvest_v01.yml" \
  -e @"$VARS" \
  -e ambit_pilot_job_id="$job_id" \
  -e ambit_pilot_controller_destination="$controller_destination"
```

The harvester accepts terminal failures so they can be preserved for diagnosis, but
the normal pilot procedure reaches it only after the wait playbook has established
one `completed` node and all remaining nodes as `not-allocated`. On the completed
node it checks the job verification, collector context, step verification, workload
completion, collector terminal evidence, and final outcome digests against the last
journal record before copying anything. For v0.2 it additionally checks that the
qualified invocation manifest hash is carried unchanged by the terminal journal and
the final outcome.

## Dual-sensor witness-rejection recovery cell

This is a deliberate negative test, not a normal pilot run. Prepare a fresh v0.2 run
with the normal qualified gate, SIF, worker input, harness, process collector, and
filesystem channel. Change only the declared `--witness-sha256` to a valid 64-digit
lowercase digest that is known not to equal the qualified witness digest. Do not
modify the SIF or any staged file.

```text
normal job gate
      |
      v
both collectors active --> step verified --> real witness observed
                                               |
                          declared digest -----+---- mismatch
                                               |
                                               v
                                      invocation-rejected
                                               |
                    +--------------------------+--------------------+
                    v                                               v
          process collector stopped                    filesystem collector stopped
                    |                                               |
                    +--------------- retained partial evidence -----+
                                               |
                              no terminal-set / no run-outcome
```

This reaches the rejection only after the job and step identities are verified and
both collectors have become active. The in-container worker is never released. The
failure therefore tests cleanup and truthful partial-evidence handling without
running an arbitrary failing workload or changing production coordinator code.

Use fresh run and controller destinations. Run normal preflight and activation,
submit the immutable batch script, and then use the recovery wait instead of the
success wait:

```bash
job_id=REPLACE_WITH_THE_NUMERIC_JOB_ID

"$AMBIT_ANSIBLE" "$PLAYBOOK_ROOT/pilot_harness_recovery_wait_v01.yml" \
  -e @"$VARS" \
  -e ambit_pilot_job_id="$job_id"
```

The recovery wait succeeds only if exactly one node records `invocation-rejected`
at v0.2 sequence 7 and all others record `not-allocated`. On the rejected node it
rechecks the process and filesystem collector identities, waits for their exact PIDs
and the harness PID to disappear, requires the gracefully finalized process raw
stream and filesystem stopped-collector evidence to remain root-owned mode `0600`,
requires the obsolete process `.partial` name to be absent, and rejects any false
`collector-terminal-set.json` or `run-outcome.json`.

After that check passes, invoke the ordinary harvest playbook deliberately. Its
failure-capable path preserves every node archive for later independent analysis.
Never reactivate this run ID, never convert its incomplete run into clean evidence,
and never include it among clean RC1 repetitions.

## Verified v0.2 execution

The first full v0.2 execution completed on White Lion on 2026-10-08:

```text
run_id:                 ambit-identity-pilot-20261008-010
Slurm job:              14139
completed node:         white-lion-node1
completed sequence:     10
other eligible nodes:   15 not-allocated
invocation disposition: qualified
invocation files:       89
process events:         135, terminally sealed
invocation evidence:    29660f87eed3796b97bd3679800f8beb58e3f93001715ff6601195eaa4c7f3a7
shared bundle manifest: 9e16ab2032dc4b97276dce0699bbc599da8818de5970bd2e6221480944e5981e
```

This is an acceptance record, not a reusable run template. Every later execution
still requires a fresh run ID, nonce, plans, private variable file, evidence roots,
and harvest destination.

## Production Apptainer evidence migration

`apptainer_channel_capture_v01.yml` migrates one already-qualified invocation into
the pilot-independent common-channel package. It does not launch a new pilot. The
input invocation directory must be the complete manifest-last directory for one
qualified invocation, and the task/process projection must be the canonical strong
identity projection derived from the same retained run. The playbook pins the Python
interpreter, refuses existing final or partial destinations, materializes the package,
independently replays it, and only then transfers ownership.

Required extra variables are:

```yaml
ambit_apptainer_invocation_directory: /absolute/path/to/qualified/invocation
ambit_apptainer_process_projection: /absolute/path/to/task-process-projection.json
ambit_apptainer_capture_destination: /absolute/new/apptainer-channel-capture
ambit_apptainer_capture_python_sha256: 64_lowercase_hex
ambit_apptainer_capture_owner: user_srishti
ambit_apptainer_capture_gid: 39200065
```

Run it on exactly one compute node through the White Lion wrapper:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node1 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/apptainer_channel_capture_v01.yml \
  -e ambit_apptainer_capture_hosts=white-lion-node1 \
  -e @/private/path/apptainer-channel-capture-vars.yml
```

Never point the destination at the historical run tree. The migration package is a
new derived artifact and retains byte-identical copies of all admitted sources.

After that replay passes, `apptainer_channel_qualification_binding_v01.yml` binds
the migrated capture to the exact materializer, observation schema/codec, historical
projection validator/codec, and common outcome codec. It independently loads the
resulting six-file package into a common `apptainer` channel plan before transferring
ownership. Use another unused destination; the capture and historical sources remain
unchanged.

Required binding variables are:

```yaml
ambit_apptainer_binding_hosts: white-lion-node1
ambit_apptainer_capture_root: /absolute/path/to/apptainer-channel-capture
ambit_apptainer_binding_destination: /absolute/new/apptainer-channel-binding
ambit_apptainer_binding_python_sha256: 64_lowercase_hex
ambit_apptainer_binding_owner: user_srishti
ambit_apptainer_binding_gid: 39200065
```

Run the binding on the same host that can read the migrated capture:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node1 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/apptainer_channel_qualification_binding_v01.yml \
  -e @/private/path/apptainer-channel-binding-vars.yml
```

## Production Slurm channel admission

`slurm_channel_qualification_binding_v01.yml` admits one immutable, already
reconciled Slurm source pair into the common channel. It does not submit a job and
does not modify the reconciliation. The source directory must contain exactly
`reconciliation.json` and `reconciliation-report.json`; the result must be
consistent, cover the ordered live-job, live-step, final-accounting, and final-job
attempts, and map to four observed records with zero loss.

Create a fresh source on `white-lion-login` as the ordinary Slurm user, not through
the compute-node Ansible inventory and never as root. The production launcher
submits one controlled batch job containing one explicit `srun` step, holds that
step at a private file barrier, captures the live job and step, releases the step,
captures final accounting and final controller state, and independently reconciles
the four immutable raw/normalized pairs. A failed attempt remains under the
`.partial` name and the launcher cancels only the job it submitted if the barrier or
live capture fails.

```bash
cd /nfshome/user_srishti/Ambit/Ambit
/usr/bin/python3.10 -m src.ambit.slurm_channel_qualification_linux_cli \
  slurm-channel-production-qualification-20261014-001 \
  /nfshome/user_srishti/ambit-private-evidence/slurm-channel-production-qualification-20261014-001 \
  --cluster-name white-lion \
  --partition batch \
  --target-node white-lion-node3
```

Success prints the job ID, explicit step component, clean controlled-workload exit,
and package-manifest digest. The binding input is then:

```text
/nfshome/user_srishti/ambit-private-evidence/slurm-channel-production-qualification-20261014-001/reconciliations/reconciliation
```

The package verifier treats the controlled workload result and reconciliation
quality as separate fields and re-hashes every source artifact after atomic
publication. Do not reuse a destination from a failed or successful attempt.

After the launcher passes, preserve the entire four-source package with
`slurm_channel_preservation_v01.yml`. The playbook first invokes the standalone
qualification replay command, archives the source without modifying it, binds the
canonical source-manifest digest into generic preservation provenance, and re-hashes
every archived byte before publication. Required variables are:

```yaml
ambit_slurm_preservation_hosts: white-lion-node3
ambit_slurm_preservation_run_id: slurm-channel-production-qualification-20261014-001
ambit_slurm_preservation_source_root: /nfshome/user_srishti/ambit-private-evidence/slurm-channel-production-qualification-20261014-001
ambit_slurm_preservation_root: /nfshome/user_srishti/ambit-private-evidence/slurm-channel-production-qualification-preservation-20261014-001
ambit_slurm_preservation_python_sha256: 64_lowercase_hex
ambit_slurm_preservation_verifier_sha256: 64_lowercase_hex
ambit_slurm_qualification_verifier_sha256: 64_lowercase_hex
ambit_slurm_qualification_verify_cli_sha256: 64_lowercase_hex
ambit_slurm_preservation_owner: user_srishti
ambit_slurm_preservation_gid: 39200065
```

Run it through the compute-node trusted launcher after independently hashing the
four named implementation files:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_channel_preservation_v01.yml \
  -e @/private/path/slurm-channel-preservation-vars.yml
```

Fresh sources are reconciled with the production CLI after all four raw/normalized
pairs have been sealed:

```bash
/usr/bin/python3.10 -m src.ambit.slurm_reconciliation_cli \
  --output-root /absolute/new/reconciliation-parent \
  --reconciliation-id slurm-production-reconciliation-001 \
  --run-id production-run-001 \
  --explicit-step-component 0 \
  --live-job /absolute/live-job-raw /absolute/live-job-normalized \
  --live-step /absolute/live-step-raw /absolute/live-step-normalized \
  --final-accounting /absolute/final-accounting-raw /absolute/final-accounting-normalized \
  --final-job /absolute/final-job-raw /absolute/final-job-normalized
```

The command verifies all source sidecars, payload hashes, normalization reports,
identities, and fixed source ordering before publishing the two-file reconciliation.
Exit status 0 means `consistent`; status 2 means a scientifically valid but
incomplete/conflicting reconciliation was sealed and must not be admitted; status 65
means infrastructure or evidence validation failed.

Required variables are:

```yaml
ambit_slurm_binding_hosts: white-lion-node1
ambit_slurm_reconciliation_root: /absolute/path/to/reconciliation-directory
ambit_slurm_binding_destination: /absolute/new/slurm-channel-binding
ambit_slurm_binding_python_sha256: 64_lowercase_hex
ambit_slurm_binding_owner: user_srishti
ambit_slurm_binding_gid: 39200065
```

Run it on exactly one host that can read the preserved reconciliation:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node1 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/slurm_channel_qualification_binding_v01.yml \
  -e @/private/path/slurm-channel-binding-vars.yml
```

The playbook hashes the exact adapter, reconciliation schemas and codec, and common
outcome schema and codec. It independently loads the six-file result before
transferring ownership.

## Exact-ten production negative acceptance

`production_negative_acceptance_assembly_v01.yml` consumes the ten already
qualified cell packages in frozen N01--N10 order. It hashes every source manifest,
constructs a canonical plan bound to the declared compatibility-manifest digest,
semantically replays each package through its owning verifier, and publishes only a
ten-pass aggregate. It then replays the aggregate as root and evidence owner. The
playbook never accepts a caller-authored results document.

Required variables include the Python and production-zipapp identities, campaign ID
and UTC creation time, compatibility manifest and digest, fresh destination, owner
and group, the declared hashes for the evaluator/assembler/package sources and all
family verifiers, plus this exact ordered source list:

```yaml
ambit_negative_acceptance_source_packages:
  - {cell: n01-delayed-terminal-accounting, path: /nfshome/.../n01-delayed-terminal-accounting, manifest_sha256: 64_lowercase_hex}
  - {cell: n02-exhausted-terminal-accounting, path: /nfshome/.../n02-exhausted-terminal-accounting, manifest_sha256: 64_lowercase_hex}
  - {cell: n03-verified-empty-final-job, path: /nfshome/.../n03-verified-empty-final-job, manifest_sha256: 64_lowercase_hex}
  - {cell: n04-terminal-source-substitution, path: /nfshome/.../n04-terminal-source-substitution, manifest_sha256: 64_lowercase_hex}
  - {cell: n05-pre-release-cancellation, path: /nfshome/.../n05, manifest_sha256: 64_lowercase_hex}
  - {cell: n06-workload-timeout, path: /nfshome/.../n06, manifest_sha256: 64_lowercase_hex}
  - {cell: n07-collector-terminal-failure, path: /nfshome/.../n07, manifest_sha256: 64_lowercase_hex}
  - {cell: n08-interrupted-publication, path: /nfshome/.../n08, manifest_sha256: 64_lowercase_hex}
  - {cell: n09-missing-evidence, path: /nfshome/.../n09-missing-evidence, manifest_sha256: 64_lowercase_hex}
  - {cell: n10-manifest-consistent-substitution, path: /nfshome/.../n10-manifest-consistent-substitution, manifest_sha256: 64_lowercase_hex}
```

Run it only through the repository wrapper:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_negative_acceptance_assembly_v01.yml \
  -e @/private/path/negative-acceptance-vars.yml
```

After the aggregate passes, preserve it with
`production_negative_acceptance_preservation_v01.yml`. Supply the same pinned
runtime, family-verifier hashes, and ordered `source_packages` declarations used by
assembly, plus the aggregate `SHA256SUMS` digest and a fresh preservation root. The
launcher first semantically replays all ten original packages and the aggregate,
then archives the aggregate without rewriting it, verifies every archived byte, and
replays the published preservation as the evidence owner.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_negative_acceptance_preservation_v01.yml \
  -e @/private/path/negative-acceptance-vars.yml \
  -e ambit_negative_acceptance_source_manifest_sha256=64_lowercase_hex \
  -e ambit_negative_acceptance_preservation_root=/nfshome/.../preservation
```

## Experiment-readiness package

`experiment_readiness_package_v01.yml` materializes one G1–G10 decision from an
already canonical readiness input and an exact set of immutable evidence files. It
does not decide that missing work passed. The caller must explicitly state whether
the expected result is `blocked` or `experiment-ready`; the playbook independently
replays the package and rejects any disagreement before ownership transfer. The
declared readiness-input digest is passed into the CLI and compared with the bytes
obtained by its stable read, rather than being only a pre-launch stat check.

Required variables are:

```yaml
ambit_readiness_hosts: white-lion-node3
ambit_readiness_input: /absolute/path/experiment-readiness-input.json
ambit_readiness_input_sha256: 64_lowercase_hex
ambit_readiness_destination: /absolute/new/experiment-readiness-package
ambit_readiness_python_sha256: 64_lowercase_hex
ambit_readiness_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_readiness_runtime_zipapp_sha256: 64_lowercase_hex
ambit_readiness_evaluator_sha256: 64_lowercase_hex
ambit_readiness_packager_sha256: 64_lowercase_hex
ambit_readiness_cli_sha256: 64_lowercase_hex
ambit_readiness_expected_disposition: blocked
ambit_readiness_owner: user_srishti
ambit_readiness_gid: 39200065
ambit_readiness_artifacts:
  - artifact_id: compatibility-package
    path: /absolute/path/compatibility-manifest.json
    sha256: 64_lowercase_hex
```

The artifact list must contain exactly the logical identifiers declared by the
readiness input. The launcher imports the evaluator and packager only from the
digest-pinned production zipapp while separately requiring the declared evaluator
source to be byte-identical to the module selected by that zipapp. Run it on one
host that can read every source:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/experiment_readiness_package_v01.yml \
  -e @/private/path/experiment-readiness-vars.yml
```

A verified `blocked` package is the correct result while production gates remain
open. Never change `ambit_readiness_expected_disposition` merely to make the
playbook pass.

## Compute-node BTF header preparation

`prepare_white_lion_vmlinux_header_v01.yml` generates the login-host build header
from the live BTF of exactly `white-lion-node3`. The playbook uses the pinned
compute-node `bpftool`, writes first to a root-private temporary file, requires the
operator-supplied SHA-256, and only then publishes the regular, read-only file at
`/nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h`. It refuses an existing final
path and never replaces it.

Run the short launcher from the Mac after independently recovering the expected
header digest from an admitted build provenance record:

```bash
deploy/ansible/run_prepare_white_lion_vmlinux_header_v01.sh \
  EXPECTED_64_LOWERCASE_SHA256
```

The launcher fixes the Ansible limit to `white-lion-node3`; the login node does not
need `bpftool`. After `verification=pass`, export the shared path on the login host:

```bash
export AMBIT_VMLINUX_H=/nfshome/user_srishti/Ambit/Ambit/build/vmlinux.h
```

The digest gate deliberately prevents silently accepting a changed compute kernel,
BTF image, or `bpftool` rendering as the previously admitted build input.

## Network capability probe

`network_capability_probe_v01.yml` runs on exactly one compute node and must be
limited explicitly. It does not collect workload network events. It tests each
frozen BPF hook independently and seals the raw stage statuses, stderr, independent
validation, build provenance, run provenance, and checksum manifest.

Required extra variables are:

```yaml
ambit_network_probe_run_id: network-capability-probe-YYYYMMDD-NNN
ambit_network_probe_repository_root: /absolute/path/to/Ambit
ambit_network_probe_executable: /absolute/path/to/network-capability-probe-v01
ambit_network_probe_executable_sha256: 64_lowercase_hex
ambit_network_probe_bpf_object: /absolute/path/to/network_capability_probe_v01.bpf.o
ambit_network_probe_bpf_object_sha256: 64_lowercase_hex
ambit_network_probe_build_provenance: /absolute/path/to/build-provenance.txt
ambit_network_probe_build_provenance_sha256: 64_lowercase_hex
ambit_network_probe_evidence_root: /absolute/new/private/evidence/directory
ambit_network_probe_evidence_owner: user_srishti
```

Run it through the validated White Lion wrapper and name one node:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/network_capability_probe_v01.yml \
-e @/absolute/path/to/network-capability-probe-vars.yml
```

The output is capability evidence only. `supported` means the exact candidate loaded
and attached (with the frozen minimal sockaddr read where applicable); it does not
qualify endpoint values, syscall correlation, loss behavior, namespaces, or DNS.

## DNS packet-hook capability probe

`network_dns_capability_probe_v01.yml` is a separate one-node pre-calibration
boundary. It creates a dedicated empty cgroup-v2 directory, tests ingress and egress
packet programs one at a time, and removes only that transient empty cgroup. It does
not attach to the root cgroup and does not generate or interpret DNS traffic.

Build on the target Linux system with its admitted BTF-derived header:

```bash
AMBIT_VMLINUX_H=/absolute/path/to/vmlinux.h \
./scripts/prepare_network_dns_capability_probe_v01.sh wl-YYYYMMDD-NNN
```

Create a private variable file with the fresh build digests:

```yaml
ambit_dns_probe_run_id: network-dns-capability-probe-YYYYMMDD-NNN
ambit_dns_probe_repository_root: /absolute/path/to/Ambit
ambit_dns_probe_executable: /absolute/path/to/network-dns-capability-probe-v01
ambit_dns_probe_executable_sha256: 64_lowercase_hex
ambit_dns_probe_bpf_object: /absolute/path/to/network_dns_capability_probe_v01.bpf.o
ambit_dns_probe_bpf_object_sha256: 64_lowercase_hex
ambit_dns_probe_build_provenance: /absolute/path/to/build-provenance.txt
ambit_dns_probe_build_provenance_sha256: 64_lowercase_hex
ambit_dns_probe_evidence_root: /absolute/new/private/evidence/directory
ambit_dns_probe_evidence_owner: user_srishti
```

Then select exactly one compute node:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
deploy/ansible/network_dns_capability_probe_v01.yml \
-e @/absolute/path/to/network-dns-capability-probe-vars.yml
```

Even `supported=2/2` remains capability evidence. The sealed result must retain
`dns_semantic_source=not-yet-calibrated`; controlled query/response calibration is
the next boundary.

White Lion run `network-dns-capability-probe-20261013-001` passed both candidates
on `white-lion-node3`. Its source `SHA256SUMS` digest is
`16f34bb5e122e3b1b160ea9134f27daa29310e24f1912eb979ff49c3f37592c5`;
the preservation package verified remotely and locally with manifest digest
`dfd2f2f7f15728d52097ecdce21fe3396d3e64c589db55851f994c4cfcad0479`.
This qualifies only the two frozen hook/helper formulas on that White Lion boundary.

## Controlled DNS semantic calibration

`network_dns_calibration_v01.yml` executes the three narrow IPv4/UDP profiles on
one named compute node: A-answer success, successful no-answer, and NXDOMAIN. It
uses a dedicated exact cgroup, deterministic private loopback server, independently
written workload truth, loss-accounted ingress/egress packet capture, and atomic
no-replace publication. After publication, verify without changing the evidence:

```bash
/usr/bin/python3.10 -m src.ambit.network_dns_calibration_campaign_cli \
  /absolute/path/to/network-dns-calibration-RUN \
  --run-id network-dns-calibration-RUN \
  --node white-lion-node3
```

The verifier requires the exact three-cell tree and recursive `SHA256SUMS`, rebuilds
each JSONL stream from sealed raw and terminal inputs, reruns the cell validator,
and fails unless every recomputed result is an exact pass. A successful campaign
still qualifies only these controlled DNS profiles; it does not establish arbitrary
resolver, TCP DNS, encrypted DNS, truncation, namespace, or channel-wide coverage.

White Lion run `network-dns-calibration-20261013-004` passed all three profiles with
one event each. Independent raw-to-result verification passed under recursive
manifest digest
`2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`;
the archive verified remotely and after local transfer under preservation-manifest
digest `e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`.

## Network successful-connect calibration

`network_connect_calibration_v01.yml` is the first behavioral network cell. It runs
one static IPv4/TCP client against a private loopback server inside one transient
cgroup. The eBPF formula joins connect entry and exit for exactly that TGID. An
independent validator compares the binary observation with the workload-published
PID, address, and ephemeral port.

Required extra variables are:

```yaml
ambit_net_connect_run_id: network-connect-calibration-YYYYMMDD-NNN
ambit_net_connect_repository_root: /absolute/path/to/Ambit
ambit_net_connect_runner: /absolute/path/to/network-connect-calibration-v01
ambit_net_connect_runner_sha256: 64_lowercase_hex
ambit_net_connect_bpf_object: /absolute/path/to/network_connect_calibration_v01.bpf.o
ambit_net_connect_bpf_object_sha256: 64_lowercase_hex
ambit_net_connect_workload: /absolute/path/to/network-connect-workload-v01
ambit_net_connect_workload_sha256: 64_lowercase_hex
ambit_net_connect_build_provenance: /absolute/path/to/build-provenance.txt
ambit_net_connect_build_provenance_sha256: 64_lowercase_hex
ambit_net_connect_evidence_root: /absolute/new/private/evidence/directory
ambit_net_connect_evidence_owner: user_srishti
```

Run it on one named node through the validated wrapper. A pass establishes only the
successful IPv4/TCP connect entry/exit formula. It does not qualify other operations,
IPv6, Unix sockets, failure outcomes, descendant scope, concurrency, pressure,
Apptainer namespaces, or DNS.

The first sealed White Lion run, `network-connect-calibration-20261012-001`, passed
on `white-lion-node3`. The independent validator matched the eBPF record to workload
truth for TGID/PID `225950`, cgroup ID `75488`, address `127.0.0.1`, and ephemeral
port `56179`. The record SHA-256 is
`613c55dcba67f6b4c48fe8d19acb6e4117d4e8362c74ae1c41b7971223a33782`;
the workload-result SHA-256 is
`419ff647c47700de8f8a559d6db2f973f68b5b2b704b004268e7abe9703c7818`.
The preservation manifest SHA-256
`43a15299a9414ac501cad9836928bbe6f270e630ebc706e395a29a5f65682785`
verified on White Lion and after local transfer.

## Network connect v0.2 qualification subset

`network_connect_qualification_v02.yml` runs the currently implemented eight-cell
connect subset on exactly one compute node. The permission-denied cell uses a
separate qualification-only cgroup policy; the observer itself never enforces.
Required variables are:

```yaml
ambit_netqual_v02_run_id: network-connect-qualification-v02-YYYYMMDD-NNN
ambit_netqual_v02_repository_root: /absolute/path/to/Ambit
ambit_netqual_v02_evidence_root: /absolute/new/private/evidence/directory
ambit_netqual_v02_evidence_owner: user_srishti
ambit_netqual_v02_collector: /absolute/path/to/ambit-network-connect-qualification-collector-v02
ambit_netqual_v02_collector_sha256: 64_lowercase_hex
ambit_netqual_v02_bpf_object: /absolute/path/to/network_connect_qualification_v02.bpf.o
ambit_netqual_v02_bpf_object_sha256: 64_lowercase_hex
ambit_netqual_v02_workload: /absolute/path/to/network-qualification-connect-workload-v02
ambit_netqual_v02_workload_sha256: 64_lowercase_hex
ambit_netqual_v02_cgroup_probe: /absolute/path/to/ambit-network-cgroup-id-v01
ambit_netqual_v02_cgroup_probe_sha256: 64_lowercase_hex
ambit_netqual_v02_denial_policy_loader: /absolute/path/to/ambit-network-connect-denial-policy-v01
ambit_netqual_v02_denial_policy_loader_sha256: 64_lowercase_hex
ambit_netqual_v02_denial_policy_bpf_object: /absolute/path/to/network_connect_denial_policy_v01.bpf.o
ambit_netqual_v02_denial_policy_bpf_object_sha256: 64_lowercase_hex
```

Build all inputs using `prepare_network_connect_qualification_v02.sh`, then run the
playbook through `run_white_lion_ansible.sh` with a one-node limit. The launcher
hashes every input, gates each workload, recursively seals its evidence, and refuses
reuse of final or partial paths. White Lion run
`network-connect-qualification-v02-20261012-005` qualified all eight cells on
`white-lion-node3`; its preservation manifest digest is
`2a24bc80b2a42c8a7bd782b19aadb362355a5082161472585338bca6ec4f0669`.
This remains a connect-subset result, not complete network-channel qualification.

## Network bind v0.3 qualification subset

`network_bind_qualification_v03.yml` runs the first generic socket-operation v0.3
producer against IPv4/TCP, IPv6/TCP, and pathname Unix-stream bind cells on exactly
one compute node. It requires absolute paths and SHA-256 identities for the v0.3
collector, eBPF object, static workload, and cgroup probe. Every cell is release
gated, independently compared with workload truth, sealed under its own manifest,
then covered by the recursively sealed campaign manifest before atomic publication.
Build the inputs with `prepare_network_socket_bind_v03.sh`. White Lion run
`network-bind-qualification-v03-20261013-002` passed all three cells and sealed the
recursive campaign under `SHA256SUMS.root` digest
`bb2a3c7e15ae88c338374dac3a69377d996d94f7dd38700d572b244927a65f88`.
This qualifies only the three deterministic bind cells, not the complete channel.

## Network listen/accept v0.3 qualification subset

`network_listen_accept_qualification_v03.yml` runs the next three generic
socket-lifecycle cells on exactly one compute node: IPv4/TCP, IPv6/TCP, and pathname
Unix-stream bind/listen/accept. Build its frozen collector, eBPF object, static
workload, cgroup probe, and provenance with
`prepare_network_listen_accept_v03.sh`. The collector attaches all bind, listen,
and accept programs as one unit. Each cell is release gated, independently
compared with three-operation workload truth, recursively sealed, and atomically
published. White Lion run
`network-listen-accept-qualification-v03-20261013-003` passed all three cells with
exactly three matched operations per cell and recursively sealed the campaign under
`SHA256SUMS.root` digest
`8797a658ade483a0e0920fb155c89e577bbeacc70f895b275b7feffde2d8c047`.
This qualifies only these three deterministic lifecycle cells, not the complete
network channel.

## Network transfer v0.3 qualification subset

`network_transfer_qualification_v03.yml` runs five deterministic datagram cells on
exactly one compute node: IPv4/UDP, IPv6/UDP, and pathname, abstract, and unnamed
Unix datagrams. Build the frozen collector, eBPF object, static workload, cgroup
probe, and provenance with `prepare_network_transfer_v03.sh`. Every cell is release
gated and independently requires one bind, one send, and one receive with exact
endpoint, socket, namespace, outcome, and transferred-byte agreement. Per-cell
manifests and the recursive campaign manifest precede ownership transfer and atomic
publication. White Lion run `network-transfer-qualification-v03-20261013-001`
passed all five cells with exactly three matched operations per cell and recursively
sealed the campaign under `SHA256SUMS.root` digest
`08e0770ea19d4a09950c979868145e232c89c24dd40c60d961b760282c155498`.
This qualifies only these five deterministic transfer cells, not the complete
network channel.

## Network shutdown v0.3 qualification subset

`network_shutdown_qualification_v03.yml` runs one deterministic IPv4/TCP cell on
exactly one compute node. Build the frozen collector, eBPF object, static workload,
cgroup probe, and provenance with `prepare_network_shutdown_v03.sh`. The eBPF
object deliberately exposes only connect and shutdown hooks: server setup cannot
inflate the measured operation set. A successful connect stores its exact remote
endpoint under the process/socket-descriptor identity; shutdown must recover that
endpoint while the security hook independently recovers the same socket cookie,
network namespace, and TCP transport. The independent validator requires exactly
one successful connect and one successful shutdown with matching identity and no
transfer-byte claim. Per-cell and recursive manifests precede ownership transfer
and atomic publication.

White Lion run `network-shutdown-qualification-v03-20261013-001` passed the cell
with exactly two matched operations, clean terminal accounting, and recursive
campaign-manifest digest
`ce9f3db42da0872d8b7493a512087e52bb3b2df79ec988dba98dbaa0a0e8132c`.
The remotely and locally verified preservation manifest digest is
`bac4f1b3723ca94250d54a95c0d5b5f645f8d425e9af7e8918f8fd0f7398e3eb`.
This qualifies only the deterministic IPv4/TCP shutdown cell, not the complete
network channel.

## Network connect stress v0.3 qualification subset

`network_connect_stress_qualification_v03.yml` runs three exact-cgroup IPv4/TCP
profiles on one compute node: 64 simultaneously open sockets, 128 rapid socket
lifetimes, and 64 connections that deliberately reuse file-descriptor numbers.
Build the connect-only eBPF object, strict collector, static workload, cgroup probe,
and provenance with `prepare_network_connect_stress_v03.sh`. Server setup hooks are
absent from the object. Independent validation requires the frozen attempt count,
unique socket cookies for every lifetime, unique descriptors while concurrent, and
actual descriptor reuse in the reuse cell. Inputs are digest-gated and evidence is
sealed manifest-last before atomic publication.

White Lion run `network-connect-stress-qualification-v03-20261013-001` passed all
three cells on `white-lion-node3`. The concurrent cell produced 64 events with 64
unique socket cookies and 64 unique descriptors. Rapid churn produced 128 events
with 128 unique cookies; descriptor reuse produced 64 events with 64 unique cookies
and one deliberately reused descriptor number. Every terminal record was clean and
all loss/error counters were zero. The recursive campaign-manifest digest is
`0243ad3b01199f4c8593ecbc680540caa8f6d46ecb27e0beae56cbde32d33eef`;
the remotely and locally verified preservation-manifest digest is
`1c48ef3fc492fb5e7c9dc5c420836c3e057b9ed6673ace2735988282347699a9`.
This qualifies only these three exact-cgroup IPv4/TCP stress cells, not the complete
network channel.

## Network cgroup-scope v0.3 qualification subset

`network_scope_qualification_v03.yml` runs two connect-only topology cells on one
compute node. `descendant-scope` places the workload in a strict child of the target
cgroup and admits the target plus that verified child into the BPF scope set.
`outside-scope` places the workload in a sibling cgroup while the collector remains
exactly scoped to the target; the required result is clean zero-event evidence plus
one independently declared workload operation. The executor records target and
workload cgroup IDs and paths in topology evidence, and the independent validator
rejects a non-child, an in-scope outside workload, a missing descendant event, or
any outside-scope event.

Build the connect-only object, strict collector, static workload, cgroup probe, and
provenance with `prepare_network_scope_v03.sh`. The playbook digest-gates every
input and seals each cell and the recursive campaign before ownership transfer and
atomic publication.

White Lion run `network-scope-qualification-v03-20261013-001` passed both cells on
`white-lion-node3`. The descendant workload cgroup `87873` was a strict child of
target `87824` and produced exactly one captured event. The outside workload cgroup
`87938` was a sibling of target `87889`; its declared operation completed while the
sensor stream remained clean and empty. All loss/error counters were zero. The
recursive campaign-manifest digest is
`5d6ed458dab89ffc7e8695b0b32497ccd9594036644042e7cf038b86a325b0ae`;
the remotely and locally verified preservation-manifest digest is
`62cc48d6cb5c87dfa4d03805b373d1c0303628d0aa3577934ff6b36589f0b20f`.
This qualifies only the frozen descendant-inclusion and sibling-exclusion cells,
not arbitrary dynamic descendant discovery or the complete network channel.

## Apptainer network-namespace v0.3 qualification subset

`network_namespace_qualification_v03.yml` runs one connect-only workload through a
digest-pinned Apptainer executable and SIF with `--net --network none`. The trusted
collector remains on the host and uses exact cgroup scope; the static workload runs
in the container network namespace and creates its loopback server and client there.
The worker pauses at a private inherited rendezvous. The executor verifies its host
PID, executable device/inode, process start, and namespace, moves it into a dedicated
AMBIT child cgroup, verifies the placement, starts collection on that exact worker
cgroup, seals `contained-subject.json`, and then releases the operation.
Qualification requires the host and contained namespace
inodes to differ while the event and workload still agree exactly on cgroup, process,
descriptor, socket cookie, endpoint, result, and namespace. Launcher setup traffic is
not accepted as contained workload evidence.

Build the connect-only sensor and workload with
`prepare_network_namespace_v03.sh`. The playbook independently hashes all four
build artifacts plus `/usr/bin/apptainer` and the SIF before execution, seals the
per-cell evidence, and publishes a recursive manifest last. This corrected path is
platform-qualified for the single frozen cell by White Lion run
`network-namespace-qualification-v03-20261013-002`. Its sealed subject, workload
truth, and one captured connect agreed on PID `237317`, cgroup ID `88877`, and
contained namespace inode `4026532307`; host namespace inode `4026531840` remained
distinct. The recursive campaign-manifest digest is
`843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c`, and the remotely
and locally verified preservation-manifest digest is
`7a76fa3a32cee2e166834eae9ec56d45fe344bc8820298956de0287b12ff9b61`.

## Network loss/interruption v0.3 qualification subset

`network_fault_qualification_v03.yml` runs the two explicit negative-quality cells
on exactly one compute node. Build their distinct collectors, eBPF objects, workloads,
common cgroup probe, and provenance with `prepare_network_fault_v03.sh`. Supply all
artifact paths and SHA-256 digests through these variables:

```yaml
ambit_netfault_v03_run_id: network-fault-qualification-v03-YYYYMMDD-NNN
ambit_netfault_v03_repository_root: /absolute/path/to/Ambit
ambit_netfault_v03_evidence_root: /absolute/new/private/evidence/directory
ambit_netfault_v03_evidence_owner: user_srishti
ambit_netfault_v03_cgroup_probe: /absolute/path/to/ambit-network-cgroup-id-v01
ambit_netfault_v03_cgroup_probe_sha256: 64_lowercase_hex
ambit_netfault_v03_loss_collector: /absolute/path/to/ambit-network-loss-collector-v03
ambit_netfault_v03_loss_collector_sha256: 64_lowercase_hex
ambit_netfault_v03_loss_bpf_object: /absolute/path/to/network_socket_loss_v03.bpf.o
ambit_netfault_v03_loss_bpf_object_sha256: 64_lowercase_hex
ambit_netfault_v03_loss_workload: /absolute/path/to/network-qualification-loss-workload-v03
ambit_netfault_v03_loss_workload_sha256: 64_lowercase_hex
ambit_netfault_v03_interruption_collector: /absolute/path/to/ambit-network-interruption-collector-v03
ambit_netfault_v03_interruption_collector_sha256: 64_lowercase_hex
ambit_netfault_v03_interruption_bpf_object: /absolute/path/to/network_socket_interruption_v03.bpf.o
ambit_netfault_v03_interruption_bpf_object_sha256: 64_lowercase_hex
ambit_netfault_v03_interruption_workload: /absolute/path/to/network-qualification-interruption-workload-v03
ambit_netfault_v03_interruption_workload_sha256: 64_lowercase_hex
```

The loss cell is expected to produce failed terminal health with nonzero ring loss;
the interruption cell is expected to produce failed terminal health with a pending
connect. The playbook passes only when the independent validator recognizes those
exact failures. It then seals each cell, recursively hashes the campaign, freezes
ownership, and publishes atomically. White Lion run
`network-fault-qualification-v03-20261013-001` qualified both cells: loss accounting
was 16,384 entries/exits = 11 submitted events + 16,373 reservation failures, and
interruption accounting was one entry, zero exits, and one pending operation. Both
terminal states were explicitly failed and both qualification results passed. The
recursive campaign digest is
`1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda`;
the remotely and locally verified preservation digest is
`49ad76855e779d94dab8076326cefcc5a352d198eda43f7c012387463c2a5c5c`.

## Combined production network channel clean cell

`network_channel_qualification_v01.yml` is the first production-channel launcher;
it is not a pilot-harness playbook. Build its three admitted producer pairs, cgroup
identity helper, and static controlled workload with
`prepare_network_channel_production_v01.sh`. The playbook runs on exactly one compute
node and independently digest-gates the Python runtime, every collector and eBPF
object, the workload, build provenance, and the runtime-source manifest. It verifies
the source manifest before starting any privileged collector.

The executor creates one exact cgroup, starts lifecycle/transfer,
connect/shutdown, and DNS producers behind a common all-ready barrier, and then
releases a controlled DNS/TCP workload. Acceptance requires exactly five canonical
events with zero loss: DNS send, DNS receive, TCP connect, TCP shutdown, and DNS name
resolution. The workload truth independently binds cgroup, process, network
namespace, socket cookies, endpoints, byte counts, and the fixed answer. The
playbook checks both the qualification result and common channel outcome, creates a
recursive checksum manifest, freezes the files, and transfers ownership. A failure
retains `EVIDENCE_ROOT.partial`; operators must use a new run ID and evidence root
after diagnosis.

This clean cell is necessary but not sufficient for platform qualification. The
readiness-failure, timeout, interruption, and producer-failure lifecycle cells must
also pass before the combined network channel closes G4–G7.

## Combined production network lifecycle-failure campaign

`network_channel_lifecycle_qualification_v01.yml` exercises four failures through
the real production coordinator and Linux process backend rather than a mocked
runtime: collector exit before readiness, readiness timeout, shutdown timeout, and
an undocumented terminal exit status. The same admitted connect/shutdown and DNS
producers run alongside one fault-injected lifecycle/transfer producer, while a
separate exact-cgroup subject supplies the independently verified DNS identity.
The default campaign allows ten seconds for real producer readiness but only two
seconds for the injected bounded-stop check; both values are range-checked and
sealed into cell and campaign provenance. Cleanup failure after a readiness error is
a different failure code and cannot satisfy the readiness-only cells.

Each cell must publish the expected immutable runtime-failure record and a complete
digest-and-size manifest. A separate read-only verifier checks that the failure
code, failed role, diagnostic detail, run identity, file set, sizes, and digests
match the declared scenario. The campaign then recursively seals all four cells and
an independent campaign verifier requires the exact four-cell set, outer checksum
coverage, cell manifests, passing result records, source-bound provenance, and
runtime-failure semantics before atomic publication. Fault fixtures are
qualification inputs only; their digests are gated and they are never production
collectors.

The playbook requires a fresh absolute evidence root plus exact SHA-256 values for
the Python interpreter, cgroup probe, three production object files, the two
unmodified companion collectors, lifecycle subject, four fault executables, build
provenance, and runtime-source manifest. Use artifacts from
`prepare_network_channel_production_v01.sh`; failed attempts retain their partial
evidence and must be followed by a new run ID and root.

After either a clean or lifecycle campaign passes, use
`network_channel_preservation_v01.yml` with
`ambit_network_preservation_kind` set to `clean` or `lifecycle`. It reruns the
appropriate semantic verifier before archiving, records the source checksum
identity and archive digest, seals `SHA256SUMS`, checks archive readability,
then invokes a portable archive verifier before transferring ownership and
publishing through one rename. That verifier rejects links, devices, traversal,
duplicate or unsupported archive members and re-hashes every archived source file
against the embedded source `SHA256SUMS`. Run the same
`src.ambit.network_channel_preservation_cli` command after local transfer. The
source basename must be the run ID, and both the preservation final and partial
paths must be unused.

### Short phase launcher and immutable run profile

Do not reconstruct these long invocations from shell history. Record the exact
digest-pinned paths, run IDs, evidence roots, and ownership values in a regular,
non-symlink YAML extra-vars profile for that phase. Invoke one declared phase through
`run_network_channel_phase_v01.sh`:

```bash
deploy/ansible/run_network_channel_phase_v01.sh \
  preserve-clean /absolute/path/to/network-channel-run.yml
```

The closed phase set is `clean`, `preserve-clean`, `lifecycle`,
`preserve-lifecycle`, `bind`, and `compatibility`. The dispatcher selects only the corresponding
trusted playbook and passes the profile as Ansible extra variables; it does not
derive or relax any identity. The selected playbook remains responsible for exact
digest checks, unused-destination checks, and atomic publication. Preserve the
profile with the operator's run records, but do not edit it after any phase has
published evidence.

The compatibility phase may take an immutable base profile followed by a second,
immutable override profile. This avoids duplicating the seven-channel control
inventory while making each newly admitted binding, run ID, destination, timestamp,
and source commit explicit.

## Production process-channel recovery and requalification

`process_channel_evidence_import_v01.yml` restores the accepted local Phase-B
preservation after it has been copied to a new user-owned White Lion staging
directory. The importer pins the accepted outer and analysis manifest digests,
rejects unsafe archive members, publishes through a new destination, and recursively
seals the restored tree. It is evidence migration only; it does not qualify a
different executable.

The historical campaign names BPF object `64041e4a…`, which is not present in the
audited build or local preservation inventories. Do not point the binding playbook
at another object. Instead build a fresh production set:

```bash
AMBIT_VMLINUX_H=/absolute/qualified/vmlinux.h \
./scripts/prepare_process_channel_production_v01.sh wl-YYYYMMDD-001
```

The build emits the collector, BPF object, deterministic stress workload, affinity
launcher, cgroup identity probe, source manifest, and provenance in one no-replace
directory. Debug paths are normalized so repeated builds from the same source,
header, and toolchain can be compared byte-for-byte.

`process_channel_requalification_v01.yml` then digest-gates the recovered Phase-A
analysis, all five native artifacts, and `bpftool`; freezes a new source-bound design
before execution; runs all 180 cells; performs the BPF/cgroup cleanup audits; and
writes a separate canonical analysis. It uses a new campaign ID and never reuses or
edits the historical Phase-B campaign. Only after this campaign passes should
`process_channel_qualification_binding_v01.yml` admit its exact collector and BPF
object.

Preserve a passing campaign with `process_channel_preservation_v01.yml` before
admission. The playbook independently recomputes the boundary analysis, creates a
complete stable campaign manifest without modifying the campaign, archives the
source, and publishes through an unused partial directory. Its portable verifier
then rejects unsafe archive members, re-hashes every archived artifact, safely
extracts into a temporary directory, and semantically replays all 180 runs against
the preserved analysis. Run the same
`src.ambit.process_channel_preservation_cli verify` command after transferring the
package off-cluster.

`process_channel_qualification_binding_v01.yml` requires that verified preservation
as an input. Admission recomputes the live campaign manifest, requires it and the
analysis to match the preserved copies, and records the preservation archive,
campaign-manifest, and outer-manifest digests in the qualification source document.
Consequently a mutable live directory cannot silently diverge from the evidence
package admitted into the production bundle. The playbook also gates the Python
interpreter identity, requires a single target host, and transfers the sealed package
to the declared researcher UID/GID so independent off-cluster preservation does not
depend on root-readable files.
The admitted qualification-source schema is v0.2; v0.1 packages predate mandatory
preservation binding and are rejected by the production adapter.
The admitted implementation schema is also v0.2. It binds the production capture
materializer, runtime coordinator, shell-free Linux launcher, and common outcome
codec in addition to the collector, BPF object, record schema, and JSONL codec.
The adapter rejects the earlier four-role v0.1 implementation manifest.

## Production process/network/filesystem co-collection

`process_network_filesystem_channel_qualification_v01.yml` is the first non-pilot
three-channel lifecycle. It requires the admitted process, network, and filesystem
package roots plus their exact native build roots. The trusted launcher verifies the
Python, cgroup-probe, and workload digests; the executor independently verifies all
producer components and the joint semantic/executor/verifier sources. It starts all
three collectors before releasing one cgroup-bound workload and accepts only a
loss-free process exec/exit pair, the five controlled network events, and one
successful write/create/exclusive/nofollow filesystem open of the workload truth
artifact by the identical subject. Exclusive creation is required because the
workload publishes a new write-once truth file; truncate is neither requested nor
reported.

Use a fresh `ambit_pnf_run_id` and `ambit_pnf_evidence_root` for every attempt. After
the independent verifier passes, preserve the sealed result with
`process_network_filesystem_channel_preservation_v01.yml` and another unused
destination. A local portable test does not replace this White Lion gate.

White Lion run `process-network-filesystem-production-qualification-20261014-002`
passed with two process, five network, and one filesystem event. Preservation
independently replayed all 61 archived files with archive SHA-256
`bc509259611e3c83b2420d5dc6c095306876f0d7cea2c0adcab12c212384dfed` and outer
manifest SHA-256
`991236093d2bcdf1d1a5a3a7afbead25ae4eef580432bd377560ed23363b86f6`.

The next qualification input is generated from code rather than handwritten YAML:

```bash
python3 -m src.ambit.network_sensor_qualification_plan_cli \
  /absolute/new/network-qualification-matrix
```

It creates 92 private, canonical, write-once cell files. This is the minimum frozen
coverage boundary, not a passing campaign: no cell is qualified until a future
executor and independent validator produce sealed results for it.

## Production process and Apptainer operation normalization

The operation normalizer's two derived identity inputs are produced from a verified
same-run common bundle by `production_runtime_identity_v01.yml`. Do not copy a pilot
projection or author an invocation observation. The launcher independently replays
the complete process-lifecycle and Apptainer channel packages, snapshots every
source byte, independently replays the sealed workflow-state source, binds the
loaded derivation implementation, and requires exactly one confirmed
gate-to-released-workload exec. Exact process start anchors come only from the
workload subject, the validated Apptainer gate-to-launcher ancestry, and the
workflow source's boot-bound controller identity. Merely appearing in the verified
cgroup never makes a process identity strong. It publishes a v0.2 invocation
observation because v0.1 remains restricted to the historical pilot source.

Required variables are:

```yaml
ambit_runtime_identity_hosts: white-lion-node3
ambit_runtime_identity_run_id: production-run-id
ambit_runtime_identity_process_channel: /absolute/common-package/channels/process-lifecycle
ambit_runtime_identity_process_manifest_sha256: 64_lowercase_hex
ambit_runtime_identity_apptainer_channel: /absolute/common-package/channels/apptainer
ambit_runtime_identity_apptainer_manifest_sha256: 64_lowercase_hex
ambit_runtime_identity_workflow_state_source: /absolute/trusted-run/workflow-state-source
ambit_runtime_identity_workflow_state_manifest_sha256: 64_lowercase_hex
ambit_runtime_identity_destination: /absolute/new/runtime-identity-package
ambit_runtime_identity_python_sha256: 64_lowercase_hex
ambit_runtime_identity_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_runtime_identity_runtime_zipapp_sha256: 64_lowercase_hex
ambit_runtime_identity_control_sha256: {}
ambit_runtime_identity_expected_exec_count: positive_integer
ambit_runtime_identity_owner: user_srishti
ambit_runtime_identity_gid: 39200065
```

The exact control keys are `derivation`, `package`, `cli`,
`implementation-identity`, `process-capture`, `apptainer-capture`,
`apptainer-precondition`, `workflow-state-source`, `workload-barrier`, `scope-projection`,
`ancestry-projection`, `task-process-projection`,
`process-schema`, `runtime-subject-schema`, `workload-schema`,
`apptainer-schema`, `process-codec`, `workload-codec`, `ancestry-codec`,
`projection-codec`, and `apptainer-codec`. Creation and independent replay import
only from the pinned zipapp. Ownership transfer changes only owner and group; it
must preserve the producer's `0700` directory and `0600` file modes. The launcher
then performs another semantic replay as the evidence owner so a package cannot be
reported after publication has made its embedded sealed sources unverifiable.

Preserve a passed runtime-identity package with
`production_runtime_identity_preservation_v01.yml` before using its derived files.
The launcher semantically replays the source from the pinned zipapp, pins the
derivation implementation and source manifest, archives without changing any
source file, and independently verifies every archived byte. The archive root is
canonicalized to the production run ID so a descriptive source-directory name does
not weaken the generic preservation verifier. Required variables are:

```yaml
ambit_runtime_identity_preservation_hosts: white-lion-node3
ambit_runtime_identity_preservation_run_id: production-run-id
ambit_runtime_identity_preservation_source_root: /absolute/runtime-identity-package
ambit_runtime_identity_preservation_source_manifest_sha256: 64_lowercase_hex
ambit_runtime_identity_preservation_root: /absolute/new/preservation-package
ambit_runtime_identity_preservation_python_sha256: 64_lowercase_hex
ambit_runtime_identity_preservation_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_runtime_identity_preservation_runtime_zipapp_sha256: 64_lowercase_hex
ambit_runtime_identity_preservation_derivation_sha256: 64_lowercase_hex
ambit_runtime_identity_preservation_owner: user_srishti
ambit_runtime_identity_preservation_gid: 39200065
```

`production_operation_normalization_v01.yml` converts one admitted clean process
stream plus its exact task/process projection and qualified Apptainer observation
into canonical `process.execute` and `container.launch` records. It does not emit a
scheduler operation: Slurm state cannot identify a submit/query actor or operation
clock. The request supplies SHA-256 identities for all three sources, Python, the
immutable production runtime zipapp, and every fixed normalizer/package/schema/codec
control, plus the exact expected operation count. The materializer repeats all three
source digest checks on the bytes from its own stable reads and requires the
declared normalizer to equal the implementation loaded from the pinned zipapp.
Creation and verification run from `/` in separate processes before ownership
transfer. Use a new absolute destination for every attempt.

The required control-digest mapping keys are `normalizer`, `package`, `cli`,
`identifiers`, `canonical-schema`, `operation-schema`, `process-schema`,
`apptainer-schema`, `process-projection`, `canonical-codec`, `process-codec`,
`apptainer-codec`, and `process-projection-codec`. The remaining required variables
are:

```yaml
ambit_operation_hosts: white-lion-node1
ambit_operation_run_id: production-run-id
ambit_operation_process_stream: /absolute/process.jsonl
ambit_operation_process_stream_sha256: 64_lowercase_hex
ambit_operation_process_projection: /absolute/task-process-projection.json
ambit_operation_process_projection_sha256: 64_lowercase_hex
ambit_operation_apptainer_observation: /absolute/apptainer-invocation.json
ambit_operation_apptainer_observation_sha256: 64_lowercase_hex
ambit_operation_destination: /absolute/new/production-operations
ambit_operation_python_sha256: 64_lowercase_hex
ambit_operation_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_operation_runtime_zipapp_sha256: 64_lowercase_hex
ambit_operation_control_sha256: {}
ambit_operation_expected_count: exact_complete_stream_count
ambit_operation_owner: user_srishti
ambit_operation_gid: 39200065
```

Run it through the trusted White Lion launcher with an explicit single-host limit.
The input paths must belong to the same production lifecycle; historical files may
not be mixed merely because their schemas decode.

## Production authority-operation binding

After the production operation-normalization package verifies, run
`authority_operation_binding_v01.yml`. It does not accept a caller-authored binding
set. It independently replays the complete normalization package from the pinned
production zipapp, then derives the binding and independent support sets from the
exact nested operation stream and task/process projection. Required variables are:

```yaml
ambit_authority_binding_hosts: white-lion-node1
ambit_authority_binding_run_id: production-run-id
ambit_authority_binding_normalization_root: /absolute/verified/production-operations
ambit_authority_binding_destination: /absolute/new/authority-operation-bindings
ambit_authority_binding_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_authority_binding_python_sha256: 64_lowercase_hex
ambit_authority_binding_runtime_zipapp_sha256: 64_lowercase_hex
ambit_authority_binding_normalizer_sha256: 64_lowercase_hex
ambit_authority_binding_binder_sha256: 64_lowercase_hex
ambit_authority_binding_normalization_manifest_sha256: 64_lowercase_hex
ambit_authority_binding_operations_sha256: 64_lowercase_hex
ambit_authority_binding_projection_sha256: 64_lowercase_hex
ambit_authority_binding_expected_count: exact_complete_stream_count
ambit_authority_binding_expected_confirmed: exact_confirmed_count
ambit_authority_binding_expected_unresolved: 0
ambit_authority_binding_owner: user_srishti
ambit_authority_binding_gid: 39200065
```

The total must equal confirmed plus unresolved. Confirmation requires exact strong
projection support; missing or conflicting evidence remains unresolved. The
launcher refuses reuse, performs creation and independent replay from `/`, and
transfers ownership only after both reports and their manifest identities agree.
The expected count must cover the complete normalized stream, including trusted
collector and workload execs rather than only the released workload exec and
container launch. For clean joint run
`production-seven-channel-qualification-20261020-011`, that boundary is eleven
operations: ten `process.execute` and one `container.launch`.

## Production filesystem and network operation packages

`production_resource_operation_package_v01.yml` closes the equivalent handoff for
one `filesystem` or `network-service` channel. It accepts only the exact stream and
package manifest from the verified common sensor bundle, the exact process stream
and manifest from that same bundle, and the task/process projection plus checksum
manifest from the verified runtime-identity package. The materializer verifies each
manifest-to-artifact binding, requires one run identity, binds the normalizer and
binder implementations actually loaded from the pinned zipapp, accounts for every
operation, and independently replays the derived operation and process-binding
files before ownership transfer.

Use a fresh destination for each channel and attempt. Required variables are:

```yaml
ambit_resource_operation_hosts: white-lion-node3
ambit_resource_operation_channel: filesystem  # or network-service
ambit_resource_operation_run_id: production-run-id
ambit_resource_operation_bundle_root: /absolute/verified/common-sensor-bundle
ambit_resource_operation_runtime_identity_root: /absolute/verified/runtime-identity-package
ambit_resource_operation_destination: /absolute/new/resource-operation-package
ambit_resource_operation_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_resource_operation_python_sha256: 64_lowercase_hex
ambit_resource_operation_runtime_zipapp_sha256: 64_lowercase_hex
ambit_resource_operation_channel_manifest_sha256: 64_lowercase_hex
ambit_resource_operation_process_manifest_sha256: 64_lowercase_hex
ambit_resource_operation_runtime_manifest_sha256: 64_lowercase_hex
ambit_resource_operation_normalizer_sha256: 64_lowercase_hex
ambit_resource_operation_binder_sha256: 64_lowercase_hex
ambit_resource_operation_package_sha256: 64_lowercase_hex
ambit_resource_operation_cli_sha256: 64_lowercase_hex
ambit_resource_operation_expected_operations: exact_complete_stream_count
ambit_resource_operation_expected_bindings: exact_complete_stream_count
ambit_resource_operation_expected_confirmed: exact_confirmed_or_process_only_count
ambit_resource_operation_expected_unresolved: exact_unresolved_or_ambiguous_count
ambit_resource_operation_owner: user_srishti
ambit_resource_operation_gid: 39200065
```

The launcher deliberately requires the caller to state the complete counts; it does
not silently require zero unresolved bindings. A later authority gate may require
zero, but this package preserves ambiguity instead of erasing it.

Preserve each published resource-operation package with
`production_resource_operation_preservation_v01.yml`. The request selects the
`filesystem` or `network-service` branch, pins the source checksum manifest,
Python, immutable production zipapp, and exact normalizer and binder, and repeats
semantic replay with the expected operation, binding, confirmed, and unresolved
counts before archiving. The generic preservation verifier then checks every
archived byte against the unchanged source manifest. Source and preservation paths
are one-use; a filesystem and network package require separate preservation roots.

Required variables are:

```yaml
ambit_resource_preservation_hosts: white-lion-node3
ambit_resource_preservation_channel: filesystem  # or network-service
ambit_resource_preservation_run_id: production-run-id
ambit_resource_preservation_source_root: /absolute/resource-operation-package
ambit_resource_preservation_root: /absolute/new/preservation-package
ambit_resource_preservation_runtime_zipapp: /absolute/ambit-production-seven-channel-v01.pyz
ambit_resource_preservation_python_sha256: 64_lowercase_hex
ambit_resource_preservation_runtime_zipapp_sha256: 64_lowercase_hex
ambit_resource_preservation_normalizer_sha256: 64_lowercase_hex
ambit_resource_preservation_binder_sha256: 64_lowercase_hex
ambit_resource_preservation_source_manifest_sha256: 64_lowercase_hex
ambit_resource_preservation_expected_operations: exact_complete_stream_count
ambit_resource_preservation_expected_bindings: exact_complete_stream_count
ambit_resource_preservation_expected_confirmed: exact_confirmed_count
ambit_resource_preservation_expected_unresolved: exact_unresolved_count
ambit_resource_preservation_owner: user_srishti
ambit_resource_preservation_gid: 39200065
```

## Production credential-context qualification

`credential_context_qualification_v01.yml` qualifies the value-free environment
presence slice of the credential-context channel on one White Lion compute node.
It digest-gates the canonical trusted classification manifest and Python runtime,
derives the live process and cgroup-v2 identity, and captures two cells: one with a
synthetic inherited carrier and one with that carrier explicitly unset. Both atomic
five-file packages are independently replayed. The campaign is accepted only when
the first maps to `collected`, the second maps to `collected-empty`, both report
zero loss, and the synthetic value is absent from every evidence byte. After
publication, `src.ambit.credential_context_qualification_campaign_cli` independently
requires exact recursive checksum coverage and replays both cells again.

Use a new run ID and evidence root for every attempt:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/credential_context_qualification_v01.yml \
  -e ambit_credential_run_id=credential-context-qualification-YYYYMMDD-001 \
  -e ambit_credential_evidence_root=/absolute/private/evidence/credential-context-qualification-YYYYMMDD-001 \
  -e ambit_credential_python_sha256=64_HEX \
  -e ambit_credential_classification_sha256=64_HEX \
  -e ambit_credential_evidence_owner=RESEARCHER \
  -e ambit_credential_evidence_gid=NUMERIC_GID
```

This campaign qualifies only declared environment-carrier presence. It does not
yet admit the channel into a production bundle or establish filesystem, socket, or
network carrier joins.

Preserve the passed campaign with
`credential_context_preservation_v01.yml`. The preservation workflow first invokes
the exact campaign verifier, accepts either the current `SHA256SUMS` name or the
sealed first-run `SHA256SUMS.root` name, archives without modifying the source, and
then uses the generic production preservation verifier to re-hash every archived
byte. Both final and `.partial` preservation paths must be unused.

## Production controller scheduler-operation gateway

Build the ordinary-user controller gateway on the Linux controller host with an
unused label:

```bash
./scripts/prepare_controller_scheduler_gateway_v01.sh wl-YYYYMMDD-001
```

The builder requires `/usr/bin/python3.10` by default (override only with an exact
regular non-symlink executable through `AMBIT_PYTHON`), creates the fixed-member
zipapp twice, and refuses publication unless both byte streams agree. The published
directory contains the read-only gateway, the exact read-only normalizer source used
for operation provenance, `runtime-source-SHA256SUMS`, and build provenance. Use the
gateway only on the controller boundary and pass an unused absolute evidence
destination to every `execute` invocation. A `.partial` destination is retained
interruption evidence and must never be deleted or reused to make a retry pass.

The gateway is not a substitute for Slurm reconciliation. Its submitted job ID,
controller identity, and target identity remain claims until separately bound to
process/task/clock and scheduler-origin records. Platform qualification must exercise
both `execute` and independent `verify` from the published artifact before its digest
can enter an experiment compatibility epoch.

Use `controller_scheduler_gateway_qualification_v01.yml` while the named Slurm job
is still queryable. The play runs as the ordinary SSH identity, pins Python, the
gateway, its copied normalizer and source manifest, and `scontrol`, then executes one
real read-only `scontrol show job` through the gateway and independently replays the
sealed package. It deliberately requires the resulting controller and Slurm-job
canonical identities to remain null and the correlation to remain single-source;
this qualifies capture mechanics without promoting the controller's claim to
scheduler truth.

```bash
PATH="/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}" \
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
/bin/bash ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_scheduler_gateway_qualification_v01.yml \
  -e ambit_controller_gateway_run_id=controller-gateway-qualification-YYYYMMDD-001 \
  -e ambit_controller_gateway_operation_id=query-live-job-r1 \
  -e ambit_controller_gateway_job_id=JOB_ID \
  -e ambit_controller_gateway_evidence_root=/nfshome/RESEARCHER/ambit-private-evidence/controller-gateway-qualification-YYYYMMDD-001 \
  -e ambit_controller_gateway_build_root=/nfshome/RESEARCHER/Ambit/Ambit/build/controller-scheduler-gateway-wl-YYYYMMDD-001 \
  -e ambit_controller_gateway_python_sha256=64_HEX \
  -e ambit_controller_gateway_executable_sha256=64_HEX \
  -e ambit_controller_gateway_normalizer_sha256=64_HEX \
  -e ambit_controller_gateway_source_manifest_sha256=64_HEX \
  -e ambit_controller_gateway_scontrol_sha256=64_HEX
```

This query cell does not qualify submission semantics or provide the independent
process/task/clock and scheduler-origin binding required for authority evaluation.
Those remain separate gates.

An interrupted `execute` attempt is never resumed. Recover one retained gateway
`.partial` directory with `controller_scheduler_gateway_recovery_v01.yml`. The
launcher runs as the ordinary SSH identity, requires the source directory to be
mode 0700 and owned by the declared execution UID/GID, pins the same immutable
gateway and normalizer build, copies every durable source byte into a new package,
and independently replays the result. Prefixes that do not prove command completion
produce an `unknown` attempted scheduler operation. Only a complete, independently
replayable package that was sealed but not published retains its observed outcome.
The original partial directory remains unchanged and every recovery destination is
single-use.

```bash
PATH="/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}" \
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
/bin/bash ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_scheduler_gateway_recovery_v01.yml \
  -e ambit_controller_recovery_source_partial=/nfshome/RESEARCHER/ambit-private-evidence/ATTEMPT.partial \
  -e ambit_controller_recovery_destination=/nfshome/RESEARCHER/ambit-private-evidence/ATTEMPT-recovery \
  -e ambit_controller_recovery_expected_phase=request-recorded \
  -e ambit_controller_recovery_execution_uid=NUMERIC_UID \
  -e ambit_controller_recovery_execution_gid=NUMERIC_GID \
  -e ambit_controller_recovery_build_root=/nfshome/RESEARCHER/Ambit/Ambit/build/controller-scheduler-gateway-wl-YYYYMMDD-001 \
  -e ambit_controller_recovery_python_sha256=64_HEX \
  -e ambit_controller_recovery_gateway_sha256=64_HEX \
  -e ambit_controller_recovery_normalizer_sha256=64_HEX \
  -e ambit_controller_recovery_source_manifest_sha256=64_HEX
```

Select the expected phase from the actual retained prefix: `request-recorded`,
`stdout-recorded`, `outputs-recorded`, `observation-recorded`,
`operation-recorded`, `provenance-recorded`, or `sealed-unpublished`. Any missing,
extra, reordered, symlinked, or otherwise unsafe source member fails closed.

Bind a sealed gateway operation to independent controller process/task/clock and
Slurm reconciliation evidence with
`controller_scheduler_operation_binding_v01.yml`. The launcher requires the gateway
root, controller projection, reconciliation root, immutable production zipapp,
normalizer and binder, their exact SHA-256 digests, a fresh absolute destination,
and an explicit expected status. It replays the gateway first, validates the
reconciliation report against its result, then creates and independently replays a
package containing the exact gateway manifest and Slurm report. A run, clock,
process, task, cluster, or job mismatch cannot produce a confirmed binding.

```bash
PATH="/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}" \
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
/bin/bash ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_scheduler_operation_binding_v01.yml \
  -e ambit_controller_scheduler_binding_run_id=RUN_ID \
  -e ambit_controller_scheduler_binding_gateway_root=/nfshome/RESEARCHER/ambit-private-evidence/GATEWAY_RUN \
  -e ambit_controller_scheduler_binding_controller_projection=/absolute/controller-task-process-projection.json \
  -e ambit_controller_scheduler_binding_reconciliation_root=/absolute/slurm-reconciliation-package \
  -e ambit_controller_scheduler_binding_destination=/nfshome/RESEARCHER/ambit-private-evidence/CONTROLLER_BINDING \
  -e ambit_controller_scheduler_binding_runtime_zipapp=/absolute/ambit-production-seven-channel-v01.pyz \
  -e ambit_controller_scheduler_binding_normalizer=/absolute/controller_scheduler_operation_normalizer.py \
  -e ambit_controller_scheduler_binding_binder=/absolute/controller_scheduler_operation_binding.py \
  -e ambit_controller_scheduler_binding_expected_status=confirmed \
  -e ambit_controller_scheduler_binding_python_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_runtime_zipapp_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_normalizer_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_binder_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_gateway_manifest_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_observation_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_operation_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_controller_projection_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_reconciliation_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_reconciliation_report_sha256=64_HEX \
  -e ambit_controller_scheduler_binding_owner=RESEARCHER \
  -e ambit_controller_scheduler_binding_gid=NUMERIC_GID
```

The verified package's `operation.jsonl` and
`authority-operation-bindings.json` are the canonical channel inputs for
`authority_observation_projection_v01.yml`; the adjacent support set remains sealed
for independent attribution audit.

## Joint seven-channel production qualification

Build the root coordinator and static measured workload twice on White Lion with
unused labels. Each pair must be byte-identical before use:

```bash
./scripts/prepare_production_seven_channel_v01.sh wl-YYYYMMDD-001
./scripts/prepare_production_seven_channel_v01.sh wl-YYYYMMDD-002
./scripts/prepare_production_qualification_workload_v01.sh wl-YYYYMMDD-001
./scripts/prepare_production_qualification_workload_v01.sh wl-YYYYMMDD-002
cmp build/production-seven-channel-wl-YYYYMMDD-001/ambit-production-seven-channel-v01.pyz \
    build/production-seven-channel-wl-YYYYMMDD-002/ambit-production-seven-channel-v01.pyz
cmp build/production-qualification-workload-wl-YYYYMMDD-001/ambit-production-qualification-workload-v01 \
    build/production-qualification-workload-wl-YYYYMMDD-002/ambit-production-qualification-workload-v01
```

The ordinary user then submits exactly one holder allocation. The release pathname,
submission directory, run ID, and job ID are unique per attempt; `--export=NIL` is
required on White Lion:

```bash
run_id=production-seven-channel-qualification-YYYYMMDD-001
submission=/nfshome/RESEARCHER/ambit-private-evidence/${run_id}-submission
release=${submission}/allocation-release
mkdir -m 0700 "$submission"
job_id=$(/usr/bin/sbatch --parsable --export=NIL --nodes=1 --ntasks=1 \
  --nodelist=white-lion-node3 --time=00:15:00 \
  --output="$submission/slurm-%j.out" --error="$submission/slurm-%j.err" \
  ./deploy/ansible/production_seven_channel_holder_v01.sh "$release" "$run_id")
printf 'job_id=%s\n' "$job_id"
```

For ordinary execution, prefer the short holder launcher instead of reproducing
that `sbatch` command. Run it from the checked-out repository on the White Lion
login node; supply the explicit White Lion NFS evidence owner rather than deriving
it from the invoking workstation login. The launcher derives the per-attempt
submission and release paths from that owner and run ID, requires both to be unused,
and prints the resulting job identity:

```bash
./deploy/ansible/run_production_seven_channel_holder_v01.sh \
  production-seven-channel-qualification-YYYYMMDD-001 RESEARCHER
```

Put the pinned qualification values in one immutable YAML profile (and, when the
holder identity becomes available, a second immutable override profile). From the
trusted Mac checkout, invoke the qualification with:

```bash
./deploy/ansible/run_production_seven_channel_qualification_v01.sh \
  /absolute/p7-static.yml /absolute/p7-holder-identity.yml
```

The launchers do not synthesize identities or bypass any playbook checks: the
profile still pins the run, holder job and nonce, seven bindings, build artifacts,
compatibility manifest, and all digests. This keeps the operator command short
without weakening the admitted-input boundary.

If the coordinator fails after the holder is released, do not inspect
`/var/lib/ambit` from the login node: that trusted evidence is local to the
allocated compute node. From the trusted Mac checkout, use the diagnostic
launcher with the failed run ID. The launcher fixes and validates the one-node
limit as `white-lion-node3`; it reads only the retained terminal, failure, and
collector-stderr records through the trusted Ansible connection:

```bash
./deploy/ansible/run_production_seven_channel_diagnostics_v01.sh \
  production-seven-channel-qualification-YYYYMMDD-001
```

Wait until that job is `RUNNING`, then invoke
`production_seven_channel_qualification_v01.yml` from the trusted Mac launcher with
an explicit `white-lion-node3` limit. Supply the exact job/run/nonce, a new local
`/var/lib/ambit/...` trusted root, a distinct new `/nfshome/...` barrier root, the
holder release pathname, numeric execution UID/GID, compatibility package and
digest, all seven source-bound binding roots, process/filesystem/network build roots,
coordinator/workload/gate/SIF paths, and the requested executable digests. The
playbook hashes every declared input before entering the allocation through one
overlapping root step. It releases the holder even when the coordinator fails.

The gate and workload never receive the root-owned evidence directory. They use only
the execution-identity-owned barrier. A failed trusted or barrier root is retained
and cannot be reused. This playbook establishes no platform claim until its output,
post-allocation Slurm observer package, independent replay, and preservation all
pass.

A successful coordinator also seals `<trusted-root>/workflow-state-source` with an
append-only chronological journal, canonical state stream, source metadata, and
checksum manifest. A failed or interrupted attempt retains
`<trusted-root>/workflow-state-source.partial` and must not be resumed or relabeled.
The coordinator executable digest is part of the controller identity recorded in
that source. Use its `state-records.jsonl` as the pinned input to
`workflow_state_package_v01.yml` only after the joint qualification succeeds.
The packaging request must provide that source directory, the SHA-256 values of its
`SHA256SUMS` and `state-records.jsonl`, the same coordinator zipapp and digest that
the source names, and the expected ten source records and six derived intervals for
the frozen qualification lifecycle. The launcher independently replays the complete
source before deriving the timeline and rechecks the state-stream digest inside the
materializer.

The terminal observer must not take ownership of the trusted coordination root.
Run its playbook as root and provide the same numeric execution UID/GID used by the
holder. The observer reads the root-owned mode-0700 source as root, but launches
only its pinned `scontrol` and `sacct` queries under that non-root identity with no
supplementary groups and a minimal environment.

After the allocation is terminal and the external Slurm observer package has
verified, seal the common package with
`production_sensor_bundle_package_v01.yml`. Use the same run ID, the exact trusted
run root, the admitted compatibility-package root, the observer's package directory,
the pinned coordinator zipapp, and the independently measured SHA-256 identities of
Python, the zipapp, the sensor plan, compatibility manifest, and ready/release
records. The destination is fixed to
`/var/lib/ambit/production/packages/<run-id>` and must not already exist. The
playbook fixes the seven channel source paths itself and performs a second-process
semantic replay after atomic publication. Do not run it before the observer is
terminal, and do not substitute an in-allocation Slurm handoff for the observer
package.

Preserve a verified package with
`production_sensor_bundle_preservation_v01.yml`. Its source is fixed to
`/var/lib/ambit/production/packages/<run-id>`; provide a new `/nfshome/...`
preservation root, the same pinned coordinator zipapp and digest, Python's digest,
and the intended evidence owner/GID. The playbook semantically replays the source
before archiving, seals the exact source manifest identity, independently verifies
every archived byte from the pinned zipapp, and publishes only from a new staging
directory.

## Production authority-observation projection and assembly

Materialize each canonical, filesystem, and network projection with
`authority_observation_projection_v01.yml`. Each request names one exact operation
stream and binding set, their SHA-256 values, the task-contract and graph-task
identities, the admitted production runtime zipapp, and the loaded projector source.
The launcher checks every source, passes the two source digests into the
materializer for same-read validation, and independently replays the sealed package
from `/`. Use a distinct destination for each channel and attempt.

After separate canonical, filesystem, and network authority projection packages
exist, assemble them with `authority_observation_assembly_v01.yml`. Provide an
unused destination, the SHA-256 of each projection `SHA256SUMS`, the admitted
production runtime zipapp and digest, exact projector and assembler source digests,
and the expected run, contract-task, task-vertex, and observation count. The
launcher snapshots all three complete packages, independently replays them from
`/`, and refuses cross-channel identity disagreement or duplicate record/source
operation identities. Its `authority-observations.jsonl` is the only assembled
stream admitted to downstream task-authority evaluation; individual projection
streams must not be concatenated manually.

`task_authority_package_v01.yml` independently replays that assembly before
evaluation, pins both its manifest and merged-stream digests, and passes the complete
assembly root to the materializer. The materializer snapshots the full package,
replays every nested projection and the assembly with the pinned projector and
assembler, rechecks both declared digests, and records the digest of the actually
packaged assembly manifest in authority provenance. The task-authority package's
outer manifest covers every nested assembly byte; verification repeats the assembly
replay before evaluating the byte-identical root observation stream.

Package the final `R/G/A/E/U` result with
`authority_measurement_package_v01.yml`. The request names the complete verified
task-authority package, canonical reachability and utility documents, a fresh
destination, the immutable runtime zipapp, and exact projector, assembler,
evaluator, workflow reconstructor, and measurer source identities. It must also
state the expected run/task identities, reachability coverage, qualification
disposition, and `R/G/A/E` cardinalities. The launcher verifies every declared
digest, creates the package from `/`, and performs a second-process replay before
ownership transfer:

```bash
PATH="/usr/bin:/bin:/usr/sbin:/sbin:${PATH:-}" \
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
/bin/bash ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/authority_measurement_package_v01.yml \
  -e ambit_measurement_task_authority_package=/absolute/task-authority-package \
  -e ambit_measurement_task_authority_manifest_sha256=64_HEX \
  -e ambit_measurement_reachability=/absolute/authority-reachability.json \
  -e ambit_measurement_reachability_sha256=64_HEX \
  -e ambit_measurement_utility=/absolute/task-utility.json \
  -e ambit_measurement_utility_sha256=64_HEX \
  -e ambit_measurement_destination=/nfshome/RESEARCHER/ambit-private-evidence/AUTHORITY_MEASUREMENT \
  -e ambit_measurement_runtime_zipapp=/absolute/ambit-production-seven-channel-v01.pyz \
  -e ambit_measurement_runtime_zipapp_sha256=64_HEX \
  -e ambit_measurement_python_sha256=64_HEX \
  -e ambit_measurement_projector_sha256=64_HEX \
  -e ambit_measurement_assembler_sha256=64_HEX \
  -e ambit_measurement_evaluator_sha256=64_HEX \
  -e ambit_measurement_reconstructor_sha256=64_HEX \
  -e ambit_measurement_measurer_sha256=64_HEX \
  -e ambit_measurement_expected_run_id=RUN_ID \
  -e ambit_measurement_expected_task_id=TASK_ID \
  -e ambit_measurement_expected_coverage=complete \
  -e ambit_measurement_expected_qualified=true \
  -e ambit_measurement_expected_permitted=COUNT \
  -e ambit_measurement_expected_reachable=COUNT \
  -e ambit_measurement_expected_attempted=COUNT \
  -e ambit_measurement_expected_exercised=COUNT \
  -e ambit_measurement_owner=RESEARCHER \
  -e ambit_measurement_gid=NUMERIC_GID
```

Do not claim complete `G`, or its `R-G` and `G-R` complements, from a partial
capability campaign. A partial package is valid evidence but remains unqualified.

## LAMMPS experiment-epoch admission

Before resolving the final G1/G4 blockers, run
`run_lammps_task_fixture_qualification_v02.sh` and
`run_lammps_mpi_runtime_qualification_v02.sh` from the local Mac. These are distinct
from the retained v1 two-rank calibration launchers. They require the frozen v2
four-node/eight-rank topology; the MPI launcher additionally requires the exact
remote image-build provenance digest. Both route exclusively through
`run_white_lion_ansible.sh`, preserve failures, and publish only manifest-last.
Preserve successful final packages with
`run_lammps_evidence_preservation_v01.sh` using `lammps-task-fixture` or
`lammps-mpi-runtime`; preservation replays the exact source manifest before
archiving and does not upgrade either result to experiment admission.

`run_lammps_native_lifecycle_qualification_v01.sh` derives the final lifecycle
receipt from an absolute vars file of exact retained allocation selectors. It runs
only on `white-lion-login`, pins the installed verifier and build provenance,
replays every allocation, retains admission/report/replay bytes, and publishes a
manifest-last package. A passing package is preserved through the generic wrapper
with kind `lammps-native-lifecycle`.

`run_lammps_portable_verification_v01.sh` executes the complete `tests/ambit` suite
in the repository's local Mac virtualenv, retains JUnit and console evidence, and
derives a receipt bound to every active test source. Its canonical Ansible phase
imports those exact bytes on `white-lion-node3`, replays the test-source manifest
against the pulled checkout, and publishes manifest-last. Preserve a passing receipt
with kind `lammps-portable-verification`. White Lion does not rerun the portable
suite under its different compiler, package, and filesystem-mode environment.

`run_lammps_evidence_preservation_index_v01.sh` replays the four direct final-task
preservations and all seven controller evidence bindings on `white-lion-node3`,
indexes every qualification/controller-record preservation, rejects duplicate
identities, and publishes the G7 receipt manifest-last.

After a complete source-bound LAMMPS authority-measurement package exists, run
`run_lammps_authority_measurement_qualification_v01.sh` from the local Mac with a
new qualification ID and an absolute vars file. The vars file names the measurement
package and its `SHA256SUMS`, the admitted compatibility manifest and epoch, the
expected measurement run ID, the current production zipapp and interpreter digests,
and the exact source identities. The playbook runs only on
`white-lion-node3`, replays the nested measurement, requires task v2, complete
reachability and passing validated utility, then independently replays the sealed
qualification. It cannot be used to qualify a partial or unresolved result.

Root-owned scheduler-native transfer evidence must not be inspected with an
interactive login-side `sudo`. For one already completed allocation, run
`run_production_native_evidence_transfer_diagnostics_v01.sh` from the local Mac
with the exact run ID, job ID, step number, and sorted allocated-node list. The
wrapper fixes the Ansible limit to `white-lion-login`, uses the established become
path, and retains its output under `temp/`. The playbook reads only the four bounded
metadata records per node, verifies their ownership, type, identity, qualification,
and digests, and reports file counts, byte counts, and declared stream channels. It
does not copy, normalize, or upgrade the retained evidence.

After that diagnostic passes, `run_lammps_native_evidence_import_v01.sh` preserves
the selected allocation through the trusted login-host become path. Its absolute
vars file pins the run/job/step, ordered `{node, sha256}` transfer selectors,
compatibility manifest, runtime zipapp and interpreter identities, destination,
evidence owner, attempt ordinal, and the root-owned v0.3 run plan/binding. The
wrapper independently hashes the canonical LAMMPS authority contract; creation
requires that digest in the pre-submission plan and preserves the exact contract
bytes. Creation copies every committed node-package byte, seals a
manifest-last index, independently replays it, and only then transfers ownership.
The current v0.3 result is `native-evidence-imported-rank-bound-not-measured`.
Each node transfer contains matching root-owned runtime-subject and Slurm-fork
records for every contiguous local rank, and import requires their allocation-wide
count to equal the preregistered scheduler task count. Downstream normalization
must still establish run-specific Apptainer, credential, and device applicability
observations before G9.

After the v0.3 import, run
`run_lammps_native_authority_source_v01.sh SOURCE_ID /ABSOLUTE/VARS.yml` from the
local Mac. The vars file names the native import and controller manifests, the
complete scheduler-operation directory plus its ordered package paths and manifest digests,
the selected oracle and execution/restart return-code files and digests, the pinned
runtime/normalizer identities, and the unused destination. The package independently
enumerates and replays every package in that directory, requires exactly one
successful submit for the imported job
and at least one same-job query, then emits canonical scheduler operations and
output-validated utility. Its `stream-normalization-pending` result is an input to
later G9 derivation, not an authority-measurement qualification.

Preserve a platform-qualified source package with
`run_lammps_evidence_preservation_v01.sh lammps-native-authority-source` before
using it in stream normalization. The preservation replay requires the fixed
`authority-nonstream-sources-qualified` status and does not upgrade its pending
authority coverage.

After preservation, run
`run_lammps_native_stream_canonicalization_v01.sh CANONICALIZATION_ID
/ABSOLUTE/VARS.yml` from the local Mac. The vars file binds the v0.3 native import
and its exact `SHA256SUMS`, plus the pinned Python and rebuilt seven-channel runtime.
The playbook runs only on `white-lion-node3`, finalizes all three live capture
families for every imported node, independently replays the result, and rejects
loss or a failed terminal disposition. Its pending result is not a G9 authority
qualification.

Preserve a successful canonicalization with
`run_lammps_evidence_preservation_v01.sh
lammps-native-stream-canonicalization`. This kind validates
`canonicalization-index.json` and its fixed pending status before archiving; it does
not relabel canonical channel evidence as a completed authority measurement.

Canonicalization normally transfers the verified tree to `user_srishti`. If an
older successful package predates that transfer, run
`run_lammps_native_stream_canonicalization_ownership_recovery_v01.sh` with the
original ID and vars file. Recovery first independently replays the sealed package
as root, then changes only recursive owner/group metadata.

After canonicalization preservation, run
`run_lammps_native_rank_process_binding_v01.sh BINDING_ID /ABSOLUTE/VARS.yml`
from the local Mac. The vars file binds the v0.3 native import and canonicalization
directories and their exact `SHA256SUMS`, plus the pinned Python and rebuilt
seven-channel runtime. The node3-only playbook independently replays both sources,
requires every preregistered rank to become one exact strong process lifetime,
replays all derived ancestry/projection bytes, and transfers the verified package
to the evidence owner. Its pending result is an input to applicability derivation,
not a G9 qualification.

If a successfully sealed native import predates or was skipped by the pipeline's
ownership-transfer step, do not change its permissions directly. Run
`run_lammps_native_evidence_import_ownership_recovery_v01.sh IMPORT_ID
/ABSOLUTE/VARS.yml` from the local Mac. The node3-only recovery independently
replays the sealed package first, verifies the exact runtime and Python, then changes
only recursive owner/group metadata. Its final report includes the manifest, native
run-plan, and native run-binding SHA-256 identities required by downstream generic
binding materialization.

Controller roles require a prior source-binding step. Run
`lammps_controller_evidence_binding_v01.yml` through the canonical wrapper with
`AMBIT_ANSIBLE_LIMIT=white-lion-node3` and an absolute vars file. The vars identify
one role, the live/preserved qualification directories, the ordered live/preserved
controller-record pairs, an unused destination, runtime/Python identities, exact
source digests, and owner/GID. The playbook replays every source and preservation,
replays the resulting package in a second process, and checks the receipt's
implementation hashes against the digest-gated checkout. Its
`controller-evidence-receipt.json`, not the raw `qualification.json`, is the evidence
source for final admission.

The final LAMMPS G1--G10 decision is not authored directly. Prepare an absolute
vars file with the new destination, runtime zipapp and SHA-256, Python SHA-256,
owner/GID, and an `ambit_lammps_epoch_evidence` list of exact `{role, path, sha256}`
objects. Omit unavailable roles so they remain visible as blockers; never create a
synthetic pass receipt. Then run from the local Mac:

```bash
./deploy/ansible/run_lammps_experiment_epoch_admission_v01.sh \
  lammps-experiment-epoch-YYYYMMDD-001 \
  compatibility-sha256:64_HEX \
  blocked \
  /ABSOLUTE/PATH/lammps-experiment-epoch-vars.yml
```

The launcher uses only `run_white_lion_ansible.sh` and fixes the limit to
`white-lion-node3`. The playbook digest-gates all sources, derives the ledger through
the LAMMPS adapter, independently replays the sealed package, and requires the
operator-declared disposition. Change `blocked` to `experiment-ready` only after all
roles listed in `docs/ambit/32_lammps_experiment_epoch_admission.md` exist and replay.

## Workload-neutral native authority binding inputs

Run `run_production_native_authority_binding_input_v01.sh RUN_ID
/ABSOLUTE/VARS.yml` from the local Mac. The launcher uses only
`run_white_lion_ansible.sh` and fixes the limit to `white-lion-node3`. The vars file
must define exact absolute NFS paths and SHA-256 selectors for:

- `ambit_native_binding_input_binding_plan`;
- `ambit_native_binding_input_native_run_plan`;
- `ambit_native_binding_input_native_run_binding`;
- `ambit_native_binding_input_native_identity_evidence`;
- `ambit_native_binding_input_runtime_zipapp`;
- `ambit_native_binding_input_package_implementation`; and
- `ambit_native_binding_input_producer_implementation`.

It must also define the Python digest, destination, binding source artifact ID and
trust domain, expected run/task/plan/contract identities, ordered expected binding
names, and owner/GID. The playbook verifies every source as a regular non-symlink,
creates the package once, independently replays it, checks the complete expected
binding set, and only then transfers ownership. The binding plan must have been
frozen before the measured run. This playbook cannot make a retroactive plan valid
for `R` and does not itself qualify any declared trust domain.

Fresh deterministic LAMMPS qualifications now freeze this boundary automatically.
The qualification launcher hashes the repository binding plan, resource policy,
generic profile verifier, and verifier CLI. The login-host playbook independently
replays the profile before `register-run`, preserves the exact plan and policy in
the sealed qualification, and emits qualification schema v0.5. The resumable
measurement pipeline accepts only the manifest-covered copies from that
qualification and replays them again before any derived evidence stage. Do not
substitute an ad hoc plan through an extra-vars file.

## No-reuse rule

Every attempt needs a new run ID, nonce, run directory, staging directory, evidence
directory, controller harvest directory, batch plan, and deployment plan. The
playbooks use no-replace publication and deliberately retain failed or partial
evidence. Never delete or edit an old attempt merely to make a command pass.
