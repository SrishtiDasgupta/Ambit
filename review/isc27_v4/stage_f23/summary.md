# F2.3 fail-open prolog feasibility

**Decision. The prolog runs in the right place and fails open, but the existing worker capture setup cannot meet the tested 10 s budget. Keep this as a feasibility candidate.**

White Lion ran Slurm 25.05.3. On the two-node ordering probe (job 16597), the job cgroup and `step_extern` existed on both workers at prolog entry. The probe took 18.14 ms and 20.07 ms. The candidate kept the native BPF programs and collector binaries pinned to their qualified versions. Only the success stream used 1 s segments with a 16 KiB byte threshold. Retained login archive commits corroborate the shorter cadence.

## Timed controls

| Job | Case | Worker | Admission | Prolog hold | Full worker capture | Slurm |
|---|---|---|---|---:|---|---|
| 16598 | Short, login | node1 | Unique E1 sequence 23 | 9.7503 s | No | Completed |
| 16599 | Normal, login | node2 | Unique E1 sequence 93 | 9.7504 s | No | Completed |
| 16600 | In-job parent, login | node3 | Unique E1 sequence 217 | 9.7503 s | No | Completed |
| 16601 | In-job child | node2 | Submitter scope unproven | 9.7503 s | No | Completed |
| 16602 | Withheld admission | node4 | Unique E1 sequence 333, attachment deliberately withheld | 9.7504 s | No | Completed |

All five returned successfully from the prolog, recorded a timeout and gap, and ran their batch bodies. The measured hold had a median of **9.75034 s** and maximum of **9.75038 s**, excluding wrapper startup and Slurm scheduling. This is measured hold time. The experiment included no paired baseline for the exact change in wall-clock time. No admitted job reached all-collector readiness by the deadline, so successful admission-plus-attach times for both origins are unavailable. For the three admitted jobs the gate budget is a right-censoring point. The worker-origin child never reached admission because the parent capture failed before it could publish an admitted worker scope.

The short control independently witnessed its designated input open **179 ms after prolog return**. The worker already reported the job cgroup absent by the point capture stopped, **1.19 s after prolog return**, which bounds the post-gate job interval in this control. Only the process collector started on node1. There was no qualified filesystem record of that open. The normal and parent jobs got as far as process, success, filesystem and DNS collector startup. Their terminals recorded setup interruption and the disappearance of the job cgroup. The partial recorder broken pipes occurred on sessions that lost their readiness receiver during setup. These archives provide failure evidence and do not establish worker coverage.

## Feasibility and effort

The scheduler-side prototype was feasible within about one engineering day including site setup, controls and review. The live result shows the limitation now lies after the admitted scheduler record is available. The workers first saw eligible cgroups within about 40 ms of prolog entry, and the three login-origin jobs reached unique admission while their scopes still existed. Starting a new capture still entails scoped release staging, a notice receiver, delivery workers, and sequential collector/recorder initialization. Making this approach viable requires different startup architecture or a different deadline. Simply reducing success publication further has no demonstrated path to first-operation coverage in this setup. A pre-attached record-first design remains a 2–3 engineering-day estimate before full live qualification, with privacy routing and rejected-data deletion as the main engineering work.

Earlier admission replay compared 931 retained decisions, including two synthetic counterfactual rows, with zero changes. The node4 pin and LAMMPS directory separation are in the candidate. The worker experiment used a verified predecessor manifest during capture and restored the pre-existing idle plugstack bytes. Repair of the idle manifest, worker-delivery regression controls, live scientific smokes and Q1/Q6/Q8 validation, and P3b overhead remain pending. A candidate that missed the first-operation gate did not proceed to those checks.

## Attempts and restoration

The first ordering attempt (16596) failed because Slurm could not execute the hook from `/run`. The two drained nodes were returned to service and completed the corrected ordering probe. The first timed attempt stopped before submitting jobs because login had 1,052,073,984 bytes free, below the 1 GiB reserve. Clearing the APT cache raised available storage to 1,198,592,000 bytes. A retry omitted the qualification UID and stopped before modifying Slurm or submitting jobs. The playbook now validates this input before staging.

The final audit matched the original `slurm.conf` SHA-256 on all 19 hosts and independently verified effective `Alloc,Contain`. All four worker operators reported restoration of their original idle hooks. No campaign trial ran. The evidence archives, timing rows, earlier admission replay, and per-host restoration hashes are retained here.
