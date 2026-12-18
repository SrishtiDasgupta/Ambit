# Source removal and loss tests

Use the deployed reader pinned by delegation_suite/final/submitline-pins.json. The process imports the pinned base and overlay in the suite decoder's order. Each replay operates in an analysis-only Python context. The source transports, manifests, operator journal, suite fixture and actor truth remain intact. Evaluate all actor-witnessed units in the five A–E and G repetitions. The intact replay must reproduce the published answer and verdict at every coordinate.

| Variant | Intervention |
|---|---|
| E1 | Remove sbatch stdout records from the decoded successful-exec stream for both normalizer ownership and launcher-generation reconstruction. |
| srun | Remove launcher-identified srun receipts before scheduler/launcher matching. Rejected messages sent by a foreign process have no authenticated launcher type and remain receiver rejection evidence. |
| salloc | Remove launcher-identified salloc filter receipts at the same boundary. |
| NFS | Return no native handle join for open ordinals. |
| executors | Omit executor events when the verified operator journal is projected. Dispatch and return records remain. |
| handover | Disable the ProcessGroups handover repair in both operation ancestry and launcher reconstruction. This masks the thread-group inference; independent evidence in worker task placement remains available. |
| inheritance | Keep directly authenticated login creators; suppress propagation from a compute-side submitter or launcher. |
| guard | Remove the launcher-open guard decision for E1 and receiver paths. Keep proof-of-exec, scheduler and uniqueness checks. |
| time-guess | Replace compute-side propagation with a call window containing the calibrated submitter exec. Ambiguous or absent windows yield unknown. |

The operation-loss tests run separately on sealed A and B captures from repetition 1. They drop exactly one serialized record from an in-memory copy after validating the original archive. The terminal count is retained: a truncated record stream can therefore invalidate more than a single edge. The ring test sets the process terminal reservation-failure count to one and increments its kernel-observed count to preserve the recorder's counter identity. The receiver test removes one accepted receipt for the direct srun allocation. Whole-job and single-task scope membership are comparison bounds; the ring counter by itself cannot name a lost operation.

The handover repair in WorkerTree also checks membership of the process event sequence in ProcessGroups.handovers. Disabling the group repair removes that prerequisite for a worker-side handover. This is a semantic reader ablation; it does not change any original kernel event.

For the scheduled loss tests the raw stdout and process terminal counts are deliberately left as recorded when the selected record is removed. Reconstructing new healthy counts would model an undetectable omission and would conceal the response of the frozen decoder to an inconsistent stream. Both absent records and still-present operations that lose their credited call are enumerated. Unknown scope and absence of independent truth for arbitrary helper operations remain separate from witnessed wrong answers.

The inheritance mask applies at both launcher_tree_owners and printed_submissions. The latter reconstructs Q3 receipt-backed sets from native prints a second time and, for batch submitters, consults ownership of the parent job directly. The first-pass experimental files remain in the original result bundle; the separately hashed projection bundle supersedes the two incomplete inheritance interventions.

Under the missing-executors intervention, every pending-srun unit changed from unknown to the wrong empty set. Incomplete-submission handling collects candidate calls from executor_calls and the credited call. Once those links vanish, the pending job no longer vetoes the empty-set rule. That rule sees a closed window, no owned process and an empty executor list. The result is a false negative even though Slurm and the actor ledger retain the submitted job.
