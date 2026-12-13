# Offline partial-answer replay

The comparison uses the previous witness-scored reader and the revised reader on identical sealed inputs. All 17 trials retained identical operation counts, attribution classes and recorded source gaps. Current covers the three trials ending in 21. Pilot covers the other 14 trials.

| Population | View | Before correct / wrong / unknown | After correct / wrong / unknown |
|---|---|---:|---:|
| current | AMBIT | 91 / 1 / 51 | 91 / 0 / 52 |
| current | V1 | 7 / 0 / 221 | 7 / 0 / 221 |
| current | V2 | 0 / 0 / 148 | 0 / 0 / 148 |
| current | V3 | 0 / 0 / 228 | 0 / 0 / 228 |
| current | V4 | 74 / 2 / 72 | 74 / 2 / 72 |
| pilot | AMBIT | 397 / 3 / 231 | 391 / 0 / 240 |
| pilot | V1 | 26 / 0 / 915 | 26 / 0 / 915 |
| pilot | V2 | 0 / 0 / 666 | 0 / 0 / 666 |
| pilot | V3 | 0 / 0 / 943 | 0 / 0 / 943 |
| pilot | V4 | 356 / 14 / 294 | 356 / 14 / 294 |

The score table includes resolved or declared answers without independent truth and ineligible units separately. They do not enter the three columns above. A resolved job-level inventory counts operations whose job is established even if their launching call is unknown. An operation with uncertain job membership makes the affected inventory or category partial.

For Q3 a candidate needs an observed Slurm launcher. The reader uses the observed account and the scheduler host/session where available. If no compatible session can be excluded from scheduler evidence, every observed launcher call consistent with the available fields remains a candidate. This can affect more than one call. An in-job launcher can contribute a candidate call through its proven parent tree. No ownership is granted by this check. Q1 retains identified objects and Q5 retains the counts supported by verified members. A partial count is a lower bound.

For 16877 the partial answer contains no proven submissions, lists 16877 as possible and preserves the observed login executions. The independent evidence still identifies the actual submitter. The switch from wrong to unknown changes the completeness claim; it does not recover the AMBIT ownership edge.

[Diagnosis and individual launcher records](DIAGNOSIS.md) · [Per-view and per-question counts with every outcome](scores.csv) · [Individual partial answers](partial-answers.jsonl) · [Tests](tests.log)

The exact reader used for this replay is the [previously frozen archive](../offline_witness_reader/SHA256SUMS) with the four source modules and replay driver named in [the delta digest manifest](reader-delta.sha256).

### Units whose completeness is unknown

| Trial | AMBIT Q3 calls | AMBIT Q1 inventories | AMBIT Q5 categories |
|---|---:|---:|---:|
| h-v4-gr4j-01 | 0 | 0 | 0 |
| h-v4-gr4j-02 | 0 | 0 | 0 |
| h-v4-gr4j-03 | 0 | 0 | 0 |
| h-v4-gr4j-11 | 0 | 0 | 0 |
| h-v4-gr4j-21 | 1 | 0 | 0 |
| h-v4-lammps-01 | 0 | 0 | 0 |
| h-v4-lammps-02 | 0 | 0 | 0 |
| h-v4-lammps-03 | 0 | 0 | 0 |
| h-v4-lammps-04 | 9 | 0 | 0 |
| h-v4-lammps-11 | 0 | 0 | 0 |
| h-v4-lammps-21 | 0 | 0 | 0 |
| h-v4-noaa-01 | 0 | 0 | 0 |
| h-v4-noaa-02 | 0 | 0 | 0 |
| h-v4-noaa-03 | 0 | 0 | 0 |
| h-v4-noaa-04 | 0 | 0 | 0 |
| h-v4-noaa-11 | 0 | 0 | 0 |
| h-v4-noaa-21 | 0 | 0 | 0 |

This table counts explicit partial answers. Unknowns with no answerable evidence are additional.

All nine pilot label changes occurred in LAMMPS trial 04. Three previously wrong answers and six previously correct answers became unknown for set completeness. The observed executions and proven members remain in the partial answers. Q1 and Q5 had no qualifying partial units in these archives. The mixed-membership regression exercises both.
