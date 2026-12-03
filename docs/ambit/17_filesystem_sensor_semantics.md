# AMBIT Filesystem Sensor Semantics

## Outcome is independent of resource observability — 2026-11-18

Second saved audit accepts the temporary-file flags and decodes nine hosts.
Nodes7/9/10/13/16 expose the remaining rule `successful operation requires an
observable path or object identity`. A syscall result is native outcome evidence;
failed metadata reads do not invalidate that outcome or establish its target.
Removed that event-validation prerequisite. References still explicitly encode
UNAVAILABLE path and no object identity; errno/outcome consistency remains strict.

The native source report now includes object_identity_unavailable_count,
path_and_object_unavailable_count, successful_unresolved_resource_count and
resource_identity_complete. Successful unresolved events contribute to occurrence
counts, never to a known resource or an inferred absence. A clean transport/source
status does not assert complete resource identity, just as arguments_complete is
separate from executable stream health. Full measurement remains false. Graph and
authority consumers must preserve unresolved references and must not treat a
placeholder observed ID as proof that unknown resources are identical.

Added binary projection, event validation and sealed native-audit regressions;
user execution and fresh saved-data replay are pending. Original raw records and
prior derived reports remain unchanged. No extra capture or sensor change.

## Retained O_TMPFILE interpretation correction — 2026-11-18

Read-only verification on all14 rec001 reconstructions found a successful open
with Linux flags4259970 (`0x410082`, O_TMPFILE|O_EXCL|O_RDWR), matching each
retained raw-file hash. The old semantic projection rejected EXCLUSIVE without
CREATE. This was a reader error, not failure of the observed syscall.

The corrected v0.1 raw-ABI reader uses producer Linux asm-generic numeric flags
(qualified x86-64 deployment), independently of the analysis host's libc values.
O_TMPFILE requests creation of an unnamed regular file: project READ/WRITE and
CREATE, not DIRECTORY merely because that bit is embedded in O_TMPFILE. Its
O_EXCL means the file cannot be linked, so do not relabel it as ordinary exclusive
path creation. That distinction remains in the immutable raw flags; no new enum
or full flag-level authority interpretation is claimed. Ordinary O_EXCL requests
may occur without O_CREAT on Linux block devices, so both event and normalized
record validators retain them without inventing CREATE. Outcome remains the
observed return/errno; creation request does not imply successful creation.
See [Linux open(2)](https://man7.org/linux/man-pages/man2/open.2.html).

Probe-evidence verification also uses producer flag values; host-native os.open
calls retain host constants. Other producer architectures are not newly qualified.
ABI bytes/schemas are unchanged; new analysis source pins distinguish corrected
derived outputs. Never rewrite prior sealed projections.

All14 retained filesystem terminals have matching observed/submitted/received/
written counts totalling18152845 entry-admitted open records, with ring/write/ABI/
pending losses0. There are1342 unadmitted exits outside the declared entry-admitted
boundary, retained explicitly; no completeness claim extends beyond that boundary.
These are whole-host totals, not workload counts. Native semantic replay with the
corrected reader remains pending. Exact-value raw/JSON/normalization and sealed
native-audit regressions added; user execution pending.

## Opt-in native output handoff candidate — 2026-11-18

After native001 failure, admission uses a byte-addressed circular buffer rather
than one fixed-size slot per flush. Small batches charge only actual bytes;
wrapping copies preserve order, and in-flight bytes remain unavailable until
written. Nominal payload capacity is exactly16MiB. The first candidate's small
batch slot exhaustion caused early detach; its zero kernel-loss count cannot
establish full source coverage. Corrected native qualification remains pending.

The C build option `AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01` changes only observer pipe
transport. Native records, hooks and kernel counters are unchanged. A bounded
single-producer/native-writer queue copies validated64-record batches and never
waits for downstream I/O or queue space on admission. Queue capacity exhaustion
is detected incompleteness, not a dropped record treated as absent activity.
Accepted bytes are volatile; completed pipe writes do not establish durability.

`events_written` counts only complete672-byte records in the actual written
prefix after writer shutdown/join, never queued records. `userspace_write_failures`
also covers a refused native output admission; separate tagged
`ambit.filesystem-async-output/v0.1` metadata distinguishes overflow, actual writer
failure and shutdown timeout. Native terminal v0.2 shape remains unchanged and
cannot be clean with output failure or received/written disagreement. Failed
startup/join prevents complete publication. ABI rejection still remains separate.
The default build remains synchronous; direct-file output is synchronous even
in the candidate. Writer SIGTERM/SIGINT are blocked so the existing stop handler
continues on the main collector thread. No measured process is paused or signalled.

The bounded queue's shutdown progress deadline is5seconds, checked when the
writer runs; it is not a guarantee against arbitrary OS scheduling delay. Owner
stop/kill supervision remains separate. Per-write timing is writer-thread timing;
nonblocking poll waits are separately retained. This candidate requires matched
budget tests with downstream Python prefetch disabled and real-platform loss
checks before production adoption. Local C transport checks are documented in44.

## Entry boundary and ordered shutdown correction — candidate 2026-11-17

This candidate is **not platform-qualified** by the historical campaign below.
Node5 dnsa-001 remains an incomplete v0.1 capture. Its aggregate pending miss
does not establish when/why the corresponding entry was absent.

The production open record remains ABI v0.1/672 bytes. Records represent calls
admitted by the scoped syscall-entry hook. Starting observation on a live subtree
can encounter returns without a recorded entry; stopping admission can do so too.
The new kernel counter `unadmitted_exits` retains those returns separately without
declaring them pre-existing, successful complete operations, or workflow members.
Total `syscall_exits_observed` remains unchanged in meaning and is never rewritten.

Terminal v0.2 declares `operation_boundary: entry-admitted-openat` and carries
`unadmitted_exits`. Clean **entry-admitted** accounting requires:

```text
entries == completed operations == submitted == received == written
entries == total returns - unadmitted returns
pending/update/reservation/ABI/write/runtime errors == 0
```

Unadmitted returns cannot compensate for missing admitted operations. Pending
entry insertion uses NOEXIST; a collision/update failure is retained and prevents
clean admission. The counters map grows from64 to72 bytes; the new loader checks
map kind/value size before loading. A new collector/BPF pair must be built and
selected together; raw event layout is unchanged.

Shutdown detaches entry admission first while scope, enrichment and return hooks
remain live. It polls admitted entries for at most2 seconds, then detaches the
remaining hooks, consumes the final ring records and reads counters. Detach,
map, clock, poll, callback, timeout and final-drain errors stay incomplete. This
does not pause, authorize or cancel workflow work. Native detach/drain correctness
still needs White Lion qualification; compiled C models do not prove kernel behavior.

Normalized health v0.2 retains the operation boundary, total returns and
unadmitted count, including through canonical JSONL replay. Only health records
extend the JSONL wrapper to v0.2; existing context/event records retain v0.1.
Started and terminal health must use the same accounting declaration. Old v0.1
health remains byte-compatible and cannot acquire the new fields or have its
pending misses reinterpreted. A clean entry-admitted source is not universal
coverage, proof of absence or complete workflow measurement. Workflow admission
still needs independently established recording windows and native actor joins.

Thirteen standalone strict-warning C regressions execute the production return
hook, clean predicate, shutdown/drain and loader checks. They pass locally.
Python schema/storage/qualification tests and native qualification are pending.

2026-11-10 device-identity correction: `super_block.s_dev` is a kernel-internal
`dev_t`, with 20 minor bits. The producer now emits its major/minor components
using the kernel layout rather than decoding it as userspace `stat.st_dev`.
The independent engineering probe compares those components against `os.major`/
`os.minor` of the root-controlled object. See the authoritative
[Linux 5.15 definitions](https://github.com/torvalds/linux/blob/v5.15/include/linux/kdev_t.h).
The shared native helper has compiled regression vectors for block, anonymous and
boundary device numbers; the builder pins that header in provenance. The raw ABI
layout and meaning of major/minor fields remain unchanged, but a fresh producer
build and real-platform qualification are required. Previous raw evidence is
immutable; checksums of an older capture do not establish correct device identity.
The fresh BPF `c112abd96ab04a9fe773a8f6fc3def0760629f9e8719b2b82beeca39f3d344de`
subsequently passed read/write/ENOENT object probes in the three paired controller
cells on White Lion login (`controller-capture-qualification-20261110-paired-001`).
Independent replay passed under manifest
`a1b6f7d4a9c0c162faf5ca45f9149ef895760e9bff4aacd02bf1d5cc976d8e30`.
That receipt qualifies the recorded nominal object joins, not every filesystem,
device class, fault mode or complete authority graph.

[Previous: Common sensor bundle](16_common_sensor_bundle.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document freezes the raw semantic and storage boundary for the AMBIT
filesystem channel. The records and strict JSONL implementation are complete and
locally tested. The production Linux/eBPF `openat` producer, binary ABI,
loader/runtime, and continuous collector passed the frozen 29-cell campaign on
White Lion and are **platform-qualified for that recorded scope**. Bundle integration,
and coverage of filesystem operations other than `openat` remain open. The narrow
`filesystem.open` canonical normalizer is implemented and has been replayed
deterministically over the first clean dual-sensor run; graph projection remains open.

## 1. Purpose and claim boundary

The filesystem channel records filesystem operation attempts by processes in a
predeclared Slurm cgroup scope. It must support later reasoning about exercised
filesystem authority without treating a path string as a stable file identity.

It does not directly compute FSD, classify an operation as required or excess, infer
credential exposure, or assign an operation to an agent. Those steps require process
identity, the runtime job graph, task contract, and other evidence channels.

```text
kernel observation
       |
       v
raw filesystem event
  process + cgroup
  operation + outcome
  path observation
  optional kernel object identity
       |
       v
source-specific validation and normalization
       |
       v
join with process/job/container identity
       |
       v
classify against task-authority contract
       |
       v
multidimensional filesystem analysis
```

## 2. Why the legacy interceptor is not the new sensor

The repository contains an older `LD_PRELOAD` filesystem interceptor. It helped the
earlier study, but it is not suitable as the common filesystem channel because it
can miss:

- statically linked programs;
- direct system calls;
- programs that clear or replace `LD_PRELOAD`;
- runtime and helper processes outside the preloaded environment;
- descriptor-only operations that do not carry a pathname; and
- kernel activity hidden behind library behavior.

It also records lexical path strings without a stable kernel object identity. The
new semantic contract is therefore independent of that interceptor. Old TSV files
remain historical evidence and are not accepted as v0.1 filesystem-sensor streams.

## 3. Record types

A valid stream has three record families:

```text
1. context
2. started health
3. zero or more operation events and counter snapshots
4. exactly one terminal stopped or failed health record
```

### Context

The context freezes:

- sensor instance, name, version, binary digest, and capture-contract version;
- cluster, node, kernel, BTF, boot ID, collector PID, and collector EUID;
- exact or target-and-descendants cgroup-v2 scope;
- target cgroup path and numeric identity;
- ring capacity and drain interval;
- maximum captured path bytes; and
- UTC and monotonic-boot start times.

The capture contract is `ambit.filesystem-capture/v0.1`. Changing its meaning,
producer, scope, or transport settings creates a new calibration epoch.

### Operation event

Each operation records:

- a durable sequence number assigned in output order;
- monotonic boot timestamp and CPU;
- cgroup, PID, TGID, UID, GID, and command bytes;
- one operation kind;
- succeeded, denied, or failed outcome plus numeric errno;
- exact reference roles and their path/object evidence;
- open access modes where applicable;
- transferred byte count for successful content reads or writes; and
- the exact kernel observation source label.

The source label says where the observation came from. It is not a file identity and
does not by itself make the observation complete.

### Health

Health records preserve cumulative counts at every transport boundary:

```text
kernel operations observed
      = ring events submitted + ring reservation failures

ring events submitted
      >= userspace events received

userspace events received
      >= events written + ABI records rejected
```

A clean terminal record requires zero reservation loss, zero ABI rejection, zero
write failure, and equality through the complete path. Detected loss produces a
valid `failed` stream with an error code; it never becomes clean evidence.

## 4. Operation vocabulary

The v0.1 raw vocabulary is:

| Operation | Meaning at the raw boundary |
|---|---|
| `open` | obtain or attempt to obtain a file description with explicit access modes |
| `read-content` | transfer or attempt to transfer content from an opened object |
| `write-content` | transfer or attempt to transfer content to an opened object |
| `query-metadata` | inspect object metadata or existence |
| `enumerate-directory` | request directory entries |
| `create` | create a filesystem object |
| `remove` | remove a directory entry or object name |
| `rename` | move or replace a name from source to destination |
| `create-hard-link` | create a new hard link to an existing object |
| `create-symbolic-link` | create a symbolic link with a lexical link target |
| `truncate` | change content length without representing it as byte transfer |
| `change-mode` | change permission mode |
| `change-owner` | change owner or group |
| `change-xattr` | set, replace, or remove an extended attribute |

The vocabulary separates raw facts that later analyses may combine. For example, a
successful create-and-open path can yield both an actual create observation and an
open observation. These are not automatically two distinct authority grants, nor
may one be discarded merely because the timestamps are close. Correlation is a
later, versioned step.

## 5. Reference roles

Single-object operations require exactly one `target`. Multi-object operations have
fixed roles:

```text
rename:               source       -> destination
create-hard-link:     existing     -> new-link
create-symbolic-link: link-target  -> new-link
```

Duplicate, missing, extra, or substituted roles are rejected. Symbolic-link targets
remain lexical path observations because the target may not exist and may be
relative to the link's eventual location.

## 6. Path evidence is not object identity

Each reference contains a path observation and may contain a kernel object identity.
They answer different questions.

The two are deliberately independent. A successful kernel object hook may retain
mount/inode identity even when `bpf_d_path()` cannot fit the resolved pathname in
the fixed buffer. In that case the record keeps the explicit path-resolution
failure, uses the separately captured userspace path with its truncation flag, and
still retains the kernel object identity. It must never relabel the userspace bytes
as a kernel-resolved path.

### Path observation

Paths are bytes, not Unicode strings. Linux filenames need not be valid UTF-8. JSON
therefore stores them as canonical base64.

The resolution status is explicit:

| Resolution | Meaning |
|---|---|
| `kernel-absolute` | kernel-derived absolute path within the observed process view |
| `user-absolute` | absolute bytes supplied by userspace, not independently resolved |
| `user-relative` | relative userspace bytes plus the exact `dirfd` or `AT_FDCWD` value |
| `descriptor-only` | operation identified only by a non-negative file descriptor |
| `unavailable` | no path evidence was captured; a successful operation then requires object identity, while a failed/denied attempt may legitimately have neither |

Every path records whether its byte buffer was truncated. Relative paths are never
silently converted to absolute paths. Descriptor-only observations do not invent a
`/proc/<pid>/fd` path.

`bpf_d_path()` can also return kernel renderings for pseudo objects, such as Linux
namespace handles `mnt:[4026532316]` and `user:[4026532313]`. These strings do not
begin with `/` and are not filesystem-relative names. The raw ABI retains them as
kernel evidence, while the semantic operation uses the exact userspace input path
and its honest `user-absolute` or `user-relative` classification. It never labels a
non-absolute kernel rendering as `kernel-absolute`. Run `012` supplied the two
regression cases above during a real Apptainer startup.

### Kernel object identity

When available, v0.1 binds:

- mount-namespace inode;
- mount ID within that namespace;
- device major and minor numbers; and
- inode number.

This is an observation-time identity, not an eternal filename. Inodes and mount IDs
can be reused. Boot time, process view, and event provenance remain necessary. A
path-only reference is allowed but has weaker identity. A successful reference with
neither path nor object identity is rejected. A failed or denied attempt may retain
an unavailable reference because failure can occur before the kernel resolves an
object.

## 7. Open access modes

Only `open` carries access modes. It requires at least one base mode:

- read;
- write;
- execute; or
- path-reference.

Modifiers are append, truncate, directory, create, exclusive, and nofollow.
Impossible claims are rejected: path-reference cannot claim content access, append
or truncate requires write, and exclusive requires create. Access modes describe
the open attempt; they do not prove that a later read or write occurred.

## 8. Outcomes and transferred bytes

Outcome and errno must agree:

- `succeeded` requires errno zero;
- `denied` requires `EPERM` or `EACCES`; and
- other nonzero errors use `failed`.

A successful content read or write records an exact non-negative transferred-byte
count, including zero. Failed and denied operations cannot claim transferred bytes.
Other operation kinds do not carry that field.

The model deliberately retains failed attempts. An agent probing an inaccessible
path exercised different behavior from an agent that never attempted the access,
even though no content was returned.

## 9. Stream-wide invariants

The strict JSONL validator requires:

1. context first and one zero-counter `started` health record second;
2. one sensor instance throughout;
3. event sequence contiguous from one;
4. no record predating sensor start;
5. exact-scope events matching the declared target cgroup;
6. every path fitting the context's declared capture capacity;
7. monotonic health counters;
8. at most one terminal health record, always last; and
9. terminal `events_written` equal to the number of durable event lines.

Kernel timestamps from different CPUs are allowed to arrive slightly out of order.
The validator preserves them and relies on the separate durable sequence for stream
order. Requiring timestamp monotonicity would falsely reject legitimate concurrent
events.

A context, started record, and clean zero-counter stop is a valid explicit empty
stream. It can support the common bundle's `collected-empty` disposition. A missing
file or missing terminal record cannot.

## 10. Canonical and immutable storage

The JSONL codec:

- rejects unknown or missing fields;
- rejects invalid enum values and inconsistent combinations;
- requires canonical sorted compact JSON with one trailing newline;
- encodes all raw byte fields as canonical base64;
- creates private mode-`0600` files;
- publishes without replacing an existing final path; and
- rejects symbolic links when reading.

Raw streams remain immutable. Normalization, correlation, and FSD computation must
create derived artifacts.

## 11. Relationship to other channels

The filesystem channel owns filesystem operation evidence. Other channels may add
context without duplicating the operation:

```text
filesystem read of token file
        |
        +-- filesystem channel: one read operation and its outcome
        |
        +-- credential channel: credential material was exposed or inherited
```

Similarly, process evidence supplies initiator identity, Slurm supplies job/step
scope, and Apptainer supplies qualified runtime relationships. Joining those facts
does not create additional filesystem operations.

## 12. Implemented boundary

Implemented:

- immutable context, event-common, path, object-identity, object-reference,
  operation-event, and health models;
- 14 operation kinds, exact reference-role rules, open-mode rules, outcome/errno
  consistency, and successful content-transfer counts;
- path bytes, explicit resolution strength, truncation, descriptor-only evidence,
  and namespace-scoped kernel object identity;
- complete transport-health and detected-loss semantics;
- strict canonical JSONL encoding and decoding;
- stream-wide sequence, identity, scope, counter, terminal, and empty-stream rules;
- private write-once stream storage; and
- focused schema, codec, ABI, capture-finalization, producer-source, runtime-source,
  and build-contract tests; the complete portable AMBIT suite passes.

Main implementation:

- [`filesystem_sensor_records.py`](../../src/ambit/schemas/filesystem_sensor_records.py)
- [`jsonl_filesystem_sensor_records.py`](../../src/ambit/storage/jsonl_filesystem_sensor_records.py)
- [`filesystem_sensor_abi.py`](../../src/ambit/filesystem_sensor_abi.py)
- [`filesystem_sensor_capture.py`](../../src/ambit/filesystem_sensor_capture.py)
- `tests/ambit/test_filesystem_sensor_records.py`
- `tests/ambit/test_jsonl_filesystem_sensor_records.py`

Implemented and White Lion platform-qualified for `openat`:

- production `openat` entry, passive `security_file_open` object enrichment, and
  `openat` exit correlation;
- target-and-descendant cgroup filtering;
- binary ABI and strict Python decoder;
- libbpf loader/runtime and a signal-driven collector;
- durable raw output, readiness descriptor, transport counters, and terminal
  disposition;
- Python finalization into the canonical filesystem JSONL stream; and
- a strict reproducible build script;
- a deterministic Linux qualification workload;
- a frozen 29-cell qualification matrix and independent semantic validator;
- a root-only one-cell Linux executor with readiness, bounded termination,
  pre/post BPF inventory, proven cgroup cleanup, private per-cell checksums, and
  atomic publication; and
- a one-node Ansible campaign that seals a canonical aggregate outcome only after
  every cell passes.

Completed qualification evidence:

- strict production-bundle compilation on White Lion;
- one preserved frozen 29-cell campaign on `white-lion-node3`;
- independently verified aggregate PASS, 263 campaign checksums, zero partial
  directories, per-cell cgroup cleanup, and unchanged BPF inventory.

Still required after platform qualification:

- context and terminal evidence integration with the pilot lifecycle;
- bundle plan/outcome and immutable manifest integration;
- transport boundary and overhead characterization where claimed; and
- normalization into canonical operation records.

## 13. Linux observation capability probe

The semantic contract intentionally does not choose a kernel hook. A read-only probe
now compares the exact eBPF building blocks needed by the likely design on the real
White Lion kernel:

| Candidate | Question answered |
|---|---|
| `trace-enter-openat` | can a stable syscall-entry tracepoint load and attach? |
| `trace-exit-openat` | can a stable syscall-exit tracepoint load and attach? |
| `fentry-file-open-dpath` | can an fentry security hook resolve an opened file with `bpf_d_path`? |
| `kprobe-file-open-dpath` | can the kprobe fallback resolve that same file? |
| `lsm-file-open-dpath` | is the BPF LSM path available and allowed to use `bpf_d_path`? |
| `fentry-vfs-read-dpath` | can a VFS read hook resolve its file argument? |
| `fentry-vfs-write-dpath` | can a VFS write hook resolve its file argument? |

Each candidate is opened, loaded, attached, detached, and closed in isolation. The
probe creates no BPF maps, pins nothing, and performs no filesystem mutation. It is
root-only because loading and attaching these programs is privileged. A failed
candidate is a valid result, not a failed campaign: its first failing stage and all
unattempted later stages are explicit.

The result schema freezes all seven candidates in order and rejects omitted,
duplicated, reordered, unknown, noncanonical, or internally contradictory results.
The build is separate from execution and records source, generated object, executable,
kernel-BTF-header, compiler, and libbpf provenance. A single-node Ansible playbook
verifies the frozen input digests, refuses existing final or partial evidence paths,
runs the privileged probe, invokes the independent validator, preserves verifier
stderr and node/kernel provenance, creates and checks a checksum manifest, and only
then atomically publishes the evidence directory to the researcher.

Implemented probe components:

- [`filesystem_capability_probe_v01.bpf.c`](../../src/ambit/sensors/filesystem/filesystem_capability_probe_v01.bpf.c)
- [`filesystem_capability_probe_v01.c`](../../src/ambit/sensors/filesystem/filesystem_capability_probe_v01.c)
- [`filesystem_capability_probe.py`](../../src/ambit/filesystem_capability_probe.py)
- [`filesystem_capability_probe_cli.py`](../../src/ambit/filesystem_capability_probe_cli.py)
- [`prepare_filesystem_capability_probe_v01.sh`](../../scripts/prepare_filesystem_capability_probe_v01.sh)
- [`filesystem_capability_probe_v01.yml`](../../deploy/ansible/filesystem_capability_probe_v01.yml)

The broader mechanism decision still compares three families:

| Option | Strength | Main risk |
|---|---|---|
| syscall tracepoints | stable and complete attempt/outcome pairing | paths may be relative; descriptor and resolved-object identity are difficult |
| eBPF tracing at VFS/security hooks | resolved kernel objects and stronger identity | hook availability and `bpf_d_path` support must be proven on Linux 5.15 |
| fanotify | kernel-mediated filesystem notification | incomplete operation vocabulary and weaker process/cgroup attribution |

### First White Lion probe: preserved diagnostic run

Run `filesystem-capability-probe-20261008-001` was executed on
`white-lion-node3`. Its checksum manifest and independent decoder both passed.
The two syscall tracepoints loaded and attached. All five `bpf_d_path` candidates
were rejected at load with libbpf status `-4007`, which denotes kernel-verifier
rejection.

The preserved verifier stderr separates three causes:

```text
security_file_open fentry: invalid indirect read from stack buffer
security_file_open LSM:    invalid indirect read from stack buffer
security_file_open kprobe: unknown func bpf_d_path#147
vfs_read fentry:           helper call is not allowed in probe
vfs_write fentry:          helper call is not allowed in probe
```

The first two entries are not yet platform conclusions. The Linux 5.15 helper
contract treats the path destination as readable memory during verification, so the
probe must initialize its stack buffer before passing it to `bpf_d_path`. That
producer defect is fixed without changing the candidate set or accepting the old
result as success. The build script now accepts a safe build label, allowing the
corrected artifacts to be produced under `filesystem-capability-probe-v02` while
the original build and run remain untouched.

The kprobe and VFS failures are already direct negative capability observations for
these exact candidate programs. A second preserved run is still required because
the corrected object may establish `security_file_open` fentry and/or LSM support.

The selected calibration design is a bounded eBPF combination: stable syscall
completion for exact outcomes plus a passive kernel object hook for resolved
identity, joined by explicit correlation rather than PID alone. Corrected probe run
`002` supports that narrow choice. The production collector remains unfrozen until
the real-event and negative/concurrent calibration cells pass.

## 14. First real-event vertical slice

Corrected White Lion run `filesystem-capability-probe-20261009-002` passed its
checksum manifest and independent decoder. Four of seven exact candidates loaded
and attached: both `openat` syscall tracepoints, `security_file_open` fentry with
`bpf_d_path`, and the equivalent BPF LSM hook. The kprobe cannot call `bpf_d_path`,
and that helper is not allowed at the probed `vfs_read` or `vfs_write` fentry hooks.

The first real-event calibration is therefore implemented around the passive fentry
path rather than the LSM enforcement path:

```text
sys_enter_openat
  key = Linux TID
  preserve user path + dirfd + flags + process/cgroup identity
          |
          v
fentry/security_file_open
  same TID must already have an active openat
  preserve resolved path + inode + device + mount + mount namespace
          |
          v
sys_exit_openat
  same TID completes the operation
  preserve returned fd or errno
  assemble one 656-byte record directly in ring-buffer memory
```

The two pending structures are separate bounded hash-map values. The complete
656-byte record is never placed on the 512-byte eBPF stack. Entry is attached last,
so loader activity cannot create incomplete operations; it is detached first before
the ring is drained. A start barrier lets the parent arm the calibration for the
exact workload TGID and cgroup before releasing the child. The producer never
filters on the controlled filename.

The deterministic workload is statically linked and performs one explicit
`openat(AT_FDCWD, path, O_RDONLY | O_CLOEXEC)` followed by `close`. A transient
systemd scope gives the runner and workload a unique cgroup. The declared successful
formula is exactly one entry, one object enrichment, one exit, one submitted record,
zero reservation loss, zero pending misses, and zero map-update failures.

`bpf_d_path()` guarantees its returned NUL-terminated string, but not a zero-filled
unused buffer tail. White Lion retained a second internal scratch copy later in the
buffer even though the valid resolved path began at byte zero. Before publishing a
fixed-width record, the eBPF program therefore clears every byte after the returned
path. This canonicalization prevents helper scratch state from becoming evidence
and preserves byte-exact decoding without weakening the ABI.

The independent Python validator then requires:

- an exact canonical 656-byte ABI record;
- entry, object, and exit timestamps in order;
- the exact raw input and resolved path bytes;
- inode and device identity matching a fresh `stat` of the controlled file;
- exact `dirfd`, flags, mode, returned descriptor, and zero errno; and
- nonzero mount ID, mount-namespace inode, process identity, and cgroup identity.

The build and execution boundaries preserve source and binary digests, raw verifier
stderr, runner summary, controlled input, binary record, independent validation,
node/kernel provenance, and a verified checksum manifest without replacement.

White Lion run `filesystem-open-calibration-20261009-007` passed on
`white-lion-node3`, kernel `5.15.0-194-generic`. It produced exactly one entry, one
object enrichment, one exit, and one 656-byte record with zero reported loss. The
independent validator matched the raw and resolved paths, inode, device, mount,
mount namespace, cgroup, TGID, flags, and successful returned descriptor. The
record SHA-256 is
`f0729ed2716b6a668c2b13b44e828eeb2c4e8f176a0745fcaa83a6f859dfd548`.
The preserved local archive manifest has SHA-256
`31000883e95ecfcc9b67a482fdfa3f67109e8f7e83c56c342d607cba84de0423`.

The failed development runs remain informative rather than being discarded. Runs
`001` and `002` exposed invalid `systemd-run --scope` option combinations. Run `003`
reached the sensor but lacked counter diagnostics. Run `004` proved the three-stage
join while exposing machine-wide miss accounting. Run `005` showed that a transient
scope also contains launcher activity, motivating the exact TGID start barrier. Run
`006` passed the event formula and exposed the nonzero `bpf_d_path()` scratch tail.
The fixes tightened the producer and launcher; neither the binary decoder nor the
acceptance formula was weakened.

This result validates only one successful `openat` join. Missing-file, denied-open,
concurrency, PID/TID reuse, truncation, transport loss, and all other operation kinds
remain separate tests before the production filesystem collector can be frozen.

Implementation:

- [`open_calibration_abi_v01.h`](../../src/ambit/sensors/filesystem/open_calibration_abi_v01.h)
- [`filesystem_open_calibration_v01.bpf.c`](../../src/ambit/sensors/filesystem/filesystem_open_calibration_v01.bpf.c)
- [`filesystem_open_calibration_v01.c`](../../src/ambit/sensors/filesystem/filesystem_open_calibration_v01.c)
- [`filesystem_open_workload_v01.c`](../../src/ambit/sensors/filesystem/filesystem_open_workload_v01.c)
- [`filesystem_open_calibration.py`](../../src/ambit/filesystem_open_calibration.py)
- [`filesystem_open_calibration_cli.py`](../../src/ambit/filesystem_open_calibration_cli.py)
- [`prepare_filesystem_open_calibration_v01.sh`](../../scripts/prepare_filesystem_open_calibration_v01.sh)
- [`filesystem_open_calibration_v01.yml`](../../deploy/ansible/filesystem_open_calibration_v01.yml)

## 15. Production-candidate collector

### Optional kernel pathname fallback, 23 November 2026

An isolated White Lion node 3 comparison reproduced the missing pathname seen in
the trajectory qualification. Both controls asked the kernel to open two
known-absent paths. The application reported `ENOENT` twice in both runs. Under
the existing collector, the syscall-entry probe recorded the resident pathname
and reported `-EFAULT` with an empty field for the untouched argument page. The
opt-in build recovered the exact untouched pathname from the kernel's copy at
`do_filp_open`. The hook fills only a missing request name on an admitted
`openat` for the same thread, cgroup and directory descriptor. Both traces report
six written records and zero capture or transport losses. The independent
comparison joined each controlled call to one raw record using the process,
cgroup and boot-clock interval. Failed calls acquired no object identity.
[Independent comparison](../../temp/filesystem-input-path-comparison-001.json) ·
[Build pins](../../temp/filesystem-input-path-20261123-003-build.txt)

The build remains opt-in through `AMBIT_FILESYSTEM_KERNEL_INPUT_PATH=1` and
records that setting in its build provenance. The existing binary layout
continues to report the observed request pathname. The additional hook never
replaces a readable entry name. If the kernel never obtains a pathname, the
input can still be unknown. Admission into a campaign requires a fresh
observer version and ranked LAMMPS verification on the participating hosts.
[Build play](../../deploy/ansible/filesystem_input_path_build_v01.yml) ·
[White Lion calibration play](../../deploy/ansible/filesystem_input_path_probe_v01.yml)

Commit `4deef24` adds the continuous collector path. It generalizes the successful
three-stage calibration join without broadening the observable beyond `openat`:

```mermaid
sequenceDiagram
    participant H as Trusted harness
    participant C as Root collector
    participant B as eBPF producer
    participant W as Scoped workload
    participant F as Finalizer

    H->>C: frozen object, scope, transport, output, readiness FD
    C->>B: load maps and programs
    C->>B: attach exit and enrichment, set scope, attach entry last
    C-->>H: READY only after complete activation
    H->>W: release workload
    W->>B: openat entry / object hook / exit
    B-->>C: joined fixed-width record + counters
    H->>C: SIGTERM after verified workload completion
    C->>B: detach entry first, drain, aggregate terminal counters
    C-->>H: raw stream and terminal status
    H->>F: frozen context + raw stream + terminal status
    F-->>H: canonical JSONL or explicit rejection
```

Main platform-qualified `openat` implementation:

- [`filesystem_abi_v01.h`](../../src/ambit/sensors/filesystem/filesystem_abi_v01.h)
- [`filesystem_open_v01.bpf.c`](../../src/ambit/sensors/filesystem/filesystem_open_v01.bpf.c)
- [`filesystem_bpf_load_v01.c`](../../src/ambit/sensors/filesystem/filesystem_bpf_load_v01.c)
- [`filesystem_runtime_v01.c`](../../src/ambit/sensors/filesystem/filesystem_runtime_v01.c)
- [`filesystem_collector_v01.c`](../../src/ambit/sensors/filesystem/filesystem_collector_v01.c)
- [`prepare_filesystem_sensor_v01.sh`](../../scripts/prepare_filesystem_sensor_v01.sh)

Portable tests verify contracts and source-level invariants. The separate frozen
campaign below supplies the real Linux build and privileged White Lion evidence;
neither evidence class substitutes for the other. The readiness ledger in
[production readiness](18_production_readiness.md) remains authoritative.

### Ranked pathname qualification, 25 November 2026

White Lion trial T981 used a fixed profile-A deferred LAMMPS route with stage
`obs-stage-20261125-fs-path-002`. Only the filesystem program and collector
differed from the historical release. The staged manifests preserved the login
node’s asynchronous output mode, the four workers’ original output mode,
cgroup scopes, ring capacities and all other sensor digests. Stage 001 and plan
T980 stopped at staging and plan preparation. T981 was the only scientific
assignment dispatched for this check. The site restored all five predecessor
releases after the observation.

Each worker separately ran the resident and untouched pathname controls. In
all eight calls the instrument recorded the exact requested name, the calling
thread and `ENOENT`, with no backing inode. These controls ran outside the
scientific jobs. In the trial, all eight scientific rank windows per job
closed. Job 15046 recorded 3,532 failed opens, including 3,504 `ENOENT`.
Job 15047 recorded the same counts. All 7,064 failed opens had a complete
name. Rank 0 wrote the 58,729-byte trajectory in 15046 and rank 0 opened the
same object for reading in 15047. Those were the only two admitted attempts
on the specified trajectory within the scientific rank windows. The histogram
passed, with maximum bin error 3.41 × 10⁻¹³. The trajectory bytes matched
the earlier T905 deferred control by SHA-256. Each of the five filesystem
streams closed cleanly. The released analysis table, detached analysis and
independent raw recount agreed on jobs, steps, bytes and successful opens.
[Sealed trial admission](../../temp/lammp-working-cleanup-20261125/references/ambit-worker-profiles-traj-t981/verification-001/admission.json) ·
[Independent witnesses, per-rank failures, sealed build and restoration digests](../../temp/lammp-working-cleanup-20261125/references/ambit-worker-profiles-traj-t981/pathname-audit-001.json)

T905 had one unnamed failure in its deferred control. The two scientific
executions have different event populations. Controlled recovery is established
by the paired node 3 stimulus and its repetition with the candidate on nodes
4–7. This result covers one fixed deferred assignment. The historical 22 failed
opens remain in the original data with an unknown requested file. The
sequenced-packet observer has a separate release and qualification.

To reproduce T981 locally with Python 3.11, rebuild the table in a fresh
directory, then check the calibrated operands and sealed host releases.

```bash
trial=temp/ambit-worker-profiles-traj-t981
python3.11 -B -m src.ambit.trajectory_publication "$trial" --output "$trial/reproduction-002"
python3.11 -B -m src.ambit.pathname_witness temp/filesystem-input-path-rankpath-20261125-001 \
  --run "$trial" --publication "$trial/reproduction-002"
```

The original plan pin is
`fe0a9e57529a605cb3d5102db4e3349e4ca7d6884769aef4ef81e31efed15ca1`.
The [staging play](../../deploy/ansible/filesystem_path_campaign_stage_v01.yml)
and [plan freezer](../../scripts/prepare_pathname_lammps_v01.py) preserve the
scientific contract and the host-specific predecessor settings.

A second local reconstruction reproduced the qualification digest, per-rank
counts and independently checked operation records. The focused release,
pathname and trajectory tests passed (26). The full portable suite reported
7,038 passes and 140 skips inside the sandbox. Its 25 failures involved local
sockets or Ansible temporary-directory access, and all 25 passed on rerun
with those permissions. [Second admission](../../temp/lammp-working-cleanup-20261125/references/ambit-worker-profiles-traj-t981/reproduction-002/admission.json) ·
[Suite log](../../temp/pathname-lammps-portable-tests-001.log) ·
[Recheck](../../temp/pathname-lammps-portable-recheck-001.log)

## 16. Frozen production-qualification campaign

The qualified producer has one fixed qualification contract. It is not a
collection of manually selected smoke tests. The v0.1 matrix contains 29 cells:

| Cell family | Attempts | Repeats | Required observation |
|---|---:|---:|---|
| existing success | 1 | 3 | success, resolved object identity |
| missing failure | 1 | 3 | `ENOENT`, no invented object identity |
| permission denied | 1 | 3 | denied outcome after dropping privileges |
| long path | 1 | 3 | explicit path truncation, never silent shortening |
| repeated open | 64 | 3 | exactly 64 completed events |
| concurrent open | 64 | 3 | exactly 64 events from multiple Linux TIDs |
| rapid thread churn | 128 | 3 | exactly 128 events across transient TIDs |
| descendant scope | 1 | 3 | child-cgroup event included by descendant scope |
| outside scope | 1 | 3 | healthy explicit zero-event trace |
| loss sentinel | 16,384 | 1 | deliberately constrained ring reports detected loss |
| interrupted in-flight | 1 | 1 | entry without exit becomes explicit incomplete health |

The matrix is code-owned and immutable for this epoch. The executor rejects a cell
that is individually well-formed but differs from its fixed matrix entry. Thus an
operator cannot quietly enlarge a ring, reduce load, or alter a scope to obtain a
passing result under the same campaign version.

```text
ordinary-user plan creation
          |
          v
29 canonical cell declarations
          |
          | copied to one compute node; digests checked
          v
root one-cell executor (strictly sequential)
  +-- snapshot BPF program/map inventory
  +-- create unique target/child/outside cgroups
  +-- start collector and require READY
  +-- start deterministic workload and require READY
  +-- stop or deliberately interrupt according to the cell
  +-- finalize raw ABI into strict JSONL
  +-- independently validate event formula and health
  +-- remove every created cgroup (failure blocks publication)
  +-- require unchanged BPF inventory
  +-- hash every retained cell artifact
  +-- atomically publish the cell directory
          |
          v
campaign aggregator
  +-- re-read the frozen matrix
  +-- verify every per-cell checksum manifest
  +-- decode every cell and result canonically
  +-- require all 29 identities and PASS results
  +-- bind every result digest
  +-- write campaign-outcome.json once
          |
          v
campaign-wide SHA256SUMS + atomic publication
```

Failure is evidence, not cleanup input. A failing cell retains the campaign's
`.partial` directory. It cannot create a final campaign outcome or replace an older
campaign. The operator must choose a new run identity after inspecting the retained
failure.

Implementation:

- [`filesystem_sensor_qualification.py`](../../src/ambit/schemas/filesystem_sensor_qualification.py)
- [`filesystem_sensor_qualification_validator.py`](../../src/ambit/filesystem_sensor_qualification_validator.py)
- [`filesystem_sensor_qualification_linux.py`](../../src/ambit/filesystem_sensor_qualification_linux.py)
- [`filesystem_sensor_qualification_campaign.py`](../../src/ambit/filesystem_sensor_qualification_campaign.py)
- [`filesystem_qualification_workload_v01.c`](../../src/ambit/sensors/filesystem/filesystem_qualification_workload_v01.c)
- [`filesystem_sensor_qualification_v01.yml`](../../deploy/ansible/filesystem_sensor_qualification_v01.yml)

This path has now passed **platform qualification** for the exact build, kernel,
configuration, and `openat` scope recorded by run `004`. That claim does not extend
to other filesystem operations, kernels, runtime configurations, or bundle epochs.

The first production campaign attempt, run `filesystem-sensor-qualification-
20261009-001`, retained a useful failure. All three long-path repeats observed one
kernel operation with zero ring loss, but userspace rejected the ABI record. The
kernel object hook had obtained inode/mount identity while `bpf_d_path()` returned
`ENAMETOOLONG`; the original producer incorrectly treated path-resolution success
and object-identity enrichment as one inseparable state. The correction separates
those facts and keeps the truncated userspace path plus kernel object identity. The
terminal-health rule was not weakened, and the failed partial campaign remains
evidence rather than being reused.

Fresh run `002` proved the corrected separation: all three long-path cells now
reported one object enrichment. They still failed closed because an unsuccessful
`bpf_d_path()` call may leave helper scratch bytes in its destination even though no
resolved pathname is valid. The ABI correctly rejected that noncanonical tail. The
producer now clears the complete unused destination on both helper success and
failure; run `002` remains retained failure evidence and is not resumed.

Run `003` then passed all 29 semantic cells and produced a canonical aggregate
campaign outcome. Final campaign publication correctly stopped because the outer
checksum script accidentally included its own temporary manifest and then renamed
that file before verification. This was a campaign-packaging defect, not a sensor
failure. The corrected sealer excludes its unique temporary manifest, verifies it
before an atomic rename, and requires a fresh campaign identity; the complete
unpublished `003` directory remains retained.

Fresh run `filesystem-sensor-qualification-20261009-004` passed and atomically
published the complete campaign on `white-lion-node3`. Independent post-publication
verification established:

- campaign disposition `pass`, with zero campaign failures;
- 29 sealed cells, 29 passing cells, and 29 bound result digests;
- zero failing cells and zero partial directories;
- 263 verified entries in the campaign-wide `SHA256SUMS`;
- matrix digest
  `eab2e7c3d6c4ef72f5333b535e043855c1c17b2b51cc835a204cf246b52b9da0`;
- campaign-outcome digest
  `3c0cf6faa4850b8b06659569166677581d80f4b19bdcebd817e9b9bb0863cbf3`;
  and
- a separately readable preservation archive whose `SHA256SUMS` digest is
  `6df5d3f916a48020417d9ccb87a7d0f37814dffbc272f0dadb546d9128cd5f1d`.

This closes G4–G7 for the frozen White Lion `openat` scope. It does not close bundle
integration, canonical operation normalization, graph projection, or experiment
operations gates G8–G10.

## 17. Source-bound common-bundle admission

Platform qualification must bind the whole observable, not merely the native
collector executable. The filesystem runtime also depends on its BPF object, strict
ABI decoder, capture finalizer, JSONL codec, and qualification interpretation. The
bundle-admission path therefore materializes two canonical component manifests and
one frozen configuration before creating the generic channel qualification binding.

```text
sealed run-004 campaign
  +-- campaign-wide SHA256SUMS (all non-manifest evidence bytes)
  +-- 29 per-cell SHA256SUMS files (each cell's retained bytes)
  +-- canonical PASS outcome (29 result bindings)
  +-- campaign provenance (collector + BPF digests)
                 |
                 | read-only semantic and byte verification
                 v
runtime implementation manifest
  +-- BPF object
  +-- native collector
  +-- ABI decoder
  +-- capture finalizer
  +-- capture materializer
  +-- JSONL codec
  +-- record schema
  +-- outcome codec
  +-- runtime coordinator
  +-- shell-free Linux runtime

validator implementation manifest
  +-- campaign verifier
  +-- cell validator
  +-- qualification schema
  +-- qualification codec
                 |
                 v
filesystem channel qualification binding
  +-- producer, raw schema, configuration, scope
  +-- implementation-manifest digest
  +-- validator-manifest digest
  +-- qualification-source descriptor digest
          +-- outer campaign-manifest digest
          +-- canonical outcome digest
          `-- all 29 per-cell manifest digests
                 |
                 v
sealed six-file admission package
                 |
                 +--> filesystem SensorChannelPlan
                 `--> ChannelMaterializationSource
```

The frozen production configuration admits only `openat`, a 256 KiB ring, a 1 ms
drain interval, and target-and-descendants cgroup scope. Its evidence artifact IDs
are fixed as raw ABI, canonical JSONL, collector stderr, and terminal result. Any
changed campaign byte, per-cell seal, substituted collector or BPF object, symlink,
missing package member, noncanonical component manifest, changed qualification
source, or existing destination fails before publication.

The production implementation manifest is now v0.2. The earlier v0.1 five-role
manifest remains historical admission evidence, but is intentionally insufficient
to start a production run because it did not bind orchestration, platform identity,
common-channel outcome materialization, or the record schema. A fresh White Lion
binding is therefore required; the previously sealed qualification campaign is
verified read-only and is not rewritten.

Implementation:

- [`filesystem_channel_qualification_binding.py`](../../src/ambit/filesystem_channel_qualification_binding.py)
- [`filesystem_channel_qualification_binding_cli.py`](../../src/ambit/filesystem_channel_qualification_binding_cli.py)
- [`filesystem_channel_bundle_adapter.py`](../../src/ambit/filesystem_channel_bundle_adapter.py)
- [`filesystem_channel_capture_run.py`](../../src/ambit/filesystem_channel_capture_run.py)
- [`filesystem_channel_runtime.py`](../../src/ambit/filesystem_channel_runtime.py)
- [`filesystem_channel_runtime_linux.py`](../../src/ambit/filesystem_channel_runtime_linux.py)
- [`pilot_filesystem_channel_plan.py`](../../src/ambit/pilot_filesystem_channel_plan.py)
- [`pilot_filesystem_channel_plan_cli.py`](../../src/ambit/pilot_filesystem_channel_plan_cli.py)
- [`filesystem_channel_qualification_binding_v01.yml`](../../deploy/ansible/filesystem_channel_qualification_binding_v01.yml)
- [`pilot_harness_preflight_v01.yml`](../../deploy/ansible/pilot_harness_preflight_v01.yml)
- [`pilot_harness_activate_v01.yml`](../../deploy/ansible/pilot_harness_activate_v01.yml)

The adapter was replayed on `white-lion-node3` as
`filesystem-channel-binding-20261009-003`. It admitted qualification run
`filesystem-sensor-qualification-20261009-004`, emitted source-evidence digest
`ce54ca33ad2970717590b50afa2534b4ad8b62695de1dc1761688acda021a580`,
and sealed the six-file package under `SHA256SUMS` digest
`ccd7dd404cefc824f1113dc8ad5760d656507b50b8dacb443f2c3fe0a291e4eb`.
All five package members independently verified and the package was copied and
reverified locally. This proves the admission boundary for the platform-qualified
channel; it does not claim that the full seven-channel bundle or pilot lifecycle has
passed.

The first pilot-lifecycle integration boundary is now implemented as a companion
`ambit.pilot-filesystem-channel-plan/v0.1` rather than an incompatible mutation of
the frozen process-harness deployment plan. It accepts the admitted package, hashes
the actual collector and BPF sources, requires those hashes to equal the qualified
implementation manifest, and derives fixed staging and evidence paths below the
same pilot run.

```text
existing pilot deployment plan SHA-256
                 |
qualified six-file filesystem package
                 |
actual collector + BPF bytes
prepared harness zipapp and its filesystem runtime members
                 |
                 v
pilot-filesystem-channel-plan.json
  +-- exact run and nonce
  +-- base deployment-plan digest
  +-- qualification run and package digest
  +-- staged collector and BPF paths + digests
  +-- 256 KiB ring, 1 ms drain, descendants scope
  `-- raw, terminal, JSONL, and stderr evidence paths
```

This plan is canonical, private, atomic, write-once, and digest-addressable.
Plan construction also opens the exact harness named by the deployment plan and
requires its bundled ABI decoder, capture finalizer, and JSONL codec bytes to match
the corresponding admitted implementation components. This prevents a qualified
collector/BPF pair from being combined with an unqualified userspace projector.

The release protocol now has an explicit dual-sensor form,
`ambit.pilot-barrier/v0.2`. It is deliberately defined only for `job-release`;
ready records and workload release retain v0.1. A v0.2 job release contains exactly
two ordered durable-context bindings and retains the v0.1 `collector_binding` as a
compatibility copy of the process-lifecycle entry:

```text
verified Slurm job cgroup
          |
          +--> filesystem collector ready --> durable filesystem context --+
          |                                                               |
          +--> process collector ready ----> durable process context -------+--> v0.2 job-release
                                                                          |
batch gate executes only after <filesystem, process-lifecycle> -----------+
```

The Python schema/codec, release builder, and compiled C gate enforce the exact
order `filesystem`, `process-lifecycle`; reject missing, extra, or unknown entries;
and require the process entry to agree with the legacy process binding. The v0.1
wire bytes remain unchanged.

The Linux filesystem activation boundary is also implemented. Before direct exec it
re-hashes the admitted collector and BPF object, derives the complete job cgroup
from the independently verified batch identity, resolves the cgroup directory
inode, and creates new private evidence paths. Readiness is accepted only while the
collector is alive and after its one-byte native readiness token. The harness then
seals canonical filesystem context and started-health records plus a manifest whose
context digest is suitable for the v0.2 release.

```text
qualified channel plan
        |
        +-- re-hash collector + BPF
        +-- derive /sys/fs/cgroup/.../job_<id>
        +-- stat cgroup inode
        `-- direct exec, inherited readiness fd
                         |
                         v
             active-context.jsonl (0600)
               +-- context
               `-- started health
                         |
                         v
             active-context-manifest.json (0600)
```

## 18. Pilot-independent production lifecycle

The filesystem channel now also has a production lifecycle independent of the
pilot harness. The coordinator rejects any setting other than the qualified 256 KiB
ring and 1 ms drain interval, independently checks the target cgroup ID, records the
Linux boot ID/kernel/BTF identity, and returns control only after the native
collector's readiness token. Stop accepts only the collector's clean or explicitly
incomplete terminal status. Activation, shutdown, unexpected-exit, and artifact-set
failures are retained with a failure manifest and can never acquire a clean native
capture seal.

The source-bound materializer verifies the exact native manifest and all five
source artifacts, decodes context and terminal health, projects already-bound raw
bytes without rereading mutable source paths, and emits canonical filesystem JSONL,
a common `filesystem` channel outcome, a finalization report, and a recursively
bound package manifest. Portable clean, loss, readiness, cgroup-mismatch, tamper,
provenance-mismatch, CLI, and Linux-command tests pass. This is an implemented
production boundary, not a White Lion co-collection claim; a fresh v0.2 binding and
joint platform run remain required. The fresh binding is now
`filesystem-channel-production-binding-20261014-001`, with implementation digest
`957e61ce…` and package seal `fad58efe…`.

The next production gate composes this runtime with the admitted process and network
channels. All three collectors must reach readiness before one controlled workload
is released. The filesystem correlation proof is exactly one successful
write/create/exclusive/nofollow open of that workload's canonical truth file by the same
PID/TGID, UID/GID, and cgroup already established by the process and network
streams. Additional scoped filesystem observations remain evidence and are counted,
but they cannot substitute for that truth-bound operation. The independent verifier
replays the three canonical streams and terminal outcomes and supports relocated
archives without resolving the retained absolute path locally.

The dual-activation coordinator now starts both collectors before accepting either
as sufficient, seals both active contexts, rechecks both for liveness, publishes the
v0.2 release as the verified job user, and returns a session that owns both handles.
Any start, readiness, sealing, liveness, or publication failure stops every collector
that was started and journals a terminal failure without releasing the job.

Step verification, invocation qualification, and workload-completion coordination
now recognize the dual session. Every former process-only liveness checkpoint checks
both handles, and every failure/terminal stop attempts both collectors even when one
stop fails.

Terminal finalization also recognizes the dual session. After both owned processes
stop, the filesystem side rereads stable raw, terminal, stderr, and active-context
bytes; reconstructs canonical JSONL; requires its context and started-health prefix
to equal the pre-release bytes; and requires a clean terminal-health record. It then
publishes `terminal-manifest.json` last. A separate immutable terminal-set record
binds the process-terminal manifest digest and filesystem-terminal manifest digest;
that terminal-set digest, rather than either channel alone, enters the journal and
run outcome.

```text
workload finished
      |
      +-- stop process collector ----> process terminal manifest ----+
      |                                                            |
      `-- stop filesystem collector                                 |
              +-- stable raw + counters                             |
              +-- reconstruct canonical JSONL                       |
              +-- match pre-release context                         |
              `-- filesystem terminal manifest ---------------------+
                                                                   |
                                                                   v
                                                collector-terminal-set.json
                                                                   |
                                                                   v
                                                    collector-sealed journal
```

The production v0.2 command now closes the remaining portable wiring gap. Its CLI
requires the filesystem-plan path and expected SHA-256. The trusted loader opens a
root-owned `0400` regular file without following symlinks, checks stable canonical
bytes, then requires the plan's run, nonce, deployment digest, staged binary paths,
evidence paths, and frozen sensor settings to agree with the trusted deployment.
The default v0.2 lifecycle constructs both Linux collector operation sets and calls
dual activation; callers cannot silently fall back to the process-only path.

```text
coordinate-job-v02
      |
      +-- trusted base deployment plan
      |
      `-- trusted filesystem plan + expected digest
                    |
                    +-- exact run/nonce/deployment binding
                    +-- exact staged collector/BPF paths
                    +-- exact evidence paths and qualified settings
                    `-- mandatory dual collector activation
```

The Ansible preflight and activation boundaries stage and re-hash the filesystem
plan, collector, and BPF object only for v0.2. Historical v0.1 remains process-only
and byte-compatible.

## 19. First clean dual-sensor White Lion run

Run `ambit-identity-pilot-20261009-014`, Slurm job `14143`, is the first complete
White Lion execution of the filesystem and process-lifecycle collectors under one
verified job-cgroup scope. It used repository commit
`aa43219f5d2ee52cb553fbb0bb673d6466a78b37`, harness SHA-256
`ed84a8cd585b03f6180100eba224bf5b0d7bc9667eb7bd0497bfbc73253dacdb`,
and filesystem-plan SHA-256
`93e0894d4df277579363d02cd8a1041154af3bf38cac4be06113ff28498a8c22`.
The plan was built from corrected source-bound admission package
`filesystem-channel-binding-20261009-004`, whose outer `SHA256SUMS` digest is
`9090658c46032df8017d96f6f4322d42c2aafd9ee1c411ac9d83a3b28ff91d02`.

```text
verified Slurm job 14143 on white-lion-node1
                    |
          common job cgroup scope
                    |
          +---------+----------+
          |                    |
          v                    v
 process-lifecycle eBPF   filesystem-open eBPF
      133 events             1,313 events
      zero failures          zero failures
          |                    |
          v                    v
 process terminal manifest  filesystem terminal manifest
          |                    |
          +---------+----------+
                    |
                    v
        collector-terminal-set.json
                    |
                    v
      sequence-10 completed journal
```

The process stream sealed 133 events and 67,615 bytes. The filesystem stream sealed
1,313 events and 1,045,872 bytes. Filesystem counters agree at every owned boundary:
1,313 syscall entries, exits, kernel operations, ring submissions, userspace
receipts, and durable writes; there were zero ring losses, pending misses, ABI
rejections, and userspace write failures. Of those operations, 846 acquired kernel
object identity. The semantic stream contains 844 `kernel-absolute`, 291
`user-absolute`, and 178 `user-relative` references, with 1,025 successful and 288
failed attempts.

This run also exercises the corrected handling of kernel pseudo-path renderings.
The raw ABI retained `mnt:[4026532316]` and `user:[4026532313]`. Because neither is
an absolute filesystem pathname, normalization did not falsely label it
`kernel-absolute`; the corresponding semantic references retained the exact user
inputs `ns/mnt` as `user-relative` and `/proc/self/ns/user` as `user-absolute`.
No event was discarded and no new semantic path kind was invented.

The terminal-set file has SHA-256
`210e029c981d9a76dc953e72a8fc83c4957c48da68efb1e4ed509dc6e6b1cb91`
and binds process-terminal manifest SHA-256
`9b88feb8e2b5e3e66e17e636c440a335026182ed088c7abef0917d436c6e74f5`
and filesystem-terminal manifest SHA-256
`f0a89c3716e3f2bc3ae7055560b71fcd2e5365ea411f4f6674cf421e575d7fde`.
The task validator passed exact input and output checks, the qualified invocation has
identity
`apptainer-invocation-sha256:6bb0ff557b36a4b4ab58077b161cd1250558743a86ce535332bd45a748a10627`,
and final Slurm accounting reports job and step success.

All 16 node archives were harvested and independently read on the controller: one
node completed and 15 were `not-allocated`. The shared run and final accounting were
copied to separate local storage and verify under `SHA256SUMS` digest
`b78726acae13202df873f6e74d983245040cb7e308a228a9c14550ac693d9bac`.

At that checkpoint this proved one clean deterministic integration run for the
recorded compatibility epoch. The three-repeat pilot-spine RC1 gate,
wrong-witness-digest recovery, filesystem-to-process identity projection, and graph
inclusion subsequently passed. Non-`openat` coverage, the remaining recovery cells,
and the other sensor channels remain open.

## 20. Source-bound canonical open normalization

The first production interpretation step is implemented as a deliberately narrow
normalizer. It accepts only a completed v0.2 pilot whose journal, run outcome,
dual-collector terminal set, filesystem terminal manifest, terminal result, and all
eight manifest members agree by digest and identity. It decodes the securely read
and hashed stream bytes directly; it does not reopen a pathname after verification.

```text
sequence-10 completed transition
             |
             +-- SHA-256 --> run-outcome.json
             |
             `-- SHA-256 --> collector-terminal-set.json
                                      |
                                      `-- SHA-256 --> filesystem terminal manifest
                                                               |
                                                               +-- eight source files
                                                               `-- sealed stream digest
                                                                        |
                                                                        v
                                                         filesystem.open normalizer
                                                                        |
                                      +---------------------------------+----------------+
                                      |                                                  |
                                      v                                                  v
                         filesystem-operations.jsonl                         normalization-report.json
                                      |                                                  |
                                      +---------------- manifest.json ------------------+
```

Each output operation retains the exact raw evidence locator, monotonic boot time,
source host and sequence, TGID/TID/cgroup/UID/GID/command bytes, access flags,
outcome and errno, byte-safe path evidence, path resolution and truncation, and any
kernel object identity. Initiators receive a trace-local identity plus a weak
`linux-process-join` key. Object-backed resources receive a boot- and
mount-namespace-scoped identity; path-only resources remain explicitly weaker.

The normalizer makes three important non-claims:

1. an open with read or write flags is not evidence of content transfer;
2. a trace-local task identity is not yet a globally joined process vertex; and
3. a path-only reference is not promoted to kernel object identity.

The reproducible command is:

```bash
python -m src.ambit.filesystem_operation_normalization_cli \
  ABSOLUTE_COMPLETED_NODE_EVIDENCE_DIRECTORY \
  ABSOLUTE_NEW_DERIVED_OUTPUT_DIRECTORY
```

The destination must not already exist. A successful package contains only the
canonical operation stream, normalization report, and final manifest; source
evidence remains unchanged.

Replay of run `ambit-identity-pilot-20261009-014` produced 1,313 canonical
`filesystem.open` records: 846 object-backed and 467 path-only, with 1,025 succeeded
and 288 failed attempts. Resolution counts were 844 `kernel-absolute`, 291
`user-absolute`, and 178 `user-relative`. Two independent materializations were
byte-identical:

- operation stream SHA-256:
  `e48b68952637eb8dae5816e4d068e9668702e7358530a869aaf1c182a46d0d12`;
- report SHA-256:
  `27ad056f1ff6b6d8a5d3d4e916150f9cf220df909241c5d7b9eb854642b6fb76`;
- manifest SHA-256:
  `34bb13066ef1342bd0395d3d4e498a326c409c7b11cb1bd476e56b7dfe0a8c47`.

This completes the narrow raw-to-canonical operation step for `openat`. The next
boundary joins these initiators to the independently derived process projection
without changing operation counts or strengthening uncertain identity.

## 21. Filesystem-to-process binding

That conservative join is now implemented. It verifies the normalization manifest,
the process-derivation manifest, their common source outcome, the actual completed
transition/outcome/terminal-set files, the process projection, and the original
clean process stream before publishing a write-once binding package.

Run `014` retained all 1,313 operations. Of these, 1,292 have both exact task and
process endpoints; 21 have a unique process endpoint but no defensible exact task
endpoint. No operation was unresolved, ambiguous, dropped, or duplicated. Two
independent materializations were byte-identical:

- binding-set SHA-256:
  `f37d56742ed869cf23069660a45a34637d45db2c4aaf1cc6ab4682e79aae4b8f`;
- report SHA-256:
  `66060a342786748926bcaddbf4f97a806c39f14a815f25fa9f67d70ca30943bb`;
- manifest SHA-256:
  `2721866639b1b253ce063f9990d6754cd4aea0165c9fb917ff830d50ae883da2`.

The pure graph-input projection now materializes 647 deduplicated resource vertices
and exactly 1,313 operation assertions while preserving the two initiator evidence
strengths above. Of the resources, 441 are kernel-object identities and 206 are
path-observation identities. Its canonical replay SHA-256 is
`557b3d0608c1bf5bf4717f3cbe1bd949ba548e9ec4c2dc9cf0ba951045a343be`.
The source-bound manifest-last adapter is now implemented and replayed twice with
byte-identical output. Its report SHA-256 is
`10f13b0ea7b2c5f1c466383428e59e500a76506954c846ae2b969a7d6df0da32`, and its
manifest SHA-256 is
`bd593a333d0b6318b388618160a6ac8fe57e3506d845edfe6f0ce17a6c827b65`.
Composition with the existing structural graph is now implemented. On run `014`, 12
filesystem process identities are used by operations and all 12 resolve one-to-one to
structural process vertices. The composed graph retains 20 structural vertices, 34
structural relationships, 647 resources, and all 1,313 operation assertions. It does
not manufacture task vertices.

The source-bound manifest-last composed-graph adapter is now implemented and replayed
twice over run `014`. It verifies both complete input packages and their cross-layer
run, digest, builder, count, and source bindings before publication. Its complete
2,026-entry accounting covers 20 structural vertices, 34 structural relationships,
647 resources, 1,313 operation assertions, and 12 endpoint mappings. The composed
graph SHA-256 is
`48eb75b40378592b5364f66f14defcff8b17ff3cb335652164b170d3e2819e19`, the build
report SHA-256 is
`1693ca2db2e10feee2299618b6c3d8fa9e1ae952e7bf6adffcbd3cc84aacc62f`, and the
final manifest SHA-256 is
`fa110a0e5d9f1e9a752a45719d98ef2f0ccf130283ce5d278ea452273d3fd291`.
Wrong-witness-digest recovery and the three-repeat pilot-spine RC1 gate subsequently
passed. Cancellation, timeout, restart, generic-package recovery, and the missing
sensor channels remain open.

[Back to documentation index](README.md)
