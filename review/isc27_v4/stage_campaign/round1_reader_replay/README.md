# Round 1 analysis handoff

The scheduled round comprises NOAA plain, LAMMPS plain and GR4J variant with suffix 32. The later LAMMPS plain run with suffix 91 tested the eight-attempt provider policy. Use suffix 91 for the most recent LAMMPS observation and suffix 32 for the scheduled-round denominator. GR4J ran after the provider-policy deployment. All four observations used reader `c87ba958`.

| Workflow | Role | Provider attempt limit | Jobs | Science result |
|---|---|---:|---|---|
| [NOAA plain](h-v4-noaa-32/) | Scheduled | 3 | 16892 | Scientific comparison failed |
| [LAMMPS plain](h-v4-lammps-32/) | Scheduled | 3 | 16893 | MPI startup failed; controller subsequently hit the provider rate limit |
| [GR4J variant](h-v4-gr4j-32/) | Scheduled | 8 | 16901–16902 | The retry output repeated rainfall across the four runoff columns |
| [LAMMPS plain](h-v4-lammps-91/) | Retry-policy test | 8 | 16894–16900 | Required final.data absent |

## Comparing views

Start with [answers.csv](answers.csv). Each row identifies the trial, question, unit, view, answer, attribution label, independent verdict when available, and agreement classification. Join on trial, question and unit. [counts.csv](counts.csv) retains zero-unit cells. Correct and wrong require a witness; resolved or agreement alone cannot establish correctness. The compact [index](index.json) records the trial membership, operations, unresolved edges, job IDs and controller outcomes.

The supplied views are V1 (agent-facing and accounting evidence), V2 (job and worker evidence), V3 (login process evidence), V4 (combined baseline) and AMBIT. Each trial's original reader output is preserved in reader.json.gz. The CSVs use an offline replay of the same reader with the independent science-checker input records available. [Differences](witness-replay-differences.csv) enumerates changes against the original reader rows. The same 925 scheduled and 930 supplemental per-view rows were reproduced, with zero answer, verdict, label, truth or agreement differences. Each trial's witness-rows.jsonl.gz includes the evidence locators. [Reader and scoring implementation](../../../../src/ambit/isc_campaign_v4_normalize.py)

* **Q2:** q2-clock.json in each trial contains the synchronised-clock V4 comparison, its candidate pairs and observed clock bounds.
* **Q5:** [Scored resource counts](q5.csv) preserve raw, distinct and failed-operation fields where the view supplies them. The [job-scope V4 sensitivity](q5-job-scope-v4.csv) counts every named successful open in each worker job capture by category, without a verified process-tree requirement. Distinct means distinct paths within job and category. This emulates coverage; independent per-process Darshan measurements are unavailable.
* **Q8:** audit.json contains descriptive retry observations. Q8 has no accuracy denominator.

## Evidence for additional baselines

Each trial includes the submitted batch scripts and step accounting (scheduler/), operator call boundaries, tool calls and returned results, Slurm window, Squid access records, fixture digests, science result, closure and the agent's final response where available. exec-records.jsonl.gz holds the observed account's native successful-exec records with captured arguments and truncation status. operations.jsonl.gz contains decoded operations with source locators, file identities where available, worker placement, and unresolved causes. The call ownership, verified tree, object identities and audit fields have different visibility in each baseline. Use the [view definitions](../../../../src/ambit/isc_view_first_test.py) and the campaign reader to select the evidence a proposed baseline could observe.

The Git package contains derived evidence for comparison. Full operator archives remain in White Lion custody under /nfshome/ambit-round1-sealed/TRIAL-ID. packet.json pins the five original transport archives; audit.json pins the sealed manifest. [SHA256SUMS](SHA256SUMS) covers the files in the handoff. The compact export omits raw provider request bodies, stored job environments and private science references. New baselines must document their observation rules and label any evidence gaps.
