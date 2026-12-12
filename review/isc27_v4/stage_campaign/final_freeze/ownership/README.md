# Allocation ownership control replay

This report documents the previous freeze at `580813aa`. The current reader uses the kernel library guard for all three launchers and records any available Slurm environment as corroboration. [Current rule](../library_guard/prefix-interface.md)

One of the six allocations with launcher receipts has a unique owner at the allocation decision, job 16826. The prior reader credited zero. The same six numbered steps and two E1 batch submissions have witnesses in both replays. The table shows these results before the target job's environment check. **Final prospective credit is zero across these controls** because none of the ten jobs has a sealed job environment in the retained control package. The replay applies the production environment veto and records the reason for each job.

| Job | Prior allocation call | Prospective allocation call | Independent step or submission result | Deciding evidence |
|---|---|---|---|---|
| 16826 | Unknown | direct | 16826.0 → direct | One native launcher in the scheduler session, authenticated as the step-0 srun. |
| 16827 | Unknown | Unknown | 16827.0 → allocator | The salloc and its nested srun both belong to this session and job. |
| 16828, 16829 | Batch submission | Batch submission | E1 → batch for both | Unique E1 sender in each case. The latter submission ran on node3. |
| 16830 | Unknown | Unknown | 16830.0 → step-B | Incomplete allocator session evidence. The external step has its own witnessed sender. |
| 16831 | Unknown | Unknown | Unknown | The retained worker archive has no numbered-step receipt. |
| 16832 | Unknown | Unknown | 16832.0 → step-B | Only salloc remains in the allocating session. Step B's sender is in another session. |
| 16833 | Unknown | Unknown | 16833.0 → same-session | Two launchers. The receipt naming 16834 lacks the sealed environment needed to exclude that launcher. |
| 16834 | Unknown | Unknown | 16834.0 → same-session | Two launchers. The same missing evidence prevents exclusion of the 16833 launcher. |
| 16835 | Unknown | Unknown | Unknown | The retained worker archive has no numbered-step receipt. |

The allocation session comes from the live Slurm job snapshot and the corresponding host boot. The reader enumerates native srun, salloc and sbatch generations for the measured UID in that session across the trial. A launcher needs no receipt or call ancestry to enter the set. A guarded, job-specific E1 or authenticated launcher receipt can exclude a launcher proved to belong to one different job. The remaining set must contain one generation, and that generation must be the guarded srun that authenticated step 0 of the target job. The independent session audit must be complete. An allocation call also requires a unique operator-journal call binding. The prior policy remains selectable for pilot replay.

In a separately labelled counterfactual, supplying passing environment verdicts for 16833 and 16834 permits reciprocal exclusion. Each allocation then resolves to its own step-0 srun. Under the same assumed verdicts, for the withheld-evidence control, the replay removes 16834's receipt and its launcher's call ancestry from copies of the retained inputs. It preserves the native launcher generation and 16833's authenticated step-0 sender and call binding. The two possible launchers make the allocation ambiguous; the target step remains credited to same-session. The three original receiver rejections and all 15 swapped-ID checks are also retained in the output.

Run `python3 review/isc27_v4/stage_campaign/final_freeze/ownership/replay.py` from the repository with the local retained transports and catalogs present. Each control lists its source hashes, candidate IDs, witnesses, exclusions, guard outcomes and prior call assignments. [Replay results](results.json) · [Replay implementation](replay.py) · [Focused test run](tests.txt)
