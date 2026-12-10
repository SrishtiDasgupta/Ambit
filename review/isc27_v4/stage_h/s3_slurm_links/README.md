# Completed-job accounting and S3 attribution

The [FlexCluster Ansible query](accounting.yml) captured four [verbatim stdout values](accounting.json) from white-lion-login. To display the completed-job row, run `jq -r '.[2]' accounting.json`. Slurm 25.05.3 reports a completed job and a populated SubmitLine containing `--dependency=afterok:15618`. Its format inventory omits Dependency, AllocNode and AllocSid. Its job JSON exposes the allocated node count (4) and worker list (white-lion-node[1-4]). Neither the format inventory nor the job JSON supplies the originating host/session pair.

The frozen S3 Q3 reader uses none of Dependency, SubmitLine or AllocNode:Sid to answer for V2 or V4. It emits unknown for the whole controller-submit unit in both views. The V2 extern-step projection retains job, step, state, exit and nodes. The AMBIT branch uses native submission and scheduler evidence. Thus the original V4 result cannot establish that completed-job accounting lacks the dependency argument. [Frozen reader](../../../../src/ambit/isc_scope_s3_review.py)

For step 15618.1 the parent-scope node1 successful-exec stream records the one-task `srun` at line 56, PID 873883, cgroup 180634. Its arguments launch `chain.py nested` on node1 and match the last exec in the retained parent batch script. The rank entry and process lineage place the nested sbatch at rank 0 of 15618.1. The controller received 15618. Under the witnessed in-allocation launcher rule, the step belongs to that submitting tool call. [Retained case](../s3_example.md)

The child job binding uses the native sbatch exec and its first write of 15619 inside the admitted parent scope. It needs no step-to-tool-call assignment. The historical Q3 scorer additionally checks the submitter's rank interval before marking the entire chain correct. [Admission decisions](../../stage_f2/s3_admission.json) · [Q3 check](../../../../src/ambit/isc_scope_s3_review.py#L124)

## Prospective S3b scoring

The generous V4 variant follows an explicit `--dependency=afterok:<job>` in the dependent job's SubmitLine to the named job's tool call. Direct returned job IDs retain precedence. Reproduce the historical comparison with `python3 rescore.py` from this directory. The [completed-job records](frozen_submit_lines.psv) cover every job in the frozen Q3 units.

| Frozen scenario | Frozen V4 Q3 | V4 with the SubmitLine rule |
|---|---|---|
| S1, S2, S2b | No Q3 unit defined | No Q3 unit defined |
| S3, slots 01–05 | 5 unknown | 5 correct |
| S4, slots 01–05 | 5 wrong | 5 wrong |

Each S3 continuation named the returned parent job in its submission arguments. Each S4 job had a direct returned ID and no afterok argument. Its download attribution therefore received the original score.

Use five assigned runs and two job-level Q3 units per run. Preserve returned job IDs for both calls, completed-job accounting, in-job submission evidence and the independent fixed-controller records. For frozen V4 apply J1 to each job. For V4+dep first honor an unambiguous returned ID. For an unmatched job use a unique predecessor from Dependency or the submitted afterok argument and assign the predecessor's submitting call. Conflicting evidence or an unresolved predecessor gives unknown. Record the evidence used for every answer. A dependency can join two jobs with different submitting calls, so also report what the dependency alone predicts for each job. For AMBIT replay the two controller submissions and the native continuation submission against the sealed evidence. Score every answer against the fixed controller and retain failures or missing evidence for each assigned run.
