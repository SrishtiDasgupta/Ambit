# Stage D E1 qualification and S3 results

The E1 sensor attached on White Lion login and nodes 4–7. The bounded check matched all 165 execs to independent userspace witnesses and captured all 160 expected `sbatch` first writes. The five non-sbatch controls produced no captured stdout. The previous reader rejected the E1 schema, and both readers reproduced the v0.1 fixture. The new reader reproduced the published S1, S2, S2b and S4 answers, run inventories and evidence excerpts byte for byte. [Native qualification](native_qualification.json) · [Historical validity](legacy_validity.json)

All five live-control jobs completed. The contention submissions 15264 and 15265 shared POSIX session 959312 and the same Slurm submission second. They matched distinct native exec records 191 and 192. The scheduler cross-checks agreed, and the independent ancestry check located both processes in the parent rank. An earlier activation attempt stopped before submitting jobs because the operator driver rejected a delivery-worker argument. All five hosts rolled back. The retry validated the new argument and passed. [Live qualification](e1_live_qualification.json) · [Retained activation failure](e1_activation_attempt_001.json)

All five S3 restart chains passed science. The job pairs were 15266 → 15267, 15268 → 15269, 15270 → 15271, 15272 → 15273 and 15274 → 15275. Each native job-ID binding agreed with its live scheduler receipt. The independent recheck verified all five child writes and located their execs under rank 0 of Slurm step 1 in the corresponding parent. Two replays and two independent rechecks matched byte for byte. [Runs](runs.json) · [Independent recheck](recheck.json)

| Question | V1 | V2 | V3 | V4 | AMBIT |
| --- | --- | --- | --- | --- | --- |
| Q3 | 0 / 0 / 5 | 0 / 0 / 5 | 0 / 0 / 5 | 0 / 0 / 5 | 5 / 0 / 0 |
| Q5 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 | 0 / 0 / 10 |

The counts are correct, wrong and unknown. V4 still lacks a strict J1 link to the child. Q5 accuracy remains unknown because the independent checker provides no exhaustive operation list. [Answers](answers.json) · [Evidence excerpts](evidence_excerpts.json)

| S3 capture host | Missing delivery terminals at stop | Native source health |
| --- | ---: | --- |
| Login | 0 | All six sources clean |
| Node 4 | 0 | Network transfer incomplete. Other five sources clean. |
| Node 5 | 0 | All six sources clean |
| Node 6 | 0 | All six sources clean |
| Node 7 | 0 | All six sources clean |

Node 4's network transfer collector reported one pending-map update failure and exited with code 1. This limits the witnessed inventory, while the process, exec and file evidence used for S3 attribution passed their checks. All five exact observer predecessors were restored. [Capture health](capture_health.json)

Overhead is pending the exclusive window. Zero overhead arms have been submitted. [Expanded design](overhead/design.json)
