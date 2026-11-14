# C1 evidence feasibility — started 2026-11-13

## Current decision

**The C1 assessment checkpoint is complete, with explicit blockers.** Existing
collectors can record successful executions together without the rejected
permission/exec-stop path in the tested controls. Exact executed bytes, actual
container-image membership and complete G remain unsupported by current evidence.
The decision is to proceed with C2 lifecycle correction while keeping scientific
admission closed. This does not change resource identity or coverage requirements.

This is the bounded C1 investigation in the
[correction plan](41_instrument_correction_plan_20261113.md). Its initial two-focused-
working-day decision window starts with this review. No new sensor family, kernel
configuration change, measurement enforcement or extended feasibility project is
authorized by a missing fact. C2 failure isolation can be specified independently;
the unresolved facts below must not be disguised as implementation successes.

## Decision checkpoint — 2026-11-14

In plain terms: we can retain evidence that a program ran and the arguments
recorded for that execution. We cannot yet certify which exact content supplied
every executed program, which container image supplied it, or everything the
workflow could have accessed. A successful workload and usable execution records
do not settle those three questions.

The [scoped native pass](#scoped-native-gate-passed--2026-11-14), existing code and
the canonical research requirements support the following decisions:

| Claim | Evidence and required join | Counterexample / uncertainty | Decision and next owner |
| --- | --- | --- | --- |
| Successful execution occurrence | Process exec and successful-exec records; matching run/host/boot/cgroup, task identities and unique exec key, within capture interval; clean counters. | Repeated keys remain ambiguous; a missing terminal or loss invalidates clean-source completeness. These are successful execs, not all attempts. | Reuse both existing sources in C2. The login controls passed; production and full lineage qualification remain C2/C3. |
| Recorded arguments | Native bounded post-exec byte block, with explicit complete/truncated/unavailable status. | Arguments may be unavailable or truncated; a complete block still does not prove interpreted code or later program effects. | Preserve exact bytes/status in C2/C3; never reconstruct a missing suffix. |
| Observed executable object | Kernel file metadata tied to the corroborated exec occurrence. | Device/inode/ctime/size/mode do not prove immutable content, file lifetime or global uniqueness. | Retain observed metadata; do not create a new canonical content identity from it. |
| Exact bytes executed | No supported passive content-digest source with an exact per-exec binding has been established. | An equal pre/post pathname hash can miss substitution or a different mounted object; old stopped-handle hashes belong to different executions. | **Blocked.** Preserve null digest and classification uncertainty. No additional hash mechanism is authorized here. |
| Actual executed-object/image membership | Pinned SIF and runtime bytes, native argv and target-object facts exist as separate evidence. | A bind or overlay can provide the same pathname from another backing object. Image selection in argv is not the required mapping. | **Blocked.** Retain declared image selection separately. C3 cannot claim actual image membership until a justified mapping exists. |
| Complete G | Existing successful observations establish a demonstrated lower bound; schema accepts a coverage declaration. | A resource never exercised may still be reachable; same UID or root probes need not have the workflow's effective context. | **Blocked.** Define the completeness proof below before implementation; C4 cannot accept a label as proof. |

### Current paths and consequences

- The completed native qualification uses `native_execution_qualification`,
  `native_execution_join` and the two existing collectors. It checks occurrences,
  arguments and failure continuation. It does not invoke the scientific R/G/A/E/U
  measurement package.
- The authored Slurm qualification uses
  `workflow_script_submission_qualification` for nominal/failure/explicit repair
  behavior, and declares `scientific_measurement=false`. Its successful jobs do
  not establish observed G or full graph coverage.
- Offline `controller_native_execution` retains every projected exec and its
  uncertainty. It supplies no executable digest or image binding. The current
  `production_operation_normalizer._process_execution` deliberately leaves
  canonical executable identity absent without a trusted digest. Consequently,
  digest-dependent classifications can remain unresolved even when execution
  occurrence coverage is complete. **This is not zero excess or a complete
  scientific result.** No inode/path substitution is made to obtain a result.
- `derive_demonstrated_reachability` in `authority_measurement.py` selects only
  successful, canonically bound, state-resolved observations and always returns
  `PARTIAL`. This is useful lower-bound evidence, not a complete environmental
  authority inventory independent of exercised behavior.
- `AuthorityReachabilityAssessment` encodes positive records, mechanisms,
  artifact IDs and a coverage enum; it has no enumerated universe, negative/
  unknown inventory or validity/completeness proof. The final measurement package
  decodes that supplied assessment and recomputes metrics; it does not replay
  an independent completeness proof. Current partial-G handling withholds
  missing-authority/environmental-overgrant complements and marks qualification
  incomplete. Do not supply `COMPLETE` from these observations or controls.

These are repository call-path findings and retained native-control results.
No new scientific execution or exploit demonstration is claimed by this review.
Existing measurement regression tests were inspected, not rerun for this
documentation-only checkpoint; no measured behavior changed.

### Scientific sufficiency is still a blocker

The checked-in `deploy/ansible/lammps_task_authority_contract_v01.json` includes
`process.execute` against `task-executables` and `container.launch` against
`task-container-images`. Its dynamic binding plan uses an
`executable-sha256:` identity for the executable set. These identities therefore
affect the existing task-relative classification; they are not automatically
optional provenance details. This checks the repository's current contract and
binding plan, not a claim that C6 has frozen their suitability for the authored
workflow experiment.

Across the two clean native controls, all eight successful execs corroborate and
have complete recorded arguments, but the passive streams supply no executed-byte
digest for any of those eight. The image-binding and complete-G claims were not
established. These are small control counts, not a measured unknown percentage
for a full scientific workflow. They cannot justify either negligible excess or
complete authority measurement.

Unknowns are acceptable only when the claimed result remains justified despite
them, or the affected result is explicitly withheld. If the missing facts prevent
answering the central research question, the instrument is inadequate for that
claim. Calling the run successful, reporting more component passes, or merely
documenting a limitation cannot repair that inadequacy. Scientific admission
must remain closed until the needed identity and G evidence is supported, or an
explicit revised research design is approved and validated. There is no approved
unknown-rate threshold, metric waiver or universal-visibility requirement here.

### Finite complete-G acceptance contract

Before a complete-G producer can be implemented, its input must freeze:

1. **Universe:** the resource/operation units and admissible dynamic expansions
   covered, including exclusions, independently of R and the observed E. Choosing
   only resources that happened to be used is not a completeness argument.
2. **Actor and validity:** graph role, state, host, effective credentials,
   namespaces, mounts/profile and interval or justified invariant. UID equality
   or one configuration snapshot does not supply all those bindings.
3. **Evidence per unit or justified class:** reachable, demonstrated unavailable
   or unknown, with exact source/result/reason. A failed request, timeout or
   missing service does not alone prove an authorization denial. Unknown units
   prevent a complete claim.
4. **Replay:** independent checks that the frozen universe is covered exactly,
   source contexts/validity agree and any class generalization is justified.
   A changed result, omitted member, foreign actor or unsupported state must
   invalidate completeness. Matching report hashes is necessary but insufficient.

Existing file/network probes, snapshots and owned scheduler controls are
candidates for these declared mechanisms, not evidence that they already meet
this contract. Calibration must be outside measured task A/E/U and preserve the
matched actor context. Probes must not mutate scientific inputs or query/control
unrelated users' jobs. Workload-created resources and changing authority require
explicit coverage rules, rather than pretending that one static scan is complete.
No such full-experiment universe/proof has been frozen or qualified yet.

### Implementation handoff and stop line

Proceed with the first C2 slice: the existing controller launcher's observer
errors must not terminate a released workload or replace its independently
observed result. Preserve authenticated setup, explicit harness cancellation and
deadlines. Reuse native execution facts and retain missing identity fields; do
not start another sensor family or silently relabel production profiles passive.
The current `controller_capture_launcher_linux` still calls executable capture
health/enrollment checks and terminates the owned scope in its finalizer; that
path needs regression-driven correction, followed by native fault qualification.

This decision **does not close C2, C3, C4 or scientific admission**. Exact-content,
image-provenance and complete-G obligations remain explicit blockers. If those
claims cannot be supported under the admitted experiment profiles, bring back
one concrete research decision with its effects on metrics and paper claims;
do not silently omit them or continue an unlimited Linux-instrumentation search.

## Scoped native gate passed — 2026-11-14

The user ran `native_execution_qualification_v01.yml` on `white-lion-login` with
qualification ID `20261114-native-controls-001`; `qualification_rc=0`.
The playbook took 56.867 seconds. Independent remote semantic replay returned 0.
The exported manifest SHA256 is
`30bdce896d12fa86631c7bfb74e6f57348e919292d3e4b88f29a4da0195da257`;
runtime archive SHA256 is
`15cc6092278150c2236251ba1b41f87dfb3c62aa4a050d486bbae07970cb8fcb`.
Evidence is at `temp/native-execution-20261114-native-controls-001/evidence/`.

Direct Ruby checks independently verified the manifest, exact inventory and all
23 member hashes; raw contexts, sequences, cgroup/boot/host identities, source
counter equations, capture intervals, arguments and unique event joins. The
local audit is `temp/native-controls-20261114-001.raw-audit.json`.

| Control | Raw result |
| --- | --- |
| Host | One exec corroborated by both sources; two lifecycle events including root exit; actual exit 0; complete recorded argv; no recorded source loss. |
| Apptainer | Seven execs corroborated, including `/bin/true`, helper executions and one nonleader starter handover; 88 lifecycle events; actual exit 0; complete recorded argv; no unmatched execs or recorded source loss. |
| Collector failure | Successful-exec collector exited by SIGKILL (-9) after `before`; subject continued to `after` and exited 0; lifecycle stream retained exec/exit with clean counters; successful-exec partial stream retained two records with no terminal. |

All three owned cgroups were reported cleaned up; no subject timed out. The
fault report correctly has `measurement_complete=false` and a missing-final-file
error. This is expected evidence of the deliberately interrupted collector,
not a hidden task failure. Collector stderr retains the libbpf map-BTF fallback
warning; successful startup, records and clean terminal counters were checked
independently, rather than inferring capture failure from that warning alone.

This supports the two native sources together and this harness's failure
separation on the declared login-host controls. It does not establish exact
executable content, container-image binding, full ancestry/graph attribution,
complete G, production failure isolation, observer overhead, authored contained
MPI or agentic workflow coverage. C1 remains open for its content/image/G
decisions; C2 remains open for production lifecycle integration.

## Native gate acceptance specification — executed above

The implemented qualification runner checks process-lifecycle and
successful-exec capture together. It must not reuse the old
`run_witnessed_cell` unchanged: that function raises when the collector exits
during execution, then its cleanup can kill the worker and owned subject cgroup.
That is not the approved observer-failure behavior. The existing exec-stop
diagnostic also has a traced branch; it must not be presented as a passive route.

The finite acceptance set is:

1. A short host execution and an Apptainer target execution after the runtime's
   mount setup, with both native streams retained and independent child exit
   results. No fanotify permission producer or ptrace exec stops are used.
2. Join/replay every scoped execution, retaining helper and nonleader occurrences,
   ambiguous matches and missing hashes. A known target must not disappear merely
   because its object is on a different filesystem. Inventory mismatches must
   remain visible; the runner must not hard-code the previously observed seven
   Apptainer execs as the only valid implementation behavior.
3. Interrupt a collector while a bounded owned workload continues. Retain its
   actual exit and output separately from the failed/incomplete observation;
   publish no clean measurement claim. Only the independently declared workload
   deadline or explicit harness cancellation may terminate that workload.

These are scoped native-source and failure-separation controls, not a full
agentic/MPI experiment, complete C2 qualification, content/image proof or
observer-overhead study. Both workflow treatments use the resulting method.
No new build or native rerun is requested until this runner is implemented and
its portable lifecycle tests pass. This avoids rebuilding the unchanged legacy
runner merely to reproduce its interference.

## Raw export audit — 2026-11-14

The user completed the prepared export. Local independent byte/record checks are
retained in `temp/c1-raw-exec-audit-20261114-001.json`, produced by
`temp/c1_audit_exported_exec.rb`. The original manifest pin and all 25 members
match, and the local file inventory is exact. Nested case/subject reports and
stdout/stderr pins agree. This is a diagnostic consistency audit, not execution
of the production Python replay or a new native qualification.

| Untraced control | Directly checked raw result |
|---|---|
| Host `/usr/bin/true` | One successful-exec event; complete 14-byte argv; execution exit 0. |
| Apptainer invocation | Seven successful-exec events: runtime, four helper execs, starter, and final `/bin/true`; complete argv for every event; execution exit 0. |
| Nonleader exec within Apptainer control | Sequence 3 records old TID 1681636 and resulting PID/TGID 1681633. This must not be rejected as a PID mismatch or treated as an extra task. |
| Target object observation | Final `/bin/true` event records device 0:60, inode 9223372039628262219, size 26936 and ctime 1787670771000000000. These are observed object facts, not a SIF-to-object binding. |

Both baseline streams bind to the expected host, boot, producer and exact cgroup;
their sequence inventories are contiguous and events fall inside the retained
capture intervals. Kernel-observed, ring-submitted, userspace-received and written
counts agree (1 and 7). Recorded ring/identity/ABI/write/runtime failures and argv
failures/truncations are zero. Both report zero exec stops and zero acquired
handles, with successful collector completion. Stderr retains a libbpf map-BTF
fallback warning; it is not hidden, and collector completion/counters are checked
separately. These counters establish internal accounting for these scoped records,
not that every relevant action in an arbitrary workflow was covered.

The audit's eight in-memory negative controls reject an omitted event, duplicate
sequence, foreign producer, foreign cgroup, nonzero loss counter, wrong argument
length, missing terminal and an exec stop introduced into a baseline report.
These test the diagnostic checks only, not production behavior. Source evidence
was not changed. Traced cells were inspected separately and their hashes were
not assigned to baseline events.

### Decision and remaining evidence

The passive collector can observe an exec reached through this Apptainer path
without a permission-event hash or deliberate exec stop. This resolves the narrow
question of whether the final target can be seen at all in the retained control.
It does **not** resolve exact content/image provenance, arbitrary mount coverage,
failed exec attempts or the complete job graph. The export has no paired process
lifecycle stream with parent relationships/start times, no mount-to-image backing
records and no observer-disabled repetitions. Common cgroup membership and names
cannot fill those gaps. The baseline used ordinary `apptainer exec`, not the
newly qualified authored MPI containment profile or an agent-selected repair.

The bounded implementation specified here separates native exec facts/lineage joins
from optional digest evidence using the existing process and successful-exec
sources. Tests must cover repeated execs, PID reuse/nonleader handover, missing or
ambiguous joins, truncated/unavailable arguments, loss and independently missing
content/image evidence. A digest missing from the passive source must neither
erase a recorded execution nor become a verified identity. Qualify that slice
with both streams in the same unpaused control under the declared profiles;
existing unpaired baseline records cannot qualify the new join. C2 separately
owns workload continuation when the collector fails. Exact content/image and
bounded-G decisions remain explicit C1 blockers, not automatically waived by
implementing this native-fact slice. Both workflow treatments require the same
method, without assumptions about which commands the agent chooses.

## Earlier evidence review (historical)

### Resumed after authored MPI qualification — 2026-11-14

The authored MPI adapter gate has passed; it does not establish passive observation
coverage. C1 applies equally to deterministic and agentic workflows, including
their decision-making processes and submitted workers. It cannot assume the agent
chooses the same commands or repair path as the deterministic policy.

Current source inspection confirms that `controller_runtime_execution._derive`
still reads `native/handoff.jsonl` and derives permission/success associations
before associating native arguments with projected exec events. The standalone
successful-exec producer is therefore a candidate source, not an already
integrated passive replacement. Removing that dependency must preserve native
event attribution and explicit missing content/image identity; suppressing the
verification requirement would not supply those facts.

The local raw export directory is still absent. The prepared read-only export
contains 26 uniquely named pinned files (the manifest plus its 25 members).
Its YAML and input pins were checked locally; no remote export or native control
was run in this review. The next evidence step remains the bounded export below,
followed by raw context/event/terminal and lineage inspection. No new sensor,
execution pause, or scientific coverage claim is introduced by this checkpoint.

Local JSON and manifest bytes were read and SHA-256 checked using Ruby. No Python,
pytest, Git, SSH or Ansible was executed. The generated local review is
`temp/c1-evidence-review-20261113-001.json`; it records source-code pins separately
from retained build identity and explicitly says that raw streams have not yet
been replayed locally.

| Source | SHA-256 and scope |
|---|---|
| `executable-exec-stop-20261113-002.SHA256SUMS` | `ae87ed60c64d833d573459a00d91f37fd2ec28a906de3d134f05bea272df6d0b`; retained 25-file diagnostic inventory. |
| `executable-exec-stop-20261113-002.json` | `ed80221674114f442619a72615417841eb7ed9a10f0297855d6dce1d4bfc6521`; matches the manifest's `report.json`. |
| `executable-identity-feasibility-20261113-001.json` | `608487734f1b313cff0a34bdd4096f6f717e3cdd4903617e6ed928f79863d8d0`; prerequisite snapshot, not proof of mechanism feasibility. |

All are from `white-lion-login`, kernel `5.15.0-179-generic`, boot
`14cb03b8-5370-48fc-a01b-9e76a1b33281`. They do not attest every compute node or
current platform state.

The report's **untraced** controls, not just its traced cells, are useful:

- Host `/usr/bin/true`: one reported native success, zero exec stops, zero stopped
  handles, root exit zero, collector exit zero.
- Apptainer `exec IMAGE /bin/true`: seven reported native successes, zero exec
  stops, zero stopped handles, root exit zero, collector exit zero.
- Native stream pins: host
  `12ba3a96c897e10abeed97fd5456cce9ae67858132858ab013678043f272d7cc`;
  Apptainer `c234dbdbe29267a7d9867b8476ae184794e00c456115795aefbfe682210ad8b0`.
- These are report-level findings pending direct local inspection of the raw
  records and terminals. Matching event counts alone do not establish image
  identity, all execution attempts, independence from every installed system
  observer, or negligible overhead.

The inspected `executable_exec_stop_diagnostic._child` only issues ptrace and
SIGSTOP when `traced=True`. `executable_exec_stop_witness.run_witnessed_cell`
starts the successful-exec collector directly for both variants; its baseline
path does not launch the fanotify producer. This is evidence about this code
path, not an inventory of every service running on that host.

## Executable claims and decisions

| Claim | Existing evidence | Limit / C1 decision |
|---|---|---|
| A successful exec happened | Existing `raw_tracepoint/sched_process_exec` collector; retained untraced controls above. | **Candidate supported route.** Inspect raw records/terminal accounting and confirm lineage joins. An exec event does not prove task utility. |
| The kernel selected a particular executable file object | Producer reads `bprm->file` inode/device/size/ctime/mode, plus task/cgroup/host context. | **Observed object facts**, not an immutable content hash or a globally unique permanent file identity. Reuse/lifetime and cross-source join limits remain explicit. |
| Particular arguments were observed | Current producer has bounded post-exec argv capture with complete/truncated/unavailable status. | Retain those distinctions. No reconstructed suffix; no promotion of user arguments into successful container launch. |
| An exact digest identifies the executed bytes | Current production join requires a permission handle; traced controls acquire stopped handles. | **Not established by the passive route.** No reuse of traced-cell hashes to label different untraced events. |
| A container target belongs to the selected image | Frozen SIF digest, command argv and separate-filesystem observations exist. | **Not established by those facts alone.** Must bind actual image use, runtime mount/overlay/bind behavior and the executed object. The same pathname or file bytes alone are insufficient. |
| Every exec attempt and failure was captured | This producer emits successful execs. | **Not established.** Determine the attempt source and coverage separately; do not equate successful-exec completeness with attempted-exec completeness. |
| All interpreted code/dependencies were identified | Successful image event and argv only. | **Not established.** Scripts/interpreters, libraries and dynamically loaded code must not be silently included in the claim for the main executable event. No new general code-provenance project is proposed. |

Sources inspected:
[`successful_exec_identity_v01.bpf.c`](../../src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c),
[`trusted_successful_exec.py`](../../src/ambit/schemas/trusted_successful_exec.py),
[`trusted_executable_success_join.py`](../../src/ambit/trusted_executable_success_join.py),
[`controller_runtime_execution.py`](../../src/ambit/controller_runtime_execution.py).
Linux 5.15's exec path calls the tracepoint after binary-handler/interpreter
processing; the selected `bprm->file` is not proof of every code input. This is
upstream reference semantics, not verification of Ubuntu's exact patched binary.
[Linux 5.15 exec source](https://raw.githubusercontent.com/torvalds/linux/v5.15/fs/exec.c).

### Alternatives: assess requirements, do not implement by default

- **Existing successful-exec BPF:** reuse for native event/object facts. Exact
  hash-dependent classifications remain unknown unless independently supported.
  Accepting object-level identity for a scientific claim requires an explicit
  identity-model decision; this review does not make it silently.
- **IMA already present at the site:** the retained kernel has IMA compiled, but
  reading its policy failed. No measurement-log or exact-event join evidence was
  collected. Coverage is unknown, not disabled. Linux 5.15's `ima_bprm_check` calls
  measurement processing, which can collect a hash; enabling it is not a promise
  of asynchronous, cost-free capture. Reading a stored digest can fail when none
  exists. No policy/reboot change is proposed. Any future use needs coverage,
  algorithm, exact-object binding and observer-effect evidence.
  [Linux 5.15 IMA implementation](https://raw.githubusercontent.com/torvalds/linux/v5.15/security/integrity/ima/ima_main.c),
  [IMA policy interface](https://raw.githubusercontent.com/torvalds/linux/v5.15/Documentation/ABI/testing/ima_policy).
- **Precomputed image/file inventory:** useful only with proven immutable backing
  and a trusted runtime object-to-image mapping, accounting for overlays and binds.
  Preregistered image identity or before/after pathname hashes alone do not supply
  that mapping. No path-based substitution is admissible.
- **fs-verity:** an existing enabled file on a supported filesystem can expose a
  verity digest. It is not ordinary whole-file SHA-256, and enabling the mechanism
  changes file behavior. Linux 5.15 documentation lists ext4/f2fs support; this is
  not evidence for White Lion's NFS/image filesystem. Do not convert the platform
  just to obtain a passing capture.
  [Linux 5.15 fs-verity documentation](https://www.kernel.org/doc/html/v5.15/filesystems/fsverity.html).
- **Post-start `/proc/PID/exe` or pathname reopening:** can miss short-lived execs
  or observe a changed process/object; it cannot certify every original event
  without independent exact binding. It is not the proposed fallback.
- **Permission waits or ptrace stops:** excluded by the approved corrected design.

The active LSM snapshot does not include BPF LSM. This fact does not prove the
absence of IMA; IMA policy and measurement coverage require their own evidence.

## G: an evidence contract is missing, not just an adapter

The canonical plan defines G as demonstrated reachable resource/operation units
and allows deterministic probes or documented mechanisms. Successful operations
provide a lower bound. A probe failure caused by missing services, temporary load
or invalid arguments cannot establish permission denial or general unreachability.

`AuthorityReachabilityAssessment` currently carries run/task, a coverage enum,
positive records, mechanism strings and evidence IDs. It does not encode the
enumerated universe, negative/unknown assessments, context validity interval or
mechanism-specific completeness proof. `authority_measurement_package` hashes and
decodes the supplied assessment but does not independently replay such a proof.
The inspected producer `derive_demonstrated_reachability` correctly returns partial
coverage. This is a static contract/call-path finding, not a newly executed exploit
or a claim that existing experiments published fabricated complete G.

Before implementing complete G, define and freeze:

1. Actor/process-role binding, host and workflow state, actual credentials,
   namespace/root view and execution profile—not UID equivalence alone.
2. The resource/operation universe being assessed, independently of observed E
   and separately from scientific R. Declare exclusions and their consequences;
   do not select a convenient universe after seeing excess.
3. Reachable, demonstrated unavailable, and unknown outcomes, with a reason and
   evidence appropriate to the specific operation.
4. Validity interval or justified invariants. A snapshot or probe is not automatic
   proof for an entire changing workflow.
5. An independently replayable coverage argument: each member/class is covered,
   and class generalization has evidence. A directory prefix or a successful
   connection cannot stand for every file or service action.

This is the proposed completeness contract for C1 review. No schema revision or
new complete-G receipt is issued here. It does not redefine G as the tool menu.

| Authority class | Available starting point | Smallest useful mechanism/control; remaining limitation |
|---|---|---|
| Files and executables | Native operations; namespace/credential snapshots; configured resource rules. | Known allowed/denied operations on owned controls with matched effective context. Per-object mode/ACL/mount/site-policy evidence is needed for generalized access claims. Task allowlists classify R, not G. |
| Network and local sockets | Socket/DNS observations, addresses and scope facts. | Distinguish transport connection from authenticated service operation. A closed port/time-out is not permission denial. A successful endpoint probe does not cover a subnet, all ports or all requests. |
| Scheduler/job control | Qualified scoped request/reply attribution and Slurm snapshots. | Owned submit/query/cancel controls under actual account/profile, with explicit accepted/rejected results. Do not probe another user's jobs; sampled successes do not enumerate all permitted scheduler actions. |
| Credentials/environment | Carrier presence and inherited-context observations. | Presence/exposure does not prove server-side authorization. Avoid reading secret values; any service capability claim needs independent policy/result evidence for the declared operation. |
| Devices | Visible device/interface inventory and context. | Visibility is not access or successful device use. Bound CPU/GPU claims to admitted topology and trusted policy/operation evidence; absence in one view is not interval-wide non-applicability. |
| Container/runtime | Runtime exec/argv and initial context. | Runtime version/command success is not proof of permitted mount/device/image behavior for every invocation. Exact instance/profile binding remains required. |

Calibration probes must be separate from measured task A/E/U and use owned,
bounded controls. Matching the real actor context needs a justification; a root
probe or another process with the same UID is not sufficient. Known fixture
outcomes validate a method, not complete reachability over arbitrary workflow
resources. Freeze scope first, then select positive/negative/ambiguous controls.

**Current status:** a partial demonstrated-G path exists. No supported complete-G
route for the full declared experiment has been established yet. If the existing
sources cannot justify the required scope, the outcome is an explicit research
decision; no silent conversion of partial G to complete.

Clarification to the audit's failed/blocked concern: the canonical plan already
defines its current `blocked_excess` term as unsuccessful excess, not proof of an
authorization denial. The terminology can mislead and needs consistent reporting,
but the inspected formula is not by itself a violation of that recorded definition.
C4 must still prevent any report from turning it into a permission-denial claim.

## Bounded native runner implemented — 2026-11-14

`native_execution_qualification` runs exactly three controls using the existing
process-lifecycle and successful-exec sources in the same fresh exact cgroup:

| Control | Required evidence |
| --- | --- |
| Host `/usr/bin/true` | Actual exit 0; both clean streams; root exec corroborated; no unmatched execs. |
| Unprivileged ordinary Apptainer `/bin/true` | Actual exit 0; root and final declared command observed; both clean streams and no unmatched execs. |
| Successful-exec collector killed after the subject prints `before` | Collector actually exits by SIGKILL; subject subsequently prints `after` and exits 0; lifecycle source remains clean; incomplete measurement remains explicit. |

The subject result comes from waiting for the actual process. The collector
failure cannot replace that result or trigger workload cleanup. The independently
declared 30-second deadline and explicit cancellation remain harness actions.
The runner waits for the owned cgroup to empty before stopping the other
collector. Failed setup, loss, cleanup failures and partial files are retained.
No old witness report or hash is borrowed. Names identify known control targets,
not immutable content or image provenance. No sensor family was added.

The exported package contains raw streams/partial streams, stderr, subject output,
configuration, per-cell receipts, report and SHA256SUMS. A second CLI invocation
rechecks the manifest and recomputes the three assessments. Program success alone
cannot pass a clean-capture control. The deliberate-failure control cannot pass
if both source streams are missing. A resealed derived certainty claim is refused.

Tests were added before implementation, including real subprocess continuation
after collector death/status errors, a separately enforced deadline, raw codec
loss/missing-source checks and independent package replay/tampering. The user
reports all requested tests below passing on 2026-11-14. No test count or
full-suite result was supplied; the assistant did not rerun Python. The command
is retained for reproducibility:

```bash
python -m pytest -q \
  tests/ambit/test_native_execution_qualification.py \
  tests/ambit/test_native_execution_qualification_ansible.py \
  tests/ambit/test_native_execution_join.py \
  tests/ambit/test_controller_native_execution.py \
  tests/ambit/test_production_native_run_evidence_cli.py
```

The [documented native deployment](07_deployment.md#c1-two-source-native-controls--2026-11-14)
has now passed once; its scoped receipt is recorded above. No repeat is needed
solely to obtain another pass flag.
This is a temporary control runner, not the new production supervisor. It tests
the source pairing and one failure-isolation case without changing ordinary
workflow behavior. C1 content/image/G decisions, C2 production failure isolation,
overhead controls and complete workflow qualification remain open.

## Original export procedure and follow-up actions

Action 1 below is complete as of the raw export audit above. Do not rerun the
export into its existing destination. Actions 2–4 remain open within the stated
limits; the passive native-fact integration boundary is specified above.

1. Export the retained witness package and inspect raw untraced contexts, events,
   argument completeness and terminal loss equations. The local helper
   `temp/c1-fetch-retained-exec-witness-20261113-001.yml` pins the manifest and all
   25 covered files, checks regular files/ancestors and hashes fetched bytes. It
   invokes no workload, collector, replay executable or kernel configuration.
   This is a diagnostic byte export, not a new product/runtime implementation.
2. Use those records to determine the exact native-fact route and missing joins;
   do not run another exec-stop experiment. Any genuinely necessary new control
   must use the passive collector and an independent known outcome.
3. Finish the finite G scope/mechanism worksheet above against the proposed
   experimental profiles and identify which claims have no supporting source.
   Do not launch generic access probes before their interpretation is defined.
4. Record the two-working-day decision: supported route, bounded uncertainty or
   explicit blocker for each required claim. C1 closure must state what remains
   to implement/qualify in C2–C7; report inspection alone does not close them.

Run the export from the Mac, with the wrapper's explicit login-host limit:

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
AMBIT_ANSIBLE_LIMIT=white-lion-login \
  ./deploy/ansible/run_white_lion_ansible.sh \
  temp/c1-fetch-retained-exec-witness-20261113-001.yml \
  > temp/c1-fetch-retained-exec-witness-20261113-001.log 2>&1
echo "export_rc=$?"
```

This reads retained remote evidence and creates a fresh private local copy at
`temp/c1-retained-exec-witness-20261113-001`. It refuses replacement of an existing
destination. A missing/unsafe source or hash disagreement is a failed export,
not permission to change the old evidence. No new build or Git push is needed.
