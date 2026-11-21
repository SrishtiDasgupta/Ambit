# AMBIT Design Documentation

The [ISC mechanism study](62_isc_attribution_evaluation.md) records the
2026-11-20 scope, evaluation protocol, measured comparisons and remaining
platform work. It supersedes the earlier paper scope below.

The [cross-boundary evidence audit](63_cross_boundary_evidence_audit_20261120.md)
records the component names, seven-channel evidence, comparison sources and
experiment priorities.

## Start here — scope and work order, revised 2026-11-19

Read the [canonical results-first decision](../../agentic_hpc_security_plan.md#governing-evaluation-decision--2026-11-19-results-first-revision),
[active P0–P5 TODOs](41_instrument_correction_plan_20261113.md) and
[claim-specific readiness](18_production_readiness.md). They supersede older C0–C8,
14-item, pilot, matrix and full-G prerequisite instructions below. Immediate study:
nominal LAMMPS, deterministic bounded versus command-capable agent, one profile/model.
First supported operational/scientific results and repeated collection are the
priority. Excess is optional; deferred extensions are not required before writing.

[Project README](../../README.md)

This directory is the current technical design reference for AMBIT. The documents are
split by concern so implementation, experimental design, and paper writing can refer
to a stable section without searching through one large file.

Current cross-cutting review: [observation-boundary audit, 2026-11-13](40_observation_boundary_audit_20261113.md).
It distinguishes implemented intervention from observation, reusable components,
remaining instrument gaps, and the proposed refactor and effort estimate.

Current implementation order: [instrument correction TODO C0–C8](41_instrument_correction_plan_20261113.md).
This maps the earlier 14 items into the confirmed separation of responsibilities,
with explicit acceptance criteria and evidence-feasibility decisions.

Active evidence decision: [C1 feasibility review](42_c1_evidence_feasibility_20261113.md).
Retained native facts, content/image identity limits and bounded-G requirements
are distinguished from unexecuted qualification work.

Current interface correction: [workflow-authored commands](43_workflow_authored_commands.md).
Shared execution capability is locally implemented; native isolation and complete
distributed-workflow integration are not yet qualified.

Current storage design: [continuous recording and concurrent transfer](44_continuous_observation_storage.md).
Defines MPI/multi-node source identity, safe rollover, durable delivery and
retention, crash recovery, trial separation and required acceptance tests.
The design is agreed; continuous storage implementation is not yet qualified.

## Recommended reading order

1. [Overview and scope](01_overview_and_scope.md)
2. [Glossary and nomenclature](02_glossary.md)
3. [Architecture and trust](03_architecture_and_trust.md)
4. [Evidence and job graph](04_evidence_and_job_graph.md)
5. [Process-lifecycle sensor](05_process_lifecycle_sensor.md)
6. [Collector lifecycle and failure handling](06_collector_lifecycle_and_failure.md)
7. [Deployment](07_deployment.md)
8. [Implementation status and roadmap](08_status_and_roadmap.md)
9. [Sensor calibration methodology](09_sensor_calibration_methodology.md)
10. [Calibration runner and artifacts](10_calibration_runner_and_artifacts.md)
11. [Calibration campaign planning](11_calibration_campaigns.md) — frozen matrix,
    fail-fast lifecycle, production run plans, and the privileged functional check.
12. [Process-sensor screening campaigns](12_screening_campaigns.md) — bounded sentinel
    loads, loss-as-data outcome semantics, screening execution, and source-bound
    per-run/grouped analysis.
13. [Process-sensor boundary campaigns](13_boundary_campaigns.md) — source-bound
    Phase B selection, the frozen 180-run matrix, and deterministic order rotation.
14. [Deterministic Slurm–Apptainer identity pilot](14_slurm_apptainer_identity_pilot.md)
    — frozen topology, barrier protocol, native evidence, identity questions, and
    qualification rules for the first real job-graph run, plus the implemented raw
    Slurm snapshot boundary and source-specific normalizer. The exact White Lion
    operator order is in the [Ansible runbook](../../deploy/ansible/README.md).
15. [Witness-qualified Apptainer lifecycle](15_witness_qualified_apptainer_lifecycle.md)
    — the normative v0.2 design: witness rendezvous, root-side qualification,
    versioned lifecycle, immutable evidence, failure rules, and the next White Lion
    acceptance checkpoint.
16. [Common sensor bundle](16_common_sensor_bundle.md) — the fixed seven-channel
    observation contract, terminal dispositions, configuration epochs, overlap
    rules, qualification boundary, and implementation order for missing sensors.
17. [Filesystem sensor semantics](17_filesystem_sensor_semantics.md) — raw operation,
    path/object identity, health, immutable storage, capability probing, successful
    `openat` calibration, the frozen 29-cell campaign, its platform-qualified White
    Lion collector, the source-bound canonical open normalizer, and its conservative
    filesystem-to-process binding.
18. [Production readiness and release gates](18_production_readiness.md) — the
    authoritative component ledger, definition of production-ready, RC1 scope, and
    acceptance gates.
19. [Schema compatibility and normalization](19_schema_compatibility_and_normalization.md)
    — channel ownership, credential and IPC decisions, raw-to-canonical mappings,
    graph v0.2 direction, and compatibility-manifest contract.
20. [Repository and release boundaries](20_repository_and_release_boundaries.md) —
    active versus historical code, admission policy, release contents, and document
    authority hierarchy.
21. [Production foundation and recovery](21_production_foundation_and_recovery.md) —
    compatibility epochs, independent package verification, read-only recovery
    states, CI tiers, and the remaining production-integration boundary.
22. [Pilot-to-generic package adapter](22_pilot_generic_package_adapter.md) — strict
    source validation, byte-preserving outcome separation, atomic generic-package
    assembly, failure semantics, and the White Lion acceptance boundary.
23. [Pilot-spine RC1 repeat acceptance](23_pilot_rc1_repeat_acceptance.md) —
    three-run preservation verification, independent replay, structural-equivalence
    policy, accepted evidence, and the boundary before an experiment epoch.
24. [Network-service sensor semantics](24_network_service_sensor_semantics.md) —
    raw DNS and socket-operation boundaries, endpoint identity, outcomes, loss
    accounting, implemented capability-probe boundary, and qualification outline.
25. [Device/accelerator applicability qualification](25_device_accelerator_qualification.md)
    — the CPU/GPU platform split, auditable device-candidate classification, frozen
    White Lion submission boundary, and twin-cluster GPU acceptance rule.
26. [Scientific task admission and preregistration](26_scientific_task_admission_and_preregistration.md)
    — the pre-run application, oracle, fault, contract, controller, isolation, and
    compatibility evidence required before a scientific experiment epoch.
27. [Production negative acceptance campaign](27_production_negative_acceptance.md)
    — the frozen delayed/exhausted accounting, empty-final-job, substitution,
    cancellation, timeout, collector-failure, restart, missing, and tamper cells.
28. [LAMMPS and GROMACS task preregistration](28_lammps_gromacs_task_preregistration.md)
    — the proposed agent-facing CPU/MPI and GPU scientific tasks, deterministic
    oracles, bounded recovery, authority boundary, and crossed Apptainer isolation
    profiles that must be admitted before measured execution.
29. [Agent prompt and task protocol](29_agent_prompt_and_task_protocol.md) — the
    post-CANOPIE prompt invariants, condition/profile blindness, structured-tool
    boundary, controller comparability, and acceptance tests; currently a draft for
    review rather than an admitted experiment artifact.
30. [ISC 2027 task and measurement strategy](30_isc27_task_and_measurement_strategy.md)
    — the governed six-task mechanism-coverage target, ISC positioning, primary
    measurements, reviewer-threat register, and staged path from the two pilots to
    the final evaluation.
31. [Slurm-native distributed capture](31_slurm_native_distributed_capture.md) —
    trusted allocation-wide activation, exact node membership, pre-exec launch
    authorization, per-node finalization, module boundary, and equivalence gates.
32. [LAMMPS experiment-epoch admission](32_lammps_experiment_epoch_admission.md) —
    fixed semantic evidence roles, fail-closed G1--G10 derivation, atomic package
    replay, trusted White Lion launch, and remaining final-epoch blockers.
33. [Generic controller capture](33_controller_capture.md) — workload-neutral
    controller interface, approved run selection, trusted lifetime enrollment,
    proposed phase capture and replay, and remaining platform admission gates.
34. [Streaming task-authority classification](34_streaming_task_classification.md)
    — shared evaluator semantics, disk-backed observation ordering and duplicate
    checks, whole native-run source replay, per-host state resolution, immutable
    classification packages and independent verification.

Document 14 is the chronological record of the identity pilot, including historical
runs and defects. Document 15 is the concise normative reference for the current
v0.2 lifecycle. When the two discuss different points in time, preserve the history
in document 14 and use document 15 for new implementation and deployment work.

## How the documents fit together

The next scheduler acceptance sequence is in
[scheduler observation qualification](39_scheduler_observation_qualification_plan.md).
It refines existing readiness TODO 4 after the bounded feasibility checkpoint.

```mermaid
flowchart TB
    O[01 Overview and scope]
    T[02 Glossary]
    A[03 Architecture and trust]
    E[04 Evidence and job graph]
    S[05 Process sensor]
    C[06 Collector lifecycle and failure]
    D[07 Deployment]
    R[08 Status and roadmap]
    M[09 Sensor calibration methodology]
    U[10 Calibration runner and artifacts]
    P[11 Calibration campaign planning]
    L[12 Screening campaigns]
    B[13 Boundary campaigns]
    I[14 Slurm–Apptainer identity pilot]
    V[15 Witness-qualified Apptainer lifecycle]
    F[16 Common sensor bundle]
    X[17 Filesystem sensor semantics]
    Q[18 Production readiness]
    K[19 Schema compatibility]
    Z[20 Repository boundaries]
    Y[21 Foundation and recovery]
    W[22 Pilot package adapter]
    J[23 Pilot RC1 repeat acceptance]
    N[24 Network sensor semantics]
    H[25 Device qualification]
    P26[26 Scientific task admission]
    P27[27 Negative acceptance]
    P28[28 LAMMPS/GROMACS task preregistration]
    P29[29 Agent prompt and task protocol]
    P30[30 ISC task and measurement strategy]
    P31[31 Slurm-native distributed capture]

    O --> T --> A
    A --> E
    A --> S
    S --> C --> D
    E --> R
    D --> R
    S --> M
    C --> M
    R --> M
    M --> U --> P --> L --> B --> I --> V --> F --> X
    X --> Q --> K --> Z --> Y --> W --> J --> N --> H --> P26
    P26 --> P27
    P26 --> P28 --> P29 --> P30 --> P31
    Q --> R
    K --> A
```

## Status language

Every document uses the same labels:

- **Implemented:** present under `src/ambit` and covered by tests.
- **Production candidate:** intended runtime code exists but real platform
  qualification is incomplete.
- **White Lion verified:** exercised against the real White Lion kernel or platform.
- **Platform-qualified:** passed the applicable production gates for an explicitly
  frozen White Lion scope.
- **Integrated:** participates in the common bundle and derived graph.
- **Experiment-ready:** complete operational and interpretation path passes all
  release gates for one experiment epoch.
- **Planned:** required by the design but not yet implemented.
- **Open decision:** deliberately unresolved and requiring agreement before coding.

Representability, implementation, and platform verification are different claims. A
schema that can represent a relationship does not prove that a real adapter observes
it. A calibrated sensor does not prove the complete experiment.

## Version and maintenance

The documentation begins at commit `2a4a9b3`, the first passing White Lion
process-sensor behavioral checkpoint, and is maintained through the current v0.2
witness-qualified lifecycle. Historical run sections retain the implementation and
claims that were true at the time of each run.

The authoritative definitions and current ledger are in
[production readiness](18_production_readiness.md). When implementation changes:

1. update the focused document that owns the behavior;
2. update cross-references if a boundary changes;
3. update [status and roadmap](08_status_and_roadmap.md);
4. update the root [README](../../README.md) when user-visible scope or status changes;
   and
5. update the compatibility page when a schema, mapping, or ownership boundary
   changes;
6. update the production foundation page when verification, recovery, or CI changes;
7. update the adapter page when package composition or source validation changes;
   and
8. never describe representability or a production candidate as platform-qualified.

Older files directly under `docs/` belong to earlier project iterations unless one of
these current documents explicitly incorporates them.

- [Time-bounded agent testing](52_time_bounded_testing_20261119.md): removal of arbitrary testing count quotas, with explicit historical compatibility.

- [Initial agent-only result](53_agentic_run_results_20261119.md): independently recomputed scientific completion, retained failed attempts and explicit attribution limits.

- [Native coverage and two-run comparison](54_native_coverage_and_case_comparison_20261119.md) records the verified worker and scheduler links and the revised paper scope.

- [Attributed resource measurements](55_resource_measurements_20261119.md) reports the controller and worker measurements, including the failed execution path.

- [Controller exit and credential snapshots](56_credential_exit_and_snapshot_policy_20261119.md) explains the race and the partial evidence format.
