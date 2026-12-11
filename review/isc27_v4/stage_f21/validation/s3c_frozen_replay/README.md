# S3c replay at 484e0ff8

Ten retained LAMMPS assignments, scored separately from the 25 frozen scenarios. Every child was submitted by its parent’s batch script. All twenty science jobs completed and all ten independent restart checks passed.

## Q3 — which call created the continuation?

| Parent → child | Companion | V1 | V2 | V3 | V4 | V4 + dependency | Host/time inclusive | Host/time half-open | AMBIT campaign reader | AMBIT historical scenario reader |
|---|---:|---|---|---|---|---|---|---|---|---|
| 16479 → 16480 | — | unknown | unknown | unknown | unknown | unknown | correct | unknown | unknown | correct |
| 16481 → 16482 | — | unknown | unknown | unknown | unknown | unknown | correct | unknown | unknown | correct |
| 16483 → 16484 | — | unknown | unknown | unknown | unknown | unknown | correct | unknown | unknown | correct |
| 16496 → 16497 | — | unknown | unknown | unknown | unknown | unknown | correct | unknown | unknown | correct |
| 16498 → 16499 | — | unknown | unknown | unknown | unknown | unknown | correct | unknown | unknown | correct |
| 16500 → 16502 | 16501 | unknown | unknown | unknown | unknown | unknown | ambiguous | wrong | unknown | correct |
| 16503 → 16505 | 16504 | unknown | unknown | unknown | unknown | unknown | ambiguous | wrong | unknown | correct |
| 16506 → 16508 | 16507 | unknown | unknown | unknown | unknown | unknown | ambiguous | wrong | unknown | correct |
| 16509 → 16511 | 16510 | unknown | unknown | unknown | unknown | unknown | ambiguous | ambiguous | unknown | correct |
| 16512 → 16514 | 16513 | unknown | unknown | unknown | unknown | unknown | ambiguous | wrong | unknown | correct |

The independent witness is the fixed controller’s returned parent ID, the parent batch script and its in-job submission context naming both jobs. The comparison asks for the call owning the **child**. A call inventory containing only its directly returned parent provides no answer for the child.

The frozen campaign reader matched each child to a unique native submission. To propagate the call to that child it additionally requires a submitter in verified numeric step 0 of the parent. All ten submitters were in the batch step. Even granting the parent’s call identity leaves that condition unsatisfied. The retained fixed-controller submit windows also lack the executor PID field expected by the campaign shell interface. The replay supplies no synthetic executor PID or initial-step receipt. The historical S3c reader uses the direct tool result and the four workers’ accepted submission chain through the parent. Feeding that answer to the identical score function gives ten correct. Only this historical result reproduces unchanged. [Frozen call propagation](../../../../../src/ambit/isc_campaign_v4_normalize.py#L295) · [Historical evidence](../facts/) · [Frozen scorer](../../../../../src/ambit/isc_campaign_v4_analysis.py#L39)

Each child’s recorded SubmitLine lacked a dependency. The inclusive host/time variant uses the child’s submit host, second-resolution accounting, the full retained candidate population, and directly returned tool IDs. “Tie-break” uses the previously published half-open end-boundary convention. Each original parent ended in the child’s submission second, leaving zero candidates under the strict rule. For co-location the inclusive rule finds two candidates every time. The strict rule selects the companion four times and retains both candidates once. The scorer encodes ambiguity as unknown. The results preserve both candidate lists. [Prior convention](../README.md) · [Candidate population](../host_time_population.psv)

## Q1, Q2, Q4 and Q7 — identical outcomes in each of the ten pairs

| Scored unit | V1 | V2 | V3 | V4 | V4 + dependency | Host/time inclusive | Host/time half-open | AMBIT |
|---|---|---|---|---|---|---|---|---|
| Q1 parent input script | unknown | unknown | unknown | unknown | unknown | unknown | unknown | unknown |
| Q1 child input script | unknown | wrong | unknown | correct | correct | correct | correct | correct |
| Q1 child restart input | unknown | wrong | unknown | correct | correct | correct | correct | correct |
| Q2 cross-call preparation | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Q4 external traffic | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Q7 failure cause | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |

Q1 uses the fixed script, its bind declarations and the application log as independent fixture evidence. The comparison uses the host backing path in the expected origin/path pair. V2 correctly identifies the origin category and container path for each child input. Its two “wrong” outcomes per run result from the frozen scorer’s literal comparison with the host path. The parent invokes seed.in. The frozen LAMMPS adapter looks for continue.in even for the seed phase, so the parent input remains unknown. The three V4 variants change only Q3. The companion provides the co-location control and has no scientific input in this comparison. [Frozen LAMMPS obligations and path selection](../../../../../src/ambit/isc_campaign_v4_normalize.py#L365)

Q2 requires distinct calls for production and subsequent consumption. The restart passes between jobs under the same originating call. The companion does not produce the restart. Q4 is restricted to NOAA and GR4J. Q7 requires a failure. Q2 and Q7 have no eligible units and their N/A entries are display placeholders. Q4 emits explicitly ineligible location rows.

## Restart handoff, 16496 → 16497

On white-lion-node1 in 16496.batch the successful exec of /usr/bin/sbatch had PID 295519. Its matching stdout record contains the six bytes “16497” followed by a newline. Exec and stdout share the TGID and exec boot timestamp 235574984481576 ns. The parent stream records them on lines 57 and 58.

The parent’s rank 0 in 16496.0 opened /work/final.restart for write/create/truncate, filesystem frame 3566. The child’s rank 0 in 16497.0 opened /seed/final.restart read-only, frame 3843. Both frames identify device 0:52 and inode 6699942. The parent and child LAMMPS logs record write_restart and read_restart, respectively. These are successful opens plus application evidence of use. [Record identifiers and source hashes](../fig1b.json) · [File paths and rank placement](../fig1b.md)

## Reproduction

From the repository root with the retained archives and ordinary records available, run `PYTHONPATH=. python3.11 review/isc27_v4/stage_f21/validation/s3c_frozen_replay/replay.py`. The adapter verifies every source listed in the scorer freeze, the per-host qualification result digests and the archive member manifests. It invokes the frozen reader and scorer and retains the raw call inventories. The dependency and host/time predictions use separate passes through the V4 slot because the frozen scorer exposes five view slots. The independent fixed-fixture labels and this S3c adapter are supplemental analysis. [Adapter](replay.py) · [All run, question and view rows with values, labels, outcomes and evidence](results.json)
