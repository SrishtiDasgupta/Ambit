# Calibration Campaign Planning

[Previous: Calibration runner and artifacts](10_calibration_runner_and_artifacts.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document defines how AMBIT declares a collection of process-sensor calibration
runs before executing any of them. It complements the per-run lifecycle in
[calibration runner and artifacts](10_calibration_runner_and_artifacts.md) and the
scientific stages in
[sensor calibration methodology](09_sensor_calibration_methodology.md).

## Purpose and boundary

A campaign plan prevents an experimenter from assembling a favorable matrix after
seeing results. It fixes the ordered cells, run identities, and repetition numbers
before privileged execution begins.

The implemented D062e1a checkpoint builds and stores plans. D062e1b adds the portable
fail-fast coordinator and final outcome/index. D062e1c adds the typed production
run-plan boundary and one opt-in privileged test that executes the complete matrix on
White Lion. These components do not resume interrupted campaigns or make performance
claims. The first complete White Lion campaign passed all 36 cells on 2026-10-03.

```mermaid
flowchart LR
    M[Agreed methodology]
    B[Pure campaign builder]
    P[Immutable campaign-plan.json]
    C[Typed production metadata]
    RP[Pure per-entry RunPlan builder]
    X[Portable campaign executor]
    R[Immutable sealed run directories]
    O[Immutable campaign outcome/index]

    M --> B --> P
    C --> RP
    P --> RP --> X
    X --> R
    R --> O

```

## D062e1 functional candidate matrix

The first campaign contains exactly 36 entries:

| Axis | Frozen values |
|---|---|
| Ring capacity | 64 KiB, 256 KiB, 1 MiB, 4 MiB |
| Drain interval | 1 ms, 10 ms, 100 ms |
| Sequential workload | 3 operations: 3 fork, 3 exec, 4 exit |
| Burst workload | 5 operations in groups of 3: 5 fork, 5 exec, 6 exit |
| Exec-heavy workload | 2 workers with 3 execs each: 2 fork, 6 exec, 3 exit |
| Scope | target and descendants |
| CPU placement | workload CPU 0, collector CPU 1 |
| Timeout | 30 seconds |
| Repetitions | one per cell |

The order is deterministic: increasing ring capacity, then increasing drain
interval, then sequential, burst, and exec-heavy profile. This order is for
diagnosis and reproducibility. D062e1 makes no timing comparison, so it does not use
the order to support a performance conclusion.

Every entry has a contiguous one-based ordinal and a unique predeclared run ID of the
form `<campaign-id>-run-NNN`. The cell carries the independent event formula; it is
not derived from sensor output.

## Immutable model

```mermaid
classDiagram
    class ProcessSensorCalibrationCampaignPlan {
        schema_version
        campaign_id
        created_at_utc
        entries
    }
    class CalibrationCampaignEntry {
        ordinal
        run_id
        experimental_repeat
        cell
    }
    class ProcessSensorCalibrationCell {
        cell_id
        stage
        workload
        scope_match
        ring_capacity_bytes
        drain_interval_microseconds
        workload_cpu
        collector_cpu
        timeout_seconds
        expected_events
    }

    ProcessSensorCalibrationCampaignPlan "1" *-- "1..*" CalibrationCampaignEntry
    CalibrationCampaignEntry "1" *-- "1" ProcessSensorCalibrationCell
```

The v0.1 plan requires:

- a simple non-empty campaign identity;
- a timezone-aware UTC creation time;
- a non-empty tuple of typed entries;
- contiguous ordinals beginning at one;
- unique simple run identities;
- a positive repetition number; and
- a valid immutable calibration cell in every entry.

The canonical JSON decoder rejects missing and unknown fields. Publication uses a
temporary file plus a no-overwrite hard link, matching AMBIT's immutable evidence
rule. The plan digest covers the exact canonical bytes, including the nested cells.

## Production run-plan boundary

The campaign entry fixes what is being tested. A separate immutable configuration
fixes the shared meaning and software identities used to describe every run:

- task, task-contract, result-validator, decision-policy, and White Lion runtime
  profile references;
- collector, workload, affinity launcher, and cgroup identity-probe versions; and
- one simple run-label prefix.

The production builder is pure: the same entry, timestamp, and configuration produce
the same `RunPlan`. It copies the run ID and repetition from the entry, hard-codes the
controller as deterministic, and computes the sole frozen input digest from the
entry's calibration cell. There is no parameter through which a caller can silently
change those four facts.

```mermaid
flowchart LR
    E[Frozen campaign entry<br/>run ID, repeat, complete cell]
    C[Campaign-wide configuration<br/>semantic and component references]
    T[UTC run creation time]
    B[Pure production builder]
    R[RunPlan<br/>deterministic controller<br/>cell digest bound]

    E --> B
    C --> B
    T --> B
    B --> R
```

This boundary records component versions as declared experiment metadata. Executable
content is independently bound later by the SHA-256 hashes in calibration provenance.
Both are needed: a human-readable version alone does not identify bytes, while a hash
alone does not explain the intended component release.

## Campaign outcome and index

A final `campaign-outcome.json` records:

- the campaign ID and exact campaign-plan digest;
- a UTC completion time;
- `completed` or `stopped-non-clean` termination;
- planned, attempted, and clean-run counts;
- the stopping run ID when applicable; and
- one ordered entry per attempted run with its ordinal, run ID, relative path, trace
  disposition, run-outcome digest, and calibration-validation digest.

The outcome schema enforces complete accounting. A completed campaign contains every
planned run and all are clean. A stopped campaign contains a clean prefix followed by
exactly its first non-clean run. Cross-artifact validation checks the campaign ID,
plan digest, timestamps, planned count, and indexed run prefix against the frozen
plan.

## Execution boundary

Execution is deliberately separate from plan construction:

```mermaid
stateDiagram-v2
    [*] --> Planned: publish campaign-plan.json
    Planned --> Running: start first predeclared entry
    Running --> Running: seal clean run; advance
    Running --> Completed: all entries clean
    Running --> Stopped: non-clean run or infrastructure error
    Completed --> [*]
    Stopped --> [*]
```

The portable coordinator creates `<campaign-id>.partial`, writes the plan before it
asks for any run plan or starts any run, and delegates each entry to the existing
per-run assembler. Clean runs advance in frozen order. The first sealed non-clean run
causes a truthful stopped outcome and final campaign publication. An unexpected
exception is re-raised and leaves the partial campaign, any earlier sealed runs, and
the current partial run untouched; it never creates a misleading final outcome.

Existing partial or final campaign directories are rejected. The v0.1 design has no
resume operation. A correction uses a new campaign ID rather than editing the old
plan or overwriting evidence. The injected run-plan builder must preserve each
entry's run ID and repetition, while the existing per-run assembler verifies the
cell digest and remaining run-plan invariants.

## Privileged functional-campaign check

The D062e1c White Lion test is deliberately opt-in and root-only. It creates a unique
campaign ID, freezes the 36-cell plan before execution, and uses the real Linux
backend, production run-plan builder, portable campaign coordinator, and existing
per-run assembler. A successful check requires all of the following:

- all 36 entries run in their declared order and seal as clean;
- the final outcome accounts for every planned run and has no stopping run;
- every indexed run-outcome and validation digest matches its retained file;
- every per-run cgroup has been removed;
- the named BPF inventory after the campaign equals the inventory before it; and
- no campaign `.partial` directory remains.

The evidence root is retained under `/var/tmp` and printed by the test. A sealed
non-clean run produces the coordinator's truthful fail-fast campaign outcome, after
which the test fails because the campaign was not complete. An unexpected
infrastructure exception fails the test and preserves the partial campaign for
diagnosis. This is functional validation of the candidate matrix; it is not a
performance benchmark, a screening study, or the final choice of collector settings.

### First White Lion result

The unchanged opt-in test passed on `white-lion-node3` on 2026-10-03. It retained
2.1 MiB of evidence at:

```text
/var/tmp/ambit-functional-campaign-icj5k75l/
  white-lion-functional-fb7f89c495c841d3ad792db9ddaffd49/
```

The campaign contained 36 sealed run outcomes and 36 calibration-validation reports,
with zero partial directories. The campaign plan SHA-256 was
`2de3d6553d6a7cae5a4e8835d12361c4c0080ad724239e749eaeb5222cbfd198`; the outcome
SHA-256 was
`3cc55ef69e476e7e795faf9ec06790ddb9acf01497578718d5d807abf0bdfe22`.
Because the test passed, all 36 dispositions were clean, their indexed digests
matched the retained artifacts, every cgroup was removed, and the named BPF inventory
returned to its pre-campaign state.

This result shows that all candidate configurations can carry the three small
functional workloads without detected loss on this calibrated node. It does not show
where loss begins under increasing load, quantify overhead, or justify selecting one
configuration for later experiments.

## Implementation traceability

| Concern | Implementation | Tests |
|---|---|---|
| Campaign records | `src/ambit/schemas/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Fixed functional matrix | `src/ambit/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Canonical plan storage | `src/ambit/storage/json_process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Campaign outcome/index | `src/ambit/schemas/process_sensor_calibration_campaign.py`, `src/ambit/storage/json_process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign_outcome.py` |
| Cross-artifact validation | `src/ambit/process_sensor_calibration_campaign_validation.py` | `test_process_sensor_calibration_campaign_outcome.py` |
| Fail-fast coordinator | `src/ambit/process_sensor_calibration_campaign_run.py` | `test_process_sensor_calibration_campaign_run.py` |
| Production run-plan boundary | `src/ambit/process_sensor_calibration_campaign_run_plan.py` | `test_process_sensor_calibration_campaign_run_plan.py` |
| Real 36-cell Linux campaign | Existing campaign, run-plan, coordinator, and Linux backend components | `test_process_sensor_calibration_campaign_linux_behavior.py` |
| Public API | `src/ambit/__init__.py`, `src/ambit/schemas/__init__.py` | `test_public_api.py` |

The implementation preserved separate red checkpoints for the absent plan, outcome,
coordinator, production run-plan builder, and public API boundaries. Exact current
test counts are recorded in the status roadmap and local recovery notes after each
completed regression run.

[Next: Process-sensor screening campaigns](12_screening_campaigns.md) ·
[Back to documentation index](README.md)
