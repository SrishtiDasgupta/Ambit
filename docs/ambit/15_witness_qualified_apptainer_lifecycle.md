# Witness-Qualified Apptainer Lifecycle v0.2

[Previous: Deterministic identity pilot](14_slurm_apptainer_identity_pilot.md) ·
[Documentation index](README.md) ·
[White Lion operator runbook](../../deploy/ansible/README.md)

## 1. Purpose and status

This document is the normative design for AMBIT's v0.2 deterministic
Slurm–Apptainer pilot. It explains how AMBIT identifies one particular Apptainer
invocation before allowing the in-container worker to run.

The code path is **implemented and locally verified**. Its first complete White Lion
execution has not yet been performed. The earlier v0.1 distributed pilot remains
valid historical evidence and is not reinterpreted as v0.2 evidence.

v0.2 answers one narrow identity question:

> Which exact, independently observed process entered the expected SIF isolation
> boundary for this Slurm step and then became the deterministic worker?

It does not yet prove a general container vertex, container ancestry for arbitrary
processes, filesystem or network authority, agent identity, or task-authority excess.

## 2. Why v0.2 is separate

The v0.1 lifecycle safely identifies the Slurm job, explicit step, process scope,
task result, and process trace. It cannot identify an Apptainer invocation merely
from `/usr/bin/apptainer`, the SIF pathname, process names, UIDs, or cgroup proximity.

v0.2 adds a deliberately paused executable inside the SIF. The root harness observes
that executable independently, seals the observation, and only then releases it to
`exec` the worker. Because this changes the lifecycle and evidence contract, it uses
new schemas and a new command rather than silently extending v0.1.

```text
v0.1 evidence                              v0.2 additional evidence
------------------------------------       -----------------------------------
verified Slurm job                         exact SIF digest
verified explicit Slurm step               exact worker argument-vector digest
job-root-scoped process trace              static witness executable digest
task result + final accounting             stable witness /proc snapshot
                                            stable full step-cgroup membership
                                            namespace + mount observations
                                            sealed qualification decision
```

## 3. Version boundary

| Concern | v0.1 | v0.2 |
|---|---|---|
| Preparation command | `pilot_preparation_cli` | `pilot_preparation_v02_cli` |
| Batch-plan schema | `ambit.pilot-batch-plan/v0.1` | `ambit.pilot-batch-plan/v0.2` |
| Preparation manifest | `ambit.pilot-preparation-manifest/v0.1` | `ambit.pilot-preparation-manifest/v0.2` |
| Harness command | `coordinate-job` | `coordinate-job-v02` |
| Transition schema | `ambit.pilot-harness-transition/v0.1` | `ambit.pilot-harness-transition/v0.2` |
| Outcome schema | `ambit.pilot-harness-outcome/v0.1` | `ambit.pilot-harness-outcome/v0.2` |
| Successful terminal sequence | 9 | 10 |
| Invocation-qualified phase | forbidden | required |
| Invocation digest | forbidden | required from qualification through completion |

v0.1 serialization remains byte-compatible: its records do not gain a null v0.2
field. A journal may not change schema midway. The Ansible playbooks accept only
internally consistent command, transition, sequence, and outcome selections.

## 4. Trust and control boundaries

```text
 Ordinary user / measured execution          Root / trusted measurement
 ===================================          ==========================

 frozen batch script
        |
        v
  batch gate --ready------------------------> verify Slurm job + process
        ^                                            |
        | job-release                                v
        +------------------------------------- start eBPF collector
        |
        v
      srun
        |
        v
   step gate --ready-------------------------> verify Slurm step + process
        ^                                            |
        | workload-release                           v
        +------------------------------------- retain live collector
        |
        v
   Apptainer exec
        |
        v
 static witness --invocation-ready----------> scan exact step cgroup twice
        |                                     capture stable identities
        |                                     seal manifest-last evidence
        ^                                            |
        | invocation-release                         v
        +------------------------------------- publish only if qualified
        |
        v
 exec deterministic worker
```

The ready records are rendezvous markers. They tell the root harness when to inspect;
they do not prove identity. Platform and `/proc` evidence must agree independently.

The measured user may not choose the collector binary, BPF object, cgroup target,
ring capacity, drain interval, evidence directory, normalizer, or qualification
rules. The user does supply the ordinary Slurm submission, but only from the frozen,
digest-bound batch artifact after every root coordinator is ready.

## 5. Frozen preparation

The ordinary-user preparation command receives exact source paths and SHA-256
digests for:

- the static host gate;
- the witness-bearing v0.2 SIF;
- the static witness executable identity;
- the frozen task input;
- the root harness zipapp;
- the process collector;
- the BPF object;
- Python, `scontrol`, `sacct`, and `bpftool`; and
- the run ID, nonce, expected submitter UID, eligible nodes, and timeouts.

It builds the v0.2 batch plan first, then binds that plan digest into the deployment
plan. It does not create the run directory until every source has passed safe,
no-follow, stable reading and digest verification.

```text
                 all source checks pass?
                         |
                 +-------+-------+
                 |               |
                no              yes
                 |               |
                 v               v
       no run directory      create private run root
       no success claim              |
                                     v
                            freeze qualified inputs
                                     |
                                     v
                            materialize batch files
                                     |
                                     v
                            materialize Ansible inputs
                                     |
                                     v
                         publish preparation manifest last
                                     |
                                     v
                         independently reload and rebuild
                                     |
                          +----------+----------+
                          |                     |
                       mismatch               exact
                          |                     |
                          v                     v
                    retain failed run     verification=pass
                    never reuse ID        lifecycle=v0.2
```

Prepared files are immutable. A failed or partial run ID is evidence and is never
repaired in place or reused.

## 6. Frozen batch execution

The batch artifact fixes the complete nesting, including argument boundaries:

```text
sbatch pilot.sbatch
  `-- ambit-pilot-gate-v01 --mode job -- ...
        `-- srun ...
              `-- ambit-pilot-gate-v01 --mode step -- ...
                    `-- /usr/bin/apptainer exec
                          --cleanenv
                          --containall
                          --bind INPUT:ro
                          --bind OUTPUT:rw
                          --bind COORDINATION:rw
                          EXACT_SIF
                          /opt/ambit/bin/ambit-container-witness-v01
                            --run-id ...
                            --nonce ...
                            --invocation-ordinal 1
                            --sif-sha256 ...
                            --command-argv-sha256 ...
                            --
                            /opt/ambit/bin/pilot-csv-summary
                            /ambit/input/input.csv
                            /ambit/output/result.json
```

The invocation plan binds the SIF digest, witness digest, ordinal, canonical worker
argument vector, and argument-vector digest. The loader reconstructs this contract
from the frozen batch plan and rejects internal substitution.

## 7. Qualification rule

The root observer accepts an invocation only when all required facts agree:

1. the invocation-ready record matches the run, nonce, ordinal, SIF digest, and
   command digest;
2. the already verified step gate identifies one exact Slurm job and step root;
3. two complete step-cgroup scans have identical membership;
4. exactly one candidate has the expected static witness executable digest;
5. PID and process-start ticks remain stable during each observation;
6. the candidate stays inside the verified step cgroup;
7. stable UID, cgroup, executable, namespace, and mountinfo evidence is available;
8. the witness's mount namespace differs from the pre-Apptainer step gate; and
9. the complete evidence package and manifest are durable before release.

Missing, duplicate, escaped, unstable, or wrong-executable witnesses fail closed.
The witness marker alone never satisfies the rule.

## 8. v0.2 lifecycle state machine

```text
                           +------------------+
                           |     started      |
                           +---------+--------+
                                     |
                    +----------------+----------------+
                    |                                 |
             not allocated                       allocated
                    |                                 |
                    v                                 v
             [not-allocated]                    job-verified
                                                      |
                                                      v
                                               collector-active
                                                      |
                                                      v
                                                job-released
                                                      |
                                                      v
                                                step-verified
                                                      |
                                                      v
                                              workload-released
                                                      |
                                            inspect; do not run worker
                                                      |
                           +--------------------------+------------------+
                           |                                             |
                     rejected/error                                qualified
                           |                                             |
                           v                                             v
                  [failed | timed-out]                        invocation-qualified
                                                                         |
                                                                         v
                                                               workload-finished
                                                                         |
                                                                         v
                                                               collector-sealed
                                                                         |
                                                                         v
                                                                  [completed]
```

Every nonterminal phase may transition to `failed` or `timed-out`. A rejected or
timed-out invocation never publishes a valid release and never reaches workload
completion. The invocation-evidence digest first appears at
`invocation-qualified` and must remain byte-identical through `completed`.

## 9. Evidence chain

```text
invocation evidence files
        |
        v
apptainer-invocation-000001/manifest.json
        |
        | SHA-256
        v
invocation-qualified journal transition
        |
        | immutable hash chain
        v
workload-finished -> collector-sealed
        |
        v
run-outcome.json repeats invocation digest
        |
        | SHA-256
        v
completed journal transition
        |
        v
harvester re-hashes manifest and compares all three bindings
```

The invocation evidence directory contains the canonical invocation plan, ready
record, candidate and qualification records, membership discovery, stable gate and
witness snapshots, every observed peer, and a manifest written last. Raw `/proc`
bytes are retained rather than replaced by derived summaries.

## 10. Prepared and collected layout

```text
RUN_ID/
|-- qualified/
|   |-- ambit-pilot-gate-v01
|   |-- pilot-csv-summary-witness-v02.sif
|   `-- input_v01.csv
|-- input/
|   |-- pilot.sbatch
|   |-- pilot-batch-plan.json
|   `-- pilot-batch-manifest.json
|-- ansible-source/
|   |-- ambit-pilot-harness-v01.pyz
|   |-- pilot-harness-deployment-plan.json
|   |-- pilot-batch-plan.json
|   |-- ambit-process-collector-v01
|   `-- process_lifecycle_v01.bpf.o
|-- coordination/
|-- workload-output/
`-- pilot-preparation-manifest.json

/var/lib/ambit/pilot/evidence/RUN_ID/
|-- preflight/
|-- journal/
|-- job-verification/
|-- collector-active/
|-- step-verification/
|-- apptainer-invocation-000001/
|-- workload-completion-attempts/
|-- workload-completion/
|-- collector-terminal/
`-- run-outcome.json
```

Not every node has every directory. A non-allocated node ends after its sealed job
verification. Failed nodes retain only evidence reached before failure.

## 11. Administrator orchestration

Four playbooks keep administrator actions separate:

```text
preflight --> activation --> ordinary-user sbatch --> wait --> harvest
    |             |                    |                 |        |
 stage and     start one root       only job         read-only  verify and
 verify        coordinator/node     submission       barrier    copy evidence
```

No playbook submits the job. Collectors are host child processes, not additional
Slurm jobs. Only the coordinator on the allocated node starts a collector; other
eligible-node coordinators terminate as `not-allocated` after independent scheduler
verification.

For v0.2, the private Ansible variable file must select:

```yaml
ambit_pilot_coordinate_command: coordinate-job-v02
ambit_pilot_transition_schema: ambit.pilot-harness-transition/v0.2
ambit_pilot_outcome_schema: ambit.pilot-harness-outcome/v0.2
ambit_pilot_completed_sequence_number: 10
ambit_pilot_invocation_ordinal: 1
```

The exact operator commands are maintained in the
[White Lion runbook](../../deploy/ansible/README.md).

## 12. Failure semantics

| Condition | Durable result | Worker released? | Successful run? |
|---|---|---:|---:|
| Ready record never appears | `timed-out` journal | No | No |
| Ready binding differs | `failed` journal | No | No |
| Witness missing or duplicated | rejected invocation evidence + `failed` | No | No |
| Membership changes during scan | rejected invocation evidence + `failed` | No | No |
| Evidence cannot be sealed | `failed` | No | No |
| Release publication fails | `failed` | No | No |
| Worker or Slurm result fails | workload rejection + `failed` | Already released | No |
| Sensor loss or bad terminal health | collector rejection + `failed` | Already released | No |
| All checks pass | sequence-10 `completed` | Yes | Yes |

Task success and trace quality remain independent. A correct output cannot repair an
incomplete trace, and a clean trace cannot turn a failed task into a successful run.

## 13. Test and source traceability

| Boundary | Main implementation | Main tests |
|---|---|---|
| v0.2 batch contract | `pilot_batch_artifact_v02.py` | `test_pilot_batch_artifact_v02.py` |
| Preparation and storage | `pilot_preparation.py`, `pilot_preparation_v02_cli.py`, `storage/pilot_preparation_store.py` | `test_pilot_preparation.py`, `test_pilot_preparation_store.py` |
| Invocation observation | `pilot_apptainer_invocation_linux.py` | `test_pilot_apptainer_invocation_linux.py` |
| Qualification | `pilot_apptainer_invocation.py` | `test_pilot_apptainer_invocation.py` |
| Evidence sealing | `storage/pilot_harness_invocation_evidence_store.py` | `test_pilot_harness_invocation_evidence_store.py` |
| Coordination and release | `pilot_harness_invocation_coordinator.py` | `test_pilot_harness_invocation_coordinator.py` |
| Journal binding | `pilot_harness_invocation_transition.py` | `test_pilot_harness_invocation_transition.py` |
| v0.2 lifecycle | `pilot_harness_lifecycle.py` | `test_pilot_harness_lifecycle.py`, `test_pilot_harness_lifecycle_v02_contract.py` |
| Administrator boundary | `deploy/ansible/pilot_harness_*_v01.yml` | activation, wait, and harvest playbook tests |

The complete local AMBIT suite at this checkpoint is 1,472 passing tests with 34
expected platform-dependent skips. This is local implementation evidence, not a
substitute for the first full White Lion v0.2 run.

## 14. Next checkpoint

The next action is one fresh White Lion run using a new run ID and nonce. Acceptance
requires:

- preparation reports `lifecycle=v0.2` and `verification=pass`;
- all 16 eligible two-CPU nodes pass preflight and activation;
- exactly one node reaches sequence-10 `completed`;
- the other 15 nodes reach sequence-2 `not-allocated`;
- the invocation manifest digest agrees with the journal and outcome;
- task validation and terminal sensor health pass; and
- all node evidence, shared run artifacts, Slurm accounting, and local transfer
  checksums are preserved without mutation.

Only after this checkpoint may the invocation evidence be normalized into a
container-related graph identity. That later derivation must still distinguish a
trace-local Apptainer invocation from a general persistent container instance.
