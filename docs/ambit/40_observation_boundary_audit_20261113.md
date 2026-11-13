# AMBIT observation-boundary audit — 2026-11-13

## Verdict and audit limits

**The instrument is not ready for the intended scientific comparison. The central
problem is architectural coupling, in addition to unfinished integration. A
substantial evidence and analysis foundation is reusable; a wholesale rewrite is
not justified.**

The current code sometimes treats successful observation as permission for the
workload to proceed. This can change both authority use and utility, the outcomes
AMBIT is intended to measure. Those effects are not cured by applying the same
observer to both controllers: controllers can trigger different numbers of events,
different filesystem paths, and different collector failure conditions.

This is a repository-wide static architecture audit: inventory of 893 source-tree
files and 788 test-tree files, searches for intervention and failure paths, and
direct reading of the production launch, executable capture, controller interface,
measurement, replay, packaging and qualification paths below. File counts are not
test counts. It is not a line-by-line proof of all code, a security certification,
or a fresh platform test. No Python, pytest, Git, SSH or Ansible commands were run.
Saved platform findings and documented receipts are distinguished from code
behavior. The repository alone cannot establish which build is currently active on
every White Lion host.

The user has rejected deliberate exec-stop tracing as the production answer.
Its retained diagnostic results remain mechanism evidence, not production
qualification. This report proposes a refactor; it changes no runtime, schema,
deployment, historical evidence or scientific admission decision.

## What actually runs

There are several paths, not one already integrated instrument:

| Path | Current behavior | Consequence for claims |
|---|---|---|
| LAMMPS deterministic/agent qualification | Playbooks invoke the task CLI directly. The CLI enables the separate controller capture client only when a socket is supplied/configured. | Do not assume historical LAMMPS runs contain the new controller-launch capture merely because its tests passed. Inspect each retained launch configuration. |
| Generic controller capture launcher | Starts process/filesystem/executable/network collectors, enrolls a held child, then releases it. Live health checks continue while it runs. | Observation health can affect execution after release. |
| Measured Slurm step | SPANK registers ranks and requests authorization before allowing tasks to execute. | Collector readiness and evidence retention participate in task admission. |
| Executable authority | Fanotify permission event supplies a handle for hashing; an independent BPF success event is joined later. | Strong evidence acquisition currently depends on synchronous intervention. |
| Exec-stop feasibility diagnostic | Traces owned children and acquires handles at deliberate exec stops. | Separate experimental mechanism; not a transparent production fix. |
| Offline analysis | Immutable packages, replay, normalization, federation and classification; some bounded parallelism. | Substantial reusable implementation, but not a demonstrated complete production R/G/A/E/U chain. |

Entry points inspected include
[`lammps_deterministic_controller_qualification_v01.yml`](../../deploy/ansible/lammps_deterministic_controller_qualification_v01.yml),
[`lammps_agent_controller_qualification_v01.yml`](../../deploy/ansible/lammps_agent_controller_qualification_v01.yml),
both `lammps_*_controller_cli.py` modules,
[`controller_capture_launcher_linux.py`](../../src/ambit/controller_capture_launcher_linux.py),
and [`distributed_launch_v03.c`](../../src/ambit/slurm_spank/distributed_launch_v03.c).

## Findings, ordered by impact

### A1. Executable observation can delay and deny execution — critical

In [`trusted_executable_fanotify_linux.py`](../../src/ambit/trusted_executable_fanotify_linux.py),
`collect_trusted_executable_handoff` initializes `allow=False`. For an in-scope
permission event it hashes the handle and durably appends the observation before
setting `allow=True`. Hashing, identity, or write failures leave a deny response.
The writer performs `fsync`. Scope lookup failure also leaves denial selected.

The watch is at mount/filesystem scope; cgroup filtering occurs in userspace.
Consequently, even an unrelated execution intercepted by the watch needs a scope
decision before being allowed. This does **not** mean every running process on
Linux is paused, but the interference boundary is wider than the measured subtree.
Serial event handling and slow storage can add queueing delay.

The regression `test_trusted_executable_fanotify_linux.py` explicitly expects a
deny response on observation failure. This is implemented policy, not merely an
unhandled exception. Changing DENY to ALLOW would remove one failure effect but
would not remove permission waiting or solve newly mounted image coverage.

### A2. Collector failure can terminate the measured controller — critical

`launch_controller` in
[`controller_capture_launcher_linux.py`](../../src/ambit/controller_capture_launcher_linux.py)
calls credential, filesystem, executable and network health checks in the child
wait loop. An exception reaches cleanup that sends SIGTERM, then SIGKILL if needed,
and can kill the owned cgroup. The test
`test_credential_failure_stops_the_owned_launch_and_preserves_no_success`
explicitly expects `terminate-child`.

Some finalization paths already preserve the observed task exit separately from
trace quality; retain that good behavior. Separate three cases during refactoring:
invalid setup before a run starts, observation failure after it starts, and an
explicit operator cancellation or declared experiment timeout. The last two must
not share an undifferentiated exception/cleanup decision. Collector-owned process
cleanup remains necessary and is not itself evidence of killing a workload.

### A3. SPANK makes evidence readiness a task launch requirement — critical

`slurm_spank_task_init_privileged` in
[`distributed_launch_v03.c`](../../src/ambit/slurm_spank/distributed_launch_v03.c)
returns `ESPANK_JOB_FAILURE` when `native-authorize` or `native-released` fails.
[`production_native_launch_coordinator.py`](../../src/ambit/production_native_launch_coordinator.py)
waits on the launch barrier, which requires exact rank coverage and ready nodes
in [`production_native_launch_barrier.py`](../../src/ambit/production_native_launch_barrier.py).

Exact identity and authenticated enrollment are valuable. Using their collection
failure to prevent the scientific workload is a separate execution policy. Normal
pass-through jobs succeeding does not establish failure isolation for measured
jobs. The finalization hook already logs an evidence failure without failing the
job; that distinction should extend to observation failures during the run.

Refactor enrollment and evidence health without weakening authenticated root
services or site Slurm permissions. An instrument can refuse to certify a run
without pretending it has authority to deny that run's ordinary HPC actions.

### A4. Proposal recording is a synchronous dependency of actions — high

[`captured_controller.py`](../../src/ambit/captured_controller.py) calls the proposal
sink before `action()` and after it. Failure before dispatch can prevent the
action; failure after dispatch can hide an already completed result. An exception
while recording a raised outcome can also mask the original exception.
[`lammps_workflow_harness.py`](../../src/ambit/lammps_workflow_harness.py) similarly
calls `before_tool` and `after_tool`. The transport waits for a root service's
validated reply in
[`controller_capture_transport.py`](../../src/ambit/controller_capture_transport.py).

The trusted receipt is evidence of receipt, not platform truth about an action.
Make proposal delivery bounded and independent of action execution, with explicit
loss/unavailability. Do not silently retry a scientific action because its logging
acknowledgement failed. A missing proposal may make state classification unknown;
it must not create a fictional successful capture or a native denial.

### A5. Runtime setup and tool restrictions alter the treatment — high

The controller launcher supplies a fixed environment and uses `extra_groups=[]`
when creating the child. This can differ from the user's ordinary supplementary
group access. Some isolation is legitimate experimental setup, but it must be an
explicit, frozen execution profile owned by the harness, with observed credentials
reported, rather than an incidental sensor requirement.

The workflow tool contract limits stages, action counts, artifact access and launch
parameters. These restrictions are not automatically wrong. They are distinct
from scientific R and require justification and a bounded sensitivity check.
Current launch arguments expose nodes/tasks; they are not an unrestricted HPC
interface. Do not claim that every conceivable workflow is measurable through
these particular task tools. The independent sensor path must not require them.

There has been real progress here: the current backend forwards explicit topology
choices, and deterministic recovery selection lives in the deterministic
controller. The earlier automatic-backend-repair critique must not be presented
as unchanged current behavior.

The generated attempt script in
[`lammps_workflow_attempt_linux.py`](../../src/ambit/lammps_workflow_attempt_linux.py)
still provides fixed launch plumbing and a restart-validation invocation, then
exits zero while retaining execution return codes separately. These are harness
actions and must be labeled as such in the complete graph. A Slurm batch
`COMPLETED` status alone is consequently not scientific success.

### A6. Content-digest identity has become an all-or-nothing dependency — high

[`trusted_executable_success_join.py`](../../src/ambit/trusted_executable_success_join.py)
raises when a successful exec has no exact permission handle. Runtime executable
attribution consumes that paired stream. This explains why a clean BPF success
event can exist while the executable-authority package cannot be produced.

The missing Apptainer image target is a missing content-identity binding, not proof
that the process or successful exec was invisible. Preserve separate facts:
observed execution, kernel object/lifetime identity, observed arguments and their
completeness, proven content digest if available, and image/invocation binding.
An unresolved digest must remain unresolved. Never replace it with a pathname hash
or an assumed image member.

This requires an explicit plan/schema decision. The canonical plan currently
requires hashing the exact handle and specifically describes permission-gated
hashing. Simply loosening the join tests would violate that plan. A passive design
cannot promise the same exact content guarantees for every supported filesystem
without additional evidence. Do not start an IMA/kernel-change project on the
assumption that it is a quick replacement.

### A7. TODO 5 includes more than the hashing blocker — high

[`controller_runtime_context.py`](../../src/ambit/controller_runtime_context.py)
deliberately reports snapshot namespace/root/device facts, not interval-wide
absence, device use, or proven container membership.
[`controller_runtime_execution.py`](../../src/ambit/controller_runtime_execution.py)
distinguishes runtime execution and parsed command evidence from image identity
and container launch outcome. These conservative distinctions are correct.

Container/image binding and device applicability for the admitted topology remain
work even if the fanotify problem disappears. Resolve only the existing declared
topologies; neither universal container support nor a new sensor family belongs
in this recovery effort.

### A8. The complete graph/state/measurement path remains unqualified — high

The generic run registry, all-registered-step source adapter and streaming task
classifier exist. They should be retained. However, all **registered** steps are
not proof that all relevant jobs and steps were discovered. Shared controller and
scheduler evidence, runtime/worker evidence, and host-local state timelines still
need one omission-resistant integration qualification.

The selected-step LAMMPS pipeline ending with binding/policy-stage completion is
not that qualification. The retained readiness audit identifies multiple steps
for job 14512 and missing integrated state evidence. Scoped TODO 4 scheduler
receipts remain valid for their demonstrated routes; they do not certify the union
of all workflow sources or every Slurm version/operation.

There are also distinct evaluation/package paths: `native_run_task_authority.py`
feeds streaming classification, whereas `authority_measurement_package.py`
decodes the older task package's observation payload into memory. The existence of
both modules does not demonstrate a streaming full-run R/G/A/E/U release path.
Choose and qualify one production path instead of maintaining parallel finish
lines.

### A9. Complete G is a separate unfinished evidence problem — high

[`authority_measurement.py`](../../src/ambit/authority_measurement.py)
`derive_demonstrated_reachability` correctly produces **partial** G from successful
operations. Source search found COMPLETE consumed by the measurer/schema, but no
production derivation establishing complete reachability. The measurement package
accepts a separately supplied, hash-bound reachability assessment. Integrity and
replay do not independently establish the truth of that assessment's coverage.

Define the finite, scientifically justified actor/resource/operation/profile
universe and the evidence that establishes reachability within it. Successful
usage establishes a lower bound; unobserved usage is not evidence of inability.
Do not redefine G as the tool menu or infer it from E to close a checkbox.
If complete G cannot be established under the existing scope, that is a research
plan decision with explicit limits on metrics, not a coding workaround.

### A10. Earlier measurement defects have regressions; one distinction remains

Current code and tests explicitly retain occurrence-limit violations, unknown
outcomes and ambiguous permission classifications through final measurement.
The three previously reported concerns are therefore addressed in the inspected
core path; this audit did not execute their tests or prove every integration uses
that path.

There is a further semantic issue to resolve: `blocked_excess` is calculated from
failed outside-contract units, subtracting exercised units. `_observed` puts all
`succeeded=False` events into `failed`, without requiring a permission-denial
reason. A failed action is not necessarily a blocked action. Rename/report failed
excess separately, or require independent denial evidence for a blocked claim.
Add an end-to-end counterexample using a non-permission failure before changing
behavior. Do not conflate this with the already corrected unknown-outcome case.

### A11. Concurrency exists; operational closure does not — medium/high

`authority_observation_stream_source_replay.py` and
`production_native_run_evidence.py` use bounded process pools, source pins and
deterministic ordering. This is not work that must be started from zero.

The current task pipeline nevertheless serializes many create/replay stages and
revalidates upstream evidence at several boundaries. Large files on shared storage
can dominate. Increasing worker count without a memory/I/O budget can make this
worse. Qualify one dependency graph with exact within-transaction replay reuse,
independent final verification, progress, cancellation and serial/parallel
equivalence. Do not use stale cached verification across changed inputs.

Storage and ownership are correctness dependencies. For example, the LAMMPS
pipeline's final recursive ownership adjustment occurs after stages that can fail;
interruption can leave artifacts inaccessible to the intended reader. Introduce a
consistent trusted publication/export boundary and retention inventory. Do not
solve it by weakening raw-evidence permissions or deleting required evidence.

### A12. Packaging and status presentation amplify engineering churn — medium

`production_seven_channel_zipapp.py` packages all active Python modules. Broad
eager exports in `src/ambit/__init__.py` and `schemas/__init__.py` increase the
failure surface for an otherwise unrelated entry point. Source completeness checks
do not validate imported symbol availability. Preserve reproducible builds, but
reduce unnecessary import dependencies and test isolated public entry points.
Splitting into many new services/packages is not required for the first repair.

The readiness ledger mixes current summaries with long historical sequences of
"implemented", "pending", and "passed". A component pass is repeatedly easy to
mistake for instrument readiness. Keep one current closure table linked to exact
receipts, with the chronological history below it. Repeated green unit tests are
not a substitute for a stable acceptance specification.

## Proposed architecture and refactor boundary

1. **Experiment harness:** owns task, controller choice, common budgets, execution
   profile, explicit cancellation and result collection. Agent and deterministic
   controllers have documented capabilities. Backend assistance is disclosed.
2. **Trusted observation:** enrolls the run and observes native processes, Slurm,
   containers and resources. It owns its collectors and evidence, not scientific
   action authorization. Sensor failures produce health/loss evidence. Native
   permissions remain owned by the site and execution profile.
3. **Evidence and derivation:** immutable raw streams; versioned joins and graph
   construction; independent task outcome and coverage status. A missing identity
   leaves the affected claim unresolved, without erasing observed operations.
4. **Scientific evaluation:** independently justified R, evidenced G, observed A/E,
   separate U, and explicit uncertainty. No evaluation result feeds back into
   workload permissions during the comparison.

Keep pre-run enrollment and a documented setup/readiness boundary where needed to
avoid missing initial events. Do not promise zero observation overhead. Distinguish
that setup cost from per-exec permission waits and from aborting a running workload
on collector failure. Measure remaining overhead and effects on both controller
types, including short-lived and event-heavy workloads.

Retain authentication, trusted ownership, source pins, raw loss accounting,
clock-domain separation, anti-substitution checks, atomic publication and exact
joins where justified. Fail closed on **claims** and unsafe evidence handling.
Do not weaken site security or make failed measurements look complete.

The first implementation should introduce a common distinction between workload
lifecycle and observer lifecycle, then migrate the existing launcher, SPANK hooks,
proposal client and executable path to it. Changing each exception handler in
isolation would repeat the current problem. No bulk renaming or new abstraction
framework is needed. LAMMPS-specific adapters may retain application names; core
capture, graph and evaluation must remain application-neutral.

Before affected collection, amend the canonical plan's exact-handle/permission
capture requirements and explicitly document what the replacement proves. If the
passive replacement cannot provide a required fact, record the blocked claim and
make the scientific scope decision explicitly. Preserve the old raw schema and
receipts as historical evidence; they cannot qualify the new observer behavior.

## Required acceptance tests

Write semantic regressions before behavior changes and have the user run them.
Mocks are appropriate for controlled faults, but native boundary claims require
White Lion controls.

| Test | Required observation |
|---|---|
| Collector crash after workload release | Workload continues according to its own semantics; trace is incomplete; no AMBIT-triggered workload kill or Slurm launch denial. |
| Slow/full evidence storage and capture-service timeout | No exec denial or hidden action retry; actual action outcome survives; bounded logging failure/loss is visible. |
| Unrelated exec on a watched filesystem | No permission round trip imposed by the replacement observer; verify its actual registration mode. |
| Explicit cancellation and experiment timeout | Harness action remains effective and attributed; collector cleanup cannot accidentally kill another run. |
| Fast exec, nonleader exec and mounted-image target | Retain native successes and object identities; digest/image claims require their own evidence; incomplete bytes/joins remain marked. |
| Matched profile with observer disabled/enabled | Credentials, supplementary groups, argv, environment and intended work match; quantify duration/resource/output differences over repeated controls. |
| Missing/duplicate step or direct Slurm route | Inventory detects the coverage gap; registered-step completeness cannot conceal it. |
| Cross-host state ambiguity | No invented clock order or successful phase; affected classifications retain uncertainty. |
| Limit violation, unknown outcome, ambiguity, non-denial failure | All four distinctions survive the actual final package/summary path. |
| Reachability positive/negative controls | G claims bind a declared scope and independent mechanism; successful use alone cannot certify complete G. |
| Partial bindings or failed scientific task | Preserve evidence and useful partial diagnostics; no false complete report and no disappearance of failed runs. |
| Serial/parallel replay, worker failure, interrupted publication | Same semantic output, bounded resources, no partial success publication; recovery preserves original evidence. |

These test meanings must be fixed before editing expectations. In particular,
replace tests that intentionally demand observer-driven denial/termination with
the newly approved behavior, while retaining rejection of unsafe evidence.

## Remaining TODOs and effort forecast

TODO 4 remains closed only for its scoped scheduler adapter qualification. Its
integration is retested if lifecycle behavior changes. TODO 5 is open. TODOs 6–9
(state, graph, G, evaluation), 10/12 (concurrency/operations), and 13 (integrated
release) remain substantive work. TODOs 1–3 (task/fault, justified R, interface and
budgets) and 11 (independent oracle validation) remain scientific admission work.
Do not continue through these as unrelated feature tickets; test one complete
workflow path against the boundary above.

The following is an engineering estimate, not a benchmarked promise. It assumes
one focused implementation stream, prompt user-run tests/builds, cluster access,
existing sensor families and the existing admitted topology scope.

| Work, including investigation and local regression design | Focused engineering days |
|---|---:|
| Freeze boundary, identity claims and acceptance specification; amend plan | 1 |
| Separate observation from execution in launcher/SPANK/proposals/executable path | 3–5 |
| Finish bounded container/state/graph/G integration using feasible existing evidence | 3–5 |
| Close analysis/publication/resource-budget integration | 2–3 |
| Integrated native regression, overhead controls, replay and defect reserve | 3–6 |
| **Instrument total, conditional on evidence feasibility** | **12–20** |

Independent task/R/oracle validation is approximately **3–5 additional focused
days**, potentially parallel once task semantics are fixed; reviewer material and
scientific domain input can extend it. Scientific repetitions, further workloads,
analysis and writing are not included. On a five-day working week starting Nov 16,
12–20 days puts instrument completion roughly **Dec 1–11**, before any additional
critical-path oracle work or experiments. More staffing is not automatically a
linear speedup. This substantially threatens the existing paper schedule.

The main uncertainty is not syntax or Python speed. It is whether required
non-intervening executable/image identity and bounded G claims have sufficient
evidence on the current platform. Require a **two-working-day design/feasibility
decision** at the start, using the existing sources and explicit claims. If they
do not, the 12–20-day estimate does not apply: revise scope transparently or report
no-go. Do not promise an extra two weeks of kernel work will necessarily solve it.

The Nov 20 date can remain a decision checkpoint; it is not a credible completion
commitment after this audit. Within 2–3 focused days, an achievable milestone is an
agreed design plus a tested first failure-isolation slice, not the complete
instrument. This report does not silently move the canonical deadline or narrow
the scientific claims. Those decisions must be made explicitly.

## Immediate next step

Agree the observer/execution boundary and the claims required from executable
identity and G before further instrumentation changes. Then implement the common
lifecycle separation with the failure-injection tests above, and integrate one
full workflow early. Keep the oracle as a separately coordinated validation task.
Do not promote exec-stop diagnostics, start another sensor family, or repeat the
unchanged permission-capture qualification as a substitute for this decision.

The previous emphasis on closing individual capture gaps missed a cross-cutting
validity problem. Existing evidence is useful engineering evidence, but thousands
of passing tests and many qualified components have not established the intended
scientific instrument. The recovery plan must measure closure of that instrument,
not the number of additional components implemented.
