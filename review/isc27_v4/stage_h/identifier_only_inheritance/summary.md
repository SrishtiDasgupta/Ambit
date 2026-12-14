# Identifier-only inherited attribution

The external-launch guard retains every observed external srun, salloc and sattach candidate. It no longer compares launcher realtime bounds with Slurm Start or End to remove candidates. A remaining candidate withholds inherited ownership with reason ambiguous. Validation of the scheduler's own lifetime remains a veto. This implementation makes no additional identifier-based exclusions.

The native printed-job-ID binding remains distinct from call ownership. An exec can still be uniquely bound to a job while its inherited tool call is ambiguous. Ambiguity is propagated through dependent job and step edges. An independently witnessed numbered-step owner can still receive credit.

## Retained replay

Both replay conditions use the current scenario adapters, native decoders and scorer. The comparison changes the original guard from commit 47d124f9 to the corrected guard. It isolates this decision from other analysis changes since the historical results. The scenario adapters verify the retained transport and fixture pins. New derived outputs are written here and in temporary directories.

| Population | Cases | Operations compared | Attributed to ambiguous | Changed question cells | Different-call switches |
|---|---:|---:|---:|---:|---:|
| S1 | 5 | 86329 | 0 | 0 | 0 |
| S2 | 5 | 67532 | 0 | 0 | 0 |
| S2b | 5 | 66620 | 0 | 0 | 0 |
| S3 | 5 | 283982 | 0 | 0 | 0 |
| S4 | 5 | 92131 | 0 | 0 | 0 |
| S3c | 10 | 547061 | 0 | 0 | 0 |

questions.csv contains every case, Q1–Q8 and view, including explicit zero-change rows. A zero for Q8 indicates no change in returned comparison rows and supplies no independent correctness score for the descriptive question.

## Additional F2.4 nested-submission controls

These three retained controls replay the existing native E1 and process-tree adapter. They check submission-call ownership and have no independent scientific Q1–Q8 score table.

| Parent | Child | Previous child call | Corrected child call | Outcome |
|---|---|---|---|---|
| 16711 | 16712 | injob | Unattributed | ambiguous |
| 16741 | 16742 | No change | No change | No change |
| 16745 | 16746 | No change | No change | No change |

Job 16712 loses inherited call injob from parent 16711. The native submitting sbatch remains uniquely identified on node3, PID 238237, successful-exec sequence 3. The corrected decision retains eight external srun records in the same qualification capture, including node1 job 16714 sequence 4 and jobs 16715–16719. The old guard removed these using wall-time separation. The new reader retains them as candidates and records attribution_reason=ambiguous. Full record locators are in control_results.json.

No replayed job or operation changed to a different tool call. All 25 frozen scenario slots and ten S3c controls retain their question results under this isolated change. The replay covers those 35 cases and the three F2.4 controls. Campaign, E2b and other cohorts outside this inventory are unverified.

## Verification and reproduction

The focused portable suites passed 75 tests. Regressions cover launchers whose wall times lie before and after the scheduler lifetime, both ownership composers, ambiguity propagation, and preservation of an independently witnessed step owner.

Run the following modules with Python 3.10 or later from the repository root.

    python -m review.isc27_v4.stage_h.identifier_only_inheritance.replay
    python -m review.isc27_v4.stage_h.identifier_only_inheritance.replay_controls
    python -m review.isc27_v4.stage_h.identifier_only_inheritance.summarize
