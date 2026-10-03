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

The implemented D062e1a checkpoint builds and stores plans only. It does not execute
runs, select collector settings, aggregate results, resume interrupted campaigns, or
make performance claims. Those behaviors require separately agreed tests.

```mermaid
flowchart LR
    M[Agreed methodology]
    B[Pure campaign builder]
    P[Immutable campaign-plan.json]
    X[Campaign executor<br/>planned]
    R[Immutable sealed run directories]
    O[Campaign outcome/index<br/>planned]

    M --> B --> P
    P --> X
    X --> R
    R --> O

    classDef planned stroke-dasharray: 5 5;
    class X,O planned;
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

## Planned execution boundary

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

The agreed fail-fast rule is that the functional campaign stops on its first
non-clean result or infrastructure error. It retains every completed or partial run.
A correction uses a new campaign ID rather than editing the old plan or overwriting
evidence. The precise outcome/index schema and exception behavior remain the next
test-first checkpoint.

## Implementation traceability

| Concern | Implementation | Tests |
|---|---|---|
| Campaign records | `src/ambit/schemas/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Fixed functional matrix | `src/ambit/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Canonical plan storage | `src/ambit/storage/json_process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_campaign.py` |
| Public API | `src/ambit/__init__.py`, `src/ambit/schemas/__init__.py` | `test_public_api.py` |

The first implementation followed two visible red checkpoints: the absent campaign
module and the absent schema-package exports. Focused tests report 29 passes; the full
supported AMBIT suite reports 782 passes and 18 expected platform/privilege skips.

[Back to documentation index](README.md)
