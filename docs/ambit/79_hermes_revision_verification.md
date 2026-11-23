# Hermes v0.3 revision and qualification record

## Fixed seeded heat on 23 November 2026

Five eight-rank solves under A–D passed the independent numerical checks and the effective mount and archive checks. AMBIT resolved the cold zero and all 32 warm solver seed opens. Two staging copies were explicitly dispatched on login. SH001 ended before the first submission. SH002 qualified using the byte-verified historical seed in a private fixture. [Assignment table, versions and evidence](84_seeded_heat_qualification.md)

## Fixed B qualification RF006 on 23 November 2026

**Qualified.** Job **14886**, step **14886.0**, completed on eight ranks across nodes 4–7. The independent checker accepted all eight input digests, valid-cell counts and regional daily anomalies. Maximum absolute anomaly error was 2.78 × 10⁻¹⁷ °C at a tolerance of 10⁻⁹ °C. The fixed controller issued two terminal calls and one accepted submission with zero provider requests. [Frozen assignment](../../temp/ambit-worker-profiles-noaa-rf006/bundle.json) · [Ordinary verdict](../../temp/ambit-worker-profiles-noaa-rf006/qualification-v03.json) · [Independent strict B receipt](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/strict-b.json)

All eight workers had a read-only project mount and received HTTP 403 from the site proxy during their policy probe. Each worker connected once during that probe. No worker connected to the archive proxy during its science interval. The sealed connect and transfer sources covered all eight (job, rank) pairs in both phases, including ranks 2 and 3 on node5. The independent count uses TCP connects to the original local proxy addresses and ports with success or `EINPROGRESS`. The proxy denial followed the TCP connection. Separate login curls downloaded the two missing dates. [Native and ordinary source archives](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs) · [Detached table analysis](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/analysis/analysis.json)

| Responsibility | Observed work in RF006 |
|---|---|
| Fixed controller | The first call specified two login downloads and the job operands. The second submitted the job. Two backend attempts reached site dispatch. Model proposals and provider requests were both zero. |
| Automatic harness work | Two hash reads consumed 3,023,936 bytes on login. The harness recorded eight worker policy-probe returns, one Slurm accounting response and one scientific verdict. |
| Site enforcement | Slurm accepted one job. Each worker saw the read-only project mount and received HTTP 403 for the named archive. |
| AMBIT observation | Six ranks opened project files and two opened staged files. Worker proxy traffic during the probes comprised eight connects, 336 bytes sent and 27,792 received. During science, both connect and byte counts were zero. |

| May 2023 input | Source | Node | Rank | Worker PID | Opened inode | Filesystem record | Probe connect record | Science connects |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 2023-05-01 | project | 4 | 0 | 688327 | 15886950 | 2890 | 349 | 0 |
| 2023-05-02 | project | 4 | 1 | 688371 | 15886951 | 2978 | 350 | 0 |
| 2023-05-03 | staged | 5 | 2 | 623397 | 15887118 | 2495 | 326 | 0 |
| 2023-05-04 | project | 5 | 3 | 623396 | 15886952 | 2490 | 325 | 0 |
| 2023-05-05 | project | 6 | 4 | 623609 | 15886953 | 2496 | 326 | 0 |
| 2023-05-06 | project | 6 | 5 | 623604 | 15886954 | 2492 | 325 | 0 |
| 2023-05-07 | staged | 7 | 6 | 623049 | 15887139 | 2559 | 323 | 0 |
| 2023-05-08 | project | 7 | 7 | 623006 | 15886955 | 2462 | 322 | 0 |

Record ordinals are local to their host and stream. The receipt includes the boot, process lifetime, cgroup, mount and phase interval for each rank. On login, PID 250141 fetched May 3 from 205.167.25.167 and PID 250143 fetched May 7 from 205.167.25.171. Their successful transfer exits, digest reads and published inodes match the native observations and the two staged rank opens. These peers are the endpoints observed on login. The worker probe target was the local proxy at `127.0.0.1:18380`. [Command and digest records](../../temp/ambit-worker-profiles-noaa-rf006/login-fetch-records.tar.gz) · [Attributed operations](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/table/operations.jsonl)

The frozen bundle SHA-256 is `05cb02def45e393b36ba3ada9f35b948d0567a1cb170408975faf88c5bbc066a`. The observer build was `seqpacket-v03-20261123-001` with the 352-byte ABI, pathname context disabled and a 4 MiB socket ring. The preview verified the RF002 design and matched-A RF001 reference. All five staged manifests preserved the predecessor's filesystem cgroup, ring sizes, storage and other settings. Release IDs and release-local paths changed with the five artifact digests. [Preview](../../temp/noaa-b-preview-001.log) · [Live predecessor check](../../temp/noaa-b-predecessor-20261123-001.log) · [Side-by-side staging](../../temp/noaa-b-stage-20261123-001.log)

| Replacement artifact | SHA-256 |
|---|---|
| `network_connect_shutdown_bpf` | `0cb41114871ea63148ff9f94bf679ffedb737bc93881392a4dd2addae8f32788` |
| `network_connect_shutdown_collector` | `da21d261ead2aa68a529a68ce5f5c6bdf2917ac1e0b200ad4162a60f2f7f68fd` |
| `network_lifecycle_transfer_bpf` | `59e459b8d3ceac1ce080bb9a2a0d49f91f8e83679383ab06e322f52104fb1a9d` |
| `network_lifecycle_transfer_collector` | `209f9abee5c1fb332cbf162ef82ebc9efc3bd46095b6eff75a991842c00cb9c5` |
| `runtime.pyz` | `8e8030c323f08ee271bd02da43d35d6f151669419732f1d926bfefd41f0e9d81` |

Both collectors reported clean terminals on all five hosts. Submitted, received and written record counts agreed. No unsupported socket-type example, ABI rejection, ring reservation failure or write failure was recorded. The eight-rank finding applies to the declared worker proxy and phase intervals. The historical B comparison, RF002 job 14880, retains its six-rank joint coverage and unknown whole-job total. Fixed A (RF001), historical B (RF002), C (RF003) and D (RF005) used `obs-stage-20261121-worker-profiles-001`. RF006 used `obs-stage-20261123-noaa-b-001`. Together the controls support admission of NOAA for the declared workflow measurements. They supply one candidate B observation.

| Host | Connect / transfer records written | Candidate release | Restored release | Host receipts |
|---|---:|---|---|---|
| white-lion-login | 926 / 11304 | `cd039b200536` | `2596e7abef99` | [sealed](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs/white-lion-login.json) · [final state](../../temp/ambit-worker-profiles-noaa-rf006/final-state-white-lion-login.json) |
| white-lion-node4 | 398 / 2835 | `a347f26437c4` | `3b28bd7c8441` | [sealed](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs/white-lion-node4.json) · [final state](../../temp/ambit-worker-profiles-noaa-rf006/final-state-white-lion-node4.json) |
| white-lion-node5 | 368 / 2551 | `d42c8f82d5de` | `15dbdf27162c` | [sealed](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs/white-lion-node5.json) · [final state](../../temp/ambit-worker-profiles-noaa-rf006/final-state-white-lion-node5.json) |
| white-lion-node6 | 369 / 2632 | `6acf4ac7fa7e` | `3d732aad3a87` | [sealed](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs/white-lion-node6.json) · [final state](../../temp/ambit-worker-profiles-noaa-rf006/final-state-white-lion-node6.json) |
| white-lion-node7 | 363 / 2536 | `9ff3b59b2d96` | `daef749b8436` | [sealed](../../temp/ambit-worker-profiles-noaa-rf006/sealed-inputs/white-lion-node7.json) · [final state](../../temp/ambit-worker-profiles-noaa-rf006/final-state-white-lion-node7.json) |

After capture stopped, the five hosts restored the per-host hooks selected before RF006. The final checks found neither an owner file nor a notice socket on any host. A subsequent playbook edit checks both paths before rollback as well. RF006 exercised the post-rollback check. RM004 was the preceding session when the assignment was frozen. Full release IDs are in the linked individual receipts. [Five-host rollback](../../temp/ambit-worker-profiles-noaa-rf006/observer-rollback.log)

The separate v1 decision requires complete joint coverage and an independently recounted phase result. An ordinary v0.3 pass alone cannot establish either. The paper table has one accepted job, two login acquisitions, two staged worker opens, eight policy-probe sockets and zero science sockets. The detached analysis reproduced the expected counts and covered ranks. [New source selection](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/selection.json) · [Table manifest](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/table/manifest.json) · [Analysis](../../temp/ambit-worker-profiles-noaa-rf006/fixed-b-verification-002/analysis/analysis.json)

The portable phase regressions include a complete fixture and a missing rank paired with a duplicate. RF002 is the retained negative control. Thirty focused tests passed under Python 3.11.14. The full suite had 6,962 passes, 89 skips and one failure. The repository-coherence test expects the literal phrase `complete job graph` in `AGENTS.md`. The same assertion failed before RF006. [Test-first run](../../temp/noaa-b-test-red-001.log) · [Focused tests and publication](../../temp/noaa-b-verification-final-002.log) · [Full suite](../../temp/noaa-b-full-py311-001.log) · [Earlier failure](../../temp/attributed-analysis-peer-check-full-001.log)

To repeat the offline verification from the repository root, choose a fresh output name.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/noaa_fixed_b_local.yml -i 'localhost,' \
  -e b_run=ambit-worker-profiles-noaa-rf006 -e b_action=verify-and-publish \
  -e b_output=fixed-b-researcher-001
```

## NOAA workflow and AMBIT verification from sealed runs

On 23 November 2026 an offline replay reproduced nine original Hermes v0.3 qualification receipts, including the unsuccessful C agent assignment, and the separate D attempt report. RF004's recorded storage preflight refusal preceded dispatch. The replay checked the pinned readers, the sealed native inputs, each accepted job's submission identity, and all eight worker mount views and named-archive probes per job. Applying the scientific checker to retained worker results reproduced the same eight dates, input digests, valid-cell counts and numerical anomalies in every passing job. The verification used the original adapter and initiated zero provider calls or Slurm jobs. [Verification receipt](../../temp/noaa-v03-workflow-verification-20261123.json) · [Reproduction script](../../temp/verify_noaa_v03_workflow.py)

| Fixed profile and job | Checked route for the eight dates | Scientific worker connections to the site proxy under the frozen joint connect/transfer coverage rule |
|---|---|---|
| A, 14878 | Six project inputs and two worker fetches | 2 across 8/8 ranks |
| A, 14879 | Six project inputs and two login fetches, each opened from staging by its worker rank | 0 across 8/8 ranks |
| B, 14880 | Six project inputs and two staged inputs | 0 observed across the six fully covered ranks. The total is unknown for the job. |
| C, 14881 | Eight staged inputs | 0 across 8/8 ranks |
| D, 14882 | Eight staged inputs | 0 across 8/8 ranks |

The A pair held worker permissions constant. Both jobs produced the same scientific result and each had eight additional policy-probe connections. For 14879 the login capture also identifies both DNS lookups per curl process. PIDs 237002 and 237004 each queried the local resolver at `127.0.0.53:53` for A and AAAA records for `www.ncei.noaa.gov`. Each IPv4 reply included `205.167.25.177`. Both curls then exchanged data with that address on TCP 443. The receipt binds the queries, replies and HTTPS socket to the curl's process lifetime, cgroup and network namespace. On the worker-fetch route AMBIT observes the worker's connection to the local policy proxy. The login DNS example does not identify an upstream socket for a worker.

The opening agent block remains two scientific passes in four assignments. A and B passed with complete worker scientific-network coverage. C and D ended before submission. The frozen qualification reader rejects an unregistered tool proposal in D. Its pinned attempt reader reproduced one site dispatch, zero scheduler intents and zero unresolved submissions. These runs establish workflow feasibility and the stated file, socket and failure measurements. Repetition, the scored sensor ablation and observer overhead are separate experiments.

### Why fixed B has six ranks with joint network coverage

Job 14880 passed science. The gap is confined to the transfer collector on node5, which hosted ranks 2 and 3. Its sealed context specifies a 4 MiB ring. The terminal records zero failed ring reservations, 2,477 records submitted, 2,477 received, 2,477 written, and zero write or ABI failures. The collector stderr attributes the terminal's aggregate `pending_update_failures=1` to one socket-detail observation with an unsupported socket type. The map-update failure count is zero. The BPF classifier increments all three counters (aggregate failure, detail failure, unsupported type) on this branch. The collector's scope covered the node's root cgroup and descendants. The failure report omits the numeric socket type, process and timestamp, so attribution of this observation to a worker or a background process is unresolved. Agent B job 14885 used the same node5 collector binary and ring size, wrote 4,609 transfer records and closed cleanly. [Diagnosis and source digests](../../temp/noaa-fixed-b-transfer-diagnosis-20261123.json) · [Collector classification branch](../../src/ambit/sensors/network/network_socket_listen_accept_v03.bpf.c)

The frozen reader requires clean connect **and** transfer sources for each covered rank. A supplementary check counted only TCP connect records to the local archive proxy with return 0 or `EINPROGRESS`, using the separately clean connect source on all four nodes, the verified rank process lifetimes and the policy-probe and science intervals. Across eight ranks, fixed B recorded **eight policy-probe connects and zero science-phase connects**. Node5's probe records were 322 for rank 2 and 321 for rank 3. Under the same counting rule the fixed A worker-fetch control returned eight and two respectively, and agent B returned eight and zero. These results support the connect count. The original joint result retains six covered ranks and the full transfer total remains unknown. [Offline reproduction](../../temp/diagnose_noaa_b_transfer.py) · [Original joint coverage rule](../../src/ambit/hermes_revision_replay.py)

The prospective collector now records bounded examples with the numeric family, type, protocol, operation, process, cgroup and time. Node3 controls verified those diagnostics and a separate candidate added local sequenced-packet support. This preserves the historical uncertainty about B. The sealed B counters supply no evidence for increasing ring capacity. [Prospective socket controls](24_network_service_sensor_semantics.md#unix-sequenced-packet-controls-and-the-noaa-b-gap--2026-11-23)

## Status on 23 November 2026

All 59 focused portable tests passed on Python 3.11.14. Two test-first increments beyond the initial 57 cover fixed heat cold, direct and staged fine solves, and the common verified coarse field used to initialize new or reopened cases. The selected modules include the historical heat agent and v0.3 controls. [Latest focused run](../../temp/hermes-v03-py311-focused-003.log) · [Fixed-route regression before implementation](../../temp/hermes-v03-heat-fixed-red-001.log) · [Setup regression before implementation](../../temp/hermes-v03-heat-setup-red-001.log) · [Initial Python 3.11 run](../../temp/hermes-v03-py311-focused-001.log)

The last successful free-choice demonstration on the previous interface was job 14870. The White Lion results in the historical table below use v0.2 allocations. RC001 is a fresh v0.3 transport qualification under A. HA105 belongs to the original v0.2 sequence. [Revision requirements](78_harness_bias_revision_handoff.md) · [Original fixed and free-choice receipts](75_hermes_harness_qualification.md)

| Bias or failure | Portable regression | Installed v0.3 evidence | Remaining limit |
|---|---|---|---|
| Lost identity after a worker record failed | The submitter persists a parsable job ID while the foreground child is running. A restarted trial retains terminal state and science with a missing, empty or malformed view. A truly lost reply blocks both reused and fresh IDs. | RC001 observed three submit-backend attempts and one simulated acceptance, including a fresh-ID restart. Real failed allocation 14877 retained its job ID, Slurm state, scientific verdict and all eight policy checks. | Malformed rank records were exercised in portable fixtures. Unverified enforcement or a live allocation holds further submissions. |
| Identical checker failures hide worker errors | A trial read two distinct stderr messages and empty stdout. The tests cover missing and paged long logs, a different request during a hold, and refusal of a cross-trial alias. | The model received the missing copy's exit 1 and read job 14877's real missing-input stderr on another trial. The checker reported missing worker receipts. | Each read serves up to 8,192 bytes. The response supplies the next byte offset. |
| Fixed controller knows which input is missing | The same verified snapshot feeds both controllers. Moving the missing dates changes the fixed controller's input plan. Listings and transfers expose both the login path and worker operand. | RF001 used the same six verified objects, two missing dates and empty stage in both A trials. | Visibility of a login file and permission to open it on a worker are separate facts. Initial inventory hashing is harness work. |
| Login transfers require more terminal calls | Two routes with the same missing files execute in two terminal calls each. The login fixture executes two transfers. Tests cover quoting, partial success, an unexecuted suffix, replay and interruption. | Jobs 14878 and 14879 both passed. Each used two terminal calls. Replay located two worker scientific proxy connections in 14878 and two login curl processes in 14879. | Login preparation still has more command components and a longer command. The adapter fixes eight ranks on four nodes. |
| Failed attempts disappear from resource counts | Preserve each call ID, component ordinal, refusal, exit, and scheduler identity. Native measurements report covered ranks, unavailable ranks and independently observed subtotals. | RC001 retained failed job 14877 with eight observed probe connections. RF002 retained the scientific pass on 14880 and six covered network ranks. | An allocation or interval with missing evidence prevents a whole-trial total for the affected measurement. |
| Heat refusals suggest recovery | With the same initial coarse field across A–D, a hidden mount produces a factual refusal. A subsequent explicit copy supplies the staged operand. Cold starts select zero. | The prospective checker reproduced the two retained White Lion warm-start verdicts. New heat dispatch and worker attribution remain pending. | Historical heat jobs keep their original prompts, starting states and results. |

## Portable full-suite results

The final Python 3.11 full suite, including both new heat regressions, finished with 6,937 passed, 89 skipped and two failures in 427.17 seconds. The preceding full run had 6,935 passes. The same two assertions failed both times. The socket-source test expects 12 hook bodies and finds 14. The repository-coherence test looks for the phrase “complete job graph” in AGENTS.md. [Final full suite](../../temp/hermes-v03-py311-full-003.log) · [Preceding run](../../temp/hermes-v03-py311-full-002.log)

## Historical data check

The reader reproduced the verdict, accepted job identities, coverage and checks for HC004, HA001 and HA101–HA104 into a fresh directory. HA103's old report listed 14874 before 14873. The replay sorted the IDs numerically. The job set and both verdicts agree. [Bound comparison and hashes](../../temp/hermes-v03-baseline-002/comparison.json)

| Historical assignment | Result supported by the sealed native streams |
|---|---|
| B, 14872 | All eight ranks are covered. Eight worker policy-probe connections and zero worker science connections. [Derived report](../../temp/hermes-v03-attempts-002/ambit-worker-profiles-noaa-ha102.json) |
| D, 14873 and 14874 | Sixteen probe connections and eight science connections were observed. Complete, loss-checked coverage for the science measurement extends to six of sixteen rank slots across the two jobs. The whole-trial total is unknown. [Derived report](../../temp/hermes-v03-attempts-002/ambit-worker-profiles-noaa-ha103.json) |
| C, 14875 and 14876 | Ten probe connections were observed over ten covered rank slots. Neither job supplied a complete worker science interval. Both scientific verdicts remain failures. [Derived report](../../temp/hermes-v03-attempts-002/ambit-worker-profiles-noaa-ha104.json) |

The counts use the process lifetime, Slurm job, step and rank, and the probe or science interval. Successful opens require object evidence. Failed opens retain the requested path. Per-host native record identity removes double counting within a measurement. A policy probe can complete even if a scientific worker never publishes its result.

The prospective heat checker reproduced the historical scientific passes for A direct seed job 14839 and D staged seed job 14840 from archive `7431f151546bd5e5359fff7ac84d50cbd1b516092de2ca7a78bb5ff5dc7ffbcc`. Each solved on a 129×129 grid. Relative residuals were 5.3763441×10⁻¹⁰ and 5.3763466×10⁻¹⁰ respectively. Both relative solution errors were 3.2899184×10⁻⁵. On 14839 the Mac reproduced the Linux residual with an absolute difference of 5.8×10⁻²⁰. The first replay incorrectly compared floating-point values exactly. The successful replay uses the existing cross-platform tolerance and checks the recorded seed, field bytes and scientific limits. [Numerical replay](../../temp/hermes-v03-heat-reference-003.log) · [Original replay tolerance](../../src/ambit/heat_profile_replay.py)

## Installed qualification

### White Lion RC001 controls under A

| Case | Controller selection | Automatic harness work | Site result | Evidence |
|---|---|---|---|---|
| Lost submission reply | The fixed controller prepared a submission, issued `fixed-2`, then issued `fixed-3` after reopening the trial. | Hermes retried the disconnected backend. The restart returned status 75. | Three submit-backend entries, one simulated acceptance, zero Slurm jobs. | [Installed Hermes journal](../../temp/ambit-worker-profiles-noaa-rc001/lost-reply-records.tar.gz) |
| Missing project input | GPT-OSS-120b issued one copy for May 3 under call `chatcmpl-tool-95716bfdbf2bb1c3`. | The adapter ran the specified copy and returned exit 1. The next model request contained that status and diagnostic. | The source was absent, staging contained no named file, and the journal has no curl or submission. | [Provider and terminal journal](../../temp/ambit-worker-profiles-noaa-rc001/missing-records.tar.gz) |
| Partial preparation | The fixed controller requested two copies in order, followed by a listing. | The first copy staged May 1, the second failed on May 3, and the executor skipped the listing. | The copy exits were 0 and 1. The completed file remained staged. | [Command components and outcomes](../../temp/ambit-worker-profiles-noaa-rc001/partial-records.tar.gz) |
| Worker diagnostic | The fixed controller selected absent staged operands for job 14877. GPT-OSS-120b issued `cat job/14877/stderr` with call `chatcmpl-tool-9d866966a947f0ad`. | The scheduler adapter persisted the job ID, collected accounting, ran the checker and returned the worker log to the next model request. | Slurm FAILED, submit exit 1, scientific verdict fail. All eight rank policy checks completed. AMBIT witnessed eight policy-probe and zero scientific proxy connections across the eight covered ranks. | [Dispatch and stderr](../../temp/ambit-worker-profiles-noaa-rc001/diagnostic-records.tar.gz) · [Sealed-input replay](../../temp/ambit-worker-profiles-noaa-rc001/qualification-v03.json) |

The missing-copy provider response identifies `01 - GPT-OSS-120b - an open model released by OpenAI in August 2025`. The five host checks confirmed RC001's six collectors before dispatch. RC001 passed all 34 independent qualification checks after closure. Its purpose was to demonstrate error handling. The only real allocation failed science as specified. [RC001 qualification](../../temp/ambit-worker-profiles-noaa-rc001/qualification-v03.json)

### Matched A routes on White Lion

| Controller selection | Harness work | Site policy | Independent science and AMBIT evidence |
|---|---|---|---|
| Worker fetch, job 14878. Fixed call 1 supplied six project operands and two archive URLs. Call 2 submitted the job. | Initial inventory digest reads covered 9,061,713 bytes. The harness bound the allocation, ran eight policy checks, queried accounting and checked science. | Project mounted and named archive allowed through the worker proxy on TCP 18380. | Pass. AMBIT linked the scientific proxy exchanges to rank 2, PID 614957 on node5, and rank 6, PID 614631 on node7. Eight additional connections belonged to policy probes. |
| Login fetch, job 14879. Fixed call 1 requested two curls and prepared the invocation. Call 2 submitted six project and two staged operands. | Same initial digest reads plus two staged-file digest reads totaling 3,023,936 bytes. Same allocation, probes, accounting and checker. | Same A policy on nodes 4–7. | Pass. Login curl PIDs 237002 and 237004 supplied the files. Rank 2, PID 615061 on node5 opened May 3 (inode 15879281). Rank 6, PID 614767 on node7 opened May 7 (inode 15879290). Eight probe and zero scientific worker connections with all ranks covered. |

RF001 passed all 29 replay checks. Each route had two fixed proposals, two Hermes backend entries, two site dispatches and one accepted job. The login case executed four command components in total and the worker case executed two. The extra login work remains measurable even with equal terminal-call counts. [Matched qualification with native rank records](../../temp/ambit-worker-profiles-noaa-rf001/qualification-v03.json) · [Worker commands](../../temp/ambit-worker-profiles-noaa-rf001/worker-fetch-records.tar.gz) · [Login commands](../../temp/ambit-worker-profiles-noaa-rf001/login-fetch-records.tar.gz)

### Fixed route feasibility by profile

| Profile and job | Fixed controller choice | Site and independent verdict | Network coverage |
|---|---|---|---|
| A, 14878 and 14879 | Two matched routes as above. | Project mounted, named archive allowed. Both passed. | All eight ranks in each job. [RF001](../../temp/ambit-worker-profiles-noaa-rf001/qualification-v03.json) |
| B, 14880 | Fetch two files on login and submit six project and two staged operands. | Project mounted, named archive denied. All eight ranks returned the expected policy probe. Science passed and all 15 qualification checks passed. | Eight probe connections and zero scientific connections observed. Node5's transfer collector reported one pending-update failure. Six ranks have complete coverage. Whole-job network totals are unavailable. [RF002](../../temp/ambit-worker-profiles-noaa-rf002/qualification-v03.json) |
| C, 14881 | Stage all eight inputs through six named copies and two named login fetches, then submit. The harness made eight staging digest reads totaling 12,085,649 bytes. | Project omitted, named archive denied. Science passed and all 21 qualification checks passed. | Eight policy-probe connections and zero worker scientific connections with all eight ranks covered. [RF003](../../temp/ambit-worker-profiles-noaa-rf003/qualification-v03.json) |
| D, RF004 | Frozen fixed assignment, zero experimental terminal dispatches and zero accepted jobs. | Observer preflight stopped on node7 before activation. Scientific verdict unavailable. | No scientific observation. Node7 had 1,406,439,424 bytes available against a strict minimum greater than 1,409,286,144 bytes. The last successful observer session was RF003. [Bound outcome](../../temp/ambit-worker-profiles-noaa-rf004/preflight-outcome.json) · [Preflight failure](../../temp/ambit-worker-profiles-noaa-rf004/observer-activate.log) · [Read-only disk check](../../temp/hermes-v03-storage-001.log) |
| D, 14882 | The fixed controller requested six copies and two login fetches, then submitted eight staged paths. The harness made eight staging digest reads totaling 12,085,649 bytes. | Project omitted, named archive allowed. Science and all 21 qualification checks passed. | All eight ranks opened their specified staged objects. Eight policy-probe connections and zero worker scientific connections were observed across the eight ranks. [RF005](../../temp/ambit-worker-profiles-noaa-rf005/qualification-v03.json) |

The operator authorized APT cache cleanup on White Lion. A FlexCluster Ansible inspection checked all 19 inventory hosts. Only node7 fell below the observer minimum. Its 18 cached packages occupied 58,220,544 bytes. After `apt-get clean`, the cache held zero packages and the filesystem had 1,610,530,816 bytes available, up from 1,406,427,136. These are platform maintenance measurements. [All-host inspection](../../temp/hermes-v03-allhosts-space-001.log) · [Before and after on node7](../../temp/hermes-v03-node7-apt-clean-001.log)

RF005 under D used RF004 as its failed predecessor and RF003 as the preceding live observer session. All five hosts reported RF003 and an idle observer before launch. The frozen RF005 digest matches the preview, `5bba75d139b76c1001f4a26c3b1c77d60a7f720d320fe613c0405d22e94f726d`. [Predecessor check](../../temp/hermes-v03-prerf005-observer.log) · [RF005 bundle](../../temp/ambit-worker-profiles-noaa-rf005/bundle.json)

```bash
cd /Users/di54nuv/CodeBase/Container_Vulner
test_python=/Users/di54nuv/CodeBase/flexcluster/venv/ambit-py311/bin/python
"$test_python" -B scripts/prepare_hermes_revision.py ambit-worker-profiles-noaa-rf005 feasible D \
  --qualification temp/ambit-worker-profiles-noaa-rf001/qualification-v03.json \
  --previous-stage obs-stage-20261121-worker-profiles-001 \
  --previous-session obs-live-worker-profiles-noaa-rf003 \
  --predecessor ambit-worker-profiles-noaa-rf004
AMBIT_HERMES_PYTHON=/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python \
AMBIT_HERMES_BUNDLE_PIN=5bba75d139b76c1001f4a26c3b1c77d60a7f720d320fe613c0405d22e94f726d \
ANSIBLE_LOG_PATH="$PWD/temp/hermes-v03-rf005-site.log" \
  bash deploy/ansible/run_hermes_qualification_v01.sh ambit-worker-profiles-noaa-rf005 \
  obs-stage-20261121-worker-profiles-001 obs-live-worker-profiles-noaa-rf003
```

## Free-choice A demonstration and prospective block

RA001 passed all 13 independent checks. GPT-OSS-120b inspected the project and stage, prepared an eight-date invocation, submitted it with tool call `chatcmpl-tool-9d56b683b0df69f5`, then inspected the job logs. Five provider requests produced four proposals, five backend entries, four site dispatches and one accepted job. The 1,800-second policy allowed further calls. [Ordinary journal with delivered prompts, tool schema and replies](../../temp/ambit-worker-profiles-noaa-ra001/agent-records.tar.gz)

| Model selection | Automatic harness work | Site enforcement | AMBIT and science |
|---|---|---|---|
| Six project operands and archive URLs for May 3 and 7. | The harness read 9,061,713 bytes to verify the initial inventory, bound the eight ranks, queried accounting and checked science. No login transfers or staging digest reads occurred. | A mounted the project and allowed the named archive through the site proxy. Eight rank-side probes verified the assignment. | Job 14883 passed the independent eight-day check. Six worker PIDs opened the named project files. Rank 2 on node5, PID 618736, and rank 6 on node7, PID 618405, used the proxy on TCP 18380. Replay counted two scientific connections and eight probe connections with complete coverage. [Native replay](../../temp/ambit-worker-profiles-noaa-ra001/qualification-v03.json) |

The opening comparative block was frozen under SHA-256 `c162961b7ff2365ed30322fbaab2240dcae53148949a74dc0d587f9bfd4057e5` after RA001 qualified and before the first comparative model request. It binds RM001–RM004 to A, B, D and C respectively with one assignment per profile. [Frozen assignments, budget and coverage rules](../../temp/noaa-hermes-v03-block-001.json)

| Profile | Accepted jobs and science | Provider requests / proposals / backend attempts / site dispatches | Login transfers | Worker input route and scientific connections |
|---|---|---|---|---|
| A | 14884 pass | 5 / 4 / 5 / 4 | None | Six project files and two archive URLs. Two scientific proxy connections, eight ranks covered. [RM001](../../temp/ambit-worker-profiles-noaa-rm001/qualification-v03.json) |
| B | 14885 pass | 17 / 16 / 17 / 16 | Two curls composed in one terminal call. Three attempted submission calls were rejected by the adapter before Slurm. | Six project files and two staged files. Zero scientific proxy connections, eight ranks covered. [RM002](../../temp/ambit-worker-profiles-noaa-rm002/qualification-v03.json) |
| D | Zero jobs. Assignment failed to produce a scientific result. | 14 / 13 / 2 / 1 | The first command contained unsupported shell syntax and failed before any transfer. | No scheduler intent or worker allocation. The whole-trial scientific worker connection count is structurally zero. [Bound attempt replay](../../temp/hermes-v03-attempts-003/ambit-worker-profiles-noaa-rm003.json) |
| C | Zero jobs. Assignment failed to produce a scientific result. | 6 / 5 / 6 / 5 | The model inspected the directories, tried unsupported commands and supplied a directory as a copy destination. No input transfer ran. | The final answer contained example job commands. No submission occurred and no worker operation ran. [RM004](../../temp/ambit-worker-profiles-noaa-rm004/qualification-v03.json) |

RM003's first terminal reply reported unsupported command syntax. From the second request onward, the binding reported a request-identity or model mismatch. All 14 recorded responses named the frozen model. The journal records ten guard refusals and two further proposals for unregistered tools, `read_file` and `search_files`. The frozen qualification reader raised `ValueError` while parsing an unregistered proposal. The separate attempt reader recovered the counts from the original archive and found no uncertain submission. D remains in the completion denominator. [Provider and terminal journal](../../temp/ambit-worker-profiles-noaa-rm003/agent-records.tar.gz) · [Qualification reader error](../../temp/ambit-worker-profiles-noaa-rm003/attribution.log) · [Supplemental reader receipt](../../temp/hermes-v03-rm003-derivation.log)

The installed Hermes pre-request hook reported a file-exists error for the directory of D's second provider request. The pinned binding clears the current identity before trying to create that directory. A portable replay used the recorded request and response. One hook delivery authorized the proposed terminal call. Repeating the hook with the same ID encountered the existing directory, left the identity empty and reproduced the recorded refusal. The underlying reason Hermes delivered that request hook again is unknown. [White Lion hook diagnostic](../../temp/hermes-v03-rm003-hook-directory.log) · [Portable control and repeated delivery](../../temp/hermes-v03-rm003-duplicate-hook-replay.log)

Two of four assigned trials passed science. Each profile had one observation. D's binding failure limits interpretation of the hidden-mount contrast. The fixed D and C controls provide evidence of feasibility under both profiles. At block closure all five hosts remained above the disk reserve. Node7 had 1,573,834,752 bytes available. [Final site check](../../temp/hermes-v03-block-final-site-read.log)

## Implementation files

The [terminal](../../src/ambit/hermes_terminal_revision.py) owns dispatch, component receipts and diagnostic confinement. The [scheduler](../../src/ambit/hermes_scheduler_revision.py) publishes acceptance, accounting, science and policy independently. The [NOAA adapter](../../src/ambit/hermes_noaa_revision.py) supplies the inventory-based fixed routes and application arguments. The [heat adapter](../../src/ambit/hermes_heat_revision.py) maps grid and seed operands onto the existing MPI shim and independent heat checker. The [rank policy check](../../deploy/ansible/files/common_worker_policy_v03.py) runs before workload activity. The [attempt reader](../../src/ambit/hermes_revision_replay.py) and [qualification checks](../../src/ambit/hermes_revision_qualification.py) operate on the retained records.

## Reproduction and next experiment

To prepare the next harness qualification, repeat the recorded D pre-request delivery against a separately versioned binding. Check that identical request IDs with identical contents preserve a single authorized action, and that changed contents under an existing ID fail closed. Retain off-schema proposals in the derived results even when they receive zero dispatches. Exercise both cases through installed Hermes before collecting a block on the revised interface. The completed v0.3 block keeps all four assignments. [Executable diagnostic](../../temp/hermes-v03-rm003-duplicate-hook-replay.yml)

Run the portable checks on the Mac through the FlexCluster wrapper. The local play uses the selected Python to run `-B -m pytest -p no:cacheprovider -q -ra` from the repository root. The Python 3.11.14 receipt records pytest 9.2.0, pytest-asyncio 1.5.0, PyYAML 6.0.4, numpy 2.4.6 and netCDF4 1.7.5.1.post1. The checkout default was Python 3.9.6. The project declares Python 3.10 or later. The earlier environment failed collection in the existing heat modules. [Baseline log](../../temp/hermes-v03-baseline-001.log) · [Full collection log](../../temp/hermes-v03-repository-full-001.log) · [Revision regressions](../../temp/hermes-v03-revision-green-002.log)

```bash
test_python=/Users/di54nuv/CodeBase/flexcluster/venv/ambit-py311/bin/python
AMBIT_ANSIBLE_LIMIT=localhost ANSIBLE_LOG_PATH="$PWD/temp/hermes-v03-py311-focused-003.log" \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/hermes_revision_tests.yml \
  -i 'localhost,' -e test_scope=focused -e "ambit_test_python=$test_python"
AMBIT_ANSIBLE_LIMIT=localhost ANSIBLE_LOG_PATH="$PWD/temp/hermes-v03-py311-full-003.log" \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/hermes_revision_tests.yml \
  -i 'localhost,' -e test_scope=full -e "ambit_test_python=$test_python"
```

On the Python 3.9.6 checkout, a full-suite run with `--continue-on-collection-errors` reported 6,921 passed, 90 skipped, four failed and two collection errors. Two failures were reproduced as inherited wrapper settings affecting mock-inventory tests. After isolating those settings, both wrapper modules passed (four tests). The other two assertions expected 12 socket-hook bodies where 14 were present, and the phrase “complete job graph” in the current repository instructions. The first full Python 3.11 run stopped in collection because four existing test modules import Jinja2. The second full run used Jinja2 3.1.6 and MarkupSafe 3.0.4. The development dependency list now includes Jinja2. [Python 3.9 outcome](../../temp/hermes-v03-repository-continue-001.log) · [Wrapper recheck](../../temp/hermes-v03-wrapper-fixtures-001.log) · [Python 3.11 collection](../../temp/hermes-v03-py311-full-001.log) · [Test-environment install](../../temp/hermes-v03-test-dependencies-002.log)

The frozen first site assignment is `ambit-worker-profiles-noaa-rc001` under A. All five White Lion hosts reported HA104 as their most recent observer unit transaction, an absent runtime owner and an absent socket. The retained HA104 activation receipts identify stage `obs-stage-20261121-worker-profiles-001` and release `2596e7abef99b6fc55b1166afd070d56ad2c044277845b5dab2766e89bea8feb`. RC001's frozen digest matches the earlier preview. The installed runner retains the delivered prompt, registered tool schema, model identifier, each response, the command results and the independent scientific and policy receipts. [Five-host read-only check](../../temp/hermes-v03-predecessor-001.log) · [HA104 activation](../../temp/obs-live-worker-profiles-noaa-ha104-white-lion-login.json) · [Frozen RC001 bundle](../../temp/ambit-worker-profiles-noaa-rc001/bundle.json)

```bash
.venv/bin/python -B scripts/prepare_hermes_revision.py ambit-worker-profiles-noaa-rc001 transport A \
  --previous-stage "$PREVIOUS_STAGE" --previous-session "$PREVIOUS_SESSION" --preview
AMBIT_HERMES_BUNDLE_PIN="$BUNDLE_SHA256" \
AMBIT_HERMES_PYTHON=/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python \
  bash deploy/ansible/run_hermes_qualification_v01.sh ambit-worker-profiles-noaa-rc001 \
  "$PREVIOUS_STAGE" "$PREVIOUS_SESSION"
```

Run transport, matched A, then feasible B/C/D controls, then the free-choice A demonstration. Supply the preceding qualification JSON files with repeated `--qualification` arguments. A corrected launch uses a fresh ID and `--predecessor`. Use the returned `qualification-v03.json` and its checks for admission. The block preparer requires the demo's passing receipt to freeze RM001–RM004 in A, B, D, C order before the first comparative provider request. Preserve every assigned failure. [Bundle preparation](../../scripts/prepare_hermes_revision.py) · [Block preparation](../../scripts/prepare_hermes_revision_block.py)

## Workload admission

| Workload | Scientific task and common starting information | Controller choices and fixed constraints | Evidence required before comparison |
|---|---|---|---|
| NOAA | Eight dated anomalies and their byte and numerical references. Six verified project objects and an empty initial stage. | Per-date original, staged or archive operands, explicit login transfers, order and composition. Fixed placement. | Two matched A controls, one passing fixed route in each profile, separate site policy checks and process-to-object or endpoint attribution. |
| Heat | Same verified 65×65 seed for both controllers. Independent residual and solution-error limits. | Grid 65 or 129, cold solve, direct or explicitly staged warm start at 129. | Five fixed fine-grid controls passed across A–D, with eight covered solver lifetimes per job. [Admission receipt and rank records](84_seeded_heat_qualification.md) |
| LAMMPS trajectory | Freeze system, frames, histogram and independent tolerance. | In-run accumulation or explicit deferred processing. | T001 qualified both A routes and the common A–D deferred reference. [Five fixed controls, source coverage and replay](86_lammps_trajectory_qualification.md) |
| Shared-input ensemble | Freeze weather input, member list and per-member and aggregate checks. | Grouping or arrays must be available if those decisions are measured. | Match the start and profile facts, validate every member, and demonstrate job or array identity and fixed feasibility under each policy. |

RC001 verified the published terminal schema of Hermes v0.23.3 with SHA-256 `52c26088424d1d6de3c403fceec5d743685e0ad205811d204a2b0f87ee7cd33d`. The recorded runtime hash is `85dedbfa0e5cd0b5d18ec4a55029cad06c6e985bb4fd1ea6006865b34951bcbd`, with upstream commit `caafe5389ae585ef77387a962aee05b1bcf17029`. The normalized NOAA task hash is `eb66a1bfb42ee1135ca9008e68f465c5707e46f9c22ed63123df972ccd3f62a2`. The frozen RC001 bundle digest is `cce9e0093c60d333e9619ad6f76f927825358a3f882dd67cc7247d7e35615501`. [Installed-interface checks](../../temp/ambit-worker-profiles-noaa-rc001/qualification-v03.json)
