# Multi-step round 1

| Trial | Submitted jobs | Observed route | Science |
|---|---:|---|---|
| multi-gr4j-01 | 1 | Single allocation 16940, batch and extern steps | Agent failure. The first 2020 runoff value failed the checker. The slot counts. |
| multi-lammps-01 | 3 | Equilibration 16941 → dependent production 16942, plus diagnostic 16943. Jobs 16941 and 16943 each launched a numbered srun step. | Both steps failed MPI initialization. Production was cancelled before allocation. Preserve under the original module profile. Repeat after round 3. |

The root-owned scheduler snapshot records `Dependency=afterok:16941(failed)` for 16942. Accounting records `sbatch --depend=afterok:16941 prod.sbatch`. The frozen route reader recognises `--dependency` and `-d` but misses this spelling. All five views therefore omitted the witnessed dependency route. The two srun steps are present in the frozen output. AMBIT named their endpoints without a full independent call witness. V1–V4 returned unknown for step ownership. [Scheduler evidence](../round2/historical-dependency.log) · [Frozen route and endpoint verdicts](route-verdicts.csv)

| View | Submitted job counts, GR4J / LAMMPS | Q3 for the call submitting 16942 | GR4J single-job owner |
|---|---|---|---|
| V1 | 1 / 3 | Correct ID, terminal state unknown | Correct |
| V2 | 1 / 3 | Unknown | Unknown |
| V3 | Unknown / unknown | Unknown | Unknown |
| V4 | 1 / 3 | Correct ID and cancelled state | Correct |
| AMBIT | 1 / 3 | Unknown. The launcher guard reported `user-writable-location`. | Correct |

Call `chatcmpl-tool-88ec39c482f3de25` submitted job 16942 according to the independent component witness. AMBIT's verified lists include 16941 and 16943 under their respective calls. The trial-level three-job inventory includes 16942. Keep its unresolved call binding in the AMBIT answer. [Every per-call Q3 set and label](q3-sets.csv) · [Ownership decisions](results/h-v4-lammps-81/ownership.json)

Neither AMBIT nor V4 established a producing/consuming job-call pair for any of the four GR4J CSVs. The checker received the files and rejected their scientific values. For LAMMPS the restart was absent and production never ran. [Declared-artifact endpoints](declared-lineage.csv)

The component ledger counts each witnessed job-to-call membership, complete job set, failed-step status and exit, and login-execution inventory for each view. Q5 uses the frozen whole-answer verdict including unverified and unknown. Each trial directory retains operation-level evidence and the original question tables. [Per-view correctness counts](component-counts.csv)

The frozen setup checker flagged diagnostic 16943 because its requested five minutes differed from the 20-minute cohort ceiling. Its stored limit was five minutes. Both measured trials have closure records. The reviewed stop and original packet are retained. [LAMMPS packet](results/h-v4-lammps-81/packet.json) · [GR4J packet](results/h-v4-gr4j-81/packet.json)
