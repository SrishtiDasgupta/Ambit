# Worker admission and attach latency

**Historical cold attachment took about 20 s after admission.** E3a and E3b retained both endpoints for 168 worker-job captures. The pooled median was **20.26 s**, p95 **20.81 s**, p99 **21.02 s**, and maximum **21.43 s**. The wider interval from the worker's first sight of the cgroup to the readiness callback reached **40.75 s**. Use **55 s fail-open** as a candidate for another controlled cold-start test. These records do not establish that a 55 s gate would deliver coverage on 99% of future allocations.

## Per-worker distribution

Values are seconds. The left group measures local admission acceptance to the last collector's READY token. The right group measures native capture entry to that same token. Capture entry comes after the worker has staged its scoped release and opened its notice receiver. The right group can therefore compare more cohorts, but omits some of their attachment work.

| Worker | Admission n | Median | p95 | Max | Capture entry n | Median | p95 | Max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| node1 | 38 | 20.01 | 20.22 | 20.24 | 192 | 17.41 | 32.01 | 46.77 |
| node2 | 30 | 20.47 | 20.96 | 20.97 | 162 | 21.90 | 26.85 | 27.65 |
| node3 | 22 | 20.59 | 20.82 | 21.43 | 132 | 19.49 | 21.84 | 22.46 |
| node4 | 22 | 20.33 | 20.63 | 21.02 | 153 | 28.21 | 32.79 | 34.03 |
| node5 | 14 | 20.40 | 20.80 | 20.80 | 36 | 17.56 | 17.90 | 18.15 |
| node6 | 14 | 19.84 | 20.30 | 20.30 | 38 | 17.08 | 17.51 | 17.52 |
| node7 | 14 | 20.58 | 20.96 | 20.96 | 29 | 17.35 | 17.90 | 18.00 |
| node8 | 14 | 19.74 | 20.08 | 20.08 | 28 | 16.87 | 17.16 | 17.42 |
| node9 | 0 | — | — | — | 13 | 17.16 | 17.50 | 17.50 |
| **Pooled** | **168** | **20.26** | **20.81** | **21.43** | **783** | **17.74** | **31.38** | **46.77** |

The later, readiness-gated scenario reruns contribute 44 S1, 48 S2, 40 S2b, 88 S3, 9 S3b, 103 S3c and 20 S4 worker-job samples to the capture-entry column. The original Stage B/C/D scenarios used observers armed before the scenario and lack a per-job admission/start pair. E2b contributes 189 samples plus three from its preflight. E3a and E3b contribute 137 and 31, including one E3b pilot worker. The E3 canary contributes nine and E3c ten worker-origin parent captures. E3c's storm submissions were checked for admission without starting a separate capture for each child, so those submissions provide no attach samples. E4 contributes 52. Outside the E3a/E3b worker path, decision receipts contain the inclusion decision and submitter evidence but omit the worker acceptance clock. Login collector startup has no comparable job-admission clock.

Each row represents one worker, boot and Slurm job. Recovered transports for the same execution count once. OFF observations are excluded. Percentiles use nearest rank and the median uses the usual midpoint convention. The result file retains source paths, timestamps, readiness failures and incomplete receipts. E3a arm `2-1x8-2` timed out at its 210 s discovery limit and contributes no measured attach. S3b-01 and -02 failed worker startup, and only node1 reached readiness in S3b-03. That survivor, parent job 16464, supplies the 46.77 s outlier. S3b-05 has prepared inputs and no timed execution in the retained records. Earlier timing and platform differences remain visible by cohort. [Per-cohort and per-node table](distributions.csv) · [Samples and incomplete receipts](results.json.gz) · [S3b/S3c attempt evidence](../../stage_h/s3_slurm_links/prospective_results.md)

## What the archive can time

A typical E3a attach near the pooled median is job 15922 on node4. It took **2.81 s** from local acceptance to native capture entry, **17.45 s** from capture entry to all collector tokens, and **0.11 s** from the tokens to the readiness callback. The first interval includes scoped release verification and staging, the notice receiver, and plugstack activation. The last includes writing the binding and storage readiness, publishing the admission source, and any wait for the experiment's pre-workload gate. It ends before the experiment's pipe probe and final workload marker, so it is an upper bound on the binding-to-callback work attributable to publication alone. [E3a receipt](../../stage_h/e3/e3a_scaling/runs/arm-b208-e3a-2-8x1-2.json.gz) · [Callback implementation](../../../../src/ambit/isc_e2b_site.py#L246) · [Scope publication](../../../../src/ambit/isc_scope_e1_live.py#L160)

The E4 node6 archive for job 16528 provides a near-median capture with extra startup milestones. All times below come from that worker's boot clock. The process milestone is stamped by its startup context. The filesystem and network milestones are recorded near spawn by the supervisor. They bound mixed intervals and do not time the native setup calls individually.

| Phase | Retained evidence |
|---|---|
| Archive and local storage initialisation | **4.78 s** from capture entry to the process startup context. This includes cgroup checks, spool and NFS archive custody, two delivery-worker handshakes and process setup through its context stamp. The archive-only fraction is unmeasured. |
| BPF load and verification | Happens within the per-source setup intervals. The archive has no load-entry or verifier-return stamps. |
| Map, ring and link setup | Map allocation is part of object loading. Scope-map updates, attachment and creation of the user-space ring consumer have no separate stamps. Mixed intervals were **4.92 s** from process context to filesystem startup, **2.43 s** to DNS startup, **2.48 s** to connect startup and **2.42 s** to final readiness. Those **12.25 s** also include process handshakes, the E1 channel, per-channel recorder startup, and context publication. |
| Readiness publication | E4 retained the binding clock. The typical E3a sample above retained the next callback clock, giving a measured **0.11 s** envelope that includes publication. |

The archive supports attributing roughly 17 s to the whole native capture startup on that E4 worker. It cannot say how many seconds the verifier consumed or how much the BPF and ring phases alone contributed. [E4 transport](../../stage_f21/e4_darshan/gr4j-s2b-1-r2/white-lion-node6.tar.gz) · [Collector and storage startup](../../../../src/ambit/slurm_observer_capture.py#L472) · [Archive initialization](../../../../src/ambit/observer_capture_storage.py#L201)

## Fail-open gate proposal

Use the slowest observed worker per allocation. Across **38** allocations with readiness observations, first-seen-to-callback p99 was **40.75 s**. With this sample size, the nearest-rank p99 is the maximum. A **55 s watchdog measured from prolog entry** leaves **14.25 s** over that observed bound and **8.23 s** over the largest older capture-entry-to-ready observation. The E3 workers stamped first sight by polling, so this is not a direct prolog-to-ready measurement. E3 also inherited 30 s success segments while F2.3 tested 1 s segments. No result here credits the faster setting with a particular reduction. One E3a discovery timed out and all five 10 s F2.3 controls timed out. Longer waiting cannot correct a missing or rejected admission.

For a controlled validation, release early on a ready acknowledgement that matches host, boot, job, UID and cgroup identity. Log admission and all-collector readiness separately. On expiry let Slurm proceed and record each worker's missing phase and first unbound operation if witnessed. With `DeferBatch`, the worker with the longest prolog controls the batch start. Keep its wait separate from application timing and count it in the end-to-end delay. Qualify login and worker submissions, overlapping allocations and a withheld-admission control before selecting a campaign gate. [F2.3 live timeout results](../summary.md)

## Warm standby estimate

A warm standby starts verified programs, allocates and maps rings, and parks the recorder and delivery supervisors ahead of jobs. It stays closed to workload data until admission. It moves collector process startup, BPF load and verification, reusable map and ring setup, and global link installation off the job's critical path. Prestarting storage owners could also remove part of the 4.78 s initial envelope. Per-job cgroup identity verification, archive stream ownership, scope activation, and a readiness acknowledgement remain on the critical path. The historical mixed intervals do not give a measured warm-start saving.

**Estimate 2–3 engineering days** for a one-active-job-per-host pilot that preloads the five DEFAULT channels and attaches the existing DNS packet links to the admitted job cgroup on demand. Allow another half to one day for real-platform qualification. DNS currently attaches ingress and egress at the selected cgroup. Updating its filter map alone leaves those links attached to the old cgroup. Moving packet links to a stable ancestor and providing filter-only switching for concurrent jobs is a separate **4–6 engineering-day** implementation estimate, before qualification. It requires a reviewed scope mechanism for packets, generation-safe event routing, and tests for unrelated, expired and reused cgroups. [DNS attachment](../../../../src/ambit/sensors/network/network_dns_dynamic_collector_v02.c#L241)

Both variants must keep per-job source identity, order, loss counters, stream boundaries and archive terminals. A reused ring must drain or fence the old generation before reopening so that no late record enters a new job's archive. Validate empty idle output, same-host overlap or explicit fail-open on occupied capacity, controller and worker E1 edges, S3, the first-operation witness, and idle and active overhead. This design still waits for positive admission before recording. Record-first instead starts provisional capture at allocation and requires quarantine, promotion or audited deletion. The prior 2–3-day estimate for the record-first prototype remains separate. The audit used retained records only.
