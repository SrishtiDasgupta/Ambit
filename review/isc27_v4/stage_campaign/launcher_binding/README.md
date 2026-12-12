# Slurm callbacks and launcher ownership after round 4

Round 5 is held for review. The site correction is deployed. The admission and binding changes were exercised as a qualification candidate with the existing three-job association limit and fail-open 120-second prolog.

## Site correction

Slurm on White Lion now uses TCP ports 58000–59999 for srun callbacks. The range fits the previously allowed worker-to-worker interval. Workers 1–4 allow the campaign UID to reach only the login address 10.0.1.101 on those additional TCP ports. The existing external egress restriction, proxy and deny rule remain in force. A port-based rule also permits a process of this UID to reach another listener on that login address and range. The deployment checked the effective Slurm setting on all 19 hosts and the worker rules by readback. The pretrial playbook calls the site check before provisioning. [Profile delta](site-correction.json) · [Site check](verify_site.log) · [Slurm configuration reference](https://slurm.schedmd.com/slurm.conf.html#OPT_SrunPortRange)

| Historical population | Finding |
|---|---|
| Rounds 1–3, nine scheduled trials | 1,839 login-side successful execs across nine digest-verified archives, zero truncated executable names, zero observed srun or salloc launches on login. Eight worker srun executions originated on node1. Their ordinary I/O callback destination was a worker. [Login enumeration](historical-launches.json) · [Native launcher inventory](historical-guard-final.json) |
| Round 4, 16796.0 | At 17:51:35 UTC node1 rejected the campaign UID's TCP SYN to login port 40135. At 17:51:35.493, stepd logged I/O connect failure and aborted launch. |
| Round 4, 16798.0 | At 17:57:04 UTC the same rule rejected a SYN to login port 43639. At 17:57:04.881, stepd reported the same failure. |

The admission defect explains the missing worker archives and the extended prolog waits. The firewall explains the subsequent launch I/O failures. Both original failed jobs stay in the round 4 record. [Kernel and Slurm logs](round4_diagnostic.log) · [Original admission diagnosis](../round4/admission_diagnosis/README.md)

## Live controls

| Control | Observed result |
|---|---|
| Before correction, direct srun 16799 and salloc 16800 | Both prologs released on collector readiness. Both numbered steps failed during I/O setup. Zero target opens. [Gate and opens](gate-result.json) |
| After correction, overlapping 16801 and 16802 | Both target opens captured. Background step 16801.0 was cancelled after opening its input. 16802.0 completed. [Accounting](post_accounting.log) · [Opens](first-opens.json) |
| Enrolled direct srun 16826 and salloc 16827 | Both allocated at 20:17:05 UTC and ended at 20:17:27 on different nodes. Both numbered steps completed 0:0. Each worker traced cat opening its own declared input after gate release. All five collectors exited zero on both workers. The reader assigned 16826.0 to call direct and 16827.0 to call allocator. The operator recorded the direct call returning before its srun exec. [Accounting](final_accounting.log) · [Opens](first-opens-04.json) · [Operator journal](f23uid04-operator.jsonl) · [Edges](qualification.json) |
| Ordinary sbatch 16828 and in-job sbatch 16829 | Both E1 native prints passed the object guard and the independent live job cross-check. The child submitter was inside 16828's batch tree. Both jobs were credited to call batch. [E1 and tree records](qualification.json) |
| Forged, swapped and missing evidence | The receiver rejected a datagram from the workload UID running an unexpected executable. Offline replay rejected swapped job and step IDs, including substituting another actual step and its matching scheduler snapshots. [Negative cases](qualification.json) |
| Same-session concurrent launchers and external step | The first callback feasibility control recorded separate srun PIDs in one session (16807 and 16808). The 16809 external step had its own launcher session, distinct from the original allocator. These early callback records predate the final kernel-datagram timestamp requirement. [Receipts and live scheduler snapshots](receipt02.jsonl) |

The two concurrent first-open controls used separate workers. They establish coverage for this placement. The existing per-node watcher serves one job at a time. Two long jobs co-located on one worker can exhaust the waiting job's 120-second gate.

## Offline binding and evidence limits

The observed UID and selected worker determine capture eligibility. Each numbered-step decision matches per-message kernel credentials and timestamp, pinned executable identity and native exec lifetime with the live SrunHost:Pid. A fresh allocation also needs a unique possible creator consistent with AllocNode:Sid. The conservative reader includes potential creators without a receipt and forked lifetimes without an exec. It keeps both fresh allocations in the enrolled control unknown. In particular, both sessions also contain the executor shell. The scheduler record identifies the session. It supplies no creator PID for the allocation. [Decisions and candidate image IDs](qualification.json) · [Receiver](../../../../src/ambit/isc_launcher_receiver.py) · [Reader](../../../../src/ambit/isc_launcher_binding.py)

The library guard compares successful opens from the launcher's native image with the resolved device and inode on the same host and boot. It checks catalog ctime against the lower bound on exec time, and conservatively treats ELF objects as possible libraries. All five launcher guards passed in the final direct/batch control. Recording Slurm config identities while the gate is active matters because teardown can replace the original inodes. All 21 E1 prints found in the eleven rounds 1–4 campaign packets become unknown under retrospective application of this guard. Sixteen of the 17 original rounds 1–3 allocation-binding rows had been unique and one was already unresolved. Missing file-type evidence for a mutable, remote or replaced object does not establish that the launcher loaded an outside library. [Per-generation audit and missing paths](historical-guard-final.json) · [Frozen E1 comparison](historical-e1.json)

The frozen replay of 25 scenarios reproduces AMBIT 130 correct, zero wrong and 30 unknown. All ten historical S3c Q3 continuations remain unknown under the frozen rule. These are historical scores. [Regression](historical-regression.json) · [Reader tests](portable.log)

The short alternating control used three observations per launcher per condition, outside the capture gate. Median srun wall times were 317.11 ms with the baseline and 317.00 ms with receipts. For salloc they were 166.45 ms and 216.31 ms, respectively. These samples include ordinary scheduler and launch variability and do not estimate campaign overhead. [All timings](summary.json)

The plugins were built from the site's Slurm 25.05.3 development package. Qualification used an operator-owned client configuration and a transient receiver on login. The reader and plugins have not been promoted to the campaign runtime. [Build receipt](build_plugins.log) · [Control driver](receipt_control.yml)

In the enrolled cross-call control, call B received credit for 16830.0 inside call A's allocation. The task exited 1 when it could not access its test file. Allocation ownership remained unknown and teardown cancelled the allocation. Job 16831 completed with worker evidence and a deliberately missing receipt, and the reader returned unknown. Hermes rejected the shell command for same-session concurrency before it launched either job in this enrolled trial. The separate same-session callback control above supplies the live PID comparison. [Enrolled decisions](external-control.json) · [Accounting](external-accounting.log) · [Call journal](f23uid05retry-operator.jsonl)

The final enrolled repeat completed all four calls. Call B launched 16832.0 into call A's allocation and the reader credited the step to B. PIDs 2158529 and 2158530 launched overlapping jobs 16833 and 16834 from session 2158526. Both steps were credited to the same-session call through their distinct scheduler PIDs. All three steps and their allocations completed with exit 0. The independent evidence left all three allocation creators ambiguous. Job 16835 also completed with exit 0, and its worker archive was retained. Its deliberately missing receipt left ownership unknown. All five launcher images passed the library guard. The receiver rejected the shell datagram, and the reader rejected every swapped-ID control. [Final decisions](extended-control.json) · [Final accounting](extended-accounting.log) · [Scheduler and receiver records](f23uid06retry-clients.jsonl) · [Operator calls](f23uid06retry-operator.jsonl)

The first attempt at this repeat stopped during the storage preflight. The operator relocated 13 closed replay directories to the protected shared archive and verified equality before releasing their local space. The rerun passed the original reserve and restored the temporary qualification prolog afterwards. [Storage receipt](space06-replay.log) · [Restoration](extended-restore.log)
