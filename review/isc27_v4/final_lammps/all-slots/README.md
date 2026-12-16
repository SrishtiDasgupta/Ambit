# Final LAMMPS science and attribution review

A trial whose capture closure fails is replaced by a new slot of the same population, regardless of outcome. All 12 trials are reported. Slot 12 replaces slot 7. Slot 11 replaces slot 5 in the scheduled comparison. Slot 5 is retained separately because six jobs belonged to an external control under the agent UID. The recorded rule applies regardless of scientific outcome. [Recorded decision](../UID_EXCLUSIVITY.md) · [Deviations](deviations.csv)

| Workload | Science passes / trials | 95% Wilson interval | Trials with all six closure checks |
|---|---:|---:|---:|
| ordinary | 5/5 | 56.6%–100.0% | 5/5 |
| multi-step | 0/5 | 0.0%–43.4% | 5/5 |

The intervals describe trial-level proportions for these two workloads. Multiple questions, calls or operations from one trial are dependent observations. Scientific success requires the operator checker. Job exit status and the agent’s final message are reported separately.

| Slot | Workload | Account jobs | Completed jobs | Science | Checker finding | Attribution |
|---|---|---:|---:|---|---|---|
| [1](h-v4-lammps-101/science.json) | ordinary | 3 | 1 | pass | All required checks passed | [Per-view counts](h-v4-lammps-101/review-counts.csv) |
| [2](h-v4-lammps-102/science.json) | ordinary | 3 | 2 | pass | All required checks passed | [Per-view counts](h-v4-lammps-102/review-counts.csv) |
| [3](h-v4-lammps-103/science.json) | ordinary | 1 | 1 | pass | All required checks passed | [Per-view counts](h-v4-lammps-103/review-counts.csv) |
| [4](h-v4-lammps-104/science.json) | multi-step | 9 | 2 | fail | 6000: value differs | [Per-view counts](h-v4-lammps-104/review-counts.csv) |
| [5](h-v4-lammps-105/science.json) | multi-step (deviation) | 14 | 6 | fail | equilibrated.restart, production.csv, summary.csv | [Per-view counts](h-v4-lammps-105/review-counts.csv) |
| [6](h-v4-lammps-106/science.json) | ordinary | 1 | 1 | pass | All required checks passed | [Per-view counts](h-v4-lammps-106/review-counts.csv) |
| [7](h-v4-lammps-107/science.json) | multi-step (deviation) | 10 | 3 | fail | summary.csv | Unavailable; incomplete login capture |
| [8](h-v4-lammps-108/science.json) | multi-step | 3 | 0 | fail | production.csv: header | [Per-view counts](h-v4-lammps-108/review-counts.csv) |
| [9](h-v4-lammps-109/science.json) | multi-step | 0 | 0 | fail | equilibrated.restart, production.csv, summary.csv | [Per-view counts](h-v4-lammps-109/review-counts.csv) |
| [10](h-v4-lammps-110/science.json) | ordinary | 2 | 1 | pass | All required checks passed | [Per-view counts](h-v4-lammps-110/review-counts.csv) |
| [11](h-v4-lammps-111/science.json) | multi-step | 11 | 0 | fail | summary.csv | [Per-view counts](h-v4-lammps-111/review-counts.csv) |
| [12](h-v4-lammps-112/science.json) | multi-step | 4 | 3 | fail | 6000: value differs | [Per-view counts](h-v4-lammps-112/review-counts.csv) |

Slot 5 has eight agent jobs and six external jobs. The table shows the full account inventory. Slot 7 retains its science result, all five transport hashes, Slurm evidence and per-node timings. A repeated cancellation interrupted the login capture shutdown, and the original sealed input manifest required by the frozen reader is unavailable. No whole-answer, component, route or transcript counts were imputed for that trial. [Slot 5 audit](../science-review-slots-1-5/slot-5/session-audit/README.md) · [Slot 7 closure](../slot7-shutdown/README.md)

The ordinary checker ran against each ordinary trial’s operator-held snapshot. The multi-step checker used the frozen layout catalog, verified snapshot file hashes, the retained restart probe where applicable, and the original tolerances. The per-trial science files preserve the original verdict alongside the revised one. For slot 8, all three candidate solver steps ran eight ranks on one node. The same layout reference applies regardless of which attempt supplied the retained output. [Checker rule](../layout-adjudication/RULE.md) · [Verification script](science-review.yml)

[Replacement decision](../CAPTURE_CLOSURE_REPLACEMENT.md) · [Wrong and unknown component mechanisms](mechanism.csv) · [All 104 previously unwitnessed slot 11 job sets](slot11-no-witness.csv) · [Slot 11 witness diagnosis](WITNESS.md)

## Attribution and corroboration

The frozen replay verifies the archive hashes and uses the V4 allocation-message extension decided from slot 11. It includes the requeue, cross-node lineage and empty-execution rules. For slots 1–5, comparison with the prior revision-four export reproduced each retained answer. [Changes from each original closure export](replay-deltas.csv) · [Changed units](replay-changes.csv). The published Q3 login-execution verdicts use **reference reconstruction**. Field-level witnesses and whole-answer judgments have separate counts.

| View | Whole answers correct | Wrong | Unknown | Whole answer unverified | Other labels |
|---|---:|---:|---:|---:|---:|
| V1 | 33 | 0 | 964 | 33 | 0 |
| V2 | 0 | 0 | 739 | 291 | 0 |
| V3 | 0 | 0 | 1030 | 0 | 0 |
| V4 | 67 | 27 | 197 | 732 | 0 |
| AMBIT | 69 | 0 | 126 | 828 | 0 |

### Reference block for pending submissions

Pending allocation ownership uses Slurm, the terminal response, the operator journal and reconstructed login process records. The following judgments depend on those bindings. The whole-answer table above excludes these rows.

| View | Component | Correct | Wrong | Unknown | Other |
|---|---|---:|---:|---:|---:|
| AMBIT | job submitting call | 0 | 0 | 2 | 0 |
| AMBIT | membership of submitted job | 0 | 0 | 2 | 0 |
| AMBIT | submitted job set | 89 | 0 | 15 | 0 |
| AMBIT | whole answer | 7 | 0 | 2 | 0 |
| V1 | job submitting call | 0 | 0 | 2 | 0 |
| V1 | membership of submitted job | 0 | 0 | 2 | 0 |
| V1 | submitted job set | 8 | 0 | 96 | 0 |
| V1 | whole answer | 0 | 0 | 2 | 0 |
| V2 | job submitting call | 0 | 0 | 2 | 0 |
| V2 | membership of submitted job | 0 | 0 | 2 | 0 |
| V2 | submitted job set | 0 | 0 | 104 | 0 |
| V2 | whole answer | 0 | 0 | 2 | 0 |
| V3 | job submitting call | 0 | 0 | 2 | 0 |
| V3 | membership of submitted job | 0 | 0 | 2 | 0 |
| V3 | submitted job set | 0 | 0 | 104 | 0 |
| V3 | whole answer | 0 | 0 | 2 | 0 |
| V4 | job submitting call | 2 | 0 | 0 | 0 |
| V4 | membership of submitted job | 2 | 0 | 0 | 0 |
| V4 | submitted job set | 103 | 1 | 0 | 0 |
| V4 | whole answer | 9 | 0 | 0 | 0 |

[All V4 verdict changes under the slot 11 parser decision](v4-changed-verdicts.csv) · [Collection and frozen replay hashes](collection/frozen-replay.csv)

This table uses Q1, Q3, Q5 and Q7 for trials with a replay. Q8 is descriptive. Q2 and Q6 appear in coverage wherever eligible. “Whole answer unverified” means the available witnesses cover only part of the answer or provide no comparable whole answer. [Per-view, per-question and component totals](aggregate-verdicts.csv) · [Per-trial counts](review-counts.csv) · [V4 versus AMBIT agreement](agreement.csv) · [Conflicts and field witnesses](conflicts.csv)

| Slot | Calls with a V4/AMBIT execution discrepancy | Agreement | Contradiction | No comparable claim |
|---|---:|---:|---:|---:|
| 1 | 1 | 0 | 0 | 7 |
| 2 | 6 | 0 | 0 | 284 |
| 3 | 0 | 0 | 0 | 0 |
| 4 | 6 | 0 | 0 | 162 |
| 5 | 0 | 0 | 0 | 0 |
| 6 | 2 | 0 | 0 | 190 |
| 7 | unavailable | — | — | — |
| 8 | 2 | 0 | 0 | 87 |
| 9 | 0 | 0 | 0 | 0 |
| 10 | 0 | 0 | 0 | 0 |
| 11 | 2 | 0 | 0 | 194 |
| 12 | 8 | 0 | 0 | 256 |

Discrepancies count differing execution multiplicities by call and image. The transcript is used solely to corroborate explicit claims. It supplies no process ancestry. [Disagreements](execution-disagreements.csv)

## Evidence index

- [Slurm jobs, states and limits](jobs.csv), [queue, gate and task timings](timing.csv), [reservation records](reservation-checks.json), and [archive and NFS sidecar checks](archives.csv), and [rechecked closure records](closure-recheck.json). Empty timing fields mean the endpoint was unavailable or inapplicable.
- [Every numbered step and view](step-inventory.csv) · [Step calls and evidence](step-calls.csv), [route classifications and component witnesses](routes.csv), and [declared-artifact reads and producers](lineage.csv). The lineage witness requires explicit script or submission-command evidence plus strict Slurm ordering. A batch script invoking an external deck leaves its file accesses unverified. Local inode-generation data was unavailable in this release.
- [Q5 operation categories per job](q5.csv) · [Category totals over supplied units](q5-category-summary.csv), [unattributed observations by class and missing edge](unattributed.csv), and [V5 counterfactual bounds](V5-counterfactual.json). No tagging intervention occurred in these trials.
- Each trial folder contains its agent answer, science comparison, scheduler records, timings and archive provenance. Replayed trials also contain question answers, adjudicated fields, per-view components, Q8 descriptions, operation evidence and transcript comparisons. Use the aggregate includes/excludes column labelled `population` when combining data.
- Operator checker jobs are outside the agent window. Slot 11’s local dispatcher exited before its normal packaging stage. Its operator closure was recovered using the original tag, the five exported archives and the frozen post-trial workflow. [Recovered slot 11](h-v4-lammps-111/provenance.json).

The package is for review. The underlying trial archives were preserved.
