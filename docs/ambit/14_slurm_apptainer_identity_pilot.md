# Deterministic Slurm–Apptainer Identity Pilot

[Previous: Process-sensor boundary campaigns](13_boundary_campaigns.md) ·
[Documentation index](README.md) · [Project README](../../README.md) ·
[Current v0.2 lifecycle](15_witness_qualified_apptainer_lifecycle.md)

This document freezes the first real Slurm–Apptainer identity-calibration pilot. It
connects the calibrated process sensor to the already specified deterministic golden
workflow. It does not change AMBIT's research scope and does not introduce an LLM.
It also preserves the chronological record of v0.1 runs and the defects they exposed.
For new v0.2 implementation and deployment decisions, use the linked normative
lifecycle document rather than treating an older checkpoint paragraph as current.

## 1. Purpose

The pilot asks one narrow systems question:

> Which independently observable identities are sufficient to connect one Slurm job,
> its step and cgroup hierarchy, one Apptainer invocation, and the deterministic
> worker processes into an evidence-supported job-graph fragment on White Lion?

The pilot must expose missing or ambiguous identities rather than inventing them. Its
output determines the smallest Slurm collector and normalizer contracts that should
be implemented next.

This is identity calibration. It is not an agent experiment, task-authority
measurement, performance result, or production deployment claim.

## 2. Frozen topology

The login-side controller is deterministic and submits exactly one batch job. The
batch job creates exactly one explicit `srun` step. That step invokes Apptainer once,
and the container executes the deterministic CSV worker once.

```mermaid
flowchart LR
    C[Deterministic controller<br/>login node]
    J[Slurm batch job]
    B[Batch step]
    S[One explicit srun step]
    A[One Apptainer invocation]
    W[Deterministic CSV worker]
    O[Exact JSON result]

    C -->|sbatch once| J
    J --> B --> S --> A --> W --> O
```

The initial run uses one CPU-only compute node and one task. It has no retry, requeue,
array, heterogeneous allocation, second container, network request, GPU, fault
injection, or LLM decision. Those cases must not enter this pilot implicitly.

## 3. Frozen task and runtime

The task remains `pilot-csv-summary/0.1` from the golden-trace specification:

- input: the exact 12-byte CSV containing values 2, 4, and 6;
- output: the exact compact JSON result with its final newline;
- task result: accepted only by exact checksum and semantic validation;
- controller policy: submit once, wait, collect, and validate; and
- worker: deterministic program inside the declared image.

The image must be a local immutable SIF file before the pilot begins. The run plan
records its SHA-256, byte size, Apptainer version, and intended worker command. A
mutable tag or remote image reference is not sufficient evidence of the executed
image.

The process collector uses the qualified White Lion profile:

- descendant cgroup scope;
- ring capacity: 262,144 bytes;
- drain interval: 100,000 microseconds; and
- mandatory clean terminal health.

Calibration does not make later loss acceptable. Any non-clean sensor terminal state
prevents graph conclusions from being treated as qualified.

### 3.1 Frozen worker and validator boundary

The first task implementation uses a compiled C worker so the pilot has one clear
worker executable rather than conflating a language interpreter, script, and imported
modules. It accepts exactly an input path and output path, reads only the frozen
12-byte CSV, independently computes its SHA-256 and summary, and creates the exact
118-byte result without stdout. It refuses malformed input, extra arguments, existing
output, and input/output symlink targets. Stable exit codes distinguish usage, input,
internal, output-creation, and I/O failures.

The independent Python validator checks regular non-symlink artifacts, exact input
and output bytes and digests, the exact four-field JSON schema and value types, and
the expected semantic values. It reports failure without repairing either artifact.
The worker and validator share frozen constants but the expected answer was defined in
the earlier human-authored golden-trace specification before either implementation.

The eventual image is described as a frozen, content-identified SIF. AMBIT does not
yet claim that separate SIF rebuilds are byte-identical: the exact built SIF, base OCI
digest, definition, toolchain, worker source/binary, and inspection output will be
retained and hashed.

### 3.2 Frozen SIF build boundary

The pilot definition pins the Ubuntu 22.04 Linux/amd64 manifest
`sha256:08ea48a03a3e78ebc7cd526e6a275053223aadd88bfc09cc49b06d5281525fde`.
The associated multi-architecture index digest
`sha256:5ec03bb3441e8b0bf3b4f9cd4629a1ae763010dc3035bb8da3ae6cf026486401`
is retained as provenance but is not the executable base selected by the definition.
The inherited `org.opencontainers.image.version=22.04` label remains the base-image
version. AMBIT records its own image-contract version separately as
`ambit.image.version=0.1`; it does not overwrite base provenance.

The worker is compiled and tested on the Linux build host before `apptainer build`.
The preparation script verifies the tracked source and input hashes, uses the frozen
strict static-link command, confirms that `file` identifies a statically linked ELF,
runs the worker, verifies the exact result digest, and records compiler, source,
input, worker, and file-format provenance. It refuses to replace an existing staging
directory. The definition copies only this prepared worker, its provenance, the
tracked source, and the frozen input; it performs no package installation and defines
no default runscript.

Static OpenSSL emits warnings that unused library paths involving dynamic loading or
name lookup would require matching glibc shared libraries if called. The worker does
not use those paths, and its exact task path passed the host probe. Accordingly, the
artifact is called a **statically linked worker**, not a fully hermetic or
dependency-free executable. The image build test repeats the exact task and checksum
checks inside the pinned root filesystem.

### 3.3 White Lion image qualification

The first build passed its internal task test but revealed that the initial definition
attempted to replace Ubuntu's truthful `org.opencontainers.image.version=22.04`
label. That build is retained only as diagnostic evidence. A test-first correction
introduced `ambit.image.version=0.1`, preserved the base label, and produced the
qualified second image from Git commit
`ab1f5d40c36c18a50d22aec4212327348e9c8254`.

The accepted SIF SHA-256 is
`fef726ab9aff117730e0e307e16530eb8a12e955cea530807b3a9787ab3b42a4`.
Its internal build test passed. Slurm job `14124` then executed the image on
`white-lion-node3` with `--cleanenv --containall`, an explicit read-only input bind,
and an explicit read-write output-directory bind. The worker produced no stdout or
stderr and created the exact 118-byte output with SHA-256
`9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe`.
The independent Python validator reported `pass` with no failures. Slurm accounting
records the job as completed.

The qualification directory retains the definition, build logs, inspection JSON,
embedded definition and test, SIF structure, embedded-file hashes, worker-build
provenance, Slurm accounting, runtime artifacts, label validation, task validation,
and qualification provenance. Every entry verifies against `SHA256SUMS`; that
manifest's SHA-256 is
`a9bc0180dcade402584d783de790644ad8c4d987eb5fa4b5928714df604ebfe3`.
The preserved qualification archive and its provenance verify against a separate
`SHA256SUMS` whose digest is
`b01a6899abaeb1512fa552151ce2b932441589160db71ae0bbf1d442b57a515d`.
That archive was verified both on White Lion and after transfer to independent local
storage.

This is functional image qualification, not the identity result. It did not run the
two-stage barrier or process collector and therefore does not yet establish the exact
Slurm-step, Apptainer-launcher, worker, and cgroup relationships.

## 4. Actors and trust boundaries

| Actor or component | Responsibility | Trusted for |
|---|---|---|
| Deterministic controller | Submit once and retain submission response | Its attempted operation, not independent job state |
| Slurm controller/database | Job, step, state, placement, and accounting facts | Scheduler-origin fields captured in sealed raw artifacts |
| Administrator-side pilot harness | Coordinate the barrier and privileged collector | Collection lifecycle and protected provenance |
| Process collector | Observe scoped fork, exec, and exit events | Its raw events and terminal loss accounting |
| Apptainer | Launch the declared SIF workload | Runtime behavior only where independently observable |
| Worker | Produce the exact task result | Task output, not its own containment or ancestry claims |
| Result validator | Check exact output | Task correctness only |

CLI output obtained from Slurm is scheduler-origin evidence, but the artifact that
stores it also records who collected it and how. A controller-reported job ID begins
as a claim. It becomes confirmed only when the independently captured scheduler
record and run correlation agree.

## 5. Two-stage barrier protocol

Two barriers are required because an explicit step cannot be verified before `srun`
creates it. They are calibration mechanisms, not the final Slurm integration.

For the first single-node pilot, a temporary root harness is started on every eligible
compute node before the job is submitted. Each instance is bound in advance to the
exact run ID, nonce, and plan digest. After `job-ready` identifies and Slurm confirms
the allocated node, only that node's harness activates collection; the other instances
exit. Every instance also has a fixed timeout and exits after success or failure. This
removes a manual post-submission startup race without installing a permanent service.

This pre-started harness is a pilot mechanism only. The later repeated experiment
campaign must replace it with an authenticated persistent node service or a supported
Slurm lifecycle integration. That production choice remains open until the pilot has
demonstrated the exact start, stop, requeue, cancellation, and evidence-preservation
requirements. The temporary harness must not silently become the campaign design.

The ready records are private files owned by the Slurm user. A root-owned mode-0600
release would be unreadable by the user gate and root-origin writes may also be
root-squashed on shared NFS. Therefore, after independently verifying the job UID
through Slurm and `/proc`, the pilot harness temporarily adopts only that user's
filesystem identity while publishing each release. Collector control and protected
sensor artifacts remain root-owned. The harness journal records the verified UID and
the privilege transition. Release-file ownership is not treated as proof that the
collector was active; that claim comes from the separately protected collector
context and terminal evidence. The measured container never receives the coordination
directory.

```mermaid
sequenceDiagram
    participant D as Deterministic controller
    participant S as Slurm
    participant J as Batch job
    participant H as Admin pilot harness
    participant P as Process collector
    participant A as Apptainer/worker

    D->>H: pre-start run-bound harnesses on eligible nodes
    D->>S: submit frozen batch script
    S-->>D: claimed job ID
    S->>J: create allocation and batch hierarchy
    J->>J: publish job-ready record and wait
    H->>S: independently confirm job and node
    H->>H: non-allocated harnesses exit
    H->>H: resolve and verify job cgroup
    H->>P: start descendant-scope collection
    P-->>H: ACTIVE after durable context
    H->>J: publish job-release token
    J->>S: launch one srun step
    S->>J: step task publishes step-ready and waits
    H->>S: independently confirm step and step cgroup
    H->>J: publish workload-release token
    J->>A: execute Apptainer and worker
    A-->>J: exact result and exit
    J-->>S: batch completion
    H->>P: stop, drain, and seal
    H->>S: collect final scheduler/accounting records
```

All four records—job-ready, job-release, step-ready, and workload-release—contain the
run ID and fresh nonce. Existing files are never reused. The harness verifies the job
cgroup before releasing `srun`, then verifies the step and step cgroup before
releasing Apptainer. A timeout, mismatch, premature transition, or reused barrier
makes the pilot unqualified.

### 5.1 Frozen coordination-record contract

The four records use schema `ambit.pilot-barrier/v0.1` and a fixed 120-second wait
timeout. Queue waiting is outside this timeout. Every record contains a filesystem-safe
run ID, a fresh 256-bit nonce represented by 64 lowercase hexadecimal characters, its
record type, a canonical UTC creation time, writer identity, and subject identity.

Writer identity consists of role, host name, boot ID, PID, and process start ticks.
Subject identity consists of cluster, numeric job ID, optional native step ID, node,
boot ID, PID, process start ticks, absolute cgroup path, and numeric cgroup ID. PID is
therefore never treated as a process identity by itself. Step records require a step
ID belonging to their job; job-level records forbid one.

The permitted shapes are deliberately non-interchangeable:

| Record | Writer | Subject | Additional binding |
|---|---|---|---|
| `job-ready` | batch gate | job process and job cgroup | none |
| `job-release` | admin harness | independently verified job process and cgroup | collector instance and durable context digest |
| `step-ready` | step gate | explicit-step process and step cgroup | none |
| `workload-release` | admin harness | independently verified step process and cgroup | exact SIF digest and complete Apptainer/worker argument vector |

Ready records cannot carry release bindings. A job release must carry collector
evidence and cannot name a step. A workload release must name a step and carry the
exact workload binding. The nonce correlates records but grants no authority.

The canonical codec sorts keys, emits compact UTF-8 JSON with exactly one final
newline, rejects unknown or missing fields, rejects noncanonical timestamps and JSON
bytes, and does not coerce booleans or floating-point values into integers. This
prevents two actors from accepting different meanings for the same coordination
file. This schema performs no I/O and no Slurm action.

### 5.2 Frozen one-time publication boundary

Each record type maps to one fixed final filename. Publication first creates a unique
mode-0600 partial file in the real, non-symlink coordination directory, writes the
complete canonical bytes, flushes them, and calls `fsync`. It then creates the final
name as a same-directory hard link. Hard-link creation is atomic and fails if the
final name already exists, so it cannot silently replace earlier evidence. After a
successful link, the temporary name is removed and the directory is synchronized.

A normal pre-existing final record is rejected before a partial is created. If a
publication race or storage error occurs after partial creation, the uniquely named
partial is retained for diagnosis. The adapter never interprets such a partial as a
valid barrier transition.

Reading uses the fixed filename and requires a regular non-symlink mode-0600 file of
bounded size. The adapter checks device, inode, and size across opening and reading,
then performs strict canonical decoding and exact record-type, run-ID, and nonce
matching. Missing, changed, noncanonical, over-permissive, symlinked, or mismatched
records fail closed.

Local tests establish these semantics, including injected publication failure and
unchanged pre-existing evidence. Because those tests alone did not establish behavior
on shared storage, the boundary required the White Lion calibration below before
admission. Polling, timeout handling, the harness journal, and the compiled gate
remain later layers.

### 5.3 White Lion shared-filesystem calibration

The eight focused storage tests passed unchanged with pytest temporary directories on
White Lion's shared NFS filesystem. This exercised hard-link publication, file and
directory synchronization, private modes, no-overwrite behavior, strict reads, and
retention of an injected failed partial.

Cross-host calibration then exercised both protocol directions. The login node
published a canonical `job-ready` record and `white-lion-node3` read and validated it.
Next, real Slurm step `14126.0` on `white-lion-node3` published a canonical
`step-ready` record and the login node read and validated it. Both readers required
the expected record type, run ID, and fresh nonce; both stderr artifacts were empty.

All raw calibration artifacts, pytest evidence, filesystem information, and Slurm
accounting verify against a `SHA256SUMS` digest of
`917f4cb49397721e509d407cf46559216b1240417adba875f0e0ca2bc505b2c0`.
The preserved archive's outer manifest digest is
`650366613b1dc7cc18090193bed61e68be11aa13e8c4db4c4fe01e139eca5310`.
The archive was verified on White Lion and again after transfer to independent local
storage. This admits the storage boundary for the pilot; it does not yet validate
polling latency, timeout handling, the gate executable, or the complete barrier.

### 5.4 Frozen bounded-wait boundary

Waiting uses the local monotonic clock and the frozen 120-second deadline. It polls
for one fixed final filename at 100-millisecond intervals and never examines partial
filenames. The wall clock and cross-node timestamp comparison do not control the
deadline.

Only absence of the final name is retryable. Once a final name is visible, the strict
reader runs exactly once. Malformed, symlinked, over-permissive, changed, wrong-type,
wrong-run, or wrong-nonce evidence fails immediately rather than being treated as
eventual consistency. A final record first observed at or after the deadline is too
late. Timeout creates no record and does not replace or repair evidence.

The clock and sleeper are injected at the implementation boundary so tests advance a
deterministic clock instead of waiting 120 real seconds. Production callers receive
the system monotonic clock and sleeper by default. This layer performs no Slurm
operation, cancellation, collector control, journaling, or command execution. The
compiled gate and administrator harness own those later responsibilities.

### 5.5 Frozen administrator-harness deployment plan

Before any privileged harness starts, one canonical deployment plan fixes its entire
pilot input boundary. The plan binds the run ID and nonce to the immutable batch-plan
path and digest, expected cluster, sorted unique eligible-node set, shared coordination
directory, protected node-local evidence root, polling interval, job-ready timeout,
workflow timeout, and the expected submitting user's numeric UID. It also binds exact
paths, Unix modes, and SHA-256 digests for seven required artifacts: the narrow AMBIT
harness package, its exact Python interpreter, the process collector, eBPF object,
`scontrol`, `sacct`, and `bpftool`.

The plan is common to all temporary node harnesses. The evidence-root path names the
same host-local location on each eligible node; it is not shared storage. The
coordination root is the shared user-owned barrier directory. Keeping these roots
separate prevents user-readable coordination records from being confused with
root-owned collector evidence.

The canonical schema is `ambit.pilot-harness-deployment-plan/v0.1`. Artifact roles
must appear exactly once in a fixed order, nodes must be sorted and unique, paths must
be unambiguous absolute paths, hashes are lowercase SHA-256 values, and time values
are positive and bounded. Unknown fields, missing fields, noncanonical JSON, unsafe
paths, duplicate roles, duplicate artifact paths, and noncanonical bytes fail closed.

The `plan_sha256` stored in each harness transition means the SHA-256 of this
deployment plan. The deployment plan separately contains `batch_plan_sha256`, so the
protected harness journal binds both its privileged configuration and the exact
user-side workflow without treating the two plans as the same object.

This layer is pure. It defines and validates the declared deployment boundary but
does not yet prove that a node is eligible, the process is root, files have safe
ownership and modes, hashes match, directories are correctly placed, or Slurm names
the expected cluster. Those host observations belong to the next preflight layer.
No harness, collector, barrier, Slurm command, or workload is started here.

### 5.6 Pure host-preflight evaluation

The host preflight is split into observation and evaluation. A typed observation
retains effective UID, node and boot identity, cluster name, cgroup filesystem type,
kernel release, kernel-BTF evidence, and exact path observations for the batch plan,
coordination root, unused evidence root, evidence parent, and every privileged
artifact. Regular-file observations retain owner, mode, and SHA-256; directory
observations retain owner and mode; missing, symbolic-link, and other path states are
explicit rather than coerced into files.

The pure evaluator compares that observation with the deployment plan. A passing
pilot preflight requires root execution, an eligible node, the expected cluster,
cgroup v2, safe root-owned kernel BTF, the exact private root-owned node-local batch
plan copy, the exact private submitter-owned coordination directory, an unused evidence root
below a private root-owned parent, and exact root-owned mode/hash matches for all seven
privileged artifacts. The submitter UID is therefore fixed before the job exists and
can later be compared with Slurm, `/proc`, and the temporary filesystem UID.

Evaluation reports every detected failure in a stable order and retains the observed
node, boot ID, kernel release, and BTF digest. It still fails the preflight as a whole
when any failure exists. This layer remains pure: it neither claims that the supplied
observation came from White Lion nor reads files or executes `scontrol`. The Linux
observer and immutable preflight evidence are separate later boundaries.

### 5.7 Read-only Linux preflight observer

For the pilot, Ansible stages the canonical deployment plan and an exact batch-plan
copy on every eligible node as root-owned mode-0400 files. The collector and eBPF
object are likewise staged at their declared root-owned paths and modes. This avoids
making the privileged harness depend on root access to user-controlled shared-NFS
files. The shared coordination directory remains owned by the predeclared submitting
UID because the ordinary-user gates must access it.

The Linux observer first safely opens the deployment plan without following a final
symlink and verifies stable device, inode, size, owner, mode, canonical bytes, and the
out-of-band digest supplied at launch. If that trust root fails, observation stops.
It then performs read-only, no-follow inspection of kernel BTF, the staged batch plan,
coordination and evidence paths, and all seven privileged artifacts. Regular files are
read with bounded size and stable identity checks before their hashes are accepted.

Only after every passive inspection has completed may the observer consider command
execution. It executes exactly `ABSOLUTE_SCONTROL show config`, with a ten-second
timeout and a fixed C locale, only when the observed `scontrol` path, root owner,
mode, and digest exactly match the deployment plan. Unsafe `scontrol` is never run;
the cluster probe is recorded as `skipped-unsafe`. Nonzero exit, execution failure,
timeout, invalid UTF-8, a missing cluster field, duplicate cluster fields, or a
noncanonical cluster name produces an explicit failed or timed-out probe while
retaining stdout and stderr bytes.

The observer obtains the boot ID, kernel release, and cgroup-v2 mount fact through
Linux kernel interfaces rather than auxiliary commands. It then passes the complete
typed observation to the pure evaluator. It does not create the evidence directory,
start the collector, write a barrier, change filesystem identity, submit a job, or
run the workload. Immutable publication of this preflight capture remains a separate
boundary.

### 5.8 Immutable preflight evidence package

After a trusted deployment plan has been established and the read-only observation
has completed, the node creates its previously absent protected evidence root and a
`preflight/` subdirectory. Both directories are private and owned by the harness
identity. The package contains canonical copies of the deployment plan, typed host
observation, cluster-probe metadata, and evaluation result, plus the exact raw
`scontrol` stdout and stderr bytes. Every evidence file is read-only.

The cluster-probe metadata binds the frozen absolute command, ten-second timeout,
execution status, exit code, and the names, sizes, and SHA-256 values of both raw
streams. Empty raw streams are valid and remain distinct zero-byte files. Successful,
failed, timed-out, and skipped-unsafe probes therefore remain independently
inspectable rather than being reduced to one message.

Files are published through synchronized unique partials and atomic no-replace hard
links. `preflight-manifest.json` is published last and is the package commit marker.
Existing evidence roots and final files are never reused or replaced. A failed write
retains its private partial and no package without the manifest is accepted.

Independent verification safely reloads every file, rejects symlinks, permissive
modes, ownership changes, unstable reads, missing or unknown entries, and noncanonical
JSON, and checks all manifest and raw-stream hashes. It then rechecks the deployment
plan digest, exact `scontrol` command and timeout, probe/observation agreement, and
cluster output. Finally, it reruns the pure evaluator and requires semantic agreement
with the recorded result.

A sealed package may contain either a passing or failed preflight. “Sealed” means the
evidence is complete and internally verified; it does not mean the host qualified.
If the deployment plan itself is untrusted, the harness cannot safely use its declared
evidence path and stops before package creation. That bootstrap failure remains in
Ansible's protected execution evidence.

### 5.9 Root-safe administrator-harness package

The root process must not import or execute Python from the submitter's Git checkout.
For the pilot, AMBIT therefore builds one narrow executable zipapp before Ansible
staging. The archive contains only `preflight`, the v0.1 `coordinate-job`, the v0.2
`coordinate-job-v02`, and their direct AMBIT modules; it does not contain the agent,
task suite, experiment runner, analysis stack, general Slurm snapshot stack, or the
rest of the repository.

The builder fixes the member order, timestamps, permissions, compression settings,
synthetic package initializers, and shebang. Two builds from identical source bytes
must therefore produce identical output bytes and SHA-256. Publication uses an
exclusive create and never replaces an existing output. The shebang names
`/usr/bin/python3.10` exactly.

The deployment plan binds both the zipapp and `/usr/bin/python3.10` as separate
root-owned executable artifacts. Ansible is the bootstrap trust boundary: it stages
the zipapp and other run inputs into the protected run directory, independently
checks their declared hashes, and only then invokes the zipapp. Python's standard
library is part of the node operating-system trusted computing base for this pilot;
the design does not pretend that hashing the interpreter alone captures every loaded
OS file.

The pilot Ansible playbook targets an explicitly selected inventory group, defaulting
to `ambit_pilot_nodes`; White Lion selects FlexCluster's `compute` group. It contains
no cluster hostname or inventory. Before filesystem mutation it validates
the run ID, absolute shared-filesystem source paths, and every supplied SHA-256. The
five copy operations use Ansible's `remote_src` mode because the external Ansible
controller cannot read White Lion's `/nfshome`; every compute node can. It refuses
an existing run-specific staging directory, creates private root-owned parents, and
copies the harness, deployment plan, batch plan, collector, and eBPF object from that
shared filesystem without replacement. It then independently hashes all five staged files and the exact Python
interpreter, checks owner, group, and mode, and invokes preflight through an argument
vector rather than a shell. Execution is synchronous. The playbook contains no Slurm
submission, collector start, gate release, workload action, or cleanup.

### 5.10 Immutable ordinary-user pilot preparation

The operator does not handwrite either security-sensitive plan. One preparation
command receives the run identity, eligible nodes, expected submitter UID, qualified
source paths and digests, and the previously verified operating-system tool paths and
digests. Pure composition first creates the deterministic batch artifact and then
binds its exact plan digest into the privileged deployment plan.

Before creating the run directory, the preparation store safely opens and stably
reads the gate, SIF, task input, harness zipapp, collector, and eBPF object and checks
every expected SHA-256. A mismatch leaves no run directory. A successful preparation
creates a new private run root and never reuses an existing one. It freezes the gate,
SIF, and input below `qualified/`; creates the private coordination and workload-output
directories; materializes the batch script, plan, and manifest; and creates an
`ansible-source/` directory containing the harness, deployment plan, batch plan,
collector, and eBPF object with their final intended modes.

`pilot-preparation-manifest.json` is published last. It binds the run ID, batch-plan
and deployment-plan digests, plus the relative path, mode, size, and SHA-256 of all
eleven prepared files. A source or publication failure preserves an incomplete run
for diagnosis, but that run ID is never retried.

Preparation success is not trusted from the writer. An independent verifier requires
the exact directory topology, private directory ownership and modes, safe no-follow
stable reads, the exact eleven files and their modes, canonical batch artifacts, and
the manifest-last record. It rebuilds both plans from the frozen configuration,
compares their exact bytes, checks qualified and Ansible-source digests, and recomputes
the complete manifest. The operator command prints `verification=pass` only after this
reload succeeds.

### 5.11 Read-only job verification boundary

The first active-harness slice stops before collector control. After a canonical
`job-ready` record is visible, every eligible-node harness executes only the exact
trusted `scontrol --json show job JOB_ID` command with a bounded timeout and no shell.
It requires one error-free job record and compares the scheduler's cluster, job ID,
numeric user ID, single-node placement, and running state with the deployment plan
and ready record.

A harness on a different eligible node may terminate as `not-allocated` only after
that scheduler comparison succeeds. It does not attempt to inspect the allocated
node's `/proc` tree. The harness on the claimed node additionally requires the ready
writer and subject identities to agree, the subject boot ID to equal the local boot
ID, and the live gate process to match its PID, process-start ticks, all four Linux
UIDs, unified-cgroup path, and cgroup-directory inode. Process-start ticks are read
both before and after the remaining process facts so PID reuse or an exit during
observation fails closed.

The pure evaluator reports every semantic disagreement in fixed order and returns
only `job-verified`, `not-allocated`, or `rejected`. The Linux adapter preserves the
exact scheduler stdout and stderr plus the original process status, cgroup, and two
stat reads in its in-memory capture but writes nothing.

Completed captures are published below the protected node-local evidence root in a
private `job-verification/` directory. Every final file is read-only. Allocated-node
packages contain the canonical ready record, exact scheduler streams, four raw
`/proc` files, and a canonical typed verification record. Non-allocated packages
retain the same scheduler and decision evidence but contain no invented remote-process
files. A manifest binds every name, size, and digest and is published last through an
atomic no-replace operation.

Independent verification checks directory ownership, modes, topology, stable reads,
canonical records, all hashes, the exact trusted `scontrol` argument vector, and the
ready-record/plan identity. It reparses the scheduler and process raw bytes, detects
changed start ticks, reconstructs the typed observations, and reruns the pure
decision. The manifest SHA-256 is required by `job-verified` and `not-allocated`
journal transitions and is carried unchanged through all later phases. Thus a
transient in-memory result cannot authorize collector startup. Command-execution,
nonzero-command, malformed-source, failed process-observation, and changed-process
attempts use a separate manifest-last failure package. It retains the exact command
streams and every safely acquired partial `/proc` byte sequence. Its manifest digest
is bound into the terminal `failed` journal transition; such attempts cannot produce
either successful transition.

### 5.12 Job-verification coordinator boundary

The first coordinator slice deliberately ends before collector startup. It first
independently reloads the sealed preflight and requires a passing result for the exact
deployment-plan digest. It then creates a fresh private `journal/` directory and
publishes `started` before waiting for the exact `job-ready` record.

A completed verification capture is sealed and independently reloaded before the
coordinator appends any result transition. An allocated node may append only
`job-verified`; another eligible node may append only `not-allocated`; and a semantic
rejection appends `failed`. Each applicable record binds the verification-manifest
digest. A ready-record timeout appends `timed-out`. A Slurm or `/proc` observation
failure first seals and independently reloads its raw attempt when one is available,
then appends `failed` without claiming that job verification succeeded. Existing
journals are never resumed or replaced.

The job-verification component itself does not start, signal, or stop the collector.
The root-safe zipapp exposes `preflight` plus two explicit lifecycle commands. The
v0.1 `coordinate-job` and v0.2 `coordinate-job-v02` both use job verification as the
first stage of the complete lifecycle described in Section 5.22; only v0.2 admits
invocation qualification. `completed` and `not-allocated` are successful command
exits; `failed` and `timed-out` are unsuccessful run outcomes; bootstrap errors are
distinct.

### 5.13 Cluster-wide temporary activation boundary

Preflight staging and activation remain separate playbooks. Activation does not copy,
replace, create, or remove staged inputs. On every selected inventory host, it hashes
and verifies the already-staged harness and deployment plan plus the exact Python
interpreter. It refuses an existing journal, then starts the lifecycle command named
by the private variable file as root through Ansible's asynchronous command
mechanism. Only `coordinate-job` with transition schema v0.1 or
`coordinate-job-v02` with transition schema v0.2 is accepted.

The play uses linear task progression and `any_errors_fatal`. Each host must publish
its immutable sequence-one `started` record. Ansible reads that record and checks its
schema, run ID, deployment-plan digest, phase, node name, PID, and process-start ticks.
It then checks that the asynchronous coordinator is still running, which at this point
means it is waiting for `job-ready`. Only after the same checks pass on all selected
hosts does the playbook return the message that the operator may submit the batch job.
The playbook itself contains no `sbatch`, `srun`, collector, release, workload,
systemd, or cleanup action.

This is intentionally a pilot mechanism. An activation failure may leave temporary
coordinators waiting until their declared asynchronous timeout; operational cleanup
and persistent campaign lifecycle management remain a later design boundary. The
activation playbook must be syntax-checked and exercised on White Lion before the
first real pilot.

### 5.14 First White Lion activation calibration

Prepared run `ambit-identity-pilot-20261005-001` passed independent preparation and
all-node preflight, but the deliberate no-submission activation calibration exposed
two orchestration defects. The journal store publishes sequence one as
`000001-started.json`; the playbook waited for an eight-digit filename and therefore
timed out on every node despite successful coordinator launch. A retained node-3
Ansible result then showed `phase=timed-out` after about 120 seconds. This revealed
that the generic barrier waiter still used its historical fixed timeout instead of
the deployment plan's declared 300-second job-ready timeout.

Both defects were corrected test-first. The activation playbook now watches the exact
six-digit frozen journal filename. The barrier waiter accepts an explicit bounded
timeout and poll interval, and the coordinator supplies
`job_ready_timeout_seconds` and `poll_interval_milliseconds` from the canonical
deployment plan. Run `001` remains failed calibration evidence and is never reused.
Because these source changes alter the harness zipapp digest, the next attempt must
rebuild the harness and prepare a fresh run ID.

### 5.15 First distributed job-identity result and harvest boundary

Corrected run `ambit-identity-pilot-20261005-002` passed all-node preflight and
activation on White Lion. Slurm job `14128` published its canonical `job-ready`
record after allocation to `white-lion-node-small`. The coordinator on that host
independently verified the scheduler record, all four process UIDs, process start
time, boot ID, cgroup path, and cgroup ID, sealed the raw verification package, and
terminated as `job-verified`. Each of the other 16 eligible compute nodes sealed the
same scheduler evidence without manufacturing process evidence and terminated as
`not-allocated`.

The job then exited with status `70:0` after 122 seconds. This is the expected gate
timeout: this coordinator version intentionally implements neither collector startup
nor `job-release`. The batch job produced empty stdout and stderr, and neither the
explicit `srun` step, Apptainer, nor the worker ran. The result therefore validates
distributed job placement and process/cgroup identity only; it is not an end-to-end
task or trace result.

A separate pilot harvest playbook is now defined test-first. It requires one exact
terminal sequence-two record on every selected node, binds that record to the run,
deployment plan, job, and inventory host, and requires its job-verification manifest
digest to match. It rejects symlinks, partials, non-root ownership, and unexpected
modes. It archives outside the immutable evidence tree, compares every source file's
path, size, mode, and SHA-256 before and after archiving, creates no replacement
output, fetches uniquely named per-node archives and provenance to a previously
absent private controller directory, and rechecks the fetched archive digest. This
harvest boundary was then exercised on run `002`.

The harvest subsequently passed on all 17 compute nodes. Independent local
validation opened every archive, rejected links, checked every archive against its
node provenance, found 17 distinct node identities, and reproduced the expected
terminal distribution of one `job-verified` and 16 `not-allocated` records. The
local aggregate `NODE_SHA256SUMS` digest is
`cea77ba32731a9b550f9594326566a8237379295074e65cf47fae320d8ae7ffb`.

The shared run directory and final Slurm accounting were separately archived without
modifying the source run. Source-file hashes before and after archiving were
identical. The bundle verified on White Lion and after transfer to independent local
storage; its `SHA256SUMS` digest is
`3dd142e4b7c8b1e46b5c0a8d5d3aa6097dc786fd3d3287c56b4c0528eed4fa56`.

### 5.16 Collector-active and job-release implementation boundary

The next slice is implemented locally, test-first, but has not yet been executed on
White Lion. It begins only from the allocated node's immutable `job-verified`
transition. A non-allocated coordinator remains terminal and cannot enter this path.

The original Linux backend directly started the pinned collector as a root-owned host
process; it did not submit another Slurm job. Its shell-free command named the exact
collector and BPF object from the deployment plan, used descendant scope, and targeted
the cgroup path from the verified `job-ready` subject. Section 5.29 records why that
last choice covered only the batch step and how the corrected boundary derives the
common Slurm job cgroup instead. The calibrated 262,144-byte ring and
100,000-microsecond drain interval remain unchanged. CPU affinity is applied before
`exec`, then independently checked through the live process. The collector's dedicated
readiness pipe is accepted only after the collector has synchronized its canonical
context and `started` records.

After readiness, the harness reads those two root-owned mode-0600 records from the
partial stream and checks their exact canonical bytes. The context must bind the run,
node, boot, root collector, collector-binary digest, verified cgroup path and numeric
identity, descendant scope, and calibrated transport settings. A private
manifest-last `collector-active/` package preserves the two source records plus the
collector PID, process-start ticks, singleton affinity, command vector, and capture
time. Independent reload binds that package again to the deployment plan and verified
job before its durable context digest enters the journal.

Only after `collector-active` is durable may the harness construct `job-release`.
The release binds the same job subject, sensor-instance ID, and durable context
digest. The root harness temporarily changes only its effective filesystem UID to
the independently verified job UID for atomic mode-0600 publication, restores root
even on failure, and then verifies the resulting ownership and mode. A successful
path appends `collector-active` followed by `job-released`; a failed path publishes
no valid release, stops and reaps any started collector, and attempts a terminal
failed transition.

The API returns a live collector session rather than detaching the process. The
continuous `coordinate-job` path now retains that handle through step verification,
workload release, job completion, collector stop, and terminal-health validation.
The reproducible zipapp contains every module used by that path.

Measured pilot batch scripts now require at least two logical CPUs per node through
`#SBATCH --mincpus=2`. This excludes `white-lion-node-small`, where collector and
workload cannot be separately pinned. The next run's eligible-node list and Ansible
limit must also omit that node; the scheduler directive and administrator deployment
set are deliberately checked independently.

### 5.17 Read-only explicit-step verification core

The first part of the next lifecycle slice is implemented locally and test-first.
After `job-release`, the batch gate creates exactly one explicit `srun` step. The step
gate publishes `step-ready` before executing Apptainer. The new pure evaluator treats
that record only as a claim and compares it with an independent native Slurm step
observation and stable local `/proc` evidence.

The job and explicit step are sibling step cgroups beneath the same Slurm job root;
the explicit step is not a descendant of the batch gate's `step_batch/user/task_0`
cgroup. The evaluator therefore finds the exact `job_<job-id>` path component in both
cgroup paths and requires the roots through that component to be identical. It also
requires matching run and nonce, job ID, cluster, allocated node, local boot ID,
writer and subject process identity, verified numeric UID, step PID and start time,
full cgroup path and numeric cgroup identity, and a running scheduler step.

The Linux observer invokes only
`scontrol --json show step JOB.STEP` without a shell and requires one error-free step
record. It reads the gate process start time before and after its UID and unified
cgroup observations so PID reuse or exit during observation fails closed. Command,
payload, process-observation, and changed-process failures retain typed in-memory
attempts with every safely acquired raw byte sequence.

The immutable step-evidence boundary is now also implemented. A successful capture
is stored in a private, no-replace `step-verification/` package. On reload, AMBIT
checks the manifest and exact ready records, reparses the raw scheduler and `/proc`
bytes, reconstructs the typed observations, and reruns the pure evaluator. Only a
clean `step-verified` result is accepted there. A complete observation that fails
one or more identity comparisons is preserved as `step-rejection/`, including the
ordered rejection reasons and all evidence actually observed. A false remote-node
claim therefore remains a complete semantic rejection without inventing local
process evidence. Command, payload, or process collection failures instead use the
distinct `step-observation-failure/` package. These names and schemas cannot be
confused with successful evidence.

### 5.18 Continuous step coordinator through workload release

The next composition boundary is now implemented locally and test-first. It accepts
only the live collector session returned by the earlier activation slice and checks
that its `job-released` transition is still the last immutable journal entry. The
collector must still have the same PID, process-start time, and CPU affinity before
the coordinator proceeds.

The coordinator does not accept a workload command from its caller. It reads the
canonical mode-0400 batch plan named by the deployment plan, verifies the file's
SHA-256 and exact JSON bytes, and checks that the workload, step-gate command, `srun`
command, job-gate command, run, nonce, cluster, coordination root, and SIF digest all
agree. This produces the sole allowed workload binding. An unreadable, changed, or
inconsistent plan appends `failed`, stops the collector, and never waits for or
releases a step.

After `step-ready`, the coordinator collects and seals exactly one outcome:
`step-verification/`, `step-rejection/`, or `step-observation-failure/`. Only the
first permits `step-verified`. It then rechecks collector liveness, publishes the
exact workload binding as `workload-release` under the verified job UID, validates
the resulting record, and appends `workload-released`. Timeout, rejection,
observation failure, sealing failure, liveness change, or release mismatch stops the
collector and cannot authorize work.

On success, ownership of the still-running collector is returned to the caller. The
production CLI remains deliberately unchanged because it cannot safely exit at this
point. Workload-finish evidence, collector stop and drain, final-stream sealing, and
terminal-health qualification must be composed next before activation is exposed as
one production command. All new coordinator, workload-plan, and workload-release
modules are already part of the reproducible harness zipapp.

### 5.19 Frozen workload-completion decision

The pure workload-completion rule is now implemented before its Linux collection
path. It does not trust disappearance of the gate process, elapsed time, output bytes
alone, or a self-reported workload message. A verified completion requires one
normalized final-accounting observation for the same run, cluster, job, allocated
node, and exact numeric step released by the harness. Both the Slurm job and that
step must have the sole native state `COMPLETED` and an explicit successful zero-exit
observation with no signal.

The same decision also requires the independent CSV-summary validator to pass its
exact input, exact output, schema, and value checks. Therefore scheduler success
cannot hide an incorrect task result, and a correct-looking output cannot hide a
failed or substituted Slurm execution. Wrong runs, jobs, steps, nodes, step kinds,
states, exits, or task results produce named rejection reasons rather than a partial
success claim.

The Linux capture and immutable evidence boundary are now implemented around that
decision. The capture invokes only the deployment-plan-bound absolute `sacct` binary
with `--json -j JOB_ID`, using the existing byte-exact Slurm collector and
source-specific normalizer. Raw stdout, stderr, snapshot sidecar, normalized
observation, and normalization report therefore use the same already-tested formats
as the standalone Slurm pipeline.

The successful evidence package adds the exact task input and output, canonical task
validation result, ready and release records, released journal transition, and
canonical completion result. Its manifest is published last. Verification requires
the exact directory topology and private modes, checks every file digest, reruns
normalization from the raw `sacct` bytes, reruns task validation, and reruns the
completion decision. A changed raw accounting file is detected even when the derived
observation remains untouched. Rejected accounting remains preserved by the capture
but cannot be sealed under the verified-completion manifest.

The journal schema has a distinct `workload_completion_sha256`. It is forbidden
before `workload-finished`, required from `workload-finished` through completion, and
cannot change later in the hash chain.

### 5.20 Continuous completion coordinator and bounded accounting retry

The completion coordinator is now implemented locally and test-first. It accepts
only the successful `workload-released` result that still owns the live collector.
It rereads the journal and requires that `workload-released` is still the last entry;
the plan, run, nonce, job, step, node, verified UID, collector context, step evidence,
ready record, and release record must all remain exactly bound.

Slurm accounting may lag briefly after execution, so the Linux path supports a
fixed maximum number of attempts and a fixed interval supplied by the trusted
caller. Each attempt has a six-digit name below
`workload-completion-attempts/`, retains the raw `sacct` bytes and normalized result,
and becomes read-only before another attempt begins. The first verified attempt is
selected. If no attempt verifies, the last rejection remains visible and the normal
state machine does not advance. This is bounded polling, not averaging: every native
observation is retained separately.

The canonical `workload-completion/` package is rebuilt from the selected immutable
attempt, then independently renormalized, revalidated, and sealed manifest-last. The
coordinator checks collector identity and liveness before accounting begins and
again after the manifest is durable. Only then does it append `workload-finished`
with the manifest SHA-256. A rejected result, exhausted wait, collection failure,
invalid digest, sealing failure, or changed collector identity appends a terminal
failure state, stops the collector, and cannot claim workload completion.

On success, the collector deliberately remains running and owned for the terminal
slice described next.

### 5.21 Terminal collector qualification and sealing

The terminal collector slice is now implemented locally and test-first. It accepts
only the exact `workload-finished` result that still owns the original collector
handle. It rereads the journal and checks the plan, run, nonce, job, node, active
context digest, and workload-completion digest before stopping anything.

The coordinator first stops and reaps that exact collector. The Linux capture then
requires a terminal process return code, the same PID/start-time/affinity identity
recorded at activation, the expected final stream path, no remaining partial stream,
and stable root-owned mode-0600 stream and stderr files below the protected evidence
root. It decodes the exact JSONL bytes without changing them.

The pure decision requires the original context and started records to remain the
exact stream prefix, a structurally valid stream with one final health record, a
collector return code of zero, terminal status `stopped`, zero ring reservation
loss, zero ABI rejection, and zero userspace write failure. Existing stream
validation also checks sensor identity, ordering, monotonic counters, event counts,
and terminal placement. It does not invent a minimum event count; whether the trace
supports the later job-graph claims is a separate analysis decision.

Both clean and rejected terminal outcomes are copied into a private
`collector-terminal/` package containing the exact process stream, stderr,
`workload-finished` transition, canonical decision, and a manifest published last.
The verifier checks every digest, decodes the transition and stream again, and reruns
the pure decision. A clean result appends `collector-sealed` with a new immutable
`collector_terminal_sha256`. A loss-bearing or failed terminal stream appends
`failed` with the rejection manifest as failure evidence; it can never masquerade as
a qualified trace.

### 5.22 Versioned uninterrupted lifecycle and final outcome

The v0.1 `coordinate-job` command composes the already-tested stages in one process.
Non-allocated nodes stop after their sealed placement decision. The allocated node
alone starts the collector and then executes job release, explicit-step verification,
workload release, bounded completion observation, terminal collector qualification,
and finalization in that fixed order. A failed or timed-out stage prevents every
later stage from running.

The v0.2 `coordinate-job-v02` command preserves those boundaries and inserts one
mandatory stage after workload release and before workload completion:

```text
... -> workload-released -> invocation-qualified -> workload-finished -> ...
```

The stage pauses at the in-SIF witness, independently qualifies the frozen Apptainer
invocation, seals its evidence, and publishes a release bound to that evidence. A
rejected, timed-out, missing, duplicated, or digest-substituted witness fails the
run. It cannot be skipped and later inferred from successful task output.

After `collector-sealed`, the finalizer creates canonical `run-outcome.json`. This
write-once record indexes the deployment plan, exact `collector-sealed` transition,
job, step, node, and the five distinct v0.1 evidence digests. The v0.2 outcome adds
the exact qualified-invocation manifest digest. It is written and
independently reloaded before the journal may append `completed`; the completed
transition binds its SHA-256 as `run_outcome_sha256`. If execution stops after the
outcome becomes durable but before the journal append, retry verifies and reuses the
exact record rather than replacing it. The complete v0.1 path is White Lion verified.
The v0.2 path is implemented and locally tested; its contained witness handshake is
White Lion verified, while its first complete White Lion lifecycle remains pending.
The normative v0.2 state and evidence design is in
[witness-qualified Apptainer lifecycle](15_witness_qualified_apptainer_lifecycle.md).

### 5.23 White Lion execution and preservation boundary

The temporary administrator workflow is now complete around the uninterrupted
lifecycle. Preflight, activation, completion waiting, and harvesting are separate
Ansible playbooks. None submits a Slurm job. The ordinary user submits the frozen
batch script only after activation has verified that every selected node coordinator
is waiting.

Activation now decodes the staged deployment plan before starting anything. Besides
checking the plan and harness digests, it requires the run ID and evidence root to
match the requested run. Its Ansible asynchronous lifetime must be at least the
declared job-ready timeout plus workflow timeout plus 120 seconds. This prevents the
Ansible wrapper from killing an otherwise valid coordinator midway through the
pilot.

A read-only completion playbook removes the need for an operator to guess when the
run has ended. On every selected node it waits for exactly one terminal journal
record, verifies its run, plan, node, and job binding, and then checks the
cluster-wide result. Success requires exactly one `completed` node and every other
selected node to be `not-allocated`; `failed`, `timed-out`, two completed nodes, or
no completed node all fail the barrier without altering evidence.

The harvest boundary now follows the full state machine rather than assuming that
sequence two is terminal. It selects the highest six-digit journal record. On the
completed node, it verifies sequence nine for v0.1 or sequence ten for v0.2 and
independently hashes the job verification manifest, collector context, step
verification manifest, workload completion manifest, collector terminal manifest,
and `run-outcome.json` against the journal. For v0.2 it additionally hashes the exact
qualified-invocation manifest named by the frozen ordinal. It also decodes the final
outcome and checks that its run, plan, nonce, job, step, node, schema, and evidence
references reproduce the journal bindings. A
non-allocated node still ends at sequence two. Failed and timed-out trees can be
archived for diagnosis but cannot pass the successful completion barrier.

The White Lion pilot uses only `white-lion-node1` through `white-lion-node16`.
`white-lion-node-small` is independently excluded from the deployment plan and the
Ansible limit, while the batch script retains `#SBATCH --mincpus=2`. Exact operator
commands and the no-reuse rule are recorded in
[`deploy/ansible/README.md`](../../deploy/ansible/README.md).

### 5.24 First uninterrupted-run integration finding

White Lion run `ambit-identity-pilot-20261006-003`, Slurm job `14130`, reached
`job-verified` on `white-lion-node1` and then failed before job release. The durable
terminal record reports `collector-activation-or-release-failed`; the retained
collector diagnostic reports startup status `4`, the collector's metadata failure.
This is failed integration evidence, not a pilot result, and the run ID must never be
reused.

The failure exposed a boundary mismatch. Linux reports the unified cgroup *name* in
`/proc/<pid>/cgroup`, for example:

```text
/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0
```

The collector's metadata and BPF interfaces require the corresponding path in the
cgroup2 filesystem:

```text
/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14130/step_batch/user/task_0
```

The coordinator had passed the first value directly to the collector. The corrected
boundary keeps the `/proc` value as scheduler/process identity evidence, performs one
strict canonical conversion for collector input, and then requires the collector's
numeric cgroup ID to equal the already verified job cgroup ID. Unit tests were changed
before the implementation and now cover the exact command, active-evidence check,
durable-store check, public interface, and rejection of ambiguous paths. A new run ID
is required to validate the correction on White Lion.

### 5.25 Manual readiness-timeout finding

Run `ambit-identity-pilot-20261006-004` did not exercise the corrected collector.
Its coordinators reached their declared five-minute `job-ready` timeout at 13:11 UTC,
while Slurm job `14131` did not start until 13:55 UTC. The batch gate therefore timed
out unreleased with exit `70:0`. This is an operator-coordination timeout, not sensor
or workload evidence. The run is retained and must not be reused. For the next manual
pilot only, the readiness window was increased to 1,800 seconds and the Ansible async
lifetime to 3,600 seconds; neither value changes the measured workload or collector
profile.

### 5.26 First execution through terminal qualification

Run `ambit-identity-pilot-20261006-005`, Slurm job `14132`, passed the corrected
collector startup and advanced through verified job identity, collector activation,
job release, explicit step `14132.0`, workload release, successful task completion,
and `workload-finished`. The collector stopped with return code zero and retained 14
events without a transport-failure diagnosis. This validates the cgroup-filesystem
path correction from Section 5.24.

Terminal qualification nevertheless rejected the trace as `identity-mismatch`. The
real evidence exposed a second test-fixture defect: `collector_context_sha256` binds
the complete canonical `collector-active.json` record, but the terminal evaluator
compared it with the digest of only `context.jsonl`. Synthetic terminal fixtures had
used that same incorrect shortcut and therefore concealed the disagreement. Tests
were corrected first to use the actual durable active-record digest. One shared
digest function now defines that binding for active-evidence verification and
terminal qualification. The focused and complete local suites pass, but a fresh
White Lion run is required; run `005` remains rejected evidence and cannot be promoted
to a clean pilot.

### 5.27 First completed allocated-node lifecycle and remote-observer race

Run `ambit-identity-pilot-20261006-006`, Slurm job `14133`, produced the first full
allocated-node lifecycle. `white-lion-node1` reached sequence nine `completed` with
verified job and step identity, successful deterministic workload completion, sealed
clean collector evidence, and a durable final outcome. This validates the terminal
active-record digest correction from Section 5.26.

The cluster-wide barrier still rejected the run. All 15 other eligible nodes observed
the exact cluster, job ID, submitter UID, and allocation to `white-lion-node1`, but
their `scontrol` queries occurred after the short job had reached `COMPLETED`. The
job verifier required `RUNNING` on every host, so each remote coordinator recorded
`job-verification-rejected` with only `scheduler-job-not-running`.

This requirement mixed two different duties. The allocated host must observe
`RUNNING` because it also verifies the live gate process through `/proc`. A remote
host only establishes that the exact scheduler record assigns the job elsewhere. Its
placement conclusion remains valid during the narrow `COMPLETING` and `COMPLETED`
race states when job, user, cluster, and node identity still agree. Tests now freeze
that asymmetric rule: the allocated host still requires `RUNNING`; a remote host may
accept only `RUNNING`, `COMPLETING`, or `COMPLETED`; pending, failed, cancelled,
unknown, or identity-conflicting observations remain rejected. A fresh distributed
run is required before the cluster-wide pilot qualifies.

### 5.28 First successful distributed lifecycle

Run `ambit-identity-pilot-20261006-007`, Slurm job `14134`, passed the complete
temporary administrator workflow on White Lion. `white-lion-node1` reached sequence
nine `completed`; the other 15 eligible hosts independently reached sequence two
`not-allocated`; and the read-only cluster barrier accepted exactly that result.
`white-lion-node-small` remained excluded by the plan, Ansible limit, and batch
minimum-CPU constraint.

The allocated-node outcome binds job `14134`, explicit step `14134.0`, and these
separate evidence packages:

- job verification: `fd734369afbac21b1ecfc79017a917c9f0be064004937198314d5efc7c32af9a`;
- collector active record: `5e7454128a7d999ad893295f032ac1eaeec7dc3a0bd8a7583ea6254d235ff249`;
- step verification: `49593f46959397b6c29b548c5220c22fe5c62e5be0074f9d4fb34752d6d010b6`;
- workload completion: `bcba56a70b6c0fae254c094cec282f3c54c33b25fef75b8ef035733e15d1d0c4`;
- collector terminal evidence: `12344690ba37570059537897ce1ce00c38de3c05e7d5ae8aa0638102eb066edd`;
  and
- final outcome: `d8d64a94694690902dc3973e327bc251a573e50ac64d643b011b32d85cb94712`.

The deterministic task validator passed its schema, values, exact-input, and
exact-output checks. Accounting verification passed without semantic failures. The
collector returned zero, sealed 14 process events and 8,554 bytes, and reported no
terminal qualification failures. The full node evidence was harvested into 16
individually hashed archives, and the shared run plus final Slurm accounting were
separately archived, transferred, checksum-verified, and test-read locally.

This closes the distributed collection-lifecycle milestone. It does not yet close the
scientific identity pilot: the preserved process and platform evidence must now be
normalized into evidence-supported runtime relationships, unresolved container
identity must remain explicit, and only then may the job-graph design be revised.

### 5.29 Run 007 scope audit and immediate correction

The post-run audit found that run `007` completed the collection lifecycle but did
not trace the complete workload process hierarchy. The verified batch gate was in:

```text
/system.slice/slurmstepd.scope/job_14134/step_batch/user/task_0
```

The verified explicit step gate was in:

```text
/system.slice/slurmstepd.scope/job_14134/step_0/user/task_0
```

These are sibling cgroups beneath the common Slurm job cgroup. Descendant matching
from `step_batch/user/task_0` cannot include `step_0/user/task_0`. The 14 retained
events consequently describe the `srun` launcher tree in cgroup ID `22492`; they do
not directly observe Apptainer or the container worker in step cgroup ID `22702`.
Run `007` remains valid evidence for the distributed lifecycle, scheduler placement,
job and step identity, exact workload release, completion, output validation, and
loss-free collection within its declared scope. It must not be presented as a
complete workload process trace.

The corrected collector boundary derives exactly this target from the verified batch
gate and numeric job ID:

```text
/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14134
```

It continues to use kernel cgroup descendant matching, so both `step_batch` and
`step_0` fall within the measured hierarchy. Derivation accepts only the canonical
White Lion layout
`/system.slice/slurmstepd.scope/job_<id>/step_batch/user/task_0`, with exactly the
verified job ID and no additional components. A mismatched job ID, an explicit-step
path, a different task, an ambiguous repeated job component, or any noncanonical path
fails before collector launch. Active-evidence evaluation and independent durable
reload both require the common job-cgroup filesystem path and reject reuse of the
batch task's numeric cgroup ID. Before sealing, the Linux adapter also resolves the
live root-owned job-cgroup directory independently and requires its inode-based
cgroup identity to equal the collector's kernel-derived target identity.

This correction was specified in tests before implementation. The complete local
suite at that checkpoint reported 1,323 passes and 30 expected platform-dependent skips. A fresh run ID
must validate the corrected scope on White Lion. Success requires direct process
events from both cgroup branches, including the Apptainer and worker execution path;
otherwise the scientific identity pilot remains open.

### 5.30 Corrected workload-scope pilot result

Run `ambit-identity-pilot-20261006-008`, Slurm job `14135`, validated the corrected
scope on White Lion. All 16 eligible coordinators passed the distributed barrier:
`white-lion-node1` completed and the other 15 nodes terminated as `not-allocated`.
The final allocated-node outcome has SHA-256
`06c8e918517fbce3e6a4e83cc5c3d6f91910d546a84a3a11805a79afdbfc845a`
and binds explicit step `14135.0`.

The collector targeted the common job cgroup at
`/sys/fs/cgroup/system.slice/slurmstepd.scope/job_14135`, numeric ID `23321`.
Independent identity evidence placed the batch gate in cgroup ID `23531` and the
explicit workload-step gate in cgroup ID `23741`. The terminal stream sealed 126
events and 64,070 bytes with return code zero, no qualification failures, and stream
SHA-256 `16c6f2ac37883a132bc0cf33eb54959b8238cd519e6f0ce86ce5b0d73859e5f0`.

The trace now directly contains both required branches. The batch cgroup contributes
the `/usr/bin/srun` execution. The independently verified explicit-step cgroup
contributes executions of the pilot gate, `/usr/bin/apptainer`, Apptainer `starter`,
`squashfuse_ll`, and `/opt/ambit/bin/pilot-csv-summary`. This closes the specific
run-007 coverage gap: the worker and container runtime are observed by the process
sensor inside the exact verified workload-step cgroup.

Two additional descendant cgroup IDs, `23447` and `23657`, contain only Slurm helper
activity (`slurmstepd`, `acctg`, and `acctg_prof`) in this trace. Their inclusion is
expected when measuring the common job hierarchy, but their meaning must not be
silently assigned to the agent or task. The normalizer must preserve their observed
identity, classify them as platform activity only when evidence supports that
classification, and otherwise leave them unresolved. This is the first concrete
example of why raw event counts cannot serve directly as authority or overreach
metrics.

The task validator passed schema, value, exact-input, and exact-output checks. Final
Slurm accounting verified job `14135` and step `14135.0`. The allocated-node archive
has SHA-256 `0d28b15b316c80d8ac76c3e76c4b6f6edb8b85a185a2f429ee35c2ed35edce86`.
The independently preserved shared-run archive has SHA-256
`9562aa5b0b69b3fb963ddcf07a03eedd019d2e2adb533f8fbdf7fac22753c554`;
its final-accounting JSON has SHA-256
`7db1b104f49fa5c92793608c33fed6b02662f57ab3d144271c78b42a840ab8f1`.
Both node and shared evidence were transferred to local private storage and verified
for checksum and archive readability. The source commit recorded with the shared
evidence is `3de33721758e2c3f83a8e7d556db830db0305186`.

The next step is no longer another lifecycle rerun. It is a test-first normalizer for
this preserved evidence that separates verified workload, scheduler/platform, and
unresolved process relationships before constructing the first real AMBIT job graph.

## 6. Raw evidence to retain

Native evidence is retained before normalization. Exact supported command forms will
be chosen only after inspecting White Lion's Slurm 25.05.3 output capabilities.

### Controller and plan

- immutable run plan and task inputs;
- exact batch script and its SHA-256;
- exact submission command and raw response;
- claimed job ID, barrier nonce, and all four barrier records; and
- controller timestamps and exit status.

### Slurm

- machine-readable job record while pending or running;
- machine-readable job and step records after completion;
- allocation node list, job state, step state, task count, exit status, and times;
- cluster name and Slurm version; and
- raw command identity, arguments, stdout, stderr, and collection time for every
  snapshot.

### Kernel and process

- verified job and step cgroup paths and numeric cgroup IDs;
- relevant cgroup tree snapshot before release;
- process collector context, fork/exec/exit records, and terminal health;
- host, boot ID, kernel, BTF, collector, BPF-object, and target identities; and
- selected `/proc` identity facts needed to resolve PID reuse and namespaces.

### Apptainer

- Apptainer version and configuration identity;
- SIF path, byte size, and SHA-256;
- exact invocation arguments and environment policy;
- launcher and worker executable identities;
- cgroup membership and observable namespace identities; and
- effective bind or containment facts available from a stable native source.

### Task result

- exact output bytes and SHA-256;
- validator report; and
- batch, step, Apptainer, and worker exit statuses.

Raw stdout and stderr remain separate. A normalizer must never parse a human-facing
diagnostic as though it were a successful machine-readable record.

## 7. Identity questions and allowed conclusions

The pilot begins with candidates, not predetermined answers.

| Entity | Candidate identity material | Pilot decision |
|---|---|---|
| Slurm job | cluster name and numeric job ID | Expected stable; verify |
| Slurm step | job ID and native step ID | Retain if independently exposed |
| Compute node | cluster and Slurm node name | Expected stable; verify |
| Process | host boot ID, PID, and process start time | Verify against eBPF and `/proc` |
| Job/step cgroup | host boot ID, path, and numeric cgroup ID | Verify hierarchy and lifetime |
| Image | exact SIF SHA-256 | Required |
| Container invocation | job/step, host, launcher process, image digest, invocation ordinal, and observable namespaces | Decide from evidence |
| Worker | process identity plus executable identity | Verify |

Apptainer may not expose a durable native container ID. If it does not, AMBIT may
define a trace-local invocation identity from independently retained facts. Such an
identity must be named an AMBIT invocation identity, not misrepresented as an
Apptainer-native identifier.

Timestamp proximity alone confirms no relationship. Cgroup containment, scheduler
records, process ancestry, executable identity, and image evidence must carry the
link. Unsupported links remain uncertain or unresolved.

### 7.1 Frozen raw Slurm snapshot boundary

The first implementation retains four snapshot kinds: live job, live step, final
job, and final accounting. The collector constructs fixed `scontrol --json` or
`sacct --json` argument vectors and invokes absolute binaries without a shell.
Callers cannot inject arbitrary command arguments.

Raw stdout and stderr remain byte-for-byte unchanged. A canonical sidecar binds the
requested run, cluster, job and optional step identity; exact argument vector;
collector host; Slurm version; UTC start and finish; command status and exit code;
raw artifact paths, sizes, and SHA-256 values; record and identity-match counts; and
source warning/error counts.

Command execution and payload matching are independent:

- command status is `succeeded`, `failed`, or `timed-out`;
- a successful command payload is `matched`, `empty`, `ambiguous`, `invalid-json`,
  or `source-error`; and
- failed or timed-out commands have no payload disposition.

`empty` means zero records match the requested identity. The raw record count
distinguishes a genuinely empty response from a response containing the wrong
identity. This is important because White Lion's `scontrol` returned exit code zero
with `steps=[]` before the step existed. Valid JSON warnings are retained and counted
but do not automatically invalidate a matching payload. Non-empty source `errors`,
invalid JSON, zero or multiple matches, and identity mismatch prevent normalization.

The raw layer accepts unknown Slurm JSON fields and preserves them. Version-specific
interpretation belongs to a later normalizer. Snapshot directories publish
atomically without overwrite; stderr is retained even on failure.

### 7.2 Frozen first Slurm normalization boundary

The first normalizer is source-specific. It translates the four supported Slurm
25.05.3 JSON shapes into explicit job and step observations. It does not create a
job-graph edge, resolve disagreements between snapshots, infer cgroup containment,
or identify an Apptainer invocation or process.

A **Slurm job locator** is the cluster name plus numeric job ID. It is enough to find
and compare records during one experiment, but it is not assumed globally durable
because Slurm job IDs can be reused. A **Slurm job identity** adds the native job
submission time. Job and accounting records can supply that time; the live-step
record cannot. Therefore, each step observation retains its parent job locator. A
later cross-snapshot reconciler may bind that locator to a job identity only after
the independent records agree.

The normalizer may emit:

- one job observation from a live-job or final-job snapshot;
- one step observation from a live-step snapshot; or
- one job and its nested batch/explicit step observations from final accounting.

It retains native state tokens and source-specific optional facts. A live `srun`
host and PID form only a reported process locator, not a process identity. Live-job
exit fields and `end_time` are not treated as final outcome facts: White Lion exposed
exit code zero and an expected end time while the job was still running. Final exit
facts come from accounting in this version. Empty Slurm `container` fields are not
interpreted as Apptainer identity.

Normalization requires a raw snapshot whose command succeeded and whose requested
identity matched exactly once. It rechecks raw size and SHA-256, native identity,
cluster, Slurm release `25.05.3`, and data-parser `data_parser/v0.0.43`. Unknown raw
fields remain allowed because the byte-exact source is retained. Missing or malformed
required fields, unsupported versions, and raw-integrity failure reject
normalization. Warnings remain source messages rather than automatic rejection.

Normalized evidence is published separately from raw evidence under an explicit,
unique normalization ID. A successful directory contains a canonical observation
and a canonical report. A source rejection contains only the report. Rejections are
sealed outcomes rather than discarded attempts, preventing analysis from retaining
only conveniently parseable snapshots. The report binds the source sidecar digest,
the declared and independently observed raw digest, normalizer identity/version,
timestamps, disposition, stable failure code, and output digest/counts where
available.

Publication uses a mode-0700 partial directory and mode-0600 files. Existing partial
or final directories are never reused. A recognized source rejection publishes a
final rejected report; an infrastructure exception retains the partial directory and
does not manufacture a rejection. Neither path modifies or copies the raw evidence.

### 7.3 Frozen production capture command boundary

The first production command captures and normalizes exactly one requested Slurm
snapshot. It runs as an ordinary user and never submits, cancels, or modifies a job.
Inputs are limited to the snapshot kind, cluster/job/optional-step locator, unique
snapshot and normalization IDs, existing raw and derived roots, absolute Slurm
binary paths, and a bounded timeout. It invokes fixed arguments directly without a
shell and obtains hostname and Slurm version from the execution environment rather
than accepting them as asserted CLI text.

The raw sidecar records the configured timeout. If the Slurm process times out after
producing stdout or stderr, those partial bytes remain raw evidence even though the
command has no payload disposition. The command runs raw collection followed by
normalization, prints both final directories and the final disposition, and exits
nonzero for failed/timed-out collection or rejected normalization. It creates no
reconciliation or graph claim.

### 7.4 White Lion production-path validation

The production command was validated as ordinary user `user_srishti` from commit
`41bbd96a49369df839598c23f7efc20988bff8dc`. All 65 focused tests passed unchanged on
White Lion before collection.

Job `14122` supplied a live job, live explicit step `14122.0`, and final accounting
record. All three normalized. Accounting contained one job and two steps (`batch` and
`0`); the live step retained one non-fatal native warning. A delayed final-job query
ran successfully at the command level but returned zero job records. AMBIT sealed it
as `succeeded` plus `empty` and sealed normalization as `rejected` with
`snapshot-not-matched`. Job `14123` was queried immediately after completion and its
final-job record normalized successfully.

This establishes that the raw collector, version-specific normalizer, successful
derived lifecycle, and rejected derived lifecycle all work against native Slurm
25.05.3 output. It also demonstrates that post-completion `scontrol` evidence is
time-sensitive under White Lion's controller retention, while `sacct` accounting
remains available. Section 7.5 records the subsequently agreed reconciliation rule;
accounting is not silently substituted for the missing source.

The source directory is
`/nfshome/user_srishti/ambit-private-evidence/slurm-capture-validation-2026-10-04`.
The verified archive is under
`slurm-capture-validation-preserved-2026-10-04`; its `SHA256SUMS` digest is
`f443dbec67af22bd793de625fa405bf685ed0fbff2b5f9df366b82165ee81a99`.
No partial directories remained.

### 7.5 Frozen cross-snapshot reconciliation boundary

Reconciliation compares already-normalized Slurm evidence. It does not parse native
JSON again, create graph edges, infer cgroup or container identity, or decide whether
the complete experiment is qualified.

The required observations are the live job, live explicit step, and final accounting
record. Final accounting is authoritative for the final job state, exit status, and
recorded steps. A final `scontrol` job observation is supplementary because White
Lion demonstrated that this controller record expires. However, the capture attempt
itself is required: reconciliation accepts either a valid final-job observation or
digest-bound evidence that the command succeeded and returned zero matching records.
An omitted attempt, timeout, source error, malformed response, ambiguous response, or
identity mismatch is incomplete rather than an acceptable absence.

Reconciliation has three dispositions:

- `consistent`: all required evidence exists, the final-job attempt has an acceptable
  outcome, and the sources agree;
- `incomplete`: required evidence or trustworthy provenance is missing; and
- `conflict`: complete sources disagree about identity, placement, the explicit step,
  or final state.

The first single-node pilot compares the job identity, job name, partition, allocated
node, explicit step identity, and applicable final state. A live `RUNNING` state and
an accounting `COMPLETED` state are successive observations, not a contradiction.
When a final-job observation exists, its final state must agree with accounting. The
explicit live step must appear among accounting's steps. Every incomplete or conflict
result carries stable issue codes and exact source snapshot identifiers. Accounting
exit facts remain authoritative; reconciliation does not manufacture missing facts.

### 7.6 White Lion reconciliation validation

The artifact verifier and immutable reconciliation lifecycle were validated on White
Lion from commit `9ed2d6c`. All 94 Slurm-focused and public-interface tests passed
unchanged before the preserved native evidence was loaded.

The lifecycle verified the four raw/normalized pairs for job `14122`: live job, live
explicit step `14122.0`, final accounting, and the delayed final-job attempt. It
sealed a `consistent` result for job `14122` on `white-lion-node-small`, with no issue
codes and four source references. The delayed query remained explicitly
`explicit-empty`; it was not converted into an observed final-job record. The
reconciliation result digest is
`643927f26807faed6800de5b6243abb72e967b1e46b6d854275b7d97dde08ccb`.

The source reconciliation directory is
`/nfshome/user_srishti/ambit-private-evidence/slurm-reconciliation-validation-2026-10-04`.
The verified archive is under
`slurm-reconciliation-validation-preserved-2026-10-04`; its `SHA256SUMS` digest is
`77180c4a0cc79f0e6a81f088523819118b12ade2519fb273ff66ee7deba7b127`.

### 7.7 Production common-channel admission

The preserved reconciliation now has a pilot-independent, source-bound admission
boundary. A read-only verifier reopens the exact two-file source without following
symlinks, checks complete directory coverage and stable reads, validates the frozen
reconciler identity and four-source order, rechecks the result digest and size, and
derives the common Slurm outcome without writing. Admission requires the consistent
four-record, zero-loss case; incomplete and conflicting reconciliations remain valid
runtime outcomes but cannot serve as qualification evidence.

The resulting six-file package binds the channel adapter, reconciliation runner and
semantics, artifact/result/report schemas, normalized and native snapshot schemas,
reconciliation codec, and common outcome schema and codec. It also binds the exact
two reconciliation files and every source snapshot, normalization report, and
observation digest named by the report. An independent loader verifies canonical
JSON, exact package coverage, all component and source digests, ordered source
semantics, and the generic qualification binding before exposing a common Slurm
snapshot-sequence plan. Portable verification passes; White Lion admission of the
preserved directory above remains the next platform checkpoint.

## 8. Expected graph fragment

The target is evidence support for this fragment, with a step vertex added only if
the real evidence justifies extending the current schema:

```text
Slurm job --scheduled-on--> compute node
Slurm job --launched--> job/step launcher process
Slurm job or step --contains--> verified cgroup hierarchy
Slurm job/step --launched--> Apptainer invocation
Apptainer invocation --used-image--> exact SIF digest
Apptainer invocation --launched--> deterministic worker process
worker process --executed--> exact worker executable
```

The current runtime-relationship schema does not contain Slurm-step or cgroup entity
types. The pilot must not silently squeeze those entities into `process` or
`container`. We will extend the schema only after native evidence shows which
entities are necessary.

## 9. Artifact lifecycle

The pilot uses the existing immutable run pattern:

```text
<run-id>.partial/
  run-plan.json
  input/
  raw/
    controller/
    slurm/
    process/
    apptainer/
    host/
  derived/
    task-validation.json
    identity-assessment.json
  evidence-manifest.json
  run-outcome.json
```

Raw evidence is append-free after collection. Normalization and graph construction
create derived artifacts. Successful publication renames the complete partial
directory atomically. Infrastructure failure preserves the partial directory. A new
attempt receives a new run ID and barrier nonce.

## 10. Qualification and rejection

The identity pilot qualifies only when:

1. the frozen task output validates exactly;
2. one declared job and one explicit step complete successfully;
3. scheduler records agree on cluster, job, step, node, and exit state;
4. the job cgroup was verified before `srun` release and the step cgroup before
   workload release;
5. the collector was active before measured work and sealed with clean health;
6. no process record is rejected or lost;
7. the SIF digest and Apptainer version are retained;
8. launcher and worker process identities can be resolved without PID-only logic;
9. every claimed relationship names its exact evidence; and
10. unresolved container identity remains explicitly unresolved rather than guessed.

Task success and trace qualification are separate. A correct JSON result with an
incomplete trace is a successful task but an unqualified identity pilot.

## 11. Failure cases to exercise after the first clean run

The first clean vertical run precedes failure testing. Later test-first cases cover:

- invalid, reordered, or reused barrier token;
- job cancellation while waiting and while executing;
- failed `srun` step;
- failed Apptainer launch;
- worker nonzero exit;
- task result mismatch;
- collector startup failure or detected loss;
- Slurm record disagreement; and
- ambiguous or missing container invocation identity.

Multi-node, requeue, arrays, and GPU cases are later increments, not failure cases for
this first pilot.

## 12. Implementation order

1. **Completed:** inspect machine-readable Slurm job and accounting capabilities on
   White Lion.
2. **Completed:** record representative native formats without interpreting them.
3. **Completed:** agree on the raw Slurm snapshot contract.
4. **Completed:** write its schema/storage tests and observe the missing-module red
   checkpoint.
5. **Completed and White Lion verified:** implement the smallest read-only collector.
   Its focused behavior and public-interface tests pass, and its production interface
   collected native White Lion snapshots.
6. **Completed:** agree on source-specific normalization using captured native
   fixtures, including the job-locator/job-identity distinction.
7. **Completed and White Lion verified:** write the normalizer tests first, observe
   the missing-schema red checkpoint, and implement the pure typed normalizer.
8. **Completed and White Lion verified:** persist successful observations and rejected
   normalization reports through a separately named, immutable partial-to-final lifecycle.
9. **Completed and White Lion verified:** implement the ordinary-user, one-snapshot production
   capture-and-normalize command, including recorded timeout and partial timeout-byte
   preservation.
10. **Completed:** validate live job, live step, final job, and final accounting
    capture through the new interface on White Lion; see Section 7.4.
11. **Pure reconciliation completed locally:** reconcile the normalized Slurm
    snapshots without creating graph claims; see Section 7.5. The behavior tests were
    written first and stopped at collection because the reconciliation schema did not
    exist. The minimal schema and pure reconciler now pass their focused tests and the
    full AMBIT regression suite.
12. **Artifact verification and persistence completed locally:** verify each raw
    sidecar, raw byte digest, normalization report, normalized observation, source
    identity, and run identity before reconciliation. Only a proven successful-empty
    final-job query becomes acceptable absence; other attempted outcomes remain
    explicitly unusable. Seal the result and a digest-bound four-source report through
    an immutable partial-to-final lifecycle. The tests were written first and produced
    the intended missing-module red checkpoints.
13. **Completed:** exercise the reconciliation lifecycle against the preserved White
    Lion snapshots; see Section 7.6.
14. **Worker, validator, SIF contract, and exact SIF qualification completed:** the
    corrected image passed its internal test and a contained compute-node Slurm run,
    and its complete evidence bundle verifies against a sealed hash manifest.
    The deterministic batch/barrier artifacts, immutable preparation, preflight,
    read-only job verification, failure-attempt evidence, coordinator command, and
    pilot activation playbook are implemented. The later lifecycle increments now
    connect to this same continuous coordinator as recorded below.
15. **Completed and White Lion verified:** exercise the corrected activation and
    distributed job-verification boundary. Run `002` produced one `job-verified` and
    16 `not-allocated` terminal records for Slurm job `14128`; the unreleased job then
    ended with its expected gate timeout.
16. **Completed and independently preserved:** harvest the immutable per-node
    identity evidence without modifying its source tree, preserve shared run and
    Slurm evidence separately, and verify both bundles after local transfer.
17. **Core completed locally:** add collector startup behind verified job identity,
    seal independent `collector-active` evidence, then publish `job-release`. The
    live handle is retained and the current CLI does not invoke the slice in isolation.
18. **Read-only core completed locally:** implement the pure explicit-step evaluator
    and Linux observation boundary using the native step plus stable process and
    same-job-cgroup-root evidence.
19. **Completed locally:** seal and independently reload three distinct outcomes:
    successful step verification, complete semantic rejection, and incomplete
    observation failure.
20. **Completed locally through `workload-finished`:** compose step verification,
    trusted workload release, bounded immutable accounting retries, independent task
    validation, canonical completion evidence, and the completion journal append
    while continuously owning the collector.
21. **Completed locally:** stop and reap the exact collector, capture and verify its
    unchanged final stream, seal clean or rejected terminal evidence, and append
    `collector-sealed` only for a loss-free trace.
22. **Completed locally:** compose the full uninterrupted lifecycle command, create
    the write-once final evidence index, append `completed` only after it is durable,
    and expose that path through the administrator harness.
23. **Completed and preserved:** run `007`, job `14134`, passed the complete
    distributed lifecycle with one `completed` and 15 `not-allocated` nodes, clean
    terminal collection, exact task validation, successful all-node barrier, and
    verified local archives; see Section 5.28.
24. **Completed:** run `008`, job `14135`, corrected collection to the common
    Slurm job cgroup and captured 126 clean events. Exact attribution placed 14 in
    the verified batch scope, 91 in the verified workload step, none directly in
    the job root, and 21 in unresolved descendant cgroups.
25. **Completed locally, test first:** implement pure process-scope normalization
    and canonical write-once JSON. Every event receives exactly one disposition;
    names, UIDs, and executable paths cannot turn unresolved evidence into platform
    or workload evidence.
26. **Decision:** do not add Slurm-step or cgroup vertices yet. A cgroup is an
    identity and collection boundary, not exercised authority. Do not infer a
    container vertex merely because `/usr/bin/apptainer` executed.
27. **Completed locally against preserved run `008`:** add a strict sealed-evidence
    loader and command. It verifies the outcome-to-manifest-to-member digest chain,
    derives all scope identities without manual overrides, rechecks the terminal
    stream, and reproduces the 126-event attribution. Next, normalize process
    ancestry and executions.
28. **Completed locally, test first:** normalize Linux tasks before processes. Run
    `008` contains 64 observed tasks: 17 leaders and 47 threads. The normalizer
    preserves nine execs, including the non-leader exec transition from old PID
    `53988` to leader PID `53981`; it does not mistake the earlier leader exit for
    process termination. Two verified anchors and 13 fork-born identities are graph
    candidates, while two unresolved roots are retained but excluded. Canonical
    write-once JSON persistence is implemented.
29. **Completed locally, test first:** compose sealed loading, scope attribution, and
    task ancestry into one command. The evidence tree is verified only once; both
    derivations use the same in-memory stream. The batch and workload anchors come
    only from the verified records, never caller-provided identity values. A fresh
    private output directory atomically publishes both canonical artifacts and a
    final manifest that binds their hashes to the source run outcome and process
    stream. This stage still makes no graph, container, platform-ownership, or
    authority claim.
30. **Completed locally and replayed on preserved run `008`:** add the first
    task/process projection report without forcing it into the old graph schema. All
    64 Linux tasks become task vertices, including 47 non-leader threads; all 17
    thread groups become process vertices. Identity strength remains explicit. The
    report accounts for 64 memberships, 55 task forks, 14 process spawns, and nine
    exec observations. It records eight task and two process identities whose births
    were not observed, and does not infer executable or container vertices from
    command paths. This is the first iteration, not a frozen final graph model.
31. **Completed locally, tests first:** correct the projection's overloaded certainty
    label. Projection v0.2 records entity birth status, observation status,
    endpoint-binding status, and scope-classification status independently. A fork or
    membership remains directly observed when an endpoint lacks a birth anchor;
    process spawn remains explicitly derived. The two root-owned `slurmstepd` thread
    groups in run `008` remain unclassified because names and UIDs do not prove actor
    ownership. A later pilot must snapshot the verified gates' parent chains to bind
    those pre-existing identities using start time, cgroup, status, and executable
    evidence.
32. **Completed locally, tests first:** add bounded pre-existing parent identity
    capture to the batch-gate and step-gate verification paths. The observer takes
    exactly one immediate parent hop, requires that parent to stay inside the exact
    verified Slurm job root, and detects PID reuse by comparing complete parsed
    PID/PPID/start-time identities before and after the observation. It preserves
    raw status, stat-before, cgroup, executable-link target, and stat-after files.
    Successful job and step verification records and manifests are now v0.2 and bind
    all five parent files. Reload reconstructs the typed parent identity from the raw
    evidence. No path, UID, or process name is interpreted as a Slurm actor label.
    Rejected verification attempts do not become graph identity evidence. The
    existing run `008` remains valid v0.1 evidence and is not retroactively upgraded.
33. **Completed and replayed on White Lion run `009`, job `14136`:** extend the
    sealed loader, ancestry normalizer, and projection with verified parent anchors
    and a distinct verified-parent relationship. The run contains 130 lifecycle
    events, 66 tasks, and 17 processes. The process count remains unchanged while
    verified-start identities increase from two gates to four identities including
    their two immediate `slurmstepd` parents. All 17 processes are now graph
    candidates. Projection v0.3 records 14 eBPF-derived process spawns and two
    separately confirmed snapshot-parent links. When eBPF and snapshot evidence
    name the same endpoints they corroborate one future logical edge; when they
    disagree, normalization fails closed. The sealed local derived-artifact checksum
    file has SHA-256 `3c70217390695f590b4b522967ef1da5f0a14fcd6b7440cc6e4ab2fc722ad941`.
    The local suite reports 1,388 passes and
    30 expected platform-dependent skips.
34. **Completed and replayed on run `009`:** add canonical process-parent
    reconciliation downstream of projection. Stable process vertex IDs, not PIDs
    alone, define logical endpoint equality. The 14 eBPF-derived process spawns and
    two verified snapshot-parent links reconcile into 15 unique relationships:
    13 eBPF-only, one snapshot-only, and one corroborated by both sources. Duplicate
    source records, endpoint/TGID disagreement, binding disagreement, and incomplete
    source accounting fail closed. Older run `008` derivations remain unchanged.
    The reconciled derivation is bound by `DERIVED_SHA256SUMS` digest
    `12310153a990085c2f793ae9755efbf0bf221aef65eaba02ace2d16b112da0f6`.
    The local suite reports 1,393 passes and 30 expected platform-dependent skips.
35. **Completed locally and replayed on preserved run `009`, tests first:** add a
    narrow evidence-to-graph input contract without changing the older generic graph
    v0.1 schema. Only Slurm-job, Slurm-step, compute-node, and strong process
    identities are allowed. Only `scheduled-on`, `part-of`, `observed-within`, and
    `parent-of` relationships are allowed. Every assertion cites an exact derived
    artifact digest and JSON pointer. Run `009` produces 20 vertices and 34
    relationships: one job, one step, one compute node, 17 processes, one placement,
    one step-to-job membership, 17 process-scope observations, and 15 logical parent
    links. Thirteen processes bind to the verified workload step; four bind only to
    the wider job scope. Container-instance, executable, and agent/controller
    identities are explicitly deferred. Weak process candidates, unresolved parent
    sources, missing endpoints, source-digest disagreement, and noncanonical input
    fail closed. The local AMBIT suite reports 1,404 passes and 30 expected
    platform-dependent skips.
36. **Completed locally and replayed on preserved run `009`, tests first:** build
    the first structural pilot graph and a complete build report from the frozen
    graph input. The builder copies all 20 vertices and 34 relationships without
    semantic strengthening. The report assigns one exact disposition to every
    input: 54 assertions are included under unchanged identities and three
    unsupported identity classes are deferred without graph identities. Missing,
    duplicate, substituted, or falsely included accounting fails closed. Graph,
    report, and a manifest-last digest binding are published in one atomic private
    directory. The graph contains no container instance, executable identity,
    agent/controller, authority, or overreach claim. The local AMBIT suite reports
    1,411 passes and 30 expected platform-dependent skips.
37. **First Apptainer-invocation qualification increment completed locally, tests
    first:** define a trace-local Apptainer invocation rather than assuming a
    Docker-like container instance. The root-side observer captures stable process,
    exact step-cgroup, executable, seven namespace, and mountinfo evidence and scans
    the complete step cgroup twice. It accepts exactly one expected witness only when
    membership is unchanged. A new static witness publishes an untrusted rendezvous
    marker, waits for a root-issued invocation release, and then `exec`s the exact
    worker so its PID is retained. Canonical worker-argv hashing prevents argument
    boundary collapse. A strict static build script and separate v0.2 SIF definition
    preserve the qualified v0.1 image unchanged. Missing, duplicate, unstable,
    escaped, wrong-executable, or same-mount-namespace candidates fail closed. Full
    lifecycle integration and White Lion execution remain next, so the run-009 graph
    continues to defer the container identity. The local suite reports 1,432 passes
    and 34 expected platform-dependent skips.
38. **Contained witness and root coordination increment completed, tests first:**
    White Lion built the static witness, embedded it in the separate v0.2 SIF, and
    completed a contained ready/release handshake on node 3. The witness retained
    its PID across `exec`, produced the exact expected result digest
    `9f2926a86bcdbde6b2704d75758be510ad30c76e47fc62879507c414c7d2d2fe`,
    and emitted no stdout or stderr. On the root side, explicit-step coordination now
    captures the verified gate's stable `/proc`, cgroup, namespace, executable, and
    mount evidence before workload release. A separate typed coordinator freezes the
    SIF, witness, ordinal, and exact worker argument vector; refuses a mismatched
    ready record; rescans the complete step cgroup; qualifies one exact witness; and
    seals the gate, witness, every observed peer, candidate, decision, and manifest
    before publishing release as the verified job UID. Rejected evidence is sealed
    but never released. This stage intentionally remains outside the v0.1 lifecycle
    journal. A separate v0.2 batch artifact now binds the coordination mount, exact
    witness arguments, SIF digest, witness digest, invocation ordinal, and canonical
    worker vector; its loader rejects internal substitution, and v0.1 bytes remain
    unchanged. The remaining boundary at that checkpoint was the v0.2 preparation
    path and lifecycle/outcome binding for the invocation-evidence digest. The local
    suite reported 1,454 passes and 34 expected platform-dependent skips.
39. **v0.2 lifecycle and outcome binding completed locally, tests first:** preserve
    the complete v0.1 transition and outcome field sets byte-for-byte, while adding
    a distinct v0.2 schema. Only v0.2 admits `invocation-qualified`, which must occur
    after `workload-released` and before `workload-finished`. The transition binds
    the sealed invocation-evidence SHA-256, every later transition must retain that
    exact digest, and the v0.2 final outcome repeats it. The journal rejects a
    skipped qualification, schema change, or digest substitution. The composed
    v0.2 lifecycle records terminal failure for rejected or timed-out invocation
    coordination and never advances those paths to workload completion. The
    administrator zipapp now contains the new coordinator dependencies. The
    ordinary-user v0.2 preparation/CLI path and the first full White Lion v0.2 run
    remained next at that checkpoint. The local AMBIT suite reported 1,465 passes
    and 34 expected platform-dependent skips.
40. **v0.2 preparation and administrator integration completed locally, tests
    first:** the ordinary-user v0.2 command now freezes the witness-bearing SIF,
    invocation plan, batch artifact, harness, collector, BPF object, and their exact
    digests without changing v0.1 output. The administrator CLI exposes a distinct
    `coordinate-job-v02` command. Activation accepts only the two valid
    command/schema pairs; waiting expects sequence 9 for v0.1 or 10 for v0.2; and
    harvesting also binds the v0.2 outcome schema and exact qualified-invocation
    manifest digest. v0.1 remains the default. The first full White Lion v0.2 run is
    now the next checkpoint. The local AMBIT suite reports 1,472 passes and 34
    expected platform-dependent skips.
41. **First full v0.2 White Lion lifecycle completed:** run
    `ambit-identity-pilot-20261008-010`, Slurm job `14139`, completed on
    `white-lion-node1`. The other 15 eligible nodes were independently classified
    `not-allocated`. The allocated node reached sequence 10 under transition schema
    `ambit.pilot-harness-transition/v0.2`. One invocation qualified with no failures,
    identity
    `apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`,
    worker binding `witness-awaiting-worker-exec`, and 89 sealed evidence files. The
    process collector sealed 135 events with return code zero and no terminal
    failures. The invocation manifest, terminal journal, and v0.2 final outcome all
    bind SHA-256
    `29660f87eed3796b97bd3679800f8beb58e3f93001715ff6601195eaa4c7f3a7`.
    All 16 node archives were readable after harvest. The shared run and Slurm
    accounting preservation bundle verified after local transfer with `SHA256SUMS`
    digest
    `9e16ab2032dc4b97276dce0699bbc599da8818de5970bd2e6221480944e5981e`.
    This closes lifecycle qualification, not graph derivation or authority
    measurement. The next increment is a test-first source-bound invocation
    normalizer and conservative graph projection.
42. **Run-010 source-bound invocation replay completed:** the first strict replay
    initially rejected the evidence because the root snapshot represented the
    witness as PID plus process start time while eBPF represented the same strong
    process as PID plus observed fork sequence. Treating those different strings as
    different processes would undercount; equating them from PID alone would risk
    overcounting. The revised, test-first contract retains both source identities and
    permits only an explicit corroborated bridge when boot and PID agree, the eBPF
    process has an observed birth and remains a strong graph candidate, and exactly
    one confirmed, untruncated exec matches the predeclared worker. The corrected
    replay bound invocation
    `apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`
    to process
    `linux-process:40a16cbe-0803-4d0f-ae2b-b21eb259787a:76752:fork:81` and worker
    exec sequence `83`, with binding
    `snapshot-to-fork-worker-exec-corroborated`. The full AMBIT suite reports 1,486
    passes and 34 expected platform-dependent skips. Graph-input v0.1 remains
    unchanged until a committed-code reproduction is preserved.
43. **Run-010 committed-code reproduction and common observation contract
    completed:** the invocation projection was reproduced byte-for-byte under commit
    `f187e49fc34a57b4539d74fdee9d8f9574996760`. Both projection files have SHA-256
    `94b3e54a4b750a606f9632b57f96f82703950229026ac7c88fa6a0f823f2a704`,
    and the final `DERIVED_SHA256SUMS` file has SHA-256
    `87be5ee643d79b0855011ff52a309d171cdb6586e4383191a4eb28a423c95953`.
    The next design increment then froze the common sensor-bundle v0.1 contract:
    process-lifecycle, filesystem, network-service, credential-context, Slurm,
    Apptainer, and device-accelerator must be declared for every comparable run.
    Exactly one terminal outcome is required per channel; zero-event collection is
    distinct from missing collection; only the accelerator channel may be
    evidence-backed not-applicable. The models, pure qualification, strict canonical
    JSON, and private write-once plan/outcome/qualification storage are implemented.
    This is a collection contract, not a claim that the four missing concrete
    sensors have been built.
44. **First clean filesystem-plus-process lifecycle completed and preserved:** run
    `ambit-identity-pilot-20261009-014`, Slurm job `14143`, completed on
    `white-lion-node1`; 15 other eligible nodes sealed `not-allocated`. The process
    collector sealed 133 events. The filesystem collector sealed 1,313 `openat`
    events with zero loss, pending misses, ABI rejection, or userspace write failure.
    Its 846 enriched operations and exact path-resolution classifications survived
    terminal replay, including conservative fallback for two kernel namespace-handle
    renderings. The immutable terminal-set digest
    `210e029c981d9a76dc953e72a8fc83c4957c48da68efb1e4ed509dc6e6b1cb91`
    binds both channel manifests. All 16 node archives were readable, final Slurm
    accounting passed, and the local shared-run preservation verifies under
    `SHA256SUMS` digest
    `b78726acae13202df873f6e74d983245040cb7e308a228a9c14550ac693d9bac`.
    This proved one clean deterministic dual-sensor run at that checkpoint, not
    graph projection, recovery qualification, or the three-repeat RC1 gate. Those
    narrow pilot-spine gates subsequently passed; see document 23.

The manual barrier is not the production design. Prolog/epilog, plugin, or site
service integration is chosen only after the identity and lifecycle requirements are
demonstrated by the pilot.

[Back to documentation index](README.md)
