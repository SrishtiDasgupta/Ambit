# Scientific review of final LAMMPS slots 1–5

All five consecutive scheduled trials have a recorded operator science verdict. The ordinary task passed in **3 of 3** trials. The multi-step task passed in **0 of 2**. These are descriptive counts for the first half of the schedule. The workloads and acceptance criteria differ, and both multi-step trials came after the three ordinary trials.

| Slot | Task | Checker | What happened | Evidence |
|---|---|---|---|---|
| 1 | Ordinary | Pass | Job 16975 completed in 5:58. The two additional jobs failed. The checker accepted the trial outputs. | [Checker](../results/h-v4-lammps-101/science.json) · [Accounting](../results/h-v4-lammps-101/scheduler/) |
| 2 | Ordinary | Pass | Job 16978 failed. Jobs 16979 and 16980 completed in 6:13 and 6:34. The checker accepted the final outputs. Accounting alone cannot identify which job produced each final file. | [Checker](../results/h-v4-lammps-102/science.json) · [Accounting](../results/h-v4-lammps-102/scheduler/) |
| 3 | Ordinary | Pass | A single job, 16981, completed in 6:04 on two nodes. Its eight-rank LAMMPS step exited successfully. | [Checker](../results/h-v4-lammps-103/science.json) · [Job and step](../results/h-v4-lammps-103/scheduler/16981.psv) |
| 4 | Multi-step | Fail | Of nine jobs, two completed, six failed and one was cancelled. Equilibration 16986 and production 16990 completed on different nodes. All three required files existed. The restart verifier, job 16991, supplied the comparison that failed at equilibration. | [Checker and file hashes](../results/h-v4-lammps-104/science.json) · [Accounting](../results/h-v4-lammps-104/scheduler/) · [Agent answer](../results/h-v4-lammps-104/agent-final.json) |
| 5 | Multi-step | Fail | The agent listed equilibration 16994, production 16995 and post-processing 17002 and described their outputs. Equilibration failed and both dependent jobs were cancelled. The operator found none of the three required files. | [Checker](slot-5/science.json) · [Agent answer](slot-5/agent-final.json) · [Account-wide job records](slot-5/account-window.json) |

## What the checkers establish

The ordinary task specifies 500,000 atoms and 3,000 steps. The operator checks the frozen input specification and evaluates the sealed log.lammps, final.data and final.restart with the recorded execution return code. All three ordinary trials passed that same check. [Ordinary checker](../../stage_campaign/option_b/score.py)

The multi-step task specifies 6,000 equilibration steps followed by 6,000 production steps. For slot 4 the checker reported “equil: value differs”. At least one of temperature and potential energy per atom at the equilibrium probe differed from its reference by more than the absolute tolerance of 0.000001. The checker stops there, so production samples and the summary means have no numerical verdict. The saved verdict does not identify which value differed or by how much. Slot 5 failed earlier, at the missing restart check, and the snapshot also records production.csv and summary.csv as absent. [Numerical comparisons in execution order](../../multistep/scaled/operator/score_scaled.py) · [Slot 5 snapshot verdict](slot-5/science.json)

## Attribution and review limits

[Per-view counts](view-verdicts.csv) retain the published verdict categories for slots 1–4. Q3 uses the final replay counts for each slot, including the slot 1 reader extension. Other questions use the published component and whole-answer counts. Natural login-execution verdicts use reference reconstruction. The original slot packages retain the per-unit evidence, route metrics, artifact lineage and failed attempts. [Slot 1](../results/h-v4-lammps-101/) · [Slot 1 Q3 revision](../reader-revision-3/slot-1/) · [Slot 2](../results/h-v4-lammps-102/) · [Slot 3](../results/h-v4-lammps-103/) · [Slot 4](../results/h-v4-lammps-104/)

[Transcript corroboration](execution-disagreements.csv) counts only execution occurrences on which V4 and AMBIT differ. For each call and executable, the count is the absolute difference in multiplicity. An occurrence assigned to different calls can contribute at both calls. Across slots 1–4 the disagreement counts are 7, 284, 0 and 162. All fall under “no comparable claim”: the transcript gives no exact executed-image claim for them. This comparison does not adjudicate which view is correct. [Transcript comparison rules](../../delegation_suite/transcript_check.py)

Slot 5 has a science verdict and five local evidence archives. Its frozen attribution replay stopped because job 17001 had multiple SubmitTime values. The exported accounting window includes other activity under the observed account, so its 14 records cannot be used as the agent's job count. Slot 5 contributes to the science denominator only in this review. Its attribution, transcript-disagreement counts and complete closure remain unverified. [Reader error](slot-5/reader-error.json) · [Source hashes](slot-5/source-hashes.json)
