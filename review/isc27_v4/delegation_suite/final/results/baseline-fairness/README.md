# Baseline fairness qualification

Decision based on qualification. One A-only block had already been collected under the earlier adapters. It is preserved separately and excluded from the five newly dispatched repetitions. No complete measured repetition preceded this decision.

Both arms passed the original closure, acknowledgement, expected-cause and parity checks. All 42 AMBIT records (21 per arm), including answers, reasons and evidence references, were identical to the predecessor. No qualification jobs were submitted for this replay.

V1 and V4 recognize an unambiguous parsable ID from a terminal command invoking sbatch with the option. A repeated ID in an echo does not invalidate the original call. All ten headline LAMMPS login archives matched their published hashes. Replaying the additional transcript rule yielded zero new claims and zero changed verdicts. This is a differential replay of the changed rule.

V5-comment originally read only the empty post-completion sacct Comment. The saved Slurm scontrol job record has the effective Comment. The new exporter projects just the allocation ID and tag from the scheduler fields before tag scoring. Worker archives transport the verbatim scheduler snapshots. No AMBIT attribution, process tree, native print or launcher receipt enters the tag projection. A cancelled allocation without a snapshot has only its accounting field. See scheduler-comments for standalone tag predictions. The matrix reports the defined V4-plus-tag answers.

Both file baselines now receive ordinary job-scoped successful worker opens regardless of rank, emulated from the raw worker file stream. The former rank filter omitted the Python batch actors. V4 uses pathname and open order, with synchronized time bounds or disjoint scheduler intervals across nodes. V2 uses scheduler intervals across nodes. On replacement both equate the old and new paths; both detect fallback from the successful cache read. The original failed open is outside this successful-open projection.

For tagged pending_srun_cancelled, the background launch returned only a session ID and PID. Slurm printed the queue message into pending.err. The cancelling call read the ID internally and returned no output. V4 credited no job to the launch call and reported an empty set; the scripted truth includes cancelled job 17125.

## Tagged qualification matrix

C = correct, W = wrong, U = unknown, NA = structurally inapplicable, — = outside the scheduled comparison. The CSV includes before and after results for both arms.

| Unit | V1 | V2 | V3 | V4 | AMBIT | V5-env | V5-comment | host/time |
|---|---|---|---|---|---|---|---|---|
| direct_sbatch/allocation_creator | C | NA | NA | C | C | C | C | — |
| in_job_sbatch_batch/child_creator | U | NA | NA | U | C | C | U | — |
| in_job_sbatch_numbered/child_creator | U | NA | NA | U | C | C | U | — |
| dependency_separate_submitter/postprocessor_creator | C | NA | NA | C | C | C | C | — |
| env_i/allocation_creator | C | NA | NA | C | C | C | C | — |
| spoofed_print/submitted_job_set | U | NA | U | C | C | C | C | — |
| direct_srun/allocation_creator | U | NA | NA | U | C | U | C | — |
| direct_srun/step_launcher | U | NA | NA | U | C | C | U | — |
| salloc_then_srun/allocation_creator | U | NA | NA | U | C | U | C | — |
| salloc_then_srun/step_launcher | U | NA | NA | U | C | C | U | — |
| external_srun/allocation_creator | U | NA | NA | U | C | U | C | — |
| external_srun/step_launcher | U | NA | NA | U | C | C | U | — |
| colocated_jobs/child_creator | U | NA | NA | U | C | C | U | U |
| after_return/late_exec_owner | NA | NA | W | W | C | — | — | — |
| shared_file/producer_consumer_pair | NA | C | NA | C | C | — | — | — |
| shared_path_replaced/same_object_verdict | NA | W | NA | W | C | — | — | — |
| failed_open_and_cache/substitute_input | NA | C | NA | C | C | — | — | — |
| missing_receipt/actual_creator | U | NA | NA | U | U | U | C | — |
| forged_receipt/false_edge_present | NA | NA | NA | NA | C | NA | NA | — |
| pending_srun_cancelled/submitted_job_set | U | NA | U | W | U | W | W | — |
| foreign_submitter/allocation_creator | U | NA | NA | U | U | U | U | — |
