# AMBIT Production Readiness and Release Gates

[Previous: Filesystem sensor semantics](17_filesystem_sensor_semantics.md) ·
[Documentation index](README.md) ·
[Next: Schema compatibility and normalization](19_schema_compatibility_and_normalization.md)

This document is the single readiness authority for the active AMBIT implementation.
It distinguishes code existence, platform qualification, integration, and experimental
readiness. Detailed historical evidence remains in the sensor and pilot documents;
this page records the current conclusion.

## Active execution boundary

Effective 2026-10-13, new pilot feature development is frozen. Pilot changes are
allowed only for correctness, evidence preservation, or migration into a generic
production interface. All seven source-bound channel admissions and the first White
Lion production compatibility epoch are now complete. The active critical path is
the joint seven-channel runtime, preservation/recovery, normalization and graph/state
integration, and finally contract and scientific-task/oracle acceptance. This
boundary is normative and is also recorded in the canonical research plan.

Schedule pressure may reduce secondary replication or the declared experiment scope.
It must not relax identity, loss accounting, immutable evidence, platform
qualification, or fail-closed acceptance.

## 1. Meaning of production-ready

In this project, *production-ready* means ready to collect defensible research data
within an explicitly frozen platform and topology. It does not mean a general-purpose
site service or support for every Linux, Slurm, or container configuration.

A component is production-ready for a declared scope only after all ten gates pass:

| Gate | Required evidence |
|---|---|
| G1 Semantics | Versioned observable, non-observables, identity rules, and failure meanings |
| G2 Implementation | Complete producer/adapter, strict decoder, storage, and terminal result |
| G3 Portable verification | Unit, adversarial, canonicalization, and malformed-input tests |
| G4 Linux build | Reproducible strict compilation on the target Linux toolchain |
| G5 Platform qualification | Positive, negative, scope, concurrency, and loss cells on the real platform |
| G6 Lifecycle | Readiness, bounded stop, drain, cancellation, timeout, crash, and partial-evidence handling |
| G7 Evidence | Private immutable artifacts, hashes, manifests, provenance, and explicit zero/failure outcomes |
| G8 Bundle integration | Frozen channel plan, terminal channel outcome, and bundle qualification |
| G9 Interpretation | Versioned normalization into canonical operations and supported graph assertions |
| G10 Operations | Reproducible runbook, compatibility manifest, cleanup, and recovery procedure |

Passing G1–G3 means **implemented**, not production-ready. Passing G1–G7 means
**platform-qualified**. A component becomes **experiment-ready** only after G8–G10.

```mermaid
stateDiagram-v2
    [*] --> Represented
    Represented --> Implemented: G1-G3 pass
    Implemented --> PlatformQualified: G4-G7 pass
    PlatformQualified --> Integrated: G8-G9 pass
    Integrated --> ExperimentReady: G10 passes
    Represented --> Rejected: semantics conflict
    Implemented --> Rejected: build or calibration failure
    PlatformQualified --> Quarantined: loss or lifecycle failure
    Integrated --> Quarantined: incompatible epoch
    Quarantined --> Implemented: corrected version, new evidence
    ExperimentReady --> Superseded: new schema or platform epoch
```

Failures never move old evidence forward. A correction creates new code, a new build,
and new qualification evidence while the failed evidence remains immutable.

## 2. Readiness labels

These exact labels are used throughout current documentation:

- **Historical:** preserved pre-AMBIT material; not accepted by current experiments.
- **Represented:** a schema or design can express the concept.
- **Implemented:** code and portable tests exist.
- **Production candidate:** intended runtime code exists but real qualification is incomplete.
- **Platform-qualified:** verified on a named platform for a frozen scope.
- **Integrated:** participates in the common bundle and derived graph.
- **Experiment-ready:** all ten gates pass for a named experiment epoch.
- **Planned:** required by the current design but implementation has not started.

These labels are monotonic only within one version and platform epoch. A kernel,
Slurm, runtime, schema, scope, or configuration change may require requalification.

## 3. Current component ledger

Status as of 2026-10-14, after the first independently preserved production
process/network/filesystem co-collection and the admitted seven-channel
compatibility package:

| Component | Current label | Passed gates | Qualified scope | Blocking work |
|---|---|---|---|---|
| Run artifacts and canonical storage | Implemented | G1–G3, most of G7 | Platform-independent schemas and private write-once files; completed pilot source can be preserved in a separate generic package | Compose the remaining production paths and qualify assembly on White Lion |
| Compatibility manifest | First seven-channel White Lion production package materialized and independently replayed | G1–G3, G7/G8 compatibility identity mechanics, portable G10 mechanics | Package `production-compatibility-package-20261014-001` admits all seven source-bound channels and freezes exact platform, normalizer, graph, and contract-evaluator identities. Run `production-compatibility-20261014-001` produced epoch `compatibility-sha256:6e0b661d…`, manifest SHA-256 `3f1cae3e…`, and plan SHA-256 `3c18b6e3…`. Manifest-last publication and second-process replay reject changed channel implementations and control substitution. | Execute all seven admitted channels in one production lifecycle and bind the resulting runtime evidence to this exact epoch |
| Pilot-to-generic package adapter | Implemented | G1–G3, partial G7 | Strict pilot process chain, v0.2 invocation manifest, complete byte-preserving source copy, generic controls, atomic publication, and pre-publication self-check | Add portable journal/workload semantic checks, real compatibility materialization, and White Lion acceptance |
| Independent evidence verifier | Implemented | G1–G3 | Re-hashes generic run controls, frozen inputs, collected evidence, and validation report; rejects symlinks; adapter self-check uses it before publication | Integrate durable report after production harvest; White Lion clean/tamper/interruption acceptance |
| Recovery classifier and portable CI | Implemented foundation; pilot negative cell platform-qualified | G1–G3 plus narrow G10 recovery acceptance | Read-only durable-milestone inspection; matching GitHub Actions and GitLab CI Python 3.10–3.12 plus package-boundary workflows; run 002 proves exact dual-sensor witness rejection, collector cleanup, retained private evidence, and no false success seal | Wire generic classification after package assembly and add cancellation, timeout, and restart cells |
| Process-lifecycle sensor | Fresh production build and 180-run platform boundary campaign qualified; preservation and source-bound admission passed; production process/network co-collection and remote preservation passed | Production G1–G8 for the two-channel process/network boundary; transferred-local replay remains | Builds `process-channel-production-wl-20261014-001` and `-002` were byte-identical. Campaign `process-channel-production-qualification-20261014-001` completed 180/180 classified runs: 171 clean, nine expected `detected-incomplete`, zero unqualified, eleven qualified settings, and selected 256 KiB/100 ms. Preservation verified 1,803 files and all 180 runs; archive SHA-256 is `d0cfffcc8c1130bb7690aa3802a6fc81299ce8e6ee09284b0d13caae07995339` and manifest SHA-256 is `7d0fd0618487bded7ecac68d5ad2df6d2347daad23eb59c8a1e19e9946fb5921`. Binding `process-channel-binding-20261014-001` verified and admits implementation digest `d9670985a2ad21e8fbb437ecd6feb2eaf7733eb1f2dc689f3cf60353d0b667fa`. Joint run `process-network-production-qualification-20261014-001` passed independent replay with two process events, five network events, and manifest `79b292b6…`. Its generic preservation package independently verified 45 archived files; archive SHA-256 is `7132fa48…` and preservation manifest SHA-256 is `51058dc8…`. The exact collector and BPF identities are `62bcd12c…` and `ddb3ece2…`. | Transfer and locally replay the joint archive, then extend the same lifecycle to filesystem rather than adding pilot behavior. |
| Slurm capture and reconciliation | Fresh narrow production source platform-qualified and preserved; independent replay/preservation, source-verifying reconciliation, and common source-bound admission implemented | G1–G7 for the frozen White Lion source, portable G8 admission boundary | Slurm 25.05.3; one ordinary batch job, one allocated host, one explicit step, final accounting. Fresh run `slurm-channel-production-qualification-20261014-003`, job `14154`, completed with exit `0:0`, explicit step component `0`, independent verification `pass`, and source manifest `bb172c9ceec6f3718c02c64ec69c9631758aa1910b06721f9af5bab3c0574387`. Its 28 source files passed no-rewrite preservation and archive replay in preservation `-v03`, with archive SHA-256 `795f43f905229247c77ddd1bc73e8987df4d01c0d0ff66760aa8b9e714d44a9b` and outer manifest SHA-256 `e79e30f3833b1465f6b45524d670f4bf82e9855c98e688719133a17969818daf`. The ordinary-user launcher owns a private barrier, captures live job/step before release and final accounting/job afterward, keeps failed attempts partial, cancels only its submitted job on pre-terminal failure, seals a canonical complete source manifest, and independently replays the package after publication. Submission uses `--export=NIL`; `NONE` is rejected because White Lion may hold it on failed site user-environment retrieval before readiness. Task completion and trace consistency remain separate. The reconciler verifies every sidecar/report/payload binding and preserves verified-empty final-job evidence. Admission requires the clean four-record/zero-loss result and binds the exact adapter, schemas, and codecs. | Admit run `-003` reconciliation as a new source-bound Slurm package, execute the adapter in the joint lifecycle, then integrate graph input; continue to reject arrays/requeue/heterogeneous jobs until separately qualified |
| Apptainer invocation qualification | Clean and wrong-digest paths platform-qualified; common-channel migration and source-bound admission passed on White Lion | G1–G8 for the narrow migration/admission boundary plus narrow G10 recovery acceptance | Apptainer 1.5.1; frozen SIF; qualified clean invocation; explicit manifest-bound `witness-executable-mismatch` rejection after independent hashing. Migration capture `apptainer-channel-capture-20261014-001` independently replayed the complete run-010 invocation against its strong task/process projection on `white-lion-node1`, preserved every source byte, and sealed manifest `8ed43604…`. Binding `apptainer-channel-binding-20261014-001` independently loaded the exact migration, schema, codec, projection, and outcome implementation with implementation digest `4f21379b…` and source-evidence digest `06e82609…`. | Execute the admitted channel in the joint production lifecycle, then integrate graph input; add missing/duplicate/changed-membership launch cells |
| Pilot harness v0.2 | RC1-qualified for the frozen pilot spine | G1–G9 plus three-repeat deterministic acceptance and narrow G10 witness-rejection recovery | Runs `rc1-001`/jobs `14146`, `rc1-002`/`14147`, and `rc1-003`/`14148` passed independent preservation, replay, and structural-equivalence checks | Compose the generic package; add cancellation, timeout, restart, and remaining sensor families before an experiment epoch |
| Process/task ancestry projection | Implemented and evidence-replayed | G1–G3, G9 for its narrow source set | Run 009/010 sealed process evidence | Compose with qualified invocation and resource operations in one graph version |
| Common sensor bundle v0.1 | Seven-channel source-bound White Lion plan admitted; typed joint activation/release ownership, native runtime construction, semantic event-package replay, event-stream terminal ownership, production-native Apptainer terminal capture, and external Slurm terminal observer, trusted launcher, and preservation boundary implemented locally | G1–G3; G8 plan admission mechanics; White Lion gate build/behavior boundary; portable activation/release and four-channel terminal failure accounting | The admitted package freezes seven channels and one compatibility epoch. The production subject, ready/release barrier, seven live precondition adapters, shell-free launcher, owned event-stream sessions, and credential/device snapshot bridge now compose through explicit activation and release transactions. The trusted evidence root and execution-identity-owned barrier root are disjoint: the dropped-privilege gate can exchange ready/release records but cannot write controls, receipts, or sensor evidence. Ready is retained canonically; release is sealed trusted-first and then published byte-identically to the pinned exchange. The fixed-member coordinator build is byte-reproducible, and the launcher pins that executable plus every platform executable, workload, compatibility input, channel control, and native runtime artifact before entering one ordinary-user allocation through a verified user-owned Slurm-step bridge. A holder run/job mismatch fails before cgroup entry and now reports both expected and observed identities, making stale-attempt diagnosis explicit without weakening the join. Only the Apptainer/gate child drops to the declared UID/GID, and it receives a minimal clean environment. Activation boundedly validates the gate record, derives its real cgroup-v2 target, reobserves the network subject, constructs the qualified native process/filesystem/network runtimes, captures the two snapshots, and unwinds only the owned prefix on failure. The returned ownership value cannot substitute sessions or child identity. Its terminal owner binds exit/timeout/wait failure to the exact release digest, drains network/filesystem/process, and retains independently recoverable captures after another terminal failure. Each event-stream package now replays its nested native manifest and provenance, reconstructs its canonical stream, and recomputes its outcome/report, rejecting manifest-consistent semantic substitution. It then seals and independently replays the exact production Apptainer receipt artifacts, release, compatibility manifest, live ancestry, mount namespace, launch plan, and workload observation without reusing pilot-migration artifact identities. The qualification oracle requires the trusted workload observation to be `exited` with exit code zero and no terminal channel failure; clean trace and service truth cannot substitute for task success. The compute-side Slurm handoff binds the release, workload observation, live scheduler receipt, subject, and compatibility epoch without claiming finality. The separate observer replays that chain, retains bounded accounting attempts, accepts only normalized terminal states, captures final controller state, reconciles all four scheduler sources, emits the common outcome, and self-verifies its manifest-complete package. Its preservation boundary replays the source before archiving and independently verifies every archived byte. Exit status remains separate from trace quality and is used only by this frozen qualification-task oracle, not as a general scientific correctness claim. This remains portable implementation evidence until the concrete launcher and observer are qualified on White Lion. | Execute the digest-pinned joint launcher; qualify clean, delayed-accounting, exhausted-accounting, substitution, final-job-empty, and preservation paths; then complete credential/device terminal paths, seal the all-seven bundle, and issue the resulting new compatibility epoch |
| Filesystem raw schema and storage | Implemented | G1–G3 | Fourteen representable operation kinds | Do not confuse representability with observed coverage |
| Filesystem `openat` collector and graph chain | Native collector and joint process/network/filesystem production runtime platform-qualified and preserved; RC1 pilot integration remains historical evidence | G1–G8 for the frozen White Lion producer and clean three-channel lifecycle | White Lion frozen build and 29-cell matrix; exact 256 KiB/1 ms descendant-scope setting. Binding `filesystem-channel-production-binding-20261014-001` passed with implementation digest `957e61ce…` and package seal `fad58efe…`. Joint run `process-network-filesystem-production-qualification-20261014-002` passed with two process, five network, and one filesystem event for the identical subject and cgroup. Preservation independently replayed 61 files; archive SHA-256 is `bc509259611e3c83b2420d5dc6c095306876f0d7cea2c0adcab12c212384dfed` and manifest SHA-256 is `991236093d2bcdf1d1a5a3a7afbead25ae4eef580432bd377560ed23363b86f6`. | Add lifecycle recovery cells and execute the remaining four snapshot channels under the same production job/invocation lifecycle. |
| Network/service sensor | Platform-qualified for the frozen exact-cgroup/single-DNS-subject production configuration; source-bound bundle admission materialized | G1–G7; narrow G8 admission package | White Lion build `network-channel-production-wl-20261014-003`, clean run `network-channel-production-qualification-20261014-003`, and lifecycle campaign `network-channel-lifecycle-qualification-20261014-001` passed independent replay. The clean package contains five loss-free events; all four declared lifecycle failures passed. Separate clean and lifecycle preservation archives passed remote and transferred-local verification. Binding `network-channel-binding-20261014-001` ties those evidence packages to the exact native build, runtime sources, and validators; all five artifacts and package seal `43dc46e99a0fb15bc19e67f3f09ee40714a78d00c21853ad824571c5324dc58c` reverified. This claim is limited to exact cgroup scope and one independently verified DNS subject/server port. | Independently replay the derived channel plan, then execute a joint production bundle with process lifecycle before normalization/process-binding/graph replay, recovery, and operations acceptance. Broader resolver topology and descendant-wide DNS attribution remain unsupported. |
| Credential-context channel | Narrow environment-presence lifecycle, preservation, and source-bound admission platform-qualified | G1–G8 for the declared environment-presence slice | Canonical snapshot annotations bind declared safe carrier labels, closed credential classes, production-native process-lifetime identity derived from boot ID/TGID/start ticks, trusted classification-manifest digest, and exact live subject-identity digest. Linux capture performs stable procfs reads, derives and optionally cross-checks the live cgroup-v2 identity, and emits neither environment names nor values. White Lion campaign `credential-context-qualification-20261014-001` passed one annotated `collected` cell and one healthy `collected-empty` cell; both atomic packages independently replayed and the evidence-wide synthetic-value scan passed. Its generic preservation package replayed all ten archived source files without rewriting the sealed `SHA256SUMS.root`; archive SHA-256 is `d2824c44fa01f77532c15e00114015d866096f89d6070a0571c0c341229f9004` and preservation manifest SHA-256 is `d0ab46ca6a59bbbf7bad658bfca43fd1f49675c1797bba71d6f23b41b96c105a`. Binding `credential-context-channel-binding-20261014-001` passed independent replay with configuration digest `b91bbc6a…`, implementation digest `89a3c480…`, source-evidence digest `ca851d3a…`, and validator digest `30a7aba3…`; its common adapter returned `verification=pass`. | Add finalized process-stream reconciliation, recovery cells, and non-environment carrier joins |
| Device/accelerator sensor | White Lion CPU-only applicability qualified, preserved, and source-bound; GPU platform qualification remains separate | G1–G3 and G8 for White Lion `cpu-not-applicable` | Canonical `ambit.device-accelerator-applicability-snapshot/v0.2` binds exact running-job Slurm JSON, GRES/TRES GPU allocation facts, stable cgroup/boot identity, exact live Slurm-job cgroup path/inode agreement, and classified Linux character-device identities. Failed discovery run `-002` and failed `--export=NONE` job `14149` remain negative evidence. Corrected `--export=NIL` job `14155`, run `device-accelerator-cpu-qualification-20261014-003`, passed capture and qualification with snapshot SHA-256 `7a239568…`, outcome SHA-256 `0ff142d8…`, and capture manifest SHA-256 `44c4539a…`; preservation and binding `device-accelerator-channel-binding-20261014-001` passed. The admitted configuration records `use_claimed=false`. | Execute the admitted CPU profile in the joint lifecycle; qualify `gpu-allocated-visible` only on the scheduler-managed GPU twin before any GPU capability or use claim |
| Workflow-state reconstruction | Production source emitter integrated locally; atomic replay package and immutable-runtime trusted launcher implemented; White Lion qualification pending | G1–G3 portable schema, codec, source sealing, reconstruction, negative semantics, write-once publication, loaded-source identity, and independent replay | State-change v0.2 has the complete nine-stage vocabulary and separate observed task-result family. The seven-channel coordinator now creates an append-only chronological journal, records content-derived proposals plus independently referenced Slurm/process/task observations, derives the canonical stream, and seals a closed four-file source only after the qualification task exits zero and validates successfully. Interruption retains a non-reusable `.partial` source. Replay proves source sequence, monotonic clock identity, controller executable/process identity, record IDs, canonical derivation, and terminal corroboration. The downstream package preserves the exact source stream, binds reconstructor identity, and rejects source/result/provenance substitution. | Run the updated immutable coordinator on White Lion, independently replay and preserve the emitted source, then bind its recorder and reconstructor identities into the next compatibility epoch |
| Task-authority contract/evaluator | Portable schema, canonical codecs, fail-closed evaluator, atomic source-bound replay packages, digest-gated trusted launchers, source-bound canonical/filesystem/network observation projection and assembly, process/Apptainer normalization and task binding, and controller-side scheduler-operation capture plus reproducible narrow zipapp build, trusted read-only query launcher, no-resume recovery, and cross-source scheduler binding package implemented | G1–G3 validation, deterministic contract/binding/support/report serialization, negative classification semantics, complete operation accounting, write-once publication, independent semantic replay, cross-channel source/identity uniqueness, and fixed-member byte-reproducible gateway packaging | Frozen rules match exact workflow stages, operation/resource types, initiator and resource identities, dynamic run bindings, required attributes, and occurrence limits. Results keep required, conditionally allowed, outside-contract, and unresolved distinct; attempted and exercised flags remain separate; missing required-rule coverage is explicit. Filesystem/network adapters recheck every operation/process binding and retain unresolved task identity. The process/Apptainer normalizer requires clean stopped process evidence, complete exec projection accounting, and exact invocation-to-exec identity agreement; it preserves executable paths as observed rather than canonical content identity. Its trusted launcher now imports from the immutable production zipapp, repeats all declared source digests during the materializer's stable reads, and binds the normalizer actually loaded by Python. The downstream operation binder independently replays that normalization package, confirms task identity only when operation/projection evidence agrees, materializes separate content-addressed support records, preserves unresolved attribution, and replays the binding package from the pinned runtime. The controller scheduler gateway records the immutable request before shell-free execution, binds distinct controller-caller and gateway process lifetimes by boot ID/PID/start ticks, rechecks both lifetimes, seals exact command/output/result bytes, and recomputes a single-source scheduler operation. Its fixed-member zipapp is built twice and accepted only when bytes agree. Its trusted query launcher pins all runtime inputs, executes one real ordinary-user read-only query, independently replays the sealed package, and proves canonical identities remain unresolved. Its no-resume recovery path accepts only exact durable write-prefixes, copies every retained byte, and emits an unknown attempt unless a sealed unpublished package independently replays. The cross-source binder confirms controller/job attribution only from exact process/task/clock and Slurm reconciliation agreement and emits standard authority binding/support sets. Each projection binds the projector actually loaded by Python. The assembler nests and replays all three projection packages, requires one run/contract-task/task-vertex identity, and rejects duplicate observation or source-operation identities before emitting evaluator input. The v0.3 evaluation package embeds and independently replays that complete assembly, derives its manifest identity from nested packaged bytes, checks the duplicate root stream byte-for-byte, reconstructs workflow state, and reruns evaluation. | Platform-qualify the controller gateway query, recovery, and cross-source binding launchers on White Lion; platform-qualify normalization and operation binding from the successful joint lifecycle; validate deterministic feasibility/inclusion/denial/perturbation/dynamic-binding/recovery cells; compatibility-bind and qualify assembly/evaluation |
| Experiment-readiness decision | Portable fail-closed G1–G10 ledger, deterministic evaluator, atomic source-verifying package, CLI, and immutable-runtime trusted-launcher playbook implemented | G1–G3 for the decision and package; portable G7/G10 mechanics | One compatibility epoch must contain every gate exactly once. A pass requires immutable evidence; a blocker requires a canonical reason; unknown or unreferenced artifacts are rejected. Creation and replay import only from a digest-pinned production zipapp and reject an evaluator identity that differs from the loaded module. Creation also compares the declared readiness-ledger digest with the bytes obtained by the CLI's stable read. The complete seven-channel compatibility epoch is now materialized, but that alone cannot satisfy runtime, task, or oracle gates. | Qualify the joint production lifecycle, bind the scientific task and oracle, then qualify clean/tamper/missing-evidence readiness paths |

**2026-10-19 joint-lifecycle Netlink boundary.** Earlier network qualification did
not admit every socket family encountered by the full seven-channel Apptainer
workload. Retained run `production-seven-channel-qualification-20261019-001`
observed 35 scoped `AF_NETLINK` operations as unsupported-family loss. Canonical
Netlink raw/datagram endpoint support is now implemented locally, but neither it nor
the joint network lifecycle is platform-qualified until a dedicated calibration and
loss-free joint run are preserved, replayed, and compatibility-bound.

**2026-10-19 message-syscall correlation gap.** The subsequent retained joint run
showed zero unsupported-family loss but incomplete generic-transfer accounting: the
producer had paired only `sendto`/`recvfrom`, whereas scoped Netlink activity also
uses `sendmsg`/`recvmsg`. It now correlates both syscall forms and reads the
kernel-updated `recvmsg` peer length at exit, rejecting ambiguous user-buffer races.
This is local implementation work only. A fresh platform calibration and loss-free
joint lifecycle remain required before the channel or compatibility epoch is updated.

**2026-10-19 inherited connected-peer boundary.** Retained run
`production-seven-channel-qualification-20261019-006` completed the workload with
clean process, filesystem, and DNS terminals, but the network terminal retained 41
transfer peer-resolution losses and seven shutdown candidate joins. The local
producer correction recovers IPv4, IPv6, Unix, and Netlink peers only from explicit
kernel connected state and excludes syscall exits never verified by a socket hook.
Connect-entry argument failures are deferred until that hook verifies the candidate,
so non-socket candidates do not create `pending_update_failures` either.
Userspace peer-read failures fall back only to a peer already verified at that
hook. Real unresolved peers remain loss. Focused portable regressions pass; a fresh
reproducible build and the full network qualification, preservation, binding,
compatibility, and seven-channel sequence remain open.

**2026-10-19 peer-optional receive and connect-address recovery boundary.** Fresh
network run `network-channel-production-qualification-20261019-011`, its clean and
lifecycle preservation packages, binding `network-channel-binding-20261019-011`,
and compatibility package `production-compatibility-package-20261019-007` all
passed. Retained joint run `production-seven-channel-qualification-20261019-007`
then reduced transfer peer-resolution misses from 41 to 10 and removed shutdown
join misses, while exposing seven verified connect candidates whose syscall-entry
userspace address read failed. The remaining ten receives either failed before a
source peer existed or deliberately supplied no source-address buffer; absence of
a remote endpoint is therefore evidence about those receive attempts, not record
loss. The raw, semantic, canonical, and graph validators now admit an absent remote
endpoint only for `receive`. Connect/accept/send/shutdown remain fail-closed. The
connect hook now retries the exact LSM-supplied kernel `sockaddr` and clears the
deferred entry failure only after canonical decoding succeeds. These are local
corrections pending a fresh reproducible build and complete White Lion sequence.
The first candidate build was retained as failed run
`network-channel-production-qualification-20261019-012`: Linux 5.15 rejected a
variable helper-read size derived from the signed LSM length. The recovery now
reads the address family with a fixed two-byte helper call and then reads only the
fixed family-specific IPv4, IPv6, or Netlink sockaddr extent. Unix abstract bytes
are copied one bounded byte at a time; pathname Unix continues to use the bounded
string helper. This avoids both the verifier-rejected variable size and an
unconditional 110-byte over-read across valid kernel storage.

The replacement build passed clean qualification
`network-channel-production-qualification-20261020-001`, its four-cell lifecycle
campaign and both preservation gates, binding, and compatibility materialization.
Retained joint run `production-seven-channel-qualification-20261020-001` then
exposed two remaining implementation disagreements: the C collector rejected one
otherwise complete peer-optional receive even though downstream schemas already
admitted it, and seven hook-verified connect candidates still failed the
unconditional maximum-size kernel read. The collector now applies the absent-remote
exception only to operation `receive`; all other peer-bearing operations remain
fail-closed. These final corrections are local and require a fresh complete White
Lion sequence.

That fresh network sequence passed through clean and lifecycle qualification,
preservation, binding `network-channel-binding-20261020-002`, and compatibility
package `production-compatibility-package-20261020-002`. Retained joint run
`production-seven-channel-qualification-20261020-002` made lifecycle-transfer
clean with 82 submitted, received, and written records and zero loss. Its remaining
failure was isolated to seven connect entry candidates: the userspace entry decoder
still requested the full 110-byte scratch extent for each shorter sockaddr, while
the corrected kernel-hook decoder was already bounded by family. The userspace
decoder now reads the two-byte family and only the exact IPv4, IPv6, Netlink, or
bounded Unix extent. This correction is local; a new reproducible build and complete
White Lion sequence remain required before a loss-free joint claim.

Retained rerun `production-seven-channel-qualification-20261020-003` increased the
clean lifecycle-transfer stream from 82 to 89 records, confirming that bounded user
reads recovered seven transfer operations, but connect/shutdown still retained the
same seven verified connect entry failures. Missing connect endpoints remain
fail-closed. The verified connect hook now records the sockaddr family in a separate
bounded recovery-failure ledger and retains genuinely unsupported families in their
existing ledger, without clearing or reclassifying the loss. A diagnostic rebuild
and rerun must establish the exact native family before any schema or
operation-vocabulary change is considered.

The subsequent sequence through network binding
`network-channel-binding-20261020-005`, compatibility package
`production-compatibility-package-20261020-005`, and retained joint run
`production-seven-channel-qualification-20261020-005` identified all seven
recovery failures as `AF_INET`. Family alone does not prove which remaining
decoder condition failed, so the producer now retains the exact hook address
length in a separate bounded diagnostic ledger. This instrumentation does not
clear loss or change endpoint semantics; another diagnostic platform run is
required before a decoder correction is admitted.

Retained diagnostic run `production-seven-channel-qualification-20261020-006`
then reported the exact pair `AF_INET`, length 128 for all seven failures. The
decoder's global 110-byte scratch ceiling was therefore rejecting a larger logical
sockaddr before its fixed 16-byte IPv4 read. That ceiling is now Unix-only;
fixed-width IPv4, IPv6, and Netlink paths still enforce their minimum sizes and
read exactly 16, 28, and 12 bytes. This correction is local pending another full
White Lion qualification sequence and a loss-free joint terminal.

The replacement sequence through network binding
`network-channel-binding-20261020-007` and compatibility package
`production-compatibility-package-20261020-007` passed. Retained joint run
`production-seven-channel-qualification-20261020-007` then sealed a clean
131-record network package: connect/shutdown 41, lifecycle-transfer 89, DNS one,
with zero loss, while the workload exited zero. The remaining terminal failure is
outside network materialization. Because the terminal owner previously reduced the
underlying materializer exception to a generic label, it now emits bounded
single-line cause details on trusted-launcher stderr without changing failure-code
or evidence schemas. A coordinator rerun must identify the remaining materializer
before the joint gate can pass.

Retained rerun `production-seven-channel-qualification-20261020-008` exercised
that diagnostic boundary and identified two integration call errors: the terminal
owner supplied four positional arguments to the keyword-only production Apptainer
capture and Slurm handoff APIs. Both calls now name every argument explicitly, and
the terminal-owner regression doubles are themselves keyword-only. This is a local
orchestration correction; run `-008` remains failed evidence and a fresh
compatibility package, coordinator build, holder, and joint run are required.

Joint run `production-seven-channel-qualification-20261020-009` subsequently
passed the in-allocation qualification and sealed its workflow-state source. The
first external Slurm observer attempt made no evidence changes because launcher
preflight requested the stale portable fixture path
`terminal/slurm-terminal-handoff.json` rather than the coordinator's canonical
`terminal/slurm-handoff`. The launcher default now matches the production writer;
external observation, common-bundle sealing, and preservation remain required.

After the corrected launcher produced and replayed a consistent one-attempt Slurm
terminal package, its first preservation attempt retained a `.partial` envelope:
the generic verifier incorrectly required the immutable source manifest to use the
envelope's lexical ordering, while the source producer deterministically orders
path components. Generic preservation now accepts producer-owned source order while
still requiring strict syntax, unique safe names, exact archive coverage, and every
digest; its own preservation manifest remains ordered. The original source and
failed `.partial` are not rewritten or reused.

The second preservation attempt passed for all 40 Slurm observer artifacts. Common
bundle assembly for run `production-seven-channel-qualification-20261020-009` then
failed closed before publication because its admitted plan still declared the
pilot-migration Apptainer artifact set while the production-native terminal emitted
its distinct release/receipt/ancestry/mount/launch/workload evidence set. The
Apptainer compatibility adapter now declares the production-native terminal IDs in
the common plan without relabeling the older qualification source. Because ready
and release bind the plan through the compatibility epoch, run `-009` and its
retained bundle staging cannot be repaired; a fresh compatibility package and joint
run are required.

The controller scheduler cross-source binder is now implemented locally. It embeds
and replays the gateway manifest and Slurm reconciliation report and confirms an
actor/job relationship only after exact process/task/clock, cluster, and job
agreement. The remaining gate is White Lion qualification of that binder, not its
portable implementation. Its package also emits the standard canonical-authority
binding and independent support sets, and portable end-to-end replay proves that a
confirmed `scheduler.submit` enters the existing authority projector with the exact
controller contract task rather than a synthetic scheduler-specific path.

The first two White Lion executions stopped before coordinator startup. Slurm
25.05.3 rejected `srun --uid=0`, then rejected a root-owned `srun` client entering
the ordinary user's allocation with `Access/permission denied`; both holders were
safely released and neither run is reusable. The corrected split bridge makes the
ordinary-user holder create the step, verifies its live process and cgroup identity,
then moves the root coordinator into that exact cgroup and corroborates membership.
It neither grants the HPC user privilege nor depends on unsupported Slurm options.

The following attempt entered the coordinator and exposed a deployment prerequisite:
the fixed `/var/lib/ambit/production/evidence` parent did not yet exist. The trusted
playbook now creates and verifies the root-owned mode-0700 production/evidence
parents while still requiring the per-run root to be absent. Portable terminal
composition also now binds ready/release, compatibility digest and epoch, canonical
plan mappings, and cluster/node/boot identity before qualifying exactly seven
outcomes. Neither change establishes joint White Lion qualification; a fresh job is
required because the failed holder was released.

The subsequent run reached activation and retained the exact cause: Apptainer could
not execute a gate referenced through a vanished build-tree pathname. The trusted
playbook now stages the digest-verified gate inside the unique per-run submission,
rechecks its type, ownership, mode, and SHA-256, and passes only that stable path.
The launcher independently verifies the gate digest before and after spawn, and its
top-level transaction error retains a bounded form of the underlying cause. These
are production-compatibility fixes, not qualification evidence; another fresh job
must pass the full lifecycle and external terminal observer.

The standalone terminal package is also implemented locally: it copies and replays
all seven native packages, the exact plan and compatibility identity, and the
ready/release chain; derives the common outcome and qualification; seals a closed
manifest; replays the staged result; and publishes only after that second pass.
Outer-manifest resealing cannot replace a native semantic verifier. Platform status
remains pending the fresh joint run and its post-allocation Slurm observer.

Its trusted packaging playbook is now implemented locally as well. The launcher
fixes every channel source path, requires the separate terminal Slurm observer,
pins the coordinator zipapp and every lifecycle control by SHA-256, refuses reuse
of a destination or matching retained staging tree, and runs both creation and
second-process replay without importing the mutable checkout. This does not change
the readiness label: White Lion execution, replay, and preservation are still
required.

| R/G/A/E/U measurements | Portable deterministic core and atomic source-bound package implemented; White Lion qualification pending | G1–G3 for the schema, canonical codec, set derivation, uncertainty, relation invariants, nested v0.3 authority replay, write-once publication, and immutable-runtime launcher | Concrete state/operation/resource/initiator/resource authority units; `R` from exact contract bindings, evidence-backed `G`, replayed `A`/`E`, and separately evidenced `U`. The package embeds and replays the complete task-authority package, digest-binds reachability and utility, binds the loaded measurer implementation, recomputes the result, and rejects re-sealed nested or result substitution. Partial reachability cannot produce `R-G` or `G-R`; missing bindings and unresolved observations prevent a qualified result. | Complete the successful joint lifecycle, supply source-bound reachability and task-oracle evidence, then run and preserve the measurement package on White Lion |
| Scientific CPU/GPU tasks | Planned | None | Current CSV task is an instrumentation pilot only | Application selection, task oracle, fault and contract |
| Current agent treatment | Historical implementation only | None in AMBIT | None | Rebuild after deterministic experiment path is reproducible |

Update on 2026-10-15: the bounded loopback DNS/TCP qualification service, joint
transaction, digest-pinned CLI/playbook, reproducible coordinator, and ordinary-user
allocation holder are implemented and portably tested. The post-allocation observer
now preserves the root-owned mode-0700 coordination source: the observer remains
root for trusted reads and derived-package publication, while only the pinned
`scontrol`/`sacct` subprocesses run under the declared non-root execution UID/GID,
with no supplementary groups and a fixed minimal environment. White Lion execution,
terminal observation, preservation, and recovery qualification remain mandatory;
the portable implementation does not upgrade the platform claim.

The common-bundle implementation now includes a fail-closed Linux release
transaction above the typed adapters. It derives event-stream activations from the
exact owned runtime sessions at transaction time, then combines those with the two
sealed snapshots and live Slurm/Apptainer inputs. Before the coordinator returns,
any failure aborts still-active collectors in network, filesystem, process order and
then terminates only the owned gated child; cleanup failures do not suppress the
original cause. This is portable implementation evidence, not G4–G10 platform
qualification. Terminal shutdown/sealing and complete White Lion lifecycle,
preservation, replay, and recovery remain open.

The readiness package is operated through
`python -m src.ambit.experiment_readiness_package_cli create` and independently
replayed with its `verify` action. `create` requires the canonical readiness input,
one explicit `--artifact-source ARTIFACT_ID PATH` binding for every ledger artifact,
the exact evaluator source, and a new absolute destination. A successfully verified
blocked package remains blocked; packaging is not a mechanism for promoting gates.

The production channel finalizer, clean-cell executor and independent validator,
canonical network operation schema, strict JSONL codec, clean-stream normalizer,
conservative task/process binder, lossless network-resource graph projector,
three-view pilot job graph v0.3 composer, and digest-bound atomic materializers are
implemented locally with portable coverage.
The binder accounts for every operation as exact task/process, process-only,
unresolved, or ambiguous. The graph projector retains socket, endpoint, DNS-name,
and resolved-address resources without discarding ambiguity. Every stage verifies
its exact upstream packages before publication. The composer leaves the qualified
filesystem-only v0.2 format unchanged and adds a new structural/filesystem/network
v0.3 package with deduplicated confirmed process mappings and complete accounting.
These components are not yet platform-qualified and therefore do not change the
channel's `not qualified` disposition. The multi-producer runtime, Linux backend,
controlled DNS/TCP workload, failure retention, exact native-capture manifest,
combined reproducible build, and four-cell real-process lifecycle failure campaign
are now locally implemented. Campaign-wide replay and no-replace archive
preservation, including safe-member and complete archived-source replay, are also
implemented locally. The immediate next gate is strict compilation and
combined clean-cell plus failure-lifecycle qualification on White Lion, before
derived-chain replay and bundle admission.
The failure gate distinguishes readiness failure from readiness-plus-cleanup
failure, identifies the producer responsible for the injected shutdown timeout,
and binds its readiness and stop limits into sealed provenance.

The DNS host-sensor calibration candidate is locally implemented through its fixed
binary ABI, cgroup ingress/egress join, native loss-accounting collector, strict
wire projection, deterministic server/workload truth, topology-bound execution,
independent comparison, sealed three-profile campaign, and reproducible build. It
also has a read-only verifier that recomputes each result from sealed raw evidence.
White Lion run `network-dns-calibration-20261013-004` passed all three cells, the
read-only raw-to-result campaign verifier, and remote plus transferred-local archive
verification. Its recursive evidence-manifest digest is
`2fbf93a24046edcfecc1d211354397a2379c6e0ad6dd1c3b00e2a112e138ed95`; its
preservation-manifest digest is
`e5d3ac2f4001a11c2412456b5405fbfbe814d8087919ea54c57d5904913c4b02`.

The network row's namespace action is now a platform-qualified narrow subset: a
digest-pinned Apptainer `--net --network none` cell, connect-only host collector,
static loopback workload, host/workload namespace-inode comparison, reproducible
build, and sealed contained-subject binding. The contained worker rendezvous is
verified against host `/proc`, moved into a dedicated AMBIT child cgroup, and checked
again before the collector is started there; launcher setup traffic is outside that
measurement boundary. Run `network-namespace-qualification-v03-20261013-002`
captured one clean identity-matched event and proved host namespace `4026531840`
distinct from contained namespace `4026532307`. Its recursive campaign digest is
`843619fcd12979fd91baeb1561532b0dacc8d4052674fbd364d6f6dc9c1d730c` and its remotely
and locally verified preservation digest is
`7a76fa3a32cee2e166834eae9ec56d45fe344bc8820298956de0287b12ff9b61`.

The frozen network loss/interruption action is now platform-qualified for its exact
two-cell boundary. Run `network-fault-qualification-v03-20261013-001` recorded
16,384 loss-cell entries/exits, 11 submitted/preserved events, and 16,373 explicitly
accounted ring reservation failures. Its interruption cell sealed direct
`/proc/PID/syscall` proof of in-flight x86-64 `connect(2)` and finalized one entry,
zero exits, and one pending operation. Both terminal records correctly remained
failed rather than falsely clean, while both qualification results passed. The
recursive campaign digest is
`1140ffccaee5f2d62ec33414f32b23448e26d3a89c2b29bd4bae52eb960f8eda` and the remotely
and locally verified preservation digest is
`49ad76855e779d94dab8076326cefcc5a352d198eda43f7c012387463c2a5c5c`.

No complete AMBIT experiment epoch is currently experiment-ready. The strongest
existing unit is the process/filesystem/Slurm/Apptainer pilot spine, which has passed
its narrow three-repeat RC1 gate but is not yet a complete sensor bundle.

## 4. Frozen RC1 scope

The first release candidate is deliberately narrow:

```text
one immutable run plan
    |
    +-- one Slurm cluster: white-lion
    +-- one ordinary batch job
    +-- one allocated compute host
    +-- one explicit srun step
    +-- one witness-qualified Apptainer invocation
    +-- one deterministic worker command
    +-- process + Slurm + Apptainer + filesystem evidence
    +-- independent preservation and deterministic replay
```

This is the **pilot-spine compatibility scope**, not the full seven-channel
experiment scope. Network-service, credential-context, and device-accelerator
producers remain outside RC1 and must be implemented and qualified before an
experiment epoch. They are not represented by invented empty outcomes.

RC1 rejects rather than guesses about:

- job arrays, heterogeneous jobs, federation, requeue, and elastic resize;
- more than one allocated host;
- more than one qualified container invocation;
- nested or unplanned steps;
- unsupported runtime or schema versions; and
- any sensor epoch without matching qualification evidence.

These are scope limits, not permanent architectural limits. A later version can add
them with new schemas and platform evidence.

## 5. RC1 component and evidence flow

```mermaid
flowchart TB
    Plan[Immutable run plan]
    Admin[External Ansible launcher<br/>trusted administrator]
    Coord[Per-node root coordinator]
    Proc[Process collector]
    Fs[Filesystem collector]
    Slurm[Slurm adapter]
    App[Apptainer qualifier]
    Bundle[Common bundle sealer]
    Norm[Versioned normalizers]
    Graph[Job graph v0.2]
    Verify[Evidence verifier]

    Plan --> Admin --> Coord
    Coord --> Proc --> Bundle
    Coord --> Fs --> Bundle
    Coord --> Slurm --> Bundle
    Coord --> App --> Bundle
    Bundle --> Norm --> Graph
    Bundle --> Verify
    Graph --> Verify
```

The controller and workload never configure these trusted components. They may cause
observable activity, but configuration, scope, versions, and evidence locations come
only from the frozen plan and trusted launcher.

## 6. Phase 0 through RC1 gates

```mermaid
flowchart LR
    P0[Phase 0\ncoherent specifications] --> P1[Foundation\nCI, compatibility, recovery]
    P1 --> P2[Existing spine\nprocess + Slurm + Apptainer]
    P2 --> P3[Filesystem\nqualification + integration]
    P3 --> RC[RC1 pilot spine\nthree clean deterministic repeats]
    RC --> NEW[Missing sensor implementation]
    NEW --> EXP[Experiment epoch\nseven channels + contracts]

    P0 -. blocks .-> P1
    P1 -. blocks .-> P2
    P2 -. blocks .-> P3
    P3 -. blocks .-> RC
    RC -. blocks .-> NEW
```

Pilot-spine RC1 acceptance requires three fresh deterministic runs from clean state
with:

1. unchanged source-bound artifact, task-input, and task-output bindings;
2. qualified Slurm, Apptainer, process, and filesystem outcomes for the frozen slice;
3. no unexplained loss, missing terminal state, unreadable archive, or partial
   directory;
4. identical structural classification, allowing only declared runtime identities,
   timestamps, and loss-free event-count variation to differ;
5. two byte-identical derivation replays from each immutable completed-node archive;
   and
6. successful independent verification of all node and shared-run preservation
   packages.

The gate passed on 2026-10-12. The canonical decision is
`ambit.pilot-rc1-repeat-acceptance/v0.1`, has disposition `qualified`, records
`compatibility_scope=pilot-spine` and `experiment_epoch_eligible=false`, and has
SHA-256 `a4dfe29c2d752727a8ce5afc613d1bbb369da2a71ce4e7abca392284d782e827`.
The exact inputs and replay rules are specified in
[pilot RC1 repeat acceptance](23_pilot_rc1_repeat_acceptance.md).

## 7. Explicitly deferred production work

The following do not block RC1 or the core paper:

- a permanent per-node daemon;
- a Slurm SPANK/job-container plugin;
- a general multi-site installer;
- support for arbitrary Slurm topologies;
- a universal container-runtime normalizer;
- Enroot as a full second-runtime treatment; and
- a public stable Python API for every calibration helper.

Deferral prevents site engineering from displacing measurement validity. The run-
scoped administrator harness remains acceptable only while its limitations are stated
and its complete lifecycle is independently verified.

## 8. Change-control rule

Any change to a producer, schema, target kernel, Slurm version, Apptainer version,
scope rule, buffer size, drain interval, hook set, normalizer, or graph policy creates
a new compatibility epoch. Existing raw evidence remains valid for its recorded
epoch but is not silently pooled with the new one.

The implemented Phase 1 compatibility, resumable verification, recovery, and CI boundary is
specified in [production foundation and recovery](21_production_foundation_and_recovery.md).
The implemented Phase 2 source-preserving assembly boundary is specified in
[pilot-to-generic package adapter](22_pilot_generic_package_adapter.md).
Portable implementation does not satisfy G10 until the production lifecycle uses
that boundary and its clean, rejected, and interrupted paths pass on White Lion.

## 9. Filesystem qualification gate passed on White Lion

The filesystem production candidate could move from G3 to G7 only through the frozen
29-cell campaign defined in
[filesystem sensor semantics](17_filesystem_sensor_semantics.md#16-frozen-production-qualification-campaign).
The campaign is deliberately one-node and sequential so that qualification tests
the sensor rather than campaign concurrency. Each cell proves cleanup before it can
be published; the aggregate outcome binds all 29 canonical result digests.

```text
local portable suite PASS
          |
          v
White Lion strict Linux build
          |
          v
29 real privileged cells on one compute node
          |
          +-- any cell fails --> retained .partial, component stays candidate
          |
          v
aggregate PASS + verified campaign checksums
          |
          v
G4-G7 platform qualification for the recorded compatibility epoch
```

Passing this gate did not by itself make the channel experiment-ready. Pilot
lifecycle integration, normalization, graph projection, and the three clean RC1
repeats subsequently passed for the pilot-spine scope. The complete seven-channel
bundle and remaining G10 work are still open.

Run `filesystem-sensor-qualification-20261009-004` passed this gate on
`white-lion-node3`. It sealed 29/29 passing cells, 29 result bindings, zero failures,
zero partial directories, and 263 verified campaign files. Its matrix digest is
`eab2e7c3d6c4ef72f5333b535e043855c1c17b2b51cc835a204cf246b52b9da0`; its outcome
digest is `3c0cf6faa4850b8b06659569166677581d80f4b19bdcebd817e9b9bb0863cbf3`.
The independent preservation package is readable and sealed by `SHA256SUMS` digest
`6df5d3f916a48020417d9ccb87a7d0f37814dffbc272f0dadb546d9128cd5f1d`.

## 10. Filesystem lifecycle integration checkpoint

The first clean dual-sensor lifecycle checkpoint is complete. Run
`ambit-identity-pilot-20261009-014`, job `14143`, started the qualified filesystem
and process collectors before releasing the batch gate, kept both alive through the
witness-qualified Apptainer invocation, stopped and evaluated both, and sealed their
manifest digests into one terminal-set record. The filesystem channel recorded 1,313
loss-free `openat` events; the process channel recorded 133 loss-free lifecycle
events. The deterministic task, invocation qualification, final Slurm accounting,
all 16 node archives, and the separately transferred shared-run archive passed.

This advances the filesystem channel through the first successful G8 lifecycle
composition for its recorded White Lion epoch. The subsequent source-bound replay
implements the narrow G9 `filesystem.open` normalization step and reproduces 1,313
records byte-identically. The following conservative join binds every operation to a
unique process, with exact task identity for 1,292 and explicit process-only identity
for 21. The pure graph-input stage then emits 1,313 assertions over 647 resources.
The source-bound manifest-last graph-input package also reproduces byte-identically.
Pure G9 composition with the structural graph is implemented and replayed. Sealed
composition/build accounting is also complete: two independent manifest-last
packages were byte-identical and account for all 2,026 included elements. The graph,
report, and manifest SHA-256 values are `48eb75b4…`, `1693ca2d…`, and `fa110a0e…`.
The narrow wrong-witness-digest recovery gate is closed by recovery run 002. The
three-repeat pilot-spine RC1 gate is also closed by jobs `14146`–`14148`. G10 as a
whole remains open: cancellation, timeout, restart, generic recovery-package
integration, the missing fixed sensor channels, and the full experiment compatibility
manifest are still required.

## 11. Three-repeat pilot-spine acceptance checkpoint

The three accepted runs used distinct run IDs, job IDs, nonces, preservation
packages, and runtime process identities while retaining identical frozen artifact
bindings and structural classifications.

| Run | Job | Process events | Filesystem events | Enriched filesystem objects | Shared preservation SHA-256 |
|---|---:|---:|---:|---:|---|
| `ambit-identity-pilot-20261012-rc1-001` | 14146 | 133 | 1,315 | 848 | `fc89363c…` |
| `ambit-identity-pilot-20261012-rc1-002` | 14147 | 133 | 1,328 | 861 | `b9cfd730…` |
| `ambit-identity-pilot-20261012-rc1-003` | 14148 | 133 | 1,321 | 854 | `646e16c3…` |

Each run produced one completed node and 15 `not-allocated` nodes, 16 readable node
archives, successful Slurm accounting, a qualified invocation, sealed loss-free
process and filesystem evidence, and two identical local derivation replays. The
event-count differences are expected workload/runtime observations; acceptance is
based on loss accounting and the invariant structural signature, not on forcing raw
event counts to match.

