# Witness-Qualified Apptainer Lifecycle v0.2

[Previous: Deterministic identity pilot](14_slurm_apptainer_identity_pilot.md) ·
[Documentation index](README.md) ·
[White Lion operator runbook](../../deploy/ansible/README.md)

## 1. Purpose and status

This document is the normative design for AMBIT's v0.2 deterministic
Slurm–Apptainer pilot. It explains how AMBIT identifies one particular Apptainer
invocation before allowing the in-container worker to run.

The code path is **implemented and White Lion verified**. Run `010`, Slurm job
`14139`, completed the first full v0.2 execution on 2026-10-08. The earlier v0.1
distributed pilot remains valid historical evidence and is not reinterpreted as
v0.2 evidence.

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
4. exactly one stable candidate has the frozen in-container witness executable
   target `/opt/ambit/bin/ambit-container-witness-v01`;
5. PID and process-start ticks remain stable during each observation;
6. the candidate stays inside the verified step cgroup;
7. stable UID, cgroup, executable, namespace, and mountinfo evidence is available;
8. the independently hashed candidate executable has the expected static witness
   digest from the invocation plan;
9. the witness's mount namespace differs from the pre-Apptainer step gate; and
10. the complete evidence package and manifest are durable before release.

Missing, duplicate, escaped, unstable, or wrong-executable witnesses fail closed.
The executable target is a candidate locator, not identity evidence. It never
satisfies the rule without the stable process capture, independently computed
executable digest, exact step scope, and namespace checks. Keeping candidate
location separate from digest qualification is also what makes a wrong declared
digest an observable, sealable rejection instead of an unclassified discovery
failure.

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
| Source-bound invocation projection | `pilot_apptainer_invocation_projection.py`, `pilot_apptainer_invocation_projection_run.py`, `storage/json_pilot_apptainer_invocation_projection.py` | `test_pilot_apptainer_invocation_projection.py`, `test_pilot_apptainer_invocation_projection_run.py` |

The complete local AMBIT suite before execution was 1,472 passing tests with 34
expected platform-dependent skips. The White Lion suite initially reported 1,488
passes, 17 expected platform-dependent skips, and one checkout-mode failure because
the Ansible wrapper was group-writable (`0775`). After restoring its required
`0755` mode, the focused wrapper test passed. This was a filesystem-mode correction,
not a source-code change.

## 14. First White Lion v0.2 result

Run `ambit-identity-pilot-20261008-010`, job `14139`, satisfied the predeclared
acceptance conditions:

- preparation reported `lifecycle=v0.2` and `verification=pass`;
- all 16 eligible two-CPU nodes passed preflight and activation;
- `white-lion-node1` alone reached sequence-10 `completed`;
- the other 15 nodes reached sequence-2 `not-allocated`;
- the invocation qualified with no failures and sealed 89 evidence files;
- its identity is
  `apptainer-invocation-sha256:20a3b09637ec4327a87cf66f8eeedd083e24a92f3e33b237013f14b9401b7222`;
- the process trace sealed 135 events with collector return code zero;
- the invocation manifest, journal, and outcome agree on digest
  `29660f87eed3796b97bd3679800f8beb58e3f93001715ff6601195eaa4c7f3a7`;
- all 16 local node archives are readable; and
- the transferred shared-run preservation bundle verifies with `SHA256SUMS` digest
  `9e16ab2032dc4b97276dce0699bbc599da8818de5970bd2e6221480944e5981e`.

## 15. Source-bound normalization contract

The local normalizer now binds the qualified invocation to the worker transition
without inventing a general persistent container:

```text
qualified invocation identity
          |
          v
root snapshot: PID + start time ----------------------------+
                                                            |
eBPF process: exact start identity OR observed fork identity+
          |                                                 |
          +-- one confirmed exec of declared worker --------+
                                                            |
                                                            v
                                       trace-local invocation projection
```

It fails closed when a manifest-bound digest or size disagrees, the qualification is
not clean, the witness lacks a strong verified-start or observed-birth process, the
worker exec is absent or ambiguous, its filename is truncated, or only another
process executed the same path. Exact agreement on the start-time identity is marked
`confirmed`. A root snapshot using PID/start time joined to an eBPF-observed birth of
the same boot/PID is marked `snapshot-to-fork-worker-exec-corroborated`; neither
identity is discarded. The output is canonical, private (`0600`), and write-once. It
preserves the invocation manifest and task/process projection digests so every later
graph assertion can cite both source families.

The complete local AMBIT suite after this increment is 1,486 passing tests with 34
expected platform-dependent skips. An unrestricted repository-wide test invocation
also reaches two legacy test modules that require the optional `openai` package; that
package is absent in the current local environment, so the authoritative AMBIT suite
is `pytest -q tests/ambit`.

## 16. Next checkpoint

Replay on preserved run `010` succeeded. The normalizer bound the qualified
invocation to eBPF process identity
`linux-process:40a16cbe-0803-4d0f-ae2b-b21eb259787a:76752:fork:81` and worker exec
sequence `83`, with binding `snapshot-to-fork-worker-exec-corroborated`. Preserve a
byte-identical reproduction under the committed correction, then add graph-input
schema v0.2 with one `apptainer-invocation` vertex and evidence-backed step/process
relationships. Executable identity and agent/controller identity remain deferred.

### 16.1 Production evidence migration

The qualified lifecycle now has a pilot-independent migration boundary. The adapter
does not rerun or weaken the pilot qualification. It verifies complete manifest
coverage and every declared digest and size, rejects symlinks and extra files,
decodes the canonical task/process projection, and replays the exact invocation join.
Only verified-start identity or snapshot-to-fork worker-exec corroboration is
admitted. The resulting `ambit.apptainer-invocation-observation/v0.1` record preserves
the invocation, image, command, worker, task, and source-digest bindings.

Publication copies every admitted source byte beneath `source/`, emits a common
`apptainer` channel outcome with one observed record and zero loss, and seals the
package recursively under `SHA256SUMS`. Independent verification re-hashes the whole
package and repeats the semantic replay. White Lion migration capture
`apptainer-channel-capture-20261014-001` replayed the preserved run-010 source on
`white-lion-node1`, admitted the corroborated worker-exec binding, and sealed
manifest SHA-256
`8ed436042d649cfac3cf50071f77979df6a8a78eac828e5819110b5ac8019b6c`.
Source-bound admission and joint production execution are still required, so this
does not yet establish a platform G8 result.

## 17. Dual-sensor lifecycle result

Run `ambit-identity-pilot-20261009-014`, job `14143`, extended the same
witness-qualified lifecycle with the source-bound filesystem channel. All 16
eligible nodes passed preflight and activation. `white-lion-node1` alone reached the
sequence-10 `completed` transition; the other 15 nodes sealed `not-allocated`.

The invocation qualified without failures as
`apptainer-invocation-sha256:6bb0ff557b36a4b4ab58077b161cd1250558743a86ce535332bd45a748a10627`.
The deterministic input and output were exact, the process channel sealed 133
events, and the filesystem channel sealed 1,313 events. Both terminal evaluators
returned zero failures. Their two immutable manifests are joined by the
`ambit.pilot-harness-dual-collector-terminal/v0.1` terminal-set record rather than by
an inferred timestamp relationship.

The run was harvested into 16 readable node archives. Its independently transferred
shared-run and Slurm-accounting package verifies under `SHA256SUMS` digest
`b78726acae13202df873f6e74d983245040cb7e308a228a9c14550ac693d9bac`.
This closes the first clean dual-sensor lifecycle checkpoint. Source-bound
filesystem normalization and graph projection remain separate downstream work.

## 18. Witness-rejection recovery result

Run `ambit-identity-pilot-20261012-recovery-002`, job `14145`, qualified the
negative lifecycle on White Lion:

```text
frozen wrong witness digest
             |
             v
stable witness capture --> independent executable hash --> mismatch evidence
                                                            |
                                                            v
                                                   invocation-rejected
                                                            |
                         +----------------------------------+----------------+
                         v                                                   v
             process collector stopped                         filesystem collector stopped
                         |                                                   |
                         +------------ retained private evidence ------------+
                                                            |
                                      no worker release, terminal set, or outcome
```

`white-lion-node1` alone recorded sequence-7 `failed`; the other 15 nodes recorded
sequence-2 `not-allocated`. The manifest-last rejection package is bound by SHA-256
`fc15adc1a40df8102bc7dd4db2beef19fefbafbda021c8212ec8372fd13b8ed0`
and names only `witness-executable-mismatch`. All three owned processes disappeared.
Graceful process-collector shutdown published `process.jsonl` and removed its
`.partial` name; that raw-file finalization is not a successful run seal. The
filesystem raw and terminal files remained private, while the success-only dual
terminal set and run outcome remained absent. Sixteen readable node archives and a
shared-run/accounting package were preserved; the latter has `SHA256SUMS` digest
`199c1047efdc1172dc7e65a84640d4732a4b4c6499fd9f278a04863dc46d980f`.
