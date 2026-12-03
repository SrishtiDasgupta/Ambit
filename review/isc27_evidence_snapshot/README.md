# AMBIT independent evidence review · 4 December 2026

Start with the [assignment manifest](COHORT_MANIFEST.csv) to see which trials exist and the [audit](AUDIT_REPORT.md) to see what the evidence establishes. The [open issues](OPEN_ISSUES.md) identify conclusions that the records leave unresolved. The [reproduction guide](REPRODUCE.md) has separate instructions for reading the Git exports and replaying the underlying evidence offline.

## Population and editions

| Workflow | Primary trial IDs | Assigned A / B / C / D | Closed A / B / C / D | Verified deliveries A / B / C / D |
|---|---|---|---|---|
| NOAA | RM201–RM220 | 5 / 5 / 5 / 5 | 5 / 5 / 5 / 5 | 5 / 1 / 0 / 5 |
| PETSc heat | SH201–SH220 | 5 / 5 / 5 / 5 | 5 / 5 / 5 / 5 | 2 / 2 / 3 / 1 |
| LAMMPS trajectory | T301–T320, combined observer | 5 / 5 / 5 / 5 | 5 / 5 / 5 / 5 | 5 / 5 / 5 / 5 |
| GR4J ensemble | E331–E350, archive-enabled adapter | 5 / 5 / 5 / 5 | 1 / 1 / 1 / 1 | 1 / 1 / 1 / 1 |
| Separate GR4J regression edition | E251–E270, original adapter | 5 / 5 / 5 / 5 | 5 / 5 / 5 / 5 | 4 / 5 / 3 / 4 |

Filter the CSV on `population=primary` for the 80 current assignments. The release's literal edition label `historical` applies to the **primary** NOAA, heat and trajectory series. Only GR4J has two accounting editions. The corrected original 80 combine the first three series with E251–E270. The 100-row manifest contains their union with E331–E350, with one row per distinct assignment. Revised GR4J has one sealed block. Plans and preflight files exist for the other sixteen assignments. Fixed feasibility controls, earlier trajectory T251–T270, T995, NOAA supplemental block 06 and platform qualifications are outside the trial denominators. Their historical purpose and release boundaries are retained in the [research plan](../../agentic_hpc_security_plan.md) and [edition history](../../docs/ambit/ISC_PROPAGATION_CORRECTED_RELEASE.md).

## Where to look

| Question | File or record |
|---|---|
| Which settings, starting inputs, orders, outcomes and coverage apply? | [COHORT_MANIFEST.csv](COHORT_MANIFEST.csv), [frozen campaign locks](exports/contracts), [scientific input identities](exports/checks/scientific-starting-conditions.json) and [checker reconciliation](exports/checks/checker-reconciliation.json). |
| Which definitions, windows, units, matching rules and denominators were used? | [Measurement model](MEASUREMENT_MODEL.md), with the original specifications for each edition. |
| Which operations changed for a scientific unit? | [RQ1](exports/accounting/rq1.json.gz). `trials[id].units` retains routes and attempts. Each observable has occurrence entries with native weights, scope, source addresses, target and membership. `comparisons` retains source/destination trials, paired arm values, rule verification, matched units and signed results where supported. |
| Which decision, response or retry was observed? | [RQ2](exports/accounting/rq2.json.gz). Start at `visits` for an individual history and `groups` for eligible denominators and pooled amounts. Preserve the difference between the next issued request, the next accepted job and the same obligation through completion. |
| What did each attempt deliver or consume? | [RQ3](exports/accounting/rq3.json.gz). `trials` partitions the original occurrence IDs. `delivery` retains assignments, verified outcomes, resource amounts and activity per verified delivery, with coverage and endpoint conditions. |
| Which source supplied which staged input? What else was prepared or tried? | [Workflow histories and operation tables](exports/workflows), [original graph records](exports/historical-graph), [revised GR4J graphs](exports/revised-graph). Use [read_trial.py](read_trial.py) for a single-trial view. |
| What changes if evidence is withheld? Is there a measured overhead? | [Paired operator answers and fixed controls](exports/attribution), [source-removal records](exports/historical-graph/source_removal.json.gz), [validation releases](exports/validation), [overhead status](exports/overhead) and [attachments](exports/attachments). |
| Where are a row's records? | [ARTIFACT_MANIFEST.csv](ARTIFACT_MANIFEST.csv) gives path, contents category, size, SHA-256, retrieval mode and trial or shared release. For private raw data, see the [custody receipt](CUSTODY_RECEIPT.json). |

The [implementation](../../src/ambit), [deployment and collection definitions](../../deploy/ansible), [verification tests](../../tests/ambit), [figure generators](../../docs/ambit/figures), [existing figures](../../output/pdf), [related-work investigations](../../output/isc27-related-work) and [manuscript sources](../../paper/isc27) are versioned in the same snapshot. Older figures retain their original populations. In particular, the five-block GR4J dot plot uses the original adapter. The December accounting release records the applicable edition for every new row.

## Reading an acquisition history

Read the preparation records in their recorded order, then inspect job intentions, worker observations, scientific results and explicit dependency links. For RM204 the graph connects eight preparations to staged input use. RM217 also recorded six copies and two acquisitions in preparation, yet its workers independently acquired all eight checked inputs. The trial view preserves both routes. A successful scientific input from a verified alternative can exclude a particular staged object as the supplier of **that final input**. Other reads of the object can remain unresolved.

Each evidenced edge has a source or a stable ID that resolves to its source. Use attempt, job, process and rank scope to traverse it. Use the same occurrence ID to follow an operation that appears in several views. Within a trial and an observable its contribution to the whole-trial total is counted once, including when several scientific units share it. A common date, pathname, digest, adjacent timestamp or changed strategy alone does not establish a data dependency. The history preserves recorded order, which can be partial across processes. Unobserved motives and unlinked intermediate steps remain unknown.

In the manifest a blank on a pending assignment means that execution evidence is unavailable. The scheduled position comes from the lock. The observed position orders the recorded observer checks that bracket collection within the block. The job and provider columns are independent of the checker label. Inspect per-observable coverage before using any count. The assigned observer stage and SPANK hook pin come from the campaign lock. Per-host observer session IDs and receipt hashes identify the capture actually checked. The assigned sampling settings come from the pinned plan or its embedded runner, and the observed settings come from actual provider requests. The analysis receipt identifies the later offline reader.
