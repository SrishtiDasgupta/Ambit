# Continuous observation storage and concurrent transfer

## Archived delivery-worker shutdown (25 November 2026)

The offline trajectory reader accepts an interrupted shutdown confined to the archive delivery worker when every configured recording reached EOF, all final archive checksums and counters match, every byte was acknowledged, and a fresh native audit is clean. The capture and network readers retain the original stop verdict independently. A missing receipt, unrelated storage error, conflicting count or sensor loss prevents this recovery. Only node 4 in T310 used the rule in the twenty-trial campaign. [Conditions and rejection controls](97_five_block_campaign_ledger.md#coverage-replay-of-the-original-20-lammps-trials)

## Delayed archive receipts in the five-block campaign (25 November 2026)

The recording reader sealed its local stream and saved its terminal SHA-256 before the delivery worker published the archive acknowledgement. The capture owner's stop report records which acknowledgements existed at that instant. Subsequent archive replay can verify an ordered stream against the terminal SHA-256 from that original report. The heat and trajectory readers previously required the acknowledgement to have existed at stop even when the sealed export contained this second proof.

For a selected file-access source, the offline reader now accepts verified replay of a v0.2 recording. It checks the original capture and replay manifest pins, the sealed terminal, the bound host, boot and session, the stream and terminal digests, EOF, and the materialized byte and record counts. A conflicting acknowledgement still disqualifies the source. The rank join separately requires source health, process lifetime, the observation interval and the relevant file identity. The original capture-wide stop disposition remains available in the report.

The delivery worker had a single cursor that revisited historical streams before reaching newly closed ones. A local regression reproduces late acknowledgement with twelve older streams and three new ones. The candidate worker alternates between streams registered after capture initialization and the full ledger, so older pending deliveries continue to advance. This scheduling change is locally tested. The deployed version used for the campaign is recorded in each original receipt. A White Lion storage check against a populated spool is required before promoting the candidate to a new collector release. [Delivery regression](../../tests/ambit/test_observer_delivery_worker.py) · [Archive proof and rejection tests](../../tests/ambit/test_trajectory_qualification.py)

## Filesystem-only scope and ring pressure — 2026-11-21

The continuous observer can filter filesystem opens to one pre-existing
cgroup and its descendants. A protected controller cgroup on login or a
verified Slurm parent on a compute node must exist before capture is armed.
Process, exec, SPANK and network evidence can check whether relevant actors
ran outside that filesystem scope. The filesystem producer checks membership
before admitting an `openat` and before reserving ring space at syscall exit.
A zero reservation-loss count covers admitted operations. Out-of-scope work
by pre-existing services needs a separate coverage decision.

The private White Lion comparison uses root, narrow, narrow, root order
with a 16 MiB ring throughout. In each case, three in-scope processes offer
1,000 known opens each and four sibling processes outside the target offer
25,000 each. The sealed replay counts matching PID, cgroup and fixture path
records. These fixtures model controller, preparation and worker activity
without submitting a Slurm job.

| Host | Root reservation failures | Narrow reservation failures | Known in-scope opens archived per case |
| --- | --- | --- | --- |
| Login | 0 and 0 | 0 and 0 | 3,000/3,000 in all four cases |
| Node 7 | 12,097 and 15,298 | 0 and 0 | 3,000/3,000 in all four cases |

All four narrow cells excluded the 100,000 known background opens and wrote
exactly 3,000 records each. Node 7 root captures lost records before admission to
the kernel ring. Login's last root cell separately overflowed the native
userspace handoff queue. It received 99,171 ring records and wrote 99,154, with
one overflow and a terminal write failure count of one. Only 91,693 of 100,000
known background opens reached the archive in that cell. The other login root
cell was clean. The two hosts used their respective installed recording modes.
The within-host comparisons hold mode and ring size fixed. The tests establish
scope filtering and pressure reduction for this load. An earlier in-scope
burst on node 7 still overflowed the 16 MiB kernel ring.
[Login control](../../temp/obs-pressure-fs-scope-20261121-003-white-lion-login.json) ·
[Node 7 control](../../temp/obs-pressure-fs-scope-20261121-001-white-lion-node7.json)

Real NOAA jobs 14757 and 14758 used the dedicated login cgroup and the Slurm
parent on nodes 4–7. They retained all 30 expected file opens and passed the
same scientific checks as the host-wide fixed pair. [Workflow evidence](66_noaa_fixed_capture_qualification_20261121.md#filesystem-scope-on-the-real-four-node-workflow)

## Filesystem ring capacity under a matched burst — 2026-11-21

An explicit 16 MiB capacity is available for continuous observer releases.
The White Lion node 7 control offered 100,000 opens per cell and alternated
the 4 MiB and 16 MiB settings with the same collector and recording path.
Reservation losses fell from 26,864–37,132 to 23,975–24,358. The two fixed
NOAA jobs reported zero reservation losses with 16 MiB across all five hosts.
The retained sustained-burst losses still limit complete filesystem claims
under higher load. [Capacity and workload evidence](66_noaa_fixed_capture_qualification_20261121.md#filesystem-reservation-loss)

## Native build reported; stage actual bytes, not all theoretical maxima — 2026-11-18

Recording integration runtime4d55d3b7... is reported reproducible; native notice
SO remains2f497288... (doc07 full pins). Login/compute stage plans are prepared
with explicit differing filesystem modes, a common new stage ID, and fresh local/
per-host NFS paths. Nothing is activated. Fresh post-resize path inventory is next.

Staging disk admission now measures source file sizes using the same root/NFS-owner
access path as copying, retains the64MiB per-file bound and reserves two actual
copies plus1GiB. This replaces the fixed theoretical3GiB reservation for15maximum
size files. Actual copied sizes/hashes still gate release publication; source
mutation is not admitted. Guards do not establish sustained recording capacity or
protect against all unrelated concurrent disk use. YAML parses; new boundary and
oversize regressions are pending user execution. No native/Python rebuild for this
deployment-only adjustment.

## Normal capture integration implemented; native deployment pending — 2026-11-18

The successful private-cgroup test was not the installed workflow observation
path: release48727ee8... still used runtime5621aace... and filesystem17f787c2...
with default prefetch. Normal capture can now explicitly select the tested
filesystem handoff through a root/operator-owned `recording_policy`, bound into
the immutable release identity. This is not an agent tool or workflow input.

Policy schema `ambit.observer-recording-policy/v0.1` has an explicit sorted CPU
allowance, filesystem output mode and filesystem prefetch bytes. Native-async-v0.1
requires zero downstream filesystem prefetch, preserving the tested single16MiB
native queue. Synchronous-v0.1 retains16MiB prefetch. Other channels retain their
existing buffers; absent policy preserves historical release/profile behavior.
Policy is optional only on continuous profilev0.4; legacy profiles reject it.

Systemd session units bind operator CPUAffinity; capture refuses a different live
allowance before output creation. Readiness rechecks owner, collector and storage
actor allowances, including the policy-bound filesystem reader `--prefetch-bytes0`.
No workload affinity or job setting is altered. An allowed mask is not a physical
reservation or proof of fourteen-way CPU utilization. Staging checks requested
CPUs are available before selecting a candidate; releases remain inactive until
the existing operator activation procedure.

Filesystem stdout is retained/fsynced with the native queue report. Its declared
mode/counters/record totals are checked after source stop; missing, duplicate,
malformed, mismatched or failed queue reports cannot establish clean lifecycle.
Derived output-health metadata binds stdout and native-terminal hashes and remains
separate from kernel/source semantic quality. Original stdout, health summary and
terminal are sealed. Archive materialization recomputes the summary and preserves
both raw stdout and health sidecar, rejecting resealed disagreement or a false
clean lifecycle. A clean queue is not clean kernel coverage or scientific utility.

Regressions were added before behavior changes. Actual six-pipe process controls
exercise filesystem prefetch0, preserved other-channel defaults, overflow/missing/
wrong-mode failures, archive byte reconstruction and a resealed altered summary.
Real staged files roundtrip the policy-bound release; CPU startup mismatch fails
before capture output. These fixtures deliberately do not establish native ABI
semantics. Python tests and deployment/native checks are pending (doc07).

Next sequence is focused regressions, commit/push private/pull, one observer Python
archive rebuild (native filesystem2c42148a... reused), fresh source-pinned stage/
activation, short existing readiness/control check and full paired diagnostics.
Choose per-host settings explicitly: login may use the qualified CPU allowance;
unchanged compute configurations retain their own declared defaults and need
full-run loss review. Node1 remains excluded. Do not label other channels or
multi-node workflows qualified by the prior filesystem burst result alone.

## Capacity003 archived-byte replay passes; total volume is not a capture limit — 2026-11-18

Inspected `obs-capacity003-archive-20261118-001.json`: both existing split archives
fully replay100000 records/67200000 native bytes, with context/terminal/segment
hash checks and source counter agreement. Native concatenated-byte digests are
e867733d17342e1d3637c6b35e44c191923b6f44b040242ff9e44523eb4fa20c
andcb478a79277fe8460fab15befa54c507ddcd10d6832645f4785f13e6687e9f34.
No new collection, archive mutation or event semantic decoding performed.

The100000 count is a known synthetic fixture denominator, not a continuous
recording cap. Continuous storage rolls segments without a cumulative byte/event
cutoff, within its configured recording window and finite resource availability.
These two short filesystem bursts do not establish sustained rate, repeated-burst
capacity, multi-channel concurrency, indefinite storage delivery or overhead for
real MPI workflows. Total event volume, peak/sustained rate, archive throughput,
backlog, loss counters and recording-window coverage must be assessed on complete
deterministic/agentic workflows with explicitly matched observer configuration.
Do not extrapolate a safe percentage of missing authority or close unrelated
credential/identity/state/graph gaps from this finite source/transport check.

## Retained capacity003: both large-mask cases have clean source counters — 2026-11-18

Read-only export `obs-capacity003-retained-20261118-001.json` reaches all four
cells without source-read errors. Shared-1 result is retained; split-1 and split-2
results are both retained with source/recording/queue records; shared-2 has no
result because the final live-helper lookup failed there. Do not infer the exact
exited helper PID from that traceback; it was not retained by the old check.

| Cell | Helper CPUs | Native written | Kernel reservation loss | Native queue overflow |
| --- | --- | ---: | ---: | ---: |
| shared-1 | 0,1 | 70015 | 1112 | 1 |
| split-1 | 2–15 | 100000 | 0 | 0 |
| split-2 | 2–15 | 100000 | 0 | 0 |
| shared-2 | requested0,1; final snapshot absent | 44358 | 0 | 1 |

Both split cases have clean native terminals,100000 entries/exits/submissions/
received/written, no pending/ABI/write errors, queue accepted=written67200000
bytes, EOF with no pending bytes, matching recording count100000 and zero
unacknowledged archive backlog. Helper PID/start/affinity snapshots and all four
25000-open producer loads match the request. Queue high water109536/2712864 bytes
is below16MiB. All four cases report archive completion and reader/delivery exits0
without forced stops/storage errors; archival success does not repair the losses
in shared controls. Split recordings' native_channel_clean is null: native source
health is checked separately, not inferred from EOF. Common libbpf map-BTF fallback
message occurs in all four cells, including clean cases; it does not establish the
failure cause. No new BTF engineering is justified by this message alone.

Saved digest-bound local review and frozen two-case archive inputs. Next exhaust
existing archive records with the pinned runtime and bind source/recording/storage
metadata; independent replay is pending. No need to repeat clean split cases just
to compensate for the failed administrative overall exit. Capacity004 remains
unused unless further evidence justifies it. These are synthetic source/transport
checks, not scientific results, all-channel qualification or proof of the original
workflow130-loss cause. Do not tune more socket families, CPU layouts or buffers
before moving back to matched workflow observation once this bounded check closes.

## Final helper exit must not hide native source health — 2026-11-18

Capacity003 fails in final live-affinity inspection when an owned helper is no
longer alive; original collector/cell outcome is pending read-only retained-file
inspection. Administrative diagnostic now represents known child exit with its
returncode, `available=false`, initial start ticks and
`final_attributes_verified=false`. It emits no invented final affinity. CPU and
priority inspections share the same exit-aware final wrapper; strict startup and
live identity/affinity failures remain enforced. Successful snapshot lifetime
disagreement is not excused by a subsequent exit. Source terminal/loss and helper
returncodes remain separate, with final-inspection availability explicit in the
comparison summary. This is diagnostic robustness, not collector repair or a
claim that early exit is harmless. Tests/native inspection pending (doc07).

## Capacity002: separate CPUs remove queue overflow, residual kernel loss remains — 2026-11-18

Reviewed `obs-pressure-20261118-capacity-002-white-lion-login.json` with digest-bound
local review. All four cells use native2c42148a.../BPFf9513fa6..., unchanged queues
and four25000-open producers pinned[0,1]. Helper PID/start/affinity snapshots agree
before/after; owner allowance is restored to0–15. Actual guest is16CPU. Original
report's hardcoded four-vCPU limits sentence is a labeling error; retain the
report unchanged and use its actual case CPU counts. Future wording is corrected.

| Cell | Helper CPUs | Written /100000 | Kernel reservation losses | Native queue overflows |
| --- | --- | ---: | ---: | ---: |
| shared-1 | 0,1 | 61362 | 0 | 1 |
| split-1 | 2,3 | 97182 | 2818 | 0 |
| split-2 | 2,3 | 100000 | 0 | 0 |
| shared-2 | 0,1 | 53304 | 0 | 1 |

Accepted bytes drain completely with no native writer/poll-clock/shutdown error.
Shared cases detach early, so zero kernel loss does not mean no missing opens.
Both split cases observe all100000 operations at the kernel hook; split-1 fails
2818 ring reservations before userspace and remains explicitly incomplete.
Split queue peaks3.76/4.42MB, below16MiB. Separation is useful in these repetitions,
but complete capture is not dependable yet. Burst spans315.0/313.7/319.8/287.2ms;
arrival microbursts and host/CPU scheduling are not fully controlled. No claim
about the original workflow130 losses or physical CPU exclusivity is established.

Prepared capacity003 with producers still[0,1], split helpers allowed[2..15],
and the same shared/split/split/shared order. Administrative request validation
now permits explicit canonical observer masks of at least two CPUs while producer
allowance remains exactly two; unavailable CPUs still fail without fallback.
Regressions precede the change, including real Linux child/load separation across
larger masks and owner restoration. Python/native runs pending; no collector
binary or installed service change. Expanded allowance is not a promise that a
single process uses every allowed CPU. Doc07 contains the exact commands.

## Native priority comparison: applied but insufficient — 2026-11-18

Inspected `obs-pressure-20261118-delivery-nice-002-white-lion-login.json` and saved
digest-bound local review `obs-pressure-delivery-priority-20261118-002-review-v01.json`.
All four cells use collector2c42148a..., BPFf9513fa6..., four25000-open producers
and affinity[0,1]. Helper start identities, shared cgroup/autogroup, ordinary
scheduling and before/after priority readback agree. Only delivery nice changes.

| Cell | Delivery nice | Written /100000 | Queue overflow |
| --- | ---: | ---: | ---: |
| ordinary-1 | 0 | 66481 | 1 |
| lower-delivery-1 | 10 | 70557 | 1 |
| lower-delivery-2 | 10 | 100000 | 0 |
| ordinary-2 | 0 | 59073 | 1 |

All accepted bytes drain exactly (written records times672); no native writer
failure, shutdown timeout or poll-clock error is reported. Kernel reservation
loss is zero, but overflow cells detach early, so zero kernel loss is not a
coverage claim. Clean cell queue peak2241792 bytes; overflowing peaks approach
16MiB. Recorder main-thread runnable waits are299.3/230.4/166.5/345.1ms. Fixture
burst spans490.4/558.3/609.2/483.5ms differ, limiting causal interpretation. Lower
priority does not establish a reliable complete operating point. No promotion or
acceptable-loss threshold follows. Collector activity is unavailable after early
exit in lower-delivery-1; do not convert that missing counter into zero CPU use.
The local review checks report consistency, not independent remote archive or
native semantic replay. This synthetic overload result is separate from the
historical workflow130 losses and does not prove that loss had the same cause.

## Owned delivery scheduling comparison prepared — 2026-11-18

Administrative probe only: compare unchanged continuous capture four times with
archive-worker nice0/10/10/0, using current86549cf0... runtime and2c42148a... native
collector. No rebuild, new buffer, forced record dropping or workload modification
is involved. The hypothesis is relative scheduling competition from archive
workers; disk/NFS contention, ledger waits and hypervisor scheduling remain
possible. Lower CPU weight is not a CPU cap and may fail to improve coverage.

Linux [sched(7)](https://man7.org/linux/man-pages/man7/sched.7.html) explains that
nice affects competition within scheduling groups; the probe therefore checks
helper cgroup/autogroup equality. Linux
[setpriority(2)](https://man7.org/linux/man-pages/man2/setpriority.2.html) describes
per-thread nice values; changing delivery priority is allowed only for an owned,
ordinary single-threaded worker, with identity and priority readback. Recorder and
collector remain at ordinary priority. Neither measured workflows nor installed
services are modified. This is an operating-point diagnostic, not production
promotion or a guarantee of CPU allocation. Source counters and archive closure
remain separate from successful diagnostic orchestration.

Regressions precede the behavior: reject ambiguous/combined controls, preserve
loss in repeated-cell summaries, refuse reordered cases, change only a real owned
Linux child while leaving its sibling/owner unchanged, and refuse partial priority
changes to multithreaded workers. Python/native runs are pending (doc07).

Do not select supposedly dispensable events during capture: record importance
depends on later identity, state and contract interpretation. No event importance
filter or acceptable-loss threshold is introduced by this diagnostic.

## Readiness native comparison: ordinary loss remains — 2026-11-18

Local inspection of `obs-pressure-20261118-ready-control-001-white-lion-login.json`
and `obs-pressure-20261118-ready-candidate-001-white-lion-login.json` supersedes
the pending native checkpoint below. Runtime86549cf0... reuses control c1aa40c4...
and candidate2c42148a.... Of100000 fixture opens per case, written records are:

| Case | Synchronous control | Native handoff candidate |
| --- | ---: | ---: |
| Direct file | 100000 | 100000 |
| Continuous archive delivery | 73150 | 83538 |
| Delivery after source closure | 91358 | 100000 |
| Deliberately held ledger | 100000 | 99026 |

Candidate ordinary/held cases reach16777024 queued bytes of16777216 and report
one overflow each. Accepted bytes equal written bytes; writer failures, shutdown
timeouts and poll-clock errors are zero. Ordinary collection detaches after83543
observed operations, leaving five received records unwritten plus later fixture
operations unobserved. Zero kernel ring loss therefore does not establish complete
coverage. Deferred candidate queue peaks at4617312 bytes with no overflow.

Input readiness has not resolved ordinary loss. Deferred delivery succeeding in
this and the previous candidate run supports testing competition from archive
workers, but does not isolate CPU from I/O or prove the original workflow loss
cause. Unpaced cases vary substantially; do not claim a reliable improvement from
these percentages. No production promotion, new loss threshold or workflow
completeness claim follows. Next isolate archive-worker resource competition with
unchanged capture binaries and workload before another behavior change. Do not
turn delayed delivery into the long-running production solution.

Digest-bound local extraction is `temp/obs-pressure-ready-20261118-review-001.json`.
This reviews reported counters; it is not independent remote archive replay.

## Wait callers confirmed; input-readiness candidate implemented — 2026-11-18

Portable checkpoint: the user reports all six focused modules in doc07 pass.
This supersedes the pending portable status below; Linux runtime build/native
coverage comparison remain pending, without a demonstrated loss improvement.

Saved caller report `obs-ingestion-waits-20261118-002.json` binds pstats digest
e1c20197... and confirms21 `run_recording` Event.wait calls totalling108.971252ms,
plus one thread-start wait0.2076ms. Future-result Condition.wait totals123.268782ms.
Their nested totals agree with profile002; a separate digest-bound review retains
the interpretation. Do not label all231ms lock time as contention or all109ms as
avoidable: some waiting for data is necessary, and profile timings include
scheduling. The fixed5ms sleep is nonetheless an input-wakeup mechanism that can
be replaced without delaying data that arrives before its timeout.

Implemented `CollectorStream.wait_readable(timeout)` and its prefetch-buffer
equivalent. Without prefetch, wait uses readiness on the owned nonblocking pipe;
with prefetch, use the reader condition, because queued data can exist while the
underlying pipe is empty. Data, EOF, errors and reader shutdown wake the consumer
without consuming or admitting bytes. Timeout remains5ms in the recording worker,
preserving its stop/rollover/free-space checking bound. EOF still requires complete
framing and final durable publication before a terminal is emitted. No memory,
native ABI, source counting, task behavior or storage acceptance rule changes.

Regression fixtures were added first: real pipe and prefetch readiness without
consumption, EOF, invalid bounds, and a real later-data producer. The worker-level
test holds its producer until the recorder enters readiness waiting, forbids use
of the old stop-event timer and checks exact archived bytes under both0 and16MiB
prefetch. Existing idle rollover, foreign-source refusal, partial-tail/error and
physical reserve checks remain applicable. Python tests and native comparison
are pending user execution; no new Linux result or loss fix is established.

This requires only a new observer Python archive after checks and code transfer.
Reuse C candidate2c42148a... and control c1aa40c4.... No VM resize, native C/BPF
rebuild or service promotion is selected. Inspect ordinary loss/coverage with the
new runtime; the deliberate ledger stall remains a separate failure-control
case rather than a requirement to hide arbitrary overload with more memory.

## Current profile002 verified; loss percentage is not a claim-admission rule — 2026-11-18

Verified both saved-byte replay modes: source/runtime pins, prefetch0,100000
records,67200000 bytes, EOF without residual tail and matching input/output
native digest b889e66d.... Separate digest-bound review is
`temp/obs-ingestion-profile-20261118-002-review-v01.json`. Unprofiled recording
takes609.547ms elapsed/335.508ms process CPU; profiled725.471ms/397.601ms. The
feeder may wait, and no archive workers or original load generators compete.
This establishes exact replay in that setting, not live ingestion capacity.

Profiled main-thread cumulative costs include269.7ms consume,257.7ms fixed-block
append (nested),171.8ms frame writes (nested),92.5ms hash update,72.4ms writes,
and67.0ms frame construction/join. These wall durations include scheduling and
profiler effects; do not add nested totals or call them isolated CPU costs.
Lock acquire231.3ms includes Condition/Event waits and final closure. Close costs
136.3ms and future-result waits123.3ms; ordinary publication queue pressure is0.
This does not prove a mutex contention bug or justify moving fsync yet again.
Event.wait totals109.2ms across22 calls. Code has a fixed5ms stop-event wait after
an empty read; before changing it, inspect the already-saved caller entries using
`temp/obs-ingestion-waits-20261118-002.yml`. Review001 reached JSON encoding but
passed the hash method rather than its result; review002 calls `hexdigest()`
and writes a fresh derived output. This diagnostic reporting bug is not a new
collector failure and does not alter the saved profile. It reads root-owned pstats only,
changes no source, and starts no replay, sensors, jobs or services. No further
production fix is selected from flat function-name timings alone.

### Proposed interpretation of loss; existing research gates stay in force

The user raises whether97.292% retention can support bounded research findings.
This is a question for metric-specific validity, not a newly adopted percentage
threshold. The100000 denominator is independently known for this calibration;
real workflows do not automatically supply a complete action denominator.
The ordinary failure includes24 received-but-unwritten records and2684 fixture
opens after detach. It is temporal truncation, not randomized sampling. A missing
late action could change excess incidence or a rare authority unit. Since the
research sets deduplicate authority units, retaining many repeated reads cannot
compensate for losing one distinct operation/resource. Occurrence-limit violations
also require their own retained evidence, not only set cardinalities.

Validly attributed, outcome-confirmed and unambiguously state-classified retained
actions can support positive evidence that those particular actions occurred.
That does not establish complete totals, absence of excess or the ordering of
agentic versus deterministic runs. State/identity gaps may prevent even those
positive classifications. Informative loss can differ by controller behavior;
discarding incomplete agent runs alone would also bias the comparison. Any future
partial-identification or sensitivity policy must be declared and the canonical
research plan amended before collecting affected scientific data. No affected
completeness gate is waived here; R/G/classification remain separate work.

The33.036% held-ledger case is an intentional failure test, not ordinary workflow
retention. Its early-stop disclosure and completion of all declared load opens
can support a scoped robustness/noninterference finding, subject to independent
custody checks. It is unusable as a complete exercised-authority trace. A fault
test need not preserve every event through an arbitrary collector-side stall to
demonstrate honest failure detection; do not tune memory until every deliberate
overload looks clean. Final paper limitations should follow reasonable remedies
and calibrated operating bounds, not replace that investigation. This distinction
is consistent with loss-aware tracer analysis; see
[LTTng loss accounting](https://lttng.org/docs/v2.13/), which preserves discard
counts so readers can judge whether a particular analysis remains meaningful.

## Handoff002 inspected: actual capacity overload remains — 2026-11-18

Inspected corrected candidate2c42148a... with unchanged runtime7e69e6d5...,
BPF,2CPU allowance and100000 declared opens. Verified request/report identity,
kernel accounting, actual written prefix, accepted/output byte equality and zero
downstream prefetch. Saved separate digest-bound
`temp/obs-pressure-handoff-20261118-002-review-v01.json`; original reports remain
unchanged and remote archive bytes are not independently rehashed by this review.

| Case | Observed | Written | Ring loss | Native queue high water | Overflow |
|---|---:|---:|---:|---:|---:|
| direct file | 100000 | 100000 | 0 | not used | not used |
| ordinary segmented | 97316 | 97292 | 0 | 16772992 /16777216 bytes | 1 |
| deferred delivery | 100000 | 100000 | 0 | 8049888 /16777216 bytes | 0 |
| held ledger | 33209 | 33036 | 0 | 16738176 /16777216 bytes | 1 |

The slot-fragmentation defect is corrected; the ordinary and held cases now
exhaust actual byte capacity. Both fail with callback status12 and output failure1.
Ordinary coverage omits2684 fixture opens after early detach and24 received events
not admitted to output; held coverage omits66791 opens and173 received events.
No writer I/O failure, shutdown timeout or poll-clock error is reported, and all
accepted output bytes are eventually written. Thus preservation of the accepted
prefix succeeds while whole-source coverage fails. Zero ring loss remains an
invalid success criterion after early detach. Neither candidate nor default
instrument completeness is qualified by these results.

Writer poll waits are721ms ordinary/613ms deferred/369ms held, separately from
write-call timing. They include the final drain and cannot be subtracted from
the shorter helper/load intervals. Ordinary generator window is622ms; candidate
wait has moved to a writer thread but has not disappeared. The default control
ordinary case previously passed, whereas its deferred case lost2814; these
single, unpaced bursts do not establish a separation-only or async-only benefit.

Code review finds durability syncing already in the background publisher. Ordinary
`maximum_publication_wait_nanoseconds` is0, so a full publication queue is not
established as the ordinary-case stall. Framing/hash/write work and scheduling
remain candidates for inspection. The old offline profile uses005's `append_many`
implementation and is not a current hot-path measurement.

Next run `temp/obs-ingestion-profile-20261118-002.yml`: saved complete direct-file
bytes from this run through the actual7e69e6d5... recorder with prefetch0, one
unprofiled and one main-thread-profiled pass. Both verify100000 reconstructed
records and exact input/output digests. It uses fresh private derived spools;
no sensors, cgroups, jobs, services or archive workers start. The feeder may wait,
so this diagnoses function costs, not live capacity, archive contention or a
scientific result. No further production change, buffer increase or VM resize
is selected before inspecting that current profile.

## Handoff001 inspected: candidate stops early; byte-budget regression fixed locally — 2026-11-18

Portable follow-up: the user reports the two focused native queue/collector
modules pass after correction. Rebuild/native validation remains pending.

Both fresh reports and request pins were inspected. CPU allowance remains2 with
affinity `[0,1]`,4 generators each perform25000 opens, runtime is7e69e6d5...,
control c1aa40c4... and candidate febf31cd..., with the same BPF. A separate
digest-bound `temp/obs-pressure-handoff-20261118-001-review-v01.json` preserves
the original reports and explicit coverage failures; remote archives have not
been independently rehashed by this local review.

| Case | Control written /100000 | Control ring losses | Candidate written /100000 | Candidate output admission |
|---|---:|---:|---:|---|
| direct file | 100000 | 0 | 100000 | synchronous control |
| ordinary segmented | 100000 | 0 | 7105 | overflow; source detached early |
| deferred delivery | 97186 | 2814 | 547 | overflow; source detached early |
| held ledger | 100000 | 0 | 11186 | overflow; source detached early |

Candidate pipe cases have callback status12, output failure1 and overflow1,
but no kernel reservation failures. Their admitted source counts are only
7111/552/11193; after early detach, the remaining92889/99448/88807 declared
fixture opens are unobserved. Zero ring losses is therefore not a clean source
or an improvement. Faster generator completion after detach is not a throughput
benefit either. Archive completion for the written prefix cannot restore coverage.
The existing diagnostic keeps `expected_operations_accounted=false` and does not
claim scientific measurement despite successful orchestration.

The implementation incorrectly charged each nonempty poll flush one fixed
43008-byte slot, even when it held only672 bytes. Its390 slots could exhaust
well below the advertised16MiB payload budget: deferred high water was367584
bytes. A new handshake-held-writer regression reproduced refusal after only a
few one-byte admissions, before changing the implementation. This is a candidate
implementation defect, not evidence about the original130 historical losses or
proof that the asynchronous approach cannot work. Prior full-batch tests missed
the request-size fragmentation pattern.

The corrected candidate uses an actual byte-addressed circular buffer. Producer
admission charges exact bytes, copies across wrap boundaries and refuses only
when the entire offered block cannot fit. In-flight writer bytes remain occupied
until completed; no producer can overwrite them. Capacity is now exactly16777216
payload bytes, with no per-request slot limit. ABI, ordering, prefix accounting,
nonblocking writer and explicit failure/shutdown behavior remain unchanged.
Old reports and old capacity values are not reinterpreted or rewritten.

Local validation after the fix:30 real-pipe queue scenarios pass atO0/O2 and
with address/undefined-behavior sanitizers. They include tiny-admission capacity
and unaligned wrap with short writes.62 compiled collector scenarios pass exact
independently constructed bytes and health checks, including two integrations
that hold the writer while the runtime completes2048 one-event polls, followed
by3 shutdown events. Python regression execution and native corrected-candidate
coverage remain pending. Rebuild only the C candidate under a fresh label002;
reuse runtime7e69e6d5... and retained control. No VM/service/production change.

## Focused handoff candidate: move read-ahead before blocking output — 2026-11-18

Portable checkpoint: the user reports all seven focused test modules in doc07
pass, including real reader/archive integration and complete archive checks.
This supersedes the pending portable checks below; Linux builds and native loss
comparison remain pending. No collector has been promoted or VM resized.

Current decision: pause VM resizing and SMT changes. Review confirms that
`receive_record` calls `flush_records` from the native ring-draining thread;
`flush_records` performs blocking pipe writes. The Python read-ahead thread is
downstream and shares its interpreter with framing/publication work. It cannot
guarantee native ring draining while that pipe write waits. This dependency is
established by code and observed output waits, not proof that every original loss
has this sole cause.

An explicit C build candidate, `AMBIT_FILESYSTEM_COLLECTOR_ASYNC_OUTPUT=1`, gives
pipe output one native writer thread and a bounded copy queue. The ring callback
still validates the unchanged native record ABI and batches64 records, but admits
each batch without waiting for pipe I/O or queue space. A short queue mutex covers
bounded copies/state updates, never sink I/O. In-flight bytes cannot be reused
until their complete prefix has been written. The writer uses a nonblocking owned
pipe and waits only its own thread when the receiver is not ready. Signals used
by the existing collector stop handler remain on the main collector thread.

If admission exhausts the queue, collection becomes explicitly incomplete rather
than silently discarding records or waiting on a workflow. Accepted queued bytes
are drained in order. Partial writes preserve exact prefix counts; no uncertain
suffix is retried after a terminal error. Stop detaches/drains the native source,
flushes the final admitted batch, requests writer closure and joins it before
publishing terminal counts. A five-second shutdown progress deadline is checked
by the writer; lack of scheduling can still delay execution, and the existing
owner's process-stop deadline remains separate. Writer failure, overflow or
shutdown timeout cannot produce a clean terminal. Startup/join failure refuses
complete publication. Memory is volatile and not a durability acknowledgement.

### Matched payload budget, explicit waiting and validation

The corrected native queue has a16MiB byte-addressed payload budget. The first
slot-based implementation failed the native check as documented above. The
diagnostic disables the Python16MiB read-ahead queue
for this candidate via a trusted owner/worker selection. This relocates the
existing payload allowance; it does not simply add another16MiB downstream.
Allocator metadata, pending batches and thread stacks are separate overhead,
so identical resident memory is not claimed. Default production builds and owner
behavior retain synchronous native writes and the Python queue.

The administrative request must explicitly select the handoff candidate and pin
its collector. Native queue metadata must be present on each pipe case, agree
with terminal complete-record counts, and show the downstream prefetch disabled.
A candidate discovered without that explicit selection is refused. Direct-file
control remains synchronous. Ordinary continuous archive delivery is retained;
no workflow, Slurm, Apptainer, sensor hook or task contract is changed.

`AMBIT_FILESYSTEM_ASYNC_OUTPUT_V01` reports accepted/written bytes, queue high
water, overflow, write failure, shutdown deadline/timeouts, and poll wait duration
with clock-error counts. Existing per-write timing now measures nonblocking calls
in the writer thread. Do not compare its reduced call duration alone against old
blocking writes: include separately reported poll waits and queue pressure.
Helper scheduler snapshots remain main-thread-only and do not describe the new
writer thread's runnable waiting. Total capture capacity is not established.

Local checks actually executed:60 compiled collector scenarios across default,
optimized, timing and native-queue builds pass independent exact byte/order and
source-health checks;16 standalone queue cases pass atO0/O2, plus8 under address
and undefined-behavior sanitizers. Standalone cases use real pipes/threads
and a handshake-held sink to establish admission progress without sleeping the
producer, then exercise overflow, partial ENOSPC, zero write, EINTR/short writes,
reader disappearance, stalled shutdown and repeated slot wraparound.
These are transport checks, not Linux/eBPF qualification. Python integration,
archive replay, Linux builds and native loss comparison remain pending user tests.
The Python real-pipe fixture now compares exact archived records with default
prefetch and no downstream prefetch; foreign context and physical reserve guards
remain applicable. Doc07 contains tests and conditional build steps.

Next compare current synchronous control and native handoff candidate with the
same new Python runtime, artifacts,4MiB kernel ring, operation counts and original
unrestricted two-CPU generator allowance. Preserve native loss, queue overflow,
waits, producer timing and archive closure. Neither queue placement nor local
tests guarantee no overload or repair historical missing events. No production
promotion precedes native comparison and paired workflow observation checks.

## Cloud002 inspected: exact four-vCPU target identified — 2026-11-18

The read-only query succeeded after vault authentication. Verified exact login
UUID`80e48294-be51-47b9-ac3f-b170b48e39c5` and ACTIVE status. Current guest flavor
is2vCPUs/16GiB; `compute-inhpc.large`, UUID
`2c5e28e0-a4da-48d2-b461-dd814e37e4ec`, offers4vCPUs/18GiB with matching
compute aggregate property and disk/ephemeral/swap values0. No dedicated CPU/SMT
extra spec is listed. A separate digest-bound resize plan records the exact
metadata. The cloud listing establishes an offered target, not quota availability,
physical cores or a completed resize. No VM change has occurred. Doc07 describes
using the existing provider resize operation and a fresh guest baseline; only
after actual CPU availability is verified can the capacity control proceed.

## Cloud inventory prepared using existing credentials — 2026-11-18

The Mac CLI is installed but has no ambient auth URL in this session. Existing
FlexCluster inventory already integrates storage-scoped OpenStack credentials;
reuse them for a read-only Mac-delegated VM/flavor inventory rather than assume
authentication or expose secrets. The new play selects the exact login VM and
records only its ID/name/status/current flavor plus available flavor metadata.
Credential-consuming tasks are redacted; no VM or flavor writes occur. Prior
portable fixtures exercise identity refusal, credential-free report rendering
and read-only/redacted command declarations. Attempt001 stopped while loading
the encrypted vault, before any cloud query; inspection confirms an encrypted
file and the invocation lacked a vault password source. Doc07 now prompts for
the existing vault password with fresh ID002. Tests and the actual cloud query
remain pending. This administrative step chooses
an exact resource target; it does not establish capture capacity or physical SMT.

## Next control prepared: preserve two-CPU generators — 2026-11-18

The opt-in `cpu_capacity_comparison` now requires distinct canonical two-CPU
producer and observer masks. On a four-vCPU host, generators keep CPUs0–1 while
the observer alternately shares0–1 or uses2–3. Other artifacts, ordinary continuous
delivery and operation counts stay fixed. Actual helper placements, generator
times, native health and owner restoration remain checked. The driver refuses a
two-CPU host before creating native test scopes; no fallback changes the question.
Earlier one-CPU control and ordinary diagnostic modes remain supported.

This control is implemented with regressions prepared first, but portable/Linux
checks and the four-vCPU native run are pending. It tests additional eligible
vCPU availability, not guaranteed physical processing capacity. Extra vCPUs may
still share physical resources; event arrivals can change with interference.
No machine has been resized and no hyperthreading setting has been changed.

### Hyperthreading is a separate, currently unproved hypothesis

The current guests expose CPUs0 and1 as separate guest sockets/cores with
singleton thread-sibling lists. That does not establish how the cloud maps them
to real physical cores. OpenStack explicitly states that guest-visible topology
need not correspond to host pinning; its shared CPU policy allows floating and
overcommit. Thus do not disable a guest CPU or change guest SMT knobs as a
substitute for checking physical placement. Provider-supported dedicated CPU and
thread-placement policies are a separate comparison if evidence warrants it;
changing a shared flavor in place would affect more than this test. See
[OpenStack CPU topology and pinning](https://docs.openstack.org/nova/2026.1/admin/cpu-topologies.html).

FlexCluster's BYOD configuration does not provision new VM CPU capacity merely
by changing Slurm inventory. Read-only server/flavor inventory must precede an
exact resize plan. A resize can interrupt the login guest; retain its current
state and inspect flavor RAM/disk/CPU policy before any change. See
[OpenStack instance resizing](https://docs.openstack.org/nova/xena/user/resize.html)
and doc07 for the prepared read-only inventory and conditional test procedure.

## CPU-placement001 inspected: zero losses in both controls — 2026-11-18

Inspected `temp/obs-pressure-20261118-cpu-001-white-lion-login.json` against its
prepared inputs and wrote a separate digest-bound
`temp/obs-pressure-20261118-cpu-001-review-v01.json`. All four cells retain the
selected c1aa40c4... collector/f9513fa6... BPF, four generators at25000 opens,
correct CPU placement and stable owned helper PID/start-tick identities before
and after load. Owner affinity returns from each single-CPU cell to `[0,1]`.
Each native terminal accounts100000 observed/submitted/received/written events,
zero reservation/ABI/write/pending/runtime failures, and67200000 output bytes.
All pipes reach EOF with zero residual bytes and no reader error. Two delivery
workers remain enabled during load, with no injected ledger hold. Remote case
manifest pins are retained; archive bytes have not been independently rehashed
from this local review. The driver requires archive closure before emitting the
successful report, which is distinct from independent archive verification.

| Cell | Native loss | Generator window, ms | Aggregate opens/s | Output elapsed/CPU, ms | Queue wait, ms |
|---|---:|---:|---:|---:|---:|
| shared-1 | 0 | 690.77 | 144767 | 72.90 / 9.08 | 0 |
| split-1 | 0 | 717.45 | 139383 | 112.33 / 39.55 | 0 |
| split-2 | 0 | 584.47 | 171096 | 250.62 / 32.53 | 106.21 |
| shared-2 | 0 | 1014.71 | 98550 | 189.41 / 13.04 | 26.08 |

These are whole-generator-window averages, not peak rates. Even shared cells
pass, so separation is not established as the remedy. Constraining all generators
to one CPU changes interference and the burst relative to the earlier unrestricted
two-CPU tests; do not attribute the zero-loss result to an observer-only capacity
improvement. The second split cell fills the16MiB queue despite no native loss;
the run does not establish a durable capacity margin. Collector runnable waits
remain377/327/243/516ms and recording main-thread waits426/148/269/716ms in the
helper intervals. Zero losses can coexist with substantial scheduling delays.

Next capacity experiment should preserve the original two-CPU generator allowance
while comparing shared observer execution against additional observer capacity.
That requires a host exposing more than two eligible logical CPUs; a four-vCPU
test host is a practical option. Keep artifacts, counts and continuous delivery
fixed and retain arrival timing; a CPU-placement experiment is not a constant-rate
input experiment. No VM resize, CPU reservation or real-workflow affinity change
is authorized or performed by this result. Do not pin or slow measured workflows
to obtain a clean trace. Continue remediation before deciding final limitations.

## CPU-placement comparison prepared, not a production fix — 2026-11-18

Following the baseline, the administrative pressure driver has an explicit
opt-in comparison using only owned processes. It repeats ordinary continuous
storage in shared/split/split/shared order. Generators have CPU0 affinity in every
cell; all future observer helpers inherit a single CPU, either0 or1. No CPU is
added or claimed exclusively. Actual helper main-thread affinity/lifetime is
checked around the load, generator reports retain affinity and actual times,
and the owner restores its initial settings after every cell, including errors.
Default four-case pressure behavior remains available without this option.

Both roles have a one-CPU allowance, but placement changes their interference and
can change arrival timing. These are artificial diagnostic controls, not a fair
replacement for either real workflow or the prior unrestricted baseline. Keep
native losses, output waiting, helper runnable wait, observed generator duration,
archive closure and unproved historical cause visible. No observation completeness
claim follows from affinity or successful orchestration alone.

Regression fixtures precede behavior changes. Linux-gated tests use real children
to exercise affinity inheritance/restoration and pre-registration generator
placement; no cgroup or sensor claim is made by file stand-ins. Tests and native
comparison remain pending user execution. See doc07 for exact commands and pins.

Remaining loss and uncertainty are recorded during investigation. Final paper
limitations and usable operating limits must follow reasonable remediation and
calibration, not preempt them. If required records remain missing, absence cannot
be interpreted as an absent action or a complete exercised-authority measurement.

## Resource baseline inspected: five two-vCPU guests — 2026-11-18

Inspected all five `obs-cpu-20261118-001-HOST.json` reports: exact requested
host set, source digest, schema, diagnostic ID, positive monotonic interval and
non-regressing aggregate CPU counters agree. A separate exclusive-created
`temp/obs-cpu-20261118-001-review-v01.json` binds each original file digest;
the source reports are unchanged.

Login and nodes4–7 each expose two logical CPUs and probe affinity `[0,1]`.
The probe's visible user.slice quota is `max 100000`, with effective CPUs `0-1`;
other absent controls remain unavailable. This is not an inspection of a running
collector's cgroup. All guests identify as OpenStack Nova; topology does not
establish physical host CPU exclusivity. Over roughly1.004 seconds the login
host is97.01% idle and compute hosts99.5–100% idle; steal counters do not advance.
Login CPU-pressure `some` increases5308 microseconds; compute increases are
0/0/920/828 microseconds. Memory and I/O pressure totals do not increase in these
intervals. None of this establishes spare capacity during the earlier burst.

Current root free space is2.42/2.63/7.22/2.64/4.93GiB respectively. In particular,
login/node4/node6 have limited headroom; avoid copying whole archived captures
back onto their root filesystems.

Next choose an explicit diagnostic CPU-capacity comparison, with identical
artifacts and fixed producer CPU allowance, and retain arrival timing, output
wait, runnable wait and native loss accounting. The present host snapshots do
not justify resizing all nodes or changing real workflow scheduling. Additional
observer capacity would require a separately approved resource change; an
owned-process affinity comparison on existing CPUs would test placement only,
not the effect of adding capacity. No new production correction is selected by
this baseline, and the other observation gaps remain open.

## Immediate implementation: read-only resource baseline — 2026-11-18

The first research recommendation is now represented by
`observer_cpu_resource_diagnostic_v01.yml` and its bounded source-pinned driver.
It reads login and nodes4–7 without launching workflows or changing resource
settings. CPU-mask, cgroup-ancestry and file-reading regression fixtures are
prepared; portable and native checks are pending. The procedure is in doc07.
This is a baseline for choosing a controlled comparison, not a loss fix or a
claim about historical collector quotas. The existing capture architecture and
raw evidence remain unchanged.

## Research review: CPU contention and trace backpressure — 2026-11-18

Status: investigation and recommendations only; no new architecture, CPU
reservation, kernel scheduler policy, service configuration or workload behavior
is adopted by this review. The user reports the scheduler-interpretation
regression module passes. Existing012 raw evidence and the separate digest-bound
wait review remain unchanged.

### Local evidence and its limits

Ordinary012 collector output:292ms elapsed/24ms CPU; collector main-thread
runnable wait211ms and recording main-thread wait349ms in the helper interval.
These intervals overlap and have different boundaries. They establish contention
and output-path waiting, not an exact per-call split, a uniquely identified cause
for each loss, a two-vCPU diagnosis for all cluster nodes, or the historical130
missing events. Current code has a synchronous native callback-to-blocking-pipe
write, then a Python read-ahead thread, framing/segment writer and local publisher,
followed by independent delivery processes. The producer can therefore stop
reading its kernel ring while an output call waits, even with buffering farther
downstream. Existing segmentation, acknowledged transfer, retries and immutable
source binding remain useful; they do not eliminate this dependency or allocate
CPU capacity. Python framing still loops over records inside each fixed block;
its actual contribution requires profiling rather than language-based inference.

### Established approaches and applicability

| Primary source | Established mechanism | Application and constraint for AMBIT |
|---|---|---|
| [Mogul and Ramakrishnan, USENIX ATC1996](https://www.usenix.org/conference/usenix-1996-annual-technical-conference/eliminating-receive-livelock-interrupt-driven) | Receive processing can starve other necessary work; schedule the whole pipeline for progress. | Do not give an unbounded busy-polling receiver all CPU while its consumer cannot run. This is an analogy, not a diagnosis that AMBIT has network interrupt livelock. |
| [Welsh et al., SEDA, SOSP2001](https://www.sosp.org/2001/papers/welsh.pdf) | Explicit stage queues, controlled worker pools and batching manage overload. | Bound concurrency by measured service capacity; more threads/stages are not automatically better. Its request-shedding techniques cannot silently remove AMBIT's required observations. |
| [Cantrill et al., DTrace, USENIX ATC2004](https://www.usenix.org/legacy/publications/library/proceedings/usenix04/tech/general/full_papers/cantrill/cantrill.pdf) | Per-CPU buffering, wait-free probe processing and explicit drop counts. | Keep observation work bounded and report losses. A mature tracer's explicit drops are not permission to label an incomplete AMBIT run complete. |
| [Ousterhout et al., Shenango, NSDI2019](https://www.usenix.org/conference/nsdi19/presentation/ousterhout) | A dedicated I/O coordination core and rapid reassignment of other cores balance latency and CPU efficiency. | Give collector draining an explicit resource budget; do not implement its custom scheduler or kernel-bypass stack for AMBIT. |
| [Fried et al., Caladan, OSDI2020](https://www.usenix.org/conference/osdi20/presentation/fried) | Fast allocation responds to bursty demand and shared-cache/hyperthread interference; static partitioning is not a universal solution. | CPU reservation is a testable operating choice, not proof of loss freedom. Physical cores, SMT siblings and VM scheduling still matter. |
| [Perfetto service model](https://perfetto.dev/docs/concepts/service-model) | Payloads use owned shared-memory chunks; control IPC is separate. | Consider an efficient trusted-observer handoff that does not require a consumer response for every small record batch. App-authored Perfetto data is not a substitute for AMBIT's independent host truth. |
| [Perfetto buffering](https://perfetto.dev/docs/concepts/buffers) | Buffer sizes account for producer rates and scheduling gaps; overrun counters expose loss. | Size each stage from measured bursts and scheduling delay, not free disk/RAM alone. Buffering masks finite stalls, not sustained overload. |
| [DPDK processing models](https://doc.dpdk.org/guides/prog_guide/ethdev/ethdev.html) | Both same-core processing and multi-core pipelines are supported, using bursts and per-core queue ownership. | Compare the cost of handoffs with stage isolation; extra queues/context switches are a tradeoff. Do not add DPDK or permanently busy-poll on the shared two-CPU host. |
| [Kafka batching design](https://kafka.apache.org/38/design/design/) and [bounded batching delay](https://kafka.apache.org/41/configuration/producer-configs/#linger.ms) | Larger common-format blocks reduce repeated calls/copies; batching has an explicit latency tradeoff. | Measure actual records per write. Our64-record maximum is not a guarantee: flush-after-poll permits small batches. Bounded observer-side coalescing is an option to evaluate, not an already proved correction. |
| [OpenTelemetry resilience](https://opentelemetry.io/docs/collector/resiliency/) | Persistent sending queues separate delivery/recovery from downstream outages. | Existing local segments already serve much of this role. A remote queue/database cannot recover events lost before custody and adds operational cost. |
| [OpenTelemetry scaling guidance](https://opentelemetry.io/docs/collector/scaling/) | Locate the constrained stage; adding workers can overload the backend further. | Diagnose CPU versus output/storage limits before increasing worker count or queue size. |
| [Fluent Bit backpressure](https://docs.fluentbit.io/manual/administration/backpressure) | Memory/filesystem buffers absorb stalls; pausing inputs can still lose data. | Kernel event producers cannot safely be paused as ordinary log-file readers can. Local disk remains finite and requires explicit exhaustion handling. |
| [Linux BPF ring buffer design](https://docs.kernel.org/bpf/ringbuf.html) | Shared buffers preserve cross-CPU event ordering; sharded map topologies are available. | Per-source/node partitioning can isolate load, but a blanket per-CPU conversion changes memory/order semantics important for fork/exec/task migration. |
| [Linux cgroup CPU controls](https://docs.kernel.org/admin-guide/cgroup-v2.html) | CPU weights, maximum bandwidth and exclusive cpuset partitions have different meanings. | A weight or affinity mask alone is not a dedicated CPU. Check existing quotas/partitions first; deployment support is kernel-version dependent. |
| [Python3.10 threading](https://docs.python.org/3.10/library/threading.html) | Python bytecode threads share the interpreter lock; I/O overlap is still useful. | Keep Python for orchestration/analysis; profile its live recording work. Native batches or separate processes can help, but need actual CPU capacity. No whole-codebase rewrite or runtime migration is justified. |

### Capacity and burst reasoning

The [Network Calculus book](https://leboudec.github.io/netcal/latex/netCalBook.pdf),
section1.4, bounds backlog from offered arrivals and guaranteed service. For a
burst-plus-rate arrival envelope b+r*t and a rate/latency service R,T with R>=r,
the simple bound is b+r*T; it is not an empirical guarantee for Linux scheduling.
We have not established such a service guarantee for White Lion. Sustained input
above output capacity cannot be repaired by finite buffering. A4MiB ring holding
672-byte payloads covers about31ms at a hypothetical200000 events/sec, even
before ring headers and existing backlog are allowed for. This is illustrative,
not012's measured peak rate or a proposed buffer setting.

### Recommended sequence, constrained to the current project

1. Audit actual observer resource limits: effective CPU sets, quota/throttling,
   physical versus SMT/virtual CPUs, VM steal where exposed, CPU/I/O pressure and
   available local storage. Use read-only diagnostics; do not enable scheduler
   features or silently change priorities. Linux's [PSI interface](https://docs.kernel.org/accounting/psi.html)
   distinguishes resource stalls and helps interpret sizing; averages alone miss
   short bursts, so use bounded-window counters and existing direct timing too.
2. Conduct one explicit resource-capacity comparison before rewriting transport.
   If additional CPUs are available, keep private test producers' CPU budget
   fixed while giving observer components additional capacity. Simply adding
   vCPUs can speed producers too, changing the offered event rate; record actual
   rates, bursts, scheduling gaps and all loss counters. No particular one-core
   budget or4-vCPU configuration is admitted as sufficient. Extra capacity alone
   is not equivalent to protected capacity, and guest vCPUs need not be physical
   cores. Any infrastructure/placement change requires a reviewed deployment and
   unchanged, declared workload allocation for later scientific comparisons.
3. If the resource budget needed is unacceptable or waits persist, prototype one
   narrow generic ingestion improvement. Candidate principles: remove redundant
   copies/per-record object work and prevent blocking output from holding up
   kernel-buffer consumption, using a bounded native/shared-memory handoff or
   efficiently committed raw chunks. Preserve source identity, safe framing,
   counters, ordering, crash custody and the existing archive contract. The
   current read-ahead queue is already implemented; adding another queue without
   changing the blocking dependency or CPU demand is not the design objective.
   Choose one transport after profiling; do not build both, a database cluster,
   a scheduler or a new sensor family.
4. Keep continuous segment delivery for long workflows. Moving every upload to
   job end merely shifts pressure to finite local disk. Maintain independent
   per-host/source streams, immutable segment identity, idempotent acknowledgments
   and conflict refusal for concurrent MPI/multi-node transfers. Sharding should
   follow producer/boot/channel identity and proven causal relationships, not
   filenames, UID or timestamp proximity. Preserve cross-run access boundaries.
5. Qualify the chosen operating point across the existing sensors together, then
   the agreed deterministic and agentic workflow with the same observer budget.
   Include baseline contention and bursts, long enough capture for repeated
   segment turnover, restart/recovery and all trace health checks. Report CPU,
   memory, local-disk use, throughput, worst/tail drain delay and workload overhead.
   Replay bytes/source counts independently; do not accept a completion return
   code or one clean synthetic case as complete graph observation.

Protected CPU and a small capture path are complementary. Shared-memory queues
still require a scheduled consumer; more cores do not fix slow disks, unnecessary
copies or an incorrect trace decoder. Retries protect delivered custody, not
upstream events. Scope filtering is permissible only when declared by observation
scope and based on trusted identities; filtering likely-excess actions, sampling
required events, or changing task choices to ease collection biases the study.
[LTTng's non-blocking/optional blocking modes](https://lttng.org/man/1/lttng-enable-channel/v2.15/)
make the tradeoff explicit: finite tracing buffers cannot promise all records
under arbitrary offered load while also promising never to delay producers.
AMBIT must establish complete capture for its declared tested operating range and
explicitly refuse completeness outside it. These sources justify sound engineering
and honest limits, not a paper claim that loss is scientifically harmless.

The research contribution remains job-graph authority measurement. No new CPU
scheduler, cluster-protection mechanism, mandatory workflow gateway or workload
pause is proposed. Instrument resource allocation and measured overhead belong
in the experimental testbed description and must be identical across compared
conditions. Native trace quality, attribution, contract classification, oracle
utility and R/G/A/E/U remain separate gates. This review recommends a direction;
implementation/admission decisions remain to be made from the resource audit.


## Pressure012: measured output waits and corrected sched_info interpretation

Inspected all four cases and independently checked selected collector c1aa40c4...,
BPF f9513fa6...,100000 attempted opens per case, submitted+lost totals, complete
record/pipe byte/EOF accounting and diagnostic timing byte/call/clock counts.
Losses0 direct/8233 ordinary/4065 deferred/808 held-ledger. Native ABI/write/
pending/runtime errors and timing clock errors are zero. Ordinary writes take
292.002ms elapsed/23.735ms CPU, leaving268.267ms off CPU. Its longest write takes
21.069ms elapsed/0.023ms CPU. Deferred writes take296.345ms/23.705ms CPU; the
injected-lock control takes692.975ms/29.221ms CPU (longest359.220ms). Direct
output's off-CPU total is23.797ms. These directly locate substantial waiting
inside the output path; they do not separate blocked writing from runnable wait
within each call or assign individual lost kernel records to that wait.

The initial diagnostic incorrectly used `sched_schedstats` as a gate for task
`/proc/PID/schedstat` availability. Kernel source shows these task fields use
`CONFIG_SCHED_INFO`/`sched_info`, independently of the auxiliary SCHEDSTATS knob:
[proc implementation](https://raw.githubusercontent.com/torvalds/linux/v5.15/fs/proc/base.c),
[sched_info enable check](https://raw.githubusercontent.com/torvalds/linux/v5.15/include/linux/sched/stat.h).
The raw lifetime-bound counters were preserved, so no rerun is needed to recover
them. A fresh derived review `temp/obs-pressure-20261118-012-wait-review-v01.json`
binds the unchanged source report digest and interpretation references. Original
report availability labels remain untouched. In the ordinary matched helper
window, collector runnable queue wait is211.340ms; recording main-thread wait
349.460ms. Deferred counterparts are273.328ms/332.125ms. CPU scheduling contention
is observed, not merely inferred from a two-CPU host or aggregate CPU totals.
Write timing includes final drain; helper counters do not. Never subtract these
unmatched intervals to claim exact blocked-write duration. Reader main-thread
statistics exclude its other threads. These are diagnostic findings, not proof
of the original130 missing events or universal capacity.

Corrected the Mac-only scheduler reader: auxiliary knob state is context, not a
gate. Three valid nonnegative task counters and monotonic lifetime-bound deltas
are required, with running-time/timeslice advancement to establish collection
activity. Missing/unsupported/all-zero inactive counters stay unavailable.
Regression tests cover knob0 with active counters, old false labels with retained
data, missing auxiliary setting, missing counters, inactive zeros and backward
deltas. The user reports the requested regression module passes. No C/Python archive rebuild,
cluster rerun, sysctl change or installed service update is needed for this
diagnostic interpretation correction. Next performance decisions must address
the observed output/CPU waits, not another speculative flag or buffer change.


## Direct write/scheduler timing diagnostic — implemented, native execution pending

Following011, no additional storage/performance behavior is changed. The C-only
build accepts explicit `AMBIT_FILESYSTEM_COLLECTOR_WRITE_TIMING=1` (default0).
It measures elapsed monotonic and main-thread CPU duration around native record
output writes, preserving the syscall's return value and errno, and emits one
tagged JSON metadata line on the separately retained collector stdout after raw
closure. Aggregates include calls, completed bytes, total elapsed/CPU duration,
longest write's elapsed and corresponding CPU duration, calls over1ms, clock
failures and reported clock resolutions. No per-event diagnostic log or new BPF
hook; the raw ABI and terminal health counts remain separate and unchanged.

Elapsed-minus-CPU includes both blocked calls and runnable scheduling delay. Do
not label the entire gap as pipe/disk wait. Preserve raw times and resolution-
limited CPU/wall inversions rather than clamp them; aggregate uncertainty can be
as large as timed-call count times combined clock resolution. Clock failures or
unknown resolution make timing unavailable without rewriting raw source health.
Timing clocks add overhead and can perturb the profiled schedule; these controls
are diagnostic and are not capacity/overhead benchmarks or scientific runs.
The scope includes final drain writes, while existing helper snapshots exclude
final drain; do not subtract counters across unmatched windows.

The Mac diagnostic also reads owned helpers' `/proc/PID/schedstat` and the kernel
`sched_schedstats` enable setting, with PID/lifetime rechecks. Supported three-
field snapshots provide running time, runnable queue wait and timeslices for the
owned main thread only; absent/disabled/unsupported counters stay unavailable,
with raw disabled counters retained where readable. No sysctl setting is changed.
This does not measure all recording worker threads or establish workflow identity.
Field semantics follow the kernel's
[scheduler statistics documentation](https://docs.kernel.org/scheduler/sched-stats.html).

Actual collector harnesses at O0, O2 and diagnostic-O2 passed12 scenarios each
locally with independent expected-byte/order checks. A controlled transport delay
measured about55.08ms elapsed/0.071ms CPU in its longest call. Fault controls prove
clock failure cannot turn ENOSPC into repeated EINTR retries or change raw health.
Portable pytest adds absent/disabled scheduler counters, backward deltas,
precision-limited clocks and missing/duplicate/malformed timing reports. The user
reports all three requested portable modules pass; native execution is pending.
Build the diagnostic C candidate;
reuse observer Python604ab517... and BPF. Installed binaries/services and normal
production compilation remain unchanged. Procedure: doc07.


## Pressure011: optimized collector does not close the live-loss gate — 2026-11-18

Inspected the four-case report and independently checked selected optimized
collector54ff7d46.../unchanged BPF f9513fa6...,100000 attempted opens per case,
submitted+lost accounting, written/received counts and all segmented pipe byte/
EOF totals. Native ABI/write/pending/runtime errors are zero. Losses:0 direct,
7259 concurrent delivery,0 deferred delivery,8071 held-ledger. Run010's respective
losses were564/6242/14705/4318. Single sequential trials vary; optimization does
not establish a reduction in ordinary live-capture loss or justify changing
production upload policy. The ordinary native source remains incomplete.

Collector CPU in the measured ordinary readiness-to-load-exit window is80ms
(010:140ms), while recording CPU remains270ms. The ordinary input queue fills
with27.98ms measured budget wait and no publication-slot wait. Deferred recording
also fills its queue (108.15ms wait) but captures every event; held-ledger loses
8071 events. Queue saturation is neither a per-event loss attribution nor proof
of a unique cause. The driver storage/archive closure gate passed; this local
report inspection does not independently rehash remote archived payloads.

Stop speculative performance changes and identical repeats. Next measure actual
collector output-call wall/CPU duration and scheduler waiting, rather than infer
them from total CPU, queue peaks or write counts. That diagnostic must remain
bounded and observer-only, preserve separate raw health counts and disclose its
own timing overhead. No larger buffers, deferred production transfer, CPU upgrade,
storage rewrite, service promotion or workflow rerun is justified by011 alone.
The original workflow loss cause and other semantic/attribution gaps remain open.


## Pressure010: deferred delivery is not established as the fix — 2026-11-18

Checked the four-case v0.2 report, artifact identities,100000-attempt accounting,
native written/received totals and all segmented pipe byte/EOF counts. Losses:
564 direct,6242 concurrent delivery,14705 deferred delivery,4318 injected ledger
hold. All native ABI/write/pending/runtime error counts are zero. Deferred case
has no delivery workers during load and retains a pinned closure checkpoint;
the diagnostic's subsequent closure/archive gate completed. Concurrent and
deferred queues peak11517728 and5476352 bytes, below16MiB, with zero input-budget
or publication-slot wait. Thus loss persists without observed downstream queue
saturation and without concurrent upload processes. This single comparison does
not establish removal of concurrent delivery as a fix, prove that delivery is
harmless, or isolate a sole historical cause. Keep continuous production delivery.

The existing collector build recipe uses no explicit C optimization flag. Next
test explicit `-O2` compilation of the same native collector/runtime sources;
keep64-record batching, BPF, Python runtime604ab517..., host, buffers and all four
diagnostic cases unchanged. The C-only build accepts a whitelisted
`AMBIT_FILESYSTEM_COLLECTOR_OPTIMIZATION=2` setting, recording optimization,
compiler flags and build-script hash in provenance. Default recipe remains
unchanged; no installed binary or service is modified. This is a controlled
processing-overhead candidate, not an established native loss correction.

Compiled and executed the actual collector harness at `-O0` and `-O2`: all nine
scenarios pass at each setting, and successful outputs match independently
constructed bytes/order. Strict warnings pass; shell syntax and unsafe flag
rejection checked. The portable pytest module now exercises both settings and
unsupported selections; the user reports that module passes. The optimized
native build/comparison remain pending. No observer Python rebuild, storage redesign or CPU upgrade is
needed for this candidate. Old missing events remain unrecoverable.


## Isolate delivery activity after009 — implemented, tests/native comparison pending

The pressure driver now has a fourth explicit control,
`segmented-deferred-delivery`, between ordinary segmented recording and the final
deliberately held-ledger case. Same pinned collector/BPF, load, buffers, local
writer and archive destination rules; only delivery worker startup is deferred.
All four children finish normally, then the collector is stopped and local
readers drain at EOF. The owner verifies local source reports, terminal pins and
record/byte totals before requesting delivery. It then starts the same delivery
workers and requires the existing archive/closure gate. A failed local reader
does not trigger deferred workers or a false archive-complete report.

`CaptureStorage` extracts its existing worker startup into a single-use helper;
its administrative-only `defer_delivery_until_finish` argument defaults to false.
Normal production callers and profile schemas retain immediate startup. The
diagnostic-only checkpoint binds actual reader exit results and recording report
hashes before any delivery worker spawn; its name records a startup request, not
successful delivery. The case manifest and fetched result pin that checkpoint.
Actual helper counts during load remain explicit (zero for deferred; no invented
zero CPU counters for absent processes). Failed/uncertain startup is never retried.

No workload pause, modified event rate, enlarged queue, CPU reassignment or sensor
change. The fixed100000-event control is bounded to67.2MB native bytes plus
existing framing/metadata; the private namespace retains the two-GiB free-space
preflight and reader minimum-free guard. Deferred storage is not adopted as a
production policy: long multi-node workflows still require continuous transfer
and recovery. This comparison isolates concurrent delivery cost to select a fix;
it does not prove universal capacity or recover earlier missing events.

New portable tests use real pipes/readers/delivery processes, check exact archived
byte order, pending local segments before EOF, normal default startup, rejected
early deferred startup, malformed local EOF and hash-rejected delivery startup.
The user reports all six requested portable modules pass; native execution is
pending. A fresh observer Python
archive is required; the candidate C collector and BPF need no rebuild. The
Ansible archive pin check now includes `observer_capture_storage.py` so an old
archive fails before native controls start. Procedure: doc07.


## Pressure009 repeat: remaining ordinary loss and queue saturation recur — 2026-11-18

Inspected the unchanged candidate repeat and independently checked100000 load
operations per case, submitted+lost totals, written/received counts and segmented
pipe byte/EOF accounting. Collector d2bd64f9... and BPF f9513fa6... are unchanged.
Losses are0 direct/9290 ordinary/0 held-ledger, versus008's0/26121/0. Native ABI,
write, pending and runtime errors remain zero. Ordinary queue again reaches16MiB,
with21.27ms budget wait (008:123.33ms), zero publication-slot wait and no bytes
remaining at EOF. Ordinary collector writes6763 during the measured interval;
per-poll partial batching and scheduling mean this is not a fixed64-record/write
ratio. Two trials confirm remaining incompleteness and queue pressure, not a
stable loss rate or a complete causal diagnosis.

Delivery helper CPU in the ordinary counter window totals110ms; both helpers in
the injected-lock control register zero CPU ticks (10ms tick granularity), and
that control captures all events again. The hold changes several timings and is
not proof that archive transfer alone causes loss. Do not adopt deliberate
ledger blocking as a production correction. The next discriminating diagnostic
should isolate delivery activity: same native collector/load/local recorder,
compare concurrent delivery against delivery begun only after local recording
closes. Preserve archive/closure checks afterwards, bound local disk use and
never delay measured workload actions. This is a diagnostic experiment, not an
approved production storage policy. Another identical repeat is not the next
priority; avoid buffer/thread/hardware changes until this difference is tested.
Remote archive payloads were not independently rehashed by this local report
inspection; the diagnostic driver's storage closure gate passed.


## Pressure008: native batching reduces calls; ordinary capture remains incomplete — 2026-11-18

Inspected `temp/obs-pressure-20261118-008-white-lion-login.json` and independently
checked requested100000 opens, submitted+lost accounting, complete written/
received record counts, selected collector/BPF hashes and both pipe byte totals.
Candidate collector d2bd64f9... and unchanged BPF f9513fa6... were selected in all
three cases. Native ABI/write/pending/runtime errors are zero. Direct captures
100000/100000, ordinary segmented73879/100000 (26121 losses), deliberately held
ledger100000/100000. Pressure007's corresponding losses were5023/35046/19780.
These are single trials with varying producer duration, not causal loss-rate
estimates or workflow qualification.

During the bounded ordinary CPU/I/O interval, collector writes drop63364 to1124;
recording reads drop14678 to1066. This establishes substantially reduced call
traffic, not sole-cause proof for the old missing events. The ordinary16MiB
prefetch queue now fills with123.33ms measured budget wait, while maximum
publication-slot wait is zero. The held case also fills the queue (601.36ms wait)
but records every event; its injected hold suppresses concurrent delivery work
and changes timing. Do not interpret this as a reason to delay actual storage or
workloads. No input bytes remain queued at EOF; reported received bytes equal
written native records times672. The driver's closure/archive gate passed, but
this local report check is not an independent rehash of remote archived payloads.

Native batching is a successful reduction in transfer overhead, not a complete
capacity fix. Repeat the same candidate with a fresh diagnostic ID before any
further production change. Keep buffers, BPF, Python runtime, host and load fixed.
If ordinary loss repeats, investigate the now-observed downstream queue wait and
concurrent recording/delivery cost; do not blindly add buffers or threads. No
installed collector promotion or workflow rerun is admitted from this result.


Date: 2026-11-17.

## Pressure007 and native output batching candidate — 2026-11-18

Inspected pressure007: direct/segmented/held-ledger reservation losses are
5023/35046/19780 out of100000 attempts each. All attempts are accounted for as
submitted or lost. Ordinary input high-water5524864/16777216 bytes and zero input
or publication-slot wait exclude observed saturation of that downstream queue.
Owned-child counters show63364 collector writes for42580608 bytes during the
ordinary readiness-to-load-exit window: exactly one672-byte record per write.
The host has two CPUs. Ordinary helper CPU totals480ms and load CPU516.47ms;
CPU scheduling contention is plausible, not established as the unique cause.
The held-ledger window includes its injected hold and is not an equivalent CPU
utilization interval. These single stress trials do not estimate workflow loss
rates or prove the original130-event loss cause.

The filesystem collector candidate buffers at most64 native records (43008
bytes), flushing at capacity, after each existing runtime poll, and after final
runtime detach/drain. No extra batching timer, output thread, workload pause or
kernel hook change. Each record is validated before copying. Interrupted/short
writes preserve bytes/order; a transport failure counts only complete records
in the written prefix, reports failure and prevents retries that could duplicate
that prefix. A partial raw final record remains incomplete evidence. The memory
batch and pipe acceptance are not durable storage acknowledgements; abrupt death
can lose unflushed bytes and cannot qualify clean closure.

Compiled the actual collector with controlled runtime callbacks and exercised
nine local C scenarios, including a real pipe, final drain, short/interrupted/
zero/broken writes, partial disk-full failure and malformed/undersized records.
The clean104-record case used three data writes with independent exact-byte and
order agreement. These are userspace transport checks, not native loss qualification.
Pytest execution remains with the user. The candidate-only pressure path verifies
the installed release first, derives a separate hash-pinned profile, and records
both collector/BPF identities in each result. It does not edit installed artifacts.
Keep the C build flags, existing4MiB ring,16MiB queue, load and Python runtime
unchanged for the first comparison; compiler optimization is a separate factor.
Build and native instructions are in doc07. Promotion and workflow reruns remain
pending evidence of native capacity; other attribution/semantic gaps remain open.

## Pressure006: downstream queue no longer saturates; diagnose the handoff — 2026-11-18

Inspected the fresh native report and independently checked load/terminal
arithmetic. Direct losses5438, ordinary segmented41372, deliberately held ledger
22512; all100000 attempts per case are submitted or explicitly lost. ABI/write/
pending errors remain zero. Ordinary queue high-water4491136 bytes is below the
16777216-byte budget, with zero input-budget wait and zero publication-slot wait.
The held-ledger queue peaks11774784 bytes, also below budget, despite412.11ms
publication-slot wait. Thus this trial no longer shows downstream memory saturation,
but it does not demonstrate reduced ordinary native loss. Single trials and
varying producer duration do not support a general regression/improvement ratio.

The remaining loss occurs at native ring reservation before those bytes enter
the observed input queue. Candidate causes are collector drain/output and CPU
scheduling/competition, not proved by these counters. Source inspection shows
one native output write per record; the current filesystem build recipe has no
explicit optimization flag. These are investigation leads, not evidence that
either explains the historical130 losses or the entire current deficit.

Before changing native collection, added administrative CPU/I/O snapshots of
the diagnostic's own collector, recording reader and delivery child handles.
The window is post-readiness to load-child exit, includes the declared ledger
hold and excludes final drain/closure. It retains PID/start-tick consistency,
raw before/after snapshots, CPU tick resolution and write-call/byte deltas;
unavailable snapshots stay unavailable, never zero. Load children separately
report their own process CPU. These are controlled diagnostic resource counters,
not a new measurement sensor or workflow attribution source.

New tests check parser boundary cases, changed lifetimes, backwards counters,
unavailability and actual load CPU reporting. They and diagnostic007 have not
run. The same91b678e8... runtime and native artifacts are reused; only the
Mac-staged diagnostic driver changes. No further production change is made until
these counters locate the remaining cost. There is no memory increase, launch
intervention or universal loss-free claim.

## Offline profile identifies repeated fixed-record processing — 2026-11-18

Inspected `obs-ingestion-profile-20261118-001.json`. Both offline modes replayed
all100000 records/67200000 native bytes; feeder and output digests independently
match `9cbc8a84c9c414dbe33079448eb576d6565ab9513a6d9bc424646de5d18721e4`.
Unprofiled recording took804.90ms including startup/EOF closure and668.13ms
owner-process CPU including its threads. The host exposes two logical CPUs.
There were no archive workers; the64KiB feeder was allowed to wait, so this is
not live capture capacity or a workflow loss rate.

The profiled main thread spent0.920s cumulatively in `_consume`, including0.726s
in `append_many`; these nested times must not be added. It made about918000
`len` calls and100000 header packs. Profiling adds overhead; use these to locate
repeated record splitting, validation, boundary construction and count loops,
not as ordinary timing estimates. Native completeness remains unestablished.

Implemented a generic fixed-width block path for the existing declared binary
ABIs. It validates alignment/bounds once per input block, reuses the constant
record-length header and computes segment placement and completed-frame counts
arithmetically. The stored format remains exactly one8-byte length plus original
payload per record. This does not reinterpret event fields, deduplicate records,
change multiplicity or introduce a block-as-event count. JSONL keeps its general
record path; both paths share short-write/error accounting.

New regressions compare complete segment bytes, hashes, ranges, record counts
and archived occurrences with the reference variable-record writer, under both
synchronous and ordered background publication. They cover small/fixed native
widths, an oversized individual record, invalid/misaligned blocks and a real
short write followed by ENOSPC with exact unadmitted-tail preservation. These
and adjacent tests pass, as reported by the user for all eight requested modules.
No memory, thread, disk-format, sensor or workflow setting changes are made. A fresh Python
bundle and matched native pressure check must establish any actual improvement.

## Pressure005: publication wait removed from ordinary ingestion; loss remains — 2026-11-18

Inspected pressure005: direct recording submitted all100000 events; ordinary
segmented recording submitted65655/lost34345; the deliberately held ledger
submitted65656/lost34344. In both segmented cases, written/submitted counts match
and submitted plus reservation losses account for all100000 independently
declared opens; ABI, write and pending errors are zero. Both16MiB input queues
fill and then drain to EOF; publication high-water is2, within the bound.

The ordinary case reports zero wait for a publication slot and maximum ingestion
poll28.32ms, despite background seal101.67ms. The held-ledger case reports only
3.05ms publication-slot wait and ingestion poll20.55ms, despite background enqueue
675.55ms. This demonstrates correct overlap in these controls, but neither case
passes native completeness. The almost identical losses under normal/held ledger
mean the remaining loss is not explained by ledger wait alone. It would be
incorrect to promote this release or attribute all remaining loss to storage
durability. These are single stress trials, not a workflow loss rate or proof of
the historical130 missing events' cause.

Before another production change, prepared a fresh **offline** timing diagnostic
using the complete100000-record direct-file control from pressure005. It verifies
the original case manifest, source digest and full replay output digest, then
runs the same recording worker without and with a Python function profiler. The
feeder supplies saved bytes in64KiB blocks and may wait for its consumer; there
is no live kernel ring, native collector, cgroup mutation, new workload or archive
delivery in this check. Source/native identity stays historical with fresh derived
storage generations. Profiler timings include overhead and cover the main thread;
process CPU additionally includes the reader/publication threads. This separates
recording costs from live per-record delivery and does not establish native
capture capacity. The private implementation/play are
`temp/obs-ingestion-profile-20261118-001.{py,yml}`; neither has run.

Use the existing verified465ed2ac... runtime; no rebuild or further buffer/thread
change is required. Inspect the function/CPU timings before choosing the next
correction. All original and diagnostic evidence remains unchanged.

## Pressure004: full batches, synchronous commit remains; candidate correction — 2026-11-18

Inspected pressure004 and checked all100000 declared opens per case against
native submitted/lost/written counters. Losses were3627 direct,41855 ordinary
segmented and44003 ledger-contended. Ordinary storage now used599 writes for
58145 records (about97 records/write), so queued chunk coalescing took effect.
Both segmented16MiB memory queues still filled. Ordinary maximum poll105.02ms
and seal104.22ms show that durable segment publication remains on the consumer
task; forced enqueue waited646.10ms. This does not pass a clean-source gate or
prove the earlier130 losses' cause. A single burst trial is not a general
throughput benchmark or a workflow loss rate.

Implemented a new Python-only candidate separating local publication from
ingestion. Each production recording writer has one ordered local publication
worker and at most two frozen segments pending; it can append to the next local
segment while the worker synchronizes, publishes metadata and enqueues delivery.
The handoff carries only a frozen file descriptor and immutable descriptor facts,
not another raw-data memory queue. The16MiB pipe budget remains unchanged.

When two publications remain unfinished, the observer writer waits for its
oldest publication, reports the wait, and continues when space is available.
This bounds uncommitted disk work and open descriptors, not the cumulative
observation count. A physical disk stall or sustained overload can still cause
native loss; no measured process is signalled or paused to prevent that loss.

All existing raw-file fsync, directory synchronization, immutable metadata,
ordered segment ordinals, delivery acceptance and acknowledgement-before-removal
rules remain. The source terminal and owner-lock release wait for every frozen
segment to finish. Background failures propagate to the owner and prevent clean
closure; later queued work cannot publish past a failed predecessor. Abort joins
owned publication work before releasing the recovery lock. Recovery uses the
existing published-prefix/explicit-unfinished-tail rules and never synthesizes a
terminal from a crash-left segment. Standalone writers remain synchronous unless
their trusted owner explicitly selects the new implementation mode.

Administrative diagnostics add publication mode, a queue limit of2, observed
pending high-water and maximum queue wait. `maximum_ingest_poll_nanoseconds`
excludes final EOF closure, whose legitimate wait for durability still contributes
to the existing maximum poll duration. With background publication, seal/sync/
enqueue durations describe that worker's work, not automatically ingestion stalls.

New regressions use real SQLite write-lock contention to verify continued writes
and the two-publication bound, then exact archive replay. They also force a real
metadata collision, refuse clean closure and preserve the conflicting bytes;
another test kills an actual writer process while its frozen segment awaits
enqueue, then recovers only its published prefix and retains the unfinished tail.
The user reports all eight requested publication and adjacent lifecycle modules
pass. A fresh Python build and same-recipe native comparison are required; no production
activation, C/BPF change or workflow rerun is justified yet.

## Pressure003: partial improvement, queue batching correction pending — 2026-11-18

Inspected `obs-pressure-20261118-003-white-lion-login.json` and checked all
native submitted/lost/written counts against the independent100000-open loads.
Direct output reports zero losses in this trial; ordinary segmented output
reports45761 (previous64807), and deliberate ledger contention47188
(previous68968). Both segmented queues reached the unchanged16MiB budget and
recorded waiting. Ordinary maximum poll101.51ms/seal92.08ms and forced
enqueue346.40ms remain explicit. This is a partial improvement, not a passed
clean-source gate. Different load durations and a single trial prohibit treating
the counts as a general performance ratio or the earlier workflows' loss rate.

The ordinary case wrote54239 records using10755 storage write batches (about5
records per write). Inspection found that the pipe buffer returned one original
small read chunk at a time even when it had a large backlog, undermining the
batched writer. Corrected it to combine up to64KiB of **already queued** bytes
per consumer read. This introduces no fill timer, waiting for events, larger
memory budget or changed record/segment format. A split chunk retains its suffix
at the head of the queue, preserving byte order and exact counts.

New real-pipe tests force64 separate1024-byte reads into the queue, require their
single available64KiB delivery, and check an80000-byte queue across the batch
boundary. The user reports all five requested pipe-buffer/pressure/transport/
reader/continuous-capture test modules pass. Next is a fresh Python bundle and
same-recipe native comparison; native sensor
code remains unchanged. Do not promote pressure003 or rerun workflows as clean.

## Native pressure002 result and bounded ingestion correction — 2026-11-18

Inspected the completed, source-bound native diagnostic on login. Each private
case performed100000 declared fixture opens; observed operations equalled
submitted events plus failed reservations in all three cases. Native ABI/write
failures and pending failures were zero. Direct-file output submitted97502
events and lost2498; ordinary segmented output submitted35193 and lost64807;
the deliberately ledger-contended case submitted31032 and lost68968. Ordinary
segmented recording reported maximum poll87.20ms, seal86.34ms, file sync61.60ms
and enqueue16.80ms; forced contention raised enqueue to748.17ms and seal805.32ms.
This is one high-burst diagnostic, not the loss rate of the earlier workflows,
a statistical benchmark or proof of the earlier130 losses' particular cause.
It demonstrates a drain bottleneck that must be corrected before another pair.

The correction is implemented; the user reports all seven requested portable
test modules pass. Native verification remains pending:

- Each production recording worker has one independent, observer-owned pipe
  reader with a16MiB memory budget. It can drain native output while local
  commits wait. One read adds at most64KiB and queue bytes never exceed the
  budget. The six-worker default therefore budgets at most96MiB of queued raw
  bytes per host, in addition to framing/poll buffers and native kernel rings.
  This is temporary burst buffering, never a cumulative observation cutoff.
- At capacity, only the observer reader waits. No measured process is paused,
  gated, retried or signalled. A sustained overload can still lose native events;
  buffer occupancy, reader waits and all native loss counters remain explicit.
- The segment writer batches existing length-prefixed records into fewer writes,
  preserving original native bytes, order, multiplicity and segment ranges.
  Short writes account only fully written frames and preserve the remaining
  source tail, including a partial active segment, without claiming clean closure.
- Segment fsync, immutable publication, archive acceptance and acknowledgement
  before reclamation are unchanged. Memory-buffer acceptance is not a durability
  acknowledgement. A killed reader/process or host failure can lose uncommitted
  memory; failed/incomplete capture remains explicit.
- Normal EOF drains the complete queue before source closure. On handled storage
  failure/abort, already read but unadmitted queue bytes are retained separately
  in `transport-prefetch-tail.bin`, followed by the existing framing tail in
  `transport-tail.bin` where applicable. Do not concatenate either with an
  interrupted active segment: their prefixes can overlap that segment.

Portable tests use actual pipes, a real held SQLite transaction, bounded buffer
saturation, exact archive replay and an injected real short-write/ENOSPC sequence.
They compare unbuffered and buffered behavior under the same ledger hold. The
user reports these checks pass. Build a fresh Python observer archive and
repeat the same native diagnostic under a new ID. Existing sensor/BPF artifacts
are unchanged; do not activate a production release or rerun workflows first.

## Reader pressure diagnosis — 2026-11-18

The first native pressure attempt did not reach recording or load: its driver
called the cgroup helper without `--cgroup` and received exit2. Corrected the
administrative driver to reuse the existing system interface and added executable
argument/response regressions. These new checks and fresh diagnostic002 are
pending; runtime `d00cfa1e...` remains reusable because no archive module changes.

Native diagnostic wiring is now implemented in
`deploy/ansible/observer_ingestion_pressure_v01.yml` and its pinned driver.
It compares direct-file, ordinary segmented and deliberately ledger-contended
recording using identical private-scope open loads and the existing collector.
See doc07 for the exact build/invocation and diagnostic-only limits. The source
checks and sealed outputs are implemented; the user reports the new probe tests
pass. The native run has not executed. No bypass, buffer enlargement or change to the
production commit path has been promoted as a loss fix.

The paired run's original login filesystem terminal reports130 failed kernel
ring reservations. The archive contains all successfully submitted bytes; that
does not recover the130 unsubmitted operations. The terminal provides no loss
timestamps, so attributing those failures to startup, disk, producer bursts or a
particular workflow is not currently justified.

Source inspection identifies a synchronous pressure path: a native collector
writes its pipe from the ring-drain callback; `CollectorStream.poll` appends and
seals segments on its input-reading thread; sealing synchronizes local data and
metadata and enqueues into the shared SQLite ledger. A contended ledger can
wait up to10 seconds. The archival copy is already independent, but local
durability/indexing still delays this particular input reader. A filled pipe
then delays the native ring consumer. This is a candidate mechanism, not a
retrospective diagnosis of the130 reservations.

New administrative `storage_pressure` metadata records maximum poll, segment
seal, local file-sync and enqueue durations, plus completed seal count. Durations
use local monotonic time; they are not cross-host event timestamps or workflow
attribution evidence. No per-record logging or additional synchronization is
introduced. Raw native bytes, descriptors, retention/acknowledgement rules and
physical reserves are unchanged. Reports explicitly retain
`native_loss_cause_established=false`. Historical reports lack this optional
metadata and must not acquire fabricated zero timings during replay.

The new pressure regression holds a real SQLite write transaction, waits for the
reader's actual enqueue statement, fills a real nonblocking producer pipe, then
releases the transaction and verifies exact byte/order replay from the archive.
It characterizes synchronous backpressure and checks the diagnostic timings;
it does not claim to fix native loss or qualify Linux throughput. The user
reports the requested pressure/collector/storage/reader tests ran. Use a short
native pressure calibration to compare source loss with these stage timings
before changing the reader/commit architecture or selecting another buffer size.

## Stream bootstrap and worker readiness correction — 2026-11-18

The retained node13 session001 helper stderr proves recovery encountered a
new stream directory before its `writer.lock` existed. That worker exited65;
the survivor drained all segments. The readiness gate correctly withheld hook
activation, and every host reported rollback. The capture terminal nevertheless
reported lifecycle completion despite the failed worker; its archived records
are not thereby erased or invalidated, but helper health was understated.

Writers and recovery now share a protected local `stream-bootstrap.lock` only
while publishing or inspecting directory/owner-lock state. The guard is released
before context/SQLite setup, payload recovery, recording, or archive work; live
writers retain their own existing locks. A missing owner lock outside a live
bootstrap still fails closed. The stable guard is private single-link metadata,
not raw evidence, and is never deleted or replaced. No SQLite or native record
schema changes are required.

Capture startup now uses the delivery worker's existing optional readiness pipe
and waits for initialization/recovery before starting sensors. The administrative
identity check accepts this pinned argument while preserving older commands.
Nonzero/forced delivery exits become explicit storage errors and prevent a
complete capture claim, even if a survivor drained every segment. This controls
only observer helpers and introduces no workload dependency or launch gate.

New regressions force creation/recovery overlap using two real processes and an
explicit synchronization checkpoint, then replay the single retained record.
They also reject abandoned/unsafe initialization state, exercise real helper
initialization readiness, and kill a helper after capture readiness. The user
reports all five requested test modules pass. Native activation under a fresh session remains pending after
source transfer, a new Python bundle and staging; native C/BPF builds are unchanged.

All four retained4MiB control replays now pass: four native process executions
and four each of successful/denied/missing-file actions per host were verified
against clean reconstructed sources. No evidence was rewritten and no new work
submitted. This closes only the scoped clean control gate. Release staging now
has an explicit optional buffer selection bound into the immutable recipe and
profile; historical recipes remain unchanged. The user reports all three
release-wiring test modules pass. Native candidate staging remains pending,
followed by the paired workflow diagnostics.

The4MiB native trial `obsh-20261118-fs4m-001` produced zero filesystem
reservation losses on nodes4–7; all24 streams passed transport and native health
replay. This is one scoped calibration, not a guarantee for arbitrary workloads.
The final independent known-file control verifier still used the old256KiB
constant; it now checks the declared capacity without weakening identity,
outcome or loss checks. Both direct and full archived-control regressions now
cover4MiB; the user reports both requested test modules pass. Corrected
independent native replay remains pending, under a new derived-output directory.
Original failed qualification and raw/derived evidence remain immutable.

The retained-event diagnostic completed on nodes4–7. Each used a256KiB
filesystem ring; the busiest observed one-second buckets contained2767–2952
events, and10280–13722 retained events preceded whole-capture readiness.
The final loss counters cannot timestamp missing events, and process comm names
do not establish actor identity or observer self-load. The evidence supports a
bounded capacity trial, not a proven drain-rate diagnosis. New continuous
profiles can explicitly select4MiB through `filesystem_ring_capacity_bytes`;
absent-field profiles retain256KiB. Command/context/provenance use the selected
size and replay rejects disagreement. File/pipe durability, all loss counters
and workload behavior are unchanged. The user reports all six requested local
test modules pass; the native capacity trial remains pending. No production
operating point is promoted by this code.

Attempt `obsh-20261117-cont-002` accepted the profile but stopped during
successful-exec startup on all four hosts, before test allocation. Process
records were archived and reclaimed; that partial result does not qualify the
six-source capture. A remaining direct context-writer `fsync` on the record
pipe is corrected to the existing transport-aware helper. Files retain sync
requirements; pipe acceptance is still not a storage acknowledgement. New
production-function C regressions have passed in the user-reported local run;
fresh native verification remains pending.

The first continuous native calibration (`obsh-20261117-cont-001`) stopped
before collectors or allocation because Ansible retained a literal backslash-n
profile suffix. Its reported profile hash reproduces that invalid encoding.
Nodes4–7 confirmed the original plugstack checksums. The writer now supplies a
physical YAML newline; the user reports the affected archived-native calibration
and native qualification test modules pass. Storage semantics, collector bytes
and production selection are unchanged. Fresh native attempt
`obsh-20261117-cont-002` is prepared but has not run.

Status: shared storage, isolated readers, transfer workers and the v0.4 capture
owner are implemented locally. New integration tests, versioned deployment/replay
and native admission remain pending; the installed path is unchanged.
Follow this document when implementing storage.
The governing research plan remains `../../agentic_hpc_security_plan.md`.
This work belongs to P3/C5 and supports P0-A/P1 in
`41_instrument_correction_plan_20261113.md`; it adds no sensor family.

## 1. Problem and scope

AMBIT observes ordinary workflows, including MPI jobs with multiple ranks,
steps and nodes. Different sensors and hosts produce independent streams.
Several streams can close files and request transfer simultaneously. Multiple
workflows may share a host and the same trusted recording session.

The current fixed 256 MiB session cap stopped recording on nodes4–7 during the
first passive workflow pair. Reaching that cap did not stop the jobs. Audit005
also retained command-argument truncation, unsupported socket observations and
a filesystem ring-buffer loss. These are separate limitations: storage changes
must not erase them or claim to resolve all of them.

The goal is continuous recording with recoverable, concurrent delivery to larger
storage. File rollover must not terminate observation. Neither workflow lifetime
nor a fixed cumulative byte count is the normal recording-file boundary.

This is storage engineering, not a database project, a scheduler gateway, cluster
protection, workflow orchestration, classification or G implementation.

### White Lion capacity inspection — 2026-11-17

Read-only preflight `obs-storage-20261117-001` returned reports for login and
nodes4–16, with no reported inspection errors. Local root free space ranges
from 3.68 to 10.57 GiB (login 4.65 GiB). `/data`, `/nfshome` and `/scratch`
resolve to NFS4 storage, with the same reported device and 42.72 GiB available;
these are not three independent capacity pools. `/mnt` is on the root disk.
SQLite 3.37.2 is available on the inspected hosts; import success does not
qualify database durability or a destination filesystem.

Retained session averages were approximately 1.61–1.62 MiB/s on nodes4–7,
0.79 MiB/s on login and 0.44 MiB/s on the other hosts. These sessions had
different recording durations and these are not simultaneous or peak-rate
measurements. At those approximate rates across the selected pool, storage
would grow by roughly 40 GiB/hour before compression or retention. The shared
free capacity therefore cannot support indefinite recording. Rotation fixes
the per-file/session cutoff, not physical capacity exhaustion.

Use local storage for each node's transactional delivery ledger and temporary
segments. A shared archive requires an explicitly provisioned private directory
and native write/fsync/locking/retry qualification before admission. The preflight
performed no write probe; `os.access` results do not establish NFS write access,
trusted ownership, durability or root-squash behavior. No installed recording
policy changed as a result of this inspection.

## 2. Responsibilities

```text
ordinary workflow execution
          |
trusted sensors → collector → append-only local recording segments
                                           |
                                  segment-closed event
                                           |
                                durable delivery queue
                                           |
                            concurrent background transfer
                                           |
                            verified durable archive receipt
                                           |
                          local segment eligible for removal

archive + source metadata → independent replay → attribution → measurement
```

| Component | Responsibility |
|---|---|
| Sensor and collector | Observe supported events, drain kernel buffers promptly, preserve native records and report loss. |
| Recording writer | Append complete records, perform safe file rollover and publish immutable closed segments. |
| Delivery queue and transfer workers | Persist pending work, retry transfers, verify archive acceptance and recover after restart. |
| Archive | Retain exact evidence bytes, metadata and durable acceptance information under trusted custody. |
| Replay and attribution | Reconstruct logical streams and establish workflow membership from native evidence. |
| Experiment runner | Select the declared experiment and observe storage readiness before release; never make released work depend on recorder health. |

Use a common storage contract across recorders. This does not require one global
writer process or a central service through which every event must pass. A slow
sensor or failed destination must not unnecessarily stall independent streams.
Measured controllers do not configure storage, transfer workers or collectors.

## 3. Source identity is not workflow identity

A recording stream is bound to its authenticated source context:

- Native host identity and boot identity.
- Collector/producer instance identity and sensor channel.
- Capture-session identity, source schema and implementation/configuration pins.
- A new stream generation after a restart that cannot resume the original stream
  under a proven recovery protocol.

Preserve native evidence needed to validate this binding. Directory names,
hostnames, UIDs, PIDs or timestamps alone are not sufficient proof.

A sensor can observe several ranks or jobs. Do not require one file per rank or
workflow, and do not invent a job membership label merely to choose a storage
directory. Preserve each source stream; derive controller/job/step/rank/process
relationships separately from scheduler and process evidence. Unknown membership
remains unknown. Transfers and storage ownership are administrator-controlled,
not workflow-controlled.

## 4. Segment identity and ordering

Each segment has a stable logical identity comprising the source stream identity,
stream generation and monotonically increasing segment ordinal. Its sealed
descriptor binds:

- Exact payload length and cryptographic checksum.
- Source metadata/schema references needed to decode the payload.
- The declared logical record or byte range and its ordering convention.
- Segment format version and closure state.
- Recording-clock context and loss/health references where available.

The same segment identity must never admit different content. A checksum is an
integrity check; it does not independently authenticate a producer.

Preserve order within each source stream. Physical file boundaries have no task
meaning. An operation may start in one segment and finish in another. Replay must
carry the required state across that boundary. Stream gaps, overlaps and partial
tails must be reported, not silently joined away.

Do not invent a global event order across nodes or sensors from upload order,
wall-clock timestamps or filename sorting. File descriptors must not be confused
with native process, socket or resource identities.

## 5. Writer-controlled rollover

The writer closes a segment on a configured time trigger, an optional per-segment
size trigger, or explicit observer shutdown. Both time and size are ordinary
rollover conditions: they mean “open the next file,” not “stop collection.”
The initial interval is a measured configuration choice, not a frozen 30-second
requirement.

Rollover must happen at a supported complete record/frame boundary. Preserve
native event bytes and metadata; introduce a versioned storage container if
necessary. Define bounded handling for an individual oversized record. Do not
silently split a record into undecodable fragments or silently discard it.

The writer durably publishes the closed segment and its descriptor before a
segment-closed event makes it transferable. New records continue in the next
segment. Compression, remote transfer and scientific analysis are not part of
the collector's per-event critical path.

Do not implement rollover by copying and truncating a file that a collector is
still writing. Do not delete an open file and assume its disk space is free.
Do not restart sensors, detach hooks or pause workflow processes to rotate files.

## 6. Concurrent delivery and acknowledgement

Multiple nodes, channels and recording sessions may enqueue segments concurrently.
Use a bounded pool of transfer workers with independently owned transfer attempts.
There must be no shared mutable filename such as `current-upload` or a single
last-completed counter that permits one stream to overwrite another's progress.

Conceptual lifecycle:

```text
OPEN → SEALED → QUEUED → TRANSFERRING → ARCHIVE-CONFIRMED → LOCAL-RECLAIMABLE
                               |
                          retry / recovery
```

Queue progress and acknowledgements must survive process restart. Upload a closed
segment to an uncommitted destination, check its length/checksum, then commit it
using a backend-specific atomic/no-overwrite protocol. Acceptance must include
the archive's declared durability semantics; successful write return, network
send or checksum calculation alone is not durable archive acknowledgement.

Persist an acknowledgement bound to the exact segment identity and checksum.
If acknowledgement is lost, retry the same identity. If it already exists with
the same verified content, return the existing committed result. Conflicting
content is an error and must never overwrite the earlier object.

Delivery may repeat. Replay must process a logical segment once despite repeated
delivery, without collapsing distinct genuine events. Two separate actions with
identical payload bytes remain two occurrences. Physical content deduplication,
if used, must preserve all logical segment and occurrence references.

No end-to-end “exactly once” claim follows merely from this design.

## 7. Capacity and failure policy

Local recording storage is a durable temporary queue, not the permanent archive.
Provision appropriate storage independently of the small shared root filesystem.
Establish actual mount, ownership, access and available capacity on every host;
do not assume `/data` exists or that root can safely write to an NFS export.

Capacity planning must account for measured rates, bursts, active segments,
in-flight transfers, simultaneous streams and the intended archive outage period.
An initial estimate is:

```text
required temporary space ≈ peak admitted byte rate × tolerated outage duration
                           + active/in-flight data + safety headroom
```

This is a planning assumption, not a guarantee about future workloads. Monitor
per-host and aggregate input/transfer rates, pending bytes, oldest unacknowledged
segment age, free space/inodes, retries and storage failures. In steady state,
archive delivery must keep up with the incoming data rate. Rotation cannot fix
a sustained throughput deficit or provide infinite outage tolerance.

Physical storage limits remain emergency conditions, separate from normal
rollover. Never delete unacknowledged evidence silently to admit new data. If
recording cannot continue safely, retain the recoverable prefix and report the
source/interval as incomplete. Where exact lost counts are unavailable, report
unknown loss rather than inventing a number. Reserve capacity for control/health
records where feasible, without promising that a final marker survives every
disk or host failure.

Archive failure must not make Slurm jobs, ranks or workflow actions wait, fail or
get cancelled by AMBIT. Slower kernel-buffer draining can still lose observations;
this must be measured and reported. Storage does not repair prior kernel loss,
unsupported events, incomplete arguments or credential snapshots missed after
process exit. Observation CPU/I/O overhead also requires measurement; background
operation is not proof of zero perturbation.

## 8. Retention, custody and reader compatibility

Remove a local closed segment only after its exact archived content and durable
receipt have been verified and recorded. Retention must recover correctly if a
crash occurs before or after any acknowledgement or deletion step. Keep enough
trusted metadata to locate archived segments and detect gaps after local removal.
Archive expiry is a separate explicit retention policy.

Evidence and delivery credentials must remain unavailable to measured policies
and other trials. A shared archive must not reintroduce cross-run contamination.
Reuse of a workflow's UID for archive access is not an acceptable substitute for
reviewed custody and access boundaries.

Readers must replay the archived logical stream without requiring the deleted
local copy or loading the entire recording into memory. Carry native contexts,
schema versions, producer identities and health records with the stream. Keep
storage integrity separate from semantic source validity, attribution, task
utility and R/G/A/E/U measurement.

Existing raw evidence and historical schemas remain unchanged. New manifests,
storage containers and replay routes require explicit versioned compatibility.
The existing v0.3 session cap must not be silently reinterpreted on old captures.

## 9. Implementation sequence and scope controls

1. Measure actual file sizes, byte rates, mounts and capacity. Review archive
   ownership/access and durability semantics before selecting locations.
2. Evaluate established queue/transfer components against exact-byte preservation,
   native formats, custody, crash recovery, concurrency and operational cost.
   Do not assume a database or a Kafka deployment is necessary.
3. Specify the writer, segment, acknowledgement and replay contracts. Choose one
   owner of each stream's append position and make transfer requests idempotent.
4. Add meaningful regression/process tests before changing writer behavior.
5. Integrate writer-controlled rollover with the existing collectors. Preserve
   observation semantics and keep transfer work outside collection's critical path.
6. Integrate concurrent delivery, verified retention and bounded archived replay.
7. Qualify on White Lion, including multi-node/rank work and storage failures.
8. Repeat the same deterministic and genuine agentic diagnostic conditions and
   inspect coverage/attribution before scientific collection.

Do not expand scheduler semantics, socket families, task prompts, workflow
permissions, scientific oracles or contracts as part of storage implementation.
Do not build a general distributed database or migrate all sensors to another
tracing stack merely to reuse its storage design.

## 10. Required acceptance tests

| Case | Evidence required |
|---|---|
| Rollover under continuous writes | Actual numbered records cross time/size boundaries; replay matches admitted input with no unexplained gap/duplication. |
| Cross-segment operation | Entry and return in different segments remain one correctly reconstructed operation. |
| Multiple ranks/nodes/channels | Concurrent writers/transfers preserve independent stream identities and record sets. Include overlapping jobs on a host in the later shared-node gate. |
| Equal names/timestamps/payloads | Different streams and genuine occurrences remain distinct. |
| Duplicate transfer attempts | Repeated/concurrent delivery of one segment admits one logical segment; conflicts cannot overwrite it. |
| Slow/unavailable archive | Recording continues within provisioned buffering; backlog is observable and recovers after service restoration. |
| Crash during writer/transfer/acknowledgement/cleanup | Real child-process interruption at each boundary leaves replayable completed segments, explicit partial tails and safe restart progress. |
| Disk full, short write, corrupt chunk, missing receipt | No false complete publication or premature local deletion; recoverable evidence survives. |
| Archive-only replay | After verified local removal, independent replay preserves exact bytes, ordering and native metadata. |
| Workload independence | Ordinary Slurm/MPI/Apptainer work continues through observer storage faults; task outcome remains separate from evidence quality. |
| Capacity and overhead | Measure peak input, sustained delivery, backlog, temporary usage and observation overhead under representative concurrent load. |
| Trial separation | Measured policies cannot read/write observer queues, archived foreign trials or delivery credentials. |
| Serial/concurrent equivalence | Serial and concurrent replay produce identical logical evidence and occurrence counts. |

Portable tests do not qualify native throughput, durability of a mounted backend,
Slurm/MPI independence or cluster access controls. Those need the documented
White Lion procedure and retained receipts. Source/configuration assertions alone
do not satisfy the behavioral cases above.

## 11. Current code status

Native calibration connection — 2026-11-17: the existing driver/play now accepts
a complete pinned v0.4 qualification candidate without changing installed sensor
selection. It verifies immutable native artifacts, fresh explicit storage paths
and owned-observer lifecycle budgets. On shutdown it reconstructs all archived
bytes, replays source health, then uses the same independent process/file/network
control audits. New tests include clean valid native schemas with missing actor
or wrong file witnesses, which must still fail control qualification. Ordinary
metadata paths or shared run labels never supply actor authority.

New clean-mode input is separate from legacy producer overrides and fault modes;
unsupported mixtures fail before native execution. Exact pinned notice-only
rollback baselines are now recognized without allowing unrelated site plugins.
Local tests, native collector builds and clean-cell qualification are pending;
archive fault/survivor calibration and representative capacity/overhead remain open.

Cross-client checkpoint001 — 2026-11-17: the actual login/node4 same-object
receipt is inspected and passes. Node4 observes login's held publication lock,
identical publication later succeeds, conflicting bytes are refused, and login
verifies unchanged original hashes and single-link/read-only ownership. All four
phase commands return0 and runtime pins agree. This establishes the exercised
two-client lock/visibility/idempotence/conflict case, not every host pair or
power-loss/sustained-rate behavior. Native calibration through reconstructed
v0.4 records remains the next integration gap; source-health-only checks do not
replace independent observed-control comparisons.

Next scoped native gate — 2026-11-17: the new login/node4 same-object procedure
reuses the pinned runtime002 and a fresh NFS test namespace. Login's actual
publication lock must cause node4's real publisher to defer. Release is explicit
and the owned holder is collected before node4 repeats identical publication and
attempts conflicting bytes; login independently checks final originals and
owner/mode/single-link custody. Per-phase results and program/runtime hashes are
retained. Portable tests execute the actual program in real processes and reject
a disabled-lock false pass. Both portable and native execution remain pending.
This is the exercised two-client case, not proof for all client pairs, power loss,
native event coverage or indefinite sustained recording.

Native checkpoint002 — 2026-11-17: all14 saved host receipts have been inspected
and pass the finite synthetic storage/restart/replay probe. All84 source stream
IDs are distinct; each yields64 exact expected records with zero pending bytes
and no remaining acknowledged local raw files. Each host observes its intentional
worker kill, replacement and unforced clean surviving-worker shutdown. Times
range17.99–22.16 seconds; retained last errors are ordinary busy-lock retries and
all streams eventually complete. This is actual NFS exercise evidence for the
scoped protocol, not a native sensor event test, sustained benchmark, power-loss
test or cross-client contention test on the same object. Those obligations and
native capture calibration remain open. Workflow jobs and selected services are
unchanged.

Delivery-helper lifecycle follow-up — 2026-11-17: retained pytest989 reports all
segments reclaimed with zero pending bytes/errors before an unclean probe helper
stop. The replacement had no report and could still be in bootstrap. An optional
owned readiness pipe now confirms initialized delivery CLI state; the synthetic
probe waits for it before proceeding. A real initialization barrier regression
checks token ordering and immediate graceful stop. This waits only for synthetic
test helpers, never for a measured job or collector. Normal delivery callers
without the option retain their existing interface. Future failure records include
stop results; the prior exact signal was unrecorded. New verification is pending.

### Archive protocol after actual NFS diagnostic001 — 2026-11-17

The diagnostic proves local exclusive metadata rename succeeds but the same
operation on `/nfshome` returns errno22. All login segments remain pending; no
acknowledgement or local raw removal occurred. This admission failure supersedes
the assumption that the local control primitive also fits the archive backend.

The two explicit protocols are now separate:

- Local controls use `observer_storage_io.write_new`: complete and fsynced bytes
  become visible through exclusive atomic rename, without a second final link.
- Archive metadata uses `observer_archive_publication.publish_archive_metadata`:
  a stable per-object lock opened read/write coordinates publishers. A completed,
  fsynced private staging file is linked to its final name with server-side refusal
  to overwrite. Successful publication removes the staging name and fsyncs the
  directory. If publication dies in between, retry under the same lock accepts
  only one recognized staging name with the exact final inode, expected bytes,
  owner and mode and total link count2. It removes that alias, keeps the final
  bytes unchanged and revalidates normal single-link custody. Wrong bytes or an
  unexplained alias fail closed. Ordinary readers never relax single-link checks.

Competing-publisher follow-up: retained pytest988 stderr identifies ENOENT at the
former combined create-or-open lock call on the Mac. Coordination files are now
created exclusively; an existing name is opened without O_CREAT and still must
pass all no-follow/owner/mode/link checks before flock. Lock files remain stable
and are never removed by normal publication. Missing existing locks are errors,
not silently accepted or broadly retried inside the publisher. The observed-call
regression and actual competing processes must pass before native requalification.

Conditional link avoids a check-then-replacing-rename race, including a stale
directory lookup on a network client. Advisory locking/recovery is an explicit
archive protocol, not an automatic fallback when local rename fails. Unpublished
staging artifacts remain diagnostic files. This code does not adopt or repair
older unknown `.partial-index` aliases. Existing wire files/schemas are unchanged;
the archive's mutable lock files are coordination metadata, not event records.

Backend admission must exercise conditional link, recovery, cross-client locking,
cache visibility, readback and file/directory fsync on the actual mount. The
implementation alone does not prove those properties. New regressions use actual
subprocess death and competing equal/conflicting publishers, plus delivery with
exclusive rename made unavailable. Their execution and a fresh native probe are
pending. The failed probe001 and diagnostic001 are retained unchanged.

The relevant operating-system contracts are documented by the Linux man-pages:
[link](https://man7.org/linux/man-pages/man2/link.2.html) refuses an existing new
name, and [flock](https://man7.org/linux/man-pages/man2/flock.2.html) explains
nonblocking advisory locks and NFS's need for a writable exclusive-lock descriptor.
These references explain the chosen primitives; only the native gates can qualify
their behavior on White Lion.

Crash-test correction — 2026-11-17: the first worker-interruption probe exposed a
real metadata publication bug. A killed publisher left a final file and temporary
alias hard-linked to the same inode; strict single-link custody then correctly
blocked retry for that whole source. Retained pytest985 files prove this state.
Shared write_new now uses the existing exclusive atomic rename primitive, exposing
only absent or complete single-link final metadata. Crash-left unpublished temps
are retained, never mistaken for final evidence. Existing unexplained hard links
remain refused. New subprocess regressions interrupt immediately before/after
publication; their execution and the corrected probe rerun remain pending. Native
local-control admission must verify exclusive rename support. This historical
correction preceded the separate archive protocol described above; no silent
error-triggered fallback is used. Raw framing and native schemas are unchanged.

The shared foundation is now in `src/ambit/observer_segment_storage.py`, with
protected publication/read helpers in `observer_storage_io.py`. The earlier
standalone sealed-tree archive draft was removed; it was not a continuous writer.

Implemented library responsibilities:

- `SegmentWriter`: one append owner, complete-record framing, time/size rollover,
  fsynced immutable segment publication and an explicitly pinned stream terminal.
  The caller must run its idle/timer tick; there is no implicit timer thread.
- `SegmentStore`: per-host SQLite delivery metadata using rollback journaling and
  synchronous EXTRA, transactional short-lived claims, restart recovery and backlog
  reporting. Raw records stay in files. The ledger is refused on known network
  filesystem types; native filesystem admission is still required. Recovery skips
  live append owners using a local writer lock. A complete, immutable payload
  closed before descriptor/queue publication can recover its descriptor and queue
  entry from verified framing. Unfinished active tails remain uncommitted; missing
  stream terminals are not fabricated.
- `FilesystemArchive`: conditional immutable publication, exact source/context
  readback and a filesystem-specific receipt. It requires qualified POSIX file,
  directory fsync and cross-client lock semantics. Checksums alone are not a
  backend durability guarantee. Abandoned uncommitted transfer files can be
  recovered only while holding their publication lock.
- Delivery functions: independent concurrent claims, bounded exponential retry,
  idempotent archive acceptance and stale-token rejection. Administrative lease
  times do not establish event order or identity.
- Retention and reader functions: reverify the exact remote receipt and payload
  before removing only an acknowledged local closed payload; reconstruct ordered
  records from the archive after local removal. Fully exhaust replay before
  admitting a result.
- `observer_collector_stream.CollectorStream`: bounded nonblocking pipe ingestion
  of JSON lines or fixed-width native records into `SegmentWriter`. It preserves
  original bytes across fragmented reads, runs idle rollover ticks and never
  accesses the archive while ingesting. Framing is selected by an authenticated
  source adapter, not guessed from bytes. It does not replace semantic native
  ABI/context validation. Partial final records and failed append tails remain
  explicit protected artifacts; they are not admitted as complete records.
  Storage and transport closure never imply a clean native channel. The caller
  must independently schedule channels to isolate local disk stalls; bounded
  nonblocking pipe reads alone do not make storage writes nonblocking.
- Native collectors now accept an optional trailing `--record-output-fd FD`.
  Legacy file output remains the default. The common C helper validates an
  inherited blocking write pipe owned by the collector user and separate from
  readiness, including FD aliases. It makes EPIPE reportable by the existing
  write-failure paths. Native record serialization and loss counters are
  unchanged; pipe writes acknowledge transport acceptance, not durability.
  Native builds and kernel behavior of this output option remain unqualified.
  All17 affected build provenances bind the common helper header.
- `observer_delivery_worker.DeliveryWorker` runs outside ingestion owners. Each
  cycle handles at most one delivery, one retention candidate and one stream
  closure. Independent rotating cursors prevent a damaged archive object from
  starving other retention/closure candidates. Workers share the local claim
  ledger; they do not share event buffers or collector/workload handles. Closed
  zero-event streams retain metadata without invented observations. Immutable
  terminal-delivery receipts record prior archive acceptance, not continuing
  archive health. The CLI binds canonical private configuration and refuses an
  existing final report. Shutdown preserves and reports backlog. Blocking
  filesystem calls still require externally bounded worker-process supervision;
  no Python thread cancellation or workload signal is part of delivery.
  Recovery payload verification and verified local removal share the same local
  retention lock, preventing a worker restarting during delivery from reading a
  file that another worker removes after custody confirmation. Segment descriptor
  and queue checks occur under that lock; native record order is unaffected.
- `observer_recording_worker` is an isolated per-channel reader. For process and
  successful-exec JSONL it reads and validates the first native context against
  the trusted owner's exact host/boot/collector/scope expectations before admitting
  the stream. Every consumed prefix byte is then passed to the writer once.
  Filesystem/network readers validate the pinned native context sidecars. The
  actual native producer identity is retained; the reader does not substitute a
  job, folder or storage UUID. Source bundles preserve context bytes, source
  configuration, collector/BPF/profile pins and applicable native metadata.
- `observer_capture_storage.CaptureStorage` connects the six existing collectors
  to separate reader subprocesses and independently scheduled transfer processes.
  Reader startup and idle ticks do not wait for archive acceptance. Requested
  capture stop closes owned collectors, drains readers to EOF, allows a bounded
  delivery grace, then stops/reaps owned transfer processes. Pending/leased
  segments remain recoverable. Unreaped children prevent immutable capture
  publication; no workload process/group/cgroup is signalled. Physical free-space
  reserve failures remain explicit incomplete recording, separate from rollover.
- Capture profile/session v0.4 selects continuous storage, and excludes the
  legacy cumulative `maximum_output_bytes` setting. Segment rollover limits file
  size/time only. The v0.3 decode/command/publication route remains available for
  retained inputs and old deployments. Its raw-file replay route explicitly
  rejects v0.4, preventing framed storage from being mistaken for native raw files.
  Capture v0.4 publishes source references/counts and archive acceptance receipts
  in metadata, with measurement_complete=false. Metadata byte size is labelled
  separately from native recording bytes. Transport/storage closure is not source
  semantic validation, graph membership or task utility.

One immutable `delivery-destination.json` binds the configured archive namespace
to the local ledger before workers start. Concurrent sessions cannot silently
split a stream across different declared roots. This binds administrative
configuration, not filesystem identity or durability; migration requires an
explicit future plan rather than replacing this binding.

Storage generation is distinct from native producer identity. Restart can create
a new storage generation without inventing another native collector instance.
Source context bytes, not merely a claimed digest, accompany archived streams.
The adapters must supply and validate the required native context bundle; the
storage library does not authenticate native actors by accepting those fields.

### Closed-source replay and deployment wiring

`observer_capture_replay.materialize_capture` verifies the sealed capture
inventory/digest, original source configuration and owned collector map. It
validates native context again and exhausts each pinned archive stream before
publishing derived files. Original JSONL/fixed ABI bytes and native terminal
sidecars are unchanged. Output uses a fresh private `.partial` tree and exclusive
directory publication; errors retain diagnostics without publishing/replacing a
result. Raw files are written/hashed in chunks rather than whole-stream buffers.
Original collector ownership and current replay-file custody are separate inputs.
A verified archive copy at another access path retains its original source and
administrative namespace, rather than acquiring identity from its new location.

Recording report v0.2 pins the immutable local storage terminal before delivery
finishes. A stopped capture can therefore replay after delayed transfer without
editing its sealed receipt snapshot. Replay fails if matching archive data are
not yet present. Prototype v0.1 reports need their recorded archive receipt.
Byte reconstruction retains native_semantics_verified=false: native loss/health,
graph membership and task success require separate audits.

`observer_source_health.audit_native_sources` now provides the separate native
health audit for already custody-verified reconstructed payloads. It reuses the
existing native validators, retains failure counters and exit codes, and separates
valid incomplete sources from invalid bytes. Legacy successful-exec schemas cannot
establish argument completeness. Intermediate health records do not count as
operations. This is currently an in-memory adapter; existing native decoders
materialize their streams. It is not an unbounded streaming analysis interface,
a custody-verifying CLI, a workflow attribution result or platform qualification.
The user reports these semantic regressions pass. File-level integration is now
implemented in `observer_reconstructed_audit`: it verifies pinned sealed inventory,
all member bytes, source paths and transport counts, then publishes a separate
source-health report. The original reconstruction report stays byte-only. Reads
are lazy by source and integrity hashes use chunks; native decoders still require
per-source memory. New file/CLI regressions await execution. The archive replay
play invokes this audit after reconstruction using the already verified runtime.
Native qualification and backend admission remain pending.

### Next White Lion qualification sequence

Run these gates in order. Preserve fresh receipts; never reuse a failed capture
or qualification ID, overwrite evidence, or infer a pass from command exit alone.

1. **Admit an actual archive location.** An administrator supplies an explicit
   protected root-writable backend and a separate private local spool on each
   participating host. The earlier capacity preflight does not prove this. Under
   fresh test namespaces, verify root creation, file/directory fsync, reread/hash,
   exclusive publication and shared locking from login and nodes4–16. Verify the
   workflow account cannot traverse either location. An NFS root-mapping/access
   failure blocks this gate; do not change exports or fall back to unsafe `/data`
   ancestry as a workaround. Backend power-loss durability needs its own documented
   storage guarantees; a successful fsync call alone does not prove it.
2. **Build and stage the candidate.** Use fresh build labels for the six
   pipe-capable collectors and complete observer runtime. Retain exact build
   provenance and file hashes. Stage v0.4 with the admitted explicit storage policy;
   staging does not select the release or start a workload.
3. **Exercise storage on that backend.** Use bounded numbered test records with
   multiple distinct host/channel/producer identities and two or more transfer
   workers. Replay after local acknowledged-segment removal and compare exact
   occurrence counts/order/bytes. Test duplicate delivery, an unavailable test
   destination, worker interruption/restart and corrupt test data in fresh isolated
   namespaces. Never alter existing archive objects to inject a fault. Retain
   source/delivery/backlog/free-space rates under concurrent hosts; the previously
   observed average rates are sizing inputs, not peak throughput qualification.
4. **Exercise native sources and ordinary work.** Run the scoped native calibration
   using independent known process/file/network controls, reconstruct its archived
   files, and run source health plus the independent control comparisons. Confirm
   ordinary Slurm/MPI/Apptainer work continues through observer-only storage failure.
   The new health adapter does not replace those comparisons or prove absence of
   missed events. Legacy calibration readers must use the reconstructed paths
   before claiming this gate passed for v0.4.
5. **Repeat the paired diagnostic.** Only after the above gates pass, use fresh
   deterministic and genuine agentic run IDs with the same reviewed conditions.
   Check recording coverage, source losses and actor attribution first. Return to
   the separate argv/credential/unassigned-loss gaps from the previous pair; do
   not report classification or excess from an incomplete trace.

`observer_storage_probe` and `slurm_observer_storage_probe_v01.yml` provide a
bounded first executable backend exercise: six synthetic streams, two real
transfer workers, an owned worker kill after an acknowledgement, continued input,
replacement and exact archive-only replay after local raw removal. Only fresh
host-scoped namespaces are created. It does not assert a mid-transfer crash or
establish steady-state capacity, every crash window, cross-client lock contention,
power-loss durability, native visibility or ordinary workload independence.
New portable probe checks and the native run remain pending. The preceding file
audit and source-health tests pass according to the user.

At this checkpoint portable implementation/tests and a read-only native capacity
preflight are established. The backend probe is prepared, not executed. Backend
admission, native capture calibration and selected-release admission remain open.
The exact next commands are in document07.

Release v0.2 includes explicit storage policy in its content-derived identity and
selects capture v0.4. Legacy release v0.1 generation is unchanged. Continuous
staging requires new process/success collectors plus filesystem/network pairs and
the complete runtime; unchanged BPFs/probe can retain exact inventoried inputs.
Policy bytes are root-owned and pinned before runtime execution. Staging does not
activate services. A v0.4 final-ready checkpoint is atomically published after
startup checks; binding.json alone is earlier and insufficient. The operator
rechecks reader/transfer process parent, executable, command and stable start
identity. Unit timing includes reader closure and bounded delivery grace, without
creating a dependency on work. The archive replay play requires an explicitly
provisioned analysis parent; it writes fresh derived outputs, never source data.

Portable regressions use actual files, concurrent transfers/reclamation, real
writer/transfer process death, injected short writes, corrupt archive data and
lost acknowledgements. The user reports the storage foundation and production
zipapp tests passed. The user subsequently reports collector-stream and C pipe
transport/process serialization/cleanup tests passed too. These cases cover:
real pipes/child output, fragmented records, idle delivery/reclamation while the
producer remains open, archive outage, partial EOF, caller abort and partial
write/disk failure. New worker tests cover two simultaneous loops, outage during
continued writing, corrupt-archive isolation, zero-event closure, actual CLI
process shutdown (one/two separate workers), changed configuration pins and a
forced recovery-verification/removal overlap. The user reports these worker,
storage and existing observer zipapp tests passed. Additional tests now cover
conflicting configured destinations, a real reader process with native context
fixtures, six simultaneous collector pipes with rotation/archive closure,
foreign-context refusal and reader failure during unrelated work. The fixture
event bodies/terminal sidecars are deliberately non-native; these exercise
process/storage lifecycle, never kernel semantics. The user reports corrected
capture integration tests passed. New archive materialization/release/staging/
session tests and updated archive-bootstrap checks are written but not run.
They cover reading without a local spool, corrupt payloads, foreign source
binding, delayed delivery after source closure, non-overwrite, policy-bound
release identities and actual staging-expression rendering.

The first reported integration run had79 passing tests and one failing healthy
capture assertion. Retained pytest979 files show six collector/readers exit0,
48 segments reclaimed after verified transfer, all source archive receipts, no
storage errors and no unacknowledged bytes. The test used binding-file existence
as its stop request, which fires before final setup checks/on_ready. The owner
correctly retained setup_ready=false and the explicit setup-stop error. The
healthy test now uses the actual ready callback, preserving every positive
storage/closure assertion; a separate pre-readiness-stop regression preserves
the negative case. Production capture behavior was not changed for this failure.
The user subsequently reports the corrected tests passed.
Shell syntax passed for all17 affected build scripts. These checks establish no
Linux collector or multi-node platform claim.

Release/staging/session supervision and archived byte materialization are now
implemented locally, with new tests pending. Still required: archived native
semantic-audit/qualification integration, explicit operator storage locations/
backend admission, and White Lion native build,
fault/throughput/custody qualification. The installed v0.3 observer and its
256 MiB cap remain unchanged. Do not rerun workflows expecting these unselected
local changes alone to fix the cutoff.

`deploy/ansible/slurm_observer_storage_preflight_v01.yml` is a read-only diagnostic
for actual storage capacity and retained source sizes; execution001 passed and
its14 reports were inspected above. It changes no mount, service or retained evidence.

After storage integration, return to the two-workflow observation audit: recording
coverage after the cap, incomplete arguments, deterministic final credential
capture, and independently reported source loss/unsupported events. These are
separate obligations; storage cannot recreate previously absent records or prove
which workflow an unassigned loss belonged to.

## 12. Engineering references and how they apply

These are primary project documents describing established implementation
patterns, not evidence that AMBIT already meets those guarantees:

- [LTTng recording/trace chunk concepts](https://github.com/lttng/lttng-tools/blob/master/doc/man/lttng-concepts.7.txt): closed chunks can form independently readable portions of a continuing recording. The [project's rotation manual](https://manpages.debian.org/unstable/lttng-tools/lttng-enable-rotation.1.en.html) documents time and size triggers.
- [OpenTelemetry Collector resiliency](https://opentelemetry.io/docs/collector/resiliency/): queues, persistent storage and retries separate receipt from remote export; storage exhaustion remains possible.
- [rsyslog queues](https://docs.rsyslog.com/doc/concepts/queues.html): separate output queues, disk chunks and explicit durability/performance tradeoffs.
- [Filebeat delivery and recovery](https://www.elastic.co/docs/reference/beats/filebeat/how-filebeat-works): recorded file/delivery positions, acknowledgement and possible redelivery after restart. Its [rotation guidance](https://www.elastic.co/docs/reference/beats/filebeat/file-log-rotation) explains copy-and-truncate losses.
- [Kafka topic configuration](https://kafka.apache.org/39/configuration/topic-level-configs/): segment rolling and retention are separate policies. This is a design reference, not a recommendation to deploy Kafka.
- [Linux BPF ring-buffer documentation](https://www.kernel.org/doc/html/latest/bpf/ringbuf.html): reservation can fail without blocking when capacity is exhausted. Later disk storage cannot recover an event never admitted to the buffer.
- [SQLite synchronization modes](https://sqlite.org/pragma.html#pragma_synchronous) and [journal modes](https://sqlite.org/pragma.html#pragma_journal_mode): reuse transactional bookkeeping for local delivery progress, not a custom database for raw records. Archive backend qualification is separate from local SQLite transactions.
## White Lion campaign replay retention — 2026-11-23

Completed reconstructed replay outputs can be relocated between campaign blocks with per-file verification and the existing capture spool left in place. The preflight measures the observer and shared filesystems separately. [Measured capacity and Ansible procedure](88_white_lion_campaign_storage.md)

## Stage P3b filesystem delivery operating points

The continuous observer admits two additional filesystem ring capacities, 64 MiB and 128 MiB. At either capacity the P3b asynchronous filesystem writer uses a 64 MiB queue. Earlier capacities retain the 16 MiB writer budget. The native writer counts refused admissions and reports its high-water mark, accepted and written bytes, write failures and shutdown timeouts. Capture and archive replay check the reported capacity against the selected operating point and require a clean writer for clean closure. Per-host qualification and the open-storm controls use the existing record format and E1 kernel objects. [P3b design](../../review/isc27_v4/stage_p/p3b/design.md)

## 2026-12-05 — Stage E filesystem writer

With the Stage E writer and 128 MiB ring, the filesystem collector waits for space in the 64 MiB output queue. The producing callback keeps its current record while the kernel ring buffers new arrivals. Write failure and shutdown expiry still propagate incomplete closure. A stderr diagnostic counts waits independently of lost records. [Writer qualification](../../review/isc27_v4/stage_e/writer/summary.md)

## Observed cgroup delivery boundary

The scoped candidate uses the exact admitted controller or Slurm job cgroup as the subtree for every enabled source. The controller root exists before the workload starts. The trusted worker admission mechanism must retain the scheduler and rank identity needed to join events and verify that the collectors are ready before the measured work begins. Each independently declared scope and host has its own delivery receipts. Check the expected terminal for every enabled stream before accepting a run. [Qualification design](../../review/isc27_v4/stage_e/scoped_release/scope_qualification.md)

## Stage F live submission admission

A worker may use a committed success-stream prefix while a submitting scope remains active. The live reader checks archive publication metadata under the publisher's lock, validates the exact native scope, and consumes complete segments in order. A uniquely recorded site sbatch job ID establishes a candidate edge to an already-admitted work scope only when the independent scheduler checks also pass. The storage and record formats are unchanged. Final archive terminals and independent replay still gate cohort acceptance. [Stage F admission design](../../review/isc27_v4/stage_f/admission_design.md)
