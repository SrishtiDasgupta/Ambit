# Process-Sensor Boundary Campaigns

[Previous: Screening campaigns](12_screening_campaigns.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document defines the source-bound Phase B design for calibrating AMBIT's eBPF
process-lifecycle sensor. It remains sensor calibration. It is not an agent experiment
and it does not measure task-relative authority.

## 1. Purpose

Phase A used two endpoint settings to locate broad clean-to-loss transitions. Phase B
tests every candidate buffer/read-rate configuration around those transitions. Its
purpose is to measure which settings reliably transport process events under the
selected deterministic loads without defaulting immediately to the largest buffer and
fastest drain interval.

```mermaid
flowchart LR
    E[Sealed Phase A evidence]
    A[Source-bound Phase A analysis]
    S[Boundary selection record]
    P[Frozen 180-run plan]
    X[Future boundary execution]

    E --> A --> S --> P
    P -. not implemented yet .-> X
```

## 2. Mechanical load selection

The versioned selection policy inspects only the expected-weak Phase A endpoint:
64 KiB ring capacity and 100 ms drain interval. For burst and exec-heavy separately,
it selects the first declared load with any detected-incomplete repetition and the
immediately preceding load.

The preserved White Lion Phase A report therefore selects:

| Profile | Last lower load | First weak-loss load | Phase B values |
|---|---:|---:|---|
| Burst, with operations equal to burst size | 64 | 256 | 64 and 256 |
| Exec-heavy, with eight execs per worker | 4 workers | 16 workers | 4 and 16 workers |

The sequential sustained check remains `N=2048`. The policy does not average loss,
rank settings, or inspect plots. It refuses to generate Phase B if the weak endpoint
never loses, first loses at the lowest declared load, the strong endpoint loses at the
lowest load, an expected group is missing, or any source group is unqualified.

## 3. Frozen 180-run matrix

All workloads use descendant cgroup scope, workload CPU 0, collector CPU 1, and a
30-second timeout. Every cell is marked `boundary`.

The 12 sensor settings are the Cartesian product of:

- ring capacity: 64 KiB, 256 KiB, 1 MiB, and 4 MiB; and
- drain interval: 1 ms, 10 ms, and 100 ms.

The run count is:

| Workload block | Calculation | Runs |
|---|---:|---:|
| Sequential `N=2048` | 12 settings × 3 repetitions | 36 |
| Burst at 64 and 256 | 2 loads × 12 settings × 3 repetitions | 72 |
| Exec-heavy at 4 and 16 workers, `E=8` | 2 loads × 12 settings × 3 repetitions | 72 |
| Total | | 180 |

## 4. Frozen order

There is no runtime randomization. Within each workload block, the base configuration
order is ring capacity first and drain interval second. The starting position rotates
by one third of the 12-setting list across repetitions:

1. repetition 1 uses positions 1–12;
2. repetition 2 uses positions 5–12 followed by 1–4; and
3. repetition 3 uses positions 9–12 followed by 1–8.

This prevents a setting from always occupying the same early, middle, or late part of
a workload block. The complete order is materialized in the immutable campaign plan.

## 5. Source binding and artifacts

Phase B design produces exactly two canonical files:

- `campaign-plan.json`: the existing immutable campaign plan containing all 180
  complete boundary cells; and
- `boundary-selection.json`: the versioned selection record containing the Phase A
  analysis SHA-256, source campaign ID, policy version, selected loads, fixed exec
  depth, and Phase B plan SHA-256.

Together they provide this chain:

```text
Phase A analysis bytes
  --SHA-256--> boundary-selection.json
  --declares--> selected loads
  --SHA-256--> campaign-plan.json
```

The two files are written into a new directory without overwriting an existing
design. The command first strictly decodes the complete Phase A report and recomputes
its grouped view from the 54 individual rows. It does not trust stored group values
independently of those runs.

## 6. Boundary outcome and execution

Boundary execution has its own `boundary-outcome.json`; it does not reuse or weaken
the Phase A screening outcome. The outcome binds both the selection and plan digests,
indexes every attempted sealed run, and separately counts clean,
detected-incomplete, and unqualified results.

```mermaid
stateDiagram-v2
    [*] --> Validated: verify selection and plan
    Validated --> Running: publish both inputs in partial directory
    Running --> Running: clean or detected-incomplete
    Running --> Completed: all 180 attempted
    Running --> StoppedUnqualified: first unqualified result
    Running --> PartialRetained: infrastructure exception
    Completed --> [*]
    StoppedUnqualified --> [*]
    PartialRetained --> [*]
```

Detected loss is the boundary measurement and does not stop execution. Unqualified
evidence stops the campaign after sealing that run. An unexpected exception leaves
the plan, selection, prior sealed runs, and current partial evidence under the
`.partial` directory.

The privileged production command requires root and an explicit confirmation flag.
It reads the frozen design rather than regenerating it, uses the existing verified
Linux calibration backend, and performs post-run BPF-inventory and cgroup-cleanup
audits. Pytest verifies composition but is not the experiment runner.

## 7. Current verification and boundary

The pure builder, schema, canonical storage, strict Phase A reader, and atomic command
are implemented. Tests cover valid selection, exact plan composition, rotation,
canonical round-trip, no-overwrite behavior, source and plan digests, and refusal when
Phase A does not bracket the transition.

A disposable local run against the verified White Lion `phase-a.json` successfully
produced 180 entries with burst 64/256 and exec-heavy 4/16. This validates design
generation only. The separate boundary outcome, portable coordinator, and production
command are also implemented and locally tested. No Phase B campaign has run on White
Lion.

## 8. Implementation traceability

| Concern | Implementation | Tests |
|---|---|---|
| Selection schema | `src/ambit/schemas/process_sensor_boundary.py` | `test_process_sensor_boundary_campaign.py` |
| Canonical selection storage | `src/ambit/storage/json_process_sensor_boundary.py` | `test_process_sensor_boundary_campaign.py` |
| Pure selection and 180-run builder | `src/ambit/process_sensor_boundary_campaign.py` | `test_process_sensor_boundary_campaign.py` |
| Strict Phase A report reader | `src/ambit/process_sensor_screening_analysis.py` | `test_process_sensor_screening_analysis.py` |
| Atomic design command | `src/ambit/process_sensor_boundary_campaign_cli.py` | `test_process_sensor_boundary_campaign.py` |
| Boundary outcome schema and storage | `src/ambit/schemas/process_sensor_boundary_outcome.py`, `src/ambit/storage/json_process_sensor_boundary_outcome.py` | `test_process_sensor_boundary_run.py` |
| Cross-artifact validation and portable coordinator | `src/ambit/process_sensor_boundary_validation.py`, `src/ambit/process_sensor_boundary_run.py` | `test_process_sensor_boundary_run.py` |
| Privileged production command | `src/ambit/process_sensor_boundary_execute_cli.py` | `test_process_sensor_boundary_execute_cli.py` |

[Back to documentation index](README.md)
