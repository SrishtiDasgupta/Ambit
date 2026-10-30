# AMBIT Production Foundation, Verification, and Recovery

[Previous: Repository boundaries](20_repository_and_release_boundaries.md) ·
[Documentation index](README.md) · [Readiness authority](18_production_readiness.md) ·
[Next: Pilot package adapter](22_pilot_generic_package_adapter.md)

This document owns the Phase 1 foundation added after the Phase 0 coherence audit.
It specifies compatibility identity, independent evidence verification, CI tiers,
and recovery classification. The pilot-spine RC1 repeat gate has since passed; the
complete seven-channel compatibility-manifest gate has not.

## 1. Implemented scope

Phase 1 currently provides five platform-independent foundations:

1. `ambit.compatibility-manifest/v0.1`, an immutable description of the exact
   measurement implementation and target platform;
2. `ambit.evidence-verification-report/v0.1`, produced by an independent verifier
   that re-hashes the sealed package rather than trusting collector claims;
3. `ambit.run-recovery-inspection/v0.1`, a read-only state classifier that identifies
   the only safe next operator action; and
4. portable CI for Python 3.10–3.12 plus a distribution-boundary check; and
5. a fail-closed compatibility-manifest materializer that derives digests from
   real files and requires every channel qualification to bind the exact bundle
   plan, implementation, and retained qualification evidence.

Phase 1 ends at a platform-independent, resumable verification boundary. Phase 2
has now implemented the explicit, byte-preserving pilot-to-generic adapter described
in [document 22](22_pilot_generic_package_adapter.md). Remaining integration must:

- produce real qualification bindings for every fixed channel and use the
  materializer on the frozen bundle plan;
- invoke the verifier after harvest and preserve its report;
- use recovery inspection in the operator wrapper before any mutating action; and
- exercise interruption/restart paths on White Lion.

The first pilot-specific recovery acceptance boundary is implemented and qualified
on White Lion. `pilot_harness_recovery_wait_v01.yml` verifies a deliberately
mismatched witness-digest cell after both production collectors have started. It is
read-only: it checks the immutable journal, exact expected failure, cluster-wide
allocation vector, disappearance of the harness and both collector PIDs, retention
and privacy of failure-path evidence, graceful process-stream finalization, and
absence of success-only artifacts. This does not replace the generic recovery
classifier; it supplies the real pilot failure evidence that the later adapter and
classifier must preserve.

The current pilot uses `ambit.pilot-harness-outcome/v0.2`, while the independent
verifier consumes `ambit.run-outcome/v0.1`. Those schemas have different meanings.
Integration must add an explicit adapter/package assembly step; it must not rename,
overwrite, or reinterpret the qualified pilot outcome.

## 2. Trust separation

The collector is allowed to describe what it attempted to collect. It is not allowed
to be the sole authority that its own output is intact.

```text
  frozen plan + compatibility identity
                  |
                  v
        +--------------------+
        | trusted collectors |
        +--------------------+
                  |
                  v
    raw files + evidence manifest + outcome
                  |
                  |  read-only boundary
                  v
       +------------------------+
       | independent verifier   |
       | - decode control files |
       | - check run agreement  |
       | - re-hash every input  |
       | - re-hash evidence     |
       | - reject symlinks      |
       +------------------------+
                  |
          +-------+-------+
          |               |
          v               v
      VERIFIED         REJECTED
      immutable        immutable
```

The verifier never repairs, deletes, normalizes, or rewrites source evidence. A
rejected report remains useful evidence of a failed collection or preservation path.

## 3. Compatibility manifest

### 3.1 Per-run provenance

Each manifest binds:

- run ID and UTC creation time;
- exact Git commit;
- cluster, node, boot, kernel, and BTF identities;
- Slurm and Apptainer versions;
- fixed sensor-bundle identity and plan digest;
- all seven channels exactly once;
- each channel's producer, implementation digest, raw schema, configuration, scope,
  and qualification-evidence digest;
- normalizer implementations and source/target schemas;
- graph builder implementation and schema; and
- the contract evaluator and schema, when present.

The JSON codec accepts exact fields and canonical bytes only. Publication is private
mode `0600`, atomic, and write-once. Readers reject symlinks.

### 3.2 Fail-closed materialization

`src/ambit/compatibility_manifest_materializer.py` is the sole implemented path
from a bundle plan and qualification artifacts to a compatibility manifest. It does
not accept caller-supplied implementation or qualification digests as truth. It
opens real regular files without following final symlinks, checks that they remain
stable while read, and computes their SHA-256 values itself.

```text
 canonical seven-channel bundle plan
                 |
                 v
     +---------------------------+
     | for every fixed channel   |
     |                           |
     | real implementation file |----> computed implementation SHA-256
     | canonical qualification  |----> exact plan/producer/config/scope match
     | validator implementation |----> computed validator SHA-256 match
     | retained source evidence |----> computed evidence SHA-256 match
     +---------------------------+
                 |
                 | all seven present and qualified
                 v
 normalizer files + graph builder + optional evaluator
                 |
                 v
       compatibility-manifest.json
        (atomic, private, write-once)
```

Each `ambit.channel-qualification-binding/v0.1` record binds one channel name,
producer, implementation digest, raw schema, configuration digest, scope,
qualification run, validator identity and implementation digest, and retained
source-evidence digest. A failed qualification has
ordered failure codes and cannot be used to materialize a manifest. A missing file,
empty file, changed digest, noncanonical record, plan substitution, duplicate or
missing channel, or symbolic link stops publication.

This boundary is intentionally stricter than the bundle schema alone. The schema
can describe planned producers; the materializer proves that the exact producers
were built and qualified. As of 2026-10-09, the filesystem `openat` producer has
completed its production qualification matrix, but White Lion still cannot pass
this seven-channel gate because the always-on `network-service` and
`credential-context` producers do not yet exist. The correct result is therefore a
readiness failure, not a placeholder manifest.

The filesystem channel now has a concrete admission adapter for this boundary. It
supplies the exact `ChannelMaterializationSource` only after re-verifying the sealed
29-cell campaign, multi-component implementation manifest, validator manifest,
frozen configuration, and canonical source descriptor. That descriptor binds the
outer campaign seal, aggregate outcome, and all 29 per-cell seals. This closes the
earlier single-binary ambiguity but deliberately does not relax the requirement that
all seven channel sources exist before compatibility-manifest publication.

### 3.3 Measurement epoch

The manifest derives a stable `compatibility-sha256:<digest>` identity. The epoch
includes anything that can change observation or interpretation:

```text
  code + platform class + Slurm + Apptainer
       + channel implementations/configurations/scopes/qualification
       + normalizers + graph builder + contract evaluator
                               |
                               v
                    compatibility epoch ID
```

Run ID, capture time, boot ID, node name, and per-run bundle-plan digest remain
provenance but do not split repetitions that otherwise use the same measurement
configuration. Kernel release and BTF digest do split the epoch. Cross-epoch pooling
requires a separate documented equivalence decision; the software never infers it.

## 4. Evidence-package contract

The first generic package layout is:

```text
RUN_ROOT/
|-- run-plan.json
|-- compatibility-manifest.json
|-- input/...
|-- raw/...
|-- evidence-manifest.json
|-- validation.json                 # path is declared by run outcome
|-- run-outcome.json
`-- evidence-verification.json      # written only by independent verifier
```

Paths below `input/` and `raw/` are examples; the plan and manifest carry their exact
relative paths. Every path is normalized and confined to `RUN_ROOT`. The verifier
walks each path component using filesystem metadata and rejects symlinked or
non-regular inputs. It verifies:

1. the plan, manifest, outcome, and compatibility document decode;
2. plan/evidence/outcome run IDs and chronological constraints agree;
3. the compatibility run ID agrees;
4. the outcome binds the exact evidence-manifest bytes;
5. every frozen input digest matches;
6. every collected evidence file matches declared size and digest; and
7. the result-validation report matches its declared size and digest.

`collected`, `partial`, `missing`, and `error` remain distinct. The verifier does not
turn a missing or partial channel into healthy empty evidence.

Run the installed verifier as:

```bash
ambit-verify-evidence-v01 \
  /absolute/path/to/run \
  /absolute/path/to/run/evidence-verification.json \
  --verification-id verification-001
```

Exit status is `0` for verified, `2` for a durable rejected report, and `64` when the
invocation or required control boundary is unsafe and no valid report can be made.
The output is fixed at `RUN_ROOT/evidence-verification.json`. Repeating the command
with the same verification ID revalidates the entire package and returns the exact
existing report without rewriting it. A different verification ID is rejected.

## 5. Recovery state machine

Recovery is observation before mutation. The inspector never removes a partial file,
overwrites a milestone, or guesses that an interrupted stage completed.

```text
                    +---------+
                    |  EMPTY  |
                    +----+----+
                         | prepare
                         v
                   +-----------+
                   | PREPARING |  one preparation artifact exists
                   +-----+-----+
                         | complete preparation
                         v
                    +----------+
                    | PREPARED |
                    +----+-----+
                         | collect
                         v
               +-----------------+
               | EVIDENCE SEALED |
               +--------+--------+
                        | finalize outcome
                        v
                +----------------+
                | OUTCOME SEALED |
                +-------+--------+
                        | verify
                  +-----+------+
                  |            |
                  v            v
             +----------+  +----------+
             | VERIFIED |  | REJECTED |
             +----------+  +----------+

  any retained *.partial -----------> INTERRUPTED
  impossible order / unsafe file ---> INCONSISTENT
```

The safe actions for `INTERRUPTED` and `INCONSISTENT` are deliberately not automatic
cleanup. Partial evidence must first be preserved, and an interrupted attempt may
only be redispatched to a fresh destination; it is never resumed or mutated in
place. Inconsistent evidence requires operator investigation. The historical
`preserve-and-resume` enum spelling remains decodable for existing v0.1 records,
but new inspections emit `preserve-and-redispatch`. Inspect a directory with:

```bash
ambit-inspect-run-v01 /absolute/path/to/run
```

The command emits one canonical JSON object. It returns `2` for interrupted,
inconsistent, or rejected states, and `64` for an unsafe invocation root.

### 5.1 Pilot dual-sensor rejection acceptance

The first real recovery cell uses the qualified v0.2 pilot with one intentionally
incorrect declared witness SHA-256. All executable bytes remain unchanged. Candidate
location uses the frozen in-container witness executable target; the independently
computed executable digest is evaluated only after a complete stable capture. This
separation is required: selecting the candidate by the declared digest would make a
digest-mismatch qualification logically unreachable. The expected state sequence on
the allocated node is:

```text
started
  -> job-verified
  -> job-released                 both collectors active
  -> step-verified
  -> workload-released            witness may rendezvous; worker still blocked
  -> failed(invocation-rejected)  both collectors stopped first
```

The final failed record is sequence 7 and carries the sealed invocation-failure
evidence digest. Graceful collector shutdown atomically finalizes the process raw
stream from `process.jsonl.partial` to `process.jsonl`; this final filename does not
make the overall run successful or produce process terminal evidence. Filesystem raw
and terminal bytes remain retained; neither the dual terminal-set nor a successful
run outcome may exist. All non-allocated nodes must stop at sequence 2. The dedicated
recovery wait proves those facts before the existing harvester copies the failure
evidence.

Run `ambit-identity-pilot-20261012-recovery-001`, job `14144`, was an informative
but non-qualifying precursor. The pre-correction implementation selected candidates
by the declared digest, so its deliberately wrong digest produced
`invocation-qualification-or-evidence-failed` with no sealed failure-evidence digest.
The acceptance verifier correctly rejected that weaker result. The run remains
retained fail-closed evidence and must not be relabelled as the recovery acceptance
cell.

Run `ambit-identity-pilot-20261012-recovery-002`, job `14145`, is the qualifying
cell. It used corrected harness digest
`5b093261d2475cdfee81005a0a3fd25548a4cd1aeea8c76ec423e88133af94c3`.
`white-lion-node1` alone reached sequence-7 `failed` with
`failure_code=invocation-rejected`; the other 15 eligible nodes reached sequence-2
`not-allocated`. The rejected invocation evidence is bound by digest
`fc15adc1a40df8102bc7dd4db2beef19fefbafbda021c8212ec8372fd13b8ed0`
and records exactly `witness-executable-mismatch`. Both collector PIDs and the
harness PID disappeared. The process raw stream was atomically finalized, both
channels retained root-owned mode-`0600` failure-path bytes, and neither
`collector-terminal-set.json` nor `run-outcome.json` exists. Sixteen readable node
archives were harvested. The shared run and final Slurm accounting, including the
expected `FAILED`/`70` batch result, verify under `SHA256SUMS` digest
`199c1047efdc1172dc7e65a84640d4732a4b4c6499fd9f278a04863dc46d980f`.

## 6. CI and qualification tiers

CI does not replace target-platform qualification.

| Tier | Automation | Claim |
|---|---|---|
| Portable Python | GitHub Actions and GitLab CI on Python 3.10, 3.11, 3.12, with explicit Debian/Ubuntu C-contract dependencies | Schemas, codecs, pure coordination, adversarial tests, and unprivileged C boundary builds |
| Distribution boundary | GitHub Actions and GitLab CI wheel/sdist build | Active `src.ambit` included; historical packages excluded |
| Strict Linux build | White Lion build commands | C/eBPF compiles against the frozen toolchain and BTF |
| Platform behavior | White Lion calibration playbooks | Hook, scope, concurrency, loss, lifecycle behavior |
| RC acceptance | Three fresh deterministic runs | End-to-end repeatability in one compatibility epoch |

The portable local entry point is:

```bash
./scripts/check_ambit_portable_v01.sh
```

The workflows intentionally do not label generic GitHub- or GitLab-hosted Linux as
White Lion qualification. Privileged eBPF and Slurm/Apptainer behavior remain
explicit manual or controlled-runner gates.

## 7. Failure rules

- Existing final paths are never replaced.
- Symlinked control, input, or evidence files are rejected.
- A digest or size disagreement produces a rejected report.
- A malformed required control artifact prevents a trustworthy report and exits 64.
- Any `*.partial` file remains visible and forces the interrupted state.
- An interrupted tree is preserved unchanged; retry uses a fresh run and
  destination rather than resuming the original partial.
- A later verifier version creates a new report identity; it does not rewrite an old
  report.
- Verification establishes byte integrity and declared consistency. It does not by
  itself establish semantic sensor coverage or scientific validity.

## 8. Implementation map

| Concern | Source | Tests |
|---|---|---|
| Compatibility schema | `src/ambit/schemas/compatibility_manifest.py` | `test_compatibility_manifest.py` |
| Compatibility codec | `src/ambit/storage/json_compatibility_manifest.py` | `test_json_compatibility_manifest.py` |
| Evidence verifier | `src/ambit/evidence_package_verifier.py` | `test_evidence_package_verifier.py` |
| Resumable verification coordinator | `src/ambit/evidence_verification_coordinator.py` | `test_evidence_verification_coordinator.py` |
| Verification report | `src/ambit/schemas/evidence_verification.py`, `storage/json_evidence_verification.py` | `test_json_evidence_verification.py` |
| Verifier CLI | `src/ambit/evidence_package_verifier_cli.py` | `test_evidence_package_verifier_cli.py` |
| Recovery classifier | `src/ambit/run_recovery.py` | `test_run_recovery.py` |
| Recovery CLI | `src/ambit/run_recovery_cli.py` | `test_run_recovery_cli.py` |
| Pilot-to-generic adapter | `src/ambit/pilot_generic_package.py`, `pilot_generic_package_cli.py` | `test_pilot_generic_package.py`, `test_pilot_generic_package_cli.py` |
| Portable CI | `.github/workflows/ambit-portable.yml` | CI execution, `test_portable_ci_workflow.py` |

These Phase 1 foundations are **implemented** and portable-testable. The explicit
adapter is also implemented, but the complete path is not yet **integrated** because
real bundle-derived compatibility materialization and post-harvest operator wiring
remain. It becomes **White Lion verified** only after interrupted, rejected, clean,
and repeated acceptance runs are preserved on that platform.

## 9. Relationship to the qualified pilot-spine RC1

The three deterministic runs accepted on 2026-10-12 close the repeatability gate for
the process/filesystem/Slurm/Apptainer spine. They do not remove the materializer's
seven-channel requirement.

```text
pilot repeat report                    compatibility manifest
-------------------                    ----------------------
existing spine only                    all seven fixed channels
three-run reproducibility              complete measurement epoch
qualified                              blocked by missing producers
experiment_epoch_eligible=false        required before ExperimentEpoch
```

The distinction is fail-closed. The accepted repeat report allows implementation of
the previously deferred sensor families to begin. It cannot be passed to the generic
package verifier in place of `compatibility-manifest.json`, and no placeholder
channel digests may be added to bridge that gap.
