# E1 design and effort estimate

Stage A found that all 134 accepted login-submitted jobs lacked independently retained scheduler identity fields. Its in-job control linked one child through a successful native `sbatch` exec and the child's live scheduler record. E1 extends that evidence to live login and in-job submissions and measures how it behaves when two submissions share a session and a scheduler timestamp.

## Native exec record

Version the successful-exec identity ABI and its emitted JSON schema. Stage A used this stream to identify the native `sbatch` invocation. Apply the same fields and semantics to the lifecycle stream's exec record where that stream also contributes exec identity. At successful exec, capture the exec-time POSIX session ID and its namespace. Record the host-visible SID for comparison with Slurm. If namespace translation is unavailable, emit an explicit missing reason and withhold the scheduler join. Keep host and boot identity, process lifetime and boot-clock event time as the process-graph keys. [Successful-exec sensor](../../../src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c) · [Process lifecycle ABI](../../../src/ambit/sensors/process_lifecycle/abi_v01.h)

Record an exec-time `CLOCK_REALTIME` value with its source and uncertainty. Verify the supported time helper on the qualified White Lion kernel and tracing program. If direct realtime is unavailable, sample bracketed boot/realtime clock pairs in the collector, derive a realtime interval at the event boot timestamp, and emit the bounds and mapping edition. An interval crossing a clock discontinuity or an unqualified gap leaves realtime unresolved for the join. Record clock synchronization state and scheduler timezone during calibration. Old readers must reject a new record ABI cleanly, and the new normalizer must retain historical exec events with explicitly unavailable E1 fields. Store no additional command arguments in native exec records for this design.

## Live Slurm evidence and binding

For each accepted submission, a trusted, scoped reader immediately queries `scontrol show job` for the returned job ID while pending or running. Keep the raw response and a typed projection of `AllocNode:Sid`, `SubmitTime`, `UserId`, `JobName`, `Command` and `WorkDir` together with cluster, job ID, state, capture interval, scheduler version and exit status. Parse paths with spaces and qualify field spelling and timestamp precision against the deployed client. Preserve any missing field or terminal reply. Record the initial submission incarnation because a requeue can reset submit time. Store these records with the existing access control for operator evidence. [SchedMD scontrol](https://slurm.schedmd.com/scontrol.html)

Require a host/boot-aware native process lifetime, matching numeric UID and comparable SID, a calibrated interval consistent with the scheduler second, and an independent one-to-one binding before resolving a call. Job name, script path and working directory can corroborate an individually observed submission only when already bound to that process. Preserve the candidate set and return ambiguous when multiple candidates survive. Keep the fixed controller's per-child stdout ID as withheld truth for qualification, then test whether the production evidence supports a unique attribution.

## Contention control

From one parent Slurm step and one POSIX session, launch two fixed `sbatch` invocations behind a barrier. Use identical job names, script and working directory so the test actually collides on the proposed scheduler fields. Require two accepted child IDs, two distinct native exec lifetimes, the same submitting host and SID, observed submit times within one second, and identical reported scheduler submit seconds for the collision case. Retain non-colliding attempts as such under a prospectively bounded schedule. Provide a separate positive control with an independently observed unique submit discriminator. Validate the candidate set against separately captured per-invocation stdout. A false pairing in the collision case fails qualification. Include the single login and in-job submissions as positive controls.

## Requalification and effort

| Work | Engineer-days |
| --- | ---: |
| Versioned BPF exec layout, collector, decoder, JSON and normalization | 2–3 |
| Live Slurm capture, typed validation, custody and matching tests | 2–3 |
| White Lion compatibility, control runs and release evidence | 2–3 |
| **Total** | **6–9** |

Rebuild the signed or hash-pinned candidate with the deployed kernel BTF and strict warnings. Qualify program load and attachment, compatibility with v1 replay, malformed size and version handling, and byte/field agreement from BPF to normalized output. On login and a representative compute node, compare against synchronized userspace witnesses across ordinary fork/exec, a changed session, a PID namespace, failed exec, concurrent exec, and exec in a non-leader thread. Measure clock mapping error under the admitted timing conditions. Replay a bounded high-rate burst and verify event conservation, ring-buffer loss accounting, permitted target scope, detach and archive closure. Run live login, in-job and contention controls on the release candidate, then verify the combined observer's process, rank and native operation joins on one fixed distributed science run. Keep platform qualification separate from portable test results. The estimate assumes access to a White Lion qualification window and a supported SID and clock implementation on its kernel.
