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
fail-fast coordinator and final outcome/index. These components do not select
collector settings, resume interrupted campaigns, or make performance claims. Real
White Lion campaign execution and its production run-plan configuration remain
separate checkpoints.

```mermaid
flowchart LR
    M[Agreed methodology]
    B[Pure campaign builder]
    P[Immutable campaign-plan.json]
    X[Portable campaign executor]
    R[Immutable sealed run directories]
    O[Immutable campaign outcome/index]

    M --> B --> P
    P --> X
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

## Implementation traceability

| Concern | Implementation | Tests |
|---|---|---|
| Campaign records | `src/ambit/schemas/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Fixed functional matrix | `src/ambit/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Canonical plan storage | `src/ambit/storage/json_process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Campaign outcome/index | `src/ambit/schemas/process_sensor_calibration_campaign.py`, `src/ambit/storage/json_process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign_outcome.py` |
| Cross-artifact validation | `src/ambit/process_sensor_calibration_campaign_validation.py` | `test_process_sensor_calibration_campaign_outcome.py` |
| Fail-fast coordinator | `src/ambit/process_sensor_calibration_campaign_run.py` | `test_process_sensor_calibration_campaign_run.py` |
| Public API | `src/ambit/__init__.py`, `src/ambit/schemas/__init__.py` | `test_public_api.py` |

The implementation preserved separate red checkpoints for the absent plan, outcome,
coordinator, and public API boundaries. Focused campaign/public tests report 49
passes; the full supported AMBIT suite reports 802 passes and 18 expected
platform/privilege skips.

[Back to documentation index](README.md)
