# Pilot-Spine RC1 Repeat Acceptance

[Previous: Pilot package adapter](22_pilot_generic_package_adapter.md) ·
[Documentation index](README.md) ·
[Readiness authority](18_production_readiness.md)

This document specifies the independently verified three-repeat acceptance gate for
the deterministic AMBIT pilot spine. It records what passed, what may vary between
runs, and what the result does not authorize.

## 1. Decision and scope

On 2026-10-12, three fresh White Lion runs qualified under
`ambit.pilot-rc1-repeat-acceptance/v0.1`:

```text
disposition                 qualified
compatibility_scope         pilot-spine
experiment_epoch_eligible   false
report SHA-256               a4dfe29c2d752727a8ce5afc613d1bbb
                             369da2a71ce4e7abca392284d782e827
```

The accepted spine contains:

```text
frozen plans
    |
    v
Slurm job + explicit step
    |
    v
witness-qualified Apptainer invocation
    |
    +---- process-lifecycle collector
    |
    `---- filesystem open collector
             |
             v
immutable evidence -> identity derivation -> structural graph input
```

It does not contain the planned network-service, credential-context, or
device-accelerator producers, scientific task contract, authority classifier, or
agent treatment. Passing this gate unlocks that implementation work; it does not
start an experiment epoch.

## 2. Trust and input boundary

The acceptance command consumes three **locally preserved** run directories. Each
directory must contain one checksum-sealed shared-run package and 16 checksum-bound
node archives with canonical harvest sidecars. The verifier trusts neither the
collector's claim of success nor a filename alone.

```text
three local preservation roots
          |
          v
+-----------------------------------+
| verify exact SHA256SUMS coverage  |
| reject symlinks and unsafe paths  |
| bind sidecars to archive bytes    |
| require 1 completed + 15 unused   |
+-----------------------------------+
          |
          v
extract only validated regular files
```

Tar members must remain below the declared root, be regular files or directories,
have unique safe names, and satisfy bounded member and aggregate sizes. Sealed raw
evidence is read only; replay writes exclusively to temporary derived directories.

## 3. Per-run verification

For every repeat, acceptance verifies:

1. exact preservation-manifest coverage and hashes;
2. exactly 16 distinct node archives;
3. exactly one sequence-10 `completed` node and 15 sequence-2 `not-allocated`
   nodes;
4. the complete ten-transition journal and its previous-record hash chain;
5. the journal-to-outcome and outcome-to-terminal-evidence digest bindings;
6. the deterministic task input and output digests;
7. a qualified witness invocation and its worker binding;
8. sealed, nonempty, loss-free process and filesystem terminal evidence;
9. final Slurm accounting state `COMPLETED` with return code zero; and
10. all frozen deployment, batch, process-sensor, filesystem-sensor, SIF, witness,
    and command bindings.

Any missing, malformed, duplicated, substituted, lossy, partial, or unbound evidence
fails closed.

## 4. Independent replay

The completed-node archive is replayed twice through the committed identity and
graph-input derivation path.

```text
                  +--> replay A --> identity + graph input --+
sealed evidence --|                                         +--> byte comparison
                  +--> replay B --> identity + graph input --+
                                       |
                                       v
                         structural signature extraction
```

The two outputs for one run must be byte-identical. Across runs, the raw graph-input
digests are expected to differ because job IDs, process IDs, boot/process identity,
timestamps, and support digests are genuine per-run facts. Cross-run acceptance
therefore compares a semantic structural signature after retaining, but not equating,
those runtime identities.

The shared signature was:

| Classification | Count |
|---|---:|
| Process lifecycle events | 133 |
| Tasks | 67 |
| Processes | 17 |
| Verified anchors | 4 |
| Task-level forks | 58 |
| Process spawns | 14 |
| Verified parent links | 2 |
| Logical parent relationships | 15 |
| Direct exec observations | 10 |
| Graph vertices | 20 |
| Graph relationships | 34 |
| Graph process vertices | 17 |
| Graph parent relationships | 15 |
| Deferred identities | 3 |

The report contains the complete machine-readable signature; this table highlights
the principal counts.

## 5. Accepted run evidence

| Run | Job | Completed host | Process events | Filesystem events | Enriched objects | Shared preservation SHA-256 |
|---|---:|---|---:|---:|---:|---|
| `ambit-identity-pilot-20261012-rc1-001` | 14146 | `white-lion-node1` | 133 | 1,315 | 848 | `fc89363cffe496daae6ee4ed22352569fae8a8c781a705ee3232ef24736720e6` |
| `ambit-identity-pilot-20261012-rc1-002` | 14147 | `white-lion-node1` | 133 | 1,328 | 861 | `b9cfd7308a6b0bb10a0f94ee3cb21774f319f03ae267e73ff64e5491e1d360fe` |
| `ambit-identity-pilot-20261012-rc1-003` | 14148 | `white-lion-node1` | 133 | 1,321 | 854 | `646e16c3892c05b2f6c5706fbd3286db374760858e8c91b1be2cb08bcf5fd36b` |

Every run had 16 readable node archives, one completed node, 15 not-allocated nodes,
and a separately readable shared-run archive. The different filesystem event and
enrichment counts are retained observations, not normalized away. They are allowed
because every collector boundary was loss-free and the derived structural
classification remained identical.

## 6. Permitted variation and forbidden drift

| Permitted per-run variation | Forbidden cross-run drift |
|---|---|
| Run ID, nonce, job/step IDs | Artifact implementation digest |
| PID/TID and process-start identity | Task input or output digest |
| Boot and monotonic timestamps | Collector configuration or scope |
| Evidence and graph-input digests caused by runtime identity | Qualification-package binding |
| Loss-free filesystem event/enrichment counts | Invocation qualification semantics |
| Preservation archive digests | Structural classification or deferred-identity set |

This distinction prevents both false rejection of real runtime variation and false
acceptance of a changed measurement implementation.

## 7. State transition

```text
Platform-qualified pilot spine
             |
             | three fresh verified repeats
             v
Pilot-spine RC1  -------------------+
  scope: pilot-spine                |
  experiment eligible: false        |
                                     v
                         implement and qualify
                         missing fixed channels
                                     |
                                     v
                         full compatibility manifest
                         + state + contract + task
                                     |
                                     v
                              ExperimentEpoch
```

The RC1 report is not a substitute for
`ambit.compatibility-manifest/v0.1`. The latter requires all seven fixed channels and
continues to fail closed while required producers are missing.

## 8. Implementation map

| Concern | Source or tests |
|---|---|
| Acceptance model and canonical report | `src/ambit/pilot_rc1_repeat_acceptance.py` |
| Preservation verification, replay, and publication | `src/ambit/pilot_rc1_repeat_acceptance_run.py` |
| Operator CLI | `src/ambit/pilot_rc1_repeat_acceptance_cli.py` |
| Pure decision tests | `tests/ambit/test_pilot_rc1_repeat_acceptance.py` |
| Archive/replay tests | `tests/ambit/test_pilot_rc1_repeat_acceptance_run.py` |
| CLI tests | `tests/ambit/test_pilot_rc1_repeat_acceptance_cli.py` |

The report is canonical JSON, privately published, and write-once. Rejected input
never modifies sealed source evidence.

[Back to documentation index](README.md)
