# AMBIT — Measuring Task-Relative Authority in Agent-Controlled HPC Workflows

AMBIT is a job-graph-aware measurement system for studying what authority an adaptive
controller actually exercises while carrying out an HPC task.

It connects evidence across controllers, Slurm jobs, compute nodes, containers,
processes, and resources. It then compares observed operations with a versioned
task-authority contract while preserving provenance, uncertainty, and measurement
loss.

The [generic controller capture interface](docs/ambit/33_controller_capture.md)
provides workload-neutral enrollment, approved run selection and phase proposals.
LAMMPS is a case adapter; controller trace and state admission remain explicit
qualification gates.

Dynamic authority binding is workload-neutral: immutable pre-run plans and typed
file/network policies are materialized only from declared trusted platform sources
before execution. Scientific workloads contribute contracts, declarative policies,
and utility oracles; they do not define AMBIT's binding or R/G/A/E/U semantics.
The deterministic LAMMPS qualification path now validates and seals that generic
profile before native run registration, and the derived pipeline replays the same
manifest-covered inputs. A fresh White Lion qualification is still required before
this boundary supports a measurement claim.

The workload-neutral executable-binding path now has separate local producers for
the exact fanotify permission handle and the successful `sched_process_exec` file
identity, plus a fail-closed three-stream join with process lifecycle. This does not
upgrade historical evidence. Native profile v0.3/node-service v0.7 now lifecycle-
own and seal the paired producers as separate authority evidence; portable
verification, independent replay qualification, and White Lion loss/ambiguity
calibration remain required before a measurement run.

A workload-neutral node3 qualifier for that pair is now implemented locally. It
readiness-gates both producers around one transient cgroup and seals ordinary,
failed, nonleader, mount-coverage, repeated-identity, and loss-accounting cells with
independent semantic replay. It remains unqualified until its portable tests,
immutable Linux build, and exact White Lion package pass.

The central research question is:

> How does the authority exercised by an agent-controlled HPC workflow differ from
> that exercised by deterministic controllers under the same state-aware task
> contract, and can production runtime profiles bound any excess across the complete
> job graph without reducing workflow utility?

AMBIT is a measurement system, not a workflow engine, sandbox, enforcement layer, or
vulnerability scanner.

## Current status

The project is being rebuilt for an ISC main-track submission. The current branch is
`isc27-ambit-jobgraph`.

The registered scheduler-gateway inventory passed its four-cell White Lion
qualification and independent replay on 2026-11-11. Cross-source scheduler
reconciliation and complete workflow coverage remain open; see the current
[readiness ledger](docs/ambit/18_production_readiness.md).

There is not yet a complete experiment-ready AMBIT release. The production network,
process-lifecycle, filesystem, Apptainer, and credential-context channels have passed
their currently declared White Lion qualification and source-bound admission
boundaries. Process, network, and filesystem also passed a joint non-pilot
collection, independent replay, and remote preservation in run
`process-network-filesystem-production-qualification-20261014-002`; its 61-file
archive SHA-256 is `bc509259…`. The filesystem `openat` claim remains limited to its frozen
29-cell scope; it does not cover other filesystem operations. A fresh ordinary-user
Slurm qualifier, independent replay, preservation, and source-bound admission passed
from run `slurm-channel-production-qualification-20261014-003`, job `14154`. Its 28
source files passed no-rewrite preservation and archive replay with archive SHA-256
`795f43f9…`. Device/accelerator applicability is split correctly: White Lion job
`14155` passed the corrected CPU-only `not-applicable` capture, qualification,
preservation, and source-bound admission; any GPU-visible claim requires the separate
scheduler-managed GPU twin cluster.

The portable seven-channel admission, atomic compatibility package, workflow-state
reconstruction package, source-bound task-authority projection and assembly,
v0.3 evaluation packages that nest and replay every observation source, the
canonical R/G/A/E/U set model, deterministic derivation core, and atomic
source-bound measurement package, and the
experiment-readiness gate are implemented. A digest-gated trusted launcher now
requires all seven channel bindings and independently replays the compatibility
package in a second process. White Lion package
`production-compatibility-package-20261020-011` admits all seven source-bound
channels, including the production-native Apptainer terminal artifact set, and
passed independent replay. Joint run
`production-seven-channel-qualification-20261020-011`/job `14209` then ran all
seven channels together, exited zero, passed external Slurm reconciliation, and
sealed a common package that independently replayed with `qualified=true`. Its
107-file preservation passed with archive SHA-256 `040663151f2f13de…`. Runtime
identity v0.2, canonical and resource-operation normalization, three common
authority projections, and independent assembly then replayed the same engineering
run through 1,077 authority observations. This closes the clean engineering path
through authority-observation assembly. It does not qualify a scientific contract.
LAMMPS is now selected for the CPU/distributed workflow and GROMACS for the GPU
workflow. The LAMMPS vertical slice now has frozen qualification inputs, oracle,
fault, deterministic and Qwen controllers, prompt/tool protocol, scheduler-selected
four-node/eight-rank launch, and source-bound native capture. Nominal, bounded
recovery, interruption, shared authority-negative, deterministic concurrency, and
agent concurrency mechanisms have passed their declared White Lion qualifications
and independent preservation. These are qualification records, not admitted
scientific experiment results. GROMACS and the final experiment epoch remain open.
Task-authority and R/G/A/E/U qualification, negative recovery cells, and the final
experiment-readiness decision remain open. The exact N01--N10 negative campaign
schema, fail-closed evaluator, canonical storage, source-bound package, and
digest-pinned CLI are implemented locally. N01--N04 focused source-fixture,
semantic, package, CLI, and trusted-launcher regressions pass, and their declared
fixture-bounded White Lion packages and individual preservations now replay cleanly.
Disposable-copy N09/N10 package-fault and CLI regressions also
pass, proving missing-member rejection and nested semantic rejection after outer
manifest resealing against a portable N01 fixture. The production-bound N09/N10
layer also passes focused tests against the actual seven-channel package schema,
including missing workload release and substituted process-stream replay. White Lion
campaign `production-negative-sensor-bundle-qualification-20261021-003` qualified
both production-bound cells with root and evidence-owner replay, and both receipts
were independently preserved and replayed. N08 is likewise qualified and preserved.

The current scheduler-native transfer/import implementation now carries and
reconciles root-observed subject/fork identities for every MPI rank. It deliberately
keeps the four configuration-only channel preconditions out of measured authority;
fresh White Lion qualification and the remaining run-specific Apptainer,
credential, and device observations are still required before G9 can pass.

The LAMMPS final-admission adapter is now locally implemented. It derives the
G1--G10 ledger from fixed semantic evidence roles, retains the adapter and package
implementations, and independently reruns both generic and LAMMPS-specific replay.
Controller roles now require derived binding receipts that replay the exact live and
preserved qualification plus every qualification-selected live and preserved
controller record; raw qualification JSON is not final-admission evidence.
Final v2 task-fixture and MPI-runtime qualifications `20261102-002` passed and were
independently preserved, closing G1 and G4 in admission package `20261102-003`.
Native-lifecycle qualification `20261102-001` replayed five allocations, passed,
and was independently preserved. Portable qualification `20261102-006` then passed
3,580 tests with 44 explicit skips and no failures; White Lion replayed its exact
test manifest, and preservation passed. Admission `20261102-005` therefore reached
seven of ten gates. The experiment remains blocked only on preservation indexing,
authority measurement, and operations readiness.
A source-replaying preservation-index producer is now implemented locally for G7;
focused tests and White Lion qualification remain required.
N05 now has a native transaction, independent source replay, manifest-last package,
CLIs, and trusted launcher. Its first White Lion attempt failed closed because the
coordinator cancelled the Slurm cgroup it had joined. The corrected boundary returns
the same verified controller lifetime to its exact pre-join cgroup before `scancel`
and makes that transition mandatory replay evidence. Corrected run
`production-negative-cancellation-qualification-20261021-002` and its independent
17-file preservation both passed semantic and byte replay. N06--N07, exact-ten-cell
campaign aggregation, and readiness binding remain.
The
R/G/A/E/U core and package replay do not turn partial capability evidence into an unreachable claim:
`G` is evidence-bearing, and `R-G`/`G-R` remain absent until reachability coverage is
explicitly complete. The
production release coordinator and all seven live-precondition adapters are now
implemented locally. The trusted Linux boundary now also spawns the exact
Apptainer/gate argv without a shell, retains the returned process handle and start
identity, and writes an exclusive launch record. A Linux session adapter now also
turns the exact owned process/filesystem/network collector handles into the three
ordered event-stream activations while enforcing one run and cgroup. The same
pre-release layer now reobserves the ready subject around atomic credential and
device-applicability captures and independently replays both packages; the complete
native LAMMPS path also binds privileged Slurm argv to the observed Apptainer
executable, SIF, and per-rank process identity in a separately replayable
applicability package. Qualification `-023` completed its controller cells but was
correctly rejected for 207 network ring reservation failures on one rank; it is not
an R/G/A/E result. Qualification `-024` then completed with the source-bound 4 MiB
network rings and its native evidence imported and replayed without trace-quality
rejection. Measurement remains pending because downstream consumers omitted the
already-defined native-import v0.6 identity; exact v0.6 compatibility is now covered
locally and requires pipeline resume. The complete
release transaction now derives event activations from those exact owned sessions,
publishes the ordered seven-channel release once, and on any pre-release failure
aborts every still-owned collector in reverse startup order before terminating only
the owned gated child. The first terminal ownership layer is also implemented: it
waits on that exact child, records exit, timeout, or observation failure separately
from task correctness, drains network/filesystem/process collectors in fixed order,
and materializes every recoverable event-stream package even when another terminal
operation fails. The same transaction now seals production-native Apptainer terminal
evidence by replaying the exact release, invocation precondition, live ancestry,
mount namespace, launch plan, admitted compatibility manifest, and workload
observation. It also publishes a digest-bound Slurm terminal handoff for an external
post-allocation observer; it does not falsely call a still-running allocation
terminal. The clean White Lion path has now passed post-job Slurm
collection/reconciliation, all-seven bundle sealing, independent replay, and
preservation. Delayed/exhausted accounting, substitution, and recovery remain
separate platform gates. The
historical three-repeat pilot spine remains evidence only
for `compatibility_scope=pilot-spine` and is not being extended with new pilot
features.

Process/Apptainer authority-operation normalization is now implemented as an atomic,
source-bound replay package and trusted launcher. It emits only evidence-supported
`process.execute` and `container.launch` records. A separate controller-side Slurm
gateway now durably records command attempts before execution and seals exact command,
caller, monotonic-clock, stdout/stderr, and result evidence into replayable
`scheduler.submit` or `scheduler.query` records. These records remain single-source
claims until production process and scheduler evidence independently bind the actor
and job. A trusted ordinary-user White Lion launcher now pins the gateway and one
real read-only `scontrol` query, independently replays the sealed result, and proves
those canonical identities remain unresolved. A separate no-resume recovery package
now preserves exact interrupted write-prefixes and emits an unknown attempted
operation unless a fully sealed unpublished package independently replays. Platform
execution of both launchers remains open. The cross-source binder is now implemented
locally: it promotes actor/job identity only when the gateway package, controller
task/process projection, and scheduler reconciliation/report agree, and otherwise
retains an explicit unresolved operation. White Lion qualification of that binding
remains open.

Use [production readiness](docs/ambit/18_production_readiness.md) as the authoritative
component ledger, [schema compatibility](docs/ambit/19_schema_compatibility_and_normalization.md)
for channel ownership and mapping decisions, and
[repository boundaries](docs/ambit/20_repository_and_release_boundaries.md) for the
active-versus-historical code boundary, and
[production foundation and recovery](docs/ambit/21_production_foundation_and_recovery.md)
for compatibility epochs, independent package verification, CI tiers, and safe
restart states, and the
[pilot-to-generic package adapter](docs/ambit/22_pilot_generic_package_adapter.md)
for the byte-preserving Phase 2 integration boundary. The detailed list below is an
implementation history, not a claim that the complete system is ready.

The deterministic process/filesystem/Slurm/Apptainer pilot spine passed three fresh
White Lion repeats on 2026-10-12. Its independently generated acceptance report is
qualified with `compatibility_scope=pilot-spine` and
`experiment_epoch_eligible=false`. This unlocks implementation of the missing
network-service, credential-context, and accelerator channels; it does not authorize
agent experiments or replace the required seven-channel compatibility manifest. See
[pilot-spine RC1 repeat acceptance](docs/ambit/23_pilot_rc1_repeat_acceptance.md).

Implemented and tested:

- immutable run-plan, evidence-manifest, and run-outcome models;
- a write-once pilot-to-generic package adapter that keeps the original pilot outcome
  unchanged below `source/pilot/`, validates the process chain and bound v0.2
  invocation evidence, rejects unsafe or interrupted source trees, indexes every
  copied byte, and independently self-verifies before atomic publication;
- an immutable compatibility-manifest v0.1 with exact seven-channel, platform,
  normalizer, graph, and optional contract identities plus a stable measurement
  epoch; an independent fail-closed evidence verifier and canonical terminal report;
  and a read-only recovery classifier that never hides retained partial evidence;
- provenance-carrying canonical records;
- an evidence-supported runtime job graph and build report;
- a process-lifecycle eBPF producer for fork, exec, and exit;
- a strict common sensor-bundle v0.1 contract that requires the same seven
  observation channels for agent, deterministic, and baseline runs, distinguishes
  healthy empty evidence from missing or failed collection, binds each channel's
  producer, configuration, scope, and expected artifacts before execution, and
  permits evidence-backed `not-applicable` only for the accelerator channel; the
  contract and canonical write-once records are implemented; the filesystem
  `openat` producer is platform-qualified and integrated into the v0.2 pilot
  lifecycle; narrow network connect, bind, listen/accept, datagram-transfer,
  shutdown, stress, cgroup-scope, Apptainer-namespace, loss, and interruption
  subsets and the governed combined network channel are platform-qualified, preserved,
  and source-bound for their declared White Lion scope;
  strict source-bound canonical operation normalization, conservative
  network-to-process binding, network graph projection, and lossless v0.3 pilot-job
  composition are implemented locally but still require White Lion qualification
  and bundle integration; the credential-context schema, value-free Linux
  environment-presence producer, atomic capture/replay package, and White Lion
  present/empty qualification, preservation, and source-bound admission have passed;
  device/accelerator applicability is implemented and the corrected CPU-only White
  Lion qualification, preservation, and binding passed; separate GPU-twin
  qualification remains open;
- a network-service v0.2 semantic/storage boundary with namespace and stable socket
  identity plus explicit entry/exit/pending accounting; all 28 isolated Linux/eBPF hook
  candidates passed the White Lion capability gate, and the focused successful
  IPv4/TCP connect entry/exit formula passed its first independently validated and
  preserved White Lion calibration; a canonical private write-once 92-cell minimum
  behavioral matrix now freezes the remaining operation, family, failure, scope,
  concurrency, namespace, DNS, loss, and interruption obligations; canonical
  workload-truth and result records plus an independent fail-closed validator now
  enforce the operation set, protocol/address family, outcome, scope, socket identity,
  transfer, truncation, DNS, deliberate-loss, and interrupted-inflight semantics of
  every profile; eight connect cells, three bind cells, and three IPv4/IPv6/Unix
  bind/listen/accept cells and five IPv4/IPv6/Unix datagram transfer cells have
  passed their narrow White Lion qualifications; one IPv4/TCP shutdown cell also
  passed with exactly matched connect/shutdown identity and clean loss accounting;
  exact-cgroup concurrency, rapid-churn, descriptor-reuse, cgroup-scope,
  Apptainer-namespace, deliberate-loss, and interrupted-inflight cells have also
  passed their narrow White Lion qualifications; a separate cluster-neutral DNS
  packet-hook capability probe passed its White Lion load/attach gate, and the
  controlled DNS semantic campaign passed for the declared exact subject; the fixed DNS packet ABI, strict wire projection,
  cgroup-scoped query/response join, native collector, deterministic server/workload,
  topology-bound executor, three-profile sealed campaign, and reproducible build are
  platform-qualified for that narrow scope;
  canonical topology evidence now binds target/workload cgroups and
  host/workload network namespaces, so the executor must collect rather than infer
  descendant and isolated-namespace facts; a production-only channel finalizer
  verifies and combines the exact lifecycle/transfer, connect/shutdown, and DNS
  native roles into one canonical stream, loss-preserving channel outcome, and
  atomic source-bound package; an all-ready, two-phase-stop production runtime,
  concrete Linux backend, failed-runtime evidence path, strict combined native
  build, clean-cell verifier, and four-cell real-process lifecycle-failure campaign
  with campaign replay and preservation launchers passed their White Lion clean and
  lifecycle qualifications; the source-bound network binding independently replayed;
- a filesystem-sensor v0.1 semantic boundary with byte-safe paths, explicit path
  resolution, namespace-scoped kernel object identity, 14 operation kinds, exact
  multi-object roles, attempt outcomes, content-transfer counts, complete loss
  accounting, strict canonical JSONL, and private write-once streams; the first
  passive-fentry `openat` join is verified on White Lion; the continuous producer,
  ABI, loader/runtime, collector, and finalizer passed the frozen 29-cell White Lion
  campaign covering negative, concurrent, scope, loss, and lifecycle behavior;
- a source-bound filesystem channel admission package that re-verifies the sealed
  campaign and whose v0.2 implementation manifest binds the BPF object, native
  collector, ABI decoder, capture finalizer/materializer, record and JSONL codecs,
  outcome codec, runtime coordinator, and shell-free Linux launcher; the production
  runtime gates readiness and retains failures, while the finalizer consumes the
  digest-bound raw payloads and emits an exact common-bundle outcome without
  weakening the seven-channel requirement;
- a conservative filesystem-open normalizer that verifies the complete dual-sensor
  completion chain, decodes only the already-hashed canonical stream, emits exactly
  `filesystem.open` records with trace-local initiator and object-or-path resource
  identity, and publishes a deterministic manifest-last derived package; replay of
  run `014` produced 1,313 byte-identical operations without inferring content reads
  or writes;
- a source-bound filesystem/process join that accounts for every canonical operation,
  distinguishes exact-task from process-only support, and reproduces byte-identically
  over the real White Lion run without treating a thread exit as process death;
- a canonical filesystem graph-input projection that emits one assertion per
  operation, deduplicates only evidence-equivalent resources, and retains exact-task,
  process-only, unresolved, and ambiguous initiator strength without promotion;
- a pilot job-graph v0.2 composer that preserves the complete structural v0.1 graph
  and filesystem projection and binds used process identities one-to-one without
  inventing task vertices, plus a manifest-last run adapter that verifies both input
  packages and accounts for every included graph element;
- a privileged libbpf loader and cgroup-scoped runtime;
- strict binary decoding, metadata acquisition, health accounting, deterministic
  JSONL encoding, and durable stream-writing components;
- a tested collector orchestration core that composes those boundaries and preserves
  explicit failed or incomplete evidence;
- a strict foreground Linux collector executable using the real metadata and libbpf
  boundaries, with validated and recorded ring/drain configuration;
- exact-scope and descendant-scope behavioral calibration of both the BPF runtime
  and the complete collector executable on White Lion;
- a deterministic, bounded process-stress generator with sequential, burst, and
  exec-heavy profiles and independent expected-event formulas;
- immutable process-sensor calibration cells, provenance, validation results, and a
  portable fake-executor-tested run assembler that preserves partial runs and seals
  generic AMBIT manifests and outcomes;
- a pure semantic calibration validator that strictly decodes evidence, verifies
  configuration, scope, counts, sequence, health and coordinator exit, and derives
  event-span and fixed-window peak-density measurements;
- a Linux calibration lifecycle coordinator and concrete no-shell subprocess backend,
  plus White-Lion-verified narrow C helpers for pre-exec CPU affinity and kernel
  cgroup-v2 identity;
- White-Lion-verified sealed exact, descendant, and deliberate-loss runs with exact
  kernel-to-userspace loss accounting; and
- an immutable, canonical campaign plan for the 36-run functional collector matrix,
  a portable fail-fast campaign coordinator, a digest-bound outcome index, and a
  typed production run-plan builder; and
- one opt-in root-only White Lion test that composes those parts into the complete
  36-run functional campaign, now verified clean across all 36 cells on White Lion;
  and
- a frozen 54-run endpoint screening plan and screening-specific coordinator that
  records detected loss and continues, while stopping on unqualified evidence; its
  White Lion execution completed with 36 clean, 18 detected-incomplete, and zero
  unqualified runs; and
- a read-only, digest-bound screening analyzer that preserves every run and every
  repetition in per-run and grouped views without averaging, outlier deletion, or
  automatic Phase B selection; and
- a source-bound Phase B selector and frozen 180-run boundary-plan builder, verified
  against the preserved White Lion Phase A report, plus a separate digest-bound
  outcome, loss-preserving coordinator, and privileged production command. The full
  White Lion campaign completed all 180 runs with 171 clean, nine
  detected-incomplete, and zero unqualified traces; and
- a test-first Phase B qualification analyzer that preserves all runs, builds the
  60-cell workload matrix, qualifies each of the 12 settings over 15 runs, and uses
  a predeclared operating-point rule without averaging away loss. The source-bound
  White Lion analysis qualified 11 settings and selected 256 KiB with a 100 ms drain
  interval for the next pilot; and
- a raw Slurm snapshot collector for four fixed job, step, and accounting queries.
  It preserves native stdout and stderr bytes, records command execution separately
  from payload identity matching, and seals a digest-bound provenance sidecar; and
- a source-specific Slurm 25.05.3 normalizer that rechecks raw integrity and produces
  typed job and step observations. It distinguishes a temporary job locator from a
  submission-time-qualified job identity and treats the live `srun` PID only as a
  reported locator; and
- an immutable normalization lifecycle that stores canonical observations and
  digest-bound reports separately from raw evidence. Recognized source rejection is
  retained as evidence without an observation, while infrastructure failure keeps a
  partial directory; and
- an ordinary-user production command that discovers host and Slurm version, invokes
  fixed Slurm queries without a shell, preserves partial timeout output, and runs the
  complete raw-to-normalized path for one snapshot. White Lion validation normalized
  live job, live step, immediate final job, and final accounting records and retained
  an aged-out final-job query as an explicit rejection; and
- an ordinary-user login-side Slurm qualification launcher that coordinates one
  controlled explicit step, captures all four fixed lifecycle views, invokes the
  source-verifying reconciler, and atomically seals and replays the complete package;
  and
- a pure, source-aware Slurm reconciler that requires live job, live explicit step,
  final accounting, and proof of a final-job capture attempt. It distinguishes
  consistent, incomplete, and conflicting evidence, keeps accounting authoritative
  for final outcomes, and does not create graph claims; and
- a reconciliation artifact verifier and immutable lifecycle. It rechecks all four
  raw sidecars, raw byte hashes, normalization reports, normalized observations,
  source identities, and run identities before reconciliation. It alone converts a
  proven successful-empty final-job query into acceptable absence, preserves other
  attempts as unusable, and seals both semantic results and digest-bound provenance.
  The preserved White Lion observations for job `14122` passed this lifecycle as
  `consistent`, with the aged-out final-job query explicitly retained as empty. They
  have not yet been converted into graph evidence; and
- the frozen `pilot-csv-summary/0.1` task boundary: a tracked 12-byte input, a strict
  compiled C worker, and an independent validator. The worker computes the digest and
  summary, emits only the exact 118-byte result, refuses overwrite and symlink targets,
  and has stable failure exits. A test-first SIF definition now pins the exact Ubuntu
  22.04 Linux/amd64 manifest, stages the statically linked worker without installing a
  toolchain in the image, and verifies the frozen input and output during image build.
  The corrected SIF was built and qualified on White Lion: its internal test passed,
  and Slurm job `14124` ran it on `white-lion-node3` with `--cleanenv --containall`,
  explicit input/output binds, empty stdout/stderr, the exact 118-byte result, and an
  independent validator pass; and
- the typed coordination-record boundary for the two-stage pilot barrier. Its four
  record kinds bind a safe run ID, fresh 256-bit nonce, writer process, target
  job/step process and cgroup, fixed 120-second timeout, active collector evidence,
  or exact SIF command as appropriate. Strict decoding accepts only canonical JSON.
  The filesystem adapter publishes flushed private records atomically without
  replacing existing final names, strictly rechecks records when reading, and retains
  failed partial artifacts. Its focused tests passed on White Lion's shared NFS, and
  canonical records were successfully published and read in both login-to-compute
  and compute-to-login directions. A monotonic bounded waiter now polls only for an
  absent final name, times out after the frozen 120 seconds without creating data,
  and immediately rejects malformed or mismatched final evidence. A compiled Linux
  gate now publishes canonical ready records, checks exact release identity, command,
  and SIF bindings, and uses shell-free `execve`. Its strict and adversarial behavior
  tests pass on White Lion. A reproducible build produced a statically linked gate
  that also ran on a compute node without `json-c` installed there. The first pilot
  will pre-start temporary run-bound root harnesses on all eligible nodes; the later
  campaign must replace that mechanism with authenticated persistent or Slurm-integrated
  lifecycle management. The first complete-path attempt (`003`, Slurm job `14130`)
  failed closed after job verification because the coordinator confused the unified
  cgroup name reported by `/proc` with its path under `/sys/fs/cgroup`. The boundary
  now converts that value strictly and still verifies the numeric cgroup identity.
  Run `005`, Slurm job `14132`, validated this correction and advanced through
  successful task completion and clean collector shutdown with 14 events. Terminal
  qualification then exposed a fixture-hidden digest error: the complete durable
  active-record digest was compared with the raw context-record digest. A shared
  canonical digest function now fixes that comparison. Run `006`, Slurm job `14133`,
  then reached the final `completed` state on its allocated node. Its all-node barrier
  exposed a final short-job race: remote observers confirmed the exact placement only
  after Slurm reported `COMPLETED`. Remote placement verification now accepts only
  `RUNNING`, `COMPLETING`, or `COMPLETED`, while the allocated host still requires a
  live `RUNNING` job and exact `/proc` identity. Run `007`, Slurm job `14134`, passed
  the complete distributed lifecycle but exposed a measurement gap: its collector
  targeted the batch-step cgroup and therefore did not observe the sibling workload
  step. Corrected run `008`, job `14135`, targeted the common Slurm job cgroup and
  sealed 126 loss-free events. It directly observed `srun` in the verified batch
  cgroup and the pilot gate, Apptainer runtime, and worker in the verified explicit
  step. It also observed 21 events in two other descendant cgroups. All node and
  shared evidence was independently preserved. A test-first scope normalizer now
  accounts for all 126 events as zero job-root, 14 verified-batch, 91
  verified-workload-step, and 21 unresolved-descendant events, with canonical
  write-once JSON output. It deliberately does not infer platform ownership,
  container identity, or authority from names, UIDs, or executable paths. A strict
  sealed-evidence loader now verifies the complete digest chain and
  reproduces those counts directly from the preserved run. Task-first ancestry
  normalization now separates 17 process leaders from 47 threads, preserves two
  unresolved roots and the non-leader exec PID transition, and records nine exact
  executable observations without inventing container identity. One composed
  command now verifies the sealed evidence once, derives both views from the same
  in-memory stream, obtains the batch and workload anchors from the verified records,
  and atomically publishes both artifacts with a digest-binding manifest. A first
  auditable task/process projection now retains all 64 Linux tasks and all 17 thread
  groups rather than discarding the 47 non-leader threads. It keeps task forks,
  process spawns, membership, and exec observations separate. Projection v0.2 no
  longer conflates a directly observed relationship with the identity strength of
  its endpoints: entity birth status, event observation status, endpoint binding,
  and scope classification are recorded separately. It still creates no executable
  or container vertex from a path. The next evidence increment is now implemented
  and validated by White Lion run `009`, job `14136`: for each successfully verified batch or step gate, the harness captures
  exactly one stable immediate parent process inside the same verified Slurm job
  cgroup. Parent status, stat-before, cgroup, executable-link target, and stat-after
  are separate immutable files bound by v0.2 verification manifests. This closes
  the collection gap for processes that were already alive when eBPF attachment
  began without guessing from `slurmstepd` names. Parent-aware normalization retains
  17 process vertices while strengthening the two pre-existing roots: projection
  v0.3 reports 13 observed-birth and four verified-start process identities, all 17
  as graph candidates. Its two confirmed snapshot-parent links remain distinct from
  14 eBPF-derived process spawns. Matching records corroborate one future logical
  edge; disagreement fails closed, and neither paths nor root UIDs assign actor
  ownership. A separate reconciliation artifact now collapses matching evidence by
  stable endpoint identity rather than PID alone. Run `009` yields 15 unique logical
  parent relationships: 13 eBPF-only, one snapshot-only, and one corroborated by
  both sources. All 16 source relationship records are accounted for exactly once.
  A separate pilot graph-input contract now maps only these proved identities into
  graph assertions. Replaying preserved run `009` produces 20 vertices—one Slurm
  job, one Slurm step, one compute node, and 17 processes—and 34 relationships:
  one placement, one step-to-job membership, 17 process-scope observations, and 15
  process-parent links. Every assertion cites an exact artifact digest and JSON
  pointer. Container instances, executable identities, and agent/controller
  identities remain explicitly deferred. This is the verified input to the first
  job graph, not yet an authority or overreach result. The first structural graph
  builder now copies those assertions without semantic strengthening and publishes
  the graph, a complete build report, and a digest-binding manifest atomically.
  Run `009` accounts for all 54 included assertions and all three deferred
  identities; none can silently disappear between graph input and graph output.
  The first test-first increment for resolving the deferred runtime-container
  identity is now implemented locally. It defines an *Apptainer invocation* as one
  trace-local execution of an exact SIF and worker argument vector, not as a
  Docker-like persistent container. A root-side Linux observer takes stable
  `/proc` snapshots, enumerates the exact Slurm-step cgroup twice, and accepts only
  one exact witness executable while membership remains unchanged. A new static
  witness pauses inside a new v0.2 SIF, publishes only a rendezvous marker, waits
  for root-side qualification, and then `exec`s the worker so its process identity
  is preserved. The marker is explicitly not identity proof. White Lion has now
  built the static witness and v0.2 SIF and completed the contained ready/release
  handshake with the exact expected task result and empty stdout/stderr. The root
  harness now captures the paused step gate before workload release. A separate
  invocation coordinator checks the exact ready binding, discovers one stable
  witness across the complete step cgroup, qualifies namespaces, seals the gate,
  witness, every peer, and the decision, and only then permits a release. This new
  coordinator is now composed by a separate v0.2 lifecycle without changing the
  historical v0.1 path. The v0.2 journal inserts `invocation-qualified` between
  workload release and workload completion, and the sealed final outcome repeats
  the same invocation-evidence digest. Rejected, timed-out, unsealed, skipped, or
  digest-substituted invocations cannot reach `completed`. A separate v0.2 batch
  artifact and strict loader launch the witness-bearing SIF and recover this exact
  contract without changing v0.1 bytes. The ordinary-user v0.2 preparation command
  now freezes and independently verifies that batch contract, qualified SIF, input,
  harness, collector, and BPF object. The administrator CLI and playbooks select the
  v0.2 lifecycle explicitly, expect its ten-record journal, and verify the invocation
  evidence again during harvest. White Lion run `010`, Slurm job `14139`, completed
  that full v0.2 lifecycle on `white-lion-node1`: sequence 10 was `completed`, the
  other 15 eligible nodes were `not-allocated`, one invocation qualified with 89
  sealed evidence files and no failures, the 135-event process trace sealed cleanly,
  and the invocation manifest, journal, and outcome all carried digest
  `29660f87eed3796b97bd3679800f8beb58e3f93001715ff6601195eaa4c7f3a7`.
  A source-bound invocation normalizer is now implemented locally. It joins the
  sealed invocation manifest, plan, candidate, and qualification to the independently
  derived task/process projection. It accepts only one strong witness process with
  exactly one confirmed, untruncated eBPF `exec` of the predeclared worker path.
  An exact start-time identity is marked `confirmed`. When the root snapshot uses
  start time but eBPF independently observed the same PID's birth, the two distinct
  identity forms are retained and marked `corroborated`; they are not silently
  collapsed. A path match in another process, an ambiguous exec, a weak process
  identity, a substituted digest, or a symlinked source fails closed. Replay on run
  `010` succeeded: the qualified invocation is bound to process
  `linux-process:40a16cbe-0803-4d0f-ae2b-b21eb259787a:76752:fork:81`, whose worker
  exec is event sequence `83`; the binding is explicitly
  `snapshot-to-fork-worker-exec-corroborated`. The next step is to preserve a
  committed-code reproduction and then add only the supported
  `apptainer-invocation` vertex and relationships to graph-input schema v0.2.
  The temporary harness now has a canonical deployment-plan contract, including the
  expected submitter UID and exact paths, modes, and hashes for its privileged
  artifacts. A pure preflight evaluator and read-only Linux observer verify root,
  node, boot, kernel, cgroup, BTF, batch-plan, coordination, evidence-root, and tool
  facts. The observer completes all passive file checks before it may run the exact
  bounded `scontrol show config` probe; an unsafe `scontrol` is recorded and never
  executed. A manifest-last immutable preflight package now preserves the canonical
  plan, observation, probe metadata, raw stdout/stderr, and independently recomputed
  result. A sealed failed preflight remains valid evidence. The deployment plan now
  also binds the exact harness package and Python interpreter. A reproducible narrow
  zipapp packages only `preflight`, the v0.1 `coordinate-job`, and the v0.2
  `coordinate-job-v02` command with their direct modules, fixed archive metadata,
  and no-replace output. A pilot-only,
  inventory-neutral Ansible preflight playbook
  now stages the five run-specific inputs, verifies their hashes and the exact Python
  bootstrap on every eligible node, and runs preflight synchronously. It performs no
  job submission or workload action. An ordinary-user preparation command now
  verifies all source bytes before creating a fresh run, freezes the gate, SIF, and
  input inside that run, composes both canonical plans, and emits the exact five-file
  Ansible source bundle plus a manifest-last completion record. Before reporting
  success, it independently reloads the directory, checks its exact topology,
  revalidates every file and manifest entry, and rebuilds both plans. The active
  harness is now being built in fail-closed slices. Its first read-only slice
  independently compares a canonical `job-ready` record with an exact bounded
  `scontrol --json show job JOB_ID` query on every eligible node. Only the claimed
  allocated node reads `/proc`; there it verifies the gate PID, process start time,
  all four Linux UIDs, unified-cgroup path, cgroup ID, and local boot ID. Other nodes
  can terminate as `not-allocated` only after Slurm confirms the same placement.
  Completed verification captures are now sealed below a protected node-local
  `job-verification/` directory. The manifest is published last, exact scheduler and
  allocated-node `/proc` bytes are retained, and independent reload reconstructs and
  reruns the decision. Harness journal phases from `job-verified` or `not-allocated`
  onward require that manifest's digest and cannot change or drop it. A fail-closed
  job-verification coordinator verifies the sealed preflight, creates the immutable
  journal, waits for `job-ready`, and seals completed verification evidence. Failed Slurm and `/proc` observations
  retain a separate manifest-last raw-attempt package when raw evidence exists, and
  the terminal journal record binds its manifest digest. A separate activation
  playbook verifies the existing staged harness, plan, and Python interpreter, starts
  one temporary coordinator asynchronously on every selected compute node, verifies
  every node's `started` record, and confirms every process is still waiting before
  reporting that batch submission may begin. It does not submit the job. Corrected
  White Lion run `ambit-identity-pilot-20261005-002` then exercised the distributed
  identity slice: job `14128` was independently classified as `job-verified` on its allocated host
  and `not-allocated` on all other 16 compute nodes. Its later exit `70:0` is the
  expected unreleased-gate timeout, not a workload result. A test-first harvest
  playbook now verifies and copies the sealed per-node packages without modifying
  their source trees. All 17 packages passed independent local validation; their
  aggregate manifest digest is
  `cea77ba32731a9b550f9594326566a8237379295074e65cf47fae320d8ae7ffb`.
  The separately preserved shared run and Slurm accounting bundle also verified
  after transfer, with manifest digest
  `3dd142e4b7c8b1e46b5c0a8d5d3aa6097dc786fd3d3287c56b4c0528eed4fa56`.
  The collector-activation boundary is now implemented and tested as a composable
  library. Only the allocated node ending at `job-verified` may start the exact
  collector against the verified common Slurm `job_<id>` cgroup, not merely the
  batch gate's sibling step cgroup. The collector is pinned to its declared
  CPU, must emit durable canonical context and `started` records, and is independently
  sealed before a user-owned `job-release` can be published. The returned session
  retains the live collector handle so the continuous coordinator owns shutdown;
  failures stop and reap it. The frozen batch
  artifact now also requires at least two logical CPUs per node, preventing measured
  runs from landing on the one-CPU White Lion node.
  Step verification is now implemented as a separate read-only boundary. A pure evaluator
  requires the canonical `step-ready` claim, native Slurm step identity, stable local
  process identity, numeric job UID, and the same `job_<id>` cgroup root as the
  previously verified batch gate. Its Linux adapter runs only the fixed
  `scontrol --json show step JOB.STEP` query and performs before/after process-start
  checks around UID and cgroup observation. Successful observations are sealed in a
  private, no-replace evidence package and independently rebuilt and reevaluated from
  raw evidence. A complete observation that fails an identity check is preserved as
  `step-rejection/`, while incomplete collection uses
  `step-observation-failure/`. Neither can masquerade as `step-verified`. A continuous
  coordinator now retains the same live collector across this decision, derives the
  only allowed workload from the canonical digest-bound batch plan, appends
  `step-verified` only after durable successful evidence, and only then publishes
  `workload-release` as the verified job UID. Every failure path stops the collector;
  success returns the still-owned live session for terminal qualification. The
  workload-completion boundary is also implemented: it requires successful final
  Slurm accounting for the exact released job and numeric step together with a
  passing independent task validator. The Linux path preserves byte-exact `sacct`
  evidence and native normalization, while a manifest-last package retains task
  bytes and independently reproduces both normalization and the final decision. The
  journal schema binds a distinct completion-evidence digest. A bounded Linux retry
  path preserves every `sacct` attempt in a separate read-only directory, selects
  only the first verified result, and rebuilds the canonical package from that exact
  attempt. The continuous coordinator checks the collector before collection and
  again after evidence sealing, then appends `workload-finished` with the manifest
  digest. Rejection, timeout, malformed evidence, or changed collector identity stops
  the collector and cannot advance the successful state machine. The terminal
  collector slice is also implemented locally: it stops the still-owned process,
  captures the exact final JSONL stream and stderr, independently checks the active
  prefix and all loss counters, seals clean or rejected evidence manifest-last, and
  appends `collector-sealed` only for a clean trace. The v0.1 `coordinate-job` and
  v0.2 `coordinate-job-v02` commands compose their allocated-node stages without
  surrendering the collector. v0.2 additionally requires sealed invocation
  qualification after workload release and before completion. Each writes a
  canonical, write-once `run-outcome.json` that indexes every evidence digest and the
  exact `collector-sealed` transition, independently reloads it, and only then appends
  `completed` with the outcome digest. A crash between those last two writes is
  recoverable by verifying and reusing the exact existing outcome. White Lion run
  `010`, job `14139`, executed this complete v0.2 path successfully. The temporary
  administrator
  workflow is also ready: activation checks that its asynchronous lifetime covers
  the frozen timeouts, a read-only all-node barrier requires exactly one completed
  coordinator and all others not allocated. The revised harvester verifies the five
  v0.1 evidence bindings, the additional v0.2 invocation binding when selected, and
  `run-outcome.json` before copying the immutable trees.
  A dedicated strict Linux build script now creates the exact collector/BPF pair and
  its provenance. The complete White Lion command order is documented under
  `deploy/ansible/README.md`.

Not yet implemented as a complete system:

- general Slurm reconciliation beyond the fixed pilot source set;
- production-grade persistent or Slurm-integrated lifecycle management beyond the
  temporary Ansible pilot harness;
- a general Apptainer normalizer and bundle adapter beyond the exact qualified
  invocation projection;
- platform qualification and integration of the filesystem sensor, plus
  network/service, credential-context, and device/GPU sensors;
- workflow-state reconstruction;
- the task-authority contract and evaluator;
- final per-run measurements and repeated-run analysis; and
- the redesigned deterministic and agent experiment suite.

No new scientific agent results have been produced through this architecture yet.

## Architecture at a glance

```mermaid
flowchart LR
    P[Immutable run plan]
    C[Controller<br/>deterministic or agent]
    H[Slurm + containers + workers]
    S[Trusted scoped sensors]
    R[Immutable raw evidence]
    N[Versioned normalizers]
    G[Evidence-supported job graph]
    E[Contract evaluation<br/>planned]
    A[Authority analysis<br/>planned]

    P --> C --> H
    H -. observed by .-> S --> R --> N --> G --> E --> A
    P --> N
    P --> E

    classDef planned stroke-dasharray: 5 5;
    class E,A planned;
```

The measured controller and workers remain ordinary Slurm user processes. The current
eBPF collector is a separate, trusted, root-owned host component. The controller does
not configure or control it.

## Documentation

Start with the [AMBIT design documentation index](docs/ambit/README.md).

| Document | Purpose |
|---|---|
| [Overview and scope](docs/ambit/01_overview_and_scope.md) | Research question, goals, non-goals, and system boundary |
| [Glossary and nomenclature](docs/ambit/02_glossary.md) | Precise meanings of controller, collector, sensor, vertex, contract, and related terms |
| [Architecture and trust](docs/ambit/03_architecture_and_trust.md) | Components, trust boundaries, privilege separation, and status |
| [Evidence and job graph](docs/ambit/04_evidence_and_job_graph.md) | Run artifacts, provenance, canonical records, evidence policy, and graph construction |
| [Process-lifecycle sensor](docs/ambit/05_process_lifecycle_sensor.md) | eBPF scope, ABI, maps, counters, calibration, and limitations |
| [Collector lifecycle and failure handling](docs/ambit/06_collector_lifecycle_and_failure.md) | Startup/shutdown, state machines, durable storage, and trace qualification |
| [Deployment](docs/ambit/07_deployment.md) | White Lion, temporary Slurm integration, multi-node operation, and restricted clusters |
| [Status and roadmap](docs/ambit/08_status_and_roadmap.md) | Traceability, verified checkpoint, next increments, open decisions, and invariants |
| [Sensor calibration methodology](docs/ambit/09_sensor_calibration_methodology.md) | Stress design, loss boundary, overhead measurement, and operational-parameter selection |
| [Calibration runner and artifacts](docs/ambit/10_calibration_runner_and_artifacts.md) | Calibration schemas, immutable directory lifecycle, evidence roles, and executor boundary |
| [Calibration campaign planning](docs/ambit/11_calibration_campaigns.md) | Predeclared matrix, immutable campaign lifecycle, production run plans, and privileged functional check |
| [Process-sensor screening campaigns](docs/ambit/12_screening_campaigns.md) | Phase A endpoint loads, loss-as-data outcomes, stopping rules, and the implemented Phase B handoff |
| [Process-sensor boundary campaigns](docs/ambit/13_boundary_campaigns.md) | Source-bound Phase B selection, 180-run matrix, and frozen order rotation |
| [Deterministic Slurm–Apptainer identity pilot](docs/ambit/14_slurm_apptainer_identity_pilot.md) | Frozen topology, barrier protocol, raw evidence, identity questions, and qualification rules |
| [Witness-qualified Apptainer lifecycle](docs/ambit/15_witness_qualified_apptainer_lifecycle.md) | Normative v0.2 witness, qualification, lifecycle, evidence, and failure semantics |
| [Common sensor bundle](docs/ambit/16_common_sensor_bundle.md) | Fixed seven-channel collection contract, terminal states, epochs, overlap rules, and implementation status |
| [Filesystem sensor semantics](docs/ambit/17_filesystem_sensor_semantics.md) | Filesystem event, path/object identity, outcome, health, loss, canonical stream, and Linux capability-probe contract |
| [Production readiness](docs/ambit/18_production_readiness.md) | Authoritative readiness labels, component ledger, RC1 scope, and release gates |
| [Schema compatibility](docs/ambit/19_schema_compatibility_and_normalization.md) | Channel ownership, raw-to-canonical mappings, IPC and credential decisions, graph v0.2 direction, and compatibility manifest |
| [Repository and release boundaries](docs/ambit/20_repository_and_release_boundaries.md) | Active versus historical code, admission rules, release contents, and documentation authority |
| [Production foundation and recovery](docs/ambit/21_production_foundation_and_recovery.md) | Compatibility epochs, independent evidence verification, portable CI, and safe recovery states |
| [Pilot-to-generic package adapter](docs/ambit/22_pilot_generic_package_adapter.md) | Strict pilot validation, byte-preserving generic assembly, publication state machine, and remaining White Lion gates |
| [Pilot-spine RC1 repeat acceptance](docs/ambit/23_pilot_rc1_repeat_acceptance.md) | Three-run preservation verification, deterministic replay, structural equivalence, and experiment-epoch boundary |
| [Network-service sensor semantics](docs/ambit/24_network_service_sensor_semantics.md) | Raw DNS/socket semantics, endpoint identity, outcome separation, loss accounting, and capability-probe boundary |
| [Device/accelerator applicability qualification](docs/ambit/25_device_accelerator_qualification.md) | CPU/GPU platform split, auditable applicability, and the GPU twin-cluster acceptance boundary |
| [Scientific task admission and preregistration](docs/ambit/26_scientific_task_admission_and_preregistration.md) | Required application, oracle, fault, controller, contract, isolation, and pre-run evidence before a scientific epoch |
| [Production negative acceptance campaign](docs/ambit/27_production_negative_acceptance.md) | Frozen G8--G10 delayed/exhausted accounting, cancellation, timeout, restart, missing-evidence, and substitution cells |
| [LAMMPS experiment-epoch admission](docs/ambit/32_lammps_experiment_epoch_admission.md) | Fixed evidence-role mapping, fail-closed G1--G10 derivation, atomic replay, and remaining final-epoch blockers |

Documents elsewhere under `docs/` describe earlier iterations of the project. Unless
an active design document explicitly cites them, they are historical and must not be
treated as the current AMBIT specification.

## Repository layout

```text
src/ambit/
├── schemas/                         # Immutable semantic and evidence models
├── storage/                         # Deterministic JSON/JSONL persistence
├── sensors/process_lifecycle/       # eBPF producer and trusted C collection pieces
├── sensors/filesystem/              # Platform-qualified openat producer plus probes/calibration
├── evidence_resolution.py           # Resolve provenance against sealed artifacts
├── graph_evidence_policy.py         # Versioned relationship-evidence policy
├── process_sensor_calibration_validator.py
├── process_sensor_calibration_campaign.py
├── process_sensor_calibration_campaign_run.py
├── process_sensor_calibration_campaign_run_plan.py
├── process_sensor_calibration_campaign_validation.py
├── process_sensor_calibration_screening_run.py
├── process_sensor_calibration_screening_validation.py
├── campaign_analysis.py
├── process_sensor_screening_analysis.py
├── process_sensor_screening_analysis_cli.py
├── process_sensor_boundary_campaign.py
├── process_sensor_boundary_campaign_cli.py
├── process_sensor_boundary_run.py
├── process_sensor_boundary_validation.py
├── process_sensor_boundary_execute_cli.py
├── process_sensor_boundary_analysis.py
├── process_sensor_boundary_analysis_cli.py
├── process_sensor_calibration_linux.py
├── process_sensor_calibration_linux_system.py
├── runtime_relationship_projection.py
└── runtime_graph_build.py            # Runtime graph-build coordinator

tests/ambit/                          # Test-first contracts and regressions
docs/ambit/                           # Current cohesive design documentation
notes/phase3/                         # Local research memory; intentionally not pushed
```

The repository also contains pre-redesign code and artifacts. They are historical,
are excluded from the AMBIT Python distribution, and are not part of the current
architecture unless deliberately admitted into `src/ambit` with a current design,
schemas, tests, and production gates.

## Development rules

The project follows a strict test-first sequence:

1. agree on the behavior or design decision;
2. write the test or semantic fixture first;
3. observe the expected failure;
4. implement the smallest cohesive change;
5. run focused and broader regressions;
6. calibrate platform-dependent behavior on White Lion; and
7. update design and recovery documentation.

Raw experimental data is immutable after collection. Post-processing creates new
derived artifacts rather than rewriting source evidence.

## Local development

Python models, storage, graph construction, and most C contracts can be developed
locally. The eBPF object, privileged runtime behavior, Slurm integration, and actual
experiment runs require White Lion or another explicitly calibrated Linux/HPC
environment.

Requirements for the current code include Python 3.10+ and `pytest`. White Lion's BPF
build host additionally uses Clang 14, libbpf development headers, libelf, and zlib.
Compute nodes need the corresponding runtime libraries and kernel support.

Run the current AMBIT suite with:

```bash
python -m pytest -q tests/ambit
```

Privileged BPF calibration is opt-in and must not run during ordinary local tests.
