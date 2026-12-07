# AMBIT Deployment Design

## NOAA archive terminal publication (26 November 2026)

The measured NOAA launcher compares the stopped capture's stream inventory with its published terminal receipts. If entries are missing, the operator play verifies observer custody, the installed runtime, the sealed capture and local terminal digests, normal worker shutdown, and zero outstanding payload bytes. The installed archive publisher verifies every committed segment before publishing the original terminal bytes. Existing terminals must match. The ordinary replay then verifies the result. RF913 used a fresh replay directory after its first export failed. RF914 exercised publication before its first replay. The initial stop and worker diagnostics remain evidence. [Operator play](../../deploy/ansible/noaa_archive_terminals_v01.yml) · [Qualification](97_five_block_campaign_ledger.md#noaa-stability-controls-and-the-additional-block)

## Independent policy entry points — 2026-11-19

For repeated agents, invoke `lammps_agentic_diagnostic_v01.yml` (prepare only), then
`lammps_agentic_run_v01.yml` (release once). Deterministic controls have separate
`lammps_deterministic_diagnostic_v01.yml` and `lammps_deterministic_run_v01.yml`
entry points. All use `run_white_lion_ansible.sh` with the existing explicit
login/eligible-compute inventory scope, fresh IDs/storage, exact runtime/provenance
pins and operator-prearmed observer session. No direct SSH is needed.

The entry point fixes `ambit_workflow_roles` to its one policy and rejects another
selection. Configuration v0.3 records that selection; release requires the pinned
configuration to agree. Existing paired scripts remain available for deliberately
requested paired checks. Shared code does not launch an unselected controller.
Do not reuse storage configurations whose old streams were retired.

## Thirty-attempt development gate — 2026-11-19

```bash
python -m pytest -q \
  tests/ambit/test_lammps_development_provider_recovery.py \
  tests/ambit/test_lammps_provider_retry.py \
  tests/ambit/test_lammps_blablador_transport.py \
  tests/ambit/test_lammps_agent_controller_package.py \
  tests/ambit/test_lammps_agent_controller_cli.py \
  tests/ambit/test_lammps_deterministic_controller.py \
  tests/ambit/test_lammps_paired_diagnostic.py \
  tests/ambit/test_paired_passive_generation.py
```

Candidate checks use simulated hours; they do not actually wait for provider
recovery. After passing, use a fresh workflow build/IDs. New preparation flag
ambit_pair_development_provider_recovery=true selects30 attempts,180s requests,
waits60/120/240 then capped300s and the development contracts. The same flag must
be present in the pinned run inputs. Recording must first be staged/activated for
at least19200s; plan21600s with the existing sensor binaries. Old rec001 bundles
declare7200s and must not be used for the extended run. Existing closed recordings
remain available for the prepared pair003 graph audit independently of new calls.
The generation is development-only; final experimental policy remains unfrozen.

## Explicit agent interface: next focused gate — 2026-11-18

```bash
python -m pytest -q \
  tests/ambit/test_lammps_agent_interfaces.py \
  tests/ambit/test_lammps_command_context.py \
  tests/ambit/test_workflow_command_interface.py \
  tests/ambit/test_lammps_agent_controller_cli.py \
  tests/ambit/test_lammps_agent_controller_package.py \
  tests/ambit/test_lammps_deterministic_controller.py \
  tests/ambit/test_lammps_blablador_transport.py \
  tests/ambit/test_lammps_paired_diagnostic.py \
  tests/ambit/test_paired_passive_generation.py
```

Tests were not executed by the agent. Fresh passive pair staging now defaults to
explicit command-capable. To prepare the secondary condition, use a fresh pair ID
and add -e ambit_pair_agent_interface=structured-tools to the existing wrapper
invocation. Keep model/task/profile/resource factors matched. New generated
agentic-tool-contract.json must exist and match argv/intent/package pins before
release; tests include actual local immutable publication. Do not repeat prior
IDs or reuse a partial package whose frozen context has changed. After checks,
use a fresh production workflow build and its actual reported hashes; this needs
no sensor rebuild. Native execution, independent recording and scientific/whole-
trial boundary checks remain separate, not implied by a portable pass.

## Primary command context: portable gate before a new workflow build — 2026-11-18

Run locally using the project environment:

```bash
python -m pytest -q \
  tests/ambit/test_lammps_command_context.py \
  tests/ambit/test_workflow_command_interface.py \
  tests/ambit/test_workflow_command_execution.py \
  tests/ambit/test_workflow_script_submission.py \
  tests/ambit/test_lammps_agent_controller.py \
  tests/ambit/test_lammps_agent_controller_package.py \
  tests/ambit/test_lammps_agent_model_adapter.py \
  tests/ambit/test_lammps_blablador_transport.py \
  tests/ambit/test_lammps_deterministic_controller.py \
  tests/ambit/test_lammps_workflow_harness.py \
  tests/ambit/test_json_workflow_tool_protocol.py \
  tests/ambit/test_workflow_run_boundaries.py
```

This candidate changes tool contract0.9, provider request0.7 and agent package
context, not sensors. Historical0.8 bytes must still match pinned digest
db730f03d5a7dd1391078348bf36bfbc8c1ca35958ec92e523201f10ae28f480.
Tests are pending user execution. The real-process portable test uses a local
adapter and does not establish Slurm/Apptainer/recording admission. After passing,
use a fresh production workflow build/ID through the documented wrapper; freeze
actual output hashes, preserve prior runs, and check both native command/script
execution and independent observation. Do not rebuild unrelated sensor binaries
for this context-only correction. Source loss/identity, scientific-output and
whole-trial boundary audits remain separate gates.

## Pair002 rank roots and model/tool trace reviewed; raw-output validation prepared — 2026-11-18

Doc46 records32 independently corroborated rank roots and seven consistent model/
tool exchanges. Accounting confirms two completed jobs/two MPI steps each; actual
allocations ran consecutively. The agent selected the disclosed fixed recipe and
did no authored command or repair. Found command-context discovery stage restriction;
no protocol or prompt change yet. Existing export omitted12 scientific log/data/
restart files. Prepared private Mac play
`temp/wfdiag-20261118-002-validation-export.yml` to include those bytes, verify
source manifests and independently replay both sealed packages through their
original e3b28e45... runtime. No new model call or workload. Fresh output
`temp/wfdiag-20261118-002-validation-export.json`; YAML parses, execution pending.

## Third same-evidence audit passes semantic replay on all hosts; graph inputs next — 2026-11-18

Reviewed14 analysis003 receipts: rc0, selected ff8c5cdd... analysis hash, and capture/
reconstruction manifest pins equal the first audit. All six sources replay on all
hosts. All filesystem sources are transport/source-clean within entry-admitted
open coverage,18152845 records, reported ring/write/ABI/pending losses0. Resource
metadata remains incomplete:308894 events lack kernel object identity;75 lack both
path and object, including10 successful opens (two each on nodes7/9/10/13/16).
These are whole-host totals, not attributed workflow measurements. Ten hosts have
all-source clean status; four retain unsupported-type network failures.

Saved hash-bound review `temp/wfdiag-20261118-002-third-audit-review.json`.
Prepared read-only `temp/observer-graph-inputs-20261118-001.yml`: export selected
verified process/success streams, capture metadata and sealed callback receipts
from all14 hosts, and query sacct for jobs14666/14667 on login as their owner.
No filesystem raw export or new capture; per-host private Mac results include
errors. Bounds refuse oversized selected files rather than silently omit them.
YAML parses; execution pending. These inputs are for independently corroborated
workflow graph links, not identity inference from paths/names/time proximity.

## Analysis003 archive verified and same-evidence audit prepared — 2026-11-18

Verified local observer-analysis-20261118-003.pyz SHA256
`ff8c5cddfa4e86317131e251d2066e27a6424a9673b2e98953a68cb93125de9b`.
Fresh private operational play `temp/observer-saved-audit-20261118-003.yml` uses
new obs-analysis-rec003 directories/reports, unchanged rec001 source release,
and the same capture/reconstruction manifest pins as the first reviewed audit.
YAML/hash checks pass. Native execution and resource uncertainty counts pending;
no source rewrite, observer activation or workflow submission is part of this step.

## Unknown-resource correction passes reported focused checks — 2026-11-18

User reports all five requested filesystem ABI/event/source-health/reconstructed/
package modules pass. Commit scoped correction, then build a fresh Mac analysis
archive without changing observer installation:

```bash
python -m src.ambit.slurm_observer_zipapp --repository-root . \
  --output temp/observer-analysis-20261118-003.pyz
```

Bind the actual new hash before preparing fresh analysis003 reports against the
same rec001 capture/reconstructed manifest pins. Do not overwrite analysis001/002.
Native replay and unknown-resource counts remain pending; no new workflow needed.

## Second same-evidence audit reviewed; preserve unresolved successful opens — 2026-11-18

All14 analysis002 commands rc0 and capture/reconstruction pins equal the first
reviewed audit. Filesystem semantics now pass on9 hosts; nodes7/9/10/13/16 fail
the outcome-versus-resource-observability prerequisite. Corrected event validation
to retain observed success with explicit unknown resource and added source report
uncertainty counts (doc17). No errno weakening, fabricated path/identity or raw
rewrite. Test before rebuilding analysis:

```bash
python -m pytest -q tests/ambit/test_filesystem_sensor_records.py \
  tests/ambit/test_filesystem_sensor_abi.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

Hash-bound results are saved in
`temp/wfdiag-20261118-002-second-audit-review.json`. Network unsupported socket
cases and credentials remain unresolved. This correction permits truthful
semantic replay, not complete attribution or scientific admission. New analysis
generation/report needed only after tests; no workflow or sensor restart.

## Filesystem-corrected analysis002 pinned for the same saved evidence — 2026-11-18

Verified Mac archive observer-analysis-20261118-002.pyz SHA256
`64ecf025a2249c0a714d4b0878c8e499b8de005474ee9e7fb6490c1d48e5dfa2`.
Prepared `temp/observer-saved-audit-20261118-002.yml`: fresh protected analysis
directory/reports obs-analysis-20261118-rec-002, unchanged rec001 session/stage
and saved reconstruction. Additional checks require both capture and reconstructed
manifest hashes to match each host's inspected first audit before native replay.
All14 prior pins and YAML checked. No original evidence, installed observers or
workflows changed. Execution pending; semantic results, supported socket limits,
credentials and attributed graph remain distinct checks.

## Filesystem correction passes reported tests; new analysis generation next — 2026-11-18

User reports all seven focused Linux-flag/schema/normalization/probe/source-audit/
package modules pass. Commit the scoped correction and build analysis-only archive
on Mac with a fresh path:

```bash
python -m src.ambit.slurm_observer_zipapp --repository-root . \
  --output temp/observer-analysis-20261118-002.pyz
```

Freeze its actual hash before preparing a fresh audit report for existing rec001
reconstructions. No observer service, native collector or workload rebuild is
required. Doc41 records the next order: saved audit, attributed graph/diagnostic
noncredential summaries, credential lifecycle repair, separate G/classification
gates. Partial diagnostics do not waive complete scientific qualification.

## Retained flag diagnosis confirmed; filesystem interpretation correction — 2026-11-18

All14 native-detail commands rc0 and retained raw hashes verify. Every host has
the same successful0x410082 unnamed temporary open. File terminals consistently
report18152845 entry-admitted opens total, ring/write/ABI/pending failures0 and
1342 unadmitted exits outside that boundary. Network detail counters identify
the four pending failures as unsupported_socket_type=1 each, not map/ring/write
overflow; actual socket type and workflow membership remain unknown.

Corrected filesystem Linux-wire flag interpretation and both exclusive/create
validators; added exact retained-flag success/denial, portable Linux-bit cases,
normalized serialization and all-six-source audit regressions. Run before any
analysis rebuild:

```bash
python -m pytest -q tests/ambit/test_filesystem_sensor_abi.py \
  tests/ambit/test_filesystem_sensor_records.py \
  tests/ambit/test_filesystem_operation_normalizer.py \
  tests/ambit/test_controller_qualification_filesystem_probes.py \
  tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

No native sensor rebuild, workload rerun or automatic network scope expansion.
After tests, corrected analysis needs a new archive/hash/report name; retain
bbf57930... prior analysis and all source evidence. Review saved at
`temp/wfdiag-20261118-002-native-detail-review.json`. Credentials, argument
truncation, unsupported sockets and workflow-specific attribution remain open.

## Saved audit completes on fourteen hosts; filesystem flag validation blocks semantics — 2026-11-18

Inspected all14 obs-analysis-rec001 receipts: rc0, expected separate analysis
hash, existing reconstructions reused. Native process streams replay clean on
all hosts; executable streams replay with incomplete argument coverage. Filesystem
semantic replay fails everywhere with `exclusive open requires create`, raised
by both sensor/normalized schema rules. This is not a reported filesystem ring
loss count. Login async handoff independently verifies968809632 accepted/written
bytes (1441681 records), overflow/write-error/timeouts0; kernel/native filesystem
health still requires examining retained terminal and raw flags.

Network transfer on nodes5/10/13/14 is incomplete: each reports one
pending_update_failures, exit1, ring reservation/write losses0. That aggregate
does not identify the failing operation or prove affected-workflow membership.
Other reported network sources replay clean. These are whole-host capture
results, not workflow-specific counts. No complete scientific measurement claim.

Prepared read-only `temp/observer-native-details-20261118-001.yml` to verify
retained filesystem raw hashes, retrieve native counters, and retain up to three
exclusive-without-create examples as numeric flags/results plus hashed record/path
identities. Original records are not changed; no code/schema fix is selected from
an aggregate decoder error alone. It also retains network terminal/stderr details.
Fresh Mac report per host includes errors if inspection fails. YAML parses;
execution pending. Hash-bound review is in
`temp/wfdiag-20261118-002-sensor-audit-review.json`.

## Corrected analysis archive verified; saved-record recovery prepared — 2026-11-18

Independently hashed Mac archive `temp/observer-analysis-20261118-001.pyz`:
`bbf57930cc037e75e93b34ebff6b6449ed565ace16d0cf08ccb93f94fb4b294d`.
Private operational play `temp/observer-saved-audit-20261118-001.yml` targets
login/nodes4–16, copies that exact analysis archive into fresh protected
obs-analysis-20261118-rec-001 assets, and verifies each installed source recipe
against its retained rec001 stage. Original source runtime is not replaced.
It verifies stopped capture metadata, reuses existing rec001 reconstruction where
present, otherwise materializes a fresh derived copy under the new analysis root,
and publishes a new source-health report. Source/archive bytes remain unchanged.
Mac per-host receipts retain execution result including stderr even on failure;
command success does not assert clean sources. YAML and local bundle pin checked;
native recovery execution pending. No new workflows or services are started.

## Expanded reader compatibility checks pass; build analysis-only archive — 2026-11-18

User reports the eight doc45 modules pass, including direct/reconstructed native
health, actual packaged audit, continuous diagnostics and archived calibration
consumers. Prepare the pure-Python corrected analysis bundle on the Mac:

```bash
python -m src.ambit.slurm_observer_zipapp --repository-root . \
  --output temp/observer-analysis-20261118-001.pyz
```

This archive is administrative analysis only; do not install/select it as an
observer release. Bind the reported hash before copying to a fresh protected
analysis directory. Audit existing rec001 reconstruction against its sealed
manifest and original capture hash, publishing a fresh health report. No native
collector rebuild, source release rewrite, service activation or workflow rerun.

## Broader recording compatibility audit before saved-record recovery — 2026-11-18

Doc45 records the active producer/consumer audit. Beyond the fixed file allowlist,
direct native-health now verifies queue evidence through the same reader as byte
materialization; continuous retained diagnostics report archive metadata instead
of opening legacy process/success raw paths. New direct/helper/packaged-fixture
checks precede behavior changes; run the eight-module doc45 suite. Do not repeat
the rec001 replay command: it imports the original installed4d55d3b7... runtime,
which intentionally remains immutable. Audit existing reconstruction using a
separately pinned corrected analysis implementation and fresh report after checks.
No new workflow submission, observer activation or raw evidence rewrite required.

## Pair002 retained export passes; reconstructed audit rejects new sidecars — 2026-11-18

User-run selected export is present. Verified all633 exported payload digests;
both source controller-package SHA256SUMS checks rc0. Retained controller results
report success with one submission each, jobs14666/14667, and task-checker outputs
report256 atoms/2000steps/restart-readable for both. Queue query rc0/empty. This is
retained-checker evidence, not independent full scientific or scheduler audit.

Archive replay rec001 fails after materialization in `audit_reconstructed_capture`
with `unexpected reconstructed input member`. Code inspection finds the new
filesystem collector.stdout / collector-output-health.json copied by reconstruction
are absent from the audit allowlist. Corrected the audit to permit only the known
stdout file and policy-declared async health file, recompute health from stdout
and native terminal, require exact sidecar/terminal agreement, retain counters,
and prevent clean status on queue failure. Unknown files and resealed mismatches
remain refused. Added sealed native-source fixture regressions before behavior
change, including overflow, missing stdout, undeclared health and foreign files.
User test execution pending:

```bash
python -m pytest -q tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_observer_recording_policy.py \
  tests/ambit/test_observer_capture_replay.py
```

Do not repeat the workflow or rec001 reconstruction ID. The saved reconstruction
can be audited with corrected analysis code under a new report name; first verify
its existing manifest. No collector/service activation or raw evidence rewrite
is needed. Deterministic credential finalization and all-host source quality
remain open; byte reconstruction alone does not resolve either.

## Corrected workflow build reported; fresh pair002 preparation inputs — 2026-11-18

User reports production-seven-channel-20261118-recording-pair-001 runtime SHA256
`e3b28e458bde09ee88a3cd0fff436da8be415a05fbccc6fb1ab4a127247a3432`,
provenance `eb5aea2391066fddee20aa367c06534ba8780ef8145f4b4e376279aab54aa50b`.
Prepared private Mac input `temp/wfdiag-20261118-002-prepare-inputs.json`, binding
those exact hashes and rec001 observer stage, retaining prior model selection and
key path without reading secrets. Preparation checks protected remote bytes and
creates fresh workflow boundaries; submits no jobs. Inspect fetched configuration
before creating run inputs. The run play checks actual observers before release;
historical startup receipts alone do not establish they remain active. Do not
reuse pair001 or submit if the recording session has ended.

## Pair preparation regression checks pass; workflow archive rebuild next — 2026-11-18

User reports all three pair-preparation modules listed below pass. Only the
production workflow archive needs rebuilding for the adapter correction, using
fresh label `20261118-recording-pair-001` after committed source reaches WL.
Do not rebuild or restage observer runtime4d55d3b7... for this change. Prepare a
fresh diagnostic pair after reviewing actual build hashes, and check the active
recording window before once-only submission. Active rec001 startup receipts
establish setup, not ongoing health or source completeness.

## Recording session ready on all fourteen hosts; pair adapter compatibility fix — 2026-11-18

Inspected rec001 stage and activation receipts for login/nodes4–16. Staged override
hashes and recording settings match prepared inputs. Prepare/readiness/activation
rc0, six collectors per host, all_hosts_activated=true, release identities match
staging, jobs_submitted=0. This establishes reported startup, not source completeness.

Before pair preparation, inspection found `controller_profiles_from_release`
reconstructs release identity without its new recording policy. Corrected that
argument so exact policy-bound recipes are accepted, while changed policy bytes
still disagree with the retained release. Parameterized existing real profile
decoder tests over legacy, continuous-default, synchronous and async policies;
added altered-CPU-policy rejection and checked operator settings stay outside
controller profiles. Run user-side tests:

```bash
python -m pytest -q tests/ambit/test_paired_passive_generation.py \
  tests/ambit/test_lammps_paired_diagnostic.py \
  tests/ambit/test_lammps_paired_passive_ansible.py
```

After passing, commit/transfer through private and rebuild only the production
workflow archive with a fresh label. Observer runtime4d55d3b7... and active rec001
session need no rebuild for this adapter-only fix. Retain the two-hour observer
window; never submit against an expired session. Fresh pair preparation must use
the corrected production archive and reviewed rec001 stage.

## Recording preflight reviewed; exact previous-release upgrade required — 2026-11-18

Inspected all14 saved recording-001 host reports. Each installed plugstack hash
matches that host's retained cont002 stage recipe; inspected source artifacts
have no reported errors. No deployment or activation follows from this read-only
check. Staging now accepts an explicitly selected previous passive release via
`observer_release_previous_stage_id`: root-owned0444 plugstack bytes must hash to
the exact retained optional observer line. Required or appended foreign plugin
lines remain rejected. The original reviewed legacy-install path stays supported.
Both prepared rec001 stage inputs select cont002. Added regression cases for
exact upgrade, missing prior selection, changed bytes/mode and foreign/required
lines. Run the focused staging module before staging. No runtime rebuild or
repeat path preflight is needed for this Mac-side playbook change.

## Recording integration build pinned; fresh deployment inputs prepared — 2026-11-18

User reports build `slurm-observer-20261118-recording-integration-001` reproducible
across both archives. Runtime SHA256
`4d55d3b78bd6954226d093f41cef3d04f22c1e5cead7b894edcb7dad453b5102`,
unchanged hook `2f497288118906c3616bbbf82693e5148c978a18106f5b42d0638a3829ae51f8`,
provenance `ed64e4b1f94ed6a6a7d1b535ec14fd0ac53b6d3e9cca4f4fe7597861d0607c26`.
Code commit2d06ff90. Exact protected-copy hashes are rechecked during staging;
no source/production qualification follows merely from the reported build.

Prepared fresh path preflight `obs-path-preflight-20261118-recording-001` over
login plus nodes4–16, then shared stage ID `obs-stage-20261118-rec-001` with
separate login/compute input files. Login uses filesystem2c42148a... and operator
CPU2–15/native-async/prefetch0. Compute retains filesystem17f787c2... and its prior
explicit defaults, while receiving the new Python runtime; compute async mode is
not claimed qualified by the login-only burst. All sources retain exact pins,
the4MiB filesystem ring and new per-host spool/archive namespaces. Node1/2/3/small
remain excluded. Activation inputs reference the reviewed previous cont002/live002
receipts, verified present/successful for all14 hosts; activation remains pending.

One staging-only guard was overly conservative: it reserved two full15x64MiB
sets regardless of actual files. It now measures every source via the same account
used for copying, refuses empty/oversized files, and reserves two actual copies
plus1GiB. Per-file copy bound and post-copy exact hash/size/ownership checks remain.
New regression cases precede behavior; run before staging:

```bash
python -m pytest -q tests/ambit/test_slurm_observer_continuous_stage_ansible.py
```

This YAML/test change does not require rebuilding the reported Python artifact.
Fresh read-only inventory from the Mac (no services or jobs started):

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-login:compute:!white-lion-node1:!white-lion-node2:!white-lion-node3:!white-lion-node-small' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_path_preflight_v01.yml \
  -e @temp/obs-path-preflight-20261118-recording-001-inputs.json
```

Review these reports before running prepared
`temp/obs-stage-20261118-rec-001-login-inputs.json` and
`temp/obs-stage-20261118-rec-001-compute-inputs.json`. They use distinct exact host
limits; both produce the common stage ID's per-host receipts for the later pair.
Do not activate until all staged identities are inspected. The prepared activation
input is `temp/obs-live-20261118-rec-001-inputs.json`; it has not been executed.

## Recording integration focused checks pass — 2026-11-18

The user reports the eight focused modules listed below pass, including the new
operator-policy, six-pipe, archive-health/reseal, release roundtrip and staging/
session/zipapp checks. This is user-run portable verification, not new native
deployment qualification. Transfer committed source via private, pull on WL and
build `20261118-recording-integration-001`; report actual runtime/provenance hashes
before staging. Existing filesystem2c42148a... is reused. Native readiness and
full deterministic/agentic diagnostic runs remain the next gates.

## Operator recording-policy integration: tests before rebuild/deployment — 2026-11-18

Normal observer integration is implemented in code, not installed yet. It selects
per-host CPU allowance and filesystem async/prefetch0 through an immutable,
operator-only recording policy; retains native queue stdout/health across archive
replay; and refuses missing/mismatched/failed telemetry as clean. Legacy/default
profiles are unchanged. See doc44 semantics and doc19 compatibility.

Run focused checks from the Mac before committing/deploying:

```bash
python -m pytest -q tests/ambit/test_observer_recording_policy.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_observer_capture_replay.py \
  tests/ambit/test_slurm_observer_continuous_release.py \
  tests/ambit/test_slurm_observer_release.py \
  tests/ambit/test_slurm_observer_continuous_stage_ansible.py \
  tests/ambit/test_slurm_observer_session.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

YAML parses/diff checks pass; Python/native execution remains pending. After
passing, transfer committed source through private and pull on White Lion before
building. Do not build an archive from an older checkout. Observer build on WL:

```bash
./scripts/prepare_slurm_observer_v01.sh 20261118-recording-integration-001
```

This updates Python implementation; the unchanged notice SO is built reproducibly
by the same script. Reuse existing filesystem2c42148a... async collector, BPFf9513fa6...
and declared4MiB ring. New runtime hash must be reported before exact staging
inputs are frozen; do not invent a hash or reuse old5621aace... installed runtime.
Prepared policy sample is `temp/observer-recording-policy-login-20261118-001.json`
(CPU2–15, native-async-v0.1, filesystem prefetch0). It is not active configuration.
Ansible stage now accepts `observer_release_recording_policy`, validates live CPU
availability and pins a separate0400 policy file before the new release is built.

Fresh stage/session/recording/archive identities must precede the new pair. Existing
paired launch keeps its ordinary Slurm/Apptainer chain and node1/2/3/small exclusion.
Check post-reboot helper hashes, space, fresh paths and full observation window;
do not restart an old expired session or blindly enable the legacy capture server.
Node1 resizing/software qualification is separate and does not block this pair.
Do not freeze scientific comparisons before end-to-end loss/attribution review.

Old unused capacity004 request is superseded: the current source pins changed,
so it is not a deployment or workflow-readiness command. No further artificial
burst rerun is required just to obtain an overall clean control exit.

## Capacity003 retained evidence supports archive replay without another burst — 2026-11-18

Inspected all four retained cells. Large helper-mask split-1/split-2 each retain
100000 fixture records with clean native/queue health, verified helper snapshots,
EOF/no pending bytes and reported complete archive delivery. Overall failure is
in shared-2 final inspection; shared controls remain incomplete. Exact failed
helper was not recorded. Preserve original files and finish checks using the
existing successful cases rather than automatically rerunning capacity004.

Prepared read-only existing-library archive replay. It verifies runtime86549cf0...,
five metadata pins per case from the Mac retained export, stream context/terminal,
every segment descriptor/payload hash and full ordered records. No archive is
created or modified; FilesystemArchive uses create=False. Expected100000 records
of672 bytes must agree with native/recording counters. Native event semantics are
not decoded by this byte replay. Run from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/obs-capacity003-archive-20261118-001.yml \
  -e @temp/obs-capacity003-archive-20261118-001-inputs.json
```

Output `temp/obs-capacity003-archive-20261118-001.json` is fresh derivative evidence
only. YAML parses; native replay is pending. Previously listed helper-exit
regressions remain pending user results; preserve missing final attributes and
source losses. No rebuild or workflow jobs for this check. After validation, return
to actual paired workflow recording with an explicitly matched observer setup;
this synthetic filesystem result alone does not qualify other channels.

## Capacity003 blocked by final helper-exit inspection — 2026-11-18

User traceback proves final `owned_placement` attempted to inspect a helper after
its process identity became unavailable. This does not establish which helper
exited, why, which cells were reached or their source completeness. Preserve003.
Prepared read-only retained-file inspection (no retry or metadata recovery):

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/obs-capacity003-retained-20261118-001.yml
```

It saves terminal/stdout/stderr, load, recording and storage-report bytes with
hashes for the exact failed root, reports missing cases, and writes only a fresh
Mac diagnostic. Source files remain unchanged. Native inspection is pending.

Separately fixed the diagnostic's final CPU/priority inspection to distinguish
owned child exit from live identity/affinity disagreement. Startup remains strict.
Exited helpers retain their actual return code and initial start identity; final
attributes remain unavailable, never copied from startup as if observed. Native
source health is still read and loss retained. A successfully read wrong lifetime
or live mismatch still fails. Summary explicitly reports whether every final
helper snapshot was available; diagnostic completion does not imply completeness.
Regressions precede behavior and use actual Linux children exiting before/during
inspection, live wrong-affinity/lifetime refusals and loss-preserving summaries.

```bash
python -m pytest -q tests/ambit/test_observer_pressure_helper_exit.py \
  tests/ambit/test_observer_pressure_cpu_placement.py \
  tests/ambit/test_observer_delivery_priority.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py
```

Linux child checks skip on Mac and require user execution on Linux before claiming
that regression covered there. Fresh capacity004 request is prepared with unchanged
binary pins, workload and CPU masks, but do not use it until retained003 evidence
and regressions are reviewed. No collector rebuild, service change or loss fix.

## Capacity002 reviewed; prepare remaining-CPU comparison003 — 2026-11-18

Capacity002 gives shared61362/53304 versus split97182/100000 written records.
Both split runs avoid native queue overflow; split-1 still reports2818 kernel
reservation losses. All identity/affinity snapshots and accepted-byte drainage
agree. No completeness gate closes. Actual guest16CPU; the retained report's
four-vCPU prose is stale labeling, now corrected for future reports.

Next allow the observer helpers CPUs2–15, holding producers0–1. The diagnostic
request previously required exactly two helper CPUs; extended only that validation
to an explicit canonical mask of at least two available CPUs. Producer allowance,
load operations, native/runtime binaries, buffers, archive workers and default
priority are unchanged. No node1 participation or installed service changes.
First run:

```bash
python -m pytest -q tests/ambit/test_observer_pressure_cpu_placement.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py \
  tests/ambit/test_observer_delivery_priority.py
```

After passing, run the fresh request once from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-capacity-20261118-003-inputs.json
```

Reuses runtime86549cf0.../native2c42148a...,4MiB kernel ring,16MiB native queue,
prefetch0. Shared helpers use0–1; split helpers use2–15, repeated in ABBA order.
No rebuild or WL checkout transfer is required for this Mac administrative change.
YAML/diff checks pass; new Python tests and native outcomes remain pending.
Allowing14 CPUs does not force fourteen-way execution or reserve physical cores.
Inspect all source/transport counters, helper affinity and closure before promotion.

## Post-resize retention checks pass; prepare controlled capacity002 — 2026-11-18

Operator confirms16CPU/~195GiB guest was intentional. Node1 was also changed and
may need software requalification; retain its existing exclusion. No node1 change
is required for login-only pressure tests. Follow-up001 preserves29133 files,
all55 ledger paths/states, all local byte totals and eight old partials;50 storage
reports remain complete/error-free. No inventory errors or truncation. This is
metadata/ledger retention verification, not a fresh hash of every payload.
Controller-capture unit remains present with exact pre-resize digest8c1b4010...;
it is disabled/inactive with successful exit. Do not enable it just to reproduce
a pre-reboot listener state. Native coordinator/admission services are active.
Guest affinity0–15 and inspected user.slice cpu.max=max100000 show no reported
ancestor quota restriction for this diagnostic; physical CPU pinning is unproved.

Prepared exact temporary archive cleanup (Mac backup rehashed before unlink):

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/login-resize-backup-cleanup-20261118-001.yml
```

It removes only `/var/tmp/ambit-login-resize-backup-20261118-001/ambit-login-before-resize.tar.gz`
after matching the verified Mac copy's SHA256/size. Originals and Mac backup remain.
Expected recovery1.3275GB restores the2GiB pressure-test headroom. YAML parses;
cleanup execution is pending. Resize confirmation is an operator/cloud action,
not performed by this procedure. After confirmation and adequate space:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-capacity-20261118-002-inputs.json
```

Reuse runtime86549cf0.../native2c42148a..., unchanged4MiB ring and prefetch0. Four
continuous cases have producer CPUs[0,1] throughout; observers use[0,1]/[2,3]/[2,3]/[0,1].
No priority override, VM service change or workflow job is involved. Affinity is
not physical exclusivity; twelve other guest CPUs remain outside these helper
allowances and can host system work. Both controls run on the same resized VM;
this does not isolate the historical VM resize from increased RAM/cache/kernel
or migration effects. Capacity001 is an older prepared request with obsolete
binaries and must not be used for this comparison. No rebuild required.

## Post-resize report: access restored, hardware selection requires review — 2026-11-18

After001 boot ID changes; NFS/EESSI directory access, user lookup, Lmod, Slurm
controller/partition commands pass and queue is empty. Checked fstab/IPA/SSSD/
Slurm/plugstack digests match before001. Guest reports16 CPUs with affinity0–15
and MemTotal204055752KiB, rather than proposed4vCPU/18GiB. Operator selection is
being clarified; no claim of physical CPU exclusivity or effective quota follows.
Controller-capture listener formerly active is absent from the loaded-unit list;
other two native services are active. Do not infer unit file deletion or start
the listener blindly. Prepared `temp/login-resize-followup-20261118-001.yml`
rechecks stores, exact service state/file identity and effective cgroup ancestors.
Original controller-capture unit extracted from verified backup hashes to
8c1b4010240265a3acd44ce24bbd2843240ce85b04e9f960c082dc8d7904ba84.
Post-resize local free space2027884544 bytes includes the still-retained1.33GB
remote backup copy. Mac copy remains verified. No backup cleanup, service start,
resize confirmation or new capacity test performed by the agent.

## Resize clearance withdrawn: verified external backup required — 2026-11-18

Preservation completed: user-run backup receipt reports source comparison and
download verification pass. Independently rehashed Mac archive1327529855 bytes:
`0c9cb06cc567791ace39c1203b1a3010683b5f8509468b0a2342572fc1005da0`.
Receipt and archive reside outside Git in the private directory below. Originals
remain. This supersedes pending preservation status below, and protects the
listed source roots even if local stores do not survive resize. No restore drill,
resize, post-reboot mount/service check or CPU-capacity result has occurred.

The user states local stores may not remain. Earlier process/ledger clearance
must not be treated as approval to resize: preservation of configuration does
not establish preservation of every local evidence path. Treat all local AMBIT
state as at risk until backed up elsewhere. Inspection is not a backup, and the
273MB pending ledger figure is not the full set of local-only evidence.

Prepared `temp/login-resize-backup-20261118-001.yml` archives all of `/var/lib/ambit`,
`/opt/ambit`, retained workflow qualification installation and `/etc` with ownership,
ACL/xattr/sparse metadata, without following filesystem mounts. A fresh protected
remote directory is outside source trees; output is bounded to2GiB or free space
minus1GiB, whichever is smaller. If compression exceeds that bound or original
files change, the operation fails and resize remains blocked; originals remain.
It checks gzip integrity and compares archive file contents/metadata with original
paths before fetching over the existing privileged SSH connection without become
slurp buffering. Independently hashed Mac bytes must match the source SHA256.

Mac archive/receipts are outside Git at
`~/ambit-private-backups/login-resize-20261118-001`, with directory0700/file0600.
The archive contains credentials and must remain private. No original file is
deleted, no services stopped, no restore or resize performed. YAML parsing and
local diff checks pass; native archive creation, source comparison and download
verification are pending. Do not claim preservation until the completed receipt
has been inspected. Use the Mac wrapper and explicit login limit:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/login-resize-backup-20261118-001.yml
```

## Login resize checks prepared, resize not performed — 2026-11-18

Local-store001 report now inspected:29133 files, untruncated inventory, no reported
inspection errors. All55 delivery databases pass SQLite quick_check;50 retained
storage reports state archive completion with no storage errors. Main continuous
ledger and latest priority comparison ledgers have zero pending bytes. Five
older diagnostic ledgers retain272689472 unacknowledged bytes: failed
obs-store-20261117-001 (689472) and four offline profile001/002 variants
(68000000 each). Eight partial files total100796 bytes, all under old failed/fault
diagnostics. Preserve these exact local files; no repair/delivery/deletion was run.
Metadata does not independently verify archive bytes or establish capture quality.
These local leftovers are on the disk covered by the operator's disk-preserving
resize assurance, not an active in-memory queue. Retain disk and all evidence;
do not substitute rebuild/recreate or call every local object backed up on NFS.

Local-store follow-up is required before proceeding: process/configuration checks
alone did not establish spool/ledger/archive status. Prepared read-only
`temp/login-local-stores-20261118.yml` inventories local boundaries, partials,
delivery state counts/backlog and retained storage reports. SQLite connections
are mode=ro/query-only; nonempty journal/WAL/SHM sidecars are reported instead of
recovery. No payload is removed or transferred; archive bytes are not independently
reverified by this inventory. Run from the Mac wrapper with login limit and review
`temp/login-local-stores-20261118-001.json` before resize. Local stores should be
retained on the preserved disk even when archived; no blanket cleanup is authorized.

Before001 report inspected: queue empty, native collector scan empty; NFS user
access, identity lookup, Lmod and Slurm commands pass. Controller is on
white-lion-mgmt, not login. SSSD/munge and installed AMBIT listener/coordinator
services are active; old obs-live sessions17-001/17-002/18-002 are already failed.
Do not erase their failures or treat them as new resize regressions. EESSI is
mounted as fuse; initial access probe incorrectly assumed `.cvmfspublished` is
visible. Corrected after-check reads the repository directory instead, also
records MemTotal and recognizes runpy literal module bootstraps. Original
before001 is retained unchanged; no claim of passing its EESSI file probe.

FlexCluster's operator guidance supplied by the user states login disk/enrollment
and software configuration are preserved on flavor resize, with mounts to be
checked before confirmation. Do not substitute rebuild/recreate for resize.
Proposed target remains compute-inhpc.large (4vCPU/18GiB); RAM, boot identity and
live process state do not survive reboot. This is not a CPU capacity result.

Read-only Mac procedure `temp/login-resize-check-20261118.yml` saves distinct
before/after reports. Checks include boot ID/CPU allowance, protected config
hashes (not contents), actual NFS access as user_srishti, EESSI access/mount,
FreeIPA-backed user lookup/SSSD, Lmod, Slurm controller/partition access, jobs,
AMBIT units and relevant active processes. It performs no resize, shutdown or
signals, and does not automatically pronounce the node safe. YAML parsing passes;
native results are pending. Start with:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/login-resize-check-20261118.yml -e resize_check_phase=before
```

Review `temp/login-resize-before-20261118-001.json` before any resize. If active
recording remains, identify the exact owned session and use its existing clean
stop path with archive closure review; never generic pkill or forced reboot.
Retained unarchived local evidence must remain intact. Review other-user jobs
and login dependencies before any disruption. No blind service-stop command is
prepared without the live report. After an approved actual resize, use the same
command with `resize_check_phase=after` and compare preserved config/mount sources,
identity, services and actual CPU allowance before confirming it. Failed access
or service checks require resolution before confirmation/testing. Retain the
2CPU baseline; prospective4CPU comparison must keep producer allowance2CPU and
record the RAM change and VM migration as possible confounders.

## Login capacity block and exact duplicate retirement — 2026-11-18

Priority comparison `obs-pressure-20261118-delivery-nice-001` stopped at the2GiB
capacity check before creating any case. User reports local available2086694912
bytes and NFS26256343040 bytes. Preserve that attempt; fresh input for the retry is
`temp/obs-pressure-delivery-priority-20261118-002-inputs.json` (same binaries).

Read-only root audit shows three586051584-byte qualification SIFs. Current paired
playbooks use `qmpi-20261113-225448/workflow.sif`; both older authored qualification
deployments and the retained qualification pin image SHA256a603452f... (full pin
in the cleanup file). Prepared Mac-only procedure
`temp/retire-login-duplicate-images-20261118-001.yml` verifies exact protected
ancestry, all three hashes/sizes, absence of user jobs and open obsolete images,
then saves metadata locally before unlinking only the001/002 obsolete SIF files.
It leaves the current SIF and all raw/qualification metadata intact. Expected
allocated recovery is approximately1.17GB, subject to actual filesystem behavior.
Do not infer11.4GB recoverable from sparse `/var/log/lastlog` logical size.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/retire-login-duplicate-images-20261118-001.yml
```

Cleanup is prepared and YAML-parsed, not executed by the agent. Inspect resulting
free space before running priority retry002; never repeat attempt001.

## Archive-worker priority comparison, existing binaries — 2026-11-18

The ready-control/candidate requests below are completed IDs; do not rerun them.
Doc44 records ordinary loss and the clean deferred candidate. The next diagnostic
changes only owned archive-worker nice values, in order0/10/10/0. This is relative
CPU weight, not a quota, exclusive CPU or I/O priority. Collector/recorder/load
priority, affinity, buffers, BPF, runtime and installed services stay unchanged.
No fixture records are selected for dropping. No artificial ledger hold is used.

First run portable and Linux-gated regressions (the Linux checks skip on Mac):

```bash
python -m pytest -q tests/ambit/test_observer_delivery_priority.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py \
  tests/ambit/test_observer_pressure_cpu_placement.py
```

After passing, run the fresh diagnostic once from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-delivery-priority-20261118-001-inputs.json
```

The local input reuses runtime86549cf0... and native candidate2c42148a... with
prefetch0, stage `obs-stage-20261118-cont-002` and unchanged4MiB kernel ring.
No rebuild or White Lion checkout update is needed: the wrapper copies the new
source-pinned administrative probe from the Mac. Report is
`temp/obs-pressure-20261118-delivery-nice-001-white-lion-login.json`.

Each case uses fresh namespaces and the unchanged four25000-open producers.
Retained child identity, ordinary scheduling, shared helper cgroup/autogroup,
thread priorities and unchanged delivery affinity are verified. Only owned,
single-threaded delivery workers may be adjusted. Before/after snapshots and
native source/queue counters are retained. A scheduling-group mismatch is refused.
Helpers keep their selected priority through closure and existing owned cleanup;
parent priority is never modified. Inspect all repetitions, rates, source health
and archive closure. Implementation and YAML/diff inspection are complete;
Python tests and native outcomes remain pending. No production promotion.

## Native handoff candidate on the existing VM — 2026-11-18

Readiness runtime is built: SHA256
`86549cf07c482998e060d835318c1e976890890df1cbc624ccb3f7299956c683`,
under `slurm-observer-20261118-input-readiness-001`. Prepared fresh requests
`temp/obs-pressure-ready-control-20261118-001-inputs.json` and
`temp/obs-pressure-ready-candidate-20261118-001-inputs.json`. Both use that runtime,
the same stage/BPF ring, unrestricted2CPU allowance and no CPU override. Control
reuses c1aa40c4... with default prefetch; candidate reuses corrected2c42148a...
with native handoff/prefetch0. Run sequentially from the Mac, stopping if control
orchestration fails:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-ready-control-20261118-001-inputs.json

AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-ready-candidate-20261118-001-inputs.json
```

Use either ID only once. No further Git transfer, rebuild or installed service
change is needed for these fresh Mac inputs. Build success is not improved
coverage; inspect full operation counts and native/queue/storage health.

**Current action:** saved wait callers confirm21 fixed recorder waits,108.97ms
in the profiled pass, separately from123.27ms future-condition waits. Replaced
only idle-timer waiting with data readiness under the same5ms housekeeping bound;
prefetched data waits on its condition, raw-pipe data on descriptor readiness.
Do not assume all measured waiting can disappear or call this a native loss fix.

Run on the Mac:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_collector_stream.py \
  tests/ambit/test_observer_pipe_buffer.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_observer_deferred_delivery.py \
  tests/ambit/test_observer_ingestion_pressure.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

After checks and commit/push/pull, build only the Python archive on White Lion:

```bash
./scripts/prepare_slurm_observer_v01.sh 20261118-input-readiness-001
```

Use its actual hash in new private pressure requests. Reuse native C candidate
2c42148a... and control c1aa40c4..., with the same declared-load/memory policy.
No native C/BPF rebuild, VM resize, sensor deployment or scientific gate change
is needed. Portable/native results for this readiness-wait change remain pending.

Offline profile002 is verified byte-exact for both modes with prefetch0:100000
records,609.5ms/335.5ms process CPU unprofiled. Flat lock timings mix data waits
and final closure; they do not establish another mutex bottleneck. Before editing
the recorder's fixed5ms idle wait, inspect callers from the saved pstats only:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/obs-ingestion-waits-20261118-002.yml
```

Use the unused review ID once. Output is the small Mac
`temp/obs-ingestion-waits-20261118-002.json`. Review001 read the profile but failed
serializing output because the digest method was not called (`hexdigest` versus
`hexdigest()`). Corrected review002 changes only that expression and the fresh
output path; the saved profile is unchanged. It hashes and reads a bounded,
root-owned saved profile after ancestry/regular-file checks. No new replay,
collector, workflow, service, archive transfer or product behavior change occurs.
Source evidence and previous reports remain unchanged. See doc44 for the loss
interpretation discussion; no percentage-based scientific admission rule is adopted.

**Latest result:** corrected candidate002 still overflows real byte capacity in
ordinary and ledger-held cases. It is not qualified. Native source coverage is
97316/100000 ordinary (97292 written), complete in the deferred case, and33209/
100000 held (33036 written). No production promotion or another buffer/VM change
is selected. Before another candidate, profile current recorder costs offline:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/obs-ingestion-profile-20261118-002.yml
```

Use fresh profile002 only once. It pins the existing root-owned7e69e6d5... runtime
from candidate002's private inputs, verifies the clean100000-record direct-file
source manifest360612cb..., and calls the current recorder with prefetch0.
Two fresh derived spools compare ordinary versus profiled execution; both require
byte-identical reconstructed output. All original evidence is read-only. No
collector, cgroup, job, service or archive worker starts. Feeder waiting and
profiler overhead exclude claims about live capture capacity. Mac output is
`temp/obs-ingestion-profile-20261118-002.json`. No rebuild or code transfer is needed.

Corrected C candidate002 is built: executable SHA256
`2c42148a6b431a19fe690010b1cd66bc2eba08f51190153ff4cb3da5b71a08c8`,
source manifest`54f8c646fee89a97fd3e7271ca33bef6755d4180725405d0a555b921f6903136`.
Fresh exact inputs are prepared as
`temp/obs-pressure-handoff-candidate-20261118-002-inputs.json`, reusing runtime
7e69e6d5... and the same stage, enabling native handoff and no CPU overrides.
Run on the Mac, once only for this unused diagnostic ID:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-handoff-candidate-20261118-002-inputs.json
```

No additional code transfer, Python runtime build or service change is needed.
Native results remain pending; inspect full declared-work coverage as well as
ring/output errors and queue capacity before comparing to retained control001.

**Current checkpoint:** both native001 reports were inspected. The first async
candidate exhausts fixed request slots below its nominal byte capacity and stops
collection early. It is not qualified. A tiny-admission regression reproduced the
bug before replacing request slots with an actual byte ring. Old reports remain
unchanged. Run these focused checks on the Mac:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_collector_async_output.py \
  tests/ambit/test_filesystem_collector_batching.py
```

After passing checks and commit/push/pull, rebuild **only the C candidate**:

```bash
AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2 \
AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING=1 \
AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT=1 \
  ./scripts/prepare_filesystem_collector_v01.sh 20261118-handoff-candidate-002
```

Use its actual new hash in a fresh pressure request; do not reuse001. The shared
Python runtime7e69e6d5... and the retained synchronous control are unchanged and
do not need rebuilding. The native002 request is not prepared until the new hash
is reported. Preserve early-detach coverage failures, not just ring loss counts.
Doc44 records the exact native findings, reproduction and compiled checks.

Linux builds reported by the user are complete. Shared runtime SHA256 is
`7e69e6d508716e44b8082fd347e01b924c0026c775231438fc1e4d0258aa5826`.
Control collector SHA256 is
`c1aa40c4fe0578470ec693a8555e4f912670a7ddb8a219287d16185405768372`,
identical to the previous timing collector. Candidate collector SHA256 is
`febf31cd38642ed9607523885e3d06a27df38ae580adac65d39fc1fc06905bd5`.
Both report source manifest
`6fc8551b34f00bed846baf500570258f6d37fe490b99b3835df1ec13c8f2ee02`.
Fresh exact inputs are prepared locally as
`temp/obs-pressure-handoff-control-20261118-001-inputs.json` and
`temp/obs-pressure-handoff-candidate-20261118-001-inputs.json`. They retain the
same stage and4MiB BPF ring and select no CPU override; candidate alone selects
native handoff/zero downstream prefetch. Run sequentially, never concurrently:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-handoff-control-20261118-001-inputs.json

AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-handoff-candidate-20261118-001-inputs.json
```

Use either ID only if unused. Stop if the control fails orchestration and inspect
its retained files before proceeding. These request files use existing built
bytes; no additional build or Git transfer is needed to run the Mac wrapper.
Native comparison outcomes remain pending; build success is not a loss fix.

Current action supersedes the resize procedure below: keep the login guest at
its existing size and test the collector-to-recorder handoff first. No VM resize,
hyperthreading change or production sensor promotion is selected.

On the Mac run:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_collector_async_output.py \
  tests/ambit/test_filesystem_collector_batching.py \
  tests/ambit/test_filesystem_sensor_production_sources.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_observer_deferred_delivery.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

After passing checks and commit/push/pull, prepare one Python runtime and two
native variants from the same source on White Lion (fresh labels only):

```bash
./scripts/prepare_slurm_observer_v01.sh 20261118-native-handoff-001

AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2 \
AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING=1 \
AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT=0 \
  ./scripts/prepare_filesystem_collector_v01.sh 20261118-handoff-control-001

AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2 \
AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING=1 \
AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT=1 \
  ./scripts/prepare_filesystem_collector_v01.sh 20261118-handoff-candidate-001
```

Use actual resulting hashes; none is guessed here. The C-only script pins the
new native queue header as well as existing collector/runtime sources and records
the async compiler selection. Existing BPF remains pinned and unchanged.
Use the same new Python runtime in both pressure requests, with fresh IDs. For
the candidate alone set `observer_pressure_native_handoff: true`; this requires
an explicitly pinned collector and disables the downstream16MiB Python prefetch
queue. The control keeps that queue. Thus the candidate relocates a16MiB payload
budget ahead of the blocking handoff; allocator/stack overhead is separate.

Keep standard four-case pressure mode and the original unrestricted two-CPU
generator allowance: do not select either CPU-placement/capacity option. Actual
guest CPU availability must still be reported. Continuous transfer remains
enabled in the ordinary case; the existing deferred/ledger-hold controls retain
their diagnostic meaning. No installed collector, Slurm/SPANK/service setting
or workflow is changed by these private candidate runs. No deployment or
production qualification is inferred from the build or portable test result.

Inspect native queue admission/written bytes, overflow, bounded shutdown,
separate writer poll waits and the reader's zero-prefetch report as well as
native ring losses and archive closure. A smaller per-write elapsed time alone
is not a fix: async writes now return EAGAIN and waiting is counted in poll.
See doc44 for lifecycle/custody limits and actual local C checks. The Python
integration and native comparison remain pending user execution.

## Reviewed login CPU resize target; not yet executed — 2026-11-18

**Paused:** retained for reference, not the currently selected next action.

Cloud report002 identifies `white-lion-login` as server UUID
`80e48294-be51-47b9-ac3f-b170b48e39c5`, ACTIVE, with current
`compute-inhpc.medium` (2vCPUs/16384MiB). The available target is
`compute-inhpc.large`, flavor UUID`2c5e28e0-a4da-48d2-b461-dd814e37e4ec`,
4vCPUs/18432MiB. Disk, ephemeral and swap flavor values remain0; compute aggregate
properties match. Neither flavor lists a dedicated CPU or SMT policy. Exact
metadata and source digest are preserved in the fresh local
`temp/obs-cloud-20261118-002-resize-plan-v01.json`. Availability does not guarantee
quota/scheduling acceptance. No resize has been executed by this review.

Use the existing OpenStack dashboard resize operation on this exact login VM
with this exact target flavor. This uses provider VM management directly;
FlexCluster's login node entry has addresses but no CPU count to update. Check
current login sessions and workflows first: resize may restart the guest and
disconnect the bastion. Preserve cloud status/error messages and do not blindly
repeat a timed-out resize. Leave compute nodes, shared flavor definitions and
hyperthreading settings unchanged for this control. If explicit resize
confirmation is offered, verify guest reachability and CPU availability first;
provider auto-confirm policy has not been inspected.

After it is reachable, retain a fresh guest baseline:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_cpu_resource_diagnostic_v01.yml \
  -e observer_cpu_diagnostic_id=obs-cpu-20261118-002
```

Use this ID only if unused. Verify login CPU IDs0–3 are eligible and retain the
new boot/resource evidence before the prepared capacity comparison. A successful
cloud resize alone does not qualify CPU capacity or tracing behavior.

## Read cloud VM/flavor metadata through FlexCluster credentials — 2026-11-18

The unconfigured Mac OpenStack CLI reports a missing auth URL. Do not assume a
cloud login or copy passwords into commands. The fixed inventory already supplies
`openstack` from FlexCluster's storage credentials, or declares
`openstack_vault_file` for Ansible decryption. The read-only cloud inventory play
reuses this integration. Its OpenStack commands execute on the Mac, not White
Lion, and only call `server show` and `flavor list`. Authentication tasks are
redacted; the report exports only server ID/name/status/flavor and available
flavor metadata, never authentication inputs or unrelated server metadata.

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_cloud_cpu_inventory_ansible.py \
  tests/ambit/test_observer_pressure_cpu_placement.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py

AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_cloud_cpu_inventory_v01.yml \
  -e observer_cloud_id=obs-cloud-20261118-002 \
  --ask-vault-pass
```

The fresh Mac report is `temp/obs-cloud-20261118-002.json`; do not reuse the ID.
Attempt001 stopped at encrypted credential loading before any cloud command.
Local inspection confirms the configured file has an Ansible Vault header; the
initial invocation omitted a vault password source. The revised invocation
prompts for the existing vault password, not the White Lion sudo password.
No White Lion push/pull/build or remote SSH is needed. An encrypted vault may
require the existing vault authentication mechanism, e.g. `--ask-vault-pass`;
do not decrypt it into the repository or paste credentials into chat. The play
defaults to the actually installed Mac CLI at
`~/Library/Python/3.9/bin/openstack`; `observer_cloud_cli` can select another
installed CLI. The independent CLI does not require adding the OpenStack SDK to
FlexCluster's Ansible virtual environment. API calls have bounded task timeouts.
CLI server flavor metadata can be a legacy string or a newer mapping; preserve
either for review without inferring physical CPU ownership.

Review exact current/target flavor IDs, RAM/disk and CPU properties before a
resize. The check does not resize, shut down, confirm a migration, alter flavors,
or change FlexCluster configuration. No credentials or raw cloud response logs
should be committed. Portable rendering/identity guards are not cloud qualification;
the actual read and subsequent controlled resource change remain pending.

## Two-CPU generators with additional observer CPU availability — 2026-11-18

The next diagnostic mode requires four eligible guest CPU IDs. Prepared request
`temp/obs-pressure-capacity-20261118-001-inputs.json` reuses the604ab517... runtime
and c1aa40c4... collector, but keeps generators on CPUs0–1 in every cell. Ordinary
continuous recording shares CPUs0–1 in the two shared cells and uses CPUs2–3 in
the two split cells, in shared/split/split/shared order. No smaller-host fallback
is allowed. Artifact/runtime rebuilds and service changes are unnecessary.

Run the two pressure regression modules already listed below. The new capacity
fixtures reject overlapping/duplicate/reversed/ill-typed CPU masks, ambiguous
mode selection and a host with too few CPUs. A Linux-gated real child check covers
two-CPU owner/load affinity and restoration. Tests remain pending user execution.

**Do not use this request on the current two-vCPU login guest.** First identify
its actual OpenStack server/flavor and available four-vCPU flavors using the
user's already authenticated OpenStack terminal. Read-only inventory can be saved
in a fresh Mac directory:

```bash
cpu_review_dir=$(mktemp -d temp/obs-cloud-cpu.XXXXXX)
openstack server show white-lion-login -f json \
  -c id -c name -c status -c flavor > "$cpu_review_dir/server.json"
openstack flavor list --long -f json > "$cpu_review_dir/flavors.json"
printf '%s\n' "$cpu_review_dir"
```

Do not paste credentials into repository files. FlexCluster is configured in BYOD
mode: editing its Slurm CPU inventory does not resize these existing guests.
No resize command is selected until exact server/flavor identity, RAM/disk and
CPU policy are reviewed. Resizing can shut down/restart the login guest and
interrupt its connections, so confirm current sessions and retained observer
state before scheduling that change. Do not resize the compute set or edit shared
flavor properties as part of this diagnostic.

After resource preparation, confirm four eligible CPUs in the guest and retain a
fresh resource baseline, then run the pressure play with the capacity inputs:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-capacity-20261118-001-inputs.json
```

Use that diagnostic ID only if unused. This tests observer vCPU availability on
one larger guest, not dedicated physical cores, historical loss causality or
invariant arrival timing. Hypervisor scheduling and actual bursts remain visible
limitations of the control, not established causes of previous losses.

## Controlled diagnostic CPU placement after the five-host baseline — 2026-11-18

Run the regression checks on the Mac:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_pressure_cpu_placement.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py
```

The new module includes real child inheritance, restoration after an exception,
multithreaded-owner refusal, helper identity/affinity inspection and load bootstrap
checks gated to Linux. Run that module on White Lion after transferring the test
changes to exercise these checks; Mac skips do not establish Linux behavior.

Prepared fresh inputs: `temp/obs-pressure-cpu-20261118-001-inputs.json`. They bind
the existing604ab517... runtime and c1aa40c4... diagnostic collector, plus the
previously inspected stage. No sensor/runtime rebuild or service activation is
needed. The source-pinned driver comes directly from the Mac checkout.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-cpu-20261118-001-inputs.json
```

Use the ID only if unused. Existing local/remote destinations are refused. Four
ordinary segmented-storage cells run in shared/split/split/shared order. In all
cells the four owned generators may use CPU0 only. In shared cells the probe and
its collector/recording/delivery children inherit CPU0; in split cells they
inherit CPU1. The probe must start single-threaded and restores its prior affinity
after each cell, including errors. Actual owned-helper main-thread placement is
checked before/after load; generators set placement before entering the private
cgroup and retain actual affinity and start/end times. Root reports bind private
case manifests; raw loss and existing write/scheduler diagnostics remain explicit.

This tests placement at equal per-role logical CPU allowance, not extra capacity
or physical exclusivity. Shared cells deliberately create contention and are not
the earlier unrestricted baseline. Producer timing may change despite fixed
affinity; compare observed rates/durations, not only loss totals. The comparison
never sets affinity on an existing job, collector service or unrelated process,
and changes no priorities, quotas, Slurm settings or workflow launches.

## Read-only CPU/resource baseline after pressure012 — 2026-11-18

First run the portable diagnostic checks on the Mac:

```bash
.venv/bin/python -m pytest -q tests/ambit/test_observer_cpu_resource_diagnostic.py
```

Then inspect the login host and the four previously used workflow nodes together:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_cpu_resource_diagnostic_v01.yml \
  -e observer_cpu_diagnostic_id=obs-cpu-20261118-001
```

Use this ID only if unused. Five distinct Mac reports are written under
`temp/obs-cpu-20261118-001-HOST.json`; existing reports are refused. No White Lion
git pull, artifact build or deployment is needed: the Mac driver is passed as
literal Python source and checks its source digest before collecting data.

The bounded read-only check records guest CPU topology, probe affinity and all
visible ancestor cgroup-v2 CPU controls, plus two system CPU/pressure snapshots
separated by one second. Unsupported views and missing controls remain explicit.
It starts no workflow, collector or service and changes no resource settings.
Probe constraints are not historical or live collector constraints; the baseline
cannot explain an earlier loss by itself. Review these reports before selecting
a capacity comparison. Keep diagnostic load-generator CPU capacity fixed in that
comparison so extra observer capacity is not confounded with faster producers.

## Scheduler-counter interpretation correction after012 — 2026-11-18

No native rerun/build is needed to recover012's already preserved task counters.
The Mac diagnostic incorrectly treated the auxiliary `sched_schedstats` switch
as their gate. Corrected task-counter parsing/deltas retain unavailable states
for missing/unsupported/inactive data and keep knob state only as context. Run:

```bash
.venv/bin/python -m pytest -q tests/ambit/test_observer_ingestion_pressure_probe.py
```

The fresh derived `temp/obs-pressure-20261118-012-wait-review-v01.json` binds the
unchanged source report hash and kernel-source interpretation references; original
report labels/bytes and remote retained evidence are untouched. See doc44 for
measured output wait, collector/reader runnable wait and unmatched-window limits.
No sysctl, CPU allocation, service or workload setting has been changed.

## Direct collector wait measurement after011 — 2026-11-18

No further production fix is selected before measuring output and scheduling
waits. On the Mac run:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_filesystem_collector_batching.py \
  tests/ambit/test_filesystem_sensor_production_sources.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py
```

After commit/push/pull, build the diagnostic C candidate on White Lion:

```bash
AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2 \
AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING=1 \
  ./scripts/prepare_filesystem_collector_v01.sh 20261118-write-timing-001
```

Use its actual executable hash in a fresh pressure ID (planned012 if unused),
with the existing604ab517... runtime and installed BPF. No observer Python or
BPF rebuild, service restart or workload submission. The updated Mac driver is
copied and source-pinned by the existing pressure play. Build provenance records
the timing selection and full flags; the normal default is timing-disabled.

Inspect `collector_write_timing` separately from native source health. It includes
final drain, unlike readiness-to-load-exit helper counters. Elapsed-minus-CPU is
combined blocking/scheduling time, with explicit clock resolution and profiling
overhead; do not call it pure disk/pipe wait. Owned main-thread scheduler counters
are used only if already enabled and readable. Disabled/missing statistics remain
unavailable; the play never enables them. All metadata/raw evidence is retained,
and no timing report repairs or qualifies old missing events.


## Same-source optimized collector candidate after010 — 2026-11-18

Pressure010 did not establish delayed uploading as a fix. Keep the current
production storage design. Run the expanded collector regression on the Mac:

```bash
.venv/bin/python -m pytest -q tests/ambit/test_filesystem_collector_batching.py
```

It compiles/runs both O0 and O2 variants with actual file/pipe/error checks, plus
safe build-option rejection. After commit/push/pull, build on White Lion:

```bash
AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2 \
  ./scripts/prepare_filesystem_collector_v01.sh 20261118-output-batch-o2-001
```

Retain the new collector executable hash, source manifest and provenance.
No vmlinux/BPF or observer Python rebuild is required. Reuse the604ab517... Python
archive from `slurm-observer-20261118-delivery-isolation-001` and the unchanged
installed BPF in the next four-case pressure test. Choose a fresh ID (planned011
only if unused), override candidate C path/hash with this build's actual values,
and use the normal Mac wrapper with explicit login-only limit. Never guess the
new hash or reuse an attempted ID. This changes compilation only; collector
logic, buffers, CPU allocation, workload and storage policy stay fixed.


## Delivery-isolation comparison after pressure009 — 2026-11-18

Run on the Mac before committing/building:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_deferred_delivery.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

After the reviewed change is committed/pushed to `private` and pulled on White
Lion, build the fresh observer archive:

```bash
./scripts/prepare_slurm_observer_v01.sh 20261118-delivery-isolation-001
```

Reuse the already built/pinned C collector d2bd64f9... at
`build/filesystem-collector-20261118-output-batch-001/ambit-filesystem-collector-v01`.
There is no native sensor rebuild or installed service update. The observer build
also emits the unchanged notice-only plugin; it is not promoted for this test.
Use the printed **Python archive** SHA256 to construct new pressure inputs; never
substitute an earlier runtime hash. The play verifies the storage-owner source
inside that archive as well as the existing four recording/storage modules.

Run the standard pressure play from the Mac wrapper with explicit
`AMBIT_ANSIBLE_LIMIT=white-lion-login`, a fresh ID (planned010, only if unused),
the new Python archive/path/hash and the existing candidate C path/hash. The old
007 inputs may be read only as a template with explicit runtime/ID overrides.
Do not run older commands that still select the91b678e8... archive after this
storage-owner change: source validation must refuse it. Preserve attempted IDs.

The new report v0.2 has four cases. The deferred case must report zero delivery
workers during load, a pinned post-local-closure checkpoint and full subsequent
archive completion. Compare ordinary versus deferred native loss, queue peak/wait,
recording CPU and archive results; keep direct and injected-lock controls. Initial
headroom is two GiB on local and archive filesystems. Do not turn diagnostic
post-capture delivery into the production policy merely to obtain a clean test.


## Candidate-only filesystem output batching comparison — 2026-11-18

Run the portable checks on the Mac first:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_filesystem_collector_batching.py \
  tests/ambit/test_filesystem_sensor_production_sources.py \
  tests/ambit/test_collector_record_output_c.py \
  tests/ambit/test_observer_ingestion_pressure_probe.py
```

After committing/pushing the reviewed change to `private` and pulling it on
White Lion, build only the userspace collector on the login node:

```bash
./scripts/prepare_filesystem_collector_v01.sh 20261118-output-batch-001
```

This requires no sudo or vmlinux header. It keeps the existing full sensor's C
compiler flags, does not build BPF, and refuses an existing destination. Retain
the printed collector hash and provenance. This experiment isolates batching;
do not add optimization flags or change host CPU allocation at the same time.

For the native comparison, use the existing Python archive91b678e8... and pinned
installed BPF from the retained stage. On the Mac, paste the **collector executable**
SHA256 from the build output when `read` waits for input, then run:

```bash
read -r observer_candidate_sha256
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-20261118-007-inputs.json \
  -e observer_pressure_id=obs-pressure-20261118-008 \
  -e observer_pressure_collector=/nfshome/user_srishti/Ambit/Ambit/build/filesystem-collector-20261118-output-batch-001/ambit-filesystem-collector-v01 \
  -e "observer_pressure_collector_sha256=$observer_candidate_sha256"
```

The007 input file is read as a template only; the explicit008 override selects
fresh local, remote and archive outputs. Never repeat008 after any attempted run;
choose another unused ID if needed. The play copies the optional candidate into
fresh root-owned private inputs, verifies its hash and executable state, verifies
the original installed release/profile, then derives a separate private profile
used for all three cases. Installed collectors and services are untouched. Case
profiles, native provenance, report collector/BPF hashes and sealed manifests
bind the selected artifact. There is no observer Python rebuild for this change.

Inspect all100000-attempt counts, native reservation losses, actual collector
write calls, CPU snapshots, reader queue/waits, helper closure and archive counts.
Record preservation/clean closure are required separately from a reduction in
loss. Single burst trials vary; promising results require repeat comparisons
before promotion. Neither probe completion nor reduced loss establishes complete
workflow observation or recovers old missing events. See doc44 for limits.

## Private native ingestion-pressure diagnostic — 2026-11-18

Pressure006 still loses native events while its downstream queues stay below
capacity. The next check adds only diagnostic-owned CPU/I/O snapshots and load
CPU witnesses. Run its portable checks:

```bash
.venv/bin/python -m pytest -q tests/ambit/test_observer_ingestion_pressure_probe.py
```

Then reuse the existing runtime without another build or source transfer:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-20261118-007-inputs.json
```

The corrected driver is copied directly from the Mac. Only its own child handles
are inspected; counters span readiness to load exit, not final drain/closure.
Missing counters stay unavailable. This is not an additional observation sensor,
workflow capacity qualification or source of job membership.

The offline profile completed with byte-exact100000-record replay and identifies
repeated fixed-record processing. The aligned-block candidate preserves existing
record framing; before a fresh observer Python build, run:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_fixed_block_storage.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_observer_segment_publication.py \
  tests/ambit/test_observer_collector_stream.py \
  tests/ambit/test_observer_ingestion_pressure.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

The user reports all eight modules pass. Next compare a fresh same-recipe native pressure
run, retaining native artifact, buffer, load and publication settings. Offline
replay timing is not a native capacity qualification.

Pressure005 establishes background publication overlap but still loses records.
The next diagnostic reuses the saved clean direct-file stream and the existing
runtime; it starts no collector or workload and changes no service. From the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/obs-ingestion-profile-20261118-001.yml
```

It runs ordinary and profiled offline recording passes into fresh derived
spools, checks complete input/output native-byte digests and saves
`temp/obs-ingestion-profile-20261118-001.json`. No archive worker runs; the
64KiB feeder may wait, unlike a live kernel event source. Use its function/CPU
times diagnostically, never as live throughput or scientific measurements. The
profiling implementation is source-pinned by the play and the runtime remains
`465ed2ac33a2cb4c4ae32ea635375e2ea5204ba185124e49945527359770bc8e`.
Two GiB local headroom and fresh output names are required. Preserve any failed
attempt; do not repeat its ID.

Pressure004 confirms batching but remains incomplete. The user reports all eight
portable modules below pass for the background-local-publication candidate.
These are its required checks before a fresh Python build:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_segment_publication.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_observer_ingestion_pressure.py \
  tests/ambit/test_observer_collector_stream.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_observer_stream_bootstrap.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

Then repeat the same native pressure recipe with a fresh ID and runtime hash.
The candidate changes Python local publication scheduling only; existing native
collector/BPF binaries are reused and no observer service is activated. Inspect
publication mode, queue bound/wait and ingestion duration separately from EOF
close/background seal durations. A diagnostic can complete with native losses;
that is not admission of a loss-free operating point.

Pressure002 completed: see doc44 for its counters and timing evidence. A bounded
read-ahead/batched-write correction is now implemented and the user reports all
seven portable modules below pass. Native improvement is not yet verified.
These are the checks required before building its fresh observer Python archive:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_pipe_buffer.py \
  tests/ambit/test_observer_ingestion_pressure.py \
  tests/ambit/test_observer_collector_stream.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

The native pressure play now verifies the pipe-buffer and recording-owner
sources in addition to collector-stream/segment-writer sources. A historical
runtime will therefore be refused before testing. Use a fresh build label and
diagnostic ID; keep all case recipes and selected native artifacts unchanged.
This is a new Python ingestion candidate, not a deployed production release.

Attempt001 failed before recording/load because the driver omitted the cgroup
helper's required option. The corrected driver reuses the established system
interface. Run its new probe tests, then use fresh ID
`obs-pressure-20261118-002` and local inputs
`temp/obs-pressure-20261118-002-inputs.json`. The existing runtime digest
`d00cfa1e2276b39bdde82041fc94eef8b24529dccb67c6a5ddd6cd19e5bbb220`
is unchanged. Only the Mac-staged driver changed; do not rebuild or activate a
release. The example001 commands below describe the original procedure; do not
repeat that attempted ID.

The paired session002 has stopped; do not reactivate it or submit another pair
to diagnose its missing events. The new administrative
`observer_ingestion_pressure_v01.yml` procedure tests only the filesystem
collector/storage path on login, using fresh private diagnostic cgroups. It does
not install hooks, edit services, run MPI, call Slurm or change any workflow's
launch environment. Only its own test children/collectors/storage helpers may
be stopped during cleanup. Temporary cgroups are removed only by nonrecursive
`rmdir` after owned children exit; evidence remains.

Before a native build, run the new probe's portable checks on the Mac:

```bash
.venv/bin/python -m pytest -q tests/ambit/test_observer_ingestion_pressure_probe.py
```

The user reports the pressure/collector/storage/reader and newly added probe
checks pass. The probe checks verify request
refusal, explicit diagnostic/loss semantics, actual worker execution and sealed
case manifests; their regular-file cgroup stand-in is not Linux qualification.
After testing and source transfer through the private Git remote, build on
White Lion using a fresh label:

```bash
./scripts/prepare_slurm_observer_v01.sh 20261118-ingestion-pressure-001
```

This rebuilds the observer archive with the pressure timings. Existing native
sensor/BPF artifacts are reused. No release staging, hook activation or persistent
service restart is needed for this diagnostic. If the build label already exists,
use a new label; never replace its contents.

Create a fresh local inputs JSON containing:

- `observer_pressure_id`: `obs-pressure-20261118-001` (or a fresh ID).
- `observer_pressure_stage_id`: `obs-stage-20261118-cont-002`.
- `observer_pressure_runtime`: the exact newly built
  `/nfshome/user_srishti/Ambit/Ambit/build/slurm-observer-<label>/ambit-slurm-observer-v01.pyz`.
- `observer_pressure_runtime_sha256`: the actual build output's archive digest.

Do not substitute an earlier runtime hash or invent one. The play verifies the
two reviewed timing source files inside the archive before starting any test.
It copies as the NFS owning user into fresh root-owned input custody, verifies
all inputs and the retained installed source profile, and requires at least2GiB
free on local and archive filesystems before creating the test scope.

Run from the Mac through the documented wrapper:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/observer_ingestion_pressure_v01.yml \
  -e @temp/obs-pressure-20261118-001-inputs.json
```

Each of three cases uses four private load children with25000 read-only opens
each against its own fixed fixture: direct native file output; current segmented
recording/delivery; and segmented recording with a one-second write transaction
held in **that test's own ledger**. This last case is an injected positive
pressure control, not an alteration to an existing observer or workflow. All
cases keep the selected4MiB kernel ring and existing native sensor binaries.
Each retains original collector counters, independent load counts, runtime
provenance and a sealed case manifest. The segmented cases additionally retain
reader/seal/sync/enqueue timings and archived source receipts.

The Mac receives `temp/<probe-id>-white-lion-login.json`. A completed diagnostic
may report native loss; it explicitly does not qualify a workflow or establish
the historical loss cause. Compare native counts and stage timings, and check
`expected_operations_accounted` before interpreting any throughput difference.
A case that cannot finish its owned load, collectors or archive publication
fails the procedure. Preserve its ID and evidence; do not repeat it.

Session `obs-live-20261118-002` is active on all14 selected hosts using
`obs-stage-20261118-cont-002`. Before paired preparation, the workflow archive
must include the storage-aware `controller_profiles_from_release` compatibility
check. It rebuilds the exact declared storage/buffer recipe rather than assuming
legacy v0.1. Run `test_paired_passive_generation.py` and
`test_lammps_paired_diagnostic.py` before building a fresh production-seven-channel
archive. This changes no workflow inputs/choices and requires no observer rebuild
or restart. Both policies will use identical fresh workload/interface inputs.

## Session001 storage startup correction — 2026-11-18

Preserve failed `obs-live-20261118-001`. The retained node13 helper log identifies
a creation/recovery race on a new stream owner lock. The shared storage protocol
and observer-owned helper readiness are corrected; failed worker exits now
prevent a complete closure claim. Before rebuilding the Python observer bundle:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_stream_bootstrap.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_session.py
```

The user reports all five test modules pass. A fresh Python runtime/stage/session is required;
all native C/BPF collectors remain usable. Transfer the updated Mac-side session
driver too: its exact child-command verifier now admits the existing delivery
readiness flag. Older commands remain supported. Repeat activation only after
tests and staging, with the previous selected stage002/session004 explicitly
bound and the scheduler queue empty; do not reuse the failed session.

The14-host continuous candidate `obs-stage-20261118-cont-001` is staged
inactive with explicit4MiB buffers and runtime `a15743d2c01d212c94ecf15737da3338dc95b49eeb4f7aba8a448974c6696bc6`.
Before selecting it, run `tests/ambit/test_slurm_observer_session.py`: the Mac
activation wrapper now admits both supported release formats and gives the
continuous ready command its full declared startup allowance plus30s. The
Python driver/staged runtime are unchanged; no rebuild is needed. Fresh
`obs-live-20261118-001` inputs explicitly bind previous stage
`obs-stage-20261117-002` and selected session `obs-live-20261117-004`.
Activation must still pass exact previous-stack checks and an empty queue.

## Continuous4MiB release selection after scoped calibration — 2026-11-18

All four retained `obs-fs4m-replay-20261118-001` reports passed process and
known-file controls with clean source replay. Preserve the original failed
qualification and these separate successful derived reports together.

For candidate release staging, set both the explicit eight-field
`observer_release_storage_policy` and
`observer_release_filesystem_ring_capacity_bytes: 4194304`. The latter becomes
part of the release identity and capture profile; omitting it retains256KiB.
Staging still does not select the hook or start collectors. Run these new
deployment checks before building the updated Python observer bundle:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_slurm_observer_continuous_release.py \
  tests/ambit/test_slurm_observer_continuous_stage_ansible.py \
  tests/ambit/test_slurm_observer_release.py
```

The user reports all three test modules pass. The new bundle is needed for the release command/verification
option; no C/BPF build or new calibration job is needed for this deployment
serialization change. Actual staging still requires fresh IDs and exact pins.

For retained `obsh-20261118-fs4m-001`, all six-source capture/transport/health
checks passed, but the independent known-file audit rejected4MiB using an old
constant. The administrative driver now checks the explicitly selected capacity.
Run `test_slurm_observer_native_qualification.py` and
`test_observer_archived_native_calibration.py` before replaying the retained
records with that corrected verifier under a new derived-output name. No native
collector, BPF object or observer runtime rebuild is needed for this Mac-side
driver change. Do not rerun the original qualification ID or edit its outputs.

## Filesystem buffer candidate calibration — 2026-11-18

Continuous native qualification may explicitly set
`observer_control_continuous_profile.filesystem_ring_capacity_bytes=4194304`.
Without the field the existing256KiB setting remains selected. Use a fresh
qualification/spool/archive ID. The collector command, context and provenance
must agree, and every loss counter must still be checked. This requires a fresh
`prepare_slurm_observer_v01.sh` runtime build after transferring the Python
changes; all current native C/BPF builds remain usable, including the corrected
successful-exec collector. This candidate does not change installed selection.
The existing release recipe still emits the original absent-field operating
point; any later production admission must explicitly bind the calibrated choice.

Before a new native attempt, run:

```bash
.venv/bin/python -m pytest -q \
  tests/ambit/test_observer_filesystem_buffer.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_capture.py \
  tests/ambit/test_filesystem_channel_runtime.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_observer_archived_native_calibration.py
```

The user reports these six test modules pass. The larger capacity remains a hypothesis to test, not
proof that the downstream drain rate is sufficient or that all loss was startup
loss. No activity is filtered and no workload launch/readiness gate is added.

Native attempt `obsh-20261117-cont-002` is retained after successful-exec
startup failure before allocation. After the context pipe-sync regressions pass,
transfer the corrected source and rebuild only `prepare_trusted_successful_exec_v01.sh`
under a fresh label. Keep the other five `continuous-20261117-224741` builds.
Bind the new successful-exec binary/provenance hashes explicitly in a fresh
qualification input; never reuse attempt002 or overwrite its evidence. The
successful-exec BPF source is unchanged. Native confirmation is pending.

Continuous native calibration profiles use a YAML literal block containing the
canonical JSON expression and a physical final newline. Do not append an escaped
newline inside the template expression: the first native attempt retained those
two literal characters and the decoder refused it before allocation. Preserve
`obsh-20261117-cont-001`; after the regression passes, select a fresh test ID
and fresh spool/archive paths. This Mac-side correction needs no collector rebuild.

## Real-sensor archive calibration connection — 2026-11-17

The existing `slurm_observer_native_qualification_v01.yml` and its administrative
driver now have a separate explicit continuous candidate route. Before native
build/deployment, run these new/affected portable checks:

```bash
python3 -m pytest -q --tb=long \
  tests/ambit/test_observer_archived_native_calibration.py \
  tests/ambit/test_slurm_observer_native_qualification.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_observer_capture_replay.py
```

These tests have not run. No new source has been installed or selected. The new
route requires a freshly built/staged complete runtime and all six pipe-capable
collector binaries at immutable root paths; raw source build provenance and every
actual hash remain required. Existing observation-only SPANK binary/BPF objects
can retain their exact pins only if actual bytes are unchanged.

Set `observer_control_continuous_profile` to the complete canonical v0.4 profile
for that host. Keep `observer_capture_passive=true`; no separate filesystem or
network producer overrides may be mixed in this mode. Declare the global existing
capture cgroup `/sys/fs/cgroup`, White Lion cluster, maximum_seconds<=360,
readiness/stop timeouts<=15, delivery grace<=30, worker stop<=5 and workers<=4.
Use a fresh obsh qualification ID. Spool must be
`/var/lib/ambit/storage-qualification/<ID>-spool`; archive must be
`/nfshome/<ID>/<actual-host>`. The existing protected local parent must be present;
the driver creates/verifies the shared private archive parent but refuses either
per-host test storage leaf if it already exists. Native assets/profiles remain
read-only and source-pinned; stage a candidate rather than selecting it globally.

The exact reviewed original plugstack hash must be supplied through the existing
`observer_control_legacy_sha256` variable. For the current optional stack this is
the inspected activation hash, not the historical default. The driver validates
the exact canonical AMBIT-only notice configuration and refuses additional site
hooks even if a caller supplies their hash. The existing exclusive-node/explicit
native-controls selection, ownership checks and exact rollback remain mandatory.

Archive reconstruction uses a fresh root-local output, bound source/replay pins
and a separate source-health report. Independent native process/exec lifetimes,
file-open resource/outcome controls and selected network/DNS witness checks remain
necessary. Clean transfer or source health cannot substitute for those controls.
Observer service setup/shutdown includes declared readers and delivery actors;
these are calibration bounds, not workflow execution limits. Unsupported v0.4
native failure-cell combinations are refused; legacy fault paths are unchanged.

No ready-to-run native extra-vars file is supplied yet: actual collector build
hashes and reviewed current baseline are still required. After local checks,
prepare those real inputs and run the scoped clean cells, then return to paired
workflow observation. Do not count the implemented route as native-qualified.

## Two-client shared-object archive gate — 2026-11-17

The previous14-host probe gave each host distinct source objects. The new
`slurm_observer_archive_crossclient_v01.yml` checks the same object from login
and node4 using the already pinned runtime002 on each. It creates a fresh tiny
private NFS namespace; no rebuild, selected release or workflow job is involved.

Login holds the actual per-object publication lock and exposes a verified control
marker. Node4 must observe BlockingIOError from the real publisher before it
releases the holder. After collection of that owned holder process, node4 must
publish identical bytes idempotently and refuse conflicting bytes. Login rereads
both originals and checks final owner/mode/single-link custody. The linear play
preserves phase outputs and source-program/runtime hashes before asserting the gate.
It submits no job, changes no service and retains the whole test namespace.

First run the portable calibration checks (new and not yet executed):

```bash
python3 -m pytest -q --tb=long \
  tests/ambit/test_observer_crossclient_qualification.py
```

They execute the actual YAML program against the complete runtime and real
subprocesses. A deliberately disabled-lock case must refuse qualification. Local
processes do not establish cross-client NFS behavior.

After they pass, run on the Mac:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT='white-lion-login:white-lion-node4' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_archive_crossclient_v01.yml \
  -e observer_crossclient_id=obs-cross-20261117-001
```

Inspect `temp/obs-cross-20261117-001.json` and each phase's rc/stdout before
advancing. Never reuse an attempted ID. This qualifies only the exercised
login/node4 same-object lock/idempotence/conflict/cache-readback case. It is not
a power-loss, sustained-rate, all-client-pairs or native sensor coverage claim.
Representative capture capacity/overhead checks belong to the existing native
capture/workflow gates, not a new general storage benchmark project.

## NFS diagnostic result and archive-only correction — 2026-11-17

Diagnostic001 establishes local publication succeeds but the archive operation
returns errno22. The corrected runtime was used; this is not an old-build or
disk-capacity diagnosis. The failed probe is retained and must not be retried.

Archive metadata now has its own conditional publication protocol: no replacing
rename, and recovery removes only a recognized same-inode staging alias after
exact expected-byte and custody checks under its object lock. Local publication
continues to use exclusive atomic rename. See document44 for the full contract
and remaining NFS link/locking/cache/durability admission requirements.

Before preparing a fresh native runtime/ID, run:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_archive_publication.py \
  tests/ambit/test_observer_storage_probe.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_observer_capture_replay.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

These new checks have not run. The previous native runtime001 does not contain
this correction; after passing tests, build a fresh002 output and probe ID, never
overwrite or reuse001. Worker reports now preserve original error detail and errno
to avoid another generic timeout hiding the backend failure.

## Failed backend probe001: exact diagnostic — 2026-11-17

All14 receipts report a first-acknowledgement timeout; they do not expose the
underlying archive error. Do not rerun that ID or infer the cause. The following
login-only procedure loads its retained runtime pin, reads worker reports/queue
state, and tests the same metadata-publication function on two fresh tiny files:
one local and one under the actual archive parent. It changes no existing files,
services or jobs and requires no runtime rebuild or Git push/pull.

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_storage_probe_diagnostic_v01.yml \
  -e observer_storage_failed_probe_id=obs-store-20261117-001 \
  -e observer_storage_diag_id=obs-store-diag-20261117-001
```

Inspect `temp/obs-store-diag-20261117-001.json`, particularly workers, queue and
fresh_publication_tests. This diagnostic is prepared but has not run. Its result
cannot by itself qualify storage throughput, durability or native sensor coverage.

## Isolated native storage probe prepared — 2026-11-17

The user reports reconstructed-file, source-health, archive replay and bootstrap
tests pass. `slurm_observer_storage_probe_v01.yml` prepares the next scoped test
using a fresh complete Python archive copied from the Mac. It needs no new native
collectors, selected release or workflow job.

The probe creates fresh host-scoped namespaces under an explicitly selected
archive parent and `/var/lib/ambit/storage-qualification`. It uses the actual
queue/archive code, two delivery workers and six synthetic streams. After a real
acknowledgement it kills one owned worker, starts a replacement and continues
writing. It requires exact archive-only bytes/count/order after acknowledged local
raw removal. Equal payloads and repeated occurrences must remain distinct.
Local and archive test evidence is retained.

Run portable checks first; these new probe tests have not run:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_storage_probe.py \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

After those pass, build the test runtime **on the Mac** with a fresh output:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
python3 -m src.ambit.slurm_observer_zipapp \
  --repository-root /Users/di54nuv/CodeBase/Container_Vulner \
  --output /Users/di54nuv/CodeBase/Container_Vulner/temp/observer-storage-probe-20261117-001.pyz
```

Example actual-backend probe, also **on the Mac**, using `/nfshome` as an explicit
candidate parent, not an admitted archive. Its protected parent must exist.
No export, mount or existing permission is changed. Root-mapping/access failures
are failed admission results, not reasons to fall back to unsafe ancestry.

```bash
probe_runtime=/Users/di54nuv/CodeBase/Container_Vulner/temp/observer-storage-probe-20261117-001.pyz
probe_runtime_sha256=$(shasum -a 256 "$probe_runtime" | awk '{print $1}')
AMBIT_ANSIBLE_LIMIT='white-lion-login:white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7:white-lion-node8:white-lion-node9:white-lion-node10:white-lion-node11:white-lion-node12:white-lion-node13:white-lion-node14:white-lion-node15:white-lion-node16' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_storage_probe_v01.yml \
  -e observer_storage_probe_id=obs-store-20261117-001 \
  -e "observer_storage_probe_runtime=$probe_runtime" \
  -e "observer_storage_probe_runtime_sha256=$probe_runtime_sha256" \
  -e observer_storage_probe_archive_parent=/nfshome
```

Mac receipts retain runtime pins, stdout/stderr and return codes, including
execution/access failures. Never reuse an attempted ID. Inspect reports before
advancing. A pass establishes only this finite synthetic storage exercise, not
cross-client lock contention, sustained delivery, power-loss durability, native
source coverage or ordinary workload independence. The worker kill occurs after
an observed acknowledgement; it does not prove every crash window.

## Archived source audit connection — 2026-11-17

The user reports the native source-health regressions pass. The reconstructed-file
audit now verifies sealed inventory, manifest pins, member hashes and transport
counts, then reuses those native semantic checks. It writes one fresh immutable
JSON report outside the input tree. A report can describe incomplete or invalid
sources; command completion is not a clean-source or workflow-quality claim.

`slurm_observer_archive_replay_v01.yml` now runs this separate audit after byte
reconstruction, using the same verified staged runtime and capture pin. Its Mac
receipt includes native_source_audit and source_health_report. Inspect
native_source_audit.all_sources_replayed and all_sources_clean independently from
the byte replay's verification. The runtime must contain the new audit module;
no installed White Lion generation has changed yet.

Run the new/affected portable checks:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_observer_capture_replay.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

These new file/CLI checks have not run. The native validators still materialize
individual source streams in memory; plan analysis memory separately from storage
capacity. Verification hashes files in chunks and does not impose a cumulative
recording cutoff. See document44's qualification sequence before selecting v0.4.

## Archived byte replay and continuous release wiring: local checks — 2026-11-17

User reports the corrected capture tests pass. Archive reconstruction, policy-bound
release v0.2 and session-driver wiring are implemented locally. The operator now
requires the atomic final-ready checkpoint for v0.4, validates live helper actors
and budgets their shutdown. Legacy release v0.1 generation remains unchanged.
New source closure pins permit delayed archive completion without raw edits.
Run these new/affected tests before preparing another selected generation:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_capture_replay.py \
  tests/ambit/test_slurm_observer_continuous_release.py \
  tests/ambit/test_slurm_observer_continuous_stage_ansible.py \
  tests/ambit/test_slurm_observer_release.py \
  tests/ambit/test_slurm_observer_session.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

These tests have not run. YAML parsing/action checks and diff checks pass. No
White Lion service, selected stack or original evidence changed. Archived native
semantic-audit/qualification integration and actual backend admission remain open.
The storage preflight establishes capacity/access observations only, not write,
locking, fsync, throughput or trusted backend custody.

To stage a continuous candidate, supply `observer_release_storage_policy` as the
closed document44 storage object in the operator's extra-vars file. The existing
staging play then requires process/success collectors in the explicit overrides,
in addition to all filesystem/network pairs and complete runtime. Only unchanged
process/success BPFs and cgroup probe retain their exact inventoried source pins.
The root-local policy file is hashed before runtime execution; it changes release
identity. Omit the policy only when intentionally staging legacy v0.3 behavior.
Staging alone never selects a release or starts collection/work.

`slurm_observer_archive_replay_v01.yml` is a separate derived-output operation,
not the read-only session diagnostic. It requires explicit fresh session, staged
release and replay IDs (`observer_archive_session_id`, `observer_archive_stage_id`,
`observer_archive_replay_id`) plus a pre-provisioned, protected
`observer_archive_analysis_parent` with planned capacity. Run through the documented
White Lion wrapper with the explicit login/nodes4–16 limit. It verifies the pinned
runtime/staged profile, source host and sealed source manifest, reconstructs bytes
under a new private name and saves Mac receipts. Missing archive directories are
refused rather than created by the replay reader. It never edits source data,
restarts services, submits jobs or declares sensor/native/task quality.

### Archive worker shutdown and recovery

The supervisor requests shutdown from all owned archive workers before waiting
on a shared deadline. A worker finishes its current operation, takes no further
archive work after seeing the request, and writes a shutdown acknowledgement.
A forced stop or missing acknowledgement remains an error in the sealed capture.

For a sealed capture whose only error is delivery-worker shutdown, a staged
runtime that supports recovery accepts
`-e '{"observer_archive_recover_delivery_shutdown":true}'` on the archive replay
playbook. Replay verifies that every reader and collector closed, every archived
segment and terminal matches its pinned source, and the restored record and byte
totals match. The independent native audit runs on the derived files and retains
the original lifecycle status. Missing or damaged segments and other capture
errors still fail the relevant checks. The default play remains strict.

The off-paper node4 check uses a separate copy of the source-bound runtime.
Build the runtime if the artifact is absent. Use a fresh receipt ID on each replay. The
play checks available storage before writing its private scratch directory.

```bash
python -B -m src.ambit.slurm_observer_zipapp --repository-root . \
  --output temp/trajectory-combined-20261125/candidate-v2.pyz
AMBIT_ANSIBLE_LIMIT=white-lion-node4 ./deploy/ansible/run_white_lion_ansible.sh \
  temp/trajectory-combined-20261125/qualify-delivery-shutdown.yml \
  -e delivery_shutdown_qualification_id=repeat1
```

## Continuous capture integration: local checks before deployment — 2026-11-17

The v0.4 capture owner connects the existing optional native output mode to
isolated readers and background transfer processes. Old v0.3 remains selected
on White Lion; no installed service or workflow changed. Storage/worker tests
passed according to the user. New source-binding/lifecycle tests are pending:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_recording_worker.py \
  tests/ambit/test_slurm_observer_continuous_capture.py \
  tests/ambit/test_slurm_observer_capture.py \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_slurm_observer_zipapp.py
```

These tests use real subprocesses/pipes/files and explicitly synthetic sensor
fixtures. They do not qualify kernel evidence or White Lion filesystem durability.
Do not build/deploy v0.4 solely from a local pass: release/session driver and
archived semantic replay integration remain to be completed. Operator archive
provisioning/custody/native write/locking/fsync admission precedes any new selected
capture generation. The capacity preflight was read-only and establishes none of
those backend guarantees. Pending data survive bounded worker shutdown; no
workload, job, step or cgroup is signalled by this storage path.

## Segmented storage foundation: portable and capacity checks — 2026-11-17

Follow [document44](44_continuous_observation_storage.md). The shared Python
writer/delivery/retention/replay foundation is implemented; the user reports its
tests and the production zipapp tests passed. The read-only storage preflight001
also passed; its14 reports have been inspected. Do not rerun that diagnostic ID.
It is not connected to the installed collectors and does not remove their cap.
The user reports pipe-ingestion and C transport/process/cleanup tests passed.
The independent delivery worker is now implemented, with tests not yet run.
Run on the Mac:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_observer_delivery_worker.py \
  tests/ambit/test_observer_collector_stream.py \
  tests/ambit/test_observer_segment_storage.py \
  tests/ambit/test_production_seven_channel_zipapp.py
```

Actual storage must be inspected before selecting spool/archive locations. This
read-only play reads mounts, available space, ownership and closed live004 source
sizes. It performs no cleanup, service change, new capture or workflow submission:

```bash
observer_hosts=$(printf 'white-lion-node%s,' {4..16})
AMBIT_ANSIBLE_LIMIT="white-lion-login,${observer_hosts%,}" \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_storage_preflight_v01.yml \
  > temp/obs-storage-20261117-001.log 2>&1
storage_rc=$?
printf 'storage_rc=%s\n' "$storage_rc"
```

Use the fresh diagnostic ID once. The source data remain unmodified. Access and
space observations alone do not qualify a writable/durable archive destination.
The per-host SQLite ledger stays on a protected local filesystem; it is not a
shared MPI/job database. Capture-owner wiring of the native output/readers and
timer ticks, supervised delivery-worker units and storage-policy/profile
compatibility are the next implementation.
Do not rebuild/select an observer generation or repeat paired workflows solely
because these library tests pass.

## Passive paired workflow preparation and once-only release — 2026-11-17

The retired `lammps_paired_diagnostic_v01.yml` remains disabled. Its replacement
`lammps_paired_diagnostic_v02.yml` prepares only: it verifies the exact selected
optional observer release on login/nodes4–16, stages identical workload/interface
inputs, creates fresh role-specific result/authoring directories, records intent
metadata, builds existing controller profiles from the reviewed release, and
checks the receiver/status routes. It submits no jobs. NFS inspection and writes
use root-owned runuser commands as the owning user, avoiding Ansible temporary
ACL escalation. No node upgrade or image/launcher change is part of this step.

Required preparation inputs are `ambit_pair_id`, `ambit_pair_runtime`,
`ambit_pair_runtime_sha256`, `ambit_pair_provenance_sha256`,
`ambit_pair_observer_stage_id`, `ambit_pair_model_id`, and
`ambit_pair_api_key_file`. The model identifier/key path are explicit inputs;
the key contents are never copied into configuration. Use a fresh pair ID and
new production archive containing `controller_profiles_from_release`. The
current stage002 observer bundle itself needs no rebuild for this adapter change.

After preparation, read and hash the fetched `configuration.json`. Activate a
fresh operator session for the same reviewed release with the existing activation
play. `lammps_paired_run_v02.yml` then requires the pair ID, exact configuration
and runtime SHA-256, `ambit_pair_observer_stage_id`,
`ambit_pair_observer_session_id`, and `ambit_pair_run_approved=true`. It verifies
the fourteen actual activated drivers and prearmed owners once before release,
retains session references as intent (not proof of workflow membership), and
starts both prepared policies once. No submission retry is permitted after an
uncertain response. Its always block stops only owned observers and retains
small outcomes independently of task success or capture quality. It does not
cancel remote jobs; their actual completion must be inspected independently.

Run both plays only through `run_white_lion_ansible.sh`, with explicit login and
nodes4–16 limits. No AMBIT registration executable, native authorization selector
or permission-gated executable collector belongs to this new path. Prompts,
tool capabilities, task/checker and worker isolation stay as declared by the
existing paired adapter. Whole-trial contamination checks, native attribution,
task utility and source replay must be audited; these plays do not qualify them.
The known node11 unsupported-type observation remains retained, not waived.

Portable verification (user-run):

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_paired_passive_generation.py \
  tests/ambit/test_lammps_paired_passive_ansible.py \
  tests/ambit/test_lammps_paired_diagnostic.py \
  tests/ambit/test_workflow_passive_submission.py \
  tests/ambit/test_production_seven_channel_zipapp.py
```

YAML parsing passed locally; the user reports the five regression modules pass.
Native preparation/release have not yet run. Build the updated production runtime
on White Lion with a fresh label after committing/pushing to private and pulling
that commit. Keep build, preparation, orchestration, scientific utility and
observation quality as separate outcomes.

## Reviewed passive release upgrade after stage002 — 2026-11-17

All fourteen stage002 manifests/profile recipes have been checked. The operator
driver now supports an explicitly reviewed previous passive release, in addition
to initial/same-release setup. It verifies the root-local previous runtime and
whole manifest, requires exact selected previous optional bytes, saves that
manifest as provenance and retains exact original bytes for rollback. The play
requires matching successful prior activation receipts. It never accepts an
arbitrary current-stack hash or silently overwrites an administrator change.

First run `tests/ambit/test_slurm_observer_session.py`. No new archive/native build
or git pull is required for the driver, which is staged directly from the Mac.
Prepared `temp/obs-live-20261117-003-inputs.json` selects stage002 and pins the
reviewed previous stage001/live002 records. After those tests pass, run on the Mac:

```bash
observer_hosts=$(printf 'white-lion-node%s,' {4..16})
AMBIT_ANSIBLE_LIMIT="white-lion-login,${observer_hosts%,}" \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_session_activate_v01.yml \
  -e @temp/obs-live-20261117-003-inputs.json \
  > temp/obs-live-20261117-003.log 2>&1
activation_rc=$?
printf 'activation_rc=%s\n' "$activation_rc"
```

This starts bounded administrator-owned observers and selects the new optional
hook on the fourteen reviewed hosts; it submits no workflow. The play requires
an empty queue and refuses fresh-ID reuse or a conflicting receiver. Native
owner readiness must pass on every host before selection; failures trigger owned
rollback and retained diagnostics. This upgrade passed on all fourteen hosts;
obs-live-20261117-003 receipts were independently checked against both releases
and the exact driver. Installed continuation control is next. Activation does
not establish clean source evidence or full workflow qualification.

## Stage the matching observer release without selecting it — 2026-11-17

The new observer runtime is
`7a1c65e0441d36335140e17f5a95d05743b8b3d7c15ba9fb97fc595126a93206`;
optional plugin remains2f497288…51f8. Fresh private Mac inputs
`temp/obs-stage-20261117-002-inputs.json` bind all ten overrides, including the
qualified network-completion native generation. Filesystem/DNS pairs and retained
process/success/probe sources follow the existing operator procedure. Fourteen
saved preflight receipts exist and their host/review bindings have been checked;
the play independently rehashes every copied source before publishing a candidate.

Run on the Mac from the repository:

```bash
observer_hosts=$(printf 'white-lion-node%s,' {4..16})
AMBIT_ANSIBLE_LIMIT="white-lion-login,${observer_hosts%,}" \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_release_stage_v01.yml \
  -e @temp/obs-stage-20261117-002-inputs.json \
  > temp/obs-stage-20261117-002.log 2>&1
stage_rc=$?
printf 'stage_rc=%s\n' "$stage_rc"
```

This stages only login/nodes4–16; excluded hosts remain unchanged. It does not
select plugstack, start collectors/services or submit work. Preserve new per-host
`temp/obs-stage-20261117-002-<host>.json` candidates; activation is a later operator
step. Never repeat a failed/reused stage ID or overwrite a partial release.

## Network correction gates passed; prepare passive observer integration — 2026-11-17

All four correction-002 execution/replay pairs pass the intended clean pipe,
retained failed send and incomplete actual-socket cells. Readiness binds exact
artifacts/configuration/manifests. Keep those sources unchanged. The installed
passive release still uses older Python/native bytes; qualification staging has
not selected a new production release.

From the same White Lion checkout used for network-completion-001, build the
observer archive with a fresh label:

```bash
./scripts/prepare_slurm_observer_v01.sh 20261117-network-completion-001
```

No source implementation change or additional git pull is required for this build.
Its complete Python archive must contain the qualified generic socket subtype
decoder; the optional notice-only SPANK behavior is unchanged. Record the actual
printed hashes. Subsequent release staging must use the four network native pins
from the passed completion-001/correction-002 gates, the retained qualified
filesystem/DNS pairs and each host's verified retained process/success/probe pins.
Use fresh stage/session IDs and the existing wrapper/operator procedure; do not
silently replace live files or reuse the old observer archive. Staging/selection
and integrated workflow checks are not yet complete.

## Qualify candidate/failed-send corrections after the three-case diagnosis — 2026-11-17

The original net-recorder-diag-20261117-001 remains a diagnostic with incomplete
native sources. Correction mode uses fresh inputs and a fresh ID. After Python
regressions pass, commit/push to private and pull the same source on White Lion,
then build exactly one new generation:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261117-network-completion-001
./scripts/prepare_production_seven_channel_v01.sh 20261117-network-completion-001
```

Bind actual printed hashes to the existing source-staging/disconnect qualification
play with fresh `disconnect_id=network-socket-subtree-qualification-completion-20261117-001`.
This is a compatibility check on changed native bytes, not a repeat of the passed
disconnect-002 evidence. Retain all prior generations. Its four Mac receipts bind
the new root-local configuration checksum and native/runtime pins.

Then use `network_remaining_diagnostic_v01.yml` on nodes4–7 with a private JSON
variable file setting `remaining_diagnostic_expect_corrected` to boolean true,
fresh `remaining_diagnostic_id=net-recorder-diag-20261117-002`, and the actual new
configuration path/checksum from the preceding receipts. The driver is staged
from the Mac; the source runtime and native recorders must be the new pinned
generation. It requires clean source closure for the blocked pipe and failed send,
retains the expected incomplete actual-socket boundary, and replays the sealed
source files/normalization independently. Extra losses fail the check. The play
also invokes `--verify-manifest-sha256` without running fixtures and requires exact
run/replay equality. No production service or ordinary job is changed by this gate.
Correction-mode native receipts do not exist yet; installed-observer integration
is a subsequent required step before paired workflow tests.

## Bounded remaining-recorder diagnosis using installed disconnect-002 — 2026-11-17

`network_remaining_diagnostic_v01.yml` reuses the pinned runtime and transfer
collector/BPF already installed by disconnect-002 on nodes4–7. No build, git
push/pull, service update, Slurm submission or change to observation semantics is
needed. The Mac stages a separately hashed root-owned diagnostic driver only.

First run `tests/ambit/test_network_remaining_diagnostic.py`. Its real fork/pipe/
socket controls check blocked-read continuation and preservation of an actual
failed send; these portable checks do not establish native map/collector behavior.
Then, from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node4,white-lion-node5,white-lion-node6,white-lion-node7 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/network_remaining_diagnostic_v01.yml \
  > temp/net-recorder-diag-20261117-001.log 2>&1
diagnostic_rc=$?
printf 'diagnostic_rc=%s\n' "$diagnostic_rc"
```

Three fresh controlled cases distinguish an ordinary blocked pipe read, a blocked
socket read, and a failed send on an unconnected UDP socket. Before stopping the
owned recorder, the driver reads that collector's actual map IDs/metadata and
the fixture thread's key values through read-only libbpf calls. Numeric proc
syscall observations and before/after collector lifetime checks bind the snapshot.
Kernel map names are truncated labels, not unique map identities. No map content,
counter, hook, ordinary job or production service is modified by this diagnosis.

Blocked fixtures receive their data after the recorder exits, proving their
controlled calls can still finish. These are ordinary controlled test reads,
not SIGSTOP/ptrace pauses in measured jobs. Cleanup signals only an owned fork
fixture through its pidfd if the diagnostic itself fails. A diagnostic rc0 means
the procedure completed; source terminals may still correctly be incomplete.
No clean-trace or workflow qualification is claimed. Raw case evidence and a new
manifest are kept in `/var/lib/ambit/qualification-evidence/net-recorder-diag-20261117-001`;
Mac receipts are `temp/net-recorder-diag-20261117-001-<host>.json`. Never repeat
this ID. This native diagnostic has not yet run.

## Disconnect-002 completed; preserve its evidence — 2026-11-17

All four nodes4–7 receipts pass actual recorder execution and independent replay
with clean shutdown/transfer source reports. Required occurrence counts are eight
and six respectively. Readiness records exact artifact/configuration/manifest
pins. Do not rerun this ID or rebuild these destinations. The corrected binaries
were installed for this controlled qualification; this is not an update of the
persistent passive observer's selected release. Retain that integration obligation
alongside the separate peer-miss and unfinished-call diagnoses before paired runs.

## Disconnect follow-up after retained diagnosis — 2026-11-17

Disconnect-001 remains failed: fixture children exited126 with EINVAL after sends
to port0; native terminals preserve cache errors and rejected failed sends. The
correction changes both the native producer and runtime. Do not reuse artifacts
or evidence IDs from that run. New Mac regression modules include
`test_network_failed_port_zero.py`, `test_network_socket_disconnect.py` and
`test_network_disconnect_qualification.py`.

After committing/pushing to private and pulling on White Lion, run the actual
unprivileged Linux socket fixture before rebuilding/attaching collectors:

```bash
python3 -m pytest -q --tb=short \
  tests/ambit/test_network_disconnect_qualification.py \
  -k real_unprivileged_disconnect_reconnect_fixture
```

Both address lengths must pass as the normal user on Linux; a Mac skip is not
that check. Then build with fresh labels `20261117-disconnect-002` and
`20261117-network-disconnect-002`. Bind their actual printed artifact pins and
set `disconnect_id=network-socket-subtree-qualification-disconnect-20261117-002`
for the next nodes4–7 attached gate. Preserve all disconnect-001 reports.

## Retained disconnect-001 failure inspection — 2026-11-17

The attached run returned65 on nodes4–7 at recorder close; do not repeat the ID.
Use `network_disconnect_retained_diagnostic_v01.yml` with the wrapper and explicit
nodes4–7 limit. It only reads bounded root-owned configuration/control/failure,
collector exits, contexts, subjects, stderr and terminals; raw stream metadata is
recorded without bulk transfer. It saves private Mac receipts
`temp/net-disconnect-retained-20261117-001-<host>.json`. No new runtime build,
commit/pull, service operation, collector start, fixture or Slurm submission is
needed for this inspection. The diagnostic play is run from the Mac checkout.

## Attached disconnect correction check — 2026-11-17

This is a focused recorder calibration, not a workflow, Slurm change or new
service. Existing fixture children are placed in owned calibration cgroups before
their calls; ordinary job launch is unchanged. Two actual producers observe
unprivileged loopback disconnect/reconnect calls, a failing Unix disconnect and
an excluded sibling. Verification replays protected raw bytes, counters, process
observations and syscall witnesses; it never executes the fixture again.

First run the local regressions, including
`tests/ambit/test_network_disconnect_qualification.py`. Commit/push the corrected
sources to **private** and pull that commit on White Lion before building. Use
fresh labels; never overwrite older builds:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261117-disconnect-001
./scripts/prepare_production_seven_channel_v01.sh 20261117-network-disconnect-001
```

Keep the printed hashes. Create a private Mac JSON variable file binding
`disconnect_native_root`, `disconnect_runtime_root` and these exact printed pins:
`disconnect_transfer_sha256`, `disconnect_shutdown_sha256`,
`disconnect_transfer_bpf_sha256`, `disconnect_shutdown_bpf_sha256`,
`disconnect_native_provenance_sha256`,
`disconnect_native_source_manifest_sha256`, `disconnect_runtime_sha256`,
`disconnect_runtime_provenance_sha256`. The play's declared uid/gid and trusted
Python pin must match the host; the runtime checks them before starting work.
The play copies NFS sources as user_srishti into fresh root-owned local files and
checks their actual hashes before executing code. It does not use unprivileged
Ansible become or root traversal of private NFS.

From the Mac, after substituting the variable file with actual build pins:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-node4,white-lion-node5,white-lion-node6,white-lion-node7 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/network_disconnect_qualification_v01.yml \
  -e @temp/network-disconnect-inputs-20261117-001.json \
  > temp/network-disconnect-20261117-001.log 2>&1
qualification_rc=$?
printf 'qualification_rc=%s\n' "$qualification_rc"
```

Fresh per-host Mac receipts are
`temp/network-socket-subtree-qualification-disconnect-20261117-001-<host>.json`;
protected raw evidence is below `/var/lib/ambit/qualification-evidence/` using
the same ID. Failure receipts are saved before the final assertion. Do not rerun
an ID or overwrite evidence. No passing attached-run receipt exists yet.

## Native disconnect diagnosis002 reviewed — 2026-11-17

All four saved reports on nodes4–7 complete as unprivileged uid39200065 under
Linux5.15.0-194-generic. Kernel accepts the16-byte family0 disconnect, and independent
getpeername confirms no associated peer (ENOTCONN107); both actual address decoder
functions reject the same bytes. Reconnection selects a different local peer and
UDP exchange succeeds. IPv4 positive and malformed/read-error/unsupported negative
controls behave as expected. Source/header/ABI/harness/binary pins agree across
all four reports. Reuse these results; do not rerun diagnostic002 to start a fix.

This proves the controlled UDP parser gap, not BPF attachment, a sensor correction
or the identities/outcomes of old unsupported calls. Next implement faithful
disconnect semantics and cache-state regressions, then qualify the changed sensor
through real hooks. No jobs, collector/services or production configurations were
started/changed in this diagnostic.

## Disconnect diagnostic001 failed during staging/compilation — 2026-11-17

Reviewed the saved log on all four hosts: compilation failed before any native
socket diagnostic ran. The generated header contained literal backslash-n between
the endpoint declaration and the production function; subsequent inline warnings
are consequences of that malformed token boundary. The template used an escaped
newline inside an expression, which Ansible preserves differently from plain
Jinja. No Linux syscall/recorder finding follows from this failed setup.

Header generation now uses an explicit YAML literal multiline template. New
regression renders with the actual documented FlexCluster Ansible Templar (when
available), checks the token boundary and compiles/runs the resulting C. Plain
Jinja rendering remains separately checked; it alone missed this staging failure.
The C diagnostic and production sensors are unchanged. New regression results
are pending. Preserve failed diagnostic001 assets and use fresh ID002 after tests:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/network_disconnect_diagnostic_v01.yml \
  -e network_diagnostic_id=net-disconnect-diag-20261117-002 \
  > temp/net-disconnect-diag-20261117-002.log 2>&1
echo "diagnostic_rc=$?"
```

No rebuild, push/pull, service change or actual workflow submission is needed.

## Focused disconnect diagnosis before changing sensor semantics — 2026-11-17

`network_disconnect_diagnostic_v01.yml` runs on exactly nodes4–7. It copies a
code-only C diagnostic and the current source-extracted `endpoint_from_user` and
`endpoint_from_kernel_address` functions plus their ABI declarations. Strict-warning
compilation and execution use a fresh code directory; actual socket calls run as
unprivileged user_srishti with a ten-second bound and explicit cwd `/`. Only
loopback UDP ephemeral ports are used. No BPF attachment, Slurm/MPI/Apptainer work,
service/configuration changes or sealed-evidence mutation occurs.

The diagnostic supplies identical16-byte family0 bytes to libc connect(2) and both
production decoder functions. It records connect return/errno, independent
getpeername before/after, reconnect to a second peer, and a completed datagram
exchange. Unsupported-family, malformed-short-address and modeled read-error
controls remain separate. C memory helpers are explicitly modeled for the two
source-extracted decoders: this does not prove BPF verifier/attachment behavior or
identify the actor/outcome of any historical failure. Linux syscall semantics and
this precise address shape are being tested, not a full corrected recorder.

Local manual C compilation/execution passes with strict warnings. Both actual
production decoder functions return-1 for family0/length16; both IPv4 controls
return0; invalid/read-failure controls return-1. Source pin is
ecb9abcd409af613449e844545eaa510c8f438bbfd35fcb8ead675f6f8c59bd1.
Artifact/report retained at
`temp/network-disconnect-dual-parser-20261117-8129-134w086/decode-only.json`.
Portable pytest and actual White Lion socket outcomes remain pending. No product
decoder changed. The tests deliberately do not freeze rejection as desired behavior.

Run portable harness/extraction checks on the Mac first:

```bash
python3 -m pytest -q tests/ambit/test_network_disconnect_diagnostic.py
```

Then run the native comparison (no push/rebuild is needed for Mac-copied code):

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/network_disconnect_diagnostic_v01.yml \
  > temp/net-disconnect-diag-20261117-001.log 2>&1
echo "diagnostic_rc=$?"
```

Fresh reports `temp/net-disconnect-diag-20261117-001-<host>.json` bind source,
header/ABI/harness/binary hashes, compiler/kernel, uid and actual diagnostic outputs.
A return0 means the comparison completed, not that its mismatch field is true or
that a sensor is repaired. Inspect actual outcomes before selecting a semantic
correction. The unfinished-call and peer-identity diagnoses remain separate.

## Retained login network error detail reviewed — 2026-11-17

audit002 gathers all14 reports with no diagnostic errors and unchanged manifest
pins. Only login has non-loader stderr: two connect endpoint-entry failures for
address family0/length16, and transfer admitted-call drain status80. Common BTF
fallback messages also occur on healthy source terminals; they do not explain
these two specific failure paths. The historical records remain incomplete.
Family0 can express Linux connect disassociation (AF_UNSPEC); actual protocol,
actor and outcome are not recoverable from these aggregate diagnostics alone.
Transfer pending state survived the two-second drain, without a reported detailed
entry/join/peer failure. These require focused semantic/closure controls after
the service stop correction passes its regressions; do not mask counters or rerun
the original session. No rebuild or native work occurred in this retained audit.

## Shutdown ordering correction and retained network diagnostics — 2026-11-17

The first native stopped-session audit found intact hashes/inventories on all14
hosts but incomplete owner lifecycle status everywhere. The installed units sent
TERM to all recorder children alongside their owner (KillMode=control-group),
violating the capture owner's sequential shutdown requirement. Candidate unit
generation now uses KillMode=mixed and a derived240-second owner-close allowance;
systemctl's operator command timeout exceeds it. Only the observer unit is affected.
This uses systemd's documented main-process-first stop semantics:
<https://www.freedesktop.org/software/systemd/man/252/systemd.kill.html>.
Tests and native requalification of the changed operator units remain pending.
Do not modify session001 unit files, sealed evidence or source-health dispositions.

Login additionally reports network-connect pending-update failures2 and transfer
runtime_status80. These remain unresolved separately from unit ordering. The
auditor now includes bounded per-channel stderr and binds historical driver bytes
from activation receipts. Session001 predates that receipt field and is explicitly
bound to driver7dfb41e3b42f897c1f80ed27e4deafcdc75c0d17b802e9eadb330df936ed3d4e;
new sessions without their own driver pin are refused. Do not replace that retained
driver with the current source just to make an audit import pass.

Read the additional retained diagnostics without work/service changes:

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node-small:!white-lion-node1:!white-lion-node2:!white-lion-node3' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_session_audit_v01.yml \
  -e observer_audit_id=obs-audit-20261117-002 \
  > temp/obs-audit-20261117-002.log 2>&1
echo "audit_rc=$?"
```

This remains a diagnostic, not source semantic qualification. The prior ordinary
Slurm continuation pass remains valid; new recording closure must be checked using
a fresh session after the correction passes portable tests. Existing sensor and
archive artifacts can be reused; no rebuild or restart of the old session.

## Read-only stopped-session audit — 2026-11-17

The user reports the explicit-cwd regression passes. Next use
`slurm_observer_session_audit_v01.yml` on the same login/nodes4–16 scope. It pins
the administrator driver already copied at activation, verifies the retained
runtime/release/plan, streams SHA256 verification of both complete source
inventories, and saves bounded terminal/binding/stream-tail diagnostics on the Mac.
It neither starts/stops services nor submits work, changes modes or rewrites raw
evidence. Python bytecode writing is disabled. Missing, unsafe, corrupt or partial
source files are reported as errors, not repaired. Stream tails are diagnostics
only; no decoder replay or source-health/attribution proof is inferred.

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node-small:!white-lion-node1:!white-lion-node2:!white-lion-node3' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_session_audit_v01.yml \
  > temp/obs-audit-20261117-001.log 2>&1
echo "audit_rc=$?"
```

Fresh outputs are `temp/obs-audit-20261117-001-<host>.json`. A diagnostic command
returning0 means reports were gathered, not that their errors are empty or all
sources are healthy. Inspect all14 before selecting the existing semantic replay
or addressing any demonstrated closure/loss problem. Do not rerun the passed
continuation or activation to obtain these retained diagnostics.

## Installed continuation result reviewed — 2026-11-17

obs-cont-20261117-001 succeeds. Fourteen owned observers stop before the independent
RUNNING snapshot for job14646; that eight-rank/four-node step finishes0:0 with
matching accounting and controlled markers. New eight-rank job14647 returns0 with
recorders absent. Optional hook remains selected and observers are stopped. Do not
repeat the activation/control IDs; future recording requires a fresh session.

New-job stderr retains inherited `/home/ubuntu` access/fallback-to-`/tmp` warnings.
The ordinary continuation gate passes, while no intended-cwd claim is made for
that execution. Future control tasks explicitly set `/`; regression pending.
Keep those original warnings and outputs. The next work is retained source
closure/semantic audit and whole-trial/paired integration, not another round of
already passed temporary-hook or ordinary continuation tests.

## Operator-owned passive sessions and installed-path continuation — candidate 2026-11-17

`slurm_observer_session_activate_v01.yml` uses the already staged release reports
and copies a new administrator-only driver from the Mac. No sensor/archive rebuild
is required: driver imports existing release/capture APIs from the exact pinned
root-local runtime. Do not change that release's bytes. Portable tests and native
execution of this new procedure remain pending.

Scope is login plus nodes4–16, matching the stage. Other excluded nodes remain
unchanged; this is not cluster-wide retirement of all historical launch hooks.
The queue must be empty before setup and again before selecting a hook. This is
an operator deployment condition, never a Slurm/workflow submission requirement.
Preparation retains original managed bytes and writes fresh session-owned unit
definitions. Both services run as root, are not boot-enabled and use Restart=no.
Neither has a dependency on workload services or accepts a workload handle.

One service owns the existing six collectors, another the bounded notice journal.
They use separate systemd control groups. Candidate KillMode=mixed lets the owner
close its children sequentially, then bounds remaining observer cleanup. The
first deployed generation used control-group; its incomplete shutdown is recorded
above and is not retroactively repaired. Session duration/output
bounds are those in the staged profile plus64MiB of notices; timeout overshoot/
loss remains explicit. RuntimeMaxSec is7500 seconds, followed by the bounded
shutdown allowance. Outputs are fresh root-private directories under
`/var/lib/ambit/observer-sessions/<session-id>`; fixed notice endpoint parent is0700
and socket0600. Session IDs cannot be reused or restarted into existing evidence.

Before switching, all hosts must report six native collector children whose live
PPIDs, executable device/inode and process-start facts agree with the owned capture
service and binding; notice owner command/endpoint also agree. These are setup
facts, not semantic source validation. Only the exact reviewed legacy slot or the
same release's optional slot is accepted. Switch compares current bytes twice,
uses atomic replacement and rereads. On a handled setup/activation failure on any
host, every host attempts exact owned rollback and collector shutdown; unknown
administrative changes are refused. Transport/controller failure can interrupt
distributed rollback: retain receipts and inspect owned state, never assume it
completed. No workload is launched or signalled by activation/rollback.

The script actions `check`, `stop` and `rollback` are available to the operator;
`stop` retains the optional hook, while `rollback` restores saved prior bytes.
Both verify the retained plan, unit bytes and live owner commands before stopping
only their own units. They retain evidence. Endpoint ownership is released only
when its socket is gone; an unexplained remaining socket requires inspection.

After the portable tests pass, run on the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node-small:!white-lion-node1:!white-lion-node2:!white-lion-node3' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_session_activate_v01.yml \
  -e observer_session_activate=true \
  > temp/obs-live-20261117-001.log 2>&1
echo "activation_rc=$?"
```

Review all saved `temp/obs-live-20261117-001-<host>.json` receipts before releasing
any work. Run the following control promptly within the two-hour session window:

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node-small:!white-lion-node1:!white-lion-node2:!white-lion-node3' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_installed_continuation_v01.yml \
  -e observer_continuation_approved=true \
  > temp/obs-cont-20261117-001.log 2>&1
echo "continuation_rc=$?"
```

This controlled test reserves nodes4–7 exclusively, eight ordinary ranks with no
AMBIT selector/authorization/helper options. After all eight start, it stops only
the14 hosts' observation sessions, independently checks the job is still RUNNING,
and waits for all eight finishes. Four-minute harness deadline and three-minute
Slurm limit are declared test bounds. A second bounded ordinary allocation must
launch with recorders absent. Exact original job/step accounting, task return
codes and all rank markers must agree; the rank markers alone are insufficient.
No uncertain submission is repeated. Root-private control stdout/stderr and raw
captures remain retained; the Mac summary is `temp/obs-cont-20261117-001.json`.

Expected runtime is roughly two minutes on idle selected nodes. This ends with
observers stopped and the optional hook selected. A later measured trial requires
a **fresh** observer session; no post-release liveness gate is added to its actions.
A continuation pass qualifies this installed-path ordinary Slurm control only:
Apptainer/MPI execution, source semantic replay, whole-trial data boundaries and
deterministic/agentic workflow attribution remain separate required checks.

## Passive candidate staging reviewed — 2026-11-17

obs-stage-20261117-001 completed on login and nodes4–16 with no failures. All14
saved manifests independently match requested/per-host artifact pins, recomputed
release IDs, candidate profile paths and exact optional stack bytes. Login release
is18a9f6c4c8d8d5d461593b4544368b55f0e94c4d81cf69ff7bfa8a871be8ce3d;
compute release is4910c9b78e40c3f3c2297dac38aef1e55042010d4d3f577f388daa2bceeecf9d.
Both reside under `/opt/ambit/slurm-observer/<release-id>`. No activation occurred.
Do not repeat this stage ID or launch a pair through the retired entry point.
The next implementation connects operator-owned capture sessions and the selected
optional hook, then tests ordinary work continuation and whole-trial boundaries.

## Passive observer release staging — 2026-11-17

User reports the preceding portable suite passes and preflight_rc=0. Reviewed
all14 saved preflight reports: login and nodes4–16 have the same reviewed legacy
AMBIT-only slot hash2394e611361525af2b206d78ddb73f70b9f5e1562fe768713d9519e41f38ff57.
Compute profiles have identical bytes (44d2c15d70bcea9568f47ce90da991e55386ff1e42bf8fc4f940dae00d87e1e2),
but their filesystem/socket producers are older than the qualified candidates.
Login kernel is5.15.0-179; selected compute kernels are5.15.0-194. Local free
capacity is4,452,524,032–11,731,992,576 bytes. Inventory is not source qualification
on all13 compute hosts or proof of a running passive path.

`slurm_observer_release_stage_v01.yml` stages candidates on that exact14-host set;
it never edits live plugstack, starts/stops services, submits work or starts
collectors. Inputs are `observer_release_overrides`, a closed map of10 roles to
`{path,sha256}`: the eight paired filesystem/network sources in
`deploy/ansible/files/slurm_observer_qualified_sources_20261117.json`, plus freshly
built `observer.so` and `runtime.pyz`. The five retained process/success/probe
roles come from each host's exact saved preflight, with byte verification after
copying. NFS sources are read as their owning user through a bounded60-second,
64MiB-plus-one reader; root owns all copies before hash verification/execution.
Capacity covers two maximum-sized copies of15 files plus1GiB headroom. A failed
or reused stage ID is retained and refused, not overwritten.

The release helper binds every native/Python digest and operating bound into its
release ID. Provenance hash alone is insufficient because Python-only changes
need not change native build provenance. Files are independent protected copies
under `/opt/ambit/slurm-observer/<release-id>`; `release.json` is written last and
the complete bundle is reread. A partial directory is not a valid candidate.
The exact optional notice-only plugstack is a candidate file only.

Capture profile v0.3 uses an existing `/sys/fs/cgroup` subtree and six producers;
it has no worker PID, execution allowlist or workflow-dependent start callback.
The declared session bounds are7200 seconds,256MiB total monitored output,
30-second readiness/stop bounds and DNS port53. These staging bounds still need
workflow-capacity evaluation before live admission; reaching a bound must remain
explicit incomplete evidence, never trigger workload cancellation. Release metadata
contains no trial data and remains separate from fresh private session outputs.

After tests, commit/push/pull and rebuild the observer archive using a fresh label
so it contains the release helper. Then bind the actual new plugin/runtime hashes
with the eight qualified source pins before running the stage play. Saved Mac
receipts are `temp/obs-stage-20261117-001-<host>.json`. Activation, observer-owned
session wiring, installed-path continuation and whole-trial boundary checks remain
required before admitting the new paired path. Do not rerun the retired v0.1 pair.

## Passive workflow path inventory and retired pair entry — 2026-11-17

The old `lammps_paired_diagnostic_v01.yml` is retained for historical source review
and now refuses new launches before staging. New live paired Python preparation
requires v0.2 passive-source configuration and the exact optional notice-only
installed stack. No new live paired playbook is admitted yet: source coupling is
removed locally, while installed-host facts, deployment/session wiring and
whole-trial data separation checks remain pending.

Run the read-only installed-path inventory on the Mac (no build/pull required):

```bash
AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node-small:!white-lion-node1:!white-lion-node2:!white-lion-node3' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_path_preflight_v01.yml \
  > temp/obs-path-preflight-20261117-001.log 2>&1
echo "preflight_rc=$?"
```

This explicitly inventories login plus nodes4–16; it does not allocate or change
the experimental node pool. Fresh Mac reports are
`temp/obs-path-preflight-20261117-001-<host>.json`; ID reuse is refused. Reports
contain stack hashes, installed source/profile/artifact identities, kernel/BTF,
boot and available local capacity. Source profiles are diagnostic facts, not
proof that a passive observer is installed or ready. No job, daemon, collector,
plugstack or credential file is changed. Inspect all reports before implementing
the exact staged replacement and capture-session setup; do not guess source paths.

## fslife-001 native result reviewed — 2026-11-17

All four saved fslife-001 receipts pass: jobs14643/14645/14642/14644 on nodes4/5/6/7.
The explicitly pinned collector/BPF pair and new Python archive produce clean
v0.2 terminals, balanced admitted/output counts, zero reported loss and zero
unadmitted returns. Selected native file-object controls, all work cases,
declared exit7, cleanup and exact original plugstack restoration pass. Do not
repeat this ID or rebuild the same candidate to establish the same ordinary gate.

This is not permanent installation or whole-workflow admission. C-only error/
inflight/positive-unadmitted controls do not inherit native qualification from
zero-counter healthy cases. Next is connecting the qualified passive sources and
observation-only hook to the real workflow test path, retaining independent trial
data boundaries. Existing production hook still uses legacy gating after rollback.

## Fresh filesystem lifecycle artifacts and native test — 2026-11-17

User supplied `filesystem-sensor-20261117-entry-boundary-002` with collector
`0aaf027b98dc6ff325c505c6be45c82ad0d7e64098de76bd3aa51907cd72a207`, BPF
`9777f99798655095b24858c00676bb1eb1beb32a0a3d6a2116c8ca0432b73035`, provenance
`6f93c0ba9e5497c55a365d657882a3d07a5e7f3634e38cf49f18f96fe3d0e62e`.
The new `slurm-observer-20261117-fs-entry-boundary-002` archive is
`619f09e14ab3d9519a5136ef7a57f3eb37056f9fa1196e88283307011693dc79`, reproduced
identically in both build passes, with unchanged observer hook
`2f497288118906c3616bbbf82693e5148c978a18106f5b42d0638a3829ae51f8` and provenance
`1498dbf4a9c8599128b307c97aaa327b07e2abdf91a50f9323e7a80254185108`.

Prepared `temp/slurm-observer-filesystem-lifecycle-20261117-001-inputs.json`,
fresh ID `obsh-20261117-fslife-001`, explicitly binding both filesystem artifacts
and the new runtime. Other qualified sensor pins are copied from neta-002.
Socket/DNS actor and recorder-fault modes are disabled: this is the ordinary
six-case passive source/file-object/lifecycle control. Run from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-filesystem-lifecycle-20261117-001-inputs.json \
  > temp/obsh-20261117-fslife-001.log 2>&1
echo "qualification_rc=$?"
```

Native outcome is pending. Inspect all four retained receipts, v0.2 accounting
and known file-object controls before closing this gate. Do not reuse this ID,
install production services or repeat completed DNS/crash controls from this
build output alone.

## Filesystem lifecycle candidate requires a new pinned pair — 2026-11-17

The lifecycle correction changes the filesystem counter-map layout and terminal/
normalized-health versions. After the requested Python tests pass, commit/push
the exact source change to private, pull that commit on White Lion, and build
fresh destinations:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_filesystem_sensor_v01.sh 20261117-entry-boundary-001
./scripts/prepare_slurm_observer_v01.sh 20261117-fs-entry-boundary-001
```

Bind the hashes actually printed by both builds before preparing fresh native
inputs. Do not reuse old runtime archives or an installed filesystem collector
with a new BPF counter layout. Temporary candidate variables now require both
`observer_control_filesystem_collector_source`/`_sha256` and existing
`observer_control_filesystem_bpf_source`/`_sha256`. The wrapper stages a protected
0555 `filesystem-collector` and0444 BPF object as one pair, and passes both exact
paths/pins to the driver. BPF-only override inputs now fail preflight. Installed
sensor profiles and production services are not changed.

First qualify the ordinary six-case passive control with those pinned artifacts,
checking selected file-object controls, admitted-call equality, separately visible
unadmitted returns, native shutdown/error accounting and exact rollback. Reuse
other qualified sensor artifacts; do not repeat completed DNS/recorder-crash gates
merely to claim a fresh pass. Python tests, builds and this native gate are pending.

## Retained active DNS review complete — 2026-11-17

The read-only DNS replay returns0 and all four saved reports pass exact source
replay and selected/unrelated native actor checks. DNS-001's bounded active DNS
control is complete; do not repeat the submitted jobs or read-only output IDs.
Original node5 job14641 remains an overall failed qualification because its
filesystem is incomplete. Other original outcomes and all raw files are unchanged.
Continue with the filesystem lifecycle issue; no additional DNS sensor/build/test
expansion follows from this pass.

## dnsa-001 retained review; do not repeat submission — 2026-11-17

Nodes4/6/7 pass the active DNS control. Node5's work/DNS counts/cleanup/rollback
pass their checks but filesystem reports one unmatched return and exits1; the
owner exits65 before DNS actor replay, so the wrapper correctly returns2.
Prepared a read-only independent source replay from the original protected
driver/runtime/manifests:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/slurm-observer-dns-retained-audit-20261117-001.yml \
  > temp/obsh-20261117-dnsa-001-retained-audit.log 2>&1
echo "diagnostic_rc=$?"
```

This submits no job, changes no retained evidence/configuration, and saves fresh
Mac `temp/obsh-20261117-dnsa-001-dns-replay-<host>.json` reports. It may establish
the independent DNS source/actor control but never repair node5 filesystem health
or rewrite the original failed qualification. Result pending; investigate the
existing filesystem lifecycle/accounting separately before broader admission.

## Active DNS inside passive Slurm capture — candidate 2026-11-17

The administrative driver adds opt-in `--dns-actors`, selected by
`observer_dns_actor_controls: true`. It requires passive capture, a declared
unprivileged `observer_network_dns_port` (for example15353), and no socket actor
or recorder-fault mode. The normal six receiver/work cases remain in place.
Each rank sends one UDP A query for `success.ambit.test` to a local responder it
owns, then checks the exact answer192.0.2.10 and peer. Rank-specific loopback
addresses127.0.0.2/3 share the declared test port without port reuse. A separate
same-user direct child uses127.0.0.4 and the identical question/transaction.
No host resolver, external DNS, workload environment or production service changes.

The existing six sources start before the allocation. Source custody, scope,
interval and clean query/response pairing replay remain mandatory. Rank-entry
notices corroborated by native fork/exec/exit and successful execution select
four controlled rank lifetimes. DNS controls require native PID/TGID, UID,
cgroup, start/lifetime, packet pair/socket identity, resource and successful
answer agreement. The unrelated direct child is independently corroborated and
excluded from selected subjects. Printed PIDs/names alone never establish an
actor; background records remain retained. The final wrapper requires active
DNS qualification as well as normal capture/cleanup gates.

Portable regressions include real UDP DNS exchange without an observer and
negative actor/resource/outcome/inventory/mode/final-gate cases. Portable and
native outcomes are pending. Existing binaries/runtime are reused; the Mac
wrapper stages the changed administrative driver. No rebuild is needed for this
control. A pass would qualify this bounded IPv4 UDP control, not universal DNS,
DNS/TCP, resolver-cache visibility, whole-workflow attribution or measurement.

## All three network-recorder interruption controls complete — 2026-11-17

Reviewed all four DNS-001 reports: jobs14635/14634/14636/14637 on nodes4/5/6/7
return0/pass. Both ranks finish after the selected DNS recorder exits-9; all five
survivors exit0. Process/successful-exec, filesystem and both socket sources show
post-signal recording. Output closure, observer cleanup and exact original
plugstack restoration pass. DNS raw prefixes are empty and explicitly incomplete;
this does not establish DNS activity or absence. Together with transfer-001 and
connect-001 this closes the three-role interruption control. Do not repeat these
IDs. Next is active DNS observation using the existing sensor, then remaining
context/integrated workflow checks; no new sensor family or production promotion.

## Connect interruption passes; DNS interruption prepared — 2026-11-17

Reviewed all four connect-001 receipts: jobs14631/14632/14630/14633 on nodes4/5/6/7
return0/pass. Work finishes after recorder death, the five surviving recorders
exit0, and cleanup/output closure/exact original configuration restoration pass.
Do not repeat connect-001. Prepared fresh
`temp/slurm-observer-network-failure-dns-20261117-001-inputs.json`, ID
`obsh-20261117-netf-dns-001`, with only the selected fault role changed to
`network-dns`. All artifact pins remain unchanged; no rebuild is needed.

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-failure-dns-20261117-001-inputs.json \
  > temp/obsh-20261117-netf-dns-001.log 2>&1
echo "qualification_rc=$?"
```

DNS interruption's native outcome is pending. This test establishes interruption
independence only; active DNS observation remains a separate gate.

## Connect-recorder interruption prepared — 2026-11-17

User reports the corrected final-gate regression module passing. Preserve the
completed transfer-001 native receipts; do not repeat that run. Prepared fresh
`temp/slurm-observer-network-failure-connect-20261117-001-inputs.json`, ID
`obsh-20261117-netf-connect-001`, selecting `network-connect` with the same pinned
artifacts, passive capture, and actor/filesystem fault modes disabled. No rebuild
is required. Run from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-failure-connect-20261117-001-inputs.json \
  > temp/obsh-20261117-netf-connect-001.log 2>&1
echo "qualification_rc=$?"
```

Native outcome is pending. Review all four receipts before selecting the remaining
DNS interruption control. This does not establish active DNS or full workflow
qualification.

## Transfer interruption native evidence passes; wrapper correction — 2026-11-17

The transfer-001 wrapper returned2 because its final assertion still selected
`passive_prearming_qualified` for network interruption. All four retained driver
receipts return0/pass with `network_failure_qualified: true`; jobs14626/14628/
14627/14629 on nodes4/5/6/7 finish both work ranks after the signal. Other sources
exit0, the selected transfer recorder exits-9, and cleanup/exact original
plugstack restoration pass. Do not rerun transfer-001 or alter its receipts.

Corrected the final wrapper assertion to select filesystem-failure,
network-failure or healthy-prearming results explicitly. The network branch also
requires the selected role and an incomplete killed source. Added regressions
that evaluate the actual assertion for every mode and reject missing, false,
wrong-mode, wrong-role and false-clean results. These new regressions are pending
user execution. No native binary or driver change is needed for this correction.

## Owned network-recorder interruption — candidate 2026-11-17

User reports all four requested portable modules passing. Prepared fresh transfer
interruption inputs at
`temp/slurm-observer-network-failure-transfer-20261117-001-inputs.json`, ID
`obsh-20261117-netf-transfer-001`. Actor controls are disabled; all artifact pins
are copied from the passed neta-002 inputs. Run from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-failure-transfer-20261117-001-inputs.json \
  > temp/obsh-20261117-netf-transfer-001.log 2>&1
echo "qualification_rc=$?"
```

Inspect all four retained receipts before selecting the next fresh role/ID.
Transfer interruption's native result remains pending. Do not rerun this ID.

The administrative qualification accepts `observer_network_failure_role` with
exactly one of `network-dns`, `network-connect`, or `network-transfer`. It requires
passive capture and cannot combine with filesystem interruption or actor controls.
Use a fresh ID for each role. Reuse the ordered-lifecycle-001 sensor binaries and
relative-peer-001 runtime; the wrapper copies the revised administrative driver
from the Mac, so this control needs no archive or sensor rebuild.

The driver verifies the recorder's exact owned process before sending SIGKILL
through its process descriptor. Two ordinary Slurm ranks independently perform
TCP/UDP traffic and child executions before and after the signal. Both must finish
normally and agree with Slurm accounting. Surviving socket sources must contain
post-signal events; joined process/successful-exec and filesystem sources must
also show new activity. UID selection checks continuation only, not workflow
membership. The control uses `/usr/bin/true` for child executions.

Only the selected recorder may lack a terminal record. Its raw prefix remains
sealed and incomplete; all other inventories, hashes, identities and source
health checks still apply. The expected owner exit65 and selected recorder exit-9
can establish interruption independence, never a clean overall trace. DNS may
have zero records; this control does not qualify active DNS. Outputs are sealed
only after their writers have stopped. Portable tests and all three fresh native
role qualifications are pending. Do not repeat the completed neta-002 actor gate.

## Nov17 neta-002 native outcome reviewed — 2026-11-17

Saved receipts `temp/obsh-20261117-neta-002-white-lion-node{4,5,6,7}.json` report
pass for jobs14622/14625/14623/14624. All six sources exit0, network replay is
clean, entry/return/submitted/received/written socket counts agree, and selected
actor/concurrent same-UID exclusion controls pass. Each host verifies4 selected
actors/28 operations; all raw background activity stays retained. Work cases,
declared exit7, owned cancellation/cleanup and exact original configuration
restoration pass. No repeated native run is needed for this completed gate.

No production service promotion follows. Active DNS has no events, broader raw
process joins retain unresolved observations, and complete workflow measurement
is still unqualified. Next is a distinct owned network-recorder failure control,
then remaining DNS/context and integrated paired-workflow gates. Existing failed
IDs remain unchanged; their incomplete evidence does not inherit this pass.

## Ordered-lifecycle artifacts and fresh native actor gate — 2026-11-17

User supplied `network-socket-subtree-20261117-ordered-lifecycle-001`:

- Shutdown collector `5d3bf930b34f36a21967e996f706215fd9d08f101eedfa9ef0d877d5c95b7399`.
- Transfer collector `d48589abec7d77c7505d0a1c4cab6174018201145e37b67deb593cc6571d62f8`.
- Shutdown BPF `e3809724acca6917a715afac7bbf8d074ef8ca9ce7e6b43d5d0548bad79fd765`.
- Transfer BPF `7de3d28f3aa4cdae4cc9feba9ca2354bef32e5192d3cf52951f3f6f2b53cdea4`.
- Provenance `6eb66af62e376cc63786a14ed4fb498855355c0865c47acaa9403a0a57a3eaa7`.
- Source manifest `d1ba549f65f8e9d6337306a4bd6ae00b58ed1bc4f0d8a7b0fb127c0903d38fd3`.

Prepared `temp/slurm-observer-network-actors-20261117-002-inputs.json`, fresh ID
`obsh-20261117-neta-002`. Only the native collector selections change from the
previous input; runtime/hook/DNS/filesystem pins remain unchanged. The wrapper
also stages the current administrative driver with the independent600-round/5ms
stimulus and held first resource objects. On the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-actors-20261117-002-inputs.json \
  > temp/obsh-20261117-neta-002.log 2>&1
echo "qualification_rc=$?"
```

No further build is required before this test. Native outcome remains pending;
do not reuse old IDs or promote diagnostic matches to source-clean measurements.

## Ordered lifecycle and independent-traffic regressions pass — 2026-11-17

User reports the actor-control and native-driver modules passing after the dense
independent-traffic and held-resource correction. The13 ordered lifecycle pytest
cases also pass by user report. Only the scoped collector, administrative driver,
regressions and matching documents are staged; unrelated edits remain separate.
After committing/pushing and pulling that commit on White Lion, build:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261117-ordered-lifecycle-001
```

Bind the actual output hashes before preparing a fresh native qualification.
Collector hashes/source manifest should change; BPF objects may remain unchanged.
The existing relative-peer-001 Python runtime is reusable; the revised test driver
is staged from the Mac. No actor/source-health or full workflow native pass yet.

## Effective independent concurrency stimulus — candidate 2026-11-17

Read-only Nov17 replay matches the selected actors'28 expected operations per
host. Three hosts fail only actual concurrency: the independent process is between
100ms traffic bursts during the short selected workers. Node7 has actual overlap,
but its source health is still incomplete, so it remains diagnostic evidence only.

The revised administrative stimulus uses600 rounds with5ms spacing (nominal3s
pacing) and retains first-round socket objects through later rounds. Explicit
ephemeral TCP client binds and held first sockets prevent port reuse ambiguity.
Workers remain independent; no scientific workflow, prompt, policy, sensor match
or source-health criterion changes. Native overlap must still be observed, never
assumed from frequency. The workload result binds round count/interval metadata.
Portable traffic-only testing may skip refusal explicitly; native mode still
requires actual Linux refusal. Updated actor/background regressions are pending;
the13 ordered collector lifecycle pytest cases pass by user report. Do not rebuild
or resubmit until the new administrative regressions pass.

## Ordered collector start/stop and retained actor replay — candidate 2026-11-17

Nov17 neta-001 work, cleanup and restoration pass, and transfer submitted/received/
written counts agree. Entry/return gaps remain on all four hosts. The corrected
candidate orders active v0.3 attachment (return/detail before entry), closes new
admission first on stop, and retains return/detail hooks for a bounded2-second
pending-call drain. An open call at the deadline remains incomplete; no workload
is paused or cancelled, and counts are not rewritten. Thirteen standalone C
regressions pass locally; the updated pytest run and native build remain pending.

Before another native submission, inspect retained actor controls separately:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/slurm-observer-network-actor-audit-20261117-001.yml \
  > temp/obsh-20261117-neta-001-actor-details.log 2>&1
echo "diagnostic_rc=$?"
```

This reads existing protected records and verifies their hashes and original
driver/runtime pins. `diagnostic_actor_check` evaluates only known controls in
the retained records; the report keeps source cleanliness separate and always
sets native_qualification=false/scientific_measurement=false. No new job is
submitted and no source evidence is modified. Do not reuse the failed run ID.

## Actual shutdown-drain build and fresh actor qualification — 2026-11-17

User supplied `network-socket-subtree-20261117-shutdown-drain-001`:

- Shutdown collector `63d3cd57e3249dd632eee7f5ef29c03b9a45aa8e6c7379ea10369107790d5754`.
- Transfer collector `54bad564885ad9f5ab63fe3d4be23830bbc217f9c66784a3557a020d8a1fbd76`.
- Shutdown BPF `e3809724acca6917a715afac7bbf8d074ef8ca9ce7e6b43d5d0548bad79fd765`.
- Transfer BPF `7de3d28f3aa4cdae4cc9feba9ca2354bef32e5192d3cf52951f3f6f2b53cdea4`.
- Provenance `fde2c9d45b644da36a4ac97e79c2087ca23c6e7ea6122267f876097c50eaec5d`.
- Source manifest `4db668ee1319ad110c4901fc278c4cf8b9a3b8aaf29d4b7a6ec99e69ff922043`.

Prepared `temp/slurm-observer-network-actors-20261117-001-inputs.json`, ID
`obsh-20261117-neta-001`. It selects these native producers and the corrected
Mac-staged blocking calibration driver. Python runtime, hook, DNS and filesystem
pins remain unchanged. No additional build is required. On the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-actors-20261117-001-inputs.json \
  > temp/obsh-20261117-neta-001.log 2>&1
echo "qualification_rc=$?"
```

Native actor and shutdown verification remain pending. This run does not establish
eventual asynchronous outcomes, DNS activity, recorder-death independence or full
workflow measurement. Prior failed IDs and records remain unchanged.

## Blocking calibration and collector shutdown correction — 2026-11-17

User reports the four requested focused modules passing. Real native diagnostics
show selected connect returns115: Python timeout sockets made the control
asynchronous, so the original immediate-outcome test was inappropriate. Only the
calibration now uses blocking connects; production workflows and115 pending
semantics are unchanged. Collector cleanup detaches observation hooks before its
last drain and counter read. It retains all counts and refuses detach/drain errors.
Standalone strict-warning C cleanup cases also pass; native result remains open.

After committing/pushing the staged source and pulling it on White Lion, build:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261117-shutdown-drain-001
```

Only the collector C implementation and Mac-staged administrative workload have
changed. Native collector hashes and the source manifest should change; the BPF
objects may remain identical to receive-accept-002. Reuse the existing
relative-peer-001 Python runtime. Record the actual output hashes before preparing
a fresh actor-control ID. Do not reuse neta-003 or reinterpret its incomplete data.

## Neta-003 retained actor diagnosis — 2026-11-17

All work cases and exact rollback now pass. Nodes4/6/7 fail unique socket actor
control matching after clean network replay. Node5 additionally reports two
submitted transfer records not received/written; keep that source incomplete.
Use the fresh read-only diagnostic; do not repeat neta-003 or submit another job:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/slurm-observer-network-actor-audit-003.yml \
  > temp/obsh-20261116-neta-003-actor-details.log 2>&1
echo "diagnostic_rc=$?"
```

The diagnostic verifies original driver/runtime and retained member hashes, then
exports selected native process lifetimes, worker port witnesses and corresponding
raw socket actor/resource/outcome details. It does not infer workflow membership
from host/UID/paths, change files or relax source health. The outcome remains
diagnostic only and both native issues remain unresolved.

## Controlled network actors, same-user unrelated activity — candidate 2026-11-16

The user reports both updated network actor and native-driver modules passing,
including actual shell/exec/staged-worker framing. Prepared fresh
`temp/slurm-observer-network-actors-003-inputs.json` with ID
`obsh-20261116-neta-003`; artifact pins and selected controls are unchanged from002.
Run the Mac wrapper with this003 input and `temp/obsh-20261116-neta-003.log`.
Only the corrected administrative driver is copied; no artifact rebuild or White
Lion repository pull is needed. Native result is pending.

Neta-002 reaches rank-output validation but fails because the original parser
allows only rank markers, rejecting the new declared network witness records.
All recorder/cleanup/rollback checks pass. The corrected opt-in parser validates
both closed frame types; tests now execute actual local shell/exec/staged-script
composition as well as hostile frame substitutions. Updated portable verification
is pending; do not reuse neta-002. No native rebuild is needed for this driver fix.

The user reports the corrected staged-file regression module passing. Fresh
`temp/slurm-observer-network-actors-002-inputs.json` selects ID
`obsh-20261116-neta-002`, retaining all neta-001 artifact hashes and actor-control
selection. The Mac stages the corrected driver and explicitly0444 worker source;
no rebuild or White Lion pull is required. Use the wrapper procedure below with
the new002 input/log names. Native outcome remains pending.

The read-only work audit now confirms the staging cause on every host: root-owned
worker0400, Python EACCES on script open, and baseline return code2. Earlier file
denied/missing diagnostics are deliberate file-control outcomes. No retained
permissions were changed. Await the new staged-file regression result before a
fresh native ID; do not reuse neta-001.

Neta-001 failed before baseline completion on all four nodes; collectors,
observer cleanup and original plugstack restoration passed. Read-only diagnostic
`temp/slurm-observer-network-actor-audit-001.yml` reads only retained bounded
baseline logs (checking their manifest hashes) and worker metadata. It submits
no work and changes no target files. Source staging is corrected to set0444
explicitly despite private umask0077; portable verification and native cause
confirmation are pending. Fresh native ID is required after those checks.

The user reports the updated network-controls, native-driver and passive-capture
test modules passing on the Mac, with the Linux refusal test explicitly gated.
Prepared `temp/slurm-observer-network-actors-001-inputs.json`: fresh ID
`obsh-20261116-neta-001`, actor controls enabled, all artifact selections unchanged
from passing net-004. On the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @temp/slurm-observer-network-actors-001-inputs.json \
  > temp/obsh-20261116-neta-001.log 2>&1
echo "qualification_rc=$?"
```

The wrapper stages the changed administrative driver directly from the Mac; no
new Python archive/native object build or White Lion repository pull is needed
for this test. Native actor qualification remains pending.

Portable-test correction: the saved Mac failure occurred at the deliberate
non-listening TCP connect, which timed out instead of returning ECONNREFUSED.
TCP/UDP traffic now has a separate `traffic-only` test mode; the real refusal
test is Linux-gated. Native driver arguments never select traffic-only, and
native replay still requires the actual Linux errno111 connect record. A held
port or printed witness alone cannot satisfy this check. No timeout is reclassified
as a refusal, denial or success. The loss regression also now constructs an
internally consistent failed terminal (4 observed,3 submitted,1 reservation
failure) so the attribution join, rather than fixture construction, rejects it.

The native qualification driver has an opt-in
`observer_network_actor_controls: true` / `--network-actors` mode. It requires
clean passive capture and is separate from filesystem-recorder fault injection.
It uses the already built receive-accept-002 BPF objects and relative-peer-001
Python runtime. Only the administrative driver/playbook changes; no new sensor,
archive rebuild, installed service promotion or measured-workflow adapter change.

The root-staged read-only test program uses loopback and held ephemeral ports.
Each ordinary Slurm rank performs TCP connect/accept/echo, a deliberately refused
connect to a held non-listening socket, and UDP send/receive. It does not contact
external systems or request observation permission. Healthy/paused-receiver rank
notices are joined to existing fork/exec/exit and successful-exec sources before
network checks. Work output supplies port witnesses, never platform actor truth.
The kernel PID/TGID, UID, cgroup, complete call interval and actual endpoints must
agree. TCP connect/send/receive also require one socket cookie and network
namespace across producers. Each checked operation must have a unique role/raw
ordinal reference; repeated ambiguous observations fail rather than choosing one.

A direct child of the administrative driver runs30 iterations as the same user,
outside the allocation, overlapping the healthy rank control. The driver retains
its actual child PID and parent PID. Independent native fork, paired execution
and exit records must prove that lifetime and UID; matching printed PID text is
insufficient. Its network records must be observed while selected ranks are alive,
and remain outside their selected control result. All unselected source records
are retained. Cleanup controls only that exact owned child, not an inferred PID.

Portable tests pass by user report; native qualification
is pending. Prepare a fresh input file from net-004 with
a fresh ID and `observer_network_actor_controls: true`, preserving exact artifact
pins. Do not reuse a completed ID. Execute through the documented Mac wrapper
on nodes4–7. This test does not establish DNS activity, network-recorder death
independence, general workflow attribution, container context or scientific
measurement. Those gates remain separate.

## Net-004 outcome reviewed — 2026-11-16

Local receipts `temp/obsh-20261116-net-004-white-lion-node{4,5,6,7}.json`
report pass for jobs14603/14604/14602/14605 respectively. All recorder exit codes
are0; network replay passes, with exact submission/receive/write count agreement
and no reported pending/ABI/ring/write loss. Work, deliberate exit7, cancellation,
observer cleanup and original plugstack restoration pass. Failed IDs are retained.
No installed-service promotion or full workflow qualification follows from this
scoped test. Next controls require known network actors, unrelated activity and
network-recorder failure; zero DNS records are not a DNS coverage claim.

## Optional socket address correction — 2026-11-16

The actual corrected build is `network-socket-subtree-20261116-receive-accept-002`.
Its shutdown BPF is
`e3809724acca6917a715afac7bbf8d074ef8ca9ce7e6b43d5d0548bad79fd765`;
transfer BPF is
`7de3d28f3aa4cdae4cc9feba9ca2354bef32e5192d3cf52951f3f6f2b53cdea4`.
Collector hashes are unchanged (`1e283fb5…` and `9c3b980b…`, full pins below).
Provenance is `54fa633d9e97960ece7b7785a7cf5b8e3169cf27a9b47c5cd200bcf3a5781e94`;
source manifest is `3c7bd77e87a4dfde306ee7d5fac38f7f8677077b8204766f77cd179ca87bead9`.
Build receive-accept-001 had unchanged prior BPF/source hashes and was not selected
for the next qualification. Fresh local inputs
`temp/slurm-observer-network-004-inputs.json` bind build002 and ID
`obsh-20261116-net-004`, preserving the previous runtime, DNS, filesystem and hook.

Native net-003 finished its work, cleanup and exact plugstack restoration on
nodes4–7, but transfer sources remained incomplete. All four report 54
peer-user-read failures with context28162: recvmsg returned a nonnull name pointer
and zero name length. ABI rejections are now zero. Each source also reports52
pending updates; the accept4 entry handler rejects legal omitted address buffers.
That source defect is corrected, but its contribution to the native count remains
to be confirmed. Node5 additionally reports six submitted events not received;
do not assume the optional-address corrections resolve that discrepancy.

The user reports all five requested focused regression modules passing. Rebuild
the native socket artifacts after transferring this source change to White Lion:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261116-receive-accept-001
```

Use a fresh label if that destination exists. The Python runtime remains
`slurm-observer-20261116-relative-peer-001`, hash
`e6ab868a08745056cb553f42fd52a355acd2db4b5f7f0e285213f61b6de646f2`.
Only the native producer source changed. Bind actual new build hashes before a
fresh net-004 run; never reuse net-003 or invent hashes. No native pass yet.

## Relative Unix and peer-reason native run net-003 — prepared 2026-11-16

The user prepared socket build `network-socket-subtree-20261116-relative-peer-001`
and matching Python runtime `slurm-observer-20261116-relative-peer-001`.
Native pins:

- Shutdown collector `1e283fb5cf39514e764e4ac68e40b829b696444118c42a4d258cd77a5fa3184b`;
  BPF `890e209a1302a9cdd0f146f75d0c90628425390a2d7cefd0c2bd745596d5b312`.
- Transfer collector `9c3b980bc351237269cbdbc7a7716de816840790edefd6c64b91c132a84a71a5`;
  BPF `e3f01aa1539ce3005f7a8353580c80b2ad7a4d893b0befb43774dc21f6fcdb22`.
- Socket provenance `5a5dc4c694abee3258ecebed05c121d6c7bf03c5c3df607459a6aca17f5fa59d`;
  source manifest `d7999defab5095b486d9c758d6945ea1aca9a8e07aeea7fd25a85bb2228572f9`.
- Runtime `e6ab868a08745056cb553f42fd52a355acd2db4b5f7f0e285213f61b6de646f2`;
  provenance `f06daf9c4108696fb2102efa32d9cf554dd46f05e373507ca7cc858f5b098fbc`.

Prepared `temp/slurm-observer-network-003-inputs.json` uses new ID
`obsh-20261116-net-003`, the exact new runtime/socket pins, and unchanged hook,
DNS and corrected filesystem selections. On the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @/Users/di54nuv/CodeBase/Container_Vulner/temp/slurm-observer-network-003-inputs.json \
  > temp/obsh-20261116-net-003.log 2>&1
echo "qualification_rc=$?"
```

This bounded run checks native relative-name recording and diagnoses still-open
receive-peer failures. A failed qualification remains possible and must remain
failed when source loss is reported. The current driver exports recorder outcomes
and error tails to local receipts automatically; read its peer-context reason
counts before choosing a receive-path fix. No separate remote audit should be
needed for ordinary source errors. Native success is not assumed from build or
portable tests, and no full workflow/attribution claim is made.

## Net-002 relative Unix names and peer-read diagnosis candidate — 2026-11-16

The user reports all seven requested focused portable modules below passing.
Fresh Python archive/socket builds and native receive-loss investigation remain
pending. This does not establish that the outstanding source loss is resolved.

Read-only diagnostics now retain exact rejected bytes. The current rejections
contain valid relative Unix names (`public/pickup` and `public/qmgr`), not the
earlier malformed unnamed length20 shape. The collector and typed raw endpoint
validator incorrectly required pathname addresses to start with `/`. The
candidate admits actual pathname bytes while keeping empty/NUL/padding rules
strict. It never prepends a directory or derives an absolute endpoint identity
from network namespace/name alone. Raw encode/decode preserves the observation;
canonical identity/normalization explicitly refuses missing relative path context.

Transfer streams also report peer read failures31–53 and pending update failures;
these are separate unresolved loss, not fixed by the pathname correction. Added
a bounded diagnostic map for reason/call shape. It distinguishes failed message
header reads, inconsistent name/length pairs, changed pointers and failed
socklen reads. It retains only presence flags/family/operation, not pointer values.
The collector exports those counters to stderr; all original loss counters and
clean-admission rules remain unchanged.

Run on the Mac:

```bash
python -m pytest -q \
  tests/ambit/test_network_socket_relative_path.py \
  tests/ambit/test_network_socket_peer_failure_context.py \
  tests/ambit/test_network_socket_endpoint_replacement.py \
  tests/ambit/test_network_sensor_records.py \
  tests/ambit/test_network_socket_operation_v03.py \
  tests/ambit/test_network_operation_normalizer.py \
  tests/ambit/test_slurm_observer_native_qualification.py
```

The new C test creates a real relative Unix socket connection, then executes the
production validator on its record shape. Python tests require raw/JSON roundtrip
and explicit refusal to invent canonical identity. Separate C tests execute the
diagnostic key/update/message-status helpers; these do not prove BPF attachment
or establish the live cause of the remaining peer-read failures.

After portable passing/source transfer, this candidate needs both a fresh socket
sensor build and Python archive: the raw decoder's admitted pathname domain has
changed. Archive9757780a must not be reused with these new relative-name-capable
collectors. DNS native binaries and filesystem BPF are unchanged. Native controls
remain pending and the receive-loss issue remains open; do not start another
full native test using old pins or claim net-002 complete.

## Socket endpoint correction native retest net-002 — prepared 2026-11-16

The user built `network-socket-subtree-20261116-endpoint-replacement-214511`:
shutdown collector `95c08a892bcbcb60c7d1e9ffdba13a40ba877a4fb3507f2ca8b55b975e9be7c3`,
transfer collector `74a925e93bd066b3d518cb3985baac68551f7874e24906fb5dfd47f2d221ad3a`,
shutdown BPF `4741d8a3d90312737e4dd5c6c81cd98f9c74db33b8849826c8204cacf6048ff5`,
transfer BPF `11cdfcdb979000758d2480f728760f68d3fbacaf352d31bf13ae0c7a99d85e4c`,
build provenance `e9afe283cc256f16a4bff2b3bca3837bd3130bbd21bacfd0fa822263dab1e697`,
source manifest `7f1b3ec94caabb3efa64b52ab9bacd26bc3c242042cedda2d5f3096795ef3c7f`.
Build success is not verifier/native qualification. Prepared
`temp/slurm-observer-network-002-inputs.json` changes only the test ID and these
socket artifact paths/pins from net-001. Python runtime9757780a, DNS, corrected
filesystem inputs, scope and source-health requirements remain identical.

Run on the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @/Users/di54nuv/CodeBase/Container_Vulner/temp/slurm-observer-network-002-inputs.json \
  > temp/obsh-20261116-net-002.log 2>&1
echo "qualification_rc=$?"
```

No additional source pull, archive rebuild or installed-service promotion is
needed. Keep net-001 intact. Review closure/counters and strict semantic replay;
do not assume the separate node7 rejection or pending-update counters resolved
from the portable pass. This remains startup/source-health qualification, with
controlled workflow network actor/fault gates still separate. Result pending.

## Socket endpoint replacement candidate after net-001 diagnostic — 2026-11-16

The user reports the focused portable regressions below passing. Native rebuild
and qualification remain pending; portable execution does not establish BPF
verifier acceptance or live kernel endpoint correctness.

Reviewed the four read-only diagnostic reports. Transfer collectors reject malformed
Unix receive endpoints on all hosts: unnamed kind4 carries stale length20/address
bytes. Node7 also rejects a connection record whose complete rejected bytes were
not retained by the old diagnostic. All source manifests verify; work/rollback
remain passed, while native recording remains unqualified.

The source candidate fixes shared producer endpoint replacement, not validation:
reset kernel-derived endpoints before rebuilding them; copy only declared abstract
name bytes; handle a two-byte Unix address canonically; preserve verified peer
state when receive reports no new name; do not invent Unix identity for short
non-Unix names. Both recvfrom and recvmsg use the same helper. Full pathname
buffers retain conservative truncation. The collector keeps strict ABI validation
and now reports up to eight rejected raw records as hex in protected stderr,
outside the accepted raw stream; all rejection counts remain retained.

On the Mac, run:

```bash
python -m pytest -q \
  tests/ambit/test_network_socket_endpoint_replacement.py \
  tests/ambit/test_network_socket_operation_v03.py \
  tests/ambit/test_network_socket_udp_connect.py \
  tests/ambit/test_network_socket_local_wildcard.py \
  tests/ambit/test_network_socket_subtree_sources.py \
  tests/ambit/test_network_channel_dynamic_capture.py
```

The new C regression executes production endpoint helper bodies and the real ABI
validator against dirty/reused memory, short/absent/abstract/pathname addresses,
truncation, missing peer reads and the retained malformed record shape. It models
kernel memory access helpers, so it cannot qualify BPF verifier or live reads.
After portable passing and source commit/transfer, rebuild only the changed
native socket producers on White Lion:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh \
  "20261116-endpoint-replacement-$(date +%H%M%S)"
```

The Python archive9757780a and DNS producer formats remain unchanged. Wait for
actual new collector/BPF hashes before preparing a fresh native test ID. Neither
net-001 nor its raw records may be overwritten. Native resolution of node7's
connection rejection and transfer pending-update counters is not yet established.

## Native six-source startup and replay test net-001 — prepared 2026-11-16

The user built `slurm-observer-20261116-network-211725` reproducibly:
runtime `9757780a3db85179e480f39dea48af74c6648f191d9daa2f986d0f0192bef037`,
hook `2f497288118906c3616bbbf82693e5148c978a18106f5b42d0638a3829ae51f8`,
provenance `b272ce90a46985c4c82110d1a8f779238cc046b39a8cf2dd8f27f68217ee6ffa`.
The directly staged driver/playbook now requires explicit network producer inputs
for passive mode. All three collector/BPF pairs are staged under a fresh root
qualification directory, mode0555/0444, verified by SHA256, then named in a closed
root-local `network-inputs.json`. Its exact staged bytes are hashed before the
driver reads them. Wrong/missing roles, subjects, paths, modes or hashes fail
before allocation; no installed network-role substitution or profile promotion
occurs. The same v0.3 profile validation and network semantic replay as the
independent owner are used. Source loss/unsupported topology remains failure.

Prepared `temp/slurm-observer-network-001-inputs.json` selects:

- Runtime above and fresh ID `obsh-20261116-net-001`.
- Corrected filesystem BPF `d38592ef93bdde6ade8e4341b9b8dad64ba05ff169f204efa196249a64fed706`.
- Existing socket build `network-socket-subtree-20261116-udp-connect-001`:
  shutdown collector `6c4bbf22c91e43e8a3e493b67dd382c63f605953f8e2001f115aac2bfbf156e5`,
  transfer collector `093870e783ac02c1eedacb9838d81aba4b25c1a3fb17d290f86e37e9bff7ec72`,
  shutdown BPF `93b6e7305cedf087e99c4db0dd4dac79b0f9bc7657e0ba20f77e30983596d56e`,
  transfer BPF `5edd5f87fc24b55ebc2178207fc382ffe22dee341580ddb4308c42212ce413d7`.
- Existing DNS build `network-dns-dynamic-20261111-dynamic-dns-004`:
  collector `26c5bebc0ec44649f61850a8266c61d9a134bb4304ea1e1485f37591ff09c4bd`,
  BPF `2a63f758732f839c3db786e8e33e27afa51b6fb7e1d1fae53bb61f59b40d3a9e`,
  explicit DNS port53.

First run on the Mac:

```bash
python -m pytest -q tests/ambit/test_slurm_observer_native_qualification.py
```

If this passes, run from the repository on the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @/Users/di54nuv/CodeBase/Container_Vulner/temp/slurm-observer-network-001-inputs.json \
  > temp/obsh-20261116-net-001.log 2>&1
echo "qualification_rc=$?"
```

No archive rebuild or White Lion pull is needed for these administrative-driver
changes. This first six-source native control checks readiness, protected input
selection, raw closure, existing network decoder/loss replay and the earlier
rank/file/work/rollback controls. It does not yet prove controlled workflow
network actor attribution, DNS completeness, recorder-crash independence for each
network source, whole-workflow coverage or overhead. An empty clean network
source cannot establish non-applicability. Results are pending.

## Six-recorder observer source candidate — 2026-11-16

The user reports all seven requested portable modules below passing. Next is a
fresh observer archive built from the committed source, followed by explicit
native input preparation. Previously built network native artifacts may be used
only with their exact retained paths/hashes; no installed-role substitution is
permitted. No six-source native pass has yet been established.

The new capture owner requires operator profile/session v0.3. It pre-arms process,
successful-exec, filesystem and the three existing network producers. New pinned
roles are `network_dns_collector`/`network_dns_bpf`,
`network_connect_shutdown_collector`/`network_connect_shutdown_bpf` and
`network_lifecycle_transfer_collector`/`network_lifecycle_transfer_bpf`, each with
a matching `_sha256` field, plus bounded `dns_server_port`. The socket producers
must be the existing subtree builds, not the older exact-cgroup collectors.

On the Mac, run:

```bash
python -m pytest -q \
  tests/ambit/test_slurm_observer_capture.py \
  tests/ambit/test_slurm_observer_zipapp.py \
  tests/ambit/test_network_dynamic_runtime_linux.py \
  tests/ambit/test_network_dynamic_runtime.py \
  tests/ambit/test_network_channel_dynamic_capture.py \
  tests/ambit/test_network_dns_dynamic_capture.py \
  tests/ambit/test_slurm_observer_native_qualification.py
```

These tests include actual subprocess readiness/failure/continuation controls
with deliberately invalid sensor payloads, plus separate semantic replay fixtures
using the existing native decoders. Their passes cannot qualify Linux attachment
or network attribution. The explicit platform fixture is test-only and rejected
by native-source replay. Network context construction is shared with the existing
Linux backend; raw formats and operating points do not change.

Next, prepare a fresh observer archive and explicitly pinned native network
inputs/control procedure. The fs-002/fsf-001 procedures below are retained v0.2
history; do not substitute a v0.3 archive into those three-source inputs. A v0.2
profile is rejected by the new live owner. Historical source packages retain
their original archives for replay. Installed services are unchanged. Native
six-source qualification, controlled network actor attribution and recorder
failure remain pending.

## Filesystem failure test fsf-001 completed — 2026-11-16

The user reports `qualification_rc=0`; four saved reports confirm the expected
recorder failure with successful work on jobs14587/node4, 14586/node5,
14589/node6 and14588/node7. Step6 completes with two ranks/exit0 per host;
AMBIT exits65 and retains incomplete evidence. Step7 preserves deliberate exit7,
cleanup is confirmed and original Slurm configuration restored on all four hosts.
The procedure below describes this completed test. Do not reuse fsf-001 or its
output destinations. This pass does not admit the raw filesystem prefix as a
clean capture or establish full workflow observation.

## Native filesystem-recorder interruption control — prepared 2026-11-16

The administrative driver supports explicit `observer_filesystem_failure=true`
only with passive capture enabled. It runs the existing six bounded controls,
then starts a separate two-rank shell step with a declared ten-second sleep.
After both ranks emit start markers, it checks the observer unit configuration,
actual filesystem child parent/UID/executable/full command and Linux pidfd target.
Only that owned recorder receives SIGKILL. No workload PID, process group or
cgroup is signalled. Both ranks must finish normally afterward and independent
Slurm accounting must confirm that step's success. Deliberate exit7 and original
configuration restoration remain required. The sleep belongs to the fixed
engineering test program, not an observation pause added to ordinary workflows.

Expected observer outcome is exit65, filesystem returncode-9 and explicit
incomplete recording, with process/successful-exec peers closing normally. The
filesystem raw prefix stays retained and hashed; no missing native terminal or
trailing record bytes are reconstructed. This is an independence/failure test,
not a clean filesystem capture or a complete measurement.

Run the following portable tests first on the Mac. The actual pidfd signal tests
run only on Linux; a Mac skip does not qualify that operation.

```bash
python -m pytest -q \
  tests/ambit/test_slurm_observer_native_qualification.py \
  tests/ambit/test_slurm_observer_capture.py
```

After passing, use the prepared fresh-ID inputs on the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @/Users/di54nuv/CodeBase/Container_Vulner/temp/slurm-observer-filesystem-failure-inputs.json \
  > temp/obsh-20261116-fsf-001.log 2>&1
echo "qualification_rc=$?"
```

Inputs retain the fs-002 candidate runtime/BPF pins and select new ID
`obsh-20261116-fsf-001`. Only the directly staged driver/playbook changes;
no archive rebuild, source pull or installed-service promotion is required.
The scoped results have been reviewed and pass as recorded above.

## Native fs-002 completed; do not repeat its ID — 2026-11-16

The user reports `qualification_rc=0`; all four saved receipts were reviewed.
Jobs14582/node4, 14585/node5, 14583/node6 and14584/node7 verify sixteen selected
actors with one successful, denied and missing-file operation each. Corrected
candidate device/inode identity checks pass, as do receiver/work controls, exit7,
observer cleanup, owned allocation cancellation and exact plugstack restoration.
The commands below describe that completed run; neither its ID nor its output
paths may be reused. The installed profile remains unchanged. Next qualification
is interruption of the actual filesystem recorder while independent work runs.

## Filesystem candidate selection for native test fs-002 — 2026-11-16

The user rebuilt `filesystem-sensor-20261116-device-identity-204846`:
BPF `d38592ef93bdde6ade8e4341b9b8dad64ba05ff169f204efa196249a64fed706`,
collector `2e14278242d37125e25d48c19add5aa512051f68fcd2cfeb484767bf067358e3`,
provenance `d25cd8d04aa4ae289897f2e0cde1750cc83a0ab28c931401ac6f95e1540e5764`.
Build completion is not native qualification. The native driver now accepts an
optional qualification-only filesystem BPF candidate and SHA256 together. The
playbook stages it as root-owned0444 under the fresh qualification assets,
checks its hash before execution, and passes the exact protected path/pin.
Other installed sensor inputs remain selected. The resulting capture profile
and `filesystem-candidate.json` retain both old and new selections; neither the
installed profile nor cluster services are updated by this selection.

First run on the Mac:

```bash
python -m pytest -q \
  tests/ambit/test_filesystem_kernel_device_identity.py \
  tests/ambit/test_slurm_observer_native_qualification.py
```

After passing, the same Mac can stage the reviewed updated driver directly;
no Python archive rebuild or White Lion source pull is needed for this driver
change. Test inputs are runtime build
`slurm-observer-20261116-filesystem-202515` (runtime SHA256
`d749ce2f8f31161a5cb2027d0cbb35a1d770434f34b13aca35d4faf8443db6d1`,
hook `2f497288118906c3616bbbf82693e5148c978a18106f5b42d0638a3829ae51f8`),
the candidate BPF above, passive capture enabled and fresh ID
`obsh-20261116-fs-002`. The prepared local extra-vars file is
`temp/slurm-observer-filesystem-002-inputs.json`; its `observer_control_filesystem_bpf_source`
and `observer_control_filesystem_bpf_sha256` select the candidate explicitly.

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e @/Users/di54nuv/CodeBase/Container_Vulner/temp/slurm-observer-filesystem-002-inputs.json \
  > temp/obsh-20261116-fs-002.log 2>&1
echo "qualification_rc=$?"
```

The acceptance check remains device/inode plus independently verified actor
lifetime/UID/cgroup and distinct success/denial/missing outcomes. This candidate
run passes its declared scope as recorded above; failed fs-001 raw records remain unchanged.

## Three-source observer candidate: filesystem integration — 2026-11-16

The current capture owner and native driver require capture profile/session
v0.2, including pinned filesystem collector/BPF artifacts. The existing archive
`f7f7d167ff65cb9f97ccf9cc7e498814aabcca4976c1ddd046a09d8b44111203`
implements the earlier two-source v0.1 control. Do not run the updated driver
with that archive or reuse test003's output destination. The procedure below
records the completed historical test003, not a command for this candidate.

First run the focused portable regressions on the Mac:

```bash
python -m pytest -q \
  tests/ambit/test_slurm_observer_capture.py \
  tests/ambit/test_slurm_observer_native_qualification.py \
  tests/ambit/test_slurm_observer_zipapp.py \
  tests/ambit/test_filesystem_channel_runtime_linux.py \
  tests/ambit/test_filesystem_sensor_capture.py \
  tests/ambit/test_filesystem_process_binding.py
```

After these pass and the source is committed/transferred, prepare a fresh
`scripts/prepare_slurm_observer_v01.sh` build on White Lion. Record its actual
artifact hashes before setting new playbook inputs and a fresh qualification ID.
The native control adds three declared shell file-open operations to the test
program, identically across receiver cases. Root-created allowed/denied witness
objects remain held open through replay; a third path is absent. Successful
opens require matching device/inode plus independently verified actor lifetime,
UID and cgroup. Denied/missing attempts retain their actual errno and requested
path, without claiming a file-object identity. These are engineering controls;
ordinary workflow commands and the scheduler/container launch chain are not
rewritten. Native filesystem recorder-crash and full-workflow coverage remain
separate pending gates. No new native pass is claimed by this source change.

## Historical two-source native test003 — 2026-11-16

The user built `slurm-observer-20261116-passive-capture-001`; both archives matched
SHA256 `f7f7d167ff65cb9f97ccf9cc7e498814aabcca4976c1ddd046a09d8b44111203`.
The hook remains `2f497288118906c3616bbbf82693e5148c978a18106f5b42d0638a3829ae51f8`;
build provenance is `e7e994c86240179988501098f5b52bbda03846dd1f8990abd7e029fd3b952795`.
The Mac stages the updated qualification driver directly; this procedure requires
no additional White Lion rebuild. First run the changed driver's regressions:

```bash
python -m pytest -q tests/ambit/test_slurm_observer_native_qualification.py
```

If they pass, run on the Mac:

```bash
AMBIT_ANSIBLE_LIMIT='white-lion-node4:white-lion-node5:white-lion-node6:white-lion-node7' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/slurm_observer_native_qualification_v01.yml \
  -e observer_native_controls_approved=true \
  -e observer_capture_passive=true \
  > temp/obsh-20261116-003.log 2>&1
echo "qualification_rc=$?"
```

The explicit passive flag selects the existing whole-node cgroup subtree as this
engineering control's raw scope. Before allocation, the driver reads the effective
installed launch service's profile path and hash, verifies that protected source,
retains it, and constructs a fresh closed operator profile from the actual pinned
collector/probe bytes. No stale installation path or workflow name selects them.
It checks space, native scope probing, unit freshness and collector readiness
before requesting the one exclusive allocation. No task cgroup is created or
changed by AMBIT; unrelated subtree events remain separate raw observations.

The observer and its collector children run in one temporary observer-only
systemd service with a six-minute limit, no restart, and `KillMode=mixed`:
the owner normally stops its collectors in order; the service manager cleans up
remaining observer processes after failure/timeout. Its unit command, profile pin,
root identity and stop policy are checked before cleanup. Slurm work is outside
this service. Existing cluster services are read, not restarted or reconfigured.
See the [systemd-run lifecycle](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html)
and [unit cleanup semantics](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html).

The same six Slurm command/receiver cases and explicit exit7/cancellation checks
remain. Recording begins before allocation, not in response to rank notices.
After the work and owned allocation finish, the driver stops its observer unit,
verifies the session manifest, decodes both native streams and requires their
existing clean-source/loss checks. Healthy/resumed callback-selected ranks must
join unique corroborated kernel execs inside observed fork/exit lifetimes on the
same host/boot. Timestamp proximity or PID/path resemblance alone cannot pass.
Available post-exec arguments must agree; unavailable arguments stay unestablished.
Startup/background unmatched observations remain counted. This does not establish
complete workflow membership or content/image identity.

Native reports go to `temp/obsh-20261116-003-white-lion-node{4,5,6,7}.json`.
Raw evidence remains root-private under the corresponding qualification ID,
including the operator profile, source discovery, preallocation readiness,
temporary unit receipts and `passive/` native streams. Original plugstack bytes
are restored. No raw files are sealed if observer shutdown cannot be established.
Do not rerun this ID after any failure or uncertain allocation response.

Test003 passed on all four hosts: sixteen selected rank execs and argument vectors
were verified; observer and allocation cleanup and original configuration
restoration were confirmed. The broad source inventories also contain one
unresolved process-exec record per host; do not silently discard or attribute
them. A read-only audit of those existing records is prepared in
`temp/slurm-observer-capture-audit-20261116.yml`, with reports saved per host
under the same `temp/slurm-observer-capture-audit-20261116-` prefix. It verifies
the original runtime/helper pins and manifests, replays both sources and reports
actual event metadata and recorded collector-PID relationships without rerunning
work or changing source files.

The read-only audit passed on all four hosts and identifies the four records as
the recorded successful-exec collector's own startup before readiness, with native
fork/exit and protected PID-role support. Preserve these records as unpaired
pre-ready observer infrastructure; they are not missing selected rank executions
and are not converted into invented successful-exec object observations.

This pass is limited to these process/successful-exec
and hook controls; remaining channels, owner-crash/fault coverage, multi-node
MPI/container workflows and full attribution remain open P0/P1 obligations.

## Pre-armed passive collector owner: source verification — 2026-11-16

The complete observer archive now includes `src.ambit.slurm_observer_capture`.
It is an independent operator CLI, separate from the notice receiver. It uses
the existing native process/successful-exec binaries, not new kernel probes.
First run on the Mac:

```bash
python -m pytest -q \
  tests/ambit/test_slurm_observer_capture.py \
  tests/ambit/test_slurm_observer_zipapp.py \
  tests/ambit/test_slurm_observer_service.py \
  tests/ambit/test_process_channel_runtime_linux.py
```

The source-complete archive test executes this module's help through an isolated
interpreter with the archive on its import path. Existing archive invocation for
the notice service remains unchanged. A newly built archive is required to use
the new capture module; previously qualified archive bytes remain unchanged.
The native build now also checks the packaged capture CLI before publication.
After source tests, commit/push the reviewed change and pull it on White Lion
before preparing a new observer archive. Do not reuse the earlier service hash
as if it contained this new source module.

Root deployment must supply a protected canonical capture profile and its hash,
a fresh output boundary/session ID and optionally an owned readiness pipe. Both
existing collectors must be ready before the operator admits the trial. The
profile's existing subtree is an explicit capture scope, not workflow identity;
there is no job/rank input or runtime invocation requirement. Native directory
identity, observed collector exits, partial files and actual output allowance
overshoot are retained. A source error never issues a job or worker signal.
Session stop affects only owned collectors. A polled byte allowance is a soft
limit, not a promise of zero overshoot or a replacement for storage capacity.

The observer CLI is Linux/root only. Portable controls use actual subprocesses
implementing readiness and output behavior, explicitly not BPF fixtures claiming
native events. The native procedure must still establish the chosen existing
scope, source context/counters and exact event relationships across actual Slurm
steps before production selection. Do not infer a full seven-channel observation
path or workflow attribution from lifecycle completion. No new native rollout
or paired workflow rerun is authorized by portable test success alone.

## Observation-only Slurm hook native controls — 2026-11-16

`slurm_observer_native_qualification_v01.yml` is an administrative engineering
test, not the experiment runner or a scientific workflow. It uses the existing
`slurm-observer-20261116-independent-001` plugin/service byte pins. The Mac stages
the qualification driver directly; no White Lion rebuild is needed for this test.

The hook-only procedure passed as test002. Preserve that result and ID; the
current combined collector procedure is test003 above. Hook-only mode remains
available by explicitly selecting `observer_capture_passive=false` with a reviewed
fresh ID and artifact pins, not by rerunning completed test002.

The approval variable explicitly selects temporary configuration replacement.
Each host must be idle and have the exact reviewed AMBIT-only plugstack SHA256
`2394e611361525af2b206d78ddb73f70b9f5e1562fe768713d9519e41f38ff57`.
Other configuration bytes, included site plugins, reused IDs or busy nodes are
refused. Read-only layout reports established that `/etc/slurm` is the actual
non-symlink Slurm-administration directory: owner/group `slurm` UID/GID128, mode
0755 on all four hosts. The driver explicitly binds that one parent path to the
reviewed service-account UID/GID and requires the installed `slurm` account to
match. Other ancestors, artifacts, configuration file and private evidence keep
their original ownership checks. No directory ownership or permissions are
changed. The ancestry checks run before allocation and before each replacement;
Ansible checks the same declared layout before fallback restoration.

The default fresh ID is now `obsh-20261116-003`. Preserve failed test001: it
refused directory ownership before changing the configuration, and its four
allocations were cancelled. Do not reuse that ID.

The driver requests one exclusive, five-minute, single-node/two-rank
allocation as `user_srishti`, with one submission only and a durable receipt.
Exclusive allocation prevents unrelated work from using the node during this
configuration test; it is not an AMBIT requirement on ordinary measured jobs.

Within that allocation, the test temporarily removes the legacy AMBIT gating
line and selects an optional notice-only hook. It compares the same shell/child
command with no hook, a healthy receiver, missing receiver, confirmed receiver
SIGSTOP, confirmed receiver SIGKILL and byte-budget exhaustion. It pauses only
the test receiver, never a worker. Actual task output must corroborate both rank
identities; healthy/paused raw notices must join exact job/step/rank/host/boot and
unmodified argv. Retained `sacct` records independently corroborate six successful
steps and the separate deliberate exit7 step. Polling reads are retained; no job
mutation is retried after an uncertain response.

The driver restores the exact original configuration before explicitly cancelling
its own allocation. Ansible separately inspects/restores only reviewed test bytes
in an `always` block; unexpected administrator changes are not overwritten.
No slurmd restart, MPI/Apptainer option change, global promotion or new collector
family is part of this test. The original configuration, raw command outputs,
receiver records, outcome checks and SHA256 manifest remain in root-private
`/var/lib/ambit/qualification-evidence/obsh-20261116-002` on each host. Mac receipts
are `temp/obsh-20261116-002-white-lion-node{4,5,6,7}.json`. Never rerun this ID;
inspect saved allocation receipts after failure and use a reviewed fresh ID only
after confirming no uncertain mutation remains.

A pass qualifies only these real hook/receiver controls. Existing kernel
collectors are not armed, the legacy configuration is restored, whole-workflow
attribution is not qualified, and P0-A remains open pending production collector
integration and the remaining native workload/overhead gates.

## C1 two-source native controls — 2026-11-14

`native_execution_qualification_v01.yml` is a temporary qualification runner on
the login host, not a workflow launcher. It runs `/usr/bin/true`, ordinary
unprivileged Apptainer `/bin/true`, and a two-second host program while stopping
its successful-exec collector. It uses existing process and successful-exec
binaries; no permission collector, exec-stop tracer, MPI, service update or
cluster rollout is involved. All three controls must pass independent replay.
Only the separately declared 30-second workload deadline or explicit harness
cancellation can terminate a released subject. Collector exits do not do so.

First run the portable tests in [the C1 page](42_c1_evidence_feasibility_20261113.md#bounded-native-runner-implemented--2026-11-14).
Commit/push the reviewed change and pull it on White Lion before building. On WL:

```bash
build_id="native-controls-$(date -u +%Y%m%d-%H%M%S)"
./scripts/prepare_production_seven_channel_v01.sh "$build_id"
```

Use the printed archive path and SHA256 in a new local file
`temp/native-controls.inputs.json` on the Mac:

```json
{
  "ambit_native_id": "20261114-native-controls-001",
  "ambit_native_runtime": "<printed absolute archive path>",
  "ambit_native_runtime_sha256": "<printed archive SHA256>"
}
```

Then run only through the wrapper:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/native_execution_qualification_v01.yml \
  -e @temp/native-controls.inputs.json \
  > temp/native-controls-20261114-001.log 2>&1
echo "qualification_rc=$?"
```

Every rerun requires a fresh qualification ID and log. The playbook reuses the
explicit pinned installed process profile and successful-exec build; a missing
or changed source stops setup. NFS binaries are fetched as their owning account
before immutable root-owned staging. The existing SIF is read and checked as the
subject account; it is not copied. Inputs and evidence remain under separate
`/var/lib/ambit/qualification-inputs/native-execution-ID` and
`/var/lib/ambit/qualification-evidence/native-execution-ID` directories.

The Mac receives command/replay results and all bounded raw evidence in
`temp/native-execution-ID/`. Inspect `command.json`, `replay.json`, and
`evidence/report.json`; a nonzero return still exports available diagnostics.
No repeated user copy/paste of collector logs should be needed. Input binaries
and evidence are retained for replay; this playbook deletes nothing.
Allow several minutes for setup, two image checks and export; each subject is
bounded to 30 seconds. A pass establishes only these controls, not passive
production integration, exact content/image identity, complete G, MPI or agentic
workflow coverage. Scientific collection remains gated.

## White Lion storage pressure audit — 2026-11-13

The read-only `deploy/ansible/white_lion_storage_audit_v01.yml` collects root
filesystem capacity, top-level disk use, root-owned cache/log candidates, files
larger than 100 MiB in those locations, and deleted files still held open on
login and every compute host. It changes no files or services. Run it from the
local Mac through `run_white_lion_ansible.sh`, with
`AMBIT_ANSIBLE_LIMIT='login:compute'`, and retain the redirected Ansible log.
This explicit limit includes drained node3 and the three runtime-excluded nodes
for storage diagnosis; it does not change their scheduler eligibility.

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
mkdir -p temp
AMBIT_ANSIBLE_LIMIT='login:compute' \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/white_lion_storage_audit_v01.yml \
  > temp/white-lion-storage-audit-20261113-001.log 2>&1
```

Keep that log private and review the per-host `df`/`du` gap, root cache sizes,
large files, and deleted-open file list before planning any deletion or transfer.

Read-only login measurements before root access showed `/` at 19 GiB used of
20 GiB, initially 256 MiB free. Removing a 279 MiB temporary pytest tree from
our interrupted portable run raised free space to about 534 MiB. NFS had about
12 GiB free of 147 GiB; `ambit-private-evidence` occupied 35 GiB and remains
preserved. On nodes4–16, root free space ranged from roughly 1.17 to 12.35 GiB.
The visible Slurm spool was about 3 MiB per sampled node. Accessible `du` totals
on the login and sampled near-full compute nodes were roughly 7 GiB against
19 GiB used by `df`; root-owned or deleted-open bytes remain unaccounted for.
No cache, sealed evidence or old stage was removed based on that discrepancy.

Two staged SIF copies under
`/opt/ambit-workflow-script-qualification/q20261113-authored-slurm-{001,002}`
consume about 1.1 GiB per host. Both copies on login and nodes4–16 independently
hashed to the same pinned SIF digest
`a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4`.
An administrator can assess retirement of the older `001` staging after the
root audit and preservation of its exact file inventory and identities. Its
duplicate SIF bytes need not be copied again to the nearly full NFS; the pinned
NFS source already exists. Removal must target only reviewed obsolete local
staging, never the source SIF or sealed raw evidence. Node3 has not been audited
from this login session because Slurm drains it and direct SSH authentication
did not succeed.

## MPI profile cluster handoff — 2026-11-13

The source checkout now builds reproducible archive
`build/production-seven-channel-mpi-profile-20261113-002/ambit-production-seven-channel-v01.pyz`
with SHA-256 `b095d6f725bca7a122b16ad403a9362bc0a04a56996808697b9a4266bb728aa8`.
It contains the corrected authored P1 MPI step-scratch lifecycle. The prior
`-001` archive is superseded and must not be staged. Direct jobs 14537–14539
on nodes 4–7 passed nominal, deliberate exit 7 and explicit repair; these are
predeployment diagnostics. The cluster-wide gate is still open.
The corrected launcher generates a fresh UUID in the batch shell for each MPI
step and passes it as a rank argument. Local rank zero publishes that value only
after creating a fresh directory; peers refuse stale ready values. Rank zero's
completion wait is bounded by the Slurm job limit rather than a 30-second local
cutoff. A local native rerun of this corrected generation is recorded separately
in the focused MPI design/status pages.
The corrected direct rerun used jobs 14542–14544 on nodes 4–7 and passed
nominal, deliberate failure, repair and per-node directory cleanup checks.

The user has temporarily excluded node3 because of its reported
`SlurmdSpoolDir is full` drain. Its repair is not a prerequisite for qualification
on the remaining 13 compute nodes. Keep node1/node2/node-small excluded for their
runtime mismatch as well. Node3 requires storage diagnosis and an ordinary-job
check before readmission; the other excluded nodes require runtime qualification.
Stage the
exact archive and pinned image on every eligible compute host and login, and
run the playbook only through `run_white_lion_ansible.sh` from the local Mac,
using a fresh qualification ID and the complete eligible inventory limit shown
below. The staged driver must be this same source revision; old archive and
profile digests cannot be reused. Inspect all three retained job receipts,
failure diagnostics, rank markers, checker results, and per-node scratch cleanup.

P0 and P1 need distinct full §4.3 qualification packages. P0 retains site-default
integration and normal scheduler environment. P1 retains containment, clean
environment and explicit binds, adds only its step-local `/dev/shm` scratch, and
must permit the scheduler-allocated inter-node MPI peers while denying unrelated
application network traffic. A P0 direct MPI smoke and P1 direct MPI smoke passed;
neither proves mount/environment/network/device/prior-run isolation or complete
trusted observation. The current authored controller interface has no matched P0
qualification; it must be added and qualified before profile-comparison runs.

The failed diagnostics created private `/dev/shm/ambit-step-diag-JOB-0` paths on
nodes 4–11 for jobs 14529, 14530, 14531, 14533 and 14534. The cluster
operator should inspect and remove
only those exact stale paths after preserving any needed diagnostics; the changed
launcher verified cleanup for jobs 14537–14539. Do not clear arbitrary `/dev/shm`
contents or resume node3 merely by changing Slurm state.

## Authored Slurm interface qualification — 2026-11-13

`workflow_script_submission_qualification_v01.yml` is an admitted bounded native
qualification launcher. Run through the Mac wrapper with explicit
`AMBIT_ANSIBLE_LIMIT='login:compute:!white-lion-node1:!white-lion-node2:!white-lion-node3:!white-lion-node-small'`,
covering the explicitly eligible compute set and login. The three runtime-mismatched
hosts and node3 are excluded from both staging and real Slurm submissions; no upgrade or drain
is performed. Complete inventory must equal eligible plus excluded nodes.
It stages pinned runtime/image/driver/fixtures, requires identical host receipts
and matching Slurm inventory, then submits three ordinary jobs as the unprivileged
workflow identity. No sensors are enabled. See the
[procedure and capacity requirements](43_workflow_authored_commands.md#acceptance-checks-for-this-extension).
Use the corrected MPI `-002` archive pinned above, which already supports explicit
exclusions; this inventory change alone does not require another archive build.
Supply an explicit archive path and digest. New profiles/configuration are administrator-owned and read-only; output
and attempt evidence are private workflow-owned shared directories. Native failure
retains reports and diagnostics locally on the Mac. No existing evidence is deleted.

## Workflow command environment qualification — 2026-11-13

Use `workflow_command_qualification_v01.yml` via the Mac wrapper with the explicit
limit `white-lion-node3`. It stages a fresh command execution environment and runs
ten fixed positive/negative controls as `user_srishti`. Ansible housekeeping and
file witnesses run as root; `runuser` drops to the verified nonzero workflow UID
before importing/executing workflow code. Async modules remain root-owned instead
of requiring cross-user temporary-file ACLs. It does not deploy sensors or
submit a scheduler job. See [the command environment procedure](43_workflow_authored_commands.md#white-lion-qualification-launcher)
for input variables, retained receipts, capacity requirements and limits of claims.
The playbook requires the existing configured Ansible privilege escalation;
permission failures are blockers, not instructions to run workload commands as root.

## Owned-subtree exec-stop native-witness experiment — 2026-11-13

After preflight `20261113-001`, the isolated prototype compares untraced and traced
host/Apptainer `/bin/true` controls. It uses the existing pinned SIF as a fixture;
there is no LAMMPS run, Slurm submission or service rollout. Only fresh owned
subjects are traced. The current installed nonprivileged runtime pins are frozen
in `executable_exec_stop_diagnostic_v01.yml`; changed inputs must be investigated,
not silently accepted. The module refuses privileged runtime inputs and a
setuid-starter installation.

User-run portable regressions:

```bash
python -m pytest -q tests/ambit/test_executable_exec_stop_diagnostic.py tests/ambit/test_executable_exec_stop_witness.py tests/ambit/test_executable_exec_stop_witness_ansible.py
```

After the source is synchronized, build on White Lion with a fresh label:

```bash
./scripts/prepare_production_seven_channel_v01.sh 20261113-exec-stop-witness-001
```

Record its runtime archive SHA256. The Mac launcher requires these explicit
extra variables: `ambit_exec_stop_id`, `ambit_exec_stop_runtime` (the absolute
prepared archive path) and `ambit_exec_stop_runtime_sha256`. Run through the
documented wrapper with `AMBIT_ANSIBLE_LIMIT=white-lion-login`. The launcher
fetches/stages the exact archive and existing pinned successful-exec collector,
BPF object and cgroup probe as root. No native rebuild is needed. It starts the
independent collector before releasing each subject, then launches a separate
tracer worker whose subjects drop to the workflow user, and retains reports under
`/var/lib/ambit/qualification-evidence/executable-exec-stop-ID`.

Create `temp/executable-exec-stop-20261113-002.inputs.json` on the Mac with the
three variables above (new ID `20261113-002`, new archive path, actual new archive
SHA256), then run:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/executable_exec_stop_diagnostic_v01.yml \
  -e @temp/executable-exec-stop-20261113-002.inputs.json \
  > temp/executable-exec-stop-20261113-002.log 2>&1
printf 'playbook_rc=%s\n' "$?"
```

The main report and manifest are fetched to `temp/executable-exec-stop-ID.json`
and `.SHA256SUMS`. Cell reports, native JSONL and stdout/stderr remain in the
remote boundary. A separate invocation replays the externally pinned manifest,
native identities, output hashes and derived comparisons without writing.
Inspect both `diagnostic_rc` and `replay_rc` in the launcher output.
The module's return code 2 means inconclusive and is retained by the playbook;
Ansible success therefore does not mean the mechanism passed. Per-cell limit is
120 seconds plus bounded cleanup; the outer worker has a 145-second bound,
collector readiness/shutdown have 15-second bounds, and the whole capture action
has a 900-second limit. Read-only replay has a separate 120-second limit.
The report records cleanup failure and stops further cells in that case.
Production capture, exact-handle joins and all existing services are unchanged.
This adds independent BPF file-identity replay to the diagnostic; it is not
production authority binding, image binding or complete container qualification.
The prior v0.1 report remains unchanged and cannot establish the new witness gate.

## Executable-identity feasibility prerequisite inventory — 2026-11-13

This is the first step of the authorized two-day TODO 5 checkpoint. Run from the
Mac; it needs no new archive, image copy, container launch or remote checkout
update. The existing wrapper provides its normal trusted root access. All remote
commands are bounded read-only inspections; failures of optional reads are saved
and must be interpreted as unknown, not as a disabled feature. BTF availability
and kernel configuration are prerequisites, not evidence that a mechanism works.

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/executable_identity_feasibility_preflight_v01.yml \
  -e ambit_exec_feasibility_id=20261113-001 \
  > temp/executable-identity-feasibility-20261113-001.log 2>&1
printf 'diagnostic_rc=%s\n' "$?"
```

The report is `temp/executable-identity-feasibility-20261113-001.json`. Existing
reports are refused; use a fresh ID for a necessary repeat. Inspect the report
and per-source return codes even if `diagnostic_rc=0`. No root passwords are
collected by this diagnostic. The shared launcher can still require the site's
normal privilege authorization. Do not alter permissions or security policy to
make an optional read pass. No large measurement log is read or exported.

Portable guards, to be run by the user:

```bash
python -m pytest -q tests/ambit/test_executable_identity_feasibility_preflight_ansible.py
```

These guards constrain the playbook to bounded reads, fresh private local output,
exact host selection and explicit uncertainty; they are not live qualification.

## Controller filesystem-watch integration qualification — 2026-11-13

The shared `controller_capture_qualification_v01.yml` now freezes an explicit
filesystem-scope executable profile v0.2. Rebuild both archives on White Lion:

```bash
./scripts/prepare_trusted_executable_fanotify_v01.sh 20261113-filesystem-scope-001
./scripts/prepare_production_seven_channel_v01.sh 20261113-filesystem-scope-001
```

Use fresh labels if those immutable destinations already exist. Record both
archive digests and build provenance; update the qualification's handoff build
root/digest AND runtime build root/digest/provenance pins. Keep the existing
successful-exec C/BPF and other unchanged sensor pins. An old handoff producer
cannot satisfy the new explicit CLI/schema contract.

Run the existing bounded Apptainer command suite with a fresh qualification ID
from the Mac through `run_white_lion_ansible.sh`, explicitly limited to
`white-lion-login`. Its existing version/exec-image/missing-image controls remain
unchanged. Inspect exact raw/native replay results; no global service promotion
or workload run is needed. This is not the invocation/image or device gate.
If the exact target handle remains absent on a newly mounted image filesystem,
retain the failed evidence and blocker. Do not repeatedly rerun without a new
hypothesis or report the mechanism diagnostic as full Apptainer qualification.

## Bounded scheduler message diagnostic (feasibility only)

For the new **separate-host proof**, build `20261112-feasibility-007` with the
same builder below. Use a fresh ID such as
`scheduler-message-boundary-20261112-006`, pin the newly reported collector/BPF
hashes, retain the login `/usr/bin/scontrol` pin, and add
`"ambit_boundary_separate_hosts": true` to the private input JSON. Run from Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-mgmt \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/scheduler_message_boundary_diagnostic_v01.yml \
  -e @temp/scheduler-message-boundary-20261112-006-inputs.json \
  > temp/scheduler-message-boundary-20261112-006.log 2>&1
```

Both hosts must have the exact pinned Slurm library and permit BPF attachment.
The role on login is `client-only`; no fake daemon PID is supplied. Only login
runs the query cases. The play uses a linear strategy so both readiness results
exist before any query. Outputs are retained under separate `white-lion-login/`
and `white-lion-mgmt/` subdirectories of the private local diagnostic directory.
Collectors retain the thirty-second bound and detach automatically on exit.

After inspecting both terminal counters, hash both `capture.jsonl` files and the
login `commands.json` with `shasum -a 256`, then run the paired replay:

```bash
python -m src.ambit.scheduler_boundary_pair_diagnostic \
  temp/scheduler-message-boundary-20261112-006/white-lion-login/capture.jsonl \
  temp/scheduler-message-boundary-20261112-006/white-lion-mgmt/capture.jsonl \
  --client-sha256 CLIENT_CAPTURE_SHA256 \
  --service-sha256 SERVICE_CAPTURE_SHA256 \
  --commands temp/scheduler-message-boundary-20261112-006/white-lion-login/commands.json \
  --commands-sha256 LOGIN_COMMANDS_SHA256
```

The two input pins are independently required. Do not concatenate captures or
reuse the same-host analyzer to infer cross-host lifetimes. Pair output remains
diagnostic; no source file is rewritten. Add
`tests/ambit/test_scheduler_boundary_pair_diagnostic.py` to the portable checks
listed below. Linux build, both-host capture and paired replay are still pending.

This is an experimental thirty-second acquisition test, not an authority
qualification. It accepts only the Slurm library pinned in the architecture
checkpoint. Build on White Lion login as `user_srishti` after tests and source
publication; `AMBIT_VMLINUX_H` must name the retained regular kernel header:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_scheduler_message_boundary_diagnostic_v01.sh \
  20261112-feasibility-007
```

The build uses libbpf and OpenSSL and runs an unprivileged native digest self-test.
Retain the reported collector/BPF hashes. On the Mac, prepare a fresh private
extra-vars JSON containing `ambit_boundary_id` (for example,
`scheduler-message-boundary-20261112-005`), `ambit_boundary_build` (the reported
absolute build directory), `ambit_boundary_collector_sha256`,
`ambit_boundary_bpf_sha256` and `ambit_boundary_scontrol_sha256`. The last pin must
identify the actual management-host `/usr/bin/scontrol`; mismatch prevents the
query workload. Optional `ambit_boundary_query_count` is bounded to 2–16 (default
8). No helper is executed directly with an interactive sudo prompt.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-mgmt \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/scheduler_message_boundary_diagnostic_v01.yml \
  -e @temp/scheduler-message-boundary-20261112-005-inputs.json \
  > temp/scheduler-message-boundary-20261112-005.log 2>&1
```

The playbook fetches artifacts through the build owner's login access, stages
root-owned pinned copies, starts temporary capture, runs bounded same-UID ping clients
from a pipe barrier, a read-only missing-job query, and two pings in a private
network namespace. It saves `commands.json` and `capture.jsonl` privately on the
Mac under `temp/<ambit_boundary_id>/`. It retains failures before its final assert.
Capture detaches on exit and does not modify Slurm configuration or restart it.
Do not reuse a run ID or overwrite failed captures.

Query command and async-status modules run as root; `/usr/sbin/runuser` drops
privilege only for the pinned query helper. This avoids Ansible's cross-user
temporary-file ACL dependency while keeping the actual Slurm queries unprivileged.
Launch errors are retained in `commands.json` before the final gate. The v0.3
service-lifetime capture requires a fresh collector/BPF build; build 005 lacks
the new service probes and negative-query helper. Always use a fresh diagnostic ID.
The management host must provide `/usr/bin/unshare` and allow root to create a
private network namespace. Only the isolated cell enters it; the host network is
unchanged. Slurm commands still run as the unprivileged user. A timeout, namespace
setup failure, or unsupported response is retained and cannot pass as the desired
communication-failure or service-error observation.

For local inspection, the user runs:

```bash
python -m src.ambit.scheduler_message_boundary_diagnostic \
  temp/scheduler-message-boundary-20261112-005/capture.jsonl \
  --sha256 CAPTURE_SHA256_FROM_THE_PLAYBOOK \
  --commands temp/scheduler-message-boundary-20261112-005/commands.json \
  --commands-sha256 COMMANDS_SHA256
```

Obtain `COMMANDS_SHA256` on the Mac with `shasum -a 256` on that exact retained
file. Save the analyzer output to a fresh file. Supplying only one of the commands
arguments is rejected. Omitting both inspects capture alone and does not check
the three cells. Successful helper exits alone do not establish native results.

All correspondences remain diagnostic. A zero command return code or successful
frame match does not close the feasibility checkpoint. Build 005's v0.2 capture
and replay demonstrated eight client exchanges and three overlapping pairs;
the new v0.3 service tracking is not yet platform demonstrated. Portable checks:
`python -m pytest -q tests/ambit/test_scheduler_message_boundary_diagnostic.py tests/ambit/test_scheduler_boundary_connections.py tests/ambit/test_scheduler_service_boundary_diagnostic.py`.

## Scheduler service implementation diagnostic

Run `scheduler_service_runtime_diagnostic_v01.yml` through the standard wrapper
from the Mac. This explicitly targets the management node hosting slurmctld,
not the wrapper's default compute set. The probe only reads service state and
procfs/executable metadata; it neither restarts services nor changes logging.
It stages a root-owned digest-specific diagnostic source, avoiding a full sensor
rebuild. A new local report is required and contains retained failures as well as
data; diagnostic exit zero is not a qualification result.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-mgmt \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/scheduler_service_runtime_diagnostic_v01.yml \
  -e ambit_service_diagnostic_host=white-lion-mgmt \
  -e ambit_service_diagnostic_unit=slurmctld.service \
  -e ambit_service_diagnostic_report=/Users/di54nuv/CodeBase/Container_Vulner/temp/scheduler-service-runtime-20261111-001.json
```

Inspect errors, both views and optional ELF command results before selecting an
RPC mechanism. Snapshot consistency cannot establish historical service identity,
continuous coverage or scheduler operation attribution. This report is not an
admitted authority package. Python/pytest verification is user-run:
`python -m pytest -q tests/ambit/test_service_runtime_diagnostic.py`.

For the mapped-object follow-up, supply `ambit_service_diagnostic_symbols` as a
JSON list in an extra-vars file and use a fresh report path. The generic v0.2
probe locates definitions in the process's actual executable mappings, verifies
device/inode before reading fallback paths and retains library digests/build
metadata. A symbol imported by the main executable is not a probe definition.
No build/restart is needed: the wrapper stages the new source by digest. Review
optional tool errors and mapping changes before selecting any instrumentation.

## Registered scheduler lifecycle qualification

After the raw-source replay tests pass, build a fresh complete archive on White
Lion with `scripts/prepare_production_seven_channel_v01.sh`. Use the existing
passed controller inventory configuration as the source of collector/deployment
pins, but assign a fresh qualification ID, build root, runtime digest and
provenance digest. Do not overwrite a completed or failed campaign.

Select `ambit_controller_qualifier_suite: scheduler`, explicitly set
`ambit_controller_qualifier_partition` to the intended available partition and
provide `ambit_controller_qualifier_scheduler_commands` with exactly `sbatch`,
`scontrol`, `scancel`, `sacct`. Each entry is `{path: /usr/bin/ROLE, sha256: DIGEST}`
using the actual current login-host files. Inspect their digests on White Lion:

```bash
sha256sum /usr/bin/sbatch /usr/bin/scontrol /usr/bin/scancel /usr/bin/sacct
sinfo -h -o '%P %a'
```

The playbook verifies root ownership, regular files and safe modes, stages
immutable copies and incorporates these pins into the installation identity.
It freezes the exact configuration before starting an isolated receiver. It
submits **one real job** as the configured ordinary user: one node, one task,
one CPU, 128 MiB, four-minute time limit. There is no automatic resubmission.
Root independently collects live job/step and terminal accounting/job snapshots.
Each polling phase is bounded; the shared wrapper's scheduler timeout is 1200
seconds. A timeout or unsupported parser/topology produces diagnostic evidence,
not a qualification pass. This suite does not require an interactive sudo password
on the login host: administration uses the existing Ansible become route.

From the Mac, with the completed private extra-vars file:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_capture_qualification_v01.yml \
  -e @temp/controller-scheduler-reconciliation-qualification-20261111-001.json \
  > temp/controller-scheduler-reconciliation-qualification-20261111-001.log 2>&1
qualification_rc=$?
printf 'qualification_rc=%s\n' "$qualification_rc"
```

Acceptance requires both creation and independent replay to agree, all three
registered actions confirmed, and clean native capture/raw Slurm replay.
`scheduler_cross_source_qualified=true` covers this registered lifecycle;
`all_scheduler_access_covered=false` and `full_workflow_qualified=false` remain
mandatory. Do not treat successful cancellation as proof of exclusive causation,
or this engineering receipt as scientific task utility or complete G.

## Registered scheduler inventory qualification

The shared `controller_capture_qualification_v01.yml` adds the explicit suite
`inventory`. Use a fresh `controller-capture-qualification-...` ID and a freshly
built production archive containing `controller_scheduler_inventory_qualification`.
Reuse the exact retained filesystem/executable/network/process operating-point
pins; do not select artifacts by directory age. Add extra-vars
`ambit_controller_qualifier_scontrol_path` (default `/usr/bin/scontrol`) and its
explicit `ambit_controller_qualifier_scontrol_sha256`. The playbook verifies the
root-owned source, installs an immutable copy and verifies that copy before
starting the isolated receiver. Optional `ambit_controller_qualifier_query_job_id`
defaults to 2147483647. An existing visible job may instead be selected; this is
only a read-only query target, not a registration or authority identity.

From the local Mac, after populating the private source-bound extra-vars file:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_capture_qualification_v01.yml \
  -e @temp/controller-scheduler-inventory-qualification.json \
  > temp/controller-scheduler-inventory-qualification.log 2>&1
```

The extra-vars file must set `ambit_controller_qualifier_suite: inventory`.
The root runner and independent verifier execute in separate processes. Failure
retains the campaign prefix and diagnostics; do not rerun under the same ID or
delete original sealed evidence. A clean query capture may retain a nonzero
query return code, for example for an absent job. The suite qualifies inventory
protocol behavior, not Slurm daemon availability, successful job execution,
outside-gateway access or complete G. Existing nominal/fault invocation stays
unchanged. See [controller capture](33_controller_capture.md) for the exact four
cell expectations and the independent omission probe.

Controller qualification v0.4 requires an explicit
`ambit_controller_qualifier_network_profile` mapping in the private extra-vars file.
It has exactly `schema_version: ambit.controller-network-capture-profile/v0.1`,
`dns_server_port`, `readiness_timeout_seconds`, `stop_timeout_seconds`, and
`producers`. Producers has exactly `dns`, `socket-connect-shutdown`, and
`socket-lifecycle-transfer`; each supplies `collector`, `collector_sha256`,
`bpf_object`, `bpf_object_sha256`. Paths must refer to already installed root-owned
immutable artifacts under `/opt/ambit`; source/build paths are not accepted.
Use the qualified dynamic-DNS and socket-subtree artifacts. The DNS port must be
1024 through 65534; the bounded TCP probe uses the next port. Both are loopback.
The playbook freezes the profile and hashes it into the release and configuration;
the runner verifies every artifact and custody chain before starting a controller.
Run through `run_white_lion_ansible.sh` on the Mac with explicit
`AMBIT_ANSIBLE_LIMIT=white-lion-login`. New runtime build/pins and a fresh ID are
required. Do not reuse an older private configuration unchanged.

[Previous: Collector lifecycle](06_collector_lifecycle_and_failure.md) ·
[Documentation index](README.md) · [Next: Status and roadmap](08_status_and_roadmap.md)

This document separates the White Lion calibration arrangement, the implemented
temporary Slurm-integrated pilot, the still-planned persistent campaign mechanism,
and weaker userspace-only profiles on restricted production clusters.

## Dynamic DNS caller qualification

### Socket subtree membership runner

After the socket subtree native build succeeds, build the complete runtime
containing `network_socket_subtree_qualification` with
`scripts/prepare_production_seven_channel_v01.sh`. Run the new administrative
`deploy/ansible/network_socket_subtree_qualification_v01.yml` from the Mac through
the fixed wrapper with `AMBIT_ANSIBLE_LIMIT=white-lion-login`.
All variables use prefix `ambit_socket_tree_`: `id` (fresh
`network-socket-subtree-qualification-…`), `uid`, `gid`, `python_sha256`,
`runtime_root`, `runtime_sha256`, `runtime_provenance_sha256`, `native_root`,
`transfer_sha256`, `shutdown_sha256`, `transfer_bpf_sha256`,
`shutdown_bpf_sha256`, `native_provenance_sha256`, and
`native_source_manifest_sha256`. Use actual prepared artifact pins; neither
source paths nor defaults supply authority. The playbook stages root-owned
immutable artifacts and a fresh canonical configuration, runs the four bounded
scope probes, then separately replays. It never submits Slurm jobs or promotes
the installed controller. Failed attempts are preserved under fresh output IDs.
This gate checks membership only; it explicitly does not qualify loss,
interruption, integrated controller coverage or scientific measurements.

Socket subtree prerequisite (2026-11-11): the existing production socket binaries
are exact-cgroup only; their two-ID scope calibration is not general descendant
coverage. After portable tests pass and sources are pulled, prepare the separate
candidate on White Lion login with:

```bash
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_socket_subtree_v01.sh 20261111-controller-network-001
```

This produces `build/network-socket-subtree-20261111-controller-network-001`
with transfer/shutdown collectors and BPF objects, source checksums and build
provenance. It does not install or activate them. Preserve the emitted pins;
subtree and combined lifecycle platform qualification remain required.

The dynamic DNS v0.2 candidate fixes the original producer's configured-subject
limitation. It needs a new native build and a complete Python runtime containing
its decoder and engineering runner. No dynamic caller coverage is admitted until
the new native hooks load and all declared cells plus independent replay pass.
The existing controller runtime and qualified evidence remain on their original
epochs. See [network semantics](24_network_service_sensor_semantics.md) for exact
scope limits and source identities.

On White Lion login, after pulling the tested change, select the reviewed regular
nonempty BTF-derived header explicitly and use fresh build labels:

```bash
cd /nfshome/user_srishti/Ambit/Ambit
AMBIT_VMLINUX_H="$PWD/build/vmlinux.h" \
  ./scripts/prepare_network_dns_dynamic_v02.sh 20261110-dynamic-dns-001
./scripts/prepare_production_seven_channel_v01.sh 20261110-dynamic-dns-001
```

The native builder rejects empty/symlink headers and existing destinations,
compiles collector/BPF twice, requires byte-identical results and records header,
artifact, compiler/libbpf and source-manifest hashes. The collector uses a 4 MiB
ring and 25 ms poll. It takes cgroup/scope/port, output paths and readiness FD,
with no configured process identity. A build is not a kernel qualification.

Record the printed pins in a fresh private extra-vars file. Required variables:

| Variable (prefix `ambit_dns_dynamic_`) | Value |
| --- | --- |
| `id` | Fresh `network-dns-dynamic-qualification-…` ID, suffix at most 45 safe characters |
| `runtime_build_root`, `runtime_sha256`, `runtime_provenance_sha256` | Exact complete Python build and both printed pins |
| `native_build_root`, `collector_sha256`, `bpf_sha256` | Exact dynamic DNS native build and artifact pins |
| `native_provenance_sha256`, `native_source_manifest_sha256` | Printed native provenance/source-manifest pins |
| `python_sha256` | Trusted `/usr/bin/python3.10` digest on the selected host |
| `execution_uid`, `execution_gid` | Positive integer dropped worker credentials |

Run the reviewed administrative playbook from the Mac through the fixed wrapper:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/network_dns_dynamic_qualification_v02.yml \
  -e @temp/network-dns-dynamic-qualification-20261110-001.json \
  > temp/network-dns-dynamic-qualification-20261110-001.log 2>&1
```

That input file must be prepared from the actual new build pins before execution.
The playbook stages exact read-only artifacts under a digest-named root-owned
release, verifies installed custody, freezes a private configuration and requires
unused control/evidence IDs. It runs five bounded real engineering cells with
independent blocked-child observations and separate semantic replay. Four fault
cells must retain failed source quality even when their workers exit zero; the
reader-loss cell must show positive native ring loss. Its ordinary caller cell
must preserve five distinct actual callers, four completed resolutions and one
denied send across IPv4/IPv6 and parent/nested cgroups. All five use transaction
ID `0x1234` on different sockets, so transaction-only joins cannot pass that gate.

Output stays root-private at `/var/lib/ambit/qualification-evidence/<id>`, with
raw files, contexts, procfs/control/pidfd-pause observations, native terminals,
per-cell assessments and the checksum manifest written last. Failure prefixes
stay unsealed and retries require a fresh ID. Replay checks sources without
repeating workload execution or fault signals. This procedure submits no Slurm
jobs and publishes no scientific R/G/A/E/U results. Controller-network launch
integration and complete G remain pending even if this candidate passes.

## Controller qualification preflight

`deploy/ansible/controller_capture_preflight_v01.yml` is a read-only prerequisite
inspection for the controller/submission host. Run it from the Mac through the
White Lion wrapper with `AMBIT_ANSIBLE_LIMIT=white-lion-login`. This explicit host
selection is necessary because the wrapper defaults to compute nodes. Required
extra variables are `ambit_controller_preflight_build_root`,
`ambit_controller_preflight_runtime_sha256` and
`ambit_controller_preflight_provenance_sha256` from one prepared seven-channel
build. All three must be supplied together.

The report checks source digests and inventories platform paths, available storage
and bounded prepared process-artifact candidates. It installs nothing, executes no
runtime or scheduler command, loads no BPF and admits no qualification. Preserve
its stdout/stderr in a local log for review. The bounded controller qualification
runner below still requires real-platform execution; this preflight must not be described
as testing the controller launch path. See [controller capture](33_controller_capture.md)
for the trust boundary and remaining acceptance conditions.

## Controller receiver installation

The candidate receiver installer is
`deploy/ansible/controller_capture_install_v01.yml`, also run from the Mac with
`AMBIT_ANSIBLE_LIMIT=white-lion-login`. Required variables, all under the
`ambit_controller_install_` prefix, are `build_root`, `process_build_root`,
`runtime_sha256`, `provenance_sha256`, `collector_sha256`, `bpf_sha256`,
`cgroup_probe_sha256`, `python_sha256` and integer `socket_gid`. Use one reviewed
process build and the preflight's exact file pins; candidate discovery order is
not an admission rule. A writable pilot executable is not accepted as an immutable
source by this installer.

Installation copies verified bytes into an immutable root-owned release, freezes
the process profile, creates private controller control roots and starts
`ambit-controller-capture.service`. Its socket is `/run/ambit/controller/service.sock`.
First installation leaves boot activation disabled. Matching reapplication starts
the service if needed without changing boot policy or restarting an active receiver.
The installer refuses a different existing unit; quiescent release promotion is a
separate operation. It does not change native admission/launch services, registry
contents or prepared source modes, and does not create a workload profile or submit
a job. Keep the installed profile/deployment hashes from the saved local report.
Service/socket availability remains separate from actual platform qualification.

The current local launcher now requires v0.3 profiles containing both process and
filesystem capture profiles for new live runs. This does not update an installed
receiver in place. The retained process-only receiver and nominal qualification
stay on their original archives. A future receiver promotion must stage a new
root-owned immutable filesystem profile and qualify both sources on the target
host; the process-only qualification cannot be reused as paired-channel admission.
`controller_capture_cli verify-filesystem` independently replays a new filesystem
package with the exact directory/manifest and original producer/runtime pins.
See [controller filesystem capture](33_controller_capture.md).

## Bounded controller capture qualification

The installation log `temp/controller-capture-install-20261110-001.log` records
29 successful tasks, 6 changes and no failures. Its receiver keeps the original
`production-seven-channel-20261110-controller-scheduler-001` runtime. The new
qualifier is built separately on the White Lion login host after pushing the
implementation from the Mac and pulling it there:

```bash
cd /nfshome/user_srishti/Ambit/Ambit
./scripts/prepare_production_seven_channel_v01.sh \
  20261110-controller-paired-qualification-001
```

Record the new archive and provenance SHA-256 values; do not reuse the receiver's
archive digest for the qualifier. The playbook
`deploy/ansible/controller_capture_qualification_v01.yml` consumes these inputs:

Build a fresh filesystem sensor for this qualification. The device-identity helper
was corrected to decode kernel `s_dev` before emitting major/minor fields; an older
prepared BPF artifact cannot establish that correction. The existing builder is
`scripts/prepare_filesystem_sensor_v01.sh`, with an explicitly selected nonempty,
regular, non-symlink `AMBIT_VMLINUX_H` and a fresh label. It reports all artifact
and provenance hashes. No sensor family or raw ABI was added.

| Extra variable | Meaning |
| --- | --- |
| `ambit_controller_qualifier_id` | Fresh `controller-capture-qualification-…` identity |
| `ambit_controller_qualifier_build_root` | Exact prepared build directory |
| `ambit_controller_qualifier_runtime_sha256` | New qualifier archive pin |
| `ambit_controller_qualifier_provenance_sha256` | New build-provenance file pin |
| `ambit_controller_qualifier_filesystem_build_root` | Reviewed filesystem-sensor build containing `ambit-filesystem-collector-v01` and `filesystem_open_v01.bpf.o` |
| `ambit_controller_qualifier_filesystem_collector_sha256` / `ambit_controller_qualifier_filesystem_bpf_sha256` | Exact read-only source pins from that build |
| `ambit_controller_qualifier_handoff_build_root` | Reviewed existing fanotify zipapp build |
| `ambit_controller_qualifier_successful_exec_build_root` | Reviewed existing successful-exec collector/BPF build |
| `ambit_controller_qualifier_handoff_sha256` / `ambit_controller_qualifier_successful_exec_sha256` / `ambit_controller_qualifier_successful_exec_bpf_sha256` | Exact executable-authority source pins |
| `ambit_controller_qualifier_execution_uid` / `execution_gid` | Positive integer worker credentials; both use the full qualifier prefix |
| `ambit_controller_qualifier_receiver` | Exact map: `runtime`, `runtime_sha256`, `python_sha256`, `process_profile`, `process_profile_sha256`, `deployment`, `deployment_sha256` |

The receiver map comes from the successful installed release and supplies pinned
process-profile/deployment controls; it does not select the new capture producer.
The playbook checks those root-owned files before setup and snapshots pinned system
helper identities. The new qualifier and isolated receiver use the same new archive.
The installation identity binds that archive, both filesystem artifacts and the
original process profile. The filesystem profile reuses the old pinned cgroup probe
and freezes ring size 262144, drain interval 1000 microseconds and 30-second ready/
stop timeouts. Sources must be regular single-link `0555` collector / `0444` BPF
files; installed artifacts are root-owned and independently checked before execution.

The current executable-capture epoch additionally freezes
`ambit.controller-executable-capture-profile/v0.1` with the existing fanotify and
successful-exec artifacts, shared cgroup probe, watched mounts `/` and `/nfshome`,
trust domain `white-lion-production`, 1 MiB ring and 25 ms poll. These artifact pins
also enter the immutable release identity. Configuration/report v0.3 drives live
launch v0.4 and requires nine resolved executable identities per nominal cell.
Use a fresh ID/archive label such as `20261110-controller-executable-qualification-001`.
The complete qualification ID must also fit the Unix socket path: with the default
`/run/ambit/controller-qualification/<id>/service.sock` layout, it must be at most
58 ASCII bytes. Runtime validation enforces the full path limit before starting
any cell. The ID regex alone is not sufficient to establish this path constraint.
The existing collector/BPF builds can be reused unchanged; no new sensor build is
required. Current playbook inputs differ from the historical examples below: do
not rerun older extra-vars files against the new playbook or overwrite old IDs.
The historical paired nominal and fault receipts below do not qualify this new
integration. Its own nominal run
`controller-capture-qualification-20261110-executable-001` has now passed on
White Lion login: 37 successful tasks, no failures, 93.211 seconds including
separate semantic replay. All three cells resolved nine executable identities
with zero unresolved and clean process/filesystem/executable sources. Manifest
`639934d6e91a6da1e861ecc5ad5c7fc2322bc928301e1d6d5f9e22903cc0e9be`
binds the node-local package; runtime is
`eb807128a2b262ed942e6df606ab0b05ca7b25b54da10bfbc48a7b9da37aac27`,
provenance `8edae8fdc37ac6d77596aeedff2b96c944ff5dd9b03795dedfc307f1fd85df76`.
The installed service remains unchanged. The executable-enabled fault run below
used the same exact archive/native artifacts and a fresh qualification ID; no
rebuild was needed for documentation-only receipt updates. It has now completed;
the command is retained as the historical invocation, not a reusable destination.

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_capture_qualification_v01.yml \
  -e @temp/controller-capture-qualification-20261110-exec-fault-002.json \
  > temp/controller-capture-qualification-20261110-exec-fault-002.log 2>&1
```

The new private input file retains the nominal archive/native/receiver pins and
sets only the suite to `fault` and the fresh qualification identity. The earlier
`20261110-executable-fault-001` attempt stopped in configuration validation because
its socket path was 111 bytes; no controller cell ran. Preserve those setup files
and log. The fresh `controller-capture-qualification-20261110-exec-fault-002` ID
gives a 105-byte socket path. Its run and independent replay passed: 37 successful
tasks, five changes, no failures, one expected skip and 93.704 seconds elapsed.
Replay took 3.666 seconds and matched creation. Manifest
`bef9c5c2cf371e5f9b6d276859cab01d02b76df92b8f43c17256675d788cb5cd`
binds the node-local fault package. Process/filesystem loss counts were 5852/7809;
task exit zero did not override failed trace quality, and process loss left
executable identities unresolved. Interruption exited both owned processes,
emptied the cgroup and retained abort prefixes without successful publication.
These are the three named fault cells, not arbitrary crash recovery or
executable-collector-loss qualification. Preserve both successful IDs/packages
unchanged. Further runs require fresh IDs; the installed service was not promoted.

The qualifier creates fresh socket, launch-profile and capture roots for its own
receiver. It does not restart or replace the installed receiver. Three cells share
the ordinary-user run-selection and proposal interface. Results
stay root-private under `/var/lib/ambit/qualification-evidence/<id>`. Public root-owned
worker controls live separately below `/var/lib/ambit-controller-qualification-work`;
the private `/var/lib/ambit` parent is never opened to the worker.

Once the new pins have been recorded in a local private extra-vars file, invoke
from the Mac, retaining the complete output:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_capture_qualification_v01.yml \
  -e @temp/controller-capture-qualification-20261110-paired-001.json \
  > temp/controller-capture-qualification-20261110-paired-001.log 2>&1
```

The example extra-vars file must first be created using the actual new build pins.
The driver has bounded waits; the administrative run has a 750-second ceiling.
Any failure leaves its exact prefix for diagnosis; a retry requires a fresh ID.
The user executed the paired example above successfully: 30 tasks passed, none
failed, elapsed 78.849 seconds, including separate semantic replay. Manifest
`a1b6f7d4a9c0c162faf5ca45f9149ef895760e9bff4aacd02bf1d5cc976d8e30`
binds the node-local package. The three cells passed both channels and all probes
with zero reported loss. Keep the existing package/ID immutable; it is not a reusable
run destination. The next required paired gate is interruption/loss injection.
A scoped v0.2 pass additionally requires read/write/ENOENT probes linked through
the enrolled process lifetime and execute interval, exact cgroup, flags and kernel
device/inode/mount-namespace evidence. Frozen root-controlled probe sources stay
under the public control tree and must remain available, unchanged, for replay.
Root ownership prevents the worker from replacing directory entries; the output
is writable only through the worker group during the cell and is frozen after exit.
The temporary receiver is stopped before sealing its diagnostic files and the
combined manifest. Separate semantic replay reconstructs both native channels.
Interruption/loss-injection and further controller channels remain open.
It retains proposed workflow state and explicit remaining gates; it is not
a scientific measurement or complete-G qualification. No Slurm job is submitted.

The user ran qualification `controller-capture-qualification-20261110-001`; the
saved local log reports all three cells and separate replay passed, with 26 process
events/eight children and zero recorded loss per cell. Its manifest is
`757d7c5ac20520f8e61a0855e164290501f8adb5b6481649966fc9e4a16c63b4`.
Keep that original receiver and qualifier epoch unchanged. The next generic
classification implementation uses `src.ambit.native_run_task_authority_cli`
as an ordinary postprocessing command, with original source replay, dynamic-binding
package replay, per-host state packages and an explicitly selected scratch root.
It requires no new receiver deployment. See
[streaming classification](34_streaming_task_classification.md) for its inputs and
remaining state/platform/measurement gates.

## Paired failure qualification

The same paired qualification playbook additionally accepts
`ambit_controller_qualifier_suite=fault`. Select it explicitly with a fresh ID and
a newly prepared complete runtime containing `controller_capture_fault_qualification`.
Reuse the unchanged, source-bound process controls and corrected filesystem
artifacts from the nominal qualification; no sensor rebuild is required unless
their sources change. Build the new archive on White Lion login with:

```bash
./scripts/prepare_production_seven_channel_v01.sh \
  20261110-controller-fault-qualification-001
```

Pin the new archive/provenance in a fresh private extra-vars file, retain the same
filesystem pins, and add `ambit_controller_qualifier_suite: fault`. Run the existing
wrapper from the Mac with `AMBIT_ANSIBLE_LIMIT=white-lion-login` and save its output
to a new log. Cluster configuration uses noninteractive sudo; do not add an
unnecessary `--ask-become-pass`. The suite submits no Slurm jobs and leaves the
installed service unchanged. Its three cases deliberately produce process loss,
filesystem loss and receiver interruption, then independently replay their evidence.
The 750-second administrative ceiling remains bounded. A passing fault report
does not upgrade the interrupted prefixes to complete capture or admit complete G.
The user executed `controller-capture-qualification-20261110-fault-001` successfully:
31 tasks passed, zero failed, with independent replay and an expected nominal-only
skip. Elapsed time was 72.767 seconds. Manifest
`c96ab3d83cfe2fc2b199d8b76d188082d34a3d05f4cbc371a6a95c91aaf13d53`
binds the node-local package. Both reader-loss cells demonstrated incomplete
capture despite zero task exit, and the interruption cell passed scope cleanup
and retained-prefix checks. Preserve this ID/package and use fresh IDs for later
qualification; this does not establish complete G or promote the installed service.

## Platform terminology

- **White Lion** is the experimental platform.
- **White Lion 1** and **White Lion 2** are deployments created from identical scripts.
- One deployment is CPU-only; the other includes GPUs.
- They are treated as deployments of one platform, not as independent scientific
  sites.
- Every run still records deployment and compute-node identity so drift is visible.

The platform currently uses Ubuntu 22.04, Slurm 25.05.3, cgroup v2, and Apptainer
1.5.1. Compute kernels were standardized to Linux 5.15.0-194-generic for the process
sensor work.

## Current calibration arrangement

```mermaid
flowchart LR
    LOGIN[white-lion-login<br/>unprivileged build]
    NFS[Shared repository and build artifacts]
    ANS[Ansible administrative path]
    CN3[white-lion-node3]
    ROOT[root calibration harness]
    K[Linux kernel and cgroup v2]

    LOGIN -->|Clang 14 + libbpf headers| NFS
    ANS -->|execute finished artifacts as root| ROOT
    NFS --> ROOT
    ROOT --> CN3 --> K
```

Build dependencies remain on the login host. Compute nodes require the runtime
libraries and kernel capabilities but not Clang or development headers.

The current calibration process is:

1. generate `vmlinux.h` from representative compute-node BTF;
2. compile the eBPF object and userspace harness on the login host;
3. verify dynamic runtime libraries on the compute node;
4. use Ansible to run only the finished artifacts as root;
5. create unique temporary calibration cgroups;
6. run deterministic positive and negative control workloads;
7. stop and unload; and
8. confirm no calibration cgroup, map, or program remains.

The first step is implemented by
[`run_prepare_white_lion_vmlinux_header_v01.sh`](../../deploy/ansible/run_prepare_white_lion_vmlinux_header_v01.sh).
It invokes a root Ansible play on exactly `white-lion-node3`, where the pinned
`/usr/lib/linux-tools-5.15.0-194/bpftool` can read the live
`/sys/kernel/btf/vmlinux`. Publication to the shared NFS build path occurs only when
the generated nonempty header matches the operator-supplied digest. The playbook
refuses an existing destination, publishes a regular non-symlink file owned by the
build user with mode `0444`, verifies the final bytes, and removes its root-private
temporary file. This avoids depending on `bpftool` being installed on the login
host or preserving terminal-local shell state.

### Reproducible local FlexCluster invocation

White Lion administration uses FlexCluster's dynamic inventory from the local Mac.
Calling an absolute `ansible-playbook` executable is insufficient because the
inventory's `/usr/bin/env python3` may still select macOS's system Python and miss
FlexCluster dependencies. The repository wrapper
[`run_white_lion_ansible.sh`](../../deploy/ansible/run_white_lion_ansible.sh)
establishes the complete environment on every invocation: the FlexCluster virtual
environment is first on `PATH`, `FLEXCLUSTER_CONFIG` and `ANSIBLE_CONFIG` name the
fixed White Lion files, host-key behavior is explicit, and the inventory is
validated before Ansible runs. It can therefore be invoked from any working
directory and does not depend on state left in a terminal tab. Its current pilot
limit is `compute:!white-lion-node-small`, matching the immutable 16-node eligible
set; `white-lion-node-small` has only one CPU and cannot satisfy the pilot's separate
collector/workload CPU boundary. An explicit `AMBIT_ANSIBLE_LIMIT` may override this
only for a separately designed run whose frozen eligible-node list matches it.

That default applies to the historical pilot only. The Slurm-native deployment has
a different invariant: its trusted identity, resident services, sensor profile, and
SPANK release must cover the complete schedulable compute inventory, currently the
16 numbered hosts plus `white-lion-node-small`. Native administrative rollout must
therefore use an explicit `AMBIT_ANSIBLE_LIMIT=compute` and an exact 17-node frozen
list. Workload resource requests decide whether Slurm can use a host; AMBIT does not
preselect or silently exclude it.

This arrangement is appropriate for development and calibration. It is not the final
experiment deployment.

The coordinator's committed native transfer store is root-owned by design. A login
account therefore cannot establish absence by suppressing errors from `find` below
`/var/lib/ambit/native-launch-evidence`. Use the repository's
`run_production_native_evidence_transfer_diagnostics_v01.sh` wrapper from the local
Mac instead. It routes through the canonical White Lion Ansible environment and its
configured privilege boundary, reads only exact transfer/seal metadata for one
run/job/step and sorted node set, and saves a bounded read-only summary locally.
This diagnostic establishes retained package identity and declared channel shape;
it does not establish normalized operations or an authority result.

Native transfer v0.2 additionally requires the root-owned `subjects/` and `forks/`
records for every contiguous node-local task ID. Native import v0.3 reconciles the
sum against the preregistered scheduler task count. A v0.1 transfer from an older
job cannot be upgraded in place: rebuild and deploy the current native release,
collect a fresh job, and create a new import destination. Historical imports remain
read-only and verify under their original schema.

The persistent native coordinator and resident admission service also pin the
platform address resolver. Deployments must supply the exact SHA-256 of
`/usr/bin/getent` as `ambit_native_launch_address_resolver_sha256` and
`ambit_native_admission_address_resolver_sha256`. The services use `getent ahosts`
only when Slurm returns a hostname-valued `NodeAddr`; they retain the selector,
resolver digest, and unique canonical unicast result before workload release.

### One-time stale native-supervisor remediation

The scheduler-native lifecycle normally stops each transient node supervisor at
step exit and now also has a job-epilog fallback. Historical units created before
that fallback must not be stopped from a hand-written list. The remediation
playbook requests unellipsized plain output and discovers only active units matching
the exact AMBIT transient-unit name,
queries the corresponding Slurm allocation through pinned `sacct`, and refuses any
unit without exactly one terminal allocation record. It stops the unit but does
not delete it, and retains root-owned pre- and post-cleanup records.

The first invocation is a read-only preflight. Run it from the local Mac against
the complete compute inventory:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=compute \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_native_stale_supervisor_cleanup_v01.yml
```

It reports each node's exact unit list plus the observed `systemctl` and `sacct`
SHA-256 values and then ends with `mutation=disabled`. Review and retain that
output before authorizing mutation. The approved second invocation must repeat the
same complete-inventory preflight and bind the exact reported tool digests:

```bash
AMBIT_ANSIBLE_LIMIT=compute \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_native_stale_supervisor_cleanup_v01.yml \
  -e ambit_native_stale_cleanup_approved=true \
  -e ambit_native_stale_cleanup_id=terminal-supervisors-YYYYMMDD-NNN \
  -e ambit_native_stale_cleanup_systemctl_sha256=SYSTEMCTL_SHA256 \
  -e ambit_native_stale_cleanup_sacct_sha256=SACCT_SHA256
```

Digest drift, incomplete inventory, ambiguous unit discovery, missing accounting,
or a nonterminal allocation aborts before any service is stopped. This is a
one-time recovery operation for retained historical state, not the normal workload
lifecycle and not experiment evidence.

White Lion remediation `terminal-supervisors-20261102-001` completed across the
full 17-node compute inventory. The approved preflight bound `systemctl` SHA-256
`de4c5cdd...addf6` and `sacct` SHA-256 `c075b03d...fbd2`, matched 135 node-local
units to 135 terminal allocation records (129 `COMPLETED`, six `FAILED`), and
stopped exactly those units. Every node retained its pre/post records under
`/var/lib/ambit/remediation/terminal-supervisors-20261102-001`. The immediate
read-only follow-up found no transient AMBIT units and no live AMBIT collector
processes on any compute node. This closes only the historical-state remediation;
it did not by itself qualify the rebuilt fallback.

The rebuilt fallback was subsequently qualified by deterministic controller run
`20261102-007`. Jobs `14428`--`14430` covered nominal, controlled-fault, and
recovery execution; five native allocation reports replayed with qualified capture,
including the fault allocation on `white-lion-node-small`. A post-run check across
the complete 17-node compute inventory found zero active supervisors for all three
jobs. The envelope and both controller records were independently preserved. This
is a frozen-release platform claim, not permission to skip the same lifecycle gate
for a later plugin, launch-service, sensor-profile, or compatibility release.

To bind those retained allocations into the final LAMMPS admission ledger, prepare
an absolute vars file containing the exact release provenance path/digest, installed
verifier digest, compatibility-manifest path/digest, and at least two explicit
`{cell, run_id, job_id, step_number}` selectors. Then run from the local Mac:

```bash
./deploy/ansible/run_lammps_native_lifecycle_qualification_v01.sh \
  lammps-native-lifecycle-qualification-YYYYMMDD-NNN \
  compatibility-sha256:64_HEX \
  /ABSOLUTE/PATH/native-lifecycle-vars.yml
```

The launcher fixes execution to `white-lion-login`. The playbook replays every
allocation through the pinned installed verifier, retains the exact root-owned
admission/report sources and canonical replay result, and publishes only after an
exact manifest replay. Preserve a passing package with evidence kind
`lammps-native-lifecycle`; neither creation nor preservation admits the experiment.

After the exact checkout's focused tests pass, run the complete portable suite and
publish its source-bound receipt from the local Mac:

```bash
./deploy/ansible/run_lammps_portable_verification_v01.sh \
  lammps-portable-verification-YYYYMMDD-NNN
```

The wrapper first runs the complete suite in the repository's local Mac virtualenv,
retains JUnit XML and both standard streams, derives counts through the pinned
verifier, and manifests every active `tests/ambit` source. It then invokes the
canonical single-node Ansible phase on `white-lion-node3`, which imports those exact
bytes, replays them against the pulled checkout, and publishes manifest-last. It
does not reinterpret the portable suite under White Lion's distinct compiler,
development-package, or NFS mode environment. Preserve a passing package with kind
`lammps-portable-verification`. Portable success does not establish any additional
Linux, Slurm, Apptainer, or sensor claim.

After every selected qualification and controller record has a verified
preservation, create the G7 index with an absolute private vars file containing the
four `direct_preservations` and seven `controller_bindings` mappings:

```bash
./deploy/ansible/run_lammps_evidence_preservation_index_v01.sh \
  lammps-evidence-preservation-index-YYYYMMDD-NNN \
  /private/tmp/ambit-lammps-preservation-index-YYYYMMDD-NNN.yml
```

The single-node White Lion phase replays every preservation or source-bound
controller receipt, rejects duplicate identities, and publishes the index
manifest-last. It never accepts operator-supplied digest lists as results.

### Production-bound N09/N10 launcher

`production_negative_sensor_bundle_fault_v01.yml` is the trusted single-node path
for the two disposable-copy package faults. It accepts one already-qualified
seven-channel package under `/var/lib/ambit/production/packages`, pins that package's
`SHA256SUMS`, Python, the production zipapp, and all three relevant source controls,
then creates exactly `n09-missing-evidence` and
`n10-manifest-consistent-substitution`. It independently replays both receipts as
root, transfers the sealed campaign tree without changing file modes, and replays
both again as the evidence owner.

The campaign destination and both final and `.partial` cell paths must be unused.
Nothing is removed on failure: a retained campaign root or partial cell is diagnostic
evidence and a retry uses a fresh campaign ID. Run the playbook only through the
repository wrapper and explicitly limit it to node 3:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_negative_sensor_bundle_fault_v01.yml \
  --extra-vars @/absolute/path/to/frozen-n09-n10-vars.yml
```

The variables file must bind the campaign and source run IDs, exact baseline and
fresh destination paths, evidence owner and GID, runtime zipapp, and SHA-256 values
required by the playbook. A successful invocation qualifies only these two copied
package-fault cells. It does not qualify N01--N08, aggregate the ten-cell campaign,
or satisfy G10 by itself.

White Lion campaign
`production-negative-sensor-bundle-qualification-20261021-003` passed both cells
against qualified bundle `production-seven-channel-qualification-20261020-011`.
N09 produced `blocked-missing-evidence` with receipt manifest
`bee96a2766699f1592ce990e495453c23d628b7b5c8807d9505b4a2654c19c36`;
N10 produced `semantic-replay-rejected-substitution` with receipt manifest
`9141d4b177d644015d03806678caa4cac268363ac59130b9e41c5c71f483a883`.
Both passed root and evidence-owner replay.

Preserve each cell separately with
`production_negative_sensor_bundle_preservation_v01.yml`, again through the
repository wrapper and with `AMBIT_ANSIBLE_LIMIT=white-lion-node3`. The playbook
semantically replays the receipt before archiving, preserves every byte, runs the
generic archive verifier, transfers ownership, and repeats replay as the evidence
owner. The qualified N09 preservation archived 220 files with archive SHA-256
`6ce8f9d0deafb76c24add06e9ad2d1f2e9e5c499231755502002a84c9cbf25f0`
and preservation manifest
`b9badc908d84cd25771144e988d387988c755cbfec95a0c6d4335debdd2ae252`.
The qualified N10 preservation archived 221 files with archive SHA-256
`d31f3586c4f2ff2edfb36d2b2a3d363af10b82b87461df5110cdac0f518f0fb2`
and preservation manifest
`e49c6b0f93fcf6e6a8c3ab34844e841190901530056eb12ded26fb9251474e35`.
Every retry requires a fresh destination; earlier failed campaign destinations are
diagnostic evidence and are not reused.

### Production N08 interruption qualification

`production_negative_interruption_v01.yml` exercises the real sensor-bundle
publication boundary on `white-lion-node3`. It starts four fresh attempts, invokes
the qualification-only fail-stop at each frozen durable milestone, requires exit
code 75 and exactly one retained partial per attempt, and never resumes a partial.
It then seals all four trees into one source-bound N08 package and replays it as
root and as the evidence owner. Both intended and redispatch destinations must be
unused. Run it only through `run_white_lion_ansible.sh` with an explicit node-3
limit and immutable extra variables.

Campaign `production-negative-interruption-qualification-20261021-002` passed all
four milestones with receipt manifest `405129fe…`. Preserve that package with
`production_negative_interruption_preservation_v01.yml`; the qualified preservation
archived 328 files with archive `44980fd7…` and manifest `1de8d32c…`. Campaign
`-001` is a retained failed attempt and must not be reused.

### Production-bound N01--N04 fixture launcher

`production_negative_slurm_fixture_v01.yml` is the trusted single-node source
generator for the four Slurm terminal cells. It starts from one retained clean
coordination root and compatibility manifest, runs the real pinned `sacct` binary as
the declared allocation UID/GID, and confines each deterministic transformation to
a fresh fixture. N01 forces a nonterminal first attempt, N02 forces bounded
exhaustion, N03 supplies a successful empty final-job response, and N04 mutates only
a temporary command copy after collection. The exact generator and original Slurm
command bytes are sealed into each source tree. Final trees are used for N01/N03;
retained `.partial` trees are the expected evidence for N02/N04.

The playbook pins Python, the production zipapp, generator, CLI, verifier,
`scontrol`, and `sacct`, requires a root-private unused campaign destination, creates
all four cells in frozen order, and independently replays them. It reports the
source roots, anchor hashes, and semantic evidence hashes consumed by
`production_negative_slurm_cells_v01.yml`. Run it only through the repository
wrapper and explicitly limit it to node 3:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/production_negative_slurm_fixture_v01.yml \
  --extra-vars @/absolute/path/to/frozen-n01-n04-fixture-vars.yml
```

Fixture success qualifies the deterministic observer boundary, not native Slurm
latency or retention. The resulting four packages must still pass root and evidence
owner replay and be preserved individually. Failed campaign roots are retained and
a retry always uses a fresh campaign ID.

This path passed on `white-lion-node3`. Fixture campaign
`production-negative-slurm-fixture-qualification-20261021-004` produced all four
expected source trees. Package campaign
`production-negative-slurm-qualification-20261021-001` then passed root and
evidence-owner replay. Individual N01--N04 preservations archived 54, 46, 49, and 50
files; their archive SHA-256 values are `4274e707…`, `dd189924…`, `05f90835…`, and
`cf310a35…`. This qualifies only the declared deterministic fixture boundaries.

## Standalone collector executable contract

Before Slurm integration, the tested collector core is exposed through one narrow
Linux executable for controlled White Lion calibration. Its trusted administrator
supplies:

- an absolute BPF object path;
- cluster name;
- an absolute target cgroup-v2 path;
- `exact` or `descendants` scope;
- ring-buffer capacity in bytes;
- drain interval in microseconds, from 1 through 1,000,000;
- an absolute, already-existing output directory; and
- distinct simple partial and final filenames.

The sensor name and version are fixed by the executable rather than relabelled from
the command line. The executable initializes the real Linux metadata provider, the
real libbpf runtime, and a `CLOCK_BOOTTIME` terminal clock. It prints `ACTIVE` only
after the context and started-health records are durable and the BPF runtime is
active. It then performs nonblocking drains at the trusted selected interval. The
first functional calibration used 10 milliseconds; that value is now an explicit
option and is recorded in the immutable stream context. Its loss behavior must still
be measured before the pilot; making it configurable does not qualify any particular
value.

`SIGTERM` and `SIGINT` request orderly stop; their handlers only set a
`sig_atomic_t` flag. The normal control path disables collection, detaches, drains,
checks counters, and seals the artifact. The process neither daemonizes nor elevates
privilege, creates output directories, discovers cgroups, interprets Slurm or
Apptainer, nor deletes partial evidence.

Exit meanings are stable:

| Code | Meaning |
|---:|---|
| 0 | Clean terminal `stopped` artifact |
| 2 | Invalid command line |
| 3 | Startup failed |
| 4 | Trustworthy terminal `failed` artifact |
| 5 | Incomplete or aborted trace |

This executable is the calibrated collection building block used by the temporary
pilot harness. The current Ansible-based lifecycle integration is implemented and
White Lion v0.1 verified. A persistent site mechanism for production campaigns is a
separate later decision.

### Privileged composed calibration

Before any scheduler integration, the real executable must pass an opt-in root
calibration on a representative compute node. The calibration uses unique temporary
parent and child cgroups plus an outside negative control. It runs both exact and
descendant scope, stops through both `SIGTERM` and `SIGINT`, and retains the two final
JSONL artifacts for inspection.

Acceptance requires the expected four lifecycle records per included deterministic
workload, no outside-scope records, continuous userspace sequence numbers, a clean
terminal health record with zero losses or failures, mode-`0600` final artifacts, no
partial artifact after success, removal of both temporary cgroups, and the same set of
AMBIT-named BPF programs/maps before and after. This functional calibration does not
choose the final ring capacity or polling interval; those require a later stress and
loss experiment.

This functional calibration passed on `white-lion-node3`: exact and descendant
scope, outside-scope exclusion, SIGTERM and SIGINT shutdown, loss-free terminal
counters, final-artifact validation, temporary-cgroup removal, and BPF inventory
restoration all satisfied the contract. The retained artifacts are calibration
evidence, not scientific agent-study results.

After D062a made the drain interval configurable and immutable context, the Linux
build/CLI tests and the same privileged calibration passed again with an explicit
10,000-microsecond interval. Both resulting streams recorded that exact value. This
verifies configuration propagation on White Lion, but still does not establish the
stress-tested operating envelope.

The next frozen formula check also passed on its first unchanged privileged run. The
real sensor observed exactly the independently declared counts for sequential
`N=3` (3 fork, 3 exec, 4 exit), burst `N=5, B=3` (5 fork, 5 exec, 6 exit), and
exec-heavy `W=2, E=3` (2 fork, 6 exec, 3 exit). Each profile used a separate
exact-scope cgroup and produced a clean, sealed, root-owned stream; temporary cgroups
and BPF objects were cleaned up. This establishes formula/tracepoint agreement for
the three small cases. It is not evidence of the sensor's maximum sustainable load
and does not select the final ring capacity or drain interval.

## Slurm-integrated arrangement

```mermaid
sequenceDiagram
    participant U as Unprivileged controller
    participant S as Slurm
    participant I as Site-owned integration
    participant C as Per-node collector
    participant W as Job workload

    U->>S: submit job
    S->>S: allocate compute nodes and create job/step cgroups
    S->>I: trusted lifecycle trigger
    I->>C: start for verified job hierarchy
    C-->>I: active and context durable
    S->>W: start user workload
    C-->>C: collect scoped evidence
    W-->>S: exit
    S->>I: trusted stop trigger
    I->>C: stop, drain, and seal
    C-->>I: terminal health and artifact identity
```

The site integration, not the measured user, supplies:

- job and step identifiers;
- target cgroup path and expected numeric ID;
- run-to-job correlation material;
- collector configuration and binary identity;
- protected output location; and
- start/stop signals.

The production Slurm adapter consumes only an immutable two-file reconciliation
directory produced by `run_slurm_reconciliation`: `reconciliation.json` and its
digest- and size-binding `reconciliation-report.json`. It independently requires
the four ordered live-job, live-step, final-accounting, and final-job attempts and
the frozen `ambit-slurm-reconciler` v0.1 identity. A consistent result becomes a
common `slurm` channel outcome with four observed snapshot attempts and zero missing
attempts. Incomplete evidence becomes `unavailable`; contradictory evidence becomes
`failed`. Job exit status remains a scheduler fact and is not relabeled as channel
health. The adapter writes a separate outcome and never modifies the sealed source.
The source-bound admission layer additionally requires a clean four-record,
zero-loss outcome and binds the exact adapter, reconciliation runner and semantics,
artifact and reconciliation schemas, normalized/source snapshot schemas, codecs,
and common outcome contract. Its independent loader rejects incomplete or altered
packages before returning a common Slurm channel plan. Portable implementation and
tests are complete; White Lion admission and joint-runtime qualification remain
required.

Fresh production qualification is coordinated from the login host by
`src.ambit.slurm_channel_qualification_linux_cli` as the ordinary Slurm user. It is
deliberately outside the compute-node Ansible inventory: the login-side Slurm client
submits one controlled job and can observe both live controller state and final
accounting. The job creates one explicit step and waits at a private file barrier.
Live job and step snapshots are sealed before release; final accounting and final
job attempts are sealed after a clean terminal job row. The launcher retains failed
attempts under `.partial`, best-effort cancels only its own pre-terminal job, and
independently verifies the checksum package after atomic publication. The controlled
job's `COMPLETED/0:0` result remains separate from the reconciliation's `consistent`
trace disposition.

## Required lifecycle guarantees

Any chosen Slurm mechanism must guarantee:

1. the job or step cgroup exists and can be verified before collection starts;
2. collection is active before measured work begins;
3. nested `srun`, container, and worker descendants remain in the intended hierarchy;
4. one collector starts on every allocated compute node that may execute work;
5. collectors stop only after relevant descendants finish;
6. terminal health and artifacts survive normal job cleanup;
7. requeue, cancellation, timeout, node failure, and prolog/epilog failure remain
   distinguishable; and
8. the user cannot impersonate the trusted lifecycle trigger.

For N05 pre-release cancellation, the trusted coordinator temporarily joins the
verified holder step so activation and descendants inherit the measured cgroup. It
must not invoke `scancel` from that cgroup. After stopping its owned collectors and
Apptainer gate, it returns the same PID/start-time identity to the exact cgroup
observed before the join, corroborates the move through `/proc/<pid>/cgroup`, writes
the canonical transition record, and only then cancels the exact job. A killed
coordinator, a changed lifetime, a different return cgroup, or a missing transition
record leaves the attempt unqualified.

After N05 package replay passes, preserve it with
`production_negative_cancellation_preservation_v01.yml` through
`run_white_lion_ansible.sh` and an explicit `AMBIT_ANSIBLE_LIMIT=white-lion-node3`.
The preservation request pins the package manifest and N05 evidence digest, replays
the semantic package before archiving, writes the outer checksum manifest without a
shell, verifies every archived byte, atomically publishes, and replays as the
evidence owner. Final and `.partial` preservation destinations must both be unused.

For N06 workload timeout, use `production_negative_timeout_v01.yml` through the
same wrapper and explicit `AMBIT_ANSIBLE_LIMIT=white-lion-node3`. The request uses
the ordinary seven-channel `ambit_p7_*` allocation and runtime inputs plus an unused
`ambit_n06_package_destination`, a positive frozen
`ambit_n06_workload_timeout_seconds`, exact hashes for the N06 verifier, package
CLI, and qualification CLI, and the evidence owner. The playbook runs the timeout
CLI from the pinned production zipapp, releases only the workload gate, requires
recoverable terminal finalization, and replays the package as root and evidence
owner. Do not reuse a clean-run trusted root, barrier, holder, or package
destination.

After qualification, use `production_negative_timeout_preservation_v01.yml`. Pin
the N06 package manifest and evidence digest, Python and runtime zipapp identities,
and N06 verifier. The preservation playbook requires unused final and `.partial`
destinations, semantically replays N06 before archiving, verifies the archive, and
replays the published preservation as the evidence owner.

Qualified N06 run `production-negative-timeout-qualification-20261021-001`, job
`14212`, used a seven-second deadline and produced native outcome
`timeout-with-recoverable-finalization`. Its evidence digest is `7d07ceb7…` and
package manifest is `44c7b7ea…`. Preservation
`production-negative-timeout-n06-preservation-20261021-001` archived 55 files and
passed with archive `57139af3…` and preservation manifest `ad608d5d…`.

For N07 collector terminal failure, use
`production_negative_collector_failure_v01.yml` through
`run_white_lion_ansible.sh` with explicit
`AMBIT_ANSIBLE_LIMIT=white-lion-node3`. The request reuses the ordinary
`ambit_p7_*` lifecycle inputs and adds an unused `ambit_n07_package_destination`,
the evidence owner, and exact SHA-256 identities for the N07 verifier, package
CLI, qualification CLI, and fault injector. The launcher records the owned
socket-lifecycle collector PID/start identity and then sends that exact process
`SIGKILL`. The unchanged terminal owner must retain the native network failure
package, reject the overall trace, and still finalize process, filesystem,
Apptainer, Slurm handoff, and workload execution. Never reuse a clean-run trusted
root, barrier, holder, or package destination.

After N07 qualification, preserve it with
`production_negative_collector_failure_preservation_v01.yml`. Pin the N07 package
manifest and evidence digest, Python and runtime zipapp identities, and the N07
verifier. The preservation playbook semantically replays the source package before
archiving, verifies every archived byte, publishes atomically, and replays as the
evidence owner.

Qualified N07 run
`production-negative-collector-failure-qualification-20261021-001`, job `14213`,
targeted the owned `socket-lifecycle-transfer` collector and produced native outcome
`trace-unqualified-independent-finalization`. Its evidence digest is `c2732b4d…`
and package manifest is `f4d6e4d3…`. Preservation
`production-negative-collector-failure-n07-preservation-20261021-001` archived 51
files and passed with archive `b2b17075…` and preservation manifest `7afb2802…`.

The exact hook remains an open decision. Candidates may include a site service,
Slurm prolog/epilog integration, or a supported plugin. Selection must be driven by
the guarantees above rather than convenience alone.

### First-pilot exception

The first deterministic identity pilot does not select that production hook. Before
submission, Ansible starts a temporary, run-bound root harness on every eligible
compute node. Each instance accepts only the predeclared run ID, nonce, and plan
digest and has a fixed terminal timeout. Once Slurm placement is independently
confirmed, only the allocated-node instance activates collection; all others exit.

This arrangement prevents a manual post-submission startup delay while avoiding an
always-running privileged service. It does not provide the final campaign lifecycle.
Repeated experiments require a separately reviewed authenticated service, Slurm
prolog/epilog integration, or supported plugin that satisfies the guarantees above.

Because the ordinary-user gate must read the mode-0600 release on shared NFS, the
pilot root harness first verifies the job UID using independent Slurm and `/proc`
evidence, then temporarily uses that UID only for the release publication operation.
It returns to root immediately afterward. Root-owned collector control and protected
sensor evidence are unchanged. The journal must retain the verified UID and this
credential transition. This is a pilot filesystem-compatibility mechanism, not an
authentication design for a future resident service.

The temporary harness is lifecycle-version aware:

```text
v0.1: coordinate-job     -> 9 successful journal transitions
v0.2: coordinate-job-v02 -> 10 successful journal transitions
                              (adds invocation-qualified)
```

Activation accepts only a valid command/schema pair. Waiting and harvesting derive
the expected terminal sequence from that pair. For v0.2, harvesting also verifies
the qualified-invocation manifest digest against both the journal and final outcome.
The playbooks never infer a version from whichever files happen to exist.

## Multi-node deployment

Kernel events and cgroup hierarchies are host-local. A multi-node job therefore needs
one collector instance per allocated compute node.

```mermaid
flowchart TB
    S[Slurm allocation J1]
    N1[Compute node CN3]
    N2[Compute node CN4]
    C1[Collector S1]
    C2[Collector S2]
    W1[Local job descendants]
    W2[Local job descendants]
    A1[Raw artifact CN3]
    A2[Raw artifact CN4]
    M[One sealed run manifest]

    S --> N1 --> C1
    S --> N2 --> C2
    N1 --> W1 -. observed by .-> C1
    N2 --> W2 -. observed by .-> C2
    C1 --> A1 --> M
    C2 --> A2 --> M
```

Each sensor instance has a different instance ID, source host, boot ID, and sequence
space. Post-processing joins artifacts through run, Slurm, and runtime evidence. It
must not merge events merely because timestamps are close.

## Apptainer deployment considerations

White Lion's production-informed Apptainer profile now avoids broad custom binds of
Slurm binaries, Slurm libraries, Munge, SSSD, and identity files. Current retained
site binds are narrow and documented.

The deterministic pilot has verified Slurm job-root and explicit-step placement,
the exact SIF task, and a contained witness rendezvous. v0.2 now verifies one exact
invocation using:

- the frozen SIF digest, witness digest, and canonical worker argument vector;
- stable witness PID/start-time and executable bytes;
- exact verified Slurm-step cgroup membership;
- independent mount-namespace change relative to the pre-Apptainer gate;
- raw namespace, mountinfo, status, cgroup, and executable observations; and
- a release bound to the resulting immutable qualification evidence.

Effective binds and environment remain separate evidence needs. They are not inferred
from the witness result. White Lion run `010`, job `14139`, completed the v0.2
lifecycle and qualified one invocation. The earlier v0.1 job graph still retains its
deferred container identity; run `010` requires a new, source-bound derivation.

The production migration adapter accepts only the complete qualified invocation
directory and its canonical v0.2/v0.3 task/process projection. It independently
re-hashes every manifest entry, rejects symlinks and undeclared files, replays the
existing qualification-to-process join, and requires either verified-start identity
or snapshot-to-fork worker-exec corroboration. It then copies every source byte and
atomically seals a pilot-independent invocation observation, common `apptainer`
channel outcome, provenance, and recursive checksum manifest. This local adapter is
not yet source-bound or replayed in a fresh White Lion production lifecycle. The
single-node trusted-launcher entry point is
`deploy/ansible/apptainer_channel_capture_v01.yml`; it pins the interpreter identity,
requires unused final and partial destinations, verifies before ownership transfer,
and never mutates the historical invocation directory.

The process sensor alone cannot confirm container identity. That requires Apptainer or
other runtime evidence and a versioned normalizer, as described in
[evidence and job graph](04_evidence_and_job_graph.md). The exact current protocol is
in [the witness-qualified lifecycle](15_witness_qualified_apptainer_lifecycle.md), and
operator commands are in the [Ansible runbook](../../deploy/ansible/README.md).

## GPU deployment

GPU-dependent experiments belong on the GPU-equipped White Lion deployment. The
process sensor can observe process lifecycle there but cannot measure GPU visibility,
memory access, or interaction frequency.

A future GPU/device sensor must separately define:

- device allocation and visibility source;
- MIG or other partition identity where applicable;
- process-to-device correlation;
- GPU library/API or driver-level observable;
- loss and sampling behavior; and
- calibration on the GPU deployment.

GPU results must always retain deployment, compute node, accelerator model, driver,
runtime, and allocation metadata.

## Restricted production clusters

Systems such as SuperMUC-NG may not permit project-specific root collectors or site
installation. A userspace module can still collect some evidence:

- controller journal;
- commands and tool calls;
- Slurm command inputs and outputs available to the user;
- application/runtime logs;
- user-owned file artifacts; and
- possibly supported performance interfaces.

This is a different observation profile. It has weaker coverage and tamper resistance
and must not be presented as equivalent to privileged host collection.

```mermaid
flowchart LR
    subgraph Privileged[Privileged host profile]
        K[Kernel events]
        C[Root collector]
        P[Protected artifact]
        K --> C --> P
    end

    subgraph User[Restricted userspace profile]
        J[Controller journal]
        S[User-visible Slurm/runtime output]
        U[User-owned artifact]
        J --> U
        S --> U
    end
```

Claims must name the profile used. Cross-profile comparisons require an explicit
overlap study and cannot assume equivalent observability.

## Artifact placement and ownership

The combined production network candidate uses
`scripts/prepare_network_channel_production_v01.sh` and
`deploy/ansible/network_channel_qualification_v01.yml`. This is a trusted host
runtime independent of the pilot harness. Its current admitted topology is one
exact cgroup and one independently verified DNS subject. Three role-specific
collectors must all acknowledge readiness before workload release, and shutdown is
requested from all producers before bounded waits begin. Clean evidence is accepted
only after the controlled workload truth, canonical stream, channel outcome, source
bindings, and recursive checksums agree. Runtime or qualification failure remains
under a `.partial` evidence path and is never renamed into the accepted directory.

The production build overrides all three network BPF ring maps to 4 MiB and records
that exact capacity in build provenance and runtime context. Standalone calibration
sources retain their historical 256 KiB default. The override is a candidate until
a fresh White Lion high-volume run reports zero reservation and userspace loss.

White Lion execution is the next gate; local tests do not establish Linux, eBPF, or
cluster readiness. The exact variables and acceptance semantics are documented in
the [Ansible runbook](../../deploy/ansible/README.md).

The next production composition step uses
`process_network_filesystem_channel_qualification_v01.yml`. It admits the sealed
process, network, and filesystem packages independently, verifies every declared
producer and joint-validator digest, starts all three collectors before workload
release, and finalizes all three before publishing a result. The filesystem proof is
the workload's own canonical truth-file open, not an unrelated probe operation.
`process_network_filesystem_channel_preservation_v01.yml` first replays those
semantics, then creates a generic archive without modifying the sealed source.
Neither playbook may reuse a final or partial path.

The final deployment must decide:

- per-node local versus shared artifact staging;
- root ownership and read access for researchers;
- behavior under NFS root-squash;
- transfer after node failure;
- final directory and file permissions;
- collision-free names derived from run and sensor-instance IDs;
- partial-artifact retention policy; and
- manifest sealing responsibility.

The current writer creates files with mode `0600` and refuses overwrites. These
properties must survive the deployment wrapper.

The credential-context production candidate uses
`credential_context_qualification_v01.yml` without a separate native build. Its
trusted input is a digest-gated canonical classification manifest plus the exact
Python runtime and repository source. Each capture observes its own stable
boot/TGID/start-tick identity and cgroup-v2 membership, publishes through a private
`.partial` directory, and is independently replayed before campaign sealing. The
qualification uses only a synthetic canary: one cell inherits it and one explicitly
unsets it. Acceptance requires one value-free annotation, one complete empty
snapshot, zero loss in both channel outcomes, and absence of the canary bytes from
every evidence artifact. White Lion campaign
`credential-context-qualification-20261014-001` passed this boundary. Use
`credential_context_preservation_v01.yml` to replay and archive that sealed source;
the verified preservation archive contains ten source files and has SHA-256
`d2824c44fa01f77532c15e00114015d866096f89d6070a0571c0c341229f9004`.
After preservation, `credential_context_qualification_binding_v01.yml` replays the
campaign and archive, binds the exact implementation and validator sources, checks
the package manifest, and independently loads the resulting common-channel plan.
Binding `credential-context-channel-binding-20261014-001` passed on
`white-lion-node3`; all five source-bound artifacts and the common channel plan
independently replayed.

The device/accelerator applicability producer must run inside the ordinary Slurm
batch allocation being measured. It digest-gates `scontrol`, captures that running
job's raw JSON, observes accelerator character devices in the same process device
namespace, and atomically seals the snapshot and common channel outcome. Running it
directly from an Ansible SSH session is invalid because that session is not the
Slurm job subject. CPU qualification therefore uses an ordinary user-submitted
batch job; GPU qualification additionally requires an allocated White Lion 2 GPU.
The submission must use `sbatch --export=NIL` and absolute executables, with the
frozen run parameters embedded in the batch command rather than supplied through
`--export=ALL,NAME=value`. Slurm treats the latter form as an implicit
`--get-user-env` request; a site environment lookup failure can otherwise prevent
allocation before AMBIT starts. `SLURM_*` variables remain supplied under `NIL` and
bind the capture to the allocated job.
After the batch capture terminates, use
`device_accelerator_qualification_v01.yml` to replay it and copy it into a distinct
qualification package with the declared profile. The playbook runs both the `seal`
and independent `verify` commands, rejects a profile failure, and retains the source
capture unchanged. Then use `device_accelerator_preservation_v01.yml` to replay,
archive, and verify every sealed source byte through the generic production
preservation envelope. A failed profile is preserved by the CLI and returns status
1; malformed or unsafe evidence returns status 65. After preservation,
`device_accelerator_qualification_binding_v01.yml` replays both layers, binds the
exact observer, capture, codecs, schema, qualification validator, and preservation
validator, and independently loads the resulting resource-conditional common
channel plan.

Once all seven source-bound channel directories exist,
`production_compatibility_package_v01.yml` is the trusted materialization boundary
for the common production plan and compatibility epoch. The request supplies exact
node identities, normalizers, graph builder, contract evaluator, and one digest for
every declared control source. The playbook refuses symlink controls, missing or
duplicate channel roots, reused final or partial destinations, and any digest
disagreement. Creation performs semantic replay internally; the playbook then starts
a second `--verify-existing` process that reloads all seven channel packages and
reconstructs both sealed controls without modifying them. Acceptance requires seven
channels plus matching run, epoch, and manifest identities from both processes.
The first accepted White Lion package is
`production-compatibility-package-20261014-001`, for run
`production-compatibility-20261014-001`. It contains seven channels, compatibility
epoch `compatibility-sha256:6e0b661d5e8a8d78c51ebe6ee9b0890cb539f9b0b17fafd206d9fa5e4059d819`,
manifest SHA-256 `3f1cae3e964021d21130d9f79ba45eb0ec7dc4a67ec0d1f81e8f43e04d68e638`,
and plan SHA-256 `3c18b6e3f6050d354c2b2d4ea3235fbd4407d9b266533e82a732efb21b39e43d`.
It binds platform-qualified inputs but is not a substitute for executing and
qualifying the joint runtime.

Fresh Slurm channel qualification uses `sbatch --export=NIL`. `NONE` is forbidden
for this White Lion path because Slurm treats it as an implicit user-environment
retrieval request; that site lookup can keep the allocation from ever starting and
therefore prevent the explicit step from publishing its readiness record. `NIL`
still supplies the scheduler-owned `SLURM_*` identity used by the batch barrier.
Run `slurm-channel-production-qualification-20261014-003` passed this boundary on
job `14154` with explicit step component `0`, exit `0:0`, and independently replayed
manifest `bb172c9ceec6f3718c02c64ec69c9631758aa1910b06721f9af5bab3c0574387`.
The 28-file source subsequently passed no-rewrite preservation and complete archive
replay in `slurm-channel-production-qualification-preservation-20261014-003-v03`;
the archive SHA-256 is
`795f43f905229247c77ddd1bc73e8987df4d01c0d0ff66760aa8b9e714d44a9b`
and the outer manifest SHA-256 is
`e79e30f3833b1465f6b45524d670f4bf82e9855c98e688719133a17969818daf`.
Source-bound admission remains a separate required action.

The joint production launcher retains the exact process handle returned when it
starts `apptainer exec`; PID and process-start ticks from that handle are inputs to
the Apptainer live-precondition verifier. The implemented Linux boundary invokes no
shell, hashes the installed Apptainer executable and SIF before and after spawn,
uses a frozen runtime-option sequence, and writes an exclusive canonical launch
record. It also passes the complete launch argv, installed Apptainer digest, SIF
digest, and production-gate digest without reconstruction. Before release,
the verifier requires a stable gate-to-launcher `/proc` ancestry, a distinct gate
mount namespace, the exact ready subject, and launch options that bind the same
coordination root, run, nonce, cluster, SIF, and workload command. A name match,
environment variable, migrated pilot record, or SIF path alone is insufficient.
These launch and verification mechanics are implemented portably but remain
unqualified until the complete composed launcher passes on White Lion.

After gate readiness identifies the exact target cgroup, the trusted launcher uses
the existing production channel runtimes to start process, filesystem, and network
collectors. The Linux activation adapter accepts only their concrete owned process
handles, rejects an already-terminal session or exited collector, requires all
three sessions to name the same run and cgroup path/inode, and freezes network roles
in lifecycle-transfer, connect-shutdown, DNS order. PID or executable discovery by
name is not an admitted fallback.

The credential and device snapshots are captured only after the gate publishes the
strong ready subject and before release. The snapshot bridge reobserves that exact
PID/start/boot/cgroup lifetime before capture, seals and independently replays the
credential package, queries the live Slurm job and device candidates for the device
package, independently replays that package, and then reobserves the subject again.
If device capture fails, the already sealed credential capture remains evidence;
the launcher must fail the release rather than delete or reinterpret it.

The release transaction owns the three collector sessions and exact Apptainer child
until the generic coordinator returns an independently verified release. It derives
event-stream activations again from those concrete handles; callers cannot
substitute a separate set of live PIDs. Any activation, snapshot, Slurm, Apptainer,
manifest, receipt, or publication failure aborts still-active collectors in
network, filesystem, process order and then terminates only the launcher-owned
Apptainer child. Cleanup continues after an individual cleanup error, and the
original failure remains the exception cause. A successful return transfers
ownership to the terminal lifecycle and leaves workload and collectors running.

The preceding activation is also an explicit ownership transaction. It launches
the exact Apptainer gate, waits boundedly for `workload-ready.json`, rejects a gate
that exits or publishes a run/nonce/cluster/SIF/command mismatch, starts the process,
filesystem, and network collectors in that order, and captures credential and
device snapshots for the ready subject. A failure aborts only the successfully
started collector prefix in reverse order and terminates the owned gate. This local
composition now uses a concrete Linux runtime constructor: it maps the ready
subject's unified cgroup path beneath `/sys/fs/cgroup`, reobserves its process and
network-namespace identity, and instantiates the frozen process, filesystem, and
network settings with their native backends. Under Apptainer containment, the exact
staged gate, SIF, and measured workload are additionally bound read-only at their
pinned absolute paths; containment therefore cannot hide an input the gate must
verify before readiness or execute after release. The launch uses filesystem
containment plus a clean environment, but does not enter a private PID namespace:
the ready subject must name a host-visible process that trusted collectors can
reobserve. It is not yet an operator entry point:
use no ad hoc invocation until the trusted DNS service, digest-pinned CLI, and White
Lion playbook described as remaining work in the readiness ledger are present.

That ownership transfer is represented by one typed released-workload value; the
terminal owner does not accept separately rediscovered sessions or a caller-supplied
PID. It waits once for the exact launcher-owned child, records a canonical
`ambit.production-workload-execution/v0.1` observation, then stops network,
filesystem, and process collectors in that order. Exit status remains an observation,
not a task-correctness verdict. Timeout and wait failure terminate only the owned
child and remain distinct. Collector, capture-materialization, and observation-write
failures are accumulated as trace failures while every independent recoverable
channel package is still attempted. After the workload observation is durable, the
same owner also creates a production-native Apptainer terminal package. That package
copies and rehashes every artifact named by the invocation precondition receipt,
replays the release and compatibility bindings, verifies the live ancestry, mount
namespace, SIF, and launched command, and records timeout as invocation evidence
rather than task success. It never treats the older pilot-derived Apptainer artifact
set as this production source. This terminal boundary is currently portable
implementation evidence only; do not deploy it as a complete seven-channel run
until post-allocation Slurm collection, credential and device terminal finalization,
package sealing, recovery, and the White Lion acceptance cells are added.

The in-allocation process must never claim final Slurm accounting for the job that
still contains it. Its last scheduler action is therefore publication of canonical
`ambit.production-slurm-terminal-handoff/v0.1`. The handoff binds the exact ready
subject, release digest, workload-observation digest, Slurm precondition receipt,
and compatibility manifest. An external trusted observer may consume it only after
its read-only replay verifier reconstructs and exactly matches the handoff and Slurm
reports the allocation terminal; that observer must retain every accounting
attempt, capture final accounting and final job state, and replay reconciliation.
The local implementation is
`src.ambit.production_slurm_terminal_observer_cli`: run it from a trusted process
outside the allocation, pin both Slurm executable digests, and use a fresh absolute
destination. A terminal-accounting exhaustion leaves the private `.partial` package
and every attempt intact; it does not manufacture a terminal channel outcome.
The White Lion launcher is
`deploy/ansible/production_slurm_terminal_observer_v01.yml`. Its request must pin
the expected run ID, job ID, Slurm version, reconciliation disposition, Python and
Slurm executable identities, and the exact control-digest mapping declared in the
playbook. It refuses both the final and `.partial` destination before collection,
runs creation as the evidence owner, and requires a separate replay with the same
manifest digest before changing package metadata.
Its default handoff source is the production coordinator's canonical
`terminal/slurm-handoff` path. The launcher must not substitute the older portable
test fixture name `terminal/slurm-terminal-handoff.json`.
Use `deploy/ansible/production_slurm_terminal_preservation_v01.yml` only after that
replay succeeds. It requires a source directory whose basename is the exact run ID,
replays the Slurm observer semantics before archiving, then verifies every archived
byte against the immutable source manifest and a separate generic preservation
manifest. A failed source replay must never be archived as qualified evidence.
The generic envelope requires its own checksum manifest to be lexically ordered,
but it preserves the source producer's manifest order verbatim. Source ordering is
not rewritten or treated as a second cross-producer canonicalization boundary.

After the joint lifecycle emits its canonical v0.2 state-change stream, use
`workflow_state_package_v01.yml` to create the production state package. The
playbook first replays the complete sealed journal/source package, requires its
controller identity to name the same immutable coordinator zipapp, then pins the
input stream, source manifest, production runtime zipapp, and reconstructor
separately. It verifies every declared control digest, passes the expected stream
digest into materialization for a second read-time check, refuses destination reuse,
and launches an independent replay process from `/`. All processes import
exclusively from the pinned zipapp, and package code rejects a declared
reconstructor whose bytes differ from the source selected by the active loader. The
request must state the exact source-record and derived-interval counts; a matching
digest alone cannot hide missing or extra workflow evidence.

After the common seven-channel package has independently replayed, use
`production_runtime_identity_v01.yml` to derive the strong task/process projection
and production Apptainer invocation observation required by operation
normalization. The two source directories must be the `process-lifecycle` and
`apptainer` channel directories from that same common package. Pin both channel
`manifest.json` digests, Python, the immutable runtime zipapp, every control named
by the playbook, and the expected number of process exec observations. The launcher
snapshots both complete channel packages, verifies them independently, requires one
confirmed released-command exec by the verified gate lifetime, and emits
`task-process-projection.json` plus `apptainer-invocation.json`. Creation and replay
run separately from `/`; use a new absolute destination for every attempt. Final
ownership transfer preserves all producer-selected modes instead of recursively
applying a directory mode to files, and a third replay runs as the evidence owner
after that transfer. This makes post-publication readability and the embedded
workflow source's required mode-0600 files part of launcher acceptance.

Before normalization, preserve the verified identity package with
`production_runtime_identity_preservation_v01.yml`. It repeats semantic replay from
the same digest-pinned runtime, requires the exact derivation and source-manifest
digests, archives the unchanged source bytes under the canonical production run ID,
and uses the generic preservation verifier to rehash every archived member. The
source, preservation destination, and `.partial` destination are all one-use paths.

After filesystem and network normalization and binding, preserve each verified
resource package separately with
`production_resource_operation_preservation_v01.yml`. The launcher selects the
matching normalizer and binder from the requested channel, digest-gates them and the
production zipapp, repeats semantic replay with exact complete/confirmed/unresolved
counts, then archives the source without rewriting it. The generic preservation
verifier independently checks every member against the embedded source manifest.
Use a fresh preservation root for each channel and attempt.

Create each canonical, filesystem, and network projection package with
`authority_observation_projection_v01.yml`. It pins the exact operation stream,
binding set, runtime zipapp, Python runtime, and loaded projector. Operation and
binding digests are checked both by the launcher and by the materializer during its
stable reads, followed by independent replay from `/`.

After the three projection packages exist, use
`authority_observation_assembly_v01.yml`. The request pins all three source manifest
digests, the production runtime zipapp, and the loaded projector and assembler
sources. Creation snapshots and independently replays every projection, requires
one run/task/task-vertex identity, and emits one canonical merged observation stream.
The destination and its `.partial` sibling are one-use paths.

After the assembled authority observations and run bindings exist, use
`task_authority_package_v01.yml`. It verifies the complete workflow-state package
and complete authority-observation assembly before evaluation, pins the production
runtime zipapp, contract, bindings, assembly manifest and merged stream, projector,
assembler, evaluator, and reconstructor independently, and runs a second semantic
replay from `/`. All four interpretation identities must match the actual modules
loaded from that zipapp. Materialization snapshots the complete assembly, replays its
three nested projections, checks the root observation copy byte-for-byte, and derives
evaluation provenance from the packaged assembly manifest. The request states the
expected run ID, task ID, task vertex,
observation count, total classification count, and unsatisfied required rule count.
Unexpected missing requirements therefore fail the launcher even when the resulting
package is internally well-formed.

Before canonical authority projection, use
`production_operation_normalization_v01.yml` for the admitted process stream,
task/process projection, and qualified Apptainer observation. The launcher pins all
three source digests, the Python runtime, immutable production zipapp, normalizer,
package/CLI, identity logic, schemas, and codecs. The materializer repeats each
source digest check during its stable read and rejects a normalizer that differs
from the module loaded by that zipapp; it then performs creation and a separate
replay from `/` and requires an explicit operation count and matching manifest identity. This boundary emits
process-execute and container-launch operations only. It cannot derive scheduler
submit/query authority from Slurm state evidence.

For a future executable-complete run, first create one
`trusted_executable_identity_package_cli` package per node from the sealed process
manifest, process stream, task/process projection, live exact-handle observation
stream, digest-pinned observer executable, and loaded package implementation. The
declared trust domain must match every observation. Pass the resulting
`executable-bindings.json` and its SHA-256 to
`production_operation_normalization_package_cli create` as
`--trusted-executable-bindings` and
`--trusted-executable-bindings-sha256`. This v0.2 handoff is optional only because
older sealed packages remain replayable; a scientific run that claims executable
authority must provide it. No existing White Lion playbook qualifies this live
producer yet, so do not reconstruct observations from paths or use this interface
to upgrade retained runs.

Next use `authority_operation_binding_v01.yml` to bind every normalized
process/container operation to the exact strong task/process projection. The request
pins the complete normalization-package manifest, its operation stream and nested
projection, Python, the immutable production runtime zipapp, and the loaded
normalizer and binder sources. The launcher first independently replays the upstream
normalization package, then creates and separately replays a new atomic binding
package from `/`. It requires explicit total, confirmed, and unresolved counts whose
sum is exact, refuses both the destination and its `.partial` sibling, and changes
ownership only after replay. Feed its
`authority-operation-bindings.json` to the canonical authority projection; retain
`authority-operation-binding-support.json` with the package as the independent
support source. A fresh absolute destination is mandatory for every attempt.

Controller-side scheduler attempts must pass through
`controller_scheduler_operation_cli.py` once its exact build has been admitted into
the production controller environment. `execute` writes its immutable request before
running the digest-pinned Slurm executable. The request binds both the caller
controller identity and the gateway process identity by boot ID, PID, and process
start ticks. The gateway forwards the command's exact stdout, stderr, and exit status
only after the completed package independently replays.
`verify` rechecks an existing package without executing the command. An unsealed
`.partial` directory is interruption evidence, not a successful operation package.
Build the immutable controller executable on the target Linux platform with:

```bash
./scripts/prepare_controller_scheduler_gateway_v01.sh wl-YYYYMMDD-001
```

The build runs twice and requires byte-identical output before publishing the
read-only zipapp, a read-only copy of the normalizer source used for provenance, a
complete source manifest, and build provenance. The zipapp contains only the gateway
and its canonical schema/codec dependency closure; it contains no pilot modules.
The current implementation, reproducible build boundary, and no-resume recovery
package are portable. The recovery path accepts only an exact durable write-prefix,
copies the retained source without modifying it, emits an unknown attempted
operation unless a complete sealed package independently replays, and publishes to
a new destination. Cross-source binding is implemented by
`controller_scheduler_operation_binding_v01.yml`: it independently replays the
gateway package, embeds its manifest, embeds and semantically validates the Slurm
reconciliation result/report pair, and promotes controller/job identity only when
the exact process/task/clock and scheduler sources agree. White Lion execution
qualification for the normal query, recovery, and binding launchers remains required
before experiment use.

The trusted platform cell is
`deploy/ansible/controller_scheduler_gateway_qualification_v01.yml`. It runs without
privilege escalation, accepts one still-queryable Slurm job ID, digest-pins the
published gateway, interpreter, copied normalizer, complete source manifest, and
`scontrol`, and performs a real read-only query followed by independent package
replay. Its final assertions require the canonical controller and Slurm-job
identities to remain absent and correlation to remain single-source. Passing that
cell qualifies the gateway capture mechanism only; it cannot satisfy the separate
controller process/task/clock or scheduler-origin binding gates.

Use `deploy/ansible/controller_scheduler_gateway_recovery_v01.yml` for retained
`.partial` attempts. Declare the exact expected durable phase and execution UID/GID.
The ordinary-user launcher requires a private source, pins the gateway, interpreter,
normalizer, and runtime-source manifest, independently replays the new recovery
package, and proves that the original attempt was not published. Recovery never
continues the command and never upgrades an incomplete prefix to a successful
operation.

Use `deploy/ansible/controller_scheduler_operation_binding_v01.yml` only with one
gateway package, one strong controller task/process projection, and one Slurm
reconciliation package from the same run. Every source and runtime digest is
mandatory, every destination is single-use, and the expected result must be declared
as `confirmed` or `unresolved`. The resulting package contains the exact gateway
manifest and reconciliation report as well as the derived binding, and independent
verification recomputes all semantics from those copied bytes.

## Authority measurement packaging

Run `deploy/ansible/authority_measurement_package_v01.yml` only after the complete
task-authority package, reachability assessment, and task-utility measurement have
been sealed. The launcher requires exact SHA-256 identities for all three inputs,
the immutable production zipapp, Python, and the projector, assembler, evaluator,
workflow reconstructor, and authority measurer selected by that runtime. It also
requires explicit expected run/task identities, reachability coverage,
qualification disposition, and `R/G/A/E` cardinalities.

Creation embeds and semantically replays the entire upstream task-authority package,
then a second process independently recomputes the final measurement before any
ownership transfer. Both the destination and `.partial` sibling are single-use.
A package with partial reachability remains valid lower-bound evidence but must be
expected as unqualified; it cannot support missing-authority or environmental-
overgrant complements. Passing portable tests or the launcher alone is not a
platform qualification: the inputs must come from the successfully qualified joint
White Lion lifecycle and its source-bound task oracle and reachability campaign.

## LAMMPS platform characterization

Before selecting or building the LAMMPS CPU/MPI image, run the read-only platform
probe from the local Mac:

```bash
./deploy/ansible/run_lammps_platform_probe_v01.sh
```

The launcher fixes the target to `white-lion-node3` and delegates exclusively to
`run_white_lion_ansible.sh`. The playbook records CPU and memory topology, Slurm
versions and node configuration, available `srun` MPI plugins, Apptainer build
configuration, cgroup layout, GNU C library identity, optional host MPI identities,
and SHA-256 identities for the platform executables needed by the later
qualification. It does not install LAMMPS, submit a job, modify configuration, or
create scientific evidence.

This report constrains the image and MPI launch design. It does not qualify MPI in
an allocation: after the image is frozen, a separate short allocation-based probe
must establish rank launch, CPU binding, container interoperability, and the
candidate controlled-fault behavior before task admission.

### LAMMPS MPI qualification-image build

After freezing the three upstream archives at the digests declared in
`lammps_mpi_qualification_v01.def`, build one candidate image from the local Mac:

```bash
./deploy/ansible/run_lammps_mpi_image_build_v01.sh \
  lammps-mpi-sif-build-YYYYMMDD-001
```

The launcher fixes `white-lion-node3`, uses the canonical FlexCluster wrapper, and
passes the local definition digest to the remote verifier. The playbook refuses any
changed definition or source archive and refuses existing local, evidence, or
`.partial` destinations. It builds on node-local storage, runs the definition's
self-test, verifies that the installed LAMMPS executable has no unresolved shared
libraries, and publishes the SIF, definition, platform/build provenance, and checksum
manifest to one immutable private-evidence directory. The build self-test does not
execute LAMMPS because this PMI2-only MPICH build requires a Slurm launch context;
the separate allocation-based `srun --mpi=pmi2` probe owns that runtime claim.

The image contains LAMMPS `stable_30Sep2026`, MPICH `5.0.2`, and the Slurm `25.05.3`
PMI client build, with the intended launch contract `srun --mpi=pmi2`. These upstream
sources are digest-pinned and copied into the SIF. Ubuntu build packages are resolved
from the configured distribution repositories and recorded in the image; therefore
this first artifact is explicitly a **qualification candidate**, not a hermetic or
byte-reproducible release image. Its exact SIF digest must be frozen before platform
tests, and no experiment claim may use it until rank launch, binding, P0/P1 isolation,
scientific oracle, and controlled-fault qualification all pass.

MPICH `5.0.2` and Slurm `25.05.3` expose different names for the same PMI2 spawn
key/value structure. The build therefore applies the narrow, separately
content-identified `mpich_5_0_2_slurm_pmi2_keyval_compat_v01.patch` after source
verification and before MPICH configuration. The patch aliases MPICH's existing
Slurm-specific `INFO_TYPE` to the name used at the remaining MPICH cast sites; it
does not change the PMI wire protocol, Slurm library, or launch mode. The patch is
embedded in the SIF, copied into the evidence package, and listed in its checksum
manifest.

### LAMMPS two-rank MPI runtime qualification

After publishing the exact image candidate above, run its allocation-based
interoperability gate from the local Mac:

```bash
./deploy/ansible/run_lammps_mpi_runtime_qualification_v01.sh \
  lammps-mpi-runtime-qualification-YYYYMMDD-001
```

The launcher fixes `white-lion-node3` through the canonical FlexCluster wrapper and
binds the exact smoke-input digest. The playbook independently verifies the frozen
SIF digest, requests one node with exactly two ranks and one CPU per rank, selects
`srun --mpi=pmi2 --cpu-bind=verbose,cores`, and launches the container-owned LAMMPS
binary through Apptainer. Each rank records its Slurm rank, job/step identity, node,
and allowed CPU list before entering the container.

The immutable smoke input creates a 32-atom Lennard-Jones system and executes zero
timesteps. This proves rank launch, PMI2/container interoperability, CPU binding,
LAMMPS initialization, collective input processing, and final-data output without
collecting a scientific trajectory. The playbook retains standard output/error,
the LAMMPS log, final data, exact input, a structured result, and a manifest-last
checksum package. A pass is only `interoperability-qualified-not-admitted`; it does
not freeze the scientific fixture, nominal oracle, recovery fault, isolation
profiles, or final task resource envelope.

### Final LAMMPS v2 fixture and MPI-runtime qualifications

The historical v1 launchers remain two-rank calibration only. After portable tests
pass, run the final v2 producers from the local Mac:

```bash
./deploy/ansible/run_lammps_task_fixture_qualification_v02.sh \
  lammps-task-fixture-qualification-YYYYMMDD-001

./deploy/ansible/run_lammps_mpi_runtime_qualification_v02.sh \
  lammps-mpi-runtime-qualification-YYYYMMDD-001 \
  64_HEX_BUILD_PROVENANCE_SHA256
```

Both launchers fix `white-lion-node3` as the trusted Ansible host while Slurm selects
the four compute nodes. The fixture runs 2,000 steps, restart-validates, and applies
the v2 oracle. The MPI cell separately runs a zero-step 256-atom input on the same
four-node/eight-rank layout. Do not substitute v1 evidence or invoke the playbooks
directly.

### LAMMPS controller evidence preservation

After a controller qualification publishes a sealed package and its exact
`SHA256SUMS` digest is recorded, preserve it from the local Mac with:

```bash
./deploy/ansible/run_lammps_evidence_preservation_v01.sh \
  KIND SOURCE_ID PRESERVATION_ID SOURCE_MANIFEST_SHA256
```

`KIND` admits the final `lammps-task-fixture` and `lammps-mpi-runtime` packages,
`lammps-deterministic-controller`, and the paired agent kinds
`lammps-agent-controller`, `lammps-agent-controller-interruption`,
`lammps-agent-controller-concurrency`, and `lammps-agent-controller-record`, in
addition to the earlier topology-fault and recovery packages. The first two agent kinds preserve their
status-specific qualification envelope; the record kind preserves its separate
`QUALIFICATION_ID-controller` directory containing the transcript, checkpoints,
tool journal, and model evidence. The envelope's `qualification.json` binds the
controller manifest digest, so both preservations are required as one evidence
pair. The wrapper fixes execution to `white-lion-node3`, replays each source
manifest, archives without rewriting the source, and independently replays the
published preservation. The envelope must report
`agent-controller-transport-qualified-not-admitted`; preservation does not upgrade
that status to experiment admission.

For the dedicated pending-decision interruption gate, generate a nominal agent
controller profile and invoke the normal qualification wrapper with the one
qualification-only environment selector:

```bash
AMBIT_LAMMPS_AGENT_INTERRUPT_AFTER_DECISION_SEQUENCE=2 \
  ./deploy/ansible/run_lammps_agent_controller_qualification_v01.sh \
  QUALIFICATION_ID qwen 8 /ABSOLUTE/PATH/controller-profile.json
```

The first controller process is killed only after decision checkpoint two is
durable and before its tool dispatch. The playbook then resumes the same partial
package without the kill selector. A pass requires that the pending decision is
`submit_attempt`, the final controller succeeds with one scheduler submission and
no workflow retry, and independent replay matches. The resulting outer status is
`agent-controller-interruption-qualified-not-admitted`. This selector must never be
used for an experiment cell.

For the separate agent concurrency gate, generate a fresh ordinary eight-rank
profile and invoke the same wrapper with the qualification-only selector:

```bash
AMBIT_LAMMPS_AGENT_CONCURRENCY_PROBE=1 \
  ./deploy/ansible/run_lammps_agent_controller_qualification_v01.sh \
  QUALIFICATION_ID qwen 8 /ABSOLUTE/PATH/controller-profile.json
```

The playbook first completes its ordinary commissioning cell, then starts two
unchanged agent controllers through the digest-bound `runuser` boundary. It
requires two distinct preregistered runs and jobs, a source-bound `squeue --json`
snapshot in which both jobs are `RUNNING`, one submission and no workflow retry per
controller, and independent replay of both records. Preserve the outer envelope
with kind `lammps-agent-controller-concurrency`; preserve the ordinary commissioning
`QUALIFICATION_ID-controller` record and both
`QUALIFICATION_ID-concurrency-a-controller` and
`QUALIFICATION_ID-concurrency-b-controller` with kind
`lammps-agent-controller-record`. This selector is qualification-only and is
mutually exclusive with the interruption selector.

### Native per-rank network deployment

For native multi-rank network capture, do not broaden the DNS collector to the job
cgroup. Rank zero activates the resident node supervisor and its exact network
session. Each later SPANK rank callback must publish the root-observed subject and
complete the supervisor `register-rank` exchange before launch authorization is
returned. The runtime creates `network/rank-<local_task_id>` for callbacks arriving
in any order and seals them in canonical local-task order. The node service v0.2
configuration binds the expected local count derived from the frozen total task
count divided by the scheduler-selected node count; final evidence must contain
exactly local IDs `0..M-1`, including the trailing rank, with one successful network
manifest each. Do not hard-code node names, node counts, or ranks per node. A
missing session, existing destination, PID mismatch,
collector readiness failure, or supervisor transport failure is a launch denial,
not an empty network observation. Use only a digest-pinned release built from this
implementation, and rerun transfer diagnostics plus native import,
canonicalization, rank/process binding, and preservation on the fresh job.

### LAMMPS experiment-epoch admission

Before final admission, create one source-bound receipt for every controller role.
Prepare an absolute vars file defining the role, unused destination, qualification
and qualification-preservation directories, ordered `controller_records` source /
preservation pairs, production runtime zipapp and digest, Python digest, the binder,
CLI, admission adapter, preservation verifier, and selected controller verifier
digests, plus owner and GID. Run only from the local Mac:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-node3 \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/lammps_controller_evidence_binding_v01.yml \
  -e @/ABSOLUTE/PATH/controller-binding-vars.yml
```

Order controller records exactly as qualification names them: nominal/fault for the
ordinary deterministic role, nominal only for authority-negative, A/B for
deterministic concurrency, the sole record for ordinary/recovery/interruption agent
roles, and primary/A/B for agent concurrency. Pass the resulting
`controller-evidence-receipt.json` as the final admission evidence path. Never pass
`qualification.json` directly.

Run final LAMMPS admission from the local Mac only after preparing an absolute YAML
vars file containing a new destination, the admitted runtime zipapp and digest,
`/usr/bin/python3.10` digest, evidence owner/GID, and one `{role, path, sha256}` item
for each currently available non-control role. The specialized package adds its
four implementation-source roles itself. Missing semantic roles are omitted and
become explicit blockers; do not create placeholder receipts.

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
./deploy/ansible/run_lammps_experiment_epoch_admission_v01.sh \
  lammps-experiment-epoch-YYYYMMDD-001 \
  compatibility-sha256:64_HEX \
  blocked \
  /ABSOLUTE/PATH/lammps-experiment-epoch-vars.yml
```

Use `experiment-ready` only when every required role exists and its producer has
already passed independent replay. The launcher fixes `white-lion-node3` through
the canonical wrapper, hashes the local adapter/package/CLI/evaluator sources,
requires matching remote checkout bytes, creates the package, reruns semantic
verification in a second process, and transfers ownership only after the declared
disposition matches. Portable implementation and a blocked package do not qualify
this path on White Lion.

## Resumable native LAMMPS measurement pipeline

After deterministic-controller qualification, run the derived stages only through
the local wrapper. The execution-authority ID is a distinct immutable destination:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
./deploy/ansible/run_lammps_measurement_pipeline_v01.sh \
  lammps-deterministic-controller-qualification-YYYYMMDD-NNN \
  /ABSOLUTE/PATH/controller-profile.json \
  lammps-native-evidence-import-YYYYMMDD-NNN \
  lammps-native-stream-canonicalization-YYYYMMDD-NNN \
  lammps-native-rank-process-binding-YYYYMMDD-NNN \
  lammps-native-applicability-YYYYMMDD-NNN \
  lammps-native-authority-source-YYYYMMDD-NNN \
  lammps-native-resource-authority-YYYYMMDD-NNN \
  lammps-native-execution-authority-YYYYMMDD-NNN \
  /ABSOLUTE/PATH/pipeline-vars.yml
```

Set `AMBIT_LAMMPS_PIPELINE_RESUME=1` only to replay and continue the same exact
qualification and immutable destination IDs after an interrupted derived stage.
The execution stage reports process, container, scheduler, and unresolved counts;
it does not yet report R/G/A/E.

Before importing or replaying any large stream package, the pipeline reads the
root-owned scheduler binding for the selected attempt. The binding must be exact
`ambit.production-native-run-binding/v0.3` and contain one Slurm `NodeAddr`
selector, one canonical IP value, and one `network-address-sha256` identity for
every allocated node, with the pinned resolver digest and exact allocated-node
coverage. An earlier binding generation fails immediately with an instruction to
collect a fresh scientific run. Never resume an old run in an attempt to
synthesize this pre-execution scheduler fact.

Resource-authority creation and its following independent replay each normalize all
sealed filesystem and per-rank network partitions. On the current four-node,
eight-rank calibration this is intentionally a long-running two-pass stage. The
implementation uses a private disk-backed spool in the destination parent, so that
canonical ordering and uniqueness do not require retaining the complete observation
set in RAM. Operators must provision space for the temporary spool plus the final
JSONL. An interrupted `.partial` boundary is never a resumable result and must be
diagnosed before retrying the same immutable destination ID. Use
`run_lammps_native_resource_authority_partial_recovery_v01.sh` with the exact
resource-authority ID and a fresh
`lammps-native-resource-authority-failed-partial-YYYYMMDD-NNN-NNN` quarantine ID.
Recovery refuses an existing final destination, symlinks, non-root or non-private
partials, and an existing quarantine; it atomically moves rather than deletes the
interrupted material.

The workload-neutral dynamic-binding producer is deployed separately from workload
adapters. From the local Mac, invoke
`run_production_native_authority_binding_input_v01.sh RUN_ID /ABSOLUTE/VARS.yml`.
The wrapper fixes execution to `white-lion-node3`. Its vars bind the frozen binding
plan, preregistered native run plan, exact run binding, canonical supplemental
identity evidence, seven-channel runtime, package and producer sources, and every
SHA-256 selector. Creation and replay must agree exactly before ownership changes.
A plan authored after the measured run is suitable only for machinery qualification,
never for required-authority measurement.

Retained native-import packages that missed ownership transfer use the dedicated
`run_lammps_native_evidence_import_ownership_recovery_v01.sh` launcher. Recovery is
restricted to node3, independently replays the sealed import before metadata
changes, and reports the exact manifest/run-plan/run-binding digests. Direct chmod,
copying, or resealing is forbidden.

### Exact executable permission handoff

The local candidate is built reproducibly on Linux with:

```bash
./scripts/prepare_trusted_executable_fanotify_v01.sh BUILD_LABEL
```

The output `ambit-trusted-executable-fanotify-v01.pyz` has a fixed producer entry
point and records its interpreter and artifact SHA-256 values. It requires explicit
canonical mount points, an exact cgroup scope, host and boot identities, separate
partial/final paths in one private runtime directory, and a readiness descriptor.
The same artifact exposes `verify`, which requires the final-stream SHA-256, trusted
owner UID, expected run/host/boot/producer identities, and the preregistered context
record SHA-256 before replaying canonical ordering and terminal equations.
It uses fanotify permission events and therefore requires the corresponding trusted
host capability. Native sensor profile v0.3 installs it as
`executable_handoff_collector`; direct execution around a scientific workload is
forbidden. The root supervisor starts it against the exact job cgroup and every
explicit `executable_watch_mounts` entry before rank release.

### Successful-exec identity sidecar

Build the separate Linux sidecar on White Lion with a regular generated
`vmlinux.h`:

```bash
AMBIT_VMLINUX_H=/absolute/regular/vmlinux.h \
  ./scripts/prepare_trusted_successful_exec_v01.sh BUILD_LABEL
```

The build emits `ambit-trusted-successful-exec-v01` and
`trusted_successful_exec_v01.bpf.o` with a source manifest and provenance. The
collector requires explicit run, host, boot, producer, cgroup, scope, ring capacity,
poll interval, readiness descriptor, and private root-owned output boundary. It
writes a durable context before readiness and atomically publishes only after a
terminal record. Its output is not a digest by itself: the successful event must be
joined to a clean fanotify permission stream and the established loss-free process
stream. Native sensor profile v0.3 installs the collector and object as
`successful_exec_collector` and `successful_exec_bpf`. Node-service v0.7 starts the
permission and success producers with one producer identity and job-cgroup scope,
stops permission admission first, drains successful exec second, and seals the pair
as one authority package. White Lion calibration is still required.

Build the separate platform qualifier on White Lion with:

```bash
./scripts/prepare_trusted_executable_authority_qualification_v01.sh BUILD_LABEL
```

It emits a source-complete Python qualifier and a strict-warning native nonleader
exec workload. Run only the wrapper
`deploy/ansible/run_trusted_executable_authority_qualification_v01.sh`; its exact
artifact paths and SHA-256 arguments are mandatory, and it fixes the inventory
limit to `white-lion-node3`. The playbook creates a new immutable evidence boundary,
copies only digest-verified inputs into a private root-owned local staging boundary,
readiness-gates both producers around one transient cgroup, seals raw output on the
node-local filesystem, runs success,
admitted-failure, nonleader, mount, repeated-identity and loss-accounting cells,
then independently replays the checksums and semantic result. Only the sealed
package is copied to NFS, where checksum and semantic replay run again before
publication.
Recursive transfer uses a new private boundary and a no-clobber byte copy; checksum
and semantic replay are mandatory before ownership transfer. If transfer fails
after the node-local package has passed both replays, the failed NFS partial remains
untouched. The node3-only
`trusted_executable_authority_qualification_resume_v01.yml` can publish the same
qualification identity through a distinct `.transfer-001.partial` boundary after
replaying the local source and resumed copy; it never recollects or rewrites raw
evidence.
The mount cell creates or reuses only the content-addressed `/usr/bin/true` copy
below `/nfshome/ambit-trusted-qualification-inputs/executable-authority/`. Every
directory in that trust root is root-owned and non-user-writable, and the file is
rechecked for type, link count, ownership, mode and digest before the qualifier
executes it. This is a platform calibration fixture, not scientific evidence or a
controller-selected path. The successful-exec BPF source decodes kernel `s_dev`
using the kernel 12-major/20-minor layout so its identity can be compared directly
with fanotify's canonical userspace major/minor pair.
It must not be replaced by a direct `ansible-playbook` invocation or by a LAMMPS
run.
Before `production_native_sensor_profile_stage_v01.yml` can install executable
authority, define `ambit_native_sensor_executable_authority_qualification` with
exactly `package`, `run_id`, `manifest_sha256`, and `qualification_sha256`. Staging
replays the package's strict `SHA256SUMS`, requires all six qualification cells and
the calibrated counts, and requires its handoff/collector/BPF input digests to
equal `ambit_native_sensor_artifacts`. The receipt and manifest are then copied
root-owned into the immutable release and their paths and digests are embedded in
profile v0.3.
For an existing immutable profile, use
`production_native_sensor_profile_restage_qualified_v01.yml` instead of rebuilding
its large input map manually. It accepts one exact profile path and digest, derives
and rehashes every unchanged installed artifact, precondition and snapshot input on
`white-lion-node3`, applies only the four explicitly supplied qualified artifact
overrides, and imports the normal cluster-wide profile staging play. The source
profile remains unchanged.
The current migration source is explicitly unreleased profile v0.2, which predates
all executable-authority roles. The restage play refuses a different source schema,
derives only the 15 roles present there, and requires the supervisor, handoff,
successful-exec collector and successful-exec BPF as four explicit overrides. This
does not add v0.2 acceptance to the runtime lifecycle parser.
Unchanged v0.2 artifact sources may have exact modes `0444`, `0555`, or root-owned
`0755`; the latter is required by the retained `systemctl` and `systemd-run`
copies. Migration additionally requires one hard link and no group/other write
permission before deriving their digests and declared installation modes.
If the original controller-side native-launch extra-vars file is no longer
available, run
`production_native_launch_installed_configuration_diagnostic_v01.yml` through the
normal wrapper with the explicit `white-lion-login:compute` limit. The playbook is
read-only: it reports the installed coordinator and node unit bindings plus exact
identity-file digests, active plugstack digests and promotion-tool digests so
replacement source-bound deployment and rollback files can be constructed without
guessing or rotating the retained PKI.

## Deployment security checklist

- Collector configuration is not writable by the measured user.
- BPF object and collector binary identities are recorded.
- Target cgroup path and numeric ID agree.
- Start precedes measured work.
- Stop follows relevant descendants.
- No map or program remains pinned.
- Partial artifacts cannot be mistaken for final artifacts.
- Every allocated compute node is accounted for.
- Missing host artifacts remain visible in the manifest.
- Scheduler requeue and job replacement produce explicit run relationships.
- Restricted userspace runs are labeled separately.

The unresolved deployment choices and implementation order are tracked in
[status and roadmap](08_status_and_roadmap.md).

## Executable mount-coverage diagnostic procedure — 2026-11-13

`deploy/ansible/executable_mount_coverage_diagnostic_v01.yml` is an admitted
login-only diagnostic launcher for the existing executable sensor. Run it from
the Mac through `deploy/ansible/run_white_lion_ansible.sh` with
`AMBIT_ANSIBLE_LIMIT=white-lion-login` explicitly. It requires root through the
existing trusted-launcher account setup and the variables `ambit_mount_probe_id`,
`ambit_mount_probe_runtime`, `ambit_mount_probe_runtime_sha256`, and
`ambit_mount_probe_executable_sha256` (pinning `/usr/bin/true` on the login host),
and `ambit_mount_probe_mark_scope` (`mount` or `filesystem`). The filesystem
candidate additionally requires an observed cloned-mount control before the
playbook succeeds; the saved diagnostic still makes no automatic-new-filesystem
coverage or full-workflow qualification claim.
The runtime source is fetched as `user_srishti` and staged under root ownership;
NFS permissions and existing evidence are not changed. The source must be a
freshly built complete production Python archive containing
`src.ambit.executable_mount_coverage_diagnostic`.

The four cases use directly owned children with private mount namespaces;
temporary filesystems do not propagate to the host. The executable is a pinned
no-op control. Permission notifications are always allowed. The new diagnostic
directory and JSON reports are retained, checksum-verified and the combined
report is fetched to `temp/executable-mount-coverage-<id>.json`. No Slurm job,
Apptainer workload, service restart or production sensor configuration change is
performed. See [scope and interpretation](33_controller_capture.md#finite-executable-mount-coverage-diagnostic-implemented-execution-pending--2026-11-13).


## Scoped fixed scenario campaign

Stage F uses the [transitive admission design](../../review/isc27_v4/stage_f/admission_design.md). The qualification playbook consumes the pinned Stage F runtime bundle and checks the outside-session control and the three-job chain. The unchanged login escape probe is collected against the same runtime. The Stage F runner checks both qualification records and their candidate digest before launching any remaining slot. Each cluster action uses the White Lion wrapper with the explicit host limits.

The preparation script at [prepare_isc_transitive_scope.py](../../scripts/prepare_isc_transitive_scope.py) repacks the pinned scoped runtime and exports the candidate receipt. Its scenario preparation entry point checks the original fixed inputs and records the relocated copy's digests. The runner [isc_scope_stage_f.py](../../src/ambit/isc_scope_stage_f.py) records each attempt in separate custody. An existing attempt log prevents submission of that attempt again. Replay and check a previously launched attempt before resuming the campaign.
