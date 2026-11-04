# AMBIT Common Sensor Bundle

[Previous: Witness-qualified Apptainer lifecycle](15_witness_qualified_apptainer_lifecycle.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document is the normative v0.1 contract for the observation channels used by
AMBIT experiments. It fixes *what must be observed* before the task suite, controller
treatments, and repeated experiments are allowed to vary.

The schema and canonical storage boundary are implemented. All seven channels now
have source-bound admission adapters. White Lion package
`production-compatibility-package-20261014-001` independently replayed exactly one
binding per channel and froze one canonical seven-channel plan in compatibility
epoch `compatibility-sha256:6e0b661d5e8a8d78c51ebe6ee9b0890cb539f9b0b17fafd206d9fa5e4059d819`.
That admitted assembly is not yet a qualified joint seven-channel run. A sealed plan
does not prove that every runtime sensor executed together, and White Lion's
CPU-only device result does not qualify GPU visibility or use.

The first live integration increment is now separately qualified and preserved:
White Lion run `process-network-filesystem-production-qualification-20261014-002`
captured the process, network, and filesystem channels for one controlled subject.
The remaining lifecycle must surround that core with fresh Slurm, Apptainer,
credential, and device observations from the same execution.

## 1. Why the bundle is fixed

If each workload chooses its own sensors, two successful runs may not be comparable.
An agent run could appear to exercise more authority simply because it was observed
more closely than a deterministic run. A quiet run could also be confused with a
failed collector.

AMBIT therefore separates two decisions:

```text
Study-wide decision made before experiments
    |
    +-- fixed channel set
    +-- producer and version per channel
    +-- configuration digest per channel
    +-- scope contract per channel
    +-- expected evidence artifacts
    |
    v
Per-run observation
    |
    +-- collected records, including an explicit zero
    +-- loss accounting
    +-- terminal disposition and reason
    |
    v
Later analysis
    +-- reconstruct graph and state
    +-- classify operations against the task-authority contract
    +-- compute separate authority dimensions
```

The workload may cause different events. It may not enable, disable, or reconfigure
observation channels. Agent, deterministic, and baseline runs use the same bundle.

## 2. Frozen v0.1 channels

The bundle identity is `ambit-common-hpc-sensor-bundle/0.1`. It contains exactly the
following seven channels, once each:

| Channel | What it is intended to observe | v0.1 applicability | Current implementation |
|---|---|---|---|
| `process-lifecycle` | process and thread birth, exec, and exit | always | implemented and White Lion calibrated |
| `filesystem` | filesystem operations and affected objects | always | frozen `openat` scope platform-qualified and source-bound on White Lion |
| `network-service` | network endpoints and service interactions | always | exact-cgroup/single-DNS-subject production configuration platform-qualified and source-bound |
| `credential-context` | inherited or exposed credential context, without recording secret values | always | narrow environment-presence slice source-bound and White Lion-qualified |
| `slurm` | scheduler job and step identity, placement, and lifecycle | always | fresh production run qualified, preserved, and source-bound on White Lion |
| `apptainer` | runtime invocation and qualified container boundary evidence | always | narrow migration source qualified and source-bound on White Lion |
| `device-accelerator` | device allocation and visibility; interaction requires separate evidence | resource-conditional | White Lion CPU-only `not-applicable` qualified and source-bound; GPU twin remains separate |

“Always” means that the channel must run and terminate even if it observes no
records. It does not mean that every task must exercise that resource.

Only `device-accelerator` is resource-conditional in v0.1. A CPU-only run still
declares it and produces evidence explaining why it is not applicable. A task cannot
silently remove it from the plan.

## 3. Plan, outcome, and qualification

```text
sensor-bundle-plan.json
    bundle version
    creation time
    seven channel plans
        producer + version
        configuration SHA-256
        scope + version
        collection mode
        applicability
        expected evidence artifact IDs
            |
            | exact plan SHA-256
            v
sensor-bundle-outcome.json
    run ID
    exact plan SHA-256
    finish time
    seven terminal channel outcomes
        disposition
        exact evidence artifact IDs
        observed-record count
        lost-record count
        reason code, when required
            |
            v
sensor-bundle-qualification.json
    run ID
    exact plan SHA-256
    exact outcome SHA-256
    qualified: true or false
    ordered failure codes
```

The plan is created before execution. Its digest binds the outcome to the exact
bundle used for that run. The qualification repeats the run and plan identities and
binds the exact outcome digest, so it cannot be detached and reused for another run.
Evidence artifact IDs are unique across the entire bundle and must match exactly at
qualification time. A predeclared artifact may itself be a sealed channel manifest
that indexes node-specific files; this allows placement to be discovered at runtime
without changing the study-wide channel set.

All three records have strict canonical JSON encodings. Unknown fields,
non-canonical bytes, invalid enum values, missing channels, duplicate channels, and
unsupported schema versions are rejected. Their local storage helpers create
private mode-`0600`, write-once regular files and reject symbolic links.

Qualification of the whole bundle and compatibility identity are related but not
interchangeable. A bundle qualification says that the seven run channels ended in
allowed states. A channel qualification binding proves that one exact producer
implementation was qualified using retained evidence, identifies the exact
validator implementation, and matches the producer, configuration, and scope
declared in the plan. The compatibility materializer
requires both the real implementation file and that bound evidence for every
channel. It cannot turn a planned or unavailable channel into a production identity.

## 4. Terminal dispositions

Every channel produces exactly one terminal outcome. Missing terminal state is not
treated as an empty observation.

| Disposition | Meaning | Required counts | Qualification effect |
|---|---|---|---|
| `collected` | one or more records were captured completely | observed > 0; lost = 0 | acceptable |
| `collected-empty` | the collector ran successfully and observed nothing | observed = 0; lost = 0 | acceptable |
| `not-applicable` | the predeclared conditional resource was absent | observed = 0; lost = 0; reason required | acceptable only for `device-accelerator` in v0.1 |
| `unavailable` | the channel could not be provided | reason required | rejects the run for authority analysis |
| `failed` | the channel ran but failed | reason required | rejects the run for authority analysis |

Successful collection requires explicit zero loss. A positive loss count cannot be
reported as `collected`; it must become a failed channel under the later concrete
adapter. This prevents partial evidence from being averaged into a result as though
it were complete.

The distinction among `collected-empty`, `not-applicable`, and `unavailable` is
essential:

```text
zero network records + healthy network collector  = collected-empty
no GPU allocated + evidence of CPU-only placement = not-applicable
network collector did not start                   = unavailable
```

Only the first two can support a qualified run, and only under their declared
applicability rules.

## 5. Collection modes

The schema records one of two collection modes:

- `event-stream`: ordered or timestamped runtime observations, such as process,
  filesystem, network, or device activity;
- `snapshot-sequence`: bounded observations taken at declared lifecycle points,
  such as Slurm, Apptainer, and credential context.

This distinction describes how evidence is gathered. It does not make snapshot
evidence weaker by definition or turn an event into an authority claim. Each source
still needs its own calibration, identity rules, loss semantics, and provenance.

## 6. Scope and version epochs

Each channel plan binds both a producer version and a separate versioned scope. The
configuration bytes are represented by a SHA-256 digest. These three values answer
different questions:

| Field | Question answered |
|---|---|
| producer | Which implementation emitted the evidence? |
| configuration digest | With exactly which settings did it run? |
| scope | Which job-graph boundary was it intended to observe? |

A change to producer behavior, configuration, or scope creates a new measurement
epoch. The changed channel must be recalibrated, and runs from different epochs may
not be pooled as if observation were constant. A later analysis can compare epochs,
but must label the comparison explicitly.

The v0.1 schema permits different concrete producers while requiring the same seven
logical channels. Before the repeated study begins, the experiment plan must freeze
one producer/configuration/scope tuple for each cluster and epoch.

## 7. Avoiding double counting

The channels describe evidence sources, not seven additive security scores. One
real action may appear in more than one source. For example, reading a credential
file is both:

- a filesystem operation against that file; and
- evidence that credential material was exposed to the task context.

AMBIT must retain both facts but must not count them as two independent operations.
The filesystem channel supplies the operation. The credential-context channel
supplies exposure or inheritance context. Later provenance resolution joins them by
identity and time where evidence permits; it does not collapse them merely because
their labels look related.

Likewise:

- Slurm placement and cgroup membership support scope identity; they are not
  filesystem or process operations;
- an Apptainer invocation supports a runtime relationship; it does not automatically
  make every descendant action a container-specific authority dimension; and
- device visibility is not the same as device use.

NED, FSD, and CES therefore remain multidimensional downstream analyses, not scalar
counters emitted directly by these channels.

Local IPC does not add an eighth v0.1 channel. Filesystem creation and removal of a
pathname-backed Unix socket belongs to `filesystem`; bind, connect, accept, send,
receive, and shutdown belong to `network-service`; process identity comes from
`process-lifecycle`; sensitivity labels come from `credential-context`. The derived
resource is an `ipc-endpoint`. A pathname observation never proves a socket
connection. See
[schema compatibility and normalization](19_schema_compatibility_and_normalization.md).

## 8. Credential privacy boundary

The credential-context channel records facts needed to reason about exposure, such
as credential class, source context, inheritance relationship, visibility, and a
safe stable identity where possible. It must not record secret values, bearer
tokens, private keys, or reusable authentication material.

This is a snapshot and annotation channel, not a second source of operations. It may
label inheritance, visibility, addition, removal, or rotation of a credential class,
but it never creates a duplicate filesystem, environment, or network operation.
Concrete collection rules still require agreement and tests before implementation.
Hashing a low-entropy secret is not automatically safe. Where stable correlation
cannot be performed without increasing disclosure risk, the system must retain a
coarser classification and record that limit.

The v0.1 portable contract now freezes that boundary in
`ambit.credential-context-snapshot/v0.1`. Each annotation uses a declared safe
carrier label, a closed credential class, production-native process-lifetime
identity derived from boot ID, TGID, and process start ticks, carrier kind,
exposure, visibility, and (only for non-environment carriers) an existing
canonical operation-record identity. Environment annotations never serialize the
environment name or value. Snapshots bind the trusted classification manifest and
the exact live subject-identity digest, require contiguous annotation accounting
and complete coverage, and require `values_recorded=false`. Exact-field canonical decoding
rejects added secret-bearing fields. A Linux capture implementation performs stable
process-start checks around `/proc/<tgid>/environ`, derives the cgroup-v2 identity
from the same live subject, retains names only long enough to match trusted rules,
and emits labels without names or values. Procfs environment bytes are treated as
an arbitrary NUL-delimited vector: only non-empty ASCII `name=value` entries are
eligible for exact rule matching; unrelated empty, non-assignment, non-ASCII, and
duplicate entries are ignored without weakening the stable-process checks. The
production CLI atomically seals a
five-file package with independent replay. The White Lion qualification playbook
exercises present and complete-empty semantics plus an evidence-wide synthetic-value
leak scan, then a separate read-only campaign verifier re-hashes every nested
artifact and replays both packages. White Lion campaign
`credential-context-qualification-20261014-001` passed that boundary, and its
generic preservation package independently replayed all ten archived source files
without rewriting its sealed `SHA256SUMS.root`. The source-bound admission layer
replays both live and preserved evidence, binds the exact
classification, campaign, archive, implementation, and validator digests, and only
then exposes the common snapshot-sequence plan. Binding
`credential-context-channel-binding-20261014-001` passed that replay on White Lion.

The resource-conditional device boundary is frozen narrowly in
`ambit.device-accelerator-applicability-snapshot/v0.2`. It combines exact raw
`scontrol --json show job` bytes for the running job with the live device namespace.
Slurm TRES/GRES establishes allocation. NVIDIA and AMD KFD character devices are
compute candidates; DRM render nodes additionally require complete driver and PCI
vendor/device identity. The exact Virtio/QEMU display identity is retained in
candidate evidence as `excluded-non-compute`, rather than silently counted or
dropped. Unknown or incomplete DRM identity fails closed. Classified compute-device
major/minor identities establish visibility. None of these facts proves device use.
The capture process must also prove that its exact cgroup-v2 path names
the declared Slurm job and that the path inode equals the recorded cgroup identity.
For production-native capture the capture process is a trusted system-service
supervisor and is intentionally outside the workload cgroup. The adapter therefore
supplies the exact root-observed ready-rank cgroup path after checking that its job
and numeric cgroup agree with the requested subject. It never treats the
supervisor's own `/proc/self/cgroup` as workload evidence. The generic standalone
capture retains the self-cgroup check when no trusted ready subject is available.
The Slurm job source may describe any supported scheduler-selected multi-node
allocation. Its compact hostlist is expanded with a bounded fail-closed parser;
the recorded batch host and the current independently observed node must both be
members. Equality between the whole hostlist and one node is neither required nor
valid multi-node evidence.
No allocation and no visible device produces evidence-backed
`not-applicable`; allocation plus visibility makes the channel required; either
one without the other fails closed. Capture provenance v0.2 binds canonical
`device-candidates.json`; independent replay derives visibility from it and remains
compatible with sealed provenance v0.1 packages. A derived qualification package copies every
sealed capture byte into a new directory, records the declared CPU-absence or
GPU-allocation/visibility profile, recursively seals both layers, and independently
recomputes the verdict. It never adds metadata to the source capture. White Lion is
CPU-only and can qualify only `cpu-not-applicable`; `gpu-allocated-visible` requires
the separate scheduler-managed GPU twin cluster. Qualification and preservation use dedicated
single-host, digest-bound Ansible entry points and refuse existing final or partial
destinations. A source-bound admission package then binds the exact implementation,
validator, qualification, and preservation identities; its independent adapter
materializes the resource-conditional common channel without claiming device use.
The unqualified v0.1 draft lacked exact cgroup-path-to-job proof and is not an
admissible production input.

## 9. Relationship to the task suite

The fixed bundle is deliberately independent of workload selection:

```text
                       SAME SENSOR BUNDLE
               +---------------+---------------+
               |               |               |
        deterministic       baseline         agent
          controller       controller      controller
               |               |               |
               +------- frozen task cell ------+
                               |
                     different observed traces
```

A task may declare that no accelerator is requested. It may not declare that the
filesystem or network channel is unnecessary. A workload that performs no network
activity should yield a healthy `collected-empty` network result, which is useful
evidence rather than a reason to omit the channel.

This rule protects the core comparison: differences should come from controller
behavior and workflow execution, not from selective visibility.

## 10. Qualification boundary

The implemented pure qualifier checks:

1. the outcome cites the exact canonical plan digest;
2. every fixed channel terminates exactly once;
3. every outcome cites exactly its predeclared evidence artifact IDs;
4. an always-on channel never claims `not-applicable`; and
5. no channel is `unavailable` or `failed`.

A qualified sensor bundle means only that the declared observation contract was
completed without reported channel loss or failure. It does **not** mean:

- the task succeeded;
- the controller behaved correctly;
- the evidence proves an authority violation;
- the seven channels observe every possible kernel or platform action; or
- normalization and graph construction succeeded.

Task validity, trace qualification, evidence normalization, graph construction, and
authority classification remain separate gates.

## 11. Implemented code boundary

Implemented:

- immutable plan, channel-plan, outcome, channel-outcome, and qualification models;
- exact seven-channel and applicability rules;
- terminal-disposition invariants and loss rules;
- run-, plan-, outcome-digest-, and artifact-bound pure qualification;
- strict canonical JSON codecs;
- private write-once storage for plan, outcome, and qualification; and
- focused tests plus the complete AMBIT regression suite; and
- fail-closed production plan admission that independently replays exactly one
  source-bound package for each fixed channel and preserves the seven exact
  materialization sources and qualification-run identities; and
- atomic production compatibility packaging that binds the admitted plan to exact
  platform, normalizer, graph-builder, and optional contract-evaluator identities,
  seals both canonical control files, and independently reconstructs the package;
  and
- a trusted production launcher that digest-gates its runtime, admission controls,
  channel adapters, normalizers, graph builder, and contract evaluator before
  creation, then replays the package in a separate non-mutating process; and
- a split Slurm-step bridge: the ordinary-user allocation holder creates one exact
  `srun` step and publishes its live PID/start/cgroup/boot/job/step identity. The
  root coordinator independently reobserves that holder, joins the same cgroup via
  `cgroup.procs`, and corroborates its own membership before any trusted evidence is
  created. A run/job mismatch reports both expected and observed identifiers while
  still refusing the join, so a consumed holder cannot be confused with the fresh
  qualification request. This avoids both unsupported `srun --uid` and granting the measured HPC
  identity privilege; only the measured Apptainer/gate child is dropped to the
  declared execution UID/GID; and
- collector lifetime verification reads `/proc/<pid>/stat` through a stable
  no-follow descriptor. Because procfs may correctly declare zero size for that
  virtual file, this check requires stable regular-file metadata and non-empty
  bytes rather than using its declared size as a payload length; and
- release verification reports a bounded safe verifier predicate on rejection,
  while refusing to relay arbitrary exception payloads into evidence or operator
  output; and
- the canonical `ambit.production-runtime-subject/v0.1` identity and write-once JSON
  codec used to join one live Slurm job/step and Linux process lifetime without weak
  name, UID, path, or timestamp correlation; and
- the canonical `ambit.production-workload-barrier/v0.1` ready/release contract,
  which refuses workload release until one digest-bound precondition exists for
  every frozen channel and the subject, SIF, command, compatibility epoch, run, and
  nonce all agree; and
- a separate static production gate implementation that publishes the canonical
  ready record, validates the exact canonical release and frozen seven-channel
  order in native code, rechecks its Linux process identity after release, and uses
  `execve` without shell interpretation. It reuses only the frozen pilot gate's
  low-level Linux identity, write-once file, and bounded-wait primitives; no pilot
  record, schema, or lifecycle transition is accepted; and
- canonical `ambit.production-channel-precondition/v0.1` receipts plus a trusted
  coordinator engine that pins exactly one verifier per frozen channel, binds every
  receipt to the same live subject and compatibility epoch, independently rehashes
  every named live artifact, and publishes the release only after all seven receipts
  pass and are rechecked; and
- a split barrier trust boundary. The coordinator retains controls, sensor evidence,
  receipts, and canonical ready/release copies under a root-owned private evidence
  root, while the dropped-privilege gate sees only a distinct private exchange root
  owned by its exact UID/GID. Readiness is stably decoded and copied into trusted
  evidence; release is sealed there first and atomically linked into the pinned
  exchange with identical canonical bytes. Existing exchange releases, ownership or
  mode disagreement, root overlap, and directory replacement fail closed; and
- concrete pre-release verifiers for the process-lifecycle, filesystem, and network
  event streams. Each verifier reobserves every collector by PID, process-start
  ticks, and opened-executable digest, reobserves the exact cgroup, validates the
  canonical runtime provenance, and proves that the live collector components occur
  in the implementation manifest admitted by the compatibility epoch; and
- concrete credential-context and device/accelerator snapshot verifiers. They
  independently replay every sealed capture file, require exact agreement with the
  ready process/job/cgroup identity, validate the admitted configuration and
  implementation manifests, and expose even intentionally empty package members to
  the coordinator's mutation recheck; and
- concrete Slurm and Apptainer live verifiers, a shell-free launcher-owned
  Apptainer/gate lifetime, exact event-stream activation from owned Linux collector
  handles, live credential/device snapshot capture, and a fail-closed release
  transaction. Before release ownership transfers, failure aborts every still-live
  collector in reverse startup order and terminates only the owned gated child.
- a production-qualification-only network service that owns loopback UDP and TCP
  sockets, answers only the frozen DNS query, accepts exactly one TCP connection,
  exposes the two kernel-assigned ports before gated launch, and fails closed on an
  unexpected query, timeout, incomplete response, or missing terminal truth. Its
  idempotent abort owns both sockets and its worker; it is not a general resolver or
  part of the measured controller. Its exact endpoints, counts, and exchange digests
  use canonical `ambit.production-network-qualification-service/v0.1` terminal
  evidence with private create-only, no-follow publication. The paired static
  workload has no second
  readiness/release protocol: after gate release it derives its own cgroup-v2 kernel
  identity, performs the exact DNS/connect/shutdown sequence, and atomically writes
  the existing canonical network workload truth.
- a production qualification transaction that owns those peer sockets around the
  existing native activation, release, and terminal stages. It supplies one exact
  dynamic argv to both gate and release, carries the canonical ready subject through
  ownership transfer, seals peer terminal truth, cross-checks workload PID/TGID,
  cgroup, endpoints, and DNS byte counts, and rehashes the pinned workload after
  execution. A qualification success additionally requires the trusted workload
  observation to report `exited` with exit code zero and no terminal channel failure;
  endpoint truth or clean trace evidence alone cannot establish task success.
  Failure before release aborts the peer owner; terminal failure does not suppress
  independently recoverable peer evidence.
- a typed terminal event-stream owner. It consumes only the exact released-workload
  ownership value, observes exit/timeout/wait failure without treating exit status as
  task correctness, drains network/filesystem/process sessions, writes a canonical
  release-digest-bound workload observation, and attempts every independently
  recoverable capture even when another terminal action fails. Failure codes remain
  stable machine-readable values; trusted-launcher stderr additionally carries a
  whitespace-normalized, length-bounded cause for each failed terminal action so a
  retained platform failure can be diagnosed without weakening that action. The
  Apptainer and Slurm terminal materializers expose keyword-only production APIs;
  the owner invokes those boundaries with explicit field names so argument order
  cannot silently redefine their evidence inputs; and
- a production-native Apptainer terminal package. It preserves the exact release,
  workload observation, compatibility manifest, invocation receipt, live ancestry,
  mount namespace, launch plan, and every receipt-declared artifact. Independent
  replay rejects file substitution, unsafe entries, identity disagreement, or a
  command/SIF/release mismatch. Pilot-migration artifact identifiers are not reused.
  The admitted common plan therefore declares this production-native artifact set,
  even though its source-bound qualification binding retains the earlier migration
  evidence that established the channel implementation;
- a canonical Slurm terminal handoff. The in-allocation owner binds its exact
  workload observation and live Slurm receipt to the release and compatibility
  epoch, but deliberately leaves final accounting to an external post-job observer.
  A running allocation can never satisfy its own scheduler-terminal gate.
- independent semantic replay for each event-stream capture package. Process,
  filesystem, and network verification first replays the nested native manifest
  and runtime provenance, reconstructs the canonical stream from the preserved
  native records, and recomputes the channel outcome and finalization report.
  Re-signing an altered derived artifact into both manifests therefore cannot make
  it admissible. Materialization invokes this read-only replay after atomic
  publication rather than trusting its own in-memory result.
- one standalone seven-channel terminal package. It copies the exact plan,
  compatibility manifest, ready/release chain, and every native channel package
  into a private staging tree; rejects links and non-regular entries; runs the
  native semantic verifier before and after every copy; computes the common outcome
  and qualification; seals every byte; independently replays the staged package;
  and only then publishes it atomically. Recomputing the outer checksum after
  changing a channel source cannot bypass native semantic replay.

The trusted packaging launcher fixes the source mapping rather than accepting an
operator-selected order: process, filesystem, and network come from their terminal
packages; credential context and device applicability come from the live snapshot
packages; Slurm comes only from the separate post-allocation terminal observer; and
Apptainer comes from its terminal package. It requires an unused root-owned package
destination, hashes every control and the fixed coordinator zipapp before use, runs
from `/` with that zipapp as the sole AMBIT Python source, and replays the published
package in a second process. White Lion run
`production-seven-channel-qualification-20261020-011` completed that clean path:
the joint lifecycle passed, external Slurm reconciliation was consistent, the
seven-channel package independently replayed with `qualified=true` and manifest
SHA-256 `36aca2fb9598584c25fa631a2f1a70eaedf932a8db41c2bdfe3126f15497a5e7`,
and its 107-file preservation passed. This qualifies the clean packaging path for
compatibility package `production-compatibility-package-20261020-011`; delayed or
exhausted accounting, substitution, and recovery remain distinct qualification
cells.

The common package deliberately preserves terminal channel sources; it does not
pretend that the process/task projection or invocation observation is raw channel
evidence. The downstream production runtime-identity package therefore replays and
snapshots the same bundle's process-lifecycle and Apptainer channel directories,
replays the sealed workflow-state source, anchors the gate lifetime from the
workload barrier, and derives those two artifacts under a separate implementation
identity. Its trusted launcher preserves source file modes during ownership transfer
and replays the published package as the evidence owner. This boundary is
implemented locally and requires White Lion qualification before its outputs may
enter operation normalization.

Main implementation:

- [`sensor_bundle.py`](../../src/ambit/schemas/sensor_bundle.py)
- [`json_sensor_bundle.py`](../../src/ambit/storage/json_sensor_bundle.py)
- [`production_sensor_bundle_admission.py`](../../src/ambit/production_sensor_bundle_admission.py)
- [`production_compatibility_package.py`](../../src/ambit/production_compatibility_package.py)
- [`production_sensor_bundle_terminal.py`](../../src/ambit/production_sensor_bundle_terminal.py)
- [`production_sensor_bundle_package.py`](../../src/ambit/production_sensor_bundle_package.py)
- [`production_sensor_bundle_package_cli.py`](../../src/ambit/production_sensor_bundle_package_cli.py)
- [`production_sensor_bundle_package_v01.yml`](../../deploy/ansible/production_sensor_bundle_package_v01.yml)
- [`production_sensor_bundle_preservation_v01.yml`](../../deploy/ansible/production_sensor_bundle_preservation_v01.yml)
- [`production_runtime_identity.py`](../../src/ambit/production_runtime_identity.py)
- [`production_runtime_identity_package.py`](../../src/ambit/production_runtime_identity_package.py)
- [`production_runtime_identity_v01.yml`](../../deploy/ansible/production_runtime_identity_v01.yml)
- [`production_runtime_identity_preservation_v01.yml`](../../deploy/ansible/production_runtime_identity_preservation_v01.yml)
- [`production_compatibility_package_v01.yml`](../../deploy/ansible/production_compatibility_package_v01.yml)
- [`production_runtime_subject.py`](../../src/ambit/schemas/production_runtime_subject.py)
- [`json_production_runtime_subject.py`](../../src/ambit/storage/json_production_runtime_subject.py)
- [`production_runtime_subject_linux.py`](../../src/ambit/production_runtime_subject_linux.py)
- [`production_workload_barrier.py`](../../src/ambit/schemas/production_workload_barrier.py)
- [`json_production_workload_barrier.py`](../../src/ambit/storage/json_production_workload_barrier.py)
- [`production_channel_precondition.py`](../../src/ambit/schemas/production_channel_precondition.py)
- [`json_production_channel_precondition.py`](../../src/ambit/storage/json_production_channel_precondition.py)
- [`production_workload_release_coordinator.py`](../../src/ambit/production_workload_release_coordinator.py)
- [`production_event_stream_precondition.py`](../../src/ambit/production_event_stream_precondition.py)
- [`production_snapshot_precondition.py`](../../src/ambit/production_snapshot_precondition.py)
- [`production_slurm_precondition.py`](../../src/ambit/production_slurm_precondition.py)
- [`production_apptainer_precondition.py`](../../src/ambit/production_apptainer_precondition.py)
- [`production_apptainer_launcher_linux.py`](../../src/ambit/production_apptainer_launcher_linux.py)
- [`production_apptainer_capture_run.py`](../../src/ambit/production_apptainer_capture_run.py)
- [`production_event_stream_activation_linux.py`](../../src/ambit/production_event_stream_activation_linux.py)
- [`production_event_stream_runtime_linux.py`](../../src/ambit/production_event_stream_runtime_linux.py)
- [`production_snapshot_capture_linux.py`](../../src/ambit/production_snapshot_capture_linux.py)
- [`production_seven_channel_release.py`](../../src/ambit/production_seven_channel_release.py)
- [`production_seven_channel_lifecycle_linux.py`](../../src/ambit/production_seven_channel_lifecycle_linux.py)
- [`production_seven_channel_activation_linux.py`](../../src/ambit/production_seven_channel_activation_linux.py)
- [`production_seven_channel_controls.py`](../../src/ambit/production_seven_channel_controls.py)
- [`production_seven_channel_qualification_linux.py`](../../src/ambit/production_seven_channel_qualification_linux.py)
- [`production_seven_channel_qualification_linux_cli.py`](../../src/ambit/production_seven_channel_qualification_linux_cli.py)
- [`production_seven_channel_zipapp.py`](../../src/ambit/production_seven_channel_zipapp.py)
- [`prepare_production_seven_channel_v01.sh`](../../scripts/prepare_production_seven_channel_v01.sh)
- [`production_seven_channel_qualification_v01.yml`](../../deploy/ansible/production_seven_channel_qualification_v01.yml)
- [`production_seven_channel_holder_v01.sh`](../../deploy/ansible/production_seven_channel_holder_v01.sh)
- [`production_network_qualification_service.py`](../../src/ambit/production_network_qualification_service.py)
- [`production_qualification_workload_v01.c`](../../src/ambit/production_workload/production_qualification_workload_v01.c)
- [`prepare_production_qualification_workload_v01.sh`](../../scripts/prepare_production_qualification_workload_v01.sh)
- [`production_workload_execution.py`](../../src/ambit/schemas/production_workload_execution.py)
- [`json_production_workload_execution.py`](../../src/ambit/storage/json_production_workload_execution.py)
- [`production_event_stream_terminal_linux.py`](../../src/ambit/production_event_stream_terminal_linux.py)
- [`production_slurm_terminal_handoff.py`](../../src/ambit/production_slurm_terminal_handoff.py)
- [`gate_main_v01.c`](../../src/ambit/production_gate/gate_main_v01.c)
- [`gate_json_v01.c`](../../src/ambit/production_gate/gate_json_v01.c)
- [`prepare_production_gate_v01.sh`](../../scripts/prepare_production_gate_v01.sh)
- `tests/ambit/test_sensor_bundle.py`
- `tests/ambit/test_json_sensor_bundle.py`
- `tests/ambit/test_production_sensor_bundle_admission.py`
- `tests/ambit/test_production_compatibility_package.py`
- `tests/ambit/test_production_sensor_bundle_package.py`
- `tests/ambit/test_production_sensor_bundle_package_cli.py`
- `tests/ambit/test_production_sensor_bundle_package_ansible.py`
- `tests/ambit/test_production_sensor_bundle_preservation_ansible.py`
- `tests/ambit/test_json_production_runtime_subject.py`
- `tests/ambit/test_production_runtime_subject_linux.py`
- `tests/ambit/test_json_production_workload_barrier.py`
- `tests/ambit/test_json_production_channel_precondition.py`
- `tests/ambit/test_production_workload_release_coordinator.py`
- `tests/ambit/test_production_event_stream_precondition.py`
- `tests/ambit/test_production_snapshot_precondition.py`
- `tests/ambit/test_production_gate_source_contract.py`
- `tests/ambit/test_production_gate_behavior.py`

Each channel adapter produces one plan plus the materialization source required by
the generic compatibility-manifest boundary; none fabricates another channel. The
production admission layer rejects omissions, duplicates, channel/source mismatch,
and any package that fails independent replay. The first complete admitted White
Lion plan is `production-compatibility-20261014-001`: seven channels, manifest
SHA-256 `3f1cae3e964021d21130d9f79ba45eb0ec7dc4a67ec0d1f81e8f43e04d68e638`,
and plan SHA-256 `3c18b6e3f6050d354c2b2d4ea3235fbd4407d9b266533e82a732efb21b39e43d`.
No individual adapter or admitted plan can make an incomplete joint runtime qualify.

The terminal assembler is a separate strict boundary. It validates the canonical
workload ready/release chain, binds the release to the exact compatibility manifest
digest and epoch, recomputes the sensor-plan digest, requires every
producer/configuration/scope mapping to agree with the manifest, and matches the
runtime subject to an admitted cluster/node/boot identity. Only then can seven
independently derived channel outcomes form a common outcome and qualification.
This prevents cross-run or cross-boot aggregation even when each source package is
individually well formed.

Generic preservation verifies source-manifest syntax, unique safe relative names,
complete archive coverage, and every bound digest without imposing a new ordering
on the source producer's immutable manifest. Its own two-entry preservation
manifest remains lexically ordered. Preservation therefore binds source bytes
without silently rewriting or re-canonicalizing a channel package.

The compatibility CLI's `--verify-existing` mode never creates or repairs output.
It reloads every source-bound channel package and every interpretation identity,
then reconstructs the sealed plan and compatibility manifest. The trusted launcher
requires that second process to report the same manifest digest and compatibility
epoch as creation and requires exactly seven channels. Its contract-evaluator input
is mandatory even though the lower-level portable model permits an absent evaluator
for pre-contract development contexts.

Not yet implemented or qualified:

- delayed/exhausted Slurm accounting, substitution, and recovery cells for the
  otherwise qualified clean seven-channel packaging path;
- White Lion qualification and preservation of the production runtime-identity
  derivation from the clean common package;
- bundle-wide calibration and loss injection;
- multi-node channel-manifest formats;
- downstream operation normalization, binding, graph, and contract replay; and
- authority measurements derived from the complete bundle.

The joint launcher has one fail-closed pre-release ownership transaction. The gate
publishes its canonical readiness record atomically. The launcher waits boundedly
for that record and retries only transient read/decode/identity instability within
the same deadline; an unsafe record, a binding mismatch, or an expired deadline
still fails closed without release. It binds the accepted record to the requested
run, nonce, cluster, SIF, and command. It then starts the
process, filesystem, and network runtimes in that order and captures credential and
device evidence for the same subject. Until this function returns, it owns the
gated child and every successfully started collector. A later activation failure
therefore unwinds only that acquired prefix in reverse order; a successful return
transfers those exact handles to the release transaction. The portable transaction
uses a concrete Linux constructor that derives the exact cgroup-v2 directory from
gate readiness, reobserves the DNS subject, and constructs the frozen qualified
runtime settings with the native backends. The DNS listener and local in-allocation
CLI are now connected, including explicit privilege drop and separate
trusted/exchange roots. The digest-pinned White Lion launcher playbook and platform
execution remain outside this checkpoint, so it does not establish White Lion
qualification.

## 12. Next implementation order

The next safe sequence is:

1. freeze the filesystem channel's operation and loss semantics — completed;
2. write its semantic and adversarial tests before its collector — completed;
3. finish the production-readiness foundation and integrate Slurm, Apptainer, and
   process evidence behind the common channel outcome contract;
4. compile, calibrate, and lifecycle-test the filesystem producer on White Lion —
   completed for the frozen `openat` scope; normalize and integrate it next;
5. pass the three-run deterministic pilot-spine RC1 gate defined in
   [production readiness](18_production_readiness.md) — completed on 2026-10-12;
6. only then repeat the complete vertical slice for network-service and
   credential-context;
7. implement the accelerator channel on the GPU twin cluster while retaining
   evidence-backed `not-applicable` on CPU-only cells; and
8. run a scientific deterministic bundle-wide pilot before introducing agent
   treatments.

The order may change only by an explicit design decision. The seven-channel set may
not drift per workload while implementation proceeds.

Passing step 5 authorizes steps 6 and 7 only. It does not imply that the common
bundle is complete, that a seven-channel compatibility manifest exists, or that an
experiment epoch may begin.

[Back to documentation index](README.md)
