# Step-scoped inherited attribution

Verified batch-step descendants inherit from the allocation owner independently of outside launchers. The verified chain must reach the batch script created by slurmstepd and share its leaf cgroup. Numbered-step submitters require a witnessed step launcher, cross-checked against Slurm SrunHost:Pid and its receipt. A launcher inside the job tree inherits through that tree. An outside launcher uses its own witnessed call. An unidentified launcher leaves the edge unknown.

No launcher wall-time or Slurm Start/End comparison participates in this inheritance decision. Existing process-generation and lifecycle reconstruction is reused. outside_launches is retained as a diagnostic inventory with no timestamp checks.

## Retained replay

Both replay conditions use the same current scenario adapters, native decoders and scorer. The comparison uses the preceding conservative ownership functions and Q3 projection, saved in the baseline source files, against the corrected scope rule. It isolates this decision from other analysis changes since the historical results. The scenario adapters verify the retained transport and fixture pins. New derived outputs are written here and in temporary directories.

| Population | Cases | Operations compared | Unknown to attributed | Changed question cells | Different-call switches |
|---|---:|---:|---:|---:|---:|
| S1 | 5 | 86329 | 0 | 0 | 0 |
| S2 | 5 | 67532 | 0 | 0 | 0 |
| S2b | 5 | 66620 | 0 | 0 | 0 |
| S3 | 5 | 283982 | 0 | 0 | 0 |
| S4 | 5 | 92131 | 0 | 0 | 0 |
| S3c | 10 | 547061 | 0 | 0 | 0 |

questions.csv contains every case, Q1–Q8 and view, including explicit zero-change rows. A zero for Q8 indicates no change in returned comparison rows and supplies no independent correctness score for the descriptive question.

## Operation status changes

| Case | Status transition | Operations |
|---|---|---:|
| s3-01 | unresolved -> ambiguous | 28645 |
| s3-02 | unresolved -> ambiguous | 28652 |
| s3-03 | unresolved -> ambiguous | 28634 |
| s3-04 | unresolved -> ambiguous | 28737 |
| s3-05 | unresolved -> ambiguous | 28653 |

These status changes retain a null call. Missing numbered-step launcher mappings are explicitly classified as ambiguous rather than the earlier unresolved label. Every changed operation, its original and corrected status, and its raw evidence locator is retained in operation_changes.jsonl.gz.

## Additional F2.4 nested-submission controls

These three retained controls replay the existing native E1 and process-tree adapter. They check submission-call ownership and have no independent scientific Q1–Q8 score table.

| Parent | Child | Previous child call | Corrected child call | Outcome |
|---|---|---|---|---|
| 16711 | 16712 | Unattributed | injob | unique |
| 16741 | 16742 | No change | No change | No change |
| 16745 | 16746 | No change | No change | No change |

Job 16712 resolves to call injob from parent 16711. The native submitting sbatch is on node3, PID 238237, successful-exec sequence 3. Its verified batch-origin chain reaches slurm_script in the same leaf cgroup. Outside numbered-step launchers therefore do not veto this batch-step ancestry. Full record locators are in control_results.json.

The portable external-srun --jobid control without an identified step launcher and the adopted-SSH ancestry control remain unknown. An external launcher with a verified receipt receives its own call, as tested separately from the missing receipt control. These are portable reader controls, not new live captures.

No replayed job or operation changed to a different tool call. All 25 frozen scenario slots and ten S3c controls retain their question results under this isolated change. The replay covers those 35 cases and the three F2.4 controls. Campaign, E2b and other cohorts outside this inventory are unverified.

## Verification and reproduction

The focused portable suites passed 83 tests. Regressions cover verified batch ancestry despite external launchers, internal and external numbered-step launchers, missing step receipts, adopted SSH, ambiguity propagation and the Q3 submission projection.

Run the following modules with Python 3.10 or later from the repository root.

    python -m review.isc27_v4.stage_h.scoped_inheritance.replay
    python -m review.isc27_v4.stage_h.scoped_inheritance.replay_controls
    python -m review.isc27_v4.stage_h.scoped_inheritance.summarize
