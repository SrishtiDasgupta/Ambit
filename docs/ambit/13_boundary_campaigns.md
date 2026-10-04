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
    X[Sealed boundary execution]
    Q[Digest-bound qualification]

    E --> A --> S --> P
    P --> X --> Q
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

## 7. Analysis and operating-point rule

Analysis is read-only and writes outside the immutable campaign. It retains all 180
runs, constructs 60 workload/configuration groups with three repetitions each, and
qualifies each of the 12 sensor settings over its 15 runs. A setting qualifies only
when all 15 traces are clean. Detected loss is retained rather than averaged away.

Each group records its exact dispositions, loss counts, duration values, range, and
median. Individual rows retain the complete transport counters. Peak rates from an
incomplete trace are lower bounds and are not interpreted as the workload's true
peak. Three repetitions support qualification only; they are not used to claim
statistical significance.

The operating point is selected from fully qualified settings by longest drain
interval and then smallest ring capacity. This deterministic rule was frozen before
the nine run-level losses were inspected. It chooses a less-aggressive collector
configuration; it is not a measured performance optimum. Every later trace must
still pass terminal-health validation.

## 8. Current verification and boundary

The pure builder, schema, canonical storage, strict Phase A reader, and atomic command
are implemented. Tests cover valid selection, exact plan composition, rotation,
canonical round-trip, no-overwrite behavior, source and plan digests, and refusal when
Phase A does not bracket the transition.

A source-bound production campaign ran on `white-lion-node3` from commit
`025b188af247befb57d48cadd90111b1d34faacc`. All 180 planned runs sealed: 171 were
clean, nine detected explicit loss, and none were unqualified. The plan, selection,
and outcome SHA-256 values are respectively
`64d9c5dd5ac94fe4bd6d8be2c9fd2d48cb7e89553668305974505e45c1a61367`,
`a6a1f0c485eb2090657b3f08ee88f50f9f365257ccf252afda53791fb45deeeb`, and
`d68652157be4b8d8bea42916957c72197da31c835c0239d30ce4588caa3dd4b2`.
The verified archive is preserved on White Lion NFS and the research laptop. The
qualification analyzer was implemented test-first at commit `45a2777` before the
nine run-level losses were inspected. Its source-bound report retained 180 runs and
60 workload groups. Eleven of twelve settings qualified. Only 64 KiB with a 100 ms
drain interval lost events: all three sequential-2048 repetitions, all three
burst-256 repetitions, and all three exec-heavy-16 repetitions were detected
incomplete. No ABI rejection or userspace write failure occurred, and every loss
closed exactly between kernel-observed, submitted, and written counts.

The frozen rule selected 256 KiB with a 100 ms drain interval. This is the operating
profile for the next deterministic pilot, subject to a clean terminal health record
on every run. It is qualified only for the tested White Lion envelope and is not a
universal loss-free guarantee. The canonical analysis SHA-256 is
`5e92c18be04c3c778f9c56f29d714b9791e97ab2a7e6c09fc4f8f6db238a6c87` and its local
manifest SHA-256 is
`3e9c81b23d2c212caca745cae3a7e3aa83b62c9f11e612d26f7336a1262b71f0`.

## 9. Implementation traceability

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
| Read-only qualification and CLI | `src/ambit/process_sensor_boundary_analysis.py`, `src/ambit/process_sensor_boundary_analysis_cli.py` | `test_process_sensor_boundary_analysis.py` |

[Back to documentation index](README.md)
