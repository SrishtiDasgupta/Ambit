# Process-Sensor Screening Campaigns

[Previous: Calibration campaign planning](11_calibration_campaigns.md) ·
[Documentation index](README.md) · [Project README](../../README.md)

This document defines D062e2: the bounded load-screening layer that follows the
successful 36-run functional campaign. It is part of sensor calibration, not an agent
experiment and not an authority result.

## 1. Why screening has different success semantics

The functional campaign asked whether every small run was clean. Its coordinator
therefore stopped at the first non-clean trace. Screening asks where clean collection
ends. A trace with detected ring loss is useful screening evidence and must not stop
the remaining planned measurements.

AMBIT consequently keeps the functional and screening outcomes separate:

| Run disposition | Functional campaign | Screening campaign |
|---|---|---|
| `clean` | Advance | Record and advance |
| `detected-incomplete` | Seal campaign as non-clean and stop | Record measured loss and advance |
| `unqualified` | Seal campaign as non-clean and stop | Seal screening as stopped-unqualified and stop |
| Infrastructure exception | Preserve partial campaign and re-raise | Preserve partial campaign and re-raise |

“Screening completed” means every planned measurement produced either a clean or a
detected-incomplete sealed result. It does not mean every trace was clean.

```mermaid
stateDiagram-v2
    [*] --> Planned: publish campaign-plan.json
    Planned --> Running: start first entry
    Running --> Running: clean result
    Running --> Running: detected loss
    Running --> Completed: all planned entries attempted
    Running --> StoppedUnqualified: unqualified result
    Running --> PartialRetained: infrastructure exception
    Completed --> [*]
    StoppedUnqualified --> [*]
    PartialRetained --> [*]
```

## 2. Phase A sentinel plan

Phase A first brackets a useful load region using only two endpoint configurations.
Their names are hypotheses, not measured conclusions:

| Endpoint label | Ring capacity | Drain interval |
|---|---:|---:|
| Expected weak | 64 KiB | 100 ms |
| Expected strong | 4 MiB | 1 ms |

The fixed workloads are:

| Profile | Requested loads | Meaning |
|---|---|---|
| Sequential | `N=2048` | Sustained-work check; not called increasing intensity |
| Burst | `(N,B)=(16,16), (64,64), (256,256), (1024,1024)` | Increasing one-group concurrency and peak density |
| Exec-heavy | `(W,E)=(4,8), (16,8), (64,8), (256,8)` | Increasing concurrent workers with fixed self-exec depth |

Every condition has three repetitions. Every run uses descendant scope, workload CPU
0, collector CPU 1, and a 30-second timeout. This produces 6 sequential runs, 24 burst
runs, and 24 exec-heavy runs: 54 runs in total.

Within each profile/load block, the two endpoints are adjacent and their first/second
order alternates by load and repetition. The order is completely materialized in the
immutable campaign plan; there is no runtime random choice.

```mermaid
flowchart LR
    P[Profile and fixed load]
    R[Repeat 1..3]
    A[Alternating endpoint order]
    E[Two immutable run entries]

    P --> R --> A --> E
```

The expected fork, exec, and exit counts still come from the independently tested
workload formulas. Achieved event rate and 1/10/100 ms peak densities come from the
sealed trace; requested load is never mislabeled as an exact events-per-second rate.

## 3. Immutable screening outcome

The canonical `screening-outcome.json` binds the exact campaign-plan digest and
records:

- completion time and termination reason;
- planned and attempted run counts;
- separate clean, detected-incomplete, and unqualified counts;
- the stopping run identity, when applicable; and
- the ordered, digest-bound index of every attempted run.

A completed outcome must attempt every run, contain no unqualified result, and have
no stopping identity. A stopped outcome must end exactly at its first unqualified
run. Cross-artifact validation checks the plan digest, timestamps, screening stage,
planned count, and attempted plan prefix. JSON decoding rejects missing or unknown
fields, and publication is canonical and no-overwrite.

## 4. Failure and evidence handling

Each run still uses the existing immutable per-run assembler. Clean, detected-loss,
and unqualified results therefore retain the same raw stream, workload record,
provenance, diagnostics, manifest, validation result, and generic run outcome.

An unexpected exception does not create a misleading screening outcome. The
`<campaign-id>.partial` directory, frozen plan, earlier sealed runs, and current
partial run remain available for diagnosis. Version 0.1 has no resume operation; a
retry uses a new campaign ID.

## 5. Phase B rule — agreed but not implemented

After inspecting Phase A, burst and exec-heavy each select two adjacent loads by the
predeclared rule:

1. find the first load where the expected-weak endpoint has any detected loss;
2. select that load and the immediately preceding load; and
3. run all 12 ring/drain candidates three times at both loads.

All 12 candidates also receive three repetitions of the sequential `N=2048`
sustained check. Phase B therefore has at most 180 runs.

If the expected-weak endpoint never loses, or the expected-strong endpoint loses at
the lowest load, Phase B is not generated. The load ladder or generator must be
reviewed explicitly; AMBIT does not silently add levels after seeing results.

## 6. Scope of the result

Phase A can show that an endpoint was clean or lost evidence at particular achieved
event densities on one calibrated White Lion node. It cannot select the pilot
configuration, establish the final loss-free envelope, or quantify observer overhead.
Boundary confirmation, multi-node selected-configuration confirmation, and paired
collector-on/off overhead remain later stages.

CPU time and peak memory are not authority measurements and are not collected by this
screening layer. The later overhead study may collect explicitly justified instrument
costs under its own contract.

## 7. Implementation traceability

| Concern | Implementation | Tests |
|---|---|---|
| Frozen 54-run plan | `src/ambit/process_sensor_calibration_campaign.py` | `test_process_sensor_calibration_screening_plan.py` |
| Screening outcome | `src/ambit/schemas/process_sensor_calibration_screening.py` | `test_process_sensor_calibration_screening_outcome.py` |
| Canonical outcome storage | `src/ambit/storage/json_process_sensor_calibration_screening.py` | `test_process_sensor_calibration_screening_outcome.py` |
| Cross-artifact validation | `src/ambit/process_sensor_calibration_screening_validation.py` | `test_process_sensor_calibration_screening_outcome.py` |
| Screening coordinator | `src/ambit/process_sensor_calibration_screening_run.py` | `test_process_sensor_calibration_screening_run.py` |
| Real 54-run composition | Existing Linux executor and production run-plan builder | `test_process_sensor_calibration_campaign_linux_behavior.py` |

The local implementation reports 848 passes and 20 expected platform/privilege
skips. The privileged Phase A White Lion campaign has not yet run.

[Back to documentation index](README.md)
