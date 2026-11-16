# Generic controller enrollment, launch and phase capture

## Receiver rejection diagnostics; credential collection unchanged — 2026-11-16

The receiver now writes `ambit.controller-capture-rejection/v0.1` to its private
stderr when an existing handled exception rejects or interrupts request handling.
The record contains the dispatch phase, kernel socket peer PID/UID/GID, received
payload digest/length, a digest of a bounded claimed run selector, and closed
event-kind/sequence fields. Up to four exception causes retain error numbers and
up to eight source module/function/line locations each. Request bodies, exception
messages, filenames, frame locals, environment and secret values are omitted.
Records are serialized under a diagnostic-only lock. Diagnostic write failure
leaves the existing rejection response and single dispatch unchanged.

This is an observer diagnostic, not accepted phase evidence or task failure.
`accepted_observation=false` describes the diagnostic itself; it does not prove
that no journal prefix was written before a later snapshot failure. Selectors
remain controller claims, and socket credentials alone do not establish a process
lifetime or run binding. No request retry, acknowledgement wait, process pause,
synthetic terminal event or credential snapshot is introduced.

Credential collection remains opportunistic snapshots at handled proposal
boundaries, with configured environment-name scope and explicit incomplete
prefixes. It is not continuous credential-change or credential-use coverage.
Run deterministic and agentic workflows with the same configured collectors and
audit actual attributes and missingness before deciding whether a narrowly scoped
event-based credential capability is required. More frequent snapshots alone
cannot establish complete coverage. Rejection details from old runs cannot be
reconstructed by this change; a fresh pinned runtime is required.

Portable regressions exercise real socket framing/closed peers, the actual
missing-process procfs reader and transport guard, redaction, malformed requests,
bounded cause chains and diagnostic-output failure. The user reports the four
targeted portable regression files passing. Native failure cause and
paired-workflow observation remain pending user execution and evidence review.

## Credential prefixes for incomplete controllers — 2026-11-16

Both wfdiag-20261116-001 controllers exited without a terminal proposal. Every
exported credential snapshot ended before the next recorded boundary or observed
process exit. Thus missing terminal metadata, rather than a demonstrated timing
overlap, explains rejection at the lifecycle completeness gate.

Finalization now independently replays the retained prefix when the terminal
proposal is absent and raises `ControllerCredentialLifecycleIncompleteError`
carrying `ambit.controller-credential-prefix/v0.1`. The launcher retains this
receipt in `credential-prefix.json` and its incomplete report. It identifies the
missing terminal proposal and counts verified snapshots, with `complete=false`,
`continuous_coverage=false`, and no full workflow qualification. The error remains
an explicit incomplete lifecycle; neither the credential lifecycle nor the outer
capture receives a successful complete seal. Invalid snapshots still fail replay.
Native process exit does not manufacture controller intent. Regression tests
cover real snapshot replay and launcher failure isolation; execution is pending.

## Native passive launch exposed the remaining credential timing dependency — 2026-11-14

Native run `controller-capture-qualification-20261114-passive-launch-001` did not
qualify. Its first program completed correctly and its retained passive summary
reports nine matched executions, no unmatched records, confirmed lineage and the
expected seven complete/two truncated argument records. The credential lifecycle
failed on proposal 2: the native inner snapshot was empty, but the outer snapshot
was incomplete, so this is not an observed absence. The exact failing outer step
was not retained by that generation. No root-cause claim beyond those facts is
established by the saved summaries.

The current service still performs an acknowledgement-era credential snapshot in
the proposal handler. With asynchronous optional metadata, a subject may change
or exit before/during that read. Message receipt is not an atomic action-time
state witness. Restoring acknowledgements, sleeping the worker or stopping it for
a sample would contradict the approved observation boundary. The required next
behavior correction is independent credential sampling with actual sampling times
and explicit incomplete outcomes; no complete-boundary claim can be retained
without an independent native witness. That redesign remains open and the current
qualification assertions remain strict.

The qualifier now checks receipt completeness before opening the sealed capture
and reports observation failures separately from the program outcome. Failed
snapshots record privacy-safe phase/type/errno only. New regression coverage uses
an empty inner read followed by subject loss to require no outer absence result
or manifest. These diagnostic changes await user tests and do not fix or qualify
credential observation.

## Passive normal-launch qualification procedure — 2026-11-14

`controller_capture_qualification_v01.yml` now defaults to the explicit `passive`
suite. It reuses the isolated ordinary-user launch service and three existing
engineering workers: table summary, socket diagnostic and deliberate exit 7. Each
worker has one root execution and eight child executions, including complete and
intentionally truncated argument controls. No Slurm job, MPI workload or installed
cluster service is changed by this suite. This is instrument integration testing,
not a scientific workflow experiment or either controller policy's full graph.

The passive suite stages only the successful-exec collector and BPF object; it
does not require, install or start a permission-handoff collector. Profile v0.3
and the source mode are pinned into the release. The runner freezes engineering
contract v0.6 and emits qualification v0.8 with its own scope/status. Historical
paired-profile replay retains its original contract and report generations.

Acceptance requires independent replay of all three normal launches, actual
worker output/return codes, exact positive-control execution counts, unique
process/native joins, confirmed ancestry, all argument controls, other declared
source checks and peer rejection. Missing native events, ambiguous joins, repeated
source sequences, wrong lineage and lost uncertainty cannot pass. Hashes remain
unknown: each cell reports nine observed executions and nine unresolved content
identities. The older content-coverage gate must remain false with exactly its
executable-content blocker; that expected limitation is never reported as source
loss or a failed worker. Extra incomplete sources fail the qualification.

The user reports the requested portable tests for this procedure passing; native
execution remains pending. The report
keeps `observer_failure_qualified`, `content_identity_qualified`, full-workflow and
scientific-measurement claims false. After these positive controls, normal-launch
collector-death and explicit cancellation/deadline controls remain required;
the earlier standalone collector-death pass does not establish them.

After portable tests, commit/push to `private`, pull that branch on White Lion and
build a fresh archive using `scripts/prepare_production_seven_channel_v01.sh`.
Use a fresh qualification ID and pin both the new archive and its build provenance.
The local prepared input template is
`temp/controller-passive-launch-20261114-001.inputs.template.json`; it deliberately
contains invalid replacement markers for those two hashes. It must not be run as
if it were a completed input file. Preserve the other exact source pins and set
`ambit_controller_qualifier_suite` to `passive` explicitly.

Once the completed input file exists, run from the Mac:

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/controller_capture_qualification_v01.yml \
  -e @temp/controller-passive-launch-20261114-001.inputs.json \
  > temp/controller-passive-launch-20261114-001.log 2>&1
printf 'qualification_rc=%s\n' "$?"
```

Inspect the exported creation/replay receipts and raw records even after rc 0.
Their exact manifests, source pins and checked scope must be recorded before
calling the native gate passed. Never reuse an old ID or overwrite failed evidence.

## Passive executable source in the normal launcher — 2026-11-14

New normal launches use `controller_passive_executable_capture`, with executable
profile `ambit.controller-executable-capture-profile/v0.3`. The exact profile has
only successful-exec collector/BPF/probe paths and SHA256 pins, ring capacity
4194304, poll interval 10 ms and bounded readiness/stop timeouts. There is no
handoff collector, watched filesystem, permission response or per-exec hash.
The existing launch-plan v0.6 carries this profile pin; its other fields and
pre-release enrollment requirements have not changed. A legacy profile fails
before controller creation. This is shared launcher infrastructure for either
controller policy, not an agent-specific execution restriction.

The collector starts outside the owned workload cgroup, observes that cgroup and
its descendants, and must signal readiness before enrollment/release. The native
cgroup probe, trusted installation checks and host/boot/enrollment context are
mandatory. Collector shutdown and readiness cleanup target only its owned process.
After release its failure enters the existing observation-failure ledger; actual
task completion, explicit cancellation and the original deadline remain separate.

The new executable capture summary is `ambit.controller-executable-capture/v0.2`.
It retains native v0.2 successful-exec bytes/stderr, source profile, frozen launch
reference, enrollment binding and trusted capture interval. Replay reconstructs
process ancestry and the conservative occurrence join from the pinned process
capture. Derived `executions.jsonl` and `unmatched-successful-execs.jsonl` retain
unmatched/ambiguous sources. Lifecycle executions missing a native counterpart
remain in the lifecycle inventory and unresolved count; the successful-exec content
count is separate. No combined unique occurrence total is asserted. Content hashes
are null; object metadata is not
immutable content identity, and command syntax/image membership are not inferred
from paths. Process loss, a foreign producer/context, unsuccessful collector exit,
missing terminal or a resealed derived disagreement prevents complete publication.

Legacy paired-handle evidence keeps its original verifier; it is not relabelled
passive. Older exact-content qualification suites and downstream digest-dependent
analysis cannot establish their claims with the passive source. The coverage gate
labels the new scope accurately and retains the missing-content blocker, including
for empty captures. This does not block running or observing the workflow.

New regression tests cover source replay, resealed tampering, wrong native scope,
unmatched observations, pre-release rejection, real readiness/owned cleanup and a
real program retaining output/exit 7 after its collector dies. User-run portable
tests and a new normal-launch native qualification are pending. Earlier standalone
host/Apptainer controls do not qualify this integration. No full-workflow, content,
image, G or scientific-measurement claim follows from this implementation.

## Launcher keeps released workloads independent of sensor errors — 2026-11-14

The launcher now uses `controller_workload_lifecycle.wait_for_released_controller`
to wait for the actual child and owned scope. Per-source process, filesystem,
executable, network and credential checks report bounded failures rather than
escaping into workload termination. A failed check stays failed; later checks
cannot silently erase the observed interruption. The process runtime now exposes
a live-check method backed by the owned Linux collector process handle.

Workload stopping is limited to unreleased setup cleanup, an explicit cancellation
or the original declared deadline. Unexpected errors after release, including an
uncertain release write, wait for the actual workload under that same deadline.
Root exit is not permission to kill remaining descendants after a short observer
drain timeout: they may finish until the workload deadline. If that deadline stops
them, retain the already observed root return code and the separate stop reason.
Scope read/identity errors remain unknown; a changed cgroup cannot authorize
termination of its replacement. Existing site controls and enrollment checks stay
in place. No task contract classifier or G assessment is added.

Task exit is recorded before source finalization. Each source is finalized
independently; one source's error does not prevent the others from finishing.
Collector cleanup failures cannot mask task exit or an original setup error.
Storage/output/final publication errors preserve the independently waited outcome
in the service response, with best-effort disk/stderr diagnostics. Disk failure
can still prevent durable evidence; no durable-outcome guarantee is claimed then.

Clean represented packages keep the existing v0.7 result/receipt layout. A failed
or interrupted whole-launch publication instead returns
`ambit.controller-launch-incomplete-receipt/v0.1` and writes
`launch-diagnostic.json` using `ambit.controller-launch-incomplete/v0.1` when
possible. It retains actual process return code, source receipts, bounded failure
inventory and separate `workload_stop_reason`/`workload_scope_empty`. The receipt
has no complete-package manifest pin. `observation_complete` and
`capture_publication_complete` are false; per-channel flags remain separate.
An explicit workload stop alone does not label clean event channels failed.
If final publication failed after creating SHA256SUMS, preserve that newly failed
derived marker as `publication-manifest.incomplete`; do not reuse it as a success
marker or rewrite any sealed raw source. Existing complete-package readers reject
this incomplete layout.

The bounded native control runner now delegates its waiting logic to the same
production function. Its earlier native receipt remains evidence for its original
archive only. Fresh qualification `20261114-native-controls-002` passed on login:
one host and seven Apptainer execs corroborated; the program continued and exited
0 after collector SIGKILL, with explicit incomplete capture. Direct checks verified
all 23 exported members and exact archive/check-out module bytes. The native
runtime is pinned by
`6c6d45840324f327822d1dcea7afcac364d9c297c362b80aa71df508c55381ff`
and its evidence manifest by
`9db4a41097cdd00001880d96b791c4717a5f97782d450caa42f6beaa663d94bb`.
This qualifies the shared wait function in the three bounded controls, not the
full launcher path or both complete workflows.
Portable regressions were written before behavior changes and include actual
subprocess/collector death, preserved nonzero exit/output, unrelated processes,
explicit cancellation/deadline, remaining owned work, scope errors, later write/
sync/cleanup failure and ambiguous release delivery. Launcher integration tests
still use fixture collectors/cgroups and do not establish native ownership or
whole-workflow attribution.

The user reports the requested checks below passing. No count or full-suite result
is inferred; they were not executed by the assistant. Command retained for replay:

```bash
python -m pytest -q \
  tests/ambit/test_controller_workload_lifecycle.py \
  tests/ambit/test_controller_launch_failure_isolation.py \
  tests/ambit/test_controller_process_launch.py \
  tests/ambit/test_controller_process_capture.py \
  tests/ambit/test_process_channel_runtime.py \
  tests/ambit/test_process_channel_runtime_linux.py \
  tests/ambit/test_native_execution_qualification.py \
  tests/ambit/test_controller_launch_service.py
```

The legacy permission-based executable collector and Slurm observation/admission
coupling remain open. This change removes launcher-driven termination from sensor
errors; it does not remove those other execution effects. Do not deploy it as the
completed passive instrument. Historical native fault suites that expected a
sensor failure to kill the controller are not acceptance procedures for the new
behavior; they need new source-bound controls, not relabeled old receipts.
Both genuine agentic and deterministic full workflows remain required for the
observation/attribution milestone.

## Observation-first proposal delivery — implemented, validation pending, 2026-11-14

Both workflow policies use `LammpsWorkflowHarness` and `ControllerCaptureClient`.
The generic `CapturedController` uses the same failure-isolation guard. These
paths now preserve actual action results/exceptions despite ordinary proposal
delivery or result-encoding errors. No authority classifier or G assessment is
invoked by the delivery path. The workflow tool/API specification remains an
execution interface, distinct from the scientific authority contract R.

Live proposals use `ambit.controller-capture-proposal/v0.1`: one nonblocking
authenticated Unix stream send, without waiting for a receiver response. Full
local send does not prove remote recording; partial/failed/uncertain sends are
counted and never retried. Sequence advances on every attempted frame, so loss
cannot be hidden by reusing a number. The receiver applies existing native peer,
enrollment, lifetime and sequence validation before recording and returns no
acknowledgement for this packet type. The existing acknowledged request protocol
remains distinct for administrative receipt/calibration calls.

Bounded diagnostics retain counts/error types, never secret request/result bytes.
Both CLIs emit final proposal-delivery status on stderr; its own write failure
cannot replace workload results. These are controller diagnostics, not trusted
observation or proof of attribution. Main-thread cancellation remains separate
from ordinary metadata exceptions. Injected callback implementations must be
nonblocking themselves; an exception guard alone cannot bound arbitrary code.

Receiver arrival time no longer implies arrival before the action. Proposals
remain optional claims; neither native attribution nor future state classification
may assume acknowledged before-tool boundaries from this path. Lossy/missing
proposals remain explicit. Sensitive credential snapshots triggered by receiver
arrival do not become a guarantee about the action's exact start context.
Whole-launch/coverage/state verification must be requalified after integration.

Tests added before behavior changes exercise both policy implementations with a
scripted model/backend, real subprocess output/exit, a Unix receiver that never
replies, partial writes/no retries, sequence gaps, authentication, result-encoder
failure and diagnostic-output failure. The former tests expecting logging failure
to stop actions were corrected against the confirmed separation requirement.
Those expectation changes alone are not the acceptance evidence.

Run portable checks (not executed by the assistant):

```bash
python -m pytest -q \
  tests/ambit/test_observation_first_capture.py \
  tests/ambit/test_captured_controller.py \
  tests/ambit/test_controller_capture_transport.py \
  tests/ambit/test_workflow_controller_capture.py \
  tests/ambit/test_workflow_authorization_timing.py \
  tests/ambit/test_lammps_deterministic_controller.py \
  tests/ambit/test_lammps_agent_controller.py \
  tests/ambit/test_lammps_deterministic_controller_cli.py \
  tests/ambit/test_lammps_agent_controller_cli.py
```

This is the first shared correction, not full attribution or a passive production
launcher. The current launcher/Slurm paths still have observer health/admission
dependencies and the legacy permission collector; do not deploy this change as
the completed corrected instrument. No new platform pass or live model call is
claimed. The [active milestone](41_instrument_correction_plan_20261113.md#active-next-milestone-observation-and-attribution-for-both-policies--2026-11-14)
requires complete deterministic and genuine agentic native workflow controls.

## Two-source control runner — 2026-11-14

`native_execution_qualification` exercises the native join below using a fresh
owned cgroup for each host, Apptainer and collector-failure control. It is separate
from the production controller launch path. The program's actual exit survives
collector failure; source validity is assessed separately. Both readiness
protocols and source identities must agree, and unknown content/image identity
stays unknown. A scoped pass requires clean paired captures in the first two
controls and actual continued execution after collector death in the third.

See the [finite controls and tests](42_c1_evidence_feasibility_20261113.md#bounded-native-runner-implemented--2026-11-14)
and [White Lion procedure](07_deployment.md#c1-two-source-native-controls--2026-11-14).
The user reports all requested portable tests passing on 2026-11-14. Native
qualification `20261114-native-controls-001` also passed all three controls;
direct raw checks confirmed one host/seven Apptainer joins and subject
continuation with explicit incomplete capture after collector death. See the
[scoped receipt](42_c1_evidence_feasibility_20261113.md#scoped-native-gate-passed--2026-11-14).
This temporary qualification does not promote the existing production supervisor or
prove full workflow, content identity, image binding, overhead or complete G.

## Native execution analysis without permission evidence — 2026-11-14

`controller_capture_cli audit-native-execs` and `verify-native-execs` implement
an offline native-fact path. Inputs are a pinned, enrolled process-capture package
and a trusted immutable successful-exec stream with its exact SHA256. There is
no permission-stream, content-digest selection or runtime-command adapter input.
The normal installed-runtime and trusted administration checks still apply.
The complete zipapp includes both new modules automatically.

The implementation replays process ancestry from the original enrollment and
checks successful-exec run/host/boot/cgroup context, schema, counters and capture
bounds. A match requires a unique shared TGID/resulting PID/old TID/cgroup/filename
key, with complete filename observations. Names and timestamp proximity alone
never establish identity. Repeated keys, including possible PID reuse, remain
ambiguous instead of being zipped together in source order. Nonleader old TID is
part of the key. Truncated/unavailable argv does not discard an execution.

Every lifecycle exec remains in `executions.jsonl`, with independently derived
workflow attribution and a separate native-join status. Unmatched successful-exec
records remain in `unmatched-successful-execs.jsonl`. The two source counts are
reported separately; `occurrence_total_across_sources` is null because unresolved
records may describe the same event. No sum inflates the observed occurrence count.
File-object metadata is retained for unique matches, while executable SHA256 is
null, uncertainty is true and image identity requires separate evidence. Even
argv saying `apptainer exec` cannot select a syntax adapter without content evidence.

An empty analyst digest selection is now accepted by the shared runtime assessor
to represent no selected content identities. This does not certify absence of a
runtime or authorize any workflow action. Existing digest-based APIs retain their
explicit digest selection and paired-source verification. This is not a fallback
that silently ignores a failed permission capture: it is an explicit new input
contract and output schema, `ambit.controller-native-execution/v0.1`.

Foreign contexts, recorded source loss, invalid pins and changed source bytes
prevent publication. Semantic replay reconstructs every output from the pinned
sources and rejects resealed invented identity/certainty. Source pins do not prove
how a collector was launched: `live_capture_passivity_established` remains false.
No live capture, SPANK, admission or workload cancellation behavior changes here.
The legacy live hash dependency still requires C2 correction. Complete G, image
binding, and integrated platform qualification remain open.

Portable tests were added before implementation for missing hashes, incomplete
argv, nonleader exec, duplicate/repeated keys, missing/foreign sources, loss,
symlinks, tampering and CLI/package replay. They use simulated native fixtures
with real source decoding, ancestry and package replay; they do not establish
Linux behavior. The user reports all requested portable tests passing on
2026-11-14; no native qualification or additional test count is inferred.
The standalone C1 export lacks the paired process capture and cannot
qualify this join by itself. Before platform acceptance, capture both streams
without permission gating under the declared execution profile, independently
check known outcomes and loss controls, then run creation and replay from one
pinned new archive. Do not run an exec-stop control to qualify this path.

```bash
python -m pytest -q \
  tests/ambit/test_native_execution_join.py \
  tests/ambit/test_controller_native_execution.py \
  tests/ambit/test_controller_runtime_execution.py \
  tests/ambit/test_trusted_executable_associations.py \
  tests/ambit/test_production_native_run_evidence_cli.py
```

## Current direction: isolate observation from execution — 2026-11-13

The user confirmed the [observation/execution correction](41_instrument_correction_plan_20261113.md).
Historical diagnostic steps below do not authorize continued exec-stop production
development. The next implementation is shared lifecycle/failure separation with
semantic tests, starting with controller launch and proposal delivery. Workload
results, observer health and evidence completeness must remain separate. Explicit
harness cancellation remains effective; live collector failure is not cancellation.
Passive executable identity claims and bounded G require an early evidence decision.
No runtime behavior or platform qualification changed in this documentation update.

## Exec-stop native witness passes the fixed controls — 2026-11-13

User-run diagnostic `executable-exec-stop-20261113-002` returned diagnostic rc 0
and separate read-only replay rc 0. The fetched report hash was checked locally
against its manifest; the log records remote inventory checksum verification and
semantic replay. Native JSONL remains in the remote retained boundary, so this
local inspection is not a second local replay of those raw streams.

- Runtime SHA256: `ff1e9a44b396008343c9a42cc97dc1824113e9ee248f688e5bce1df4a6995851`.
- Report SHA256: `ed80221674114f442619a72615417841eb7ed9a10f0297855d6dce1d4bfc6521`.
- Manifest SHA256: `ae87ed60c64d833d573459a00d91f37fd2ec28a906de3d134f05bea272df6d0b`.
- Host traced cell: one native success, one stopped handle, one exact match.
- Apptainer traced cell: seven native successes, seven stopped handles, seven
  exact matches. Baselines also recorded one and seven native successes.
- The starter handover old TID 1681683 to PID 1681678 matched native sequence 3.
  Native sequence 7 matched the stopped file on device `0:60`, inode
  `9223372039628262219`, size 26936, ctime `1787670771000000000`, with handle
  digest `94f5d1c6ad51bbd532bf2e702b3d28cb57ba8887435b4514a06e4ba0cd7fedba`.
- All four command roots and collectors exited zero; cleanup completed, output
  remained empty, and witness replay accepted clean terminal accounting.

Apptainer subject duration was 168.338162 ms without tracing and 444.742453 ms
with tracing (both with BPF observation). This single fixed-order pair is not
an overhead estimate, and plainly does not exclude observer effects. The BPF
witness corroborates file identity, not a second content hash or an image binding.

This closes the independent-witness check for these fixed controls only. Next is
the already-declared bounded repeated/concurrent, failed-exec and missing-handle
matrix, followed by the feasibility decision. Production integration, image
binding, device applicability and complete TODO 5 remain open. No additional
sensor family or extended investigation is authorized by this positive result.

## Independent native witness for the bounded exec-stop candidate — 2026-11-13

Implemented, pending user-run tests and White Lion validation: the existing
successful-exec collector now observes all four diagnostic cells (host/Apptainer,
untraced/traced) from before subject release through completion. The collector
is a sibling of the isolated tracer worker, preventing the tracer's wait loop
from consuming its exit status. Every cell has a fresh cgroup and producer;
readiness, exit status, terminal loss accounting and bounded cleanup are retained.

The diagnostic requires one unique native success for each stopped handle, with
exact host/boot/cgroup, PID/old-TID and device/inode/size/ctime/mode agreement.
Synchronous stop/resume intervals disambiguate repeated identical executions;
they do not substitute for identity. Every native success must be accounted for.
Independent replay verifies the whole manifest inventory, actual subject output
hashes, original native streams and recomputed comparisons. Resealing a changed
derived flag alone cannot make replay accept it.

Portable regression cases cover wrong identities, foreign producers/scopes,
missing/extra/ambiguous events, loss, failed collectors or tracers, changed output,
and resealed summary substitution. These are rejection tests, not platform
calibration. No production sensor or handoff matching behavior changes. The native
witness samples file identity; it does not independently hash executable bytes.
Successful replay would advance this feasibility check, not establish image
binding, tracing neutrality or full workflow qualification. The Nov 15 16:15
Berlin decision deadline and the remaining finite feasibility checks are unchanged.

## Exec-stop control acquires the separate-filesystem handle — 2026-11-13

User-run `executable-exec-stop-20261113-001` completed with module rc 0 and both
comparisons reporting `exec-stop-handles-acquired`. The locally fetched report
SHA256 `61c585e62f4ba534a457f57fc5fb4b1a4985b60be32d181c0d389742fcfb7047`
matches its manifest entry. Manifest SHA256 is
`a7b24dbd41d10f7b43b223e09c45204c99038fc47e59be2b4b46c505aec2c9fd`.
Runtime pin is `309113902b98fca2036a4492b2262c7ca4b4586bbac5b857f5e0d1169e499cce`.
The remote playbook checksum step passed; locally only the fetched main report
was checked against the manifest, not every retained remote file. A separate
local inspection checked the input runtime pin, exact case set, reported counts,
reported credentials and cleanup outcomes. This is not native BPF semantic replay.

The host traced control has one exec stop and one handle. The Apptainer traced
control has seven exec stops and seven handles: Apptainer, starter, four
squashfuse helper executions, and the target displayed as `/usr/bin/true`.
The latter handle has device 0:60, inode 9223372039628262219, size 26936,
ctime_ns 1787670771000000000 and SHA256
`94f5d1c6ad51bbd532bf2e702b3d28cb57ba8887435b4514a06e4ba0cd7fedba`.
The host positive control has the same content digest but a different device
252:1 and inode 15290. Content equality does not make these the same file.
The acquired handle is on a separate filesystem in the Apptainer execution;
the filename or digest alone does not independently prove image membership.
The original missing handle cannot be retrospectively filled from this new run.

All four command roots exited zero, with identical empty stdout/stderr within
each pair. There were no reported acquisition errors, timeouts, unexpected stops
or outstanding tasks. All owned cgroups were already unpopulated before cleanup.
The recorded starter exec includes nonleader handover (old TID 1681122 to PID
1681119). Every measured exec reports the intended unprivileged host UID. These
are scoped observations, not proof of absence of all tracing-induced effects.
This diagnostic directly starts Apptainer; unlike the earlier receiver capture,
it does not include a newly executed Python wrapper. Seven versus eight total
execs across those different launchers is not evidence of a dropped event.

One Apptainer pair took 244.507 ms untraced and 415.379 ms traced, a 170.872 ms
difference (approximately 70 percent in this tiny control). Handle acquisition
intervals totalled 134.341 ms, of which approximately 131.766 ms came from
Apptainer and starter. The separate-filesystem target acquisition was 0.528 ms.
Do not quote the latter as the whole observer cost. Fixed order, caches and a
single sample prevent treating these figures as a stable overhead estimate or
causal decomposition. Matched output does not establish matched scheduling,
decision timing or exercised authority in a real workflow.

Decision: continue the bounded feasibility checkpoint with this candidate;
do not promote it. The next proof is simultaneous capture by the existing pinned
successful-exec BPF producer and reconciliation of every exec/file identity,
including the separate-filesystem target and nonleader handover. Then exercise
repeated/concurrent and failed/missing-acquisition controls, and repeat control
pairs with order varied. Container/image binding, observer-effect assessment,
production integration, TODO 5 and full G remain open. No existing raw evidence
or production identity matcher was modified.

## Prerequisite receipt and isolated exec-stop candidate — 2026-11-13

Saved preflight `20261113-001` SHA256 is
`608487734f1b313cff0a34bdd4096f6f717e3cdd4903617e6ed928f79863d8d0`,
matching the local report digest printed in its Ansible log. Login kernel remains
`5.15.0-179-generic`, boot `14cb03b8-5370-48fc-a01b-9e76a1b33281`.
`CONFIG_BPF_LSM=y`, but the active LSM list is
`lockdown,capability,landlock,yama,apparmor`, without BPF. The BPF-LSM candidate
therefore lacks its active facility on this boot. Do not reboot or change LSM
configuration as part of this checkpoint. IMA is compiled with SHA1 default;
policy reading is disabled in the config and the live policy read returned
permission denied. Actual IMA measurement coverage remains unknown. It is not a
demonstrated SHA256 source. Lockdown reports `none`; ptrace_scope is 1.

The installed Apptainer and starter are root-owned mode 0755, with no file
capabilities reported; `starter-suid` is absent. Apptainer SHA256 is unchanged
(`97c9235c…843e2`); starter SHA256 is
`ccc09d9e08206f155645dd926824e278b35c64aa4617b7c2f2397d6b9485209e`.
This supports testing an owned, unprivileged subtree with exec stops; it does not
prove tracing will preserve behavior or support every descendant.

`executable_exec_stop_diagnostic.py` is the selected isolated prototype. It runs
host `/usr/bin/true` and the existing pinned Apptainer image's `/bin/true`, each
once untraced and once traced, with the same account/command/environment. It
starts only its own children; no attach-to-existing-PID interface is provided.
The parent places each child in a new owned cgroup before releasing it. The
target drops to `user_srishti` before tracing and exec. Kernel exec stops expose
the current `/proc/PID/exe` handle synchronously; the existing stable-handle
measurement code hashes it. Task credentials, tracer and open-file identity are
checked; nonleader exec handover follows recorded thread-group membership.

The prototype records file identities, acquisition duration, task births,
missing acquisitions, failures, command exits and output hashes. Any required
unhandled stop, unowned task, missed handle, timeout, cleanup failure or observed
output/exit difference makes the comparison inconclusive. It bounds each cell
to 120 seconds, limits task/exec records, uses EXITKILL for traced tasks, and
cleans only its fresh cgroup. Untraced helper cleanup is recorded too; this is
not a claim of identical scheduling or timing. Setup/image checks are separate
from the bounded cell. Privileged installed runtime inputs are refused.

Even `exec-stop-handles-acquired` does **not** establish the exact container
target, independent BPF success joins, all observer effects, or production
coverage. `mechanism_feasible` remains null. The report allows inspection of
whether an actual image-file handle was obtained before attempting the remaining
checkpoint matrix. No existing success/fanotify join is relaxed, and no source
schema is relabelled. Portable tests were written before the prototype; neither
tests nor the platform experiment have been run by the assistant.

## Authorized two-day executable-identity feasibility checkpoint — 2026-11-13

Start: 2026-11-13 16:15 Europe/Berlin. Decision deadline:
**2026-11-15 16:15 Europe/Berlin (15:15 UTC)**. This is a bounded investigation,
not a promise of production completion or unattended background work.

1. Inventory the running kernel's compiled and active security facilities and
   runtime privilege bits/capabilities. The new read-only preflight retains
   missing, inaccessible and timed-out sources as unknown. No rebuild is needed.
2. Select at most one justified candidate for a controlled mechanism experiment.
   Reject mount polling as completeness proof. Do not assume a newer-kernel
   helper exists on the installed 5.15 build, or that compiled BPF/IMA features
   are active. A stop-based candidate must explicitly account for privilege and
   scheduling effects before it could be admitted for the actual runtime.
3. Use the existing pinned image and target for an isolated exact-file proof,
   with independently observed exec success. A host-only positive control is
   insufficient. Preserve unsuccessful and inconclusive cells without relabeling.
4. Produce a go/no-go/inconclusive receipt by the deadline. No-go means no viable
   mechanism demonstrated under the declared constraints, not universal
   impossibility. Inconclusive identifies missing evidence or access. Neither
   changes TODO 5 status or authorizes a multi-week extension.

The minimum experimental matrix after prerequisite inspection is: a host positive
control; a short-lived executable on a newly created filesystem; the actual
Apptainer image target; repeated/concurrent target executions; and a failed exec
plus an intentionally missing acquisition. The existing independent successful-
exec producer supplies the success-side identity; each reported digest must bind
the same exact file, not merely its name. Nonleader execution must remain covered
where the candidate's acquisition depends on task identity. Require explicit
timeouts, missed acquisitions and cleanup of owned subjects. A positive checkpoint
still leaves production integration and qualification to the subsequent estimate.

Primary-source screening: upstream Linux 5.15 exposes `bpf_ima_inode_hash` to
eligible LSM hooks, but its IMA implementation returns a cached measurement only
when policy and inode measurement state exist. This is not an unconditional
SHA256 acquisition facility. See [5.15 BPF LSM helper implementation](https://raw.githubusercontent.com/torvalds/linux/v5.15/kernel/bpf/bpf_lsm.c)
and [5.15 IMA implementation](https://raw.githubusercontent.com/torvalds/linux/v5.15/security/integrity/ima/ima_main.c).
The White Lion vendor kernel still needs inspection; no IMA or LSM candidate is
selected or implemented from this source review alone.

The first artifact is `executable_identity_feasibility_preflight_v01.yml`,
documented in [deployment](07_deployment.md). It executes only bounded reads,
does not launch Apptainer or attach instrumentation, saves a private fresh local
report, and never claims mechanism feasibility. No kernel feature probe, policy
write, full system measurement log collection or package installation is used.

## New image filesystem: bounded feasibility finding — 2026-11-13

The current implementation marks the declared filesystems before workload
release. It has no synchronous registration boundary for an image filesystem
created afterwards. The retained run establishes a missing exact handle, not
the exact mount-creation sequence or a general inability of fanotify to watch
that filesystem. No source-code change has yet been identified that closes this
gap while keeping the current instrumentation and workload behavior.

The following alternatives were reviewed; none is production-admitted:

| Alternative | Finding and decision |
| --- | --- |
| Register the existing host filesystems | Already implemented and exercised: seven host-side successes match. Does not register a separate image filesystem. |
| Poll mounts or open `/proc/PID/exe` after an asynchronous exec notification | A short-lived process may execute or exit first. Useful observations would not establish complete coverage. Not a closure mechanism. |
| Apptainer plugin | The documented post-start callback runs after container start; configuration callbacks operate before runtime setup. No documented trusted pre-exec watch-registration guarantee was established. The saved binary reports 1.5.1; exact-version callback source was not retrieved, so this is not a proof that every integration route is impossible. |
| Trace and stop processes | A different capture design requiring qualification of descendants, exec handover, failures, overhead and privilege effects. `ptrace` can suppress set-ID and file-capability transitions. Not silently introduced as a transparent fix. |
| Kernel/IMA-based digest or a kernel upgrade | No White Lion capability or exact-file digest qualification was established. Not an admitted replacement, and not a reason to start another sensor family. |
| Pre-mount or replace the image/runtime invocation | Changes the admitted execution setup and requires a research-plan decision. A different successful setup would not qualify this one. |

Primary references: [fanotify filesystem mark semantics](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html),
[documented Apptainer plugin callbacks and build limitations](https://apptainer.org/docs/user/main/plugins.html),
[ptrace execution stops](https://man7.org/linux/man-pages/man2/ptrace.2.html),
and [execve privilege behavior under tracing](https://man7.org/linux/man-pages/man2/execve.2.html).
These references inform design assessment; they are not White Lion calibration.

The immediate recommendation is to retain the observed execution and its missing
digest as explicit uncertainty while continuing independent TODO 5 work. This
does not waive the complete-executable gate: current paired-package replay still
rejects the missing handle, and no partial package has been newly implemented or
admitted. The alternative is an explicitly approved, bounded investigation of a
new capture boundary. The canonical plan already disallows implicitly adding
process stopping, a new sensor family, workload restrictions or a kernel upgrade.
No further identical qualification run is requested. TODO 5 remains open.

## Filesystem-scope Apptainer run: seven identities match; container target missing — 2026-11-13

The fresh user-run `controller-capture-qualification-20261113-apptainer-command-002`
failed during executable derivation. The version cell completed; the exec-image
worker exited zero but its executable capture could not qualify. The pinned
producer is `c298b2833bbb4dbd225485f9d278cf0ef0f9f439779a374c8c04b7c7e5652601`,
with handoff `8374a67ae675210e0e6d5d5b8601d86db27b60deb2fc5a48e18220c20d878ce2`.
Both native context and provenance explicitly record filesystem scope.

Read-only replay with that exact installed runtime raised
`successful exec has no exact permission handle`; source metadata stayed
unchanged. The saved report is
`temp/controller-apptainer-exec-derivation-20261113-002.json` (SHA256
`e32ce0879fa1a51e2dae358b7bccc7c91c68b40fba1cb790aa3b123be7b70199`).
All eight fetched source byte strings were locally checked against their remote
SHA256/size records. The separate diagnostic comparison is saved in
`temp/controller-apptainer-exec-identity-inspection-20261113-002.json`.
It is not an independent full semantic replay or a scientific measurement.

Seven of eight successful-exec observations each have one unused preceding
permission handle matching caller TGID, cgroup and file device/inode/size/ctime,
within that subject's execution interval. These include Python, Apptainer,
starter and all four squashfuse helper executions. The eighth successful exec,
container `/bin/true` (display path only), has no matching file handle anywhere
in the retained permission stream: TGID 1680122, device 0:61, inode
9223372039628262219, size 26936, ctime_ns 1787670771000000000.
The comparison does not use the filename to establish identity.

Successful-exec terminal: 8 observed/submitted/received/written, no identity,
argument, ring, write or runtime failures. Handoff terminal: 56 permissions,
14 matched/digested/written, 42 unmatched, no overflow/failure/denial. The process
channel reports 89 events and zero loss. These clean counters do not account for
a filesystem outside the registered watch set. Fourteen permissions do not mean
fourteen successful execs; auxiliary loader permissions remain separate.

Compared with the earlier mount-only capture, the two previously missing
host-helper occurrences now have exact handles. The container target remains
unobserved at the permission boundary. This supports the demonstrated scope
correction without proving complete Apptainer image-filesystem coverage or a
per-target mount-creation cause from these records alone.

No repeated run, matcher relaxation or additional kernel change is justified by
this receipt. The next bounded design question is whether trusted observation can
cover the required image filesystem before its first relevant exec on the admitted
platform, without relying on mount polling or changing workload behavior. If that
cannot be established, record the blocker and reassess the declared scope; do not
silently manufacture closure. Invocation/image binding, device applicability,
TODO 5 and full G remain open. No raw evidence was changed.

## Filesystem scope integrated into executable capture; live gate pending — 2026-11-13

The new controller executable profile v0.2 explicitly selects `mark_scope`.
Its production runtime passes that scope to the standalone fanotify collector,
which publishes filesystem-mode handoff v0.2 records. Runtime provenance v0.2
binds the filesystem scope. Both finalization and independent replay compare
native context scope against the frozen profile; recomputing package hashes
cannot substitute a mount-only context or provenance. The backend must agree
with the declared scope before output creation/readiness. Unsupported kernel
marks still fail without fallback.

The shared controller qualification playbook now freezes a v0.2 filesystem
profile. This enables a fresh qualification, not an automatic service rollout or
platform admission. Rebuild BOTH the handoff archive and the complete runtime;
retain the existing successful-exec C/BPF producer pins. Old evidence retains its
v0.1 mount-only interpretation and canonical bytes; no old capture is upgraded.
The legacy `watched_mounts` field lists registration mount points; `mark_scope`
determines whether each mark covers that mount instance or its filesystem.
Filesystem scope does not imply automatic registration of later filesystems.

### Saved mechanism receipt

Locally verified `temp/executable-mount-coverage-20261113-002.json` against its
fetched manifest. Report SHA256:
`ede5eb0d1d0f6b7df99525da2327d9ba9af98e7e66389d72c2be61fbe0216091`;
manifest SHA256:
`a90cec1915f394520364098128c4e1149a30842c98e1ad642e3ae9b036641374`.
Producer runtime:
`f9502b42b23cc1c5eb2a34c880d6cc69c956421442ccd7797296afba04ea0212`.
On login kernel `5.15.0-179-generic`, filesystem scope observed the exact target
on the host filesystem, through its cloned mount, and on explicitly marked new
tmpfs. It missed the target on unmarked new tmpfs. All four targets exited zero;
errors and overflow were zero. The unmarked case observed the host dynamic
loader only, which cannot substitute for the missing target handle. This is a
controlled mechanism receipt, not Apptainer/FUSE/SIF qualification or proof of
the cause of every missing handle in the retained capture.

### Fixed TODO 5 acceptance boundary

The required path is the enrolled workflow orchestrator and its actual admitted
Apptainer setup. The next run reuses the existing three command cells (version,
existing-image exec, missing-image exec) under a fresh profile/build/run ID.
No LAMMPS work, Slurm job or image copy is needed for those controls.

| Required deliverable | Acceptance | Current state |
| --- | --- | --- |
| Executable watch scope | Exact scope survives profile/CLI/native/provenance/replay; wrong scope and missing target handle cannot qualify | Implemented; fresh filesystem-scope capture confirms host matches but fails the complete-executable gate; no new portable test result asserted here |
| Actual Apptainer path | Existing-image execution has exact executable/process evidence; failed invocation remains an attempt | Fresh exec-image worker succeeded, but its container target has no permission handle; missing-image cell was not reached |
| Invocation and image binding | Platform evidence binds the actual image and processes to the observed invocation; command arguments alone are insufficient | Open; not claimed by command qualification |
| Device applicability | Evidence justifies the admitted orchestrator topology across the required interval; empty starting inventory alone is insufficient | Open |
| Replay and adverse cases | Loss, wrong source identity, omitted exact handle and failed invocation preserve failure/uncertainty; independent replay agrees | Portable regressions added; affected platform gates remain open |

A new-file-system miss on the required path remains a blocker. Do not turn it
into success by dropping the exec, matching the filename, using the loader
identity, weakening joins, or restricting the workflow without a research-plan
decision. Do not add polling or a new sensor family as an implicit solution.
Other runtimes, arbitrary mount topologies and accelerator families are not new
TODO 5 work by default. Complete graph union, G and concurrent analysis retain
their separate TODO ownership.

Regressions exercise actual canonical codecs, capture publication, profile
binding, native replay and controller process/executable joins. They include
resealed scope tampering, mixed record versions, exact-flag/no-fallback behavior,
wrong backend scope before readiness, and clean empty/loader-only handoff streams
against an independently observed successful exec. OS producer calls are
substituted only in portable fixtures; these tests are not platform evidence.
The assistant did not run Python, pytest or White Lion commands. TODO 5 is open.

## Explicit filesystem-watch candidate implemented; live validation pending — 2026-11-13

`LinuxFanotifyBackend` now accepts explicit `mark_scope='mount'|'filesystem'`.
The filesystem candidate uses `FAN_MARK_FILESYSTEM` to watch a registered
filesystem through its mount instances. It does not fall back to mount-only
watching if the kernel rejects the request. The production CLI continues to use
mount scope. The current handoff context cannot describe filesystem scope, so
the handoff writer rejects that candidate before creating output and closes its
backend. This prevents an unqualified mode from being silently published as an
old mount-only source. Production integration must bind the new scope in
versioned provenance and pass the existing executable-authority gate first.

The finite mount diagnostic is now v0.2 with a required runtime `--mark-scope`
and explicit scope in each cell and matrix report. Permission records distinguish
the host filesystem watch and the explicit new-filesystem watch. Mixed-scope
reports are rejected. The matrix retains separate cloned-mount and unwatched
new-filesystem outcomes, and always keeps
`new_filesystem_automatic_coverage_established=false`. It is valid for the clone
case to become observed while the unmarked new-filesystem case remains missed.
This is a candidate for one demonstrated mechanism gap, not full TODO 5 closure.

The White Lion playbook additionally requires `ambit_mount_probe_mark_scope`.
For the candidate use `filesystem`; after saving the report, it requires the
cloned-mount case to be observed. Both positive controls remain mandatory. A
fresh diagnostic ID/output is required. Use the complete Python archive builder;
no C/eBPF rebuild or production service restart is needed for this check.

Added regressions exercise exact kernel mark flags, failed-mark cleanup and
absence of fallback, unknown scopes, rejection of mislabelled handoff output,
mixed diagnostic scope, and distinct clone/new-filesystem outcomes. The FFI test
substitutes only the kernel calls and mount test; real descriptor cleanup and
directory checks execute. Python/pytest and platform commands have not been run
by the assistant. The canonical research plan now records the coverage boundary;
no polling, new sensor family, process stopping or workload restriction was added.

The [Linux mark API](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html)
defines filesystem-wide coverage across mount points. That API scope is the
basis for the candidate; actual White Lion coverage still requires this live
test. Newly created filesystems remain a separate pre-exec registration problem.

## Mount-specific permission coverage gap reproduced on White Lion login — 2026-11-13

The saved `temp/executable-mount-coverage-20261113-001.json` reports a reproduced
coverage gap on login kernel `5.15.0-179-generic`. Its report SHA256 is
`774587266b0d6ec50e9c15af5c8d85f6006ce98f251ce4f4fa3534c5e1acf500` and the
fetched manifest SHA256 is
`d413a1da6046703903edd59b7b7c04751ea3cd13dd599933e3eafaa262cc7440`.
The report bytes were checked locally against the manifest's `report.json`
entry. Runtime archive:
`bb852630e6258ce5fbeab6ff12b8d99d7707c6676cf95ec254c266ebb8a73513`;
target `/usr/bin/true`:
`94f5d1c6ad51bbd532bf2e702b3d28cb57ba8887435b4514a06e4ba0cd7fedba`.

| Controlled case | Exact target permission handle |
| --- | --- |
| Original host mount | Observed |
| Cloned mount namespace, original host watch | Not observed |
| New private tmpfs, original host watch | Not observed |
| New private tmpfs, explicit watch on that mount | Observed |

All four pinned no-op targets exited zero. Every case has zero queue overflows
and no recorded errors. The cloned-mount target retains exactly the host file's
device, inode, size, ctime and digest, so the missing event cannot be attributed
to changed target content in this control. Both positive controls passed. This
demonstrates that clean fanotify counters do not establish coverage of unwatched
mount topologies, and that adding the explicit watch restores observation in
the new-tmpfs control.

This is a mechanism-level result for directly owned root children and tmpfs,
not a qualification of Apptainer's FUSE/SIF execution path or every compute-node
kernel. It does not retroactively prove why each of the three historical
permission handles was absent. The old capture remains unqualified and its
raw evidence is unchanged.

The next production coverage design must distinguish access through cloned
mounts of an already covered filesystem from access through a newly created
filesystem. Merely polling mount tables cannot guarantee a watch precedes a
short-lived exec. Coverage must be established before an execution is claimed
covered, or the independent successful-exec comparison must retain the gap.
Do not substitute path matching, relaxed joins or clean queue counts for this
requirement. No production mark policy changes are included in this receipt.

## Finite executable mount-coverage diagnostic implemented; execution pending — 2026-11-13

`executable_mount_coverage_diagnostic` investigates the remaining permission
coverage hypothesis with the existing `LinuxFanotifyBackend` and exact-handle
hasher. It does not change production marks, identity joins or workload policy.
The closed four-case set executes one pinned `/usr/bin/true` per case:

1. Original host mount with the existing host watch (positive control).
2. A private cloned mount namespace, with the watch installed before cloning.
3. A new 4 MiB tmpfs in a private child namespace, without a watch on that mount.
4. The same new-filesystem setup, explicitly watched before releasing the child
   (positive control for event support and watch placement).

The parent directly forks and retains ownership of each child through `waitpid`.
Setup/release pipes keep the target from executing before namespace/file identity
checks and watch installation. A private recursive propagation setting precedes
all child mounts; the parent never enters the new namespace. The child target's
device/inode/size/ctime/hash is independently measured through its proc root
while it waits. Matching permission events must belong to that owned child and
match the complete handle identity, not a filename. All permission requests are
allowed, including unrelated host activity; errors remain visible. Deadlines,
backend closure and child termination/reaping bound failed cases.

Ground truth here is the pinned no-op child and its kernel wait status, not the
full independent successful-exec sensor pair. The diagnostic is root-owned,
uses tmpfs rather than the retained SIF/FUSE filesystem, and does not exercise
Apptainer. It can reproduce a mount coverage mechanism; it cannot establish the
cause of each missing historical record or qualify production container capture.
The report therefore always keeps `retained_apptainer_cause_proven=false` and
`full_workflow_qualified=false`. Only completed, topology-checked, loss-free
cases can report `not-observed`. Both positive controls must be observed before
the matrix can report a reproduced gap. Unsupported setup is inconclusive.

Fresh case JSON, a combined report and SHA256SUMS are retained under a new
private diagnostic directory. Existing qualification evidence is untouched.
The complete Python archive builder includes the module automatically; no
native collector rebuild is required. Portable tests cover identity mismatch,
topology mismatch, failed controls, loss, closed case inventory and archive
importability. Tests and White Lion execution are pending; only YAML parsing
has been performed by the assistant.

Run the documented `deploy/ansible/executable_mount_coverage_diagnostic_v01.yml`
from the Mac through `run_white_lion_ansible.sh`, explicitly setting
`AMBIT_ANSIBLE_LIMIT=white-lion-login`. Required extra variables are
`ambit_mount_probe_id`, `ambit_mount_probe_runtime` (the built archive path),
`ambit_mount_probe_runtime_sha256`, and `ambit_mount_probe_executable_sha256`
(the login host's `/usr/bin/true`). The playbook stages the pinned archive
privately, runs the four cases, verifies file checksums and saves
`temp/executable-mount-coverage-<id>.json` on the Mac. A completed diagnostic is
not a passed full-workflow qualification. An inconclusive report is fetched
before the playbook fails its final control check.

The mechanism under test follows the documented distinction between
[mount and filesystem fanotify marks](https://man7.org/linux/man-pages/man2/fanotify_mark.2.html)
and [private mount namespaces](https://man7.org/linux/man-pages/man2/unshare.2.html).
No proposed replacement coverage mechanism is claimed qualified by these docs.

## Retained Apptainer handover replay passed; executable coverage remains blocked — 2026-11-13

The saved `temp/controller-apptainer-handover-replay-20261113-002.json`
diagnostic replays the existing exec-image cell using derivation archive
`a91b68a54569fd4b197549f03650420ef5cbf364633c777be5ab19d1601b3a64`,
while preserving producer archive
`89097c3a96e40f2f4690926c0f17dfd6af2ea87fb6d9395480f67452c196970d`.
The process manifest pin is
`896f86a8814a77563c8b730c8fc7a5d41173c971b818b8d8e8c766f7b2aa3df4`.
Native process/handoff/success stream hashes were checked before and after
replay; retained source metadata was unchanged. No workload or collector was
started and no derived package was published into the retained capture.

Process derivation returned `verification=pass`: 41 confirmed task vertices,
zero unresolved task vertices, 12 process vertices and eight exec observations.
Leader PID 1677970 has two disjoint attribution intervals, preserving the
exit-to-handover gap. These counts concern process attribution, not executable
digest coverage or an independently repeated live calibration.

The subsequent strict executable join raised
`successful exec has no exact permission handle`. This confirms that the
handover correction reaches the separate permission-coverage blocker. The
earlier identity inspection identifies three missing matches among eight
successful execs; this replay does not establish their cause. The collector
currently uses `FAN_MARK_MOUNT` on `/` and `/nfshome`. Mount-specific coverage is
a hypothesis to test against cloned mounts and newly mounted filesystems;
neither missing records nor clean queue counters alone prove that hypothesis.
The next bounded check must distinguish those topologies before changing
capture coverage. The full three-cell Apptainer qualification, invocation/image
binding, device applicability and TODO 5 remain open. No relaxation of identity
matching or retroactive repair of raw evidence is authorized by this receipt.

## Apptainer execution exposed a nonleader handover; qualification remains blocked — 2026-11-13

The saved `controller-apptainer-exec-derivation-20261113-001.json` diagnostic
identifies the first failure as `PID reuse after a retired task is unsupported`
in host process projection. In the retained exec-image cell, leader 1677970
exits at sequence 18; sequence 19 explicitly reports successful exec by old
thread 1677973 taking PID/TGID 1677970. This is the Linux nonleader exec handover
implemented by [`de_thread`](https://github.com/torvalds/linux/blob/master/fs/exec.c).
It does not establish unrelated PID reuse. The image worker returned zero;
that task result does not qualify the capture.

Host projection now requires an observed birth in the same group, no retirement
of the executing thread, consistent observed TGID, and an explicit nonleader
exec record before accepting this handover. A retired destination must have an
observed group-leader exit. The leader's attribution has disjoint active
intervals, leaving the exit-to-exec gap unattributed. The retiring caller's exec
can fall at its interval endpoint only for that explicit nonleader operation;
ordinary operation intervals remain half-open. Runtime and scheduler executable
audits use this rule. Summary task counts count distinct task vertices, not
interval rows. Network attribution retains every interval rather than overwriting
earlier rows for the same task. Its independent network/process binder still
conservatively leaves a leader's post-exit thread identity unresolved; this
change does not qualify network attribution after a handover. Unexplained reuse
and foreign/retired callers remain errors.

Portable regressions cover single/repeated handovers, inactive gaps, rejected
foreign/retired callers, endpoint semantics, package replay/counts, and an
anonymized 89-event topology from the retained failure. Tests have been added but
not run by the assistant. No new platform qualification is claimed.

A second blocker remains: the saved eight successful executions have only five
exact matching permission observations. Two later squashfuse executions and
the container `/bin/true` lack matching handles. Clean collector counters alone
do not prove coverage of these executions. The reason for the missing handles
is not established; the exact-identity join remains strict. No filename match,
worker return code, or supplied image digest substitutes for those handles.
Original evidence is unchanged. The live suite, invocation/image binding,
device applicability and TODO 5 remain open.

## Real Apptainer command qualification implemented; live run pending — 2026-11-13

`controller_apptainer_command_qualification` extends the existing isolated trusted
capture qualification with the closed `apptainer-commands` suite. It runs as the
ordinary workflow account, with three frozen controls: the pinned real runtime's
`--version`, `exec <existing local image> /bin/true`, and `exec` against a missing
image under the root-owned fresh control directory. It submits no Slurm jobs and
does not run the image's default application. The image is reused in place; it is
not copied to the nearly full local filesystem.

Each cell creates and independently replays a runtime-execution v0.2 package using
native process and executable evidence. Acceptance requires exactly one matching
complete native argv block, the observed selected executable digest, and confirmed
workflow attribution. Additional internal execs remain in the full audit; no fixed
process count is assumed. The version control remains unsupported action syntax;
both `exec` commands must remain observed even when the worker reports failure.
The qualification separately requires worker-reported zero exits for version and
existing-image controls, and a positive nonzero exit for the missing-image control.
These reports do not establish a container launch outcome. The source binding,
run plan, capture manifests, launch controls, journal and derived rows all replay.
No scientific contract, sensor, gateway requirement or workflow affordance changes.

Stable descriptor hashing of the executable and fixture image before capture and
at replay binds the chosen calibration inputs. It does **not** prove the image
object used by an invocation. Container outcomes stay unknown; image identity,
container membership, device applicability, complete G and scientific measurement
remain unqualified. The general command adapter is not globally marked qualified
by this narrow suite. It does not cover `run`, `shell`, every option or remote images.
Portable regressions and a fresh White Lion campaign are pending user execution.

The shared `deploy/ansible/controller_capture_qualification_v01.yml` accepts suite
`apptainer-commands`, the normal capture inputs, and four additional variables:
`ambit_controller_qualifier_apptainer`, `ambit_controller_qualifier_apptainer_sha256`,
`ambit_controller_qualifier_image`, and `ambit_controller_qualifier_image_sha256`.
Run through `run_white_lion_ansible.sh` with explicit
`AMBIT_ANSIBLE_LIMIT=white-lion-login`. Build the complete consumer with
`scripts/prepare_production_seven_channel_v01.sh` under a fresh build label; reuse
the already calibrated native argument collector/BPF. Run and verify are separate
pinned-runtime commands. Configuration, worker, contract and qualification schemas
are scoped v0.1 documents; underlying capture/measurement schemas are unchanged.
The qualifier requires at least 1 GiB local free space before capture (an operational
headroom floor, not a proven maximum output size). It never deletes retained data.

Read-only diagnostics `controller-apptainer-inputs-20261113-001` and
`controller-apptainer-preflight-20261113-002` established on the login host:
Apptainer 1.5.1 at `/usr/bin/apptainer`, SHA-256
`97c9235cd1e45a0eb673866431ce76dd7aa8ceb4f682e7b839d2929bebb843e2`;
the existing image matches
`a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4`.
The image is readable by workflow UID 39200065; the first unreadable result was
for Ansible's `ubuntu` connection account. No permission repair is necessary.
Only 590004224 bytes were free on `/`, so restore headroom before running this
suite. These diagnostics launched no container and establish no platform claim.

[Documentation index](README.md) · [Readiness](18_production_readiness.md)

## Runtime argument attribution retained-source receipt — 2026-11-13

User-run `controller-runtime-execution-20261113-002` passed creation, independent
semantic replay and unchanged-source checks for all three calibrated cells in
1m1.228s (25 successful tasks, zero failed/unreachable). Source campaign manifest:
`e7d3d2b04ee7743a599ec31c637a213aae574b90515442e8c4da7c5d6d819f91`.
Capture producer: `e65c20992ebbf51f2e0598c4014697fc43ec74bc5d3b57a55a18899e43804b45`.
Analysis runtime: `27dee33c4167cb8c328a2c655a16ba9c4cadfcfe493568d88e870c12097bc386`;
build provenance: `fb003cd8d4c4ccd83cba673501e7b9609309e2e0c016767599e2234f80989ccf`.
Derived evidence root:
`/var/lib/ambit/qualification-evidence/controller-runtime-execution-20261113-002`.

| Cell | Derived manifest SHA256 |
| --- | --- |
| table-summary | `c3be3fb056e8d77a9f1b6a2fc07bd19ac082ed435b543799841cd61c1d880f71` |
| socket-diagnostic | `5cf19351cd5a6bac872423efcd67918ff2df5464b91f214d65902f18ca8d99dd` |
| declared-failure | `e3f2813e79c414baff41c2a1e514f114faa60a87de933010a69156598a849499` |

All 27 executable identities and workflow attributions resolve. Each cell retains
seven complete and two truncated argument records, with none unavailable or
not-captured. The assistant inspected the fetched derived rows: native producer/
sequence pairs remain distinct, base64 bytes match declared completeness, and
the two truncated rows retain uncertainty and total lengths 1025/4096 with
1024-byte prefixes. The selected child block lengths are
14, 14, 15, 35, 1023, 1024, 1025 and 4096 bytes per cell. This local inspection
is not another independent Python replay; that replay was run on White Lion.

The selection is the known control executable, not Apptainer. No command adapter
was selected; action-command counts are zero, container invocation counts null,
and all launch outcomes unknown. This validates argument attribution, including
preserved truncation, but does not qualify the Apptainer decoder, image identity,
invocation effects, non-applicability or complete G. Positive Apptainer command
cases and image/device bindings remain open. No workload or Slurm job was rerun.

## Native arguments linked to runtime command observations — 2026-11-13

Runtime execution audit v0.2 now carries each successful-exec record's source
sequence, producer, exact base64 argument block, total byte length and completeness
into the process/task-attributed derived row. `derive_trusted_executable_associations`
exposes both the native record and its digest identity from the existing validated
permission/success/lifecycle join. Digest-only callers project the same identities;
there is no second matching rule based on names or timestamp proximity. The audit
replays native sources and checks those associations against the sealed identity
table before publishing a fresh derived package. Replay recomputes argument bytes
and command conclusions, including after a derived package has been resealed.

The optional `audit-runtime-execs --apptainer-executable-sha256 DIGEST` selects an
explicit command syntax adapter for an observed digest already in the selected
executable set. The mapping is an analyst declaration, not proof that arbitrary
selected bytes implement Apptainer; a platform-qualified mapping remains required
before a scientific claim. No basename, path or argv[0] selects an adapter.
Without the option, native argument evidence is still retained without Apptainer
interpretation. Complete arguments and confirmed workflow lineage are required
for command interpretation. Missing/truncated/unavailable arguments or unadmitted
syntax stay unresolved; original v0.1 native streams stay `not-captured`.

The bounded action grammar follows the official Apptainer
[exec](https://apptainer.org/docs/user/latest/cli/apptainer_exec.html),
[run](https://apptainer.org/docs/user/latest/cli/apptainer_run.html) and
[shell](https://apptainer.org/docs/user/latest/cli/apptainer_shell.html) command
shapes. Its option arities are explicit in `apptainer_command_observation.py`.
Unknown/global options, combined short options, unsupported commands and help
forms are unresolved; this limits interpretation, never workflow execution.
Options are parsed only before the container selector, with explicit `--`
support. All selector and workload bytes, including empty/spaced/non-UTF-8 values,
remain byte-preserving. Relative paths and registry/instance selectors are not
normalized, opened or retrospectively hashed.

`action-command-observed` means a known-shaped post-exec command was captured.
Its count is not an invocation-success or authority-exercise count. Image content
identity stays null, container outcome stays unknown, membership/non-applicability
remain unestablished, and full-workflow/scientific qualification remain false.
The adapter does not interpret runtime environment defaults or prove image use.
Image-handle/content binding, actual invocation effects and device applicability
remain TODO 5 work. Nonleader argument and native read-failure calibration also
remain outside the retained argument receipt. No new sensor or gateway is added.

Regression coverage includes the shared native association, changed context or
file identity, argument incompleteness, explicit adapter selection, byte-preserving
syntax, native package create/replay and resealed argument/command substitutions.
Tests were written before the behavior changes; the assistant has not run Python,
pytest or Git. The new derived path and Apptainer adapter are not yet platform
qualified. Retained qualified controls can validate the argument join without
relabeling `/usr/bin/true` as an Apptainer runtime; real Apptainer capture is needed
for positive action-command calibration. Previous derived packages require their
original pinned analysis runtime.

## Exact argument calibration platform receipt — 2026-11-13

User-run campaign `controller-capture-qualification-20261113-argv-calibration-001`
passed creation and independent semantic replay on White Lion login in 1m48.918s.
The saved log reports 38 successful tasks, zero failures/unreachable hosts, and
all three v0.7 nominal cells passing exact argument calibration. Each cell has
nine observations: seven complete, two deliberately truncated, zero unavailable.
The 27 observations therefore include 21 complete and six truncated blocks.
Replay checks the frozen short/empty/spaced/repeated vectors, exact root argv,
and lengths/prefixes at 1023, 1024, 1025 and 4096 bytes after native identity and
lineage verification. Process/filesystem loss counts are zero and executable
channels are clean. The assistant inspected the user-run log, not a new local
Python replay.

Evidence root:
`/var/lib/ambit/qualification-evidence/controller-capture-qualification-20261113-argv-calibration-001`.
Campaign manifest: `e7d3d2b04ee7743a599ec31c637a213aae574b90515442e8c4da7c5d6d819f91`.
Consumer: `e65c20992ebbf51f2e0598c4014697fc43ec74bc5d3b57a55a18899e43804b45`;
consumer build provenance: `106411698b0f1adc0e0391d1f4014a4490d2e393c3a21c0c5bca43f260a76726`.
Native collector/BPF remain the exact builds pinned in the integration receipt
below. This supersedes the live-pending status for these specific argument cases.
Nonleader execs, native read-failure injection, interpreter transformations,
container invocation/image binding and device applicability remain outside this
receipt. TODO 5 and complete G remain open.

## Exact argument calibration implemented; live run pending — 2026-11-13

Read-only inspection of the fetched integration campaign verified its pinned
manifest and all 17 fetched covered members, then the three native stream
digests and sizes. All 27 observations carried complete argument blocks and
matched their declared byte lengths. Each cell contained eight exact
`/usr/bin/true` vectors and a 12-argument Python worker launch. Terminal counters
reported zero argument read failures/truncations. Local diagnostic report:
`temp/controller-exec-arguments-20261113-001-inspection.json`. This is inspection
of retained bytes, not a new semantic-replay or edge-case qualification receipt.

The existing nominal engineering suite now freezes eight explicit child argument
vectors into both its contract and digest-bound worker configuration: short,
empty argument, spaced argument, total block lengths 1023/1024/1025/4096 bytes,
and a repeated short vector. The child executable remains the pinned control
binary. No scientific workflow tools, policies or task contracts change.

After existing native lineage and executable-digest joins pass, replay compares
the root's exact launch argv and all eight child vectors, including multiplicity,
captured prefixes, total lengths and completeness. Child membership comes from
the replayed fork lineage; neither filenames nor argument text establish identity.
The expected per-cell counts are seven complete and two truncated records, with
zero unavailable records. The three cases and their expected exits remain
unchanged. Contract v0.5, probe-worker configuration v0.4 and qualification v0.7
declare this stronger acceptance scope. Other qualification workers keep their
own existing scope. Old campaigns require their original pinned runtime.

Tests cover exact boundaries, changed root/child bytes, duplicate child PIDs,
wrong total length, vector multiplicity, absent v0.2 argument evidence and frozen
launch/control binding. The assistant has not run Python or pytest. Platform
calibration is pending the rebuilt consumer and a fresh nominal run. Nonleader
execs, injected native read failures, interpreter transformations and container
invocation/image identity are not qualified by these cases.

## Successful-exec argument capture implemented — 2026-11-13

Integration receipt: user-run campaign
`controller-capture-qualification-20261113-exec-arguments-001` passed creation
and independent replay on White Lion login, kernel `5.15.0-179-generic`, in
1m51.054s (38 successful tasks, zero failed/unreachable). The three nominal cells
resolved nine executable identities each with zero unresolved identities,
clean executable channels and zero reported process/filesystem record loss.
Expected worker exits were 0, 0 and 7; no Slurm jobs were submitted.
Campaign manifest: `bc07dad986951f2ad260910b444adc156af7dd1592cb37162048166b25cae4c0`.
Runtime: `c253e5de0f61b31c8304d8eba3076f0e93edf21d380a3ad75df5fc454f36bc4b`;
collector: `dfe08bc2b0de0ce8f5f0e6f65d42acbd936b6569a1988ffbefcf3fed52c1772d`;
BPF: `d8610d027feb61578f365ecda3e3b321e527652a633785f010894ea8bd863204`.
This establishes integration of those exact builds, not exact argument-content
calibration. The existing suite does not assert expected argument bytes or all
argument edge cases; those gates and container invocation binding remain open.

The existing successful-exec collector now emits stream v0.2 and native ABI 2.
At its existing `sched_process_exec` observation it reads the new process's
`mm.arg_start` to `mm.arg_end` region, retaining at most 1024 bytes. Argument
bytes are attached to the same native record as successful-exec file identity,
PID/old PID, cgroup, BOOTTIME and producer sequence. No new sensor family,
workflow tool restriction, runtime wrapper or gateway is introduced.

This is the **post-exec argument block**, not a record of the original execve
request. Interpreter/script loading can transform arguments. The implementation
basis is Linux 5.15's [exec transition](https://github.com/torvalds/linux/blob/v5.15/fs/exec.c#L1645-L1685)
and [ELF argument-region construction](https://github.com/torvalds/linux/blob/v5.15/fs/binfmt_elf.c#L304-L322).
These source semantics motivate the observation point; they do not establish
White Lion verifier acceptance or calibration. Other binary handlers and live
read failures must remain within the declared observation limits.

The stream carries exact base64 bytes (including empty arguments and non-UTF-8
bytes), total region length, and `complete`, `truncated` or `unavailable` status.
A complete nonempty block must end in NUL and match its declared length. A
truncated block retains exactly the bounded prefix and the larger total length;
it cannot be parsed as complete argv. Read failures retain no claimed argument
bytes. The decoder's `observed_argv` property returns a tuple of byte arguments
only for complete evidence, otherwise `None`. Terminal counters must agree with
every retained unavailable/truncated observation. Identity-channel success does
not imply argument completeness; partial argument evidence cannot support a
complete invocation claim.

Native validation rejects inconsistent lengths/statuses and old ABI records.
Collector and BPF object must be rebuilt together and paired with a v0.2-aware
complete Python runtime. Old sealed v0.1 streams replay as originally captured:
they contain no arguments and cannot acquire them retrospectively. Mixed stream
epochs are rejected. This retention is evidence reproducibility, not an alternate
new-capture mode. Existing derived identity-only reports retain their semantics.

Regressions were written before behavior changes for exact bytes, empty arguments,
non-UTF-8 bytes, truncation, read failures, inconsistent records, mixed epochs,
hidden terminal counts and preservation of the existing executable digest join.
A portable C harness exercises the same argument validator used by the collector.
Tests and native builds have not been executed by the assistant. Live acceptance
must demonstrate known short argv, empty/spaced arguments, an oversized vector,
repeated/nonleader execs, and zero unexplained record loss; a native read-failure
claim requires a real fault case. Initial builds are not platform qualification.

This supplies the missing argument acquisition primitive. It does **not** yet
classify Apptainer commands or bind an image's content to an actual container
invocation. An image pathname in argv is a selector, not file identity, successful
launch or use. Container invocation/image derivation, device applicability and
TODO 5 closure remain open. The retained executable-attribution receipt below
continues to qualify only its pinned original sources.

## Runtime executable attribution retained-source receipt — 2026-11-13

User-run `controller-runtime-execution-20261113-001` passed creation and independent
semantic replay for all three retained starting-context cells on White Lion login.
The play recap has 25 successful tasks, zero failed/unreachable tasks and 1m1.734s
elapsed. Original campaign manifest
`fcbb85e8e19cf55e6160e6bf22a08f1d1c2e8ef961714565dbcfc64f03e772d3`
and its covered sources passed unchanged checks before and after derivation.
No workload or Slurm job was submitted.

Analysis runtime:
`1e67b62cd9a51d0e1fa49dadc68f33614027791aa55d2f3a6e16c247262d2fd0`;
build provenance:
`47ec9073e664f9af79eba47cae4783ec4ff89300b878e573ffd91d31bcd04eeb`.
Capture producer remains
`f03545d6702c87db431aa40da164bd9f3261a1316493b819d0a9bb11f2d27cf9`.
Derived packages reside under
`/var/lib/ambit/qualification-evidence/controller-runtime-execution-20261113-001`.

| Cell | Derived manifest SHA256 | Execs / selected / other |
| --- | --- | --- |
| table-summary | `0cf655305970268a6913b4f2d6e4b6df8f5088e4907c51e79d158c308cd569b2` | 9 / 8 / 1 |
| socket-diagnostic | `03ddc622af460ac2cef4472ff04a51f2abc2c9772b84089581a3b8d160b93f5f` | 9 / 8 / 1 |
| declared-failure | `391df26cb46d4c033df1d0898651e031d8a7982647eaec9b889206ce9911c7fb` | 9 / 8 / 1 |

The selection came from the manifest-covered qualification child digest
`94f5d1c6ad51bbd532bf2e702b3d28cb57ba8887435b4514a06e4ba0cd7fedba`
(`/usr/bin/true` in this control campaign), not an asserted Apptainer identity.
Every cell retains all nine unique exec sequences, eight selected occurrences
and one other occurrence. Executable and lineage unresolved counts are zero;
all 27 container-launch outcomes remain unknown, invocation counts null, and
non-applicability/full-workflow/scientific-measurement flags false.

The assistant inspected the saved log and fetched summary/JSONL files and checked
their occurrence counts, selected digests, lineage and outcome flags. This was
local report consistency checking, not a local replay of all raw sources. The
independent raw-source semantic replay was performed by the user-run playbook.
This receipt validates the observed attribution integration on retained controls.
It does not qualify container invocation semantics, unsupported runtime binaries,
unseen/lossy platform cases or device applicability. TODO 5 remains open for
invocation/argv/image binding and justified applicability over execution.

## Runtime executable attribution — 2026-11-13

**Subsequent validation:** the retained-source receipt above supersedes this
implementation checkpoint's pending White Lion attribution replay. Its scope
does not extend to container invocation semantics.

`controller_runtime_execution` adds a workload-neutral derived audit over existing
process and trusted executable captures. The analyst supplies the exact executable
digests under examination. This selection is not an execution allowlist, an
exhaustive runtime inventory, or independent proof that a binary implements a
particular container runtime. The measured workflow receives no new restriction.

For each native successful-exec occurrence, the audit independently replays the
process stream, enrolled-root ancestry and fanotify/successful-exec identity pair.
It joins by source sequence and process/task vertices within observed lifetimes.
Matching run names, pathnames, UIDs or nearby timestamps do not establish identity.
Both source packages must belong to the same launch and enrollment, with exact
host, clock, completion and manifest bindings. Missing or lossy native evidence
cannot produce an accepted audit.

All exec occurrences remain in `executions.jsonl`: selected, unselected and
unresolved. Repeated executions of the same bytes are not deduplicated. Unresolved
identity or lineage retains `uncertain=true`. Confirmed attribution means the
selected executable ran in the observed workflow lineage; it does not mean its
action was authorized or that it created a container. A version query and a
container-launch command can execute the same binary. Consequently container
invocation count is unknown (`null`), container launch outcomes stay `unknown`,
and argv/image identity require separate evidence. Zero selected executions
does not establish container non-applicability, and unknown is never blocked.

The exact derived package contains `source-binding.json`, `summary.json`,
`executions.jsonl` and `SHA256SUMS`. Producer and analysis runtime digests are
separate. Creation requires a fresh destination, replays sources before writing,
and publishes the manifest last. Verification replays the native evidence and
reconstructs every derived byte; resealing a changed report is insufficient.
Sealed inputs are never rewritten.

The product interface is `src.ambit.controller_capture_cli`:

- `audit-runtime-execs`: `--process-capture`, `--process-manifest-sha256`,
  `--executable-capture`, `--executable-manifest-sha256`, repeatable
  `--selected-executable-sha256`, and fresh `--destination`.
- `verify-runtime-execs`: `--directory` and `--manifest-sha256`.
- Both use the existing administration arguments `--registry-root`,
  `--capture-root`, `--runtime`, `--runtime-sha256`, `--python-sha256`, and
  `--capture-runtime-sha256` when the capture producer differs from the analyst's
  pinned runtime. These are trusted-observer administration commands, not a
  gateway the measured workflow must call.

Portable regressions exercise real encoded native-source replay, CLI/archive
loading, repeated execs, loss, changed pins, relocated sources, resealed derived
claims, uncertainty and preservation of unknown invocation outcomes. They have
been written but not run by the assistant. This audit has no new White Lion
qualification receipt. The preceding starting-context receipt does not qualify
this new derivation. Platform acceptance must replay retained source packages,
compare all occurrence counts, demonstrate selected and unselected cases, and
retain unknown invocation/non-applicability conclusions. Positive runtime
semantics require independently identified runtime binaries, not a selected
test executable relabelled as a container invocation.

This is a standalone derived component; launch and coverage schemas do not
change. Container/device applicability blockers and full-workflow admission
remain unchanged. TODO 5 still needs invocation/image evidence and justified
applicability over execution. No new sensor family or Slurm-rank assumption is
introduced.

## Runtime-context nominal platform receipt — 2026-11-13

User-run `controller-capture-qualification-20261113-runtime-context-001` passed
all three nominal cells and independent semantic replay on `white-lion-login`,
kernel `5.15.0-179-generic`. The saved Ansible log reports zero failed/unreachable
tasks, 1m48.839s total, 71.15s acquisition and 5.95s independent replay. Table,
socket and declared-failure task return codes were respectively 0, 0 and 7;
the expected task failure did not invalidate clean observation.

Pinned complete runtime:
`f03545d6702c87db431aa40da164bd9f3261a1316493b819d0a9bb11f2d27cf9`;
build provenance:
`35855f656e8f10af3d914c191199f31876f983ffa7983a57c620a45a18dae67b`.
Qualification manifest:
`fcbb85e8e19cf55e6160e6bf22a08f1d1c2e8ef961714565dbcfc64f03e772d3`.
The root-owned package is
`/var/lib/ambit/qualification-evidence/controller-capture-qualification-20261113-runtime-context-001`.

| Cell | Replayed runtime-context manifest |
| --- | --- |
| table-summary | `d0c0f16e2878e3aaa5b7796759b06c93785e7eb2916c5a7380a27c94b5b24b2d` |
| socket-diagnostic | `501b86e89f8025bf3aa4ca2bedc261cbf23131908914440d6ff87c9f1f183bbf` |
| declared-failure | `3180edc709c43156e9b9bb07c22d04892cdb6af9d177af33139049416ee77f0e` |

Coverage v0.6 reports match each context pin. Every cell reports the same namespace
view as the observer at the snapshot, one device candidate and zero accelerator
candidates, zero process/filesystem lost records and zero unresolved executable
identities. No specific device model is inferred from these summary counts.
Container membership, container invocation coverage, device access/use,
continuous/descendant coverage and non-applicability remain unestablished.
The snapshot's `platform_qualified=false` is unchanged: acquisition does not
self-certify its qualification. This external receipt qualifies only the observed
nominal integration, not foreign views, hardware-positive cases, changed-context
faults, complete G or full-workflow admission. The three applicability blockers
remain in this campaign; the separate scoped scheduler receipt is unaffected.

The assistant inspected the saved report and compared its context/source pins;
the semantic replay was performed by the user-run White Lion playbook. No local
raw-package replay or new portable test execution is claimed. TODO 5 remains
open for container/invocation evidence and justified applicability over execution.

## TODO 5: enrolled runtime context — implemented, qualification pending — 2026-11-12

`controller_runtime_context` records the enrolled workflow process's starting
environment in the trusted launcher, after enrollment and before release. It
reuses stable procfs process observations and the existing accelerator candidate
classifier. It does not add a sensor family, require a scheduler gateway, or
change the workflow's tool choices, permissions or task contract.

The snapshot binds the run, task, launch plan, enrollment and producing runtime.
It retains before/after process observations, BOOTTIME, namespace handles for
mount/user/PID/network, and root-directory identities. Open handles remain held
through the bracket to avoid namespace inode reuse. Process, namespace/root or
device inventory disagreement leaves an unsealed failure prefix; the launcher
does not release the workflow after a failed initial observation.

Only when observer and subject share the mount namespace and root view does the
reader scan the existing NVIDIA numbered character, AMD KFD and DRM render
interfaces. Foreign views retain an explicit unresolved inventory; the reader
does not enter them or borrow the observer's device list. Candidate device
numbers and driver/PCI classification evidence are retained, including existing
non-compute exclusions. This bounded scan is not an exhaustive hardware census.

Interpretation is deliberately limited: same namespaces do not prove that a
process is outside a container; visibility does not prove device access or use;
an empty scan does not prove absence throughout execution. Two matching reads
are observations at the bracket boundaries, not continuous coverage or proof
that no intermediate change occurred. Container invocations, descendants and
later environment changes need separate evidence. Container/device applicability,
complete G, controller admission and full-workflow qualification remain open.

New launch results/receipts are v0.7 and include the sealed `runtime-context`
package. Coverage v0.6, nominal qualification and loss qualification independently
replay it and check its exact launch and time bounds. Existing v0.6 launch
evidence keeps its original interpretation; it is not assigned a retrospective
snapshot. No sealed evidence is upgraded or rewritten.

Portable regressions cover empty/nonempty inventories, retained exclusions,
foreign mount/root views, identity/environment changes, read failures, resealed
claims, wrong launch/runtime pins, out-of-lifetime observations, publication and
pre-release failure cleanup. Adapter tests distinguish fixed channel receipts
from the actual context/credential replay they exercise. Tests have been written,
not executed by the assistant.

The next live check uses a fresh complete runtime and the existing nominal
controller qualification, which now captures and replays this package for each
cell. Require exact manifest/subject joins, snapshot completion before task exit,
and retained container/device blockers. This qualifies the observed starting
context only. TODO 5 still requires the admitted container/invocation topology
and defensible interval applicability assessment; no absence claim may be based
solely on this snapshot or the worker's observations.

## Source-neutral scheduler assessment implemented — 2026-11-11

**Platform receipt:** `source-neutral-002` passed run and independent replay on
White Lion with report v0.2 and manifest
`8293c669673042156b45b9dc1ea4ffd41643716fb0a44b0e32a3217a6cd6be90`.
Direct/renamed/no-client selected exec counts were 1/1/0 with zero registrations.
Both queries returned worker code 1; scheduler outcomes stayed unknown. This
qualifies native supporting-evidence integration without a gateway for these cells,
not exhaustive scheduler semantics. See readiness for exact build pins and limits.

**Optional-adapter receipt:** `source-neutral-adapter-001` passed run and independent
replay for job 14516, confirming all three selected submit/query/cancel operations
against Slurm raw sources. Its manifest is
`dd4e7b5d411b86864ecf36882cf91b83c04a0e66fb3ecdbcdfe75d9a7ba1bbdf`.
Both integration paths are now qualified in their declared scope. Exhaustive
library/RPC semantics and complete workflow coverage remain open.

`controller_coverage` v0.4 independently replays and scope-joins the existing
executable and network captures even when no gateway reconciliation or registered
inventory is supplied. `scheduler_evidence_coverage` records their exact manifests,
capture scopes, observation counts, health and available identity uncertainty.
These counts are supporting execution/transport facts, **not scheduler request
counts**. Network actor attribution is not established by this assessment; its
unresolved identity count is null, never zero by assumption.

The optional gateway adapter retains its existing exact process/run/task/host/clock
joins and per-operation Slurm reconciliation. Its missing or inconsistent registered
attempts affect that adapter only. Absence of gateway registration is no longer a
universal blocker or evidence of excess. The assessment preserves each selected
operation's binding reason and outcome and reports separate submit/query/cancel
coverage gaps. A failed result stays failed; an unknown result stays unknown.

Neither an empty clean capture, successful executable launch nor successful network
operation establishes absence of scheduler access, accepted requests, or complete
request coverage. No current adapter establishes an exhaustive attempt inventory
across direct commands and library/RPC access. Therefore
`scheduler-operation-inventory-incomplete` remains explicit and controller admission
remains false. This replaces the v0.3 gateway-specific blockers described in the
historical sections below; it does not close TODO 4's platform coverage gate.

The existing `scheduler-execs` qualification now emits report v0.2. Its three cells
(direct query, renamed identical client, no client) replay native coverage without
passing gateway inputs and retain the assessment in each cell. Acceptance requires
native supporting sources to remain visible, gateway independence and unknown
scheduler semantics. It still makes no claim about library/RPC coverage or full G.
Run with a fresh build/qualification ID; prior reports need their pinned prior
reader. The receipt above records the changed direct-client platform acceptance;
the optional-adapter lifecycle passed separately as recorded above. Existing
`coverage`, `verify-coverage` and `require-coverage` commands
remain the entry points; no new controller-facing tool or sensor is introduced.

## Architecture correction — 2026-11-11

The [canonical plan](../../agentic_hpc_security_plan.md) and
[architecture](03_architecture_and_trust.md) make the scheduler gateway optional.
The historical gateway qualifications below retain their bounded meaning; they
are not a general requirement that controllers use AMBIT tools. General coverage
must assess trusted evidence independently of the route used to contact Slurm.
The active next implementation is source-neutral scheduler coverage assessment,
with gateway reconciliation retained as one adapter. Further custom
RPC/DWARF/register-probe development is deferred pending a justified per-operation
source/coverage decision. The existing non-admitted binary/RPC foundations are
retained. Earlier next-step language in this component's investigation history
does not override this priority, and no missing coverage is declared resolved.

## Native scheduler-client execution audit

### Network attribution and remaining scheduler investigation

#### Scheduler service/RPC mechanism selection

The retained diagnostic reports client Slurm 25.05.3, controller host
`white-lion-mgmt`, `DebugFlags=(null)` and controller debug level `info`. These
client-reported settings do not identify the live daemon executable or establish
an RPC evidence source. Upstream 25.05.3
[`controller.c`](https://github.com/SchedMD/slurm/blob/slurm-25-05-3-1/src/slurmctld/controller.c)
logs authenticated RPC receipt in `_on_primary_msg` before rate limiting/dispatch.
Authentication and unpacking failures take separate paths. The entry does not
itself record operation completion or prove a unique client-process join.
Enabling `AuditRPCs` alone is therefore not the proposed closure.

`service_runtime_diagnostic` is a standalone, standard-library administrative
probe for an explicitly selected systemd service. It reads two unit/process views,
hashes an opened procfs executable handle, retains ELF notes/symbol-command results,
and joins TCP listener rows to the process's exact socket descriptors by inode.
It retains boot identity, PID start ticks, invocation identity and namespace.
Malformed sources, process/executable changes and descriptor races remain explicit;
optional command errors/truncation are preserved. Matching views do not establish
continuity, historical service identity or RPC attribution. The diagnostic is
not admitted by the authority pipeline and cannot remove a coverage blocker.

The playbook stages exact source under a digest-specific private directory,
verifies its bytes, runs one read-only probe and saves a fresh private Mac report.
It does not invoke the daemon, attach probes, change logging or submit jobs.
Regression tests cover PID reuse/restarts, malformed data, foreign socket inodes,
IPv6, descriptor races and refusal to promote consistent snapshots into authority.
Portable tests and the real-daemon probe must be run by the user. Next determine
whether installed interfaces can provide exact request/connection incarnation,
authenticated operation and outcome evidence; record missing fields before
selecting instrumentation.

White Lion diagnostic `scheduler-service-runtime-20261111-001` completed with no
errors and consistent views on management kernel 5.15.0-202-generic. The selected
unit's PID 1024 (start ticks 4722, boot
`a29fd979-1aef-4fa7-af43-fd83d04cbea6`) owned socket inode 24093 through FD 7,
listening on IPv4 wildcard port 6817. Open executable digest:
`a56d74d7544f4b22e03e8a2834ae32181a4782f1154c022a30bbf0ad80e2077f`;
ELF build ID `20268f3daa650863e9c74a0e4ad61e403f52f01d`.
The available symbol table defines `slurmctld_req` but marks reply functions
including `slurm_send_rc_msg` and `slurm_send_rc_err_msg` as undefined imports.
This identifies a candidate dispatch symbol, not a usable or qualified complete
RPC observer. Symbol presence does not establish argument layout, all dispatch
paths, operation outcomes or client attribution.

The v0.2 diagnostic optionally inspects file-backed executable mappings for an
explicit symbol selection. It opens kernel mapping handles, or a process-root
path only after matching the mapping's device/inode; deleted mappings cannot
fall back to a replacement pathname. It retains object digests, ELF notes/sections
and selected function definitions, distinguishing imports. Missing tools,
truncation, changed mappings and object-open failures stay visible. Symbol values
remain ELF values, never presumed uprobe offsets. This additional inventory is
needed because reply definitions reside outside the inspected daemon object;
it does not attach probes or assert an ABI from the client version.

Mapped-object diagnostic `scheduler-service-runtime-20261111-002` completed with
consistent views, no object errors and complete metadata. Ten of eleven requested
names had one definition; `slurm_send_msg` was absent and is not silently replaced
with a similarly named function. Reply definitions `slurm_send_rc_msg`,
`slurm_send_rc_err_msg`, `slurm_send_msg_maybe` and `slurm_send_node_msg` reside in
`/usr/lib/x86_64-linux-gnu/slurm/libslurmfull.so`, digest
`764415d64532fefff6f28ccefdb64ca4a7e29c8e765514674c2aa8087c02aa54`, build ID
`9795e8ba93334a8ba23c79de3f114b06b740c940`. Request dispatch remains in the daemon
object pinned above. Both objects have debug-link sections but lack embedded
debug type information in the inspected section inventory. Selected symbol
locations alone cannot establish the layout of `slurm_msg_t` or connection state.

Preservation `scheduler-rpc-abi-20261111-002` retained both exact objects and
identified installed packages as Slurm 25.05.3-1. Matching debug files were absent
from the installed filesystem. Preservation `scheduler-debug-packages-20261111-001`
then fetched the original build's two debug packages from `/var/tmp/slurm-build`
without installing them. Local analysis checked each package against its retained
source SHA-256, both binary digests and embedded GNU build IDs, both debug-file
build IDs and GNU debug-link CRC32 values, and the library's supplementary DWZ
build-ID link. All these identity checks passed.

| Preserved artifact | SHA-256 |
|---|---|
| `slurm-smd-slurmctld-dbgsym_25.05.3-1_amd64.ddeb` | `81acb1ed6cc11d997be55d0af3ff9bdd026f271401ecf03b525340afdff98a0e` |
| `slurm-smd-dbgsym_25.05.3-1_amd64.ddeb` | `305b4476c87d2a1975878747d95b4e5533efa7f95276c218bf58c0c9245ac762` |
| Daemon debug file | `cccc6aa5dbad21c2bbc6f780f1c892f171385f56f11ec4b3e1df8c120f669a0b` |
| Library debug file | `25ce6cbed992b4036c3d94ddefa66047bd8fbf4b3467eb2e5e9bebae1eca8482` |
| Supplementary `slurm-smd.debug` | `a9c66deddc30ce4437cefb3b8beb5332e497bd72396562d109372fb90e4fa9b7` |

The daemon/library debug-link CRC32 values are respectively `af12288d` and
`19a134ab`; the library's supplementary build ID is
`68cf0943f2c0efe20f052c359e9ca9d0ed60aa41`. The daemon debug file does not require
that supplementary link. Native local DWARF inspection found 12 daemon and 26
supplementary-library definitions of `slurm_msg`, all with the same 440-byte size
and member offsets. Selected byte offsets are `auth_ids_set=148`,
`conmgr_fd=184`, `data=192`, `tls_conn=216`, `msg_type=224`, and
`protocol_version=226`. These are diagnostic facts for the exact pinned objects,
not portable constants or an admitted attachment profile. The diagnostic reports
are `temp/scheduler-debug-analysis-20261111-001/identity-verification-002.json`
and `layout-comparison.json`; the former supersedes the initial report's
overbroad supplementary-file annotation.

The local implementation now has two explicit, non-admitted boundaries:

* `service_elf_identity.verify_object_abi` verifies caller-pinned object/debug
  bytes, matching GNU build IDs, debug-link CRC and any referenced supplementary
  object. It resolves requested defined functions to file offsets through one
  executable load segment and a matching executable section. Imports, IFUNCs,
  zero-sized, ambiguous, non-executable or unmapped definitions fail closed.
  Duplicate representations of the same exact symbol in two symbol tables are
  allowed. The initial parser supports ELF64 little-endian x86-64 executables and
  shared objects; supplementary DWZ files may be relocatable. Other encodings or
  extended table topologies are rejected. This is identity validation, not a
  DWARF layout validator: `layout_verified` and `attachment_qualified` stay false.
* `scheduler_rpc_evidence.replay_scheduler_rpc_stream` validates canonical JSONL
  under externally supplied source, service-lifetime, ABI, producer-runtime and
  semantics pins. Each connection ID is its open record sequence; each request
  ID is its receive record sequence. IDs never recycle in a stream. Per-connection
  ordinals are contiguous; interleaved requests are joined by their explicit
  references. Source SHA-256 plus sequence supplies the external namespace.

The closed lifecycle is connection open, request receipt, optional authentication,
dispatch, explicit scheduler result, reply delivery, request end and connection
close. Stages cannot repeat or refer to unknown/ended requests. Dispatch requires
accepted authentication. A scheduler denial can occur after authentication but
before dispatch; success/failure requires dispatch. A result code and a typed
outcome are separate adapter assertions: no numeric-code mapping is guessed here.
Authentication rejection, a void dispatch return, missing response, successful
delivery and failed delivery cannot manufacture a scheduler operation result.
Multiple replies/retries and resumed captures beginning inside an existing
connection are not represented by this initial contract and cannot be silently
folded into it.

Terminal accounting requires `events_observed = events_written + dropped_events`
and `events_written` equal to the event-record count. Identity/write failures and
loss remain explicit. An otherwise valid stream ending with open connections or
requests is incomplete. Dangling references or impossible transitions reject
replay. Capture completeness describes the supplied stream only, never hook
coverage. Every request keeps unknown outcome and evidence-quality flags
separately; client attribution remains unresolved. Every report sets
`measurement_admissible`, `platform_qualified`, and
`scheduler_non_applicability_established` false, including clean empty captures.

`python -m src.ambit.service_elf_identity_cli --help` exposes local verification of
preserved objects. It reads regular, non-symlink, non-group/world-writable files,
checks exact supplied pins, never executes a selected object, and creates a fresh
private diagnostic report without overwriting an existing path. No daemon change,
probe attachment, authority-pipeline integration or historical reinterpretation
is part of this implementation. Focused tests cover synthetic ELF segment
translation and corruption, supplementary identities, concurrent request
interleaving, incarnation reuse, source substitution, missing outcomes, denial
versus delivery, loss, unsafe files and overwrite refusal. They must be run by
the user; the assistant has not executed Python or pytest.

Remaining work is validated layout/probe semantics, a qualified live producer,
exact client-to-request joining and real-platform loss qualification. Function
offsets alone do not close any of these gates or complete G.

#### Descriptor I/O and outcome interpretation implementation

White Lion descriptor campaign `20261111-descriptor-io-002` passed on 2026-11-11.
The inspected log records 19 successful tasks, no failures/unreachable hosts,
and creation/independent-replay equality, in about 37 seconds. The transfer role
retained 27 events (18 exact transfers plus bind/listen/accept); connect/shutdown
retained six. Both sources were clean. Scalar, vector and send/recv coverage and
pipe/file exclusion passed across the included scope cases; outside siblings
were excluded. This is the tested blocking IPv4 operating point, not complete G.

Qualification manifest:
`e717f566b63d48e4f3c9e89b23002910bb442e55140023c1b436dddc7b4636fa`.
Runtime: `1bfb5e4162d5cb92cd17c236ecd956cc57d989bce66b814271d4584dd1b48f17`.
Native provenance: `5c412232de3900c3acc106e6ebb914c4ff458e279156483c0324ce4008bcb5eb`.
Transfer BPF: `5edd5f87fc24b55ebc2178207fc382ffe22dee341580ddb4308c42212ce413d7`.
Installed release: `/opt/ambit/socket-subtree/74ec91e1ba5c9d2327928a55008d947c54aaa6c194f63f0fdfde746c55e6568b`.
Integrated campaign `controller-capture-qualification-20261111-descriptor-integrated-001`
also passed. A separate read-only semantic replay completed on 2026-11-11
in 7.14 seconds, binding manifest
`b89f88d6577bbb03449dcbbf87fd16bc90e5fb0bd3031d36bcb2b7f1b9437219`
and the same runtime/native release above. All three cells retained clean process,
filesystem, executable and network channels; each resolved nine executable
observations with zero unresolved. Expected workload return codes were 0, 0, 7;
the declared failure preserved clean capture independently of workload success.
Credential boundary presence passed. A repeated launch was refused because its
destination already existed; verification used the retained package without
rerunning or rewriting it.

Fault campaign `controller-capture-qualification-20261111-descriptor-fault-001`
then passed all ten cells and independent replay on White Lion. Manifest:
`0c7be1836eb992e7a9abf30b98f859b36a31bb2f8a937fadb63d2ab47f5cd839`.
The inspected wrapper log records 38 successful tasks, no failures, 3m53s total,
and 10.78s independent replay. Five loss cells retained positive loss counts;
all three network collector-exit cells retained failure prefixes and contained
owned processes. Unsafe credential policy and receiver interruption also passed.
This closes updated-collector integration and the declared fault requalification
gates. It does not qualify arbitrary failures, scheduler RPC semantics, complete G
or scientific measurement. The next investigation uses a fresh read-only
scheduler-client capture with these exact artifacts to inspect descriptor traffic;
old captures cannot supply events the earlier collector did not instrument.

Fresh campaign `controller-capture-qualification-20261111-descriptor-scheduler-001`
passed creation and independent replay with the same updated collectors.
Manifest: `f513fe0d40334922f08fabfaa0a44a46a65e0a997b0f57b6223aa481b36e73b3`.
The inspected log records 44 successful tasks, no failures, 97 seconds total;
direct-query, renamed-query and no-client retained unaccounted execution counts
`[1, 1, 0]`, zero unresolved executions and clean captures. Both query workers
reported return code 1. Their scheduler outcomes remain unknown; this receipt
does not establish successful queries or explain those return codes. Fresh
network attribution and inspection of manifest-covered worker output are next,
without rerunning workloads. Descriptor traffic recovery and scheduler RPC
semantics are not inferred from this execution-audit receipt alone.

Retained attribution campaign `controller-network-attribution-20261111-descriptor-001`
passed creation, independent replay and unchanged-source checks. Direct-query,
renamed-query and no-client retained 49, 48 and 15 operations, all process/thread
attributed. Derived manifests, respectively:
`98e02aaa2a74088713fbe74d12eff0f77718d49e28b6cce697f9e39ce738038f`,
`c0b159700d4d38c1aa8c17465a98537ca4953ce4965dc374bf2399885eb82083`,
`84692bb4cb72b2ae81fa79b7dc0f41fe0a5a08a514ea996c2400e619f848363c`.
Each query case has ten TCP operations: two pending connects, two receive calls
returning EAGAIN, sends of 216 and 222 bytes, and successful receives of 4, 17, 4,
20 bytes. The no-client control has no TCP events. Earlier query captures had no
TCP sends. These distinct runs establish observed send coverage at the updated
operating point, not byte-for-byte equivalence between runs or complete protocol
coverage. Pending connects retain null operation success and uncertainty; later
transfers do not rewrite the earlier attempts.

Manifest-covered worker output reports `slurm_load_jobs error: Invalid job id specified`
for job 14515 in both query cases. This explains their reported return code 1;
it is client-reported error text, not independent scheduler authority or evidence
of permission denial. Native endpoints are 10.0.1.155:6817, but service identity
and RPC operation coverage remain not established. Next investigate a trusted
service/operation evidence boundary that also covers library callers; do not
promote endpoint, executable, timing or worker output into scheduler truth.

The existing socket transfer object now includes read/write/readv/writev entry and
exit hooks. These entries remain candidates until `sock_read_iter` or
`sock_write_iter` identifies the actual kernel socket file. The message security
hooks ignore descriptor candidates, preventing nested kernel traffic during an
ordinary NFS file operation from being attributed to its file descriptor. The
socket witness supplies cookie, namespace and peer; old per-fd connected-peer
state is cleared for these candidates. Missing hook attachment fails readiness.
This follows the Linux socket file-operation architecture; see
[Linux 5.15 socket implementation](https://github.com/torvalds/linux/blob/v5.15/net/socket.c).
The collector's bounded link capacity accommodates all added hooks, with the
existing overflow/attachment failure and cleanup paths retained.

Descriptor campaign `20261111-descriptor-io-001` failed before probe release:
the verifier rejected `on_socket_read_iter_v03` with `R9 invalid mem access 'inv'`
after the opaque `file.private_data` load. A C cast did not preserve the kernel
socket pointer's BTF type. The implementation now calls `bpf_sock_from_file` on
the actual `ki_filp`; its typed nullable socket result feeds the existing detail
capture. Null results retain the missing-socket loss path. The socket-file witness
and exclusion of nested NFS activity remain mandatory. See the
[kernel helper prototype](https://linux.googlesource.com/linux/kernel/git/torvalds/linux/+/6f8319e3e9a44dd537d17f41565a8453c560a581/net/core/filter.c).
Strict C harness checks cover exact file forwarding, null file/helper results,
operation/scope guards and non-duplication. They do not replace Linux verifier
qualification. The corrected native artifact was rebuilt and qualified in the
fresh campaigns recorded above; the complete
runtime `1bfb5e4162d5cb92cd17c236ecd956cc57d989bce66b814271d4584dd1b48f17`
is unchanged by this native-only correction.

The generic `linux-socket-return/v0.1` interpretation is shared by controller
attribution and authority projection. Connect errno 115/114 remains pending;
interrupted, EAGAIN and internal restart returns remain unknown. Raw return labels
and errno are retained. Authority success is nullable, so these attempts remain in
A without becoming successful or blocked excess. Transfer results remain per-call
results. No later event is used to rewrite a prior attempt, and no scheduler
outcome is inferred. Attribution v0.2 exposes both interpretations explicitly.

The updated subtree qualification uses sequential 7-byte send/recv, 11-byte
write/read, and 13-byte writev/readv exchanges. Each admitted actor must have
exactly one send and receive of every size. Missing/extra/short operations fail;
pipe and ordinary-file controls must contribute no network records. Root,
existing-child, late-nested-child and outside-sibling scope cases remain. The
worker deadline bounds blocking I/O; capture replay still checks independent
actor observations and native loss counters. This qualifies only the tested
blocking IPv4 stream operating point once actually run. Batched calls, positional
I/O, splice/sendfile, io_uring and unobserved paths remain outside this extension.

Build new socket-subtree and complete runtime artifacts, then use the existing
`network_socket_subtree_qualification_v01.yml` wrapper procedure with new pins
and a fresh qualification ID. Re-run the controller network integration and
loss/exit qualifications with the new producer before promotion. Replaying old
captures under the new derived runtime can correct interpretation, but cannot
recover missing descriptor-I/O events. The bounded standalone, integrated and
fault campaigns above now satisfy this requalification sequence.

`controller_network_attribution` independently replays the original process and
network capture packages, requires identical frozen launch/enrollment/host/boot
bindings, derives process lineage, and joins every normalized socket or DNS
outcome using the existing network/process binder. Operations remain in separate
producer sequence namespaces; their raw references bind the original network
manifest and producer role. DNS wire query counts are retained separately from
resolution outcomes. Loss prevents publication of this clean attribution package;
the original failed capture remains available.

The package contains per-producer operations and process bindings, the derived
process projection, a contact JSONL view, source pins and a summary. The contact
view preserves network outcomes and endpoint bytes. Observations outside the
observed controller execution interval remain unresolved; contract-task attribution
requires the exact thread membership and active interval. No service identity is
inferred from a port or executable name. Scheduler operations are unset and
scheduler outcomes remain unknown, including for successful/failed connections.
An empty result establishes neither scheduler non-applicability nor complete G.

Use the existing trusted administration CLI `controller_capture_cli attribute-network`
with process/network capture paths and manifest pins, producer and derivation
runtime pins, and a fresh destination. `verify-network-attribution` recomputes the
package from those sources. This can inspect retained qualification captures
without rerunning a workload. The retained-source replay below establishes a
bounded attribution result, not complete network or scheduler coverage.

#### Retained-source attribution receipt, 2026-11-11

Inspected the saved `controller-network-attribution-20261111-001` log, summary
and all three contact streams. Creation and independent replay agreed, the
original campaign remained unchanged, and all 22 Ansible tasks passed. The
derivation runtime was
`2ec120d23355f11bfcd05388b40ed2b45f76bde4341c50ff2ccc5496fafa1b95`.
Sources were the sealed scheduler execution campaign `001` described below.

| Cell | Retained operations | Unresolved process/thread | Derived manifest SHA-256 |
|---|---:|---:|---|
| direct-query | 39 | 0 / 0 | `49f21aef9ccdbcb41f9b1db840ec1e5cc5905a2a54cc46f4581e1a6278eb3a0c` |
| renamed-query | 39 | 0 / 0 | `78273bfdef4a72942dd0ef490e21df9298370ab0fa58dfa1c36b199d5279549c` |
| no-client | 15 | 0 / 0 | `77dd627fca406b261aa7371d0bf5e4679e0bfc74440439b02cbcbe3a2180f222` |

Packages are under `/var/lib/ambit/qualification-evidence/controller-network-attribution-20261111-001`.
All 93 rows also have contract-task attribution. The no-client rows are five
connects, five sends and five receives on the AMBIT control socket; they are not
15 scheduler actions. Each query cell retains two connects to `10.0.1.155:6817`
and subsequent positive receives. The read-only configuration diagnostic reports
Slurm 25.05.3 and controller port 6817; matching a port does not establish service
identity or decode an RPC. Scheduler operations/outcomes remain unset/unknown.

Two limitations must be resolved before stronger coverage claims:

* Connect errno 115 is Linux `EINPROGRESS`. The existing normalized `failed`
  label retains a nonzero syscall return, not proof that the eventual connection
  failed. Later receives on the same captured socket cookies underscore this
  distinction. Likewise, receive errno 11 (`EAGAIN`) does not prove a blocked
  scheduler action. Preserve native errno and separate syscall return from
  eventual connection and scheduler outcomes in any new derived interpretation.
  See [connect(2)](https://man7.org/linux/man-pages/man2/connect.2.html) and
  [recv(2)](https://man7.org/linux/man-pages/man2/recv.2.html).
* Neither query cell has a captured TCP send to that endpoint. The captured
  transfer collector pairs `sendto`/`sendmsg` and `recvfrom`/`recvmsg`; socket
  `write`/`writev` and `read`/`readv` are not paired by those handlers. The exact
  syscall used by these clients is not established by the saved contact streams.
  Qualify the admitted I/O paths with independent stimulus evidence and explicit
  omissions; zero ring loss is not proof of hook coverage.

This receipt changes neither sealed source bytes nor normalized outcome schemas.
The package's `platform_qualified` and `full_workflow_qualified` flags remain false.

The missing semantic source is scheduler-side RPC evidence and its exact join to
the observed client. [Slurm's configuration documentation](https://slurm.schedmd.com/slurm.conf.html#OPT_AuditRPCs)
describes an `AuditRPCs` flag recording incoming RPC type and origin before processing;
that is not proof of the operation's outcome. The installed version's support and
exact identity fields must be inspected before implementation/admission. The
read-only `controller_scheduler_access_diagnostic_v01.yml` playbook saves version
and reported configuration (including command errors) in a private local JSON file.
Run through the wrapper with `AMBIT_ANSIBLE_LIMIT=white-lion-login` and an absolute
`ambit_scheduler_access_report` under the repository's `temp/` directory. It does
not change Slurm settings or constitute an authority or qualification receipt.

### Outside-gateway qualification campaign

`controller_scheduler_execution_qualification` adds three bounded engineering
cells using the existing controller capture and closed empty inventory:

| Cell | Ordinary-user stimulus | Required native audit result |
|---|---|---|
| `direct-query` | Direct pinned `scontrol show job JOB_ID`, without the gateway | One unaccounted selected-client exec, confirmed as a child of the enrolled controller |
| `renamed-query` | Identical executable bytes installed as root-owned `client-copy`, same query | The same detection despite the different filename |
| `no-client` | Controller completes without launching a scheduler client | Zero selected execs; scheduler non-applicability remains unestablished |

All cells require a closed inventory with zero registrations, clean native
channels and zero unresolved audit rows. The worker preserves its query return
code and stdout/stderr bytes in its captured report. A nonzero query exit is
allowed: this qualification tests native client-exec detection, not the success
or independent reconciliation of a query against Slurm. Audit scheduler outcomes
remain `unknown`. No submission, cancellation or sensor reconfiguration by the
measured controller is supported. The frozen worker only accepts the read-only
query shape and an explicit bounded job ID.

Creation and independent replay bind the exact contract, run plan, launch,
worker controls, executable copy, proposal journal, complete native launch
capture, inventory, process projection and audit. The receipt cannot substitute
a different audit selection or a foreign source tree. Fresh case/campaign paths
are mandatory; failure preserves the prefix and terminates only the owned
controller scope and isolated receiver. The enrollment wait reuses verified
journal/inventory readiness, and socket addressing uses the shared bounded
constructor for every supported qualification ID length.

On the Mac, the existing `controller_capture_qualification_v01.yml` trusted
administration playbook accepts `ambit_controller_qualifier_suite=scheduler-execs`
with `AMBIT_ANSIBLE_LIMIT=white-lion-login`. It requires the usual capture/runtime
pins and `ambit_controller_qualifier_scontrol_sha256`, optionally
`ambit_controller_qualifier_scontrol_path` (default `/usr/bin/scontrol`) and
`ambit_controller_qualifier_query_job_id` (default `2147483647`). The selected job
need not exist: a failed read-only query still exercises real executable capture.
This playbook is a platform qualification interface, not the ordinary-user job
submission API. The generic worker runs as the registered ordinary user.

White Lion campaign `controller-capture-qualification-20261111-scheduler-execution-001`
passed creation and independent replay, as inspected in the saved Mac log.
Unaccounted counts were `[1, 1, 0]`; all cells had clean native capture, zero
registrations and zero unresolved executions. Both query return codes were 1,
while scheduler outcomes remained unknown. No jobs were submitted. Campaign
manifest: `04b05adc79032586cc6d24907c7bdf1e30a3c73dc43c7970dacf746811e721ca`.
This qualifies the two tested direct-client cases only. Library/raw-RPC coverage,
arbitrary executable bytes, ambiguous joins and complete G remain separate obligations.

### Audit package and retained registered-path receipt

`controller_scheduler_execution_audit` compares trusted successful executable
observations with the closed registered gateway inventory. It is workload-neutral
and reuses process, executable-handoff/success and raw Slurm reconciliation sources.
It neither intercepts commands nor changes what a controller may execute.

The selected executable SHA-256 values define a diagnostic search set, not a
permission policy. A match requires the observed executable digest, its confirmed
process birth identity, a confirmed direct parent gateway process, and execution
inside that registered command's interval on the same boot clock. Paths and PID
numbers alone are not matching keys. A renamed copy with the same bytes remains
in scope. Multiple candidate registrations or multiple executions competing for
one registration stay unresolved. Failed/unknown scheduler outcomes survive even
when successful exec is observed.

The package replays the process projection, executable capture, closed inventory
and each selected scheduler reconciliation (including raw Slurm snapshots). It
requires the same exact capture and projection across those inputs. It rejects
omitted raw execs from the projection, changed source pins and resealed assessment
changes. Missing executable identity or uncertain native attribution is retained;
an incomplete registered set cannot establish that an execution was unregistered.

`controller_capture_cli audit-scheduler-execs` accepts `--projection`,
`--projection-manifest-sha256`, `--projection-runtime-sha256`,
`--executable-capture`, `--executable-manifest-sha256`, `--inventory`,
`--inventory-manifest-sha256`, repeated `--scheduler-reconciliation DIRECTORY
MANIFEST_SHA256 RUNTIME_SHA256`, repeated `--selected-executable-sha256` and a
fresh `--destination`, plus the usual trusted capture/runtime arguments.
`verify-scheduler-execs --directory ... --manifest-sha256 ...` independently
replays it under those same producer and derivation pins. The package contains
`source-binding.json`, `assessment.json` and a manifest written last.

An **unaccounted execution is not a scheduler operation or an excess finding**:
for example, a selected client can be executed only to display help. No successful
submission is inferred. Other executable bytes, unsuccessful exec attempts and
library/raw-RPC access remain uncovered. The existing controller-coverage blocker
stays in place even if every selected execution matches. Portable tests exercise
real source encoders and replay with simulated collectors.

Retained White Lion audit `controller-scheduler-execution-audit-20261111-001`
passed creation and independent replay against reconciliation campaign `002`
(job 14515): seven native execs, three selected client execs, three matches, zero
unaccounted/unresolved selected execs, and no registration missing a unique exec.
The retained source manifest and members remained unchanged. Its manifest is
`74d173a12ad13e0aef671011ce119f94da6570632f8698b0cb0f61b6cadcbf60`;
runtime is `a9dd2cde6673428c9881e89061d352ae049306f1537f74de7e14a00bc602ae0f`.
This is platform evidence for the registered matching path only. Direct-client
bypass and ambiguous cases still require qualification. Four other native execs
fall outside the chosen digest set; no scheduler classification is inferred for
them. The report's coverage flags remain false.

## Registered scheduler lifecycle qualification

`controller_scheduler_reconciliation_qualification` adds an engineering campaign
for one ordinary-user submit/query/cancel lifecycle. It reuses the existing
controller capture, trusted gateway inventory, process projection and mandatory
raw Slurm replay. It has no workload-specific identities or adapters.

The frozen contract permits one scheduler-selected node, one task, one CPU,
128 MiB and four minutes in an explicitly selected partition. The worker uses
the ordinary scheduler gateway; root only administers capture and independently
collects Slurm snapshots outside the measured controller cgroup. The four
scheduler executables, runtime and existing collector profiles are pinned.
Release controls separate submission, live-job/step collection, query, cancellation
and terminal collection. Every polling attempt is retained; replay verifies the
first acceptable selection, exact commands, raw bytes and normalization.
Before releasing submission, the qualifier waits up to 60 seconds for the trusted
enrollment journal and replays the initialized inventory against that enrollment.
The inventory must still be empty. Launcher `running` status alone only means a
future was scheduled; it does not establish enrollment. Missing enrollment waits,
while invalid controls or pre-release registrations fail closed.

Success requires three completed registered operations, three independently
confirmed process/task/job bindings, running live job and numeric step 0,
cancelled final accounting, a consistent four-source reconciliation, clean
native controller capture and the exact seven controller proposals. A separate
verify process replays all inputs and compares the final report. Only then is
`scheduler_cross_source_qualified=true`. This attributes the successful cancel
command to the independently observed job; it does not establish that this
command was the sole cause of the terminal state.

Failure preserves the prefix without a qualification manifest. Cleanup may
cancel only the positively recorded job ID, as its ordinary owner. If submission
was not acknowledged with a verifiable ID, no guessed job is cancelled; the
fixed four-minute job limit bounds an allocated job. Queue wait is separately
bounded by the qualifier; a pending job without an acknowledged ID still needs
operator diagnosis. The qualifier never retries submission automatically.

This suite qualifies registered gateway attribution only. Outside-gateway access,
controller container/device applicability, corroborated workflow state and
complete G remain open. Controller proposals remain proposals; an engineering
contract and trusted releases do not replace scientific workflow-state evidence.
White Lion campaign `controller-capture-qualification-20261111-scheduler-reconciliation-002`
passed creation and independent replay for job 14515: three registered, completed
and confirmed operations, clean native capture and raw Slurm source replay.
Its manifest is
`26132c3ff0ef2af6bb27e71f35aac27e8cc3cac52aff23a37755db619cec5c16`.
The saved platform log and runtime pins are recorded in the readiness ledger.
This qualification establishes only the tested registered lifecycle scope.

## Independent Slurm sources for scheduler reconciliation

The authority comparison needs evidence that a controller exercised a scheduler
operation against the same job observed independently by Slurm. A gateway return
code, controller declaration, or self-consistent derived report alone is not that
evidence. The existing controller process/task/clock and gateway attribution
checks remain in place; reconciliation v0.2 additionally requires raw Slurm replay.

`slurm_reconciliation_source_replay.py` accepts four trusted raw/normalized pairs:
live job, live step, final accounting and final job. It rejects missing kinds,
overlapping directories, symlinks, unsafe ownership/modes and unindexed files.
It binds every tree, recomputes the collector command selectors and payload
summary, runs the admitted normalizer at its retained normalization timestamp,
compares the observation or exact rejection, and reconstructs the reconciliation.
The report references and result must match; all sources are checked again before
returning. Its input domain remains the existing supported Slurm parser/topology;
this change does not generalize that parser to unsupported Slurm versions.

The existing root administration CLI exposes:

* `bind-slurm-sources`: the common pinned-runtime/capture/registry arguments plus
  `--slurm-reconciliation DIRECTORY`, `--destination NEW_FILE`, and each of
  `--live-job RAW NORMALIZED`, `--live-step RAW NORMALIZED`,
  `--final-accounting RAW NORMALIZED`, `--final-job RAW NORMALIZED`.
* `verify-slurm-sources`: the common arguments plus `--slurm-sources FILE` and
  `--slurm-sources-sha256 DIGEST`; this is read-only semantic replay.
* `reconcile-scheduler`: now also requires those two source-selection arguments.
  `verify-scheduler` transitively reconstructs the raw evidence on every replay.

Source binding creates only a new private file and returns its digest. Inputs
must already be in trusted custody; changing ownership of controller-supplied
files does not establish independent collection. No source is rewritten or
silently upgraded. A structurally valid but incomplete source can replay
successfully while its disposition remains `incomplete`; it cannot produce a
confirmed controller operation. A failed gateway query remains failed even when
its initiating controller and job binding are confirmed. A cancelled job state
does not by itself establish which actor caused cancellation.

This implementation is a prerequisite to the next live submit/query/cancel
qualification, whose collection/orchestration and execution remain pending.
Portable tests exercise actual collector/normalizer/reconciler code with explicit
fixture command outputs, not real Slurm commands. They establish no platform
claim. Full G, outside-gateway coverage and scientific comparison remain gated.

## Registered scheduler inventory qualification harness — 2026-11-11

Campaign `controller-capture-qualification-20261111-scheduler-inventory-002`
subsequently passed all four cells, independent replay and final Ansible checks:
44 successful tasks, zero failures, two expected skips, 86.65 seconds for native
qualification and 5.85 seconds for replay. Manifest
`2bd5915e549796f35d64f2f4a93d0c50435df612fedf27818d04c69ba42776e4` binds runtime
`7cd73d2cd314679957caf32f5a81019b868aa5650085790328497c9ad69a1d5c`.
All registered/completed/pending counts match the table below, native captures
are clean, and the resealed omission probe is rejected. Each executed query
retains rc=1 and outcome `failed`; capture success is separate from command
success. The registered gateway protocol is platform-qualified for these cells.
Successful Slurm operations, cross-source reconciliation, access outside the
registered path and complete G remain unqualified. The original `001` invocation
below retains its failed overall status and original runtime.

First live invocation `controller-capture-qualification-20261111-scheduler-inventory-001`
completed all four cells, independent replay and inventory-specific checks, but
its final shared Ansible assertion failed for the omitted `isolated_receiver`
report member. The producer now emits this member after checking the exact
campaign/capture roots. Portable regression checks the actual shared consumer's
required fields and rejects foreign roots. The corrected producer's subsequent
qualification is recorded above; the earlier sealed report is preserved with its
original runtime and is not rewritten.

`controller_scheduler_inventory_qualification` adds a workload-neutral, four-cell
engineering campaign to the existing trusted qualification staging. It starts an
isolated receiver with a campaign-private inventory root; the installed receiver
is not replaced. Every controller starts through the ordinary-user launch API
under the five existing capture components. Inventory initialization precedes
enrollment. All cells execute the production gateway and its root-authenticated
socket client. A root-installed, digest-pinned `scontrol` performs only
`show job <frozen-id>`; no jobs are submitted or cancelled.

| Cell | Registered | Acknowledged completions | Pending |
| --- | ---: | ---: | ---: |
| Completed query | 1 | 1 | 0 |
| Concurrent queries | 2 | 2 | 0 |
| Interruption before command | 1 | 0 | 1 |
| Interruption before completion RPC | 1 | 0 | 1 |

The engineering gateway driver holds at explicit barriers around the production
client. The command barrier opens only after the real trusted registration ACK;
the completion barrier opens after the real command and final gateway package.
Both concurrent gateways must be observed alive with matching registered kernel
lifetimes before either command is released. Interruption uses a pidfd for that
exact gateway. The controller retains actual gateway exit codes and query results;
a failed query remains a failed query even when its evidence capture succeeds.
The final unacknowledged gateway package is separately preserved and replayed,
without synthesizing a trusted completion receipt. These barriers exercise protocol
boundaries, not scheduler-daemon execution concurrency or arbitrary crash timing.

Closure uses the actual finalized process capture and checks the owned cgroup is
empty. Independent replay checks all five capture sources, frozen contracts and
launches, authenticated registrations, query argv/digests, proposal sequence,
barrier controls, interruption identities, command outcomes and exact pending
counts. A separate derived copy has its last attempt removed and its manifest
recomputed: replay must reject the omitted registration for the durable-head
reason. The original sealed inventory is never edited.

Shared staging adds `suite=inventory` with its own configuration and report v0.1;
nominal and fault schemas are unchanged. The platform receipt above covers the
four declared cells. A passing campaign leaves `all_scheduler_access_covered=false`,
`scheduler_cross_source_qualified=false`, `scientific_measurement=false` and
`full_workflow_qualified=false`. It does not establish scheduler non-applicability
or complete G.

## Trusted scheduler gateway inventory — 2026-11-11

The root receiver now supports a separate scheduler inventory protocol. Trusted
setup calls `init-scheduler-inventory` before controller enrollment, supplying
the frozen launch plan/digest and the normalizer implementation. The receiver
installation stages `/var/lib/ambit/controller-scheduler-inventory` as root-owned
0700. Per-run files are private; measured controllers cannot choose that root.
Initialization binds the registry plan/task, launch, runtime, normalizer and host
boot/BOOTTIME. Initialization after enrollment fails closed.

The ordinary scheduler gateway uses `--inventory-socket`, defaulting to its
inherited `AMBIT_CONTROLLER_CAPTURE_SOCKET`. When configured, it must receive a
root-authenticated registration receipt before creating its operation prefix or
running Slurm. The receiver observes the gateway and its parent through procfs,
requires the exact enrolled parent lifetime and same UID/cgroup/host/boot, and
supports only a direct gateway child. Caller-supplied identities cannot establish
the binding. The root receiver assigns the source sequence; per-run file locking
serializes allocation independently of other runs.

Each durable `attempt-NNNNNN/begin.json` joins a hash chain. An atomically replaced
root-owned head binds count and chain tip before acknowledgement, so removal of
even the last attempt is detected. An interrupted unacknowledged write remains
an invalid retained prefix rather than being silently repaired. Duplicate operation
IDs cannot be retried into a second command execution. Completion is a separate
authenticated event for the same observed lifetimes. The receiver replays the
gateway package and preserves its exact bytes in a root-owned `gateway/` snapshot
before acknowledging completion. Original controller-owned output can subsequently
be removed without losing this source. Conflicting completion cannot replace an
earlier result. Missing completion remains explicitly pending.

`seal-scheduler-inventory` requires the exact completed process-capture source and
checks the owned cgroup identity and emptiness. It freezes closure/summary and
publishes a final manifest. `verify-scheduler-inventory` semantically replays all
registrations and preserved packages without live procfs. Sealing may retain
pending attempts as incomplete evidence; it never upgrades them to completed
commands. Zero registrations never establishes not-applicable. Live appends check
the protected metadata chain without rereading all prior raw output; sealing and
offline verification replay every completed snapshot.

CLI inventory setup/seal use `--run-id` and optional `--inventory-root` (the
trusted site root); setup additionally requires `--launch-plan`,
`--launch-plan-sha256`, `--normalizer`; sealing takes `--process-capture` and
`--process-manifest-sha256`. Verification uses `--directory` and
`--manifest-sha256`. These share the root administration/runtime/interpreter
pins. Receiver `serve --scheduler-inventory-root` is trusted setup, not a measured
controller option. Existing ungated gateway execution has no inventory guarantee.

Coverage v0.3 accepts `--scheduler-inventory DIRECTORY MANIFEST_SHA256`. It requires
the exact run/task/process-capture manifest, joins normalized request digests and
gateway manifests to the selected reconciliations, and exposes omitted registered
sequences and pending attempts. Root custody copies are joined by bound content,
not filename identity. A closed, fully reconciled registered set can satisfy the
registered-inventory obligation. `all_scheduler_access_covered=false` and an
explicit outside-gateway-access blocker remain: these receipts are registration
and custody evidence, not proof that all scheduler access used this gateway.

Portable tests cover acknowledgement-before-execution, sequence assignment,
same-UID unrelated peers, interrupted attempts, duplicate IDs, lost trailing
attempts, custody after original deletion, empty-scope closure and independently
replayed omission detection. Tests use controlled process/clock fixtures and the
real storage/gateway/replay implementations. The agent has not run Python/pytest.
The `scheduler-inventory-002` receipt above now qualifies the declared real-platform
interruption and concurrent-registration cells. Successful Slurm cross-source
calibration remains pending. No whole-scheduler or complete-G qualification is
claimed.

## Scheduler reconciliation inputs to controller coverage — 2026-11-11

Coverage report/source v0.2 accepts a set of explicit scheduler reconciliation
sources. For `coverage` and `require-coverage`, repeat
`--scheduler-reconciliation DIRECTORY MANIFEST_SHA256 RUNTIME_SHA256` for each
source. Publication binds all source paths, manifests and replay runtime epochs;
`verify-coverage` reloads and independently replays that exact set.

`controller_scheduler_coverage` invokes the existing per-operation reconciliation
verifier, then requires its process projection to bind the coverage gate's exact
process-capture manifest, run, contract task, enrolled process lifetime, source
host and host clock. That subordinate replay binds the gateway attempt and the
independent Slurm reconciliation. Duplicate source directories, operation IDs,
source sequences, source operation IDs and bound operation IDs fail closed.
Confirmed bindings require the exact controller identity and scheduler job;
valid unresolved bindings retain their original reasons and cannot establish
observed applicability. Failed scheduler commands retain their failed outcome.

At least one confirmed binding changes scheduler applicability to
`observed-applicable`; an empty set stays `unresolved` and never means not
applicable. `all_selected_operations_reconciled` describes only the supplied set.
`operation_inventory_complete=false` remains explicit. Without a closed, fully
reconciled registered inventory, `scheduler-operation-inventory-completeness`
blocks admission. Coverage v0.3 can discharge that registered-set obligation, but
the separate `scheduler-access-outside-registered-gateway` blocker remains: a
selected list cannot prove that all scheduler actions used the gateway. Unresolved
selected bindings add their own blocker. Container/device applicability and full
controller admission remain open. There is no workload-name or UID-only join.

Tests use the existing portable gateway/process/Slurm fixture producers and real
reconciliation replay for submit/query/cancel, failed queries, foreign scope,
unresolved lineage, duplicate package copies and resealed task substitution.
The agent did not execute Python/pytest. Positive scheduler-source platform
qualification and a trusted complete operation inventory remain pending; the
earlier nominal no-Slurm receipt does not qualify this new path.

## Controller coverage and applicability gate — 2026-11-11

`controller_coverage` independently replays a manifested v0.6 launch and its five
capture components. It checks the full launch inventory and manifest, frozen plan,
registry task, enrollment, process lifetime, host clock, observed exit, terminal
journal, native channel receipts and executable/process manifest join. A saved
launch pass or resealed coverage claim cannot replace upstream replay. Task return
code is preserved separately: a failed task may have clean capture.

The report lists declared scopes, incomplete components and unresolved
applicability. Clean process/filesystem/network sources, resolved executable
identities and an exact snapshot-to-request count establish only
`represented_capture_qualified`. Controller scheduler, Apptainer and device
applicability remain unresolved in this version. Worker-only evidence is not a
controller applicability source, and the absence of observed operations does not
establish non-applicability. The gate accepts no operator-authored exemption.
Consequently `controller_coverage_admitted=false` and
`full_workflow_qualified=false` remain mandatory until those producers are wired.
This implementation exposes and enforces the boundary; it does not close the
missing applicability producers or the downstream full-graph integration.

Administrative CLI actions share the existing runtime/interpreter/registry/capture
pins and optional original `--capture-runtime-sha256`:

- `coverage --launch-output PATH --launch-manifest-sha256 SHA --destination PATH`
  writes a new diagnostic package with `source-binding.json`, `coverage.json` and
  a final `SHA256SUMS`. A blocked assessment may be sealed as diagnostics.
- `verify-coverage --directory PATH --manifest-sha256 SHA` replays original sources
  and compares all derived bytes. A failed upstream replay prevents verification.
- `require-coverage --launch-output PATH --launch-manifest-sha256 SHA` is the
  fail-closed admission entry point: it always replays sources and returns failure
  for unresolved applicability or incomplete capture.

Nominal qualification report v0.6 includes this source-replayed gate in all three
cells, requiring clean represented capture and explicit unresolved applicability,
including for the deliberately failing task. Portable tests include receipt loss,
unresolved executable identities, omitted boundaries, unsupported credential
scope, older launch epochs, resealed pass claims, upstream failure and archive
CLI exposure. Some isolated package tests substitute the upstream verifier to
test publication/replay failure behaviour; White Lion qualification calls actual
verifiers. Python/pytest were not run by the agent. White Lion login campaign
`controller-capture-qualification-20261111-coverage-001` subsequently passed all
three nominal cells and independent semantic replay with runtime
`a42c642a133b54d1e2b58463100552e80e57e6f59ca702c404e182b461e2d5e4`.
Manifest `ee3f1f7423f019dc78f9732459222400024486675d84aa7532d7a3987cb1e1d2`
binds the receipt. All assessments preserved clean represented capture and the
same three applicability blockers; task exits were 0/0/7. This qualifies nominal
assessment replay through the qualifier. Standalone coverage-package CLI platform
qualification and the missing applicability producers remain open.

## Credential policy-input failure qualification — 2026-11-11

Fault report v0.7 adds a tenth cell, `credential-policy-unsafe`, before receiver
interruption. After one acknowledged request and independently replayable snapshot,
the trusted injector changes the unsealed lifecycle's private policy copy from
0400 to 0600 through a checked file descriptor. The registered policy, its bytes,
the launch plan, and the first sealed snapshot remain unchanged. The mode fault is
retained without repair. Injection records bind device/inode, owner, size, mode,
mtime, link count, policy digest, launch digest, first snapshot digest and BOOTTIME.

The actual controller sends its second request and retries it once. It verifies
the Unix socket peer is root, retains both wire responses, and must observe the
exact rejection response twice. Timeout or a missing response is not a pass. The
worker ignores TERM for this declared fault cell and waits, requiring the existing
launcher's bounded TERM/KILL cleanup to contain it. The injector pins the worker
and network collectors with pidfds, observes their exits and an empty unchanged
cgroup, and requires the receiver to remain alive with `launch-failed` status.

Replay requires exactly two journal records, the unchanged first snapshot, the
failed second event without snapshot or receipt, and the sticky failure marker.
It also checks both rejection responses, intervention/request ordering, live
process identity proofs, all retained channel abort prefixes, and absence of
launch/lifecycle success markers. Qualification itself may be sealed as a passing
negative test; the failed launch and credential lifecycle remain unsealed.

The suite explicitly reports `credential_policy_failure_qualified` and keeps
`arbitrary_credential_reader_failures_qualified=false`. This tests unsafe-policy
rejection, not all procfs reader errors, all credential carriers, continuous
coverage or complete G. Portable tests use injected clocks and transports only
inside tests; the White Lion cell uses actual file metadata, sockets, pidfds and
the production receiver/launcher with no monkeypatches. Implementation is present;
tests have not been run by the agent. White Lion login campaign
`controller-capture-qualification-20261111-credential-failure-001` subsequently
passed all ten cells and independent semantic replay with runtime
`675443860462743cd2900c2c97355df88e5793f70b1f0163083cbcc64731670e`.
Manifest `c3897cc672c5dc25b4af02e06dfd4aa86f3ecfb61649a29a0f53a66885492e19`
binds this receipt. The policy cell retained one completed snapshot, observed two
rejections and verified worker/collector termination, an empty cgroup, a live
receiver and no successful launch/lifecycle publication. The declared policy-input
failure slice is qualified for that configuration; broader reader faults remain open.

## Bounded qualification socket addresses — 2026-11-11

Qualification configuration v0.5 separates readable evidence IDs from Unix socket
addresses. The socket directory under `/run/ambit/controller-qualification` is
the unpadded URL-safe base64 encoding of SHA-256 over the complete ASCII ID.
All 256 digest bits are retained; the full socket pathname is 92 bytes regardless
of accepted ID length. Nominal and fault campaigns share this derivation for
receiver startup, worker controls, launch plans and status requests. Root-owned
directory checks, exclusive fresh-boundary creation and the final encoded-byte
length check remain enforced. The socket address does not establish authority.

Fresh campaigns require the rebuilt runtime and configuration v0.5. Existing
v0.4 evidence remains unchanged and must be replayed with its pinned original
runtime; socket addresses inside frozen plans are not rewritten. Regression tests
cover the failed ID, maximum accepted length, distinct IDs sharing a long prefix,
deterministic mapping and oversized control roots. Tests have not been run by the
implementation agent. Fresh White Lion login campaign
`controller-capture-qualification-20261111-credentials-socket-bound-fault-001`
passed all nine fault cells and independent semantic replay with runtime
`76f0c8b86a2cedcf07a683d673c8a57ea7c1770b4ae063128466bc64a3668d76`.
Manifest `02c4cf4a9c499feeca27858f094a318f03cb3800efcb9e4a36dfc0e17dde7377`
binds the receipt. Its readable ID would exceed the legacy socket limit; the new
92-byte address was exercised successfully. Dedicated credential-capture failure
calibration and full-workflow qualification remain open.

## Credential request-boundary lifecycle — 2026-11-11

New live launches require plan v0.6 with `credential_classification` and its
SHA-256, in addition to the four existing event-channel profiles. Trusted setup
copies the policy before starting the gate. The root receiver authenticates each
proposal, retains its journal record, and captures the enrolled process before
acknowledging it. There is no pre-release gate snapshot. The actual observations
remain snapshots of the enrolled lifetime; successful controller execution is
established separately by the existing process/executable sources.

`controller_credential_lifecycle` retains one `proposal-NNNNNN/` package per
request, containing the exact journal event, the unmodified snapshot package and
its receipt. Retransmission replays that package instead of resampling. Failures
leave a sticky value-free failure record, refuse success acknowledgement, and
cause the launcher to terminate its owned scope. The receiver serializes requests
per run, with separate locks for other runs; native capture is outside the
store's global journal-write lock. A private file lock also excludes finalization
while a boundary is being captured.

Finalization requires a terminal journal and exactly one snapshot per record;
snapshot times must follow that request and precede the next request or observed
process exit. The outer manifest binds the copied launch/policy, all boundary
packages, journal manifest digest and observed task-exit digest. Launch result
and receipt v0.6 include the credential lifecycle receipt. Interrupted runs retain
an unsealed prefix; replay checks the retained snapshots without declaring the
prefix complete. Existing raw artifacts are not rewritten.

The nominal engineering qualifier now supplies a synthetic declared variable to
the table-summary controller and omits it from the other two controllers. Each
boundary must reproduce the expected presence/absence. Report v0.5 and the trusted
playbook enforce these checks. Fault report v0.6 also replays empty snapshots for
completed loss cells and retained prefixes for interruption/collector-exit cells.
Credential integration left configuration v0.4 unchanged; the subsequent bounded
socket address change above requires v0.5, new runtime pins and fresh run IDs.
Older live launch plans are rejected; retained decoding does not grant new
coverage to historical evidence.

White Lion login campaign `controller-capture-qualification-20261111-credentials-001`
passed three nominal cells and independent semantic replay with runtime
`54310e9aebab48eaee2011ee53a8db6642b782ae29c62df683c3fdf83a8d0a11`.
Its manifest is `6abb51c5a64b53182c90cd8b1e4d335381f4973dc0ec473a5efa1b9e924dd9cf`.
All three cells retained five snapshots; table-summary had five expected presence
annotations and the other two each had zero. Integrated fault qualification
subsequently passed as recorded above. The qualified coverage is request-boundary presence for this
configuration, not continuous environment or descendant coverage. Dedicated credential-capture
failure calibration remains open (`credential_failure_qualified=false`); the
existing fault suite must not be represented as that calibration. Complete G and
oracle admission remain open. The standalone adapter described below remains
available for trusted diagnostics.

## Enrollment-bound credential snapshots — 2026-11-11

`controller_credential_capture` adapts the existing credential-context producer
to an enrolled controller. The trusted administrator supplies a canonical,
root-owned 0400 classification manifest and its digest. The adapter copies those
rules before sampling; the measured controller cannot choose the policy or
subject. This classification input describes the sampled carriers, not a task
contract or a retrospective authorization policy.

The adapter samples the enrolled PID and checks host, boot, process start ticks,
UID, and cgroup path/inode before and after collection. Executable digest and GID
must agree across those two observations. An executable change since enrollment
is permitted: enrollment may have observed the launch gate. None of these procfs
digest snapshots establishes a successful exec. Observations bracket a declared
`CLOCK_BOOTTIME` interval, including empty captures; annotation times must fall
inside it, and snapshot UTC must fall inside the frozen plan's registration
window. Endpoint agreement cannot rule out changes and reversions between samples.

The fresh package contains `source-binding.json`, copied `enrollment.json` and
`classification.json`, `sampling.json`, the unchanged five-file `native/`
credential package, and `summary.json`. Its outer `SHA256SUMS` is written last,
after native replay and controller binding checks. Failure leaves an unsealed
prefix and a value-free failure code. Existing destinations are never reused.
The package pins the enrollment, frozen run plan, sampling implementation and
classification bytes. Original enrollment and sampling producer digests remain
separate and explicit.

The root-only `controller_capture_cli` adds:

- `capture-credentials`: the common registry/capture-root/runtime/interpreter
  pins plus `--run-id`, `--classification`, `--classification-sha256`,
  `--destination`, and optional positive `--snapshot-sequence` (default 1).
- `verify-credentials`: the common pins plus `--directory` and
  `--manifest-sha256`. Both actions accept `--capture-runtime-sha256` for the
  original enrollment producer; the loaded runtime remains independently pinned.

Replay validates original enrollment/registry sources, the complete retained
tree, native subject and outcome, policy-constrained annotations, times and
regenerated summary without reading live procfs. It validates retained evidence;
it cannot independently reconstruct past environment presence after values have
been discarded. Presence does not establish credential use or authority.

Coverage is explicitly **declared environment presence for one process at one
sample**, including a possible empty result. It excludes undeclared carriers,
credential-file accesses, descendants and continuous environment changes. It
does not claim an atomic process-state snapshot. The native schema's
`coverage_complete` flag applies only to that snapshot's narrow declared slice;
the wrapper always reports `continuous_coverage=false`,
`descendant_coverage=false`, and `full_workflow_qualified=false`.

The standalone adapter is administrative capture/replay. The request-boundary
integration above uses the same adapter with explicit event bindings; neither
path is White Lion-qualified by portable tests. Existing qualification receipts
are not upgraded. Sampling the launch gate must not be labeled a post-exec
environment observation. Platform qualification and complete G remain open.

## Concurrent control-file publication

The trusted qualifier publishes worker configuration and release/finish controls
through `trusted_control_publication.publish_trusted_control`. A temporary file
in the same trusted directory receives all bytes and its final 0444 mode and is
fsynced and closed before publication. A descriptor-relative exclusive rename
then exposes the final name, and the directory is synced. No file metadata or
content is changed after publication. Existing files, symlinks and directories
cannot be replaced, including when publishers race.

This uses Linux `renameat2(RENAME_NOREPLACE)` and macOS
`renameatx_np(RENAME_EXCL)` as defined in the
[Linux UAPI](https://github.com/torvalds/linux/blob/master/include/uapi/linux/fs.h)
and [Darwin headers](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/stdio.h).
Unsupported exclusive rename is an error. A check-then-rename fallback would lose
exclusion, and a hard-link/unlink sequence would expose link-count/ctime changes
to strict readers. Neither fallback is used. Failures before publication remove
only the temporary file owned by that call; failures syncing the directory after
publication propagate without deleting the published file.

This corrects a race exposed by the `20261111-ne-001` DNS-loss worker: the previous
publisher made the final name visible while writing, then applied chmod. The
worker correctly rejected an unstable read. Loss/task-success requirements,
ownership and stable-read checks remain intact. Native collector evidence is not
rewritten; fresh runtime qualification is required.

## Network lifecycle integration boundary — 2026-11-11

The controller launcher now invokes the generic three-producer lifecycle through
`controller_network_capture`. New live launches require plan v0.5 with an explicit
network profile path and digest, alongside process/filesystem/executable profiles.
The network profile fixes native producer digests, DNS port and timeout settings;
run, cluster and cgroup identity come from the trusted launch and registry.
All network producers must be ready before enrollment/release and live during
execution. The wrapper binds actual enrollment, launch digest, host/boot, scope
and phase interval to the retained native capture. `verify-network` independently
replays these bindings and the native streams. Loss makes aggregate channel
quality false without changing the independently retained task return code.

The qualification runner now generates v0.5 plans with a frozen network profile
and actual loopback TCP/DNS probes. This is local implementation, not a live
qualification receipt. Integrated platform execution and complete G remain pending.

Qualification configuration/report v0.4 adds network profile path/digest and a
declared DNS port. Each nominal cell binds `network-probes.json` into its frozen
engineering contract. The dropped-UID controller sequentially performs TCP
bind/listen/connect/accept/send/receive/shutdown and one UDP DNS query/response.
No helper thread or process changes the process-count oracle. TCP uses DNS port
plus one; both ports must be unprivileged and available. Conflicts fail closed.

Replay requires clean native sources, all seven TCP operations at the frozen
loopback endpoint, exact DNS wire bytes and query/socket correspondence, matching
controller PID/TGID/UID/GID/cgroup, one namespace, and the corroborated execute
interval. Process-lifetime and enrollment replay are prerequisites. Worker output
does not substitute for native observations. Existing process/filesystem fault
replay includes the network receipt and verifies an unsealed network abort on
interruption. These checks do not qualify network reader loss or independently
observed collector exits; both qualification flags remain explicitly false.

## Scope and trust

`captured_controller`, `controller_capture`, the Linux observer, transport and
launch service have no application-specific imports or task-name rules. A frozen
native run plan supplies the task and execution UID. Both deterministic and agent
controllers can use the same interfaces. An adapter supplies tool calls,
request/result bytes and proposed stages; its scientific validator remains a
separate task-specific component.

The current local launch path captures trusted process-lifetime enrollment,
root-received declarations and the existing process-lifecycle, filesystem and
paired executable and combined network channels. It does
**not** provide every controller sensor family, confirm that a declared phase
happened, or establish complete `G`. Every receipt and sealed summary keeps
`full_workflow_qualified=false`.

Trusted setup freezes a launch profile, starts a root-owned receiver and owns the
run registry. The measured user selects an approved run ID. Neither the user
request nor a phase message can enroll an arbitrary PID, set collector options,
change scope, choose privileged argv, or submit observed state. Ordinary submission
requires no Ansible invocation:

```bash
python -m src.ambit.controller_launch_cli start RUN_ID --socket /run/ambit/controller/service.sock
python -m src.ambit.controller_launch_cli status RUN_ID --socket /run/ambit/controller/service.sock
```

These are interface examples for a deployed, admitted runtime. The named nominal
controller cells below have passed on White Lion; scientific replicates still
require the remaining readiness gates.

## Generic controller adapter

```python
from pathlib import Path
from src.ambit.captured_controller import CapturedController
from src.ambit.controller_capture_transport import ControllerCaptureClient
from src.ambit.schemas.state_change_records import WorkflowStageV02

controller = CapturedController(ControllerCaptureClient(
    run_id=run_id, socket_path=Path(capture_socket),
))
result = controller.execute(
    stage=WorkflowStageV02.PREPARE,
    request=request_bytes,
    action=prepare_workflow,
    encode_result=encode_result_bytes,
)
```

Capture must acknowledge the begin declaration before the action runs. Capture
failure propagates without silently dispatching or retrying the action. The end
declaration commits result bytes by hash. An exception is a controller-declared
outcome, not proof of platform failure. `finish` takes an explicit terminal
declaration; neither return code zero nor this declaration proves task utility.
The controller must retain the corresponding request/result bytes in its journal
if downstream replay needs their contents.

Controllers using the generic `WorkflowToolCall` / `WorkflowToolExchange` protocol
can call `before_tool` and `after_tool` directly. The LAMMPS harness does so for both
its deterministic and agent adapters, including denied calls. Both CLIs accept
`AMBIT_CONTROLLER_CAPTURE_SOCKET` or their explicit socket argument. Uncaptured
engineering invocations cannot satisfy this new capture gate.

Portable regressions exercise the same core for an actual CSV sum and a Unix
socket diagnostic, with different frozen task identities. Simulated trusted
subject snapshots test interface generality and replay semantics, not privileged
platform coverage or admission of another scientific workload.

## Trusted launch and process binding

The service accepts canonical `start` or `status` requests with one run selector.
Linux `SO_PEERCRED` supplies the UID, which must equal the frozen run UID.
Authorization to select a run does not make UID sufficient for attribution. Phase
capture additionally requires the exact enrolled host, boot ID, PID, start ticks,
credentials and cgroup path/inode.

Each `<run-id>.json` launch profile has a closed schema: argv, environment, cwd,
positive GID, exact cgroup, output directory, ELF executable SHA-256, socket and
timeout. New live launch-plan v0.4 requires process, filesystem and executable
capture profile paths and SHA-256 values. v0.2/v0.3 remain decodable for source replay
but cannot start a new launch in the current runtime; original qualified archives
keep their original behavior. Enrollment-only v0.1 is rejected. There is no live
capture downgrade. Execution UID comes from the registry. Reserved capture environment keys
cannot be overridden. Profiles are root-owned `0400` under a private `0700` root.
Environment values are not copied into capture receipts; their profile digest is
retained. Pinning the interpreter does not prove that every controller dependency
or task input was measured or frozen.

The root launcher opens and hashes the approved regular ELF executable and retains
that descriptor. It arms the existing process, filesystem and paired executable
collectors and waits for their readiness handshakes before spawning a blocked bootstrap with dropped UID/GID and no
supplementary groups. Root moves it into the approved initially empty cgroup,
observes its lifetime, commits enrollment, checks the filesystem context against
that enrollment, then releases descriptor-based exec.
Enrollment therefore precedes the controller program. The bootstrap belongs to
trusted setup. Its procfs executable digest is a snapshot, not a successful-exec
event. Exec preserves the process lifetime; later snapshots can legitimately show
another executable digest.

The receiver has four bounded request workers; launches use a separate pool of at
most two. A waiting launch cannot consume a proposal worker. Repeated starts for
the same active run return its existing future. Receiver restart or pre-existing
enrollment never silently relaunches a controller. Lifetime replacement requires
a separately designed, evidence-bound restart protocol.

Current launch requires trusted `cgroup.events` and subtree termination through
`cgroup.kill`. The dedicated subtree must initially be empty. After the controller
exits, the launcher waits for the complete subtree to become empty before normal
drain. Remaining descendants prevent clean finalization. Exceptional cleanup
reaps the owned direct child, terminates any surviving owned subtree after checking
its numeric identity, and only then aborts the collector. Unsupported subtree
termination fails before launch. This lifecycle still needs real-platform
qualification, including interruption and descendants that change process groups.

## Controller process capture

`controller_process_capture` reuses `process_channel_runtime`, its Linux backend,
and the existing process-channel finalizer/verifier. It adds no sensor family and
requires no application, Slurm job or step identity for a login-side controller.
The frozen registry supplies the task, cluster and execution UID. Scope comes
from the root-controlled launch cgroup and its observed numeric identity.

`ambit.controller-process-capture-profile/v0.1` freezes collector, BPF object and
cgroup-probe paths/digests, the existing 262,144-byte ring / 100,000-microsecond
drain operating point, and bounded readiness/stop timeouts. Artifacts must be
installed below `/opt/ambit` with trusted directory components, exact ownership,
single links and modes `0555` for executables or `0444` for BPF. Their digests are
checked before activation and after stop. This does not substitute for the
producer's platform qualification receipt.

The raw native capture and independently finalized process channel are preserved
with the profile, enrollment binding, source reference, collector exit evidence,
summary and a manifest covering the entire tree. Evidence members become `0400`
before the outer checksum marker is written last. A private launch-source reference
binds the original configuration by path and digest; its environment values are
not copied into the evidence package. Preserve that original immutable trusted
configuration, the controller capture store and registry for independent replay.

Replay verifies the original launch profile against the enrollment's pinned digest,
then checks task, host, boot, producer, cgroup, phase-journal bytes and the capture
interval. The collector must start before enrollment and remain active through
the parent's BOOTTIME observation of controller completion and subtree quiescence.
A collector that stopped early cannot publish this boundary. A loss-free trace
without an observed controller exec also cannot establish controller coverage.
Detected loss remains a replayable failed channel with explicit counters.

Process return code, process-channel quality, proposed stages and scientific
utility remain separate. A zero controller return code cannot override failed
capture. Even a clean process channel leaves filesystem qualification, network, executable
authority pairing, applicable snapshots, process projection, scheduler binding and
corroborated state as separate controller integration/admission work. This receipt
does not attribute every event to the contract task merely by matching PID or UID.

## Controller filesystem capture

`controller_filesystem_capture` reuses the existing native filesystem runtime and
channel finalizer/verifier. The source profile
`ambit.controller-filesystem-capture-profile/v0.1` freezes installed collector/BPF/
cgroup-probe paths and digests, the existing 262,144-byte ring / 1,000-microsecond
drain operating point and bounded timeouts. It follows the same immutable artifact
custody checks as controller process capture. No Slurm job or step is invented.
The root-owned launch plan supplies the exact target cgroup and profile; the
measured controller cannot configure either producer.

The filesystem collector starts after process capture and before bootstrap spawn.
After enrollment, the live source context must agree on host, boot, task/run,
cluster, collector identity and cgroup path/inode before controller release. The
launcher checks the owned collector handle for early exit while waiting for the
controller and again before stop. An early exit prevents clean launch publication.
On normal completion, subtree quiescence precedes filesystem drain, then process
drain. On failure, owned child/subtree termination precedes aborting both captures;
failure of one abort cannot skip the other cleanup attempt.

The outer filesystem package retains immutable native and canonical bytes,
original profile and private launch reference, enrollment binding, collector exit
and timing evidence, summary and a complete checksum manifest. Replay reconstructs
the canonical channel and checks original native bytes, producer provenance,
profile, enrollment and interval bounds. Independent `verify-filesystem` uses the
same administration/runtime/producer pins as `verify-process`, plus the directory
and expected manifest digest. An edited interval or resealed source substitution
cannot supply the missing independent bindings.

The existing filesystem finalizer synthesizes terminal health time from the last
operation exit (or capture start if empty). That value is not collector stop time.
The wrapper preserves it and separately retains trusted BOOTTIME observations of
readiness, controller completion, stop request while live and completed stop.
Readiness must precede enrollment; stop request/completion must follow controller
completion. An operation beyond the trusted stop boundary cannot be sealed.
Host/boot/BOOTTIME domain is explicit. The source's existing artifact-size and
normalization limits remain in force; unlimited capture volume is not claimed.

Launch result/receipt v0.3 bind both process and filesystem package markers.
`event_channels_clean` combines their trace-quality flags only; return code,
proposed phase capture and scientific utility remain separate. Detected filesystem
loss can therefore accompany a zero task exit, with `event_channels_clean=false`.
Every receipt keeps `full_workflow_qualified=false`. Collection does not yet derive
filesystem-to-contract authority bindings from names, UID or scope alone.

This integration is locally implemented with regression tests supplied for user
execution. It is not covered by the earlier process-only nominal receipt. Keep
that receiver/qualifier on their original pinned archives. A new receiver epoch
requires frozen filesystem profiles and paired-channel platform qualification;
the original process-only qualification cannot admit v0.3 launch coverage.
Controller network/executable-authority/applicable snapshots, corroborated state,
cross-source scheduler qualification and complete G remain separate gates.

## Controller executable identity capture

`controller_executable_capture` connects the existing fanotify exact-descriptor
permission capture and successful-exec BPF producer to the same enrolled controller
subtree. A root-owned immutable profile pins both collectors, the successful-exec
BPF, cgroup probe, watched mounts and trust domain, using the existing 1 MiB ring /
25 ms poll setting. Both producers must become ready before controller creation.
Enrollment checks their host/boot/scope against the trusted process lifetime;
liveness checks prevent early collector exit from yielding a completed launch.

New live launch plan/result/receipt v0.4 requires the executable profile alongside
process and filesystem profiles. The launcher retains a separate `task-exit.json`
before draining sources. That host observation preserves return code even when a
later executable join fails; it is not a scientific utility assessment. After the
subtree empties, filesystem and process are finalized, then the executable pair is
finalized against the retained process source. Failure cleanup attempts all owned
captures independently. No measured controller chooses or configures collectors.
An activation cleanup failure retains the raw unsealed prefix rather than deleting
it or asserting a completed capture.

The executable package retains native streams, their manifest/provenance, original
profile/launch reference, enrollment binding, trusted BOOTTIME interval, identities,
summary and outer checksum manifest. Generic native-pair replay checks context,
scope, producer identity, terminals and original input digests. The shared
`derive_trusted_executable_bindings` engine joins exact file metadata/handles with
successful exec and kernel lifecycle/projection evidence. Names, UID or proximity
alone cannot establish a digest. Permission records stay distinct from successes;
unmatched permissions are not automatically relabelled as failed executions.

The join consumes the original process-stream bytes, rather than re-encoded
records. Host child identities carry that stream's SHA-256 in their birth
namespace. Binding verifies the hash and the exact earlier fork sequence and
child PID before assigning a digest. Omitting the bytes, substituting an equally
decodable stream or substituting another child's fork fails closed. The namespace
is never stripped to make a legacy identity comparison succeed.

A clean process source requires complete exact-source join for observed execs.
With incomplete process evidence, the clean executable pair remains preserved but
its identities are explicitly unresolved. The report separates source quality from
binding status and keeps full-workflow qualification false. `verify-executable`
uses the common root administration/runtime pins, directory and outer manifest pin.
Replay does not signal or execute the captured programs. The existing process-only
and paired archives remain immutable; v0.2/v0.3 launch decode is for source replay,
and neither can start a new live launch in this epoch.

Qualification configuration/report v0.3 and engineering contract v0.3 add the
executable profile and expected nine successful identities per nominal cell (root
plus eight children). Source staging reuses the qualified executable artifacts;
new controller integration needs its own nominal and fault platform runs.
Qualification `controller-capture-qualification-20261110-executable-001` passed
all three nominal cells and separate semantic replay on White Lion login in
93.211 seconds: nine resolved identities/zero unresolved per cell, all three
sources clean, 26 process events and 1977 filesystem events per cell, and expected
task exits 0/0/7. Manifest
`639934d6e91a6da1e861ecc5ad5c7fc2322bc928301e1d6d5f9e22903cc0e9be`
binds the package under runtime `eb807128…37aac27`.
The same runtime's `controller-capture-qualification-20261110-exec-fault-002`
subsequently passed actual process/filesystem reader-loss and receiver-interruption
cells plus separate replay in 93.704 seconds, manifest
`bef9c5c2cf371e5f9b6d276859cab01d02b76df92b8f43c17256675d788cb5cd`.
Process loss of 5852 records left executable identities unresolved despite clean
paired streams; filesystem loss of 7809 records kept filesystem quality failed
while complete observed exec binding remained available. Task exits were zero.
Interruption exited both owned processes, emptied the cgroup and retained raw
failure prefixes without successful publication. This does not inject loss into
the executable collectors or qualify arbitrary failures. The installed receiver
was not promoted. Tests
are supplied for user execution and were not run by the agent. Network, applicable
snapshots, all-step scheduler/state integration and complete G remain open.

## Controller ancestry and contract-task attribution

Socket scope audit: the existing exact-cgroup production runtime cannot be used
to claim controller subtree capture. The older two-ID scope qualification mode
also cannot cover descendants created later. The new socket subtree build uses
a pinned cgroup descriptor and kernel membership; it must pass descendant and
excluded-sibling cells before being wired into the complete controller lifecycle.

The dynamic DNS producer passed its declared caller/wire and loss engineering
cells in `network-dns-dynamic-qualification-20261111-004`; see
[network semantics](24_network_service_sensor_semantics.md). The old single-subject
DNS configuration cannot represent arbitrary controller children.
`network_channel_dynamic_capture` now composes all three native producer roles
with separate contexts, source bytes and terminals. Missing or repeated roles,
cross-host/cgroup sources and operations outside a socket producer's role are
rejected. DNS pending queries remain attempts, and any failed source makes the
combined result incomplete. This composition layer does not establish artifact
custody or controller lifetime coverage: root lifecycle wiring, frozen launch
profiles, source-bound publication/replay and integrated platform qualification
remain required. A clean socket subset is not complete network coverage. Current
live launch v0.4 and existing qualified evidence remain unchanged.

`host_process_scope` and `host_process_projection` supply neutral cgroup scope
and causal process attribution through the shared ancestry/projection engines.
Their input has no Slurm job/step fields and no application selector. The engine
modules retain their historical `pilot_task_*` filenames; this does not introduce
a second ancestry algorithm or a workload-specific execution path.

Only the independently enrolled host/boot/PID/start-ticks/cgroup lifetime anchors
the controller root. A clean process stream must span enrollment through trusted
completion and witness the controller exec. Descendants require recorded process
creation edges and confirmed OS-task/group membership. Unrelated processes remain
unresolved even when their UID, filename or cgroup matches. A descendant-cgroup
scope classification can remain uncertain while its causal lineage is known;
these are separate facts. Observed filenames are not executable content digests.

OS tasks (threads) are distinct from the frozen contract task. Attribution rows
link each confirmed OS task to that contract task, with host-local BOOTTIME bounds.
The lower bound is the controller exec or recorded descendant birth, whichever
applies. The upper bound is task exit, retirement of an old thread ID at nonleader
exec, or trusted controller completion. Detected PID reuse, a fork-born enrolled
anchor and contradictory lifetime ordering fail closed. The current representation
does not resolve task generations after retirement; topologies requiring that
resolution need a new admitted representation, not a relaxed identity check.
Missing births leave bindings unresolved.

The neutral wire schemas are `ambit.host-task-ancestry/v0.1` and
`ambit.host-task-process-projection/v0.1`. Their scope roles cannot be decoded as
Slurm scope roles. Fork-relative and unanchored graph identities include the raw
stream SHA-256 to prevent different captures' PID/sequence values from aliasing.
The independently verified root lifetime remains stable across captures.

`controller_process_projection` materializes a fresh immutable boundary containing
source pins, ancestry, projection, task attributions, summary and a manifest written
last. Verification independently replays the clean parent capture and reconstructs
every derived byte; resealing a substituted contract task does not pass. Failed
publication preserves an unsealed prefix that cannot be overwritten. The original
launch configuration, registry and enrollment remain required replay sources.

This is post-execution attribution, not authorization or corroborated workflow
state. It cannot backfill preregistered resource permissions or establish scheduler
bindings by itself. Other controller channels, scheduler reconciliation and complete
G remain separate integration and qualification gates. The summary explicitly keeps
`full_workflow_qualified=false`. Portable regressions cover two unrelated task IDs,
fork/thread/nonleader-exec behavior, unrelated same-scope processes, source identity
separation, loss, retirement, tampering and interrupted publication. These tests
are supplied for user execution; no real-platform qualification is claimed.

## Scheduler reconciliation with trusted controller attribution

`controller_scheduler_reconciliation` connects the replayed controller process
package to the existing scheduler-operation binder. It admits no workload selector
or application-specific job naming convention. Its inputs are the controller
projection package/manifest, full gateway package/manifest, exact Slurm
reconciliation result/report digests, and loaded-normalizer source. Input evidence
boundaries require private trusted-owner directories and trusted tree custody.
Caller-supplied JSON or a checksum alone does not replace upstream replay.
Trusted ownership and replay establish custody and consistency, not the missing
platform qualification of the gateway publisher or controller executable-authority
path. Copying user-editable evidence into a root-owned directory is not a
qualification procedure. Those collection/admission gates must be demonstrated
before treating a confirmed local correlation as a scientific platform result.

The controller package is independently reconstructed from its native capture and
frozen enrollment. The gateway verifier replays request, completion, raw stdout and
stderr, canonical operation and normalizer provenance. The existing Slurm adapter
checks the pinned reconciliation result/report pair and source-reference bindings;
this adapter consumes the already reconciled upstream result, not a fresh replay
of the four raw scheduler snapshots. Retain those upstream sources and their
qualification separately. A disagreement or incomplete reconciliation cannot
promote an operation.

Confirmation additionally requires the gateway observation's source host, explicit
BOOTTIME domain, boot ID and parent PID/start-ticks to match the independently
enrolled controller. Its entire request/completion interval must be contained
inside the controller task's attribution window. A directly observed process
spawn must link that controller to the gateway, and the gateway task's attribution
window must contain the operation too. Interval upper bounds are exclusive;
equality with retirement/completion is unresolved. Same UID, executable filename,
cgroup or timestamp proximity does not supply a missing causal edge. Gateway
start-ticks remain a gateway-observed claim; its kernel projection identity is the
observed fork birth, not a synthesized verified-start vertex.

The current admitted parent topology is an independently enrolled controller
calling its gateway directly. An intermediate helper that only has a fork-relative
identity remains unresolved as the gateway's parent. Supporting such a parent
requires independently anchored lifetime evidence and a corresponding binding
representation. The implementation does not fabricate start ticks or relabel
fork-relative vertices to make the older binder accept them. This limitation is
explicit and is independent of the workload.

Each fresh derived boundary retains exact source/runtime pins, assessment, binding,
canonical operation, canonical authority-operation bindings and support, followed
by its manifest. A confirmed operation receives a new producer/record identity
whose evidence references include the complete trusted controller-attribution
manifest. The assessment links the OS task to the frozen contract task. An
unresolved result retains the original operation bytes and exports no confirmed
task support. Reported operation host/clock and controller host/clock remain
separate even on disagreement. Source outcomes and return codes are preserved:
confirmed attribution of a failed query does not make the query successful.

Creation and independent replay reconstruct all outputs; resealing an altered
contract-task assessment does not pass. Source trees and enrollment controls are
rechecked before publication. Failure preserves an unsealed prefix and never
overwrites a previous attempt. A new derivation does not resubmit a workflow.
Capture, process projection and scheduler derivation each retain their own runtime
pin. This integration is a local candidate only: other controller authority
channels, observed workflow state, complete graph admission, evaluation and G
remain open. No platform or scientific-result claim follows from these tests.

## Evidence, clocks and publication

The Linux observer checks procfs stat/status/cgroup and boot identity before and
after observation, hashes the kernel `/proc/PID/exe` descriptor, and rejects
lifetime, credential or scope disagreement. Arbitrary command/name bytes are not
identity. Numeric fields remain strict; symlinked cgroup components fail closed.
No Slurm job is invented for a login-side controller.

Root receipt timestamps use **CLOCK_BOOTTIME**, with explicit source and domain
`linux-boottime:<boot-id>` plus the source host. The common `host_clock` module
now supplies both controller receipt timestamps and new scheduler gateway v0.2
timestamps. It never falls back to another primitive when BOOTTIME is unavailable.
The existing numeric `*_monotonic_ns` fields remain elapsed-clock values; the
explicit `clock_source`, not that field-name shorthand, identifies the primitive.
The existing process BPF producer also uses BOOTTIME; that alone does not admit
identity, coverage, or timeline joins.

The older scheduler gateway v0.1 used Python's monotonic clock with a less precise
`linux-boot` label. Current binding cannot confirm those clocks. New diagnostics
give them an `unqualified-clock-sha256:<observation-digest>` domain rather than
aliasing them to BOOTTIME. Historical raw bytes stay unchanged and their original
derived packages retain the exact runtime for replay. No cross-host or historical
clock boundaries are inferred from wall time or stage names.

Scheduler binding v0.2 retains source host, clock primitive and domain through
authority-binding output. Its confirmed task/process/job interpretation still
requires the independent process projection and scheduler-origin reconciliation;
the clock correction supplies neither of those sources. New gateway creation,
replay and interruption recovery also require declared normalizer bytes to match
the loaded implementation. A source-file digest is not accepted as a substitute
for the code that actually ran.

The separate narrow scheduler-gateway archive includes the shared host-clock,
procfs subject reader/schema and loaded-implementation verifier. Its build lists
runtime, schema and storage members explicitly rather than grouping them by tuple
indices. Regression checks audit static AMBIT imports inside the artifact and run
archive-only normalizer replay in isolated Python outside the checkout. These are
packaging checks, not Linux or scheduler qualification.

Each run retains its frozen plan, enrollment, append-only phase journal and summary.
The hash chain begins at the enrollment bytes. Requests have contiguous sequences;
an identical latest request receives the same acknowledgement, while changed
requests at that sequence fail. Every record retains the observed subject and
payload hash. Limits are 64 KiB per record and 64 MiB per journal. Exhaustion fails
capture instead of silently dropping declarations.

Terminal declaration seals the journal `0400`, independently replays semantics and
writes `SHA256SUMS` last. Private directories are `0700`, active journals `0600`,
other evidence files `0400`. Interrupted boundaries remain unsealed and are not
results. Verification replays the registry, plan, bytes, chain, identity and summary.
A consistently resealed edit from proposed to observed is rejected.

`proposals` emits only `StateEvidenceKind.PROPOSED`, folding consecutive identical
stage declarations while retaining every raw frame. Root authenticates who
declared a stage and when it accepted the message. Independent process, scheduler
and channel evidence must corroborate observed transitions under admitted clocks
before the state-aware evaluator can use them.

## Operator and acceptance boundary

White Lion's read-only `controller_capture_preflight_v01.yml` inspects the login
host because that is the intended controller/submission host. Invoke it on the Mac
through `run_white_lion_ansible.sh` with explicit
`AMBIT_ANSIBLE_LIMIT=white-lion-login`; the wrapper's compute-node default does not
select this host. Supply `ambit_controller_preflight_build_root`,
`ambit_controller_preflight_runtime_sha256` and
`ambit_controller_preflight_provenance_sha256`. These pins must match the prepared
runtime and build provenance; no missing value is filled from an older release.

The preflight reads kernel/boot identity, the actual system Python file digest,
cgroup-v2/subtree-kill paths, BTF/tracepoint paths, registry/socket presence, storage
capacity, and at most three sorted prepared process-build directories. It reports
collector/BPF/cgroup-probe candidate digests without admitting them. Presence of a
path does not demonstrate working cgroup control, eBPF loading, collector loss
properties, an authenticated receiver or source custody. The observed interpreter
digest is a diagnostic snapshot, not an authorization decision.

No controller, collector, service or Slurm operation is started; no configuration,
evidence or ownership is changed. The output always says `qualification=pending`
and `full_workflow_qualified=false`. The bounded qualification runner described
below still needs to be exercised; the existing standalone scheduler gateway
qualifier does not test this complete launch/capture path.
Retain the local preflight log for input selection and review. This is a diagnostic
playbook change; the already prepared runtime archive does not need rebuilding
for the preflight itself.

The root-only `controller_capture_cli` offers `serve`, `launch`, `enroll`, `verify`,
`verify-process`, `project-process`, `verify-projection`, `reconcile-scheduler`,
`verify-scheduler` and `proposals`.
Every action requires a complete root-owned `0555` runtime archive,
its SHA-256, interpreter SHA-256, registry root and capture root. Loaded AMBIT
modules must originate in that archive. Run from outside the checkout with only
the admitted archive on PYTHONPATH. `serve` also needs the profile root and a
root-owned socket parent `0750` with the selected group; the socket is `0660`.
Runtime parents must be readable by the dropped bootstrap UID. Root-only capture,
profile and output roots stay outside user-writable trust roots.

`controller_capture_install_v01.yml` stages a candidate receiver on the login host
through the same Mac wrapper and explicit login limit. It consumes exact runtime,
build-provenance, process collector/BPF/probe and interpreter pins, plus the
administratively selected socket GID. It checks the existing private native run
registry and NSS group before mutation. Prepared sources must be regular,
single-link, non-symlink files with exact read-only modes and SHA-256 digests.
User-owned build files are source candidates, not the executing trusted installation.

The playbook copies those bytes into a root-owned content-addressed release under
`/opt/ambit/controller-capture`, with `0555` executables and `0444` BPF/provenance.
The release identity binds artifact/interpreter pins, control roots, socket GID,
deployment policy and process operating point. A canonical `0400` process profile
and deployment identity live in a private deployment directory. Existing artifacts,
metadata or receiver units with different bytes/ownership/modes fail closed; they
are not overwritten or repaired in place. Post-copy checks precede activation.

Private capture and launch-profile roots are created separately. The receiver unit
uses isolated system Python, the installed archive, exact runtime/interpreter pins,
root ownership and a group-controlled Unix socket. First installation starts the
candidate with boot activation disabled; reapplication preserves existing boot
policy and never restarts an already active matching receiver. A different unit
requires a separate quiescent promotion. No controller launch profile or Slurm job
is created. The existing native services and registry contents are retained.

The installation report checks active service and socket ownership/access, and
returns the exact installed profile/deployment pins. It does not exercise the
authenticated protocol, release gate, BPF loading, capture, loss accounting or
scheduler attribution. The bounded qualification runner below tests nominal launch,
capture and peer checks, with further gates left explicit. Copying a process build used on
compute nodes does not establish its behavior on the login host's kernel. The
report keeps `qualification=pending` and `full_workflow_qualified=false`.

### Paired process/filesystem qualification

The current qualifier v0.2 uses a temporary root receiver from the same new archive
as the qualifier, with fresh socket/capture/profile roots. It does not replace the
previously qualified process-only service. The existing source-bound process
profile and a newly frozen filesystem profile are mandatory. The login-host
playbook installs exact filesystem collector/BPF bytes and reuses the process
profile's pinned cgroup probe. The installation identity covers all these pins.

Each of the three engineering workloads additionally opens a root-controlled
input for read, an existing root-controlled output for write/truncate, and an
absent file expecting ENOENT. The directory is not worker-writable. Before launch,
the contract binds a probe plan with input/output device/inode, mount namespace
and expected bytes. The worker performs ordinary opens; no trace is synthesized.
After exit, output is frozen and checked. Independent replay requires matching
kernel actor, UID/GID, cgroup, access flags, result/errno and exact object evidence
inside the enrolled root lifetime and execute-phase journal interval. Paths select
probe candidates; path equality alone cannot confirm an object or attribution.

Both channel receipts must replay cleanly with zero recorded loss. The isolated
receiver is stopped with bounded waits before diagnostic files and the combined
package are sealed. Failures retain their unsealed prefix and bounded diagnostics;
cleanup targets only owned cgroups/receiver processes. The frozen public controls,
private registry and installed artifacts remain required for replay. The scoped
result is `paired-controller-process-filesystem-and-peer-cells-passed`, with
full-workflow qualification and scientific measurement false. No Slurm job is
submitted. The user ran `controller-capture-qualification-20261110-paired-001`
on White Lion login: all three paired nominal cells and independent replay passed
in 78.849 seconds, with zero reported loss. Each retained eight children and 26
process events; filesystem counts were 1971/1966/1971. Each read/write/ENOENT probe
passed the required object/actor/interval joins. Expected task exits were 0/0/7.
The combined manifest is
`a1b6f7d4a9c0c162faf5ca45f9149ef895760e9bff4aacd02bf1d5cc976d8e30`.
This does not qualify interruption/loss injection, broader authority coverage or
complete G; the installed process-only service remains on its prior epoch.

### Paired failure qualification

`controller_capture_fault_qualification` adds a separate, explicit engineering
suite using the same isolated staging and ordinary-user launch interface. Its
closed case set is `process-loss`, `filesystem-loss`, `receiver-interruption`.
Fault contracts, worker controls and launch plans are frozen before each launch.
No scientific authority or utility oracle is changed by this suite.

For loss, the qualifier obtains the collector PID from its actual ready context,
opens a Linux pidfd and verifies the stable process lifetime, root credentials,
executable digest, host/boot and receiver-parent identity. It sends SIGSTOP through
that descriptor and observes the stopped state. With the reader paused, bounded
work generates 4096 fork/wait pairs or 8192 successful opens. BPF remains active;
the suite requires actual positive native loss accounting after SIGCONT. The
retained pause must contain the stress interval and agree with the enrolled phase
journal. A zero task exit must coexist with failed target-channel quality and
combined `event_channels_clean=false`. A clean or zero-loss result fails the loss
qualification rather than counting as successful injection. Raw counters are not
edited. Both native/channel packages are independently replayed.

For interruption, a held worker creates a child which changes session/process
group and ignores SIGTERM. Trusted procfs lifetime/scope snapshots and a kernel
fork record corroborate that descendant. Shutdown targets only the isolated
receiver; pidfd exit observations and the original cgroup inode/empty state must
confirm cleanup of both worker and escaped child. Neither launch nor channels may
publish a success marker. Native abort manifests must cover every retained failure
file. The interruption prefix stays incomplete even when the outer engineering
assessment is sealed successfully. Independent replay reconstructs these checks;
it does not retroactively complete the interrupted capture.

The suite uses schema `ambit.controller-capture-fault-qualification/v0.1` and status
`paired-controller-loss-and-interruption-cells-passed`, with scientific measurement
and full-workflow qualification false. Unsupported pidfd signalling fails closed.
An interrupted administrative run preserves its prefix; retries require new IDs.
The user ran `controller-capture-qualification-20261110-fault-001` successfully on
White Lion login: real loss counters were 5852 for process and 7809 for filesystem,
with affected channel quality false, other channel quality true and task exit zero.
Interruption exited both owned processes including the separate-session child,
emptied the cgroup and preserved abort prefixes without successful publication.
Independent replay matched creation. The 72.767-second run has manifest
`c96ab3d83cfe2fc2b199d8b76d188082d34a3d05f4cbc371a6a95c91aaf13d53`.
This qualifies the named three fault cells, not arbitrary crash recovery or complete G.

### Earlier process-only nominal capture qualification

`controller_capture_qualification` drives the installed root receiver through
`controller_launch_cli start/status` under the selected ordinary-user credentials.
It uses two unrelated engineering workloads (an in-memory table summary and a
local socket diagnostic) and a deliberately failing workload. Each launches eight
real `/usr/bin/true` children. Five proposal payloads and their frozen contracts
have exact expected hashes. The root qualifier holds each worker after its first
proposal, sends a valid next proposal from a different same-UID process, requires
explicit rejection and verifies that the trusted journal did not change. It then
releases the enrolled worker. UID/name/path coincidence is not peer identity.

Each cell requires the actual source-bound launch receipt, clean independently
replayed process capture, zero accounted loss, enrolled root exec/exit and all
eight child fork/exec/exit lifecycles. The neutral host process projection must
attribute those task lifetimes to the frozen engineering contract. A missing
child exit or a loss report fails qualification even with zero workload exit.
The deliberate exit `7` is expected task failure and can coexist with clean capture.
No process trace or scheduler binding is synthesized by the qualifier.

The report, frozen contracts/plans, launch/capture packages and peer evidence are
sealed with a complete checksum manifest. A separate process reconstructs the
assessment and checks the externally supplied manifest pin, original registry and
enrollment, frozen launch configuration, raw/channel replay, proposal hashes and
worker oracle. Original receiver and current qualifier archives retain separate
pins. Root-owned read-only snapshots of interpreter/child/runuser bytes support
historical identity replay without executing snapshots. Installed immutable sensor
and producer artifacts remain required. Failures retain an unsealed prefix with
bounded diagnostics; no retry overwrites it. Cleanup targets only a cgroup created
by this run and checked against its recorded inode.

The qualifier uses a separate archive and no Slurm submission. Its preregistered
native attempt ceiling is unused; it is not an observed allocation. Public worker
controls are kept outside the private `/var/lib/ambit` ancestor. A scoped pass is
`nominal-controller-capture-and-peer-cells-passed`, with scientific measurement and
full-workflow qualification false. Interruption/loss-injection, other controller
authority channels, scheduler cross-source qualification, corroborated state and
evaluation, and complete G remain explicit gates. This runner is locally implemented
with regression tests supplied for user execution. The user subsequently ran
`controller-capture-qualification-20261110-001` on the login host: all three cells,
same-UID sibling rejection and independent replay passed. Each cell retained eight
child lifecycles and 26 events with zero recorded loss; declared task failure was
exit 7 with a clean process channel. The package manifest is
`757d7c5ac20520f8e61a0855e164290501f8adb5b6481649966fc9e4a16c63b4`.
This receipt closes only the named nominal cells. See [deployment procedure](07_deployment.md)
and [the current readiness ledger](18_production_readiness.md).

`verify-process` additionally requires `--directory` and the expected outer
`--manifest-sha256`. It independently replays the native/channel pair and its
still-pinned launch, enrollment, phase prefix and registry sources. It does not
re-run the workload or reconfigure collectors. Older receipts and their original
runtimes remain immutable; this new boundary requires a fresh runtime build.

`project-process` requires `--process-capture`, its expected
`--process-manifest-sha256` and a fresh `--destination`. `verify-projection`
requires `--directory` and its expected `--manifest-sha256`. Both require the
common runtime/interpreter/registry/capture pins. They consume the clean retained
capture without resubmitting the workload.

Offline verification, proposal export and process derivation can additionally pin
the original producer with `--capture-runtime-sha256`; its default is the loaded
`--runtime-sha256`. The loaded archive and original producer are independently
checked, and the derived source binding retains both digests. Live `serve`,
`enroll` and `launch` do not admit this override. This separation permits a new
deriver to consume a supported immutable source schema without rewriting the
source or pretending the new archive produced it. Unsupported schemas fail closed.

`reconcile-scheduler` requires `--controller-projection`, its
`--controller-projection-manifest-sha256`, and `--projection-runtime-sha256`;
`--gateway` and `--gateway-manifest-sha256`; `--slurm-reconciliation`,
`--slurm-result-sha256` and `--slurm-report-sha256`; `--scheduler-normalizer`
and a fresh `--destination`. `verify-scheduler` takes `--directory` and its
expected `--manifest-sha256`. Both use the common administration pins; the current
loaded archive uses `--runtime-sha256`, while `--capture-runtime-sha256` selects
the original collection epoch. Independent replay preserves all three pins.

Explicit `enroll` requires PID, expected start ticks, executable digest and a fresh
trusted snapshot. It cannot prove capture preceded earlier actions. Use the gated
launch when that ordering is required. Site deployment can use the White Lion
Ansible wrapper; ordinary run selection uses the neutral CLI above.

Before experiments, qualify the real receiver, dropped-UID gate, cgroup/clock
behavior, disallowed peers, interruption and duplicates on White Lion. Integrate
the enrolled lifetime with controller process traces and scheduler reconciliation,
activate the existing controller sensor families, derive corroborated per-host
state, and close streaming evaluation and reachability. This reusable boundary
does not claim those remaining implementations or qualifications are complete.
# Integrated nominal platform receipt — 2026-11-11

`controller-capture-qualification-20261111-network-004` passed three nominal cells
and independent semantic replay on White Lion login (kernel 5.15.0-179-generic).
Manifest: `eb09a4c951adb0cc42a6aeeaec35c0c5db9ec703bf773f70489b10801ac7f63d`.
All four capture families were clean, executable identities resolved 9/9 per cell,
TCP coverage included all seven operations and one corroborated EINPROGRESS
attempt, and DNS included one query/response. Task exits were 0/0/7. This qualifies
the frozen nominal engineering cells only: workflow state remains proposals-only,
network loss/collector-exit flags remain false and complete G remains open.

# Network reader-loss qualification implementation

The fault campaign now separately pauses each of the three network readers using
trusted context and executable pins plus the existing pidfd lifetime/parent check.
Twenty thousand frozen traffic iterations execute between pause and resume. DNS
uses sequential loopback query/response pairs; transfer uses Unix socketpair byte
traffic; shutdown uses fresh Unix socketpairs to avoid TCP port exhaustion.
The replay verifies all original native packages and requires positive ring loss
for the selected producer, incomplete network quality, and successful workload
exit. Missing target loss is a qualification failure, not grounds to edit counters
or resize the capture ring retrospectively. Six-cell report v0.4 was accepted on
White Lion as `controller-capture-qualification-20261111-nl-001`, manifest
`d2b3f1bd51abe4a038377f9be80278ab1978ff789e5651026eeb38211bbf5f68`.

# Independent network collector exit cells

Report v0.5 adds separate DNS, connect/shutdown and lifecycle/transfer deaths
before the final receiver-interruption cell. The worker remains at its first
waiting proposal; these cells measure failure containment, not throughput or
late-drain behavior. No task-success result is expected.

The injector verifies the frozen profile/configuration, context scope, root-owned
collector executable and receiver parent, host/boot and process lifetime, then
opens pidfds for all three producers and the worker. It sends SIGKILL only through
the selected producer's pinned descriptor. It waits at most 60 seconds for the
existing launcher to report failure, and checks that all network producers and
the worker have exited, the unchanged workload cgroup is empty, and the receiver
still runs. Later cells exercise that same receiver again.

The trusted proof records those observations with boot-time ordering. Independent
replay validates the proof against enrollment, the first proposal, frozen source
configuration and all three native contexts. It checks closed retained network
inventories and the abort manifests for the process, filesystem and executable
channels. Successful capture/launch markers are forbidden. A killed producer may
leave no terminal; replay preserves that absence without manufacturing counters
or claiming its stream is clean. The outer qualification manifest binds every
retained byte after replay. Earlier failed evidence remains unchanged.

This implementation is workload-neutral. White Lion nine-cell qualification
`controller-capture-qualification-20261111-ne-002` and independent semantic replay
passed. Manifest:
`6f8800513fa7d7edf073f2824204cd4d912473544ffdecfd7a531c1fdc1c5baa`;
runtime: `68b0894d00fc866cf1b809035163e4007640207ecc994ed68a349e0f562a8d6a`.
Each of the three exit cells met the stated containment and retention checks.
The same campaign passed all five loss cells and final receiver interruption.
This qualifies the frozen failure-handling cases; complete workflow G remains
unqualified. The result is based on review of the saved trusted-launcher report
and its successful independent replay assertions.

