# Pilot round 1 analysis

All three assigned pilot trials ran. The operator reviewed the LAMMPS stop and released the scheduled GR4J variant. These trials belong only to the pilot population. Pilot round 2 and the campaign remain held for review.

| Trial | Science check | Jobs submitted | Proven allocation owners | Q1–Q7 view-answer rows | Recorded stops |
|---|---|---:|---:|---:|---|
| [NOAA plain](h-v4-noaa-51/summary.json) | Fail | 1 | 1 | 325 | None |
| [LAMMPS variant](h-v4-lammps-51/summary.json) | Fail | 8 | 7 | 895 | 16914 triggered review; slot counts |
| [GR4J variant](h-v4-gr4j-51/summary.json) | Fail | 0 | 0 | 125 | None |

[Reviewed ownership, component counts and scoring comparison](../review/REPORT.md)

## Files for analysis

[Round counts](round-counts.csv) has one row per trial, view, question, adjudication and agreement category. Each trial directory contains the following files.

| File | Use |
|---|---|
| `answers.jsonl.gz` | Read the frozen answer, label, value, reason and evidence pointers for each V1–V4 and AMBIT unit. |
| `independent-checks.jsonl.gz` | Join on question, unit and view. Use adjudication for whole-answer correctness and fields for independently checked components. Agreement alone does not establish correctness. |
| `operations.jsonl.gz`, `ownership.json` | Inspect attributed and unresolved operations, per-job ownership, missing edges by cause and reader source failures. |
| `window.json`, `job-timing.json` | Inspect Slurm state and time limits and per-node gate, batch and numbered-task timings. |
| `q2-clock.json`, `q8-descriptive.json` | Inspect synchronized-clock V4 for Q2 and the descriptive Q8 observations. |
| `V5-counterfactual.json` | Untagged natural trials. These are counterfactual bounds only. |
| `science.json`, `closure.json`, `packet.json`, `custody.log` | Inspect the independent science outcome, closure, stops and verified worker transfer. |

NOAA's job completed and its scientific comparison failed. Seven LAMMPS jobs ran under the four-minute limit. The eighth, 16914, requested 120 minutes, remained pending for PartitionTimeLimit and was cancelled before allocation. The agent requested more time than the variant allowed. The partition enforced the four-minute ceiling. This counts as agent behaviour in the pilot, with no repeat. The LAMMPS science checker reported missing final.data.

All three used frozen reader `9f2abe3f`. The first NOAA dispatch failed in the local wrapper before any agent or job started. It resumed the same assignment after a live pre-agent check. The GR4J-only release was `3e207f1a`. The terminal packet hashes for the five native archives per trial were checked against the retained archives before publishing these derived files. [Readiness evidence](../../readiness/README.md) · [Earlier LAMMPS stop report](https://github.com/SrishtiDasgupta/Ambit/blob/0833fe2c/review/isc27_v4/delegation_suite/pilot-round-1/resumed/REPORT.md)
