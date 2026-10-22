# Production Negative Acceptance Campaign

[Previous: Scientific task admission and preregistration](26_scientific_task_admission_and_preregistration.md) ·
[Documentation index](README.md) ·
[Production readiness](18_production_readiness.md)

This document freezes the remaining production negative and recovery cells required
before an AMBIT compatibility epoch can pass G8--G10. It composes existing
production interfaces; it does not add pilot behavior or enlarge any sensor's
observability claim.

## 1. Scope and evidence rule

The clean seven-channel run proves the success path only. Negative acceptance must
prove that missing, late, conflicting, interrupted, or substituted evidence cannot
produce a false qualified package or experiment-ready decision.

Every cell uses a fresh run or destination identity. A failed attempt and its
`.partial` evidence remain immutable. No cell repairs, deletes, reseals, or reuses a
failed destination. The campaign report records the exact compatibility epoch,
runtime zipapp, Python interpreter, fault fixture where applicable, source package,
expected durable phase, observed durable phase, and verifier result.

A qualification-only fault fixture must be a regular non-symlink executable with a
declared SHA-256 digest. It may qualify fail-closed observer behavior, but it cannot
establish facts about scheduler latency, accounting durability, or site behavior.
Those claims require native Slurm observations.

## 2. Frozen minimum matrix

| Cell | Injection boundary | Required result | Evidence retained | Qualification scope |
|---|---|---|---|---|
| N01 delayed terminal accounting | External observer receives at least one nonterminal `sacct` result before a terminal result | Package publishes only after the terminal attempt; every attempt is retained and replayed | All raw and normalized accounting attempts, selected attempt, reconciliation, package manifest | Observer retry/selection semantics; native Slurm latency only when no proxy is used |
| N02 exhausted terminal accounting | Every bounded accounting attempt is nonterminal | No terminal package or channel outcome; `.partial/failure.json` names `terminal-accounting-not-observed` and exact attempt count | Every raw and normalized attempt plus failure record | Observer exhaustion and no-false-success semantics |
| N03 verified-empty final job | Terminal `sacct` evidence is consistent and final `scontrol show job` is empty | Reconciliation remains `consistent`; verified absence is preserved rather than invented as a job record | Empty raw snapshot, rejected normalization report with `snapshot-not-matched`, no normalized observation, reconciliation support | Final-controller disappearance semantics; native retention only without a proxy |
| N04 terminal source substitution | A pinned command, handoff, compatibility manifest, or cited source changes between stable reads or before publication | Creation fails closed; no final package; changed source is identified only by bounded reason code | Unchanged source evidence plus private failed destination when created | TOCTOU and implementation/source pinning |
| N05 pre-release cancellation | The owned allocation is cancelled before workload release | No release exists; only the submitted job is cancelled; collectors are stopped in reverse ownership order; the trusted coordinator returns to its exact pre-join cgroup before `scancel`; partial evidence is retained | Submission identity, cancellation result, activation/cleanup evidence, verified controller-cgroup transition, no release | Owned-resource cancellation and pre-release cleanup |
| N06 workload timeout | The exact released child exceeds the frozen terminal deadline | Only that child is terminated; execution records `timeout`; all recoverable channel finalizers run; task correctness remains separate | Workload execution, collector terminals, available channel packages, failure aggregation | Post-release timeout and bounded cleanup |
| N07 collector terminal failure | One owned event-stream collector fails shutdown or emits an invalid terminal token while other sources are recoverable | Overall trace is not qualified; all independent finalizers still run; no false clean outcome | Failing collector diagnostic plus every recoverable terminal artifact | Failure aggregation and loss accounting |
| N08 interrupted publication and restart | Process stops after a declared durable milestone but before final publication | Read-only recovery classifies exact phase; original partial is unchanged; no resume mutates it; redispatch requires a fresh destination | Original partial tree, recovery report, optional separately published recovery package | Restart/no-resume policy and durable-milestone classification |
| N09 missing evidence | One required file or manifest member is absent before package or readiness evaluation | Package/readiness evaluation is blocked with a canonical missing-evidence reason; no qualified seal | Remaining immutable sources and blocked decision | Completeness and fail-closed G7--G10 accounting |
| N10 manifest-consistent substitution | An attacker changes a nested artifact and recomputes an outer checksum manifest | Semantic replay rejects the package because source, implementation, nested manifest, or derived result disagrees | Substituted test copy only; original evidence unchanged | Semantic replay beyond checksum self-consistency |

All ten cells are mandatory. N01 and N03 must state whether their source is native or
fixture-driven. N02 may use a fixture because waiting for an unbounded real
accounting failure is neither deterministic nor operationally responsible. N04 and
N10 operate only on disposable copies or fresh qualification fixtures; sealed
production evidence is never modified to create a test.

## 3. Existing implementation coverage

The following behavior already has portable regression coverage and must be reused:

- `production_slurm_terminal_observer` retains delayed attempts, fails closed on
  exhaustion, accepts a verified-empty final controller snapshot, and rejects
  post-publication substitution;
- the seven-channel release coordinator rejects changed compatibility, command, and
  channel-precondition evidence before release;
- the terminal lifecycle distinguishes workload timeout, observation failure, and
  collector/finalizer failures while attempting independent recovery;
- generic recovery is read-only and classifies durable milestones without resuming
  the original partial;
- sensor-bundle, workflow-state, runtime-identity, operation, projection, assembly,
  task-authority, measurement, and readiness packages reject missing, extra,
  substituted, or re-sealed semantic sources.

Portable regression evidence is necessary but not sufficient. Each cell still needs
one frozen launcher request and one retained White Lion result for the applicable
production boundary. Native site-behavior claims are limited to cells exercised
through the real site command rather than a qualification fixture.

The versioned campaign control boundary is now implemented in
`production_negative_acceptance.py` and
`production_negative_acceptance_package.py`. The plan fixes all ten cells in order,
their permitted evidence source classes, and their only accepted outcomes. A result
binds the exact evidence schema, evidence digest, and verifier implementation digest.
The manifest-last package copies every cited evidence byte and every declared
cell-verifier implementation, binds the loaded campaign evaluator implementation,
recomputes the report during replay, and rejects missing, duplicate, extra, changed,
or checksum-consistently substituted content. Its focused regressions pass. This is
an implemented portable boundary; it does not replace the White Lion cell
executions. The first cell-specific verifier slice is implemented for N01--N04:
N01 requires a retained nonterminal accounting prefix followed by the selected
terminal attempt; N02 validates the canonical exhaustion failure plus every raw and
normalized nonterminal attempt in the unchanged partial tree; and N03 requires a
consistent reconciliation, a successful empty final-job snapshot, the exact
`snapshot-not-matched` rejection report, and the absence of a normalized observation.
Each emits a canonical receipt binding all attempt observation digests and the source
package or partial-tree manifest. N04 additionally requires a canonical source-change
failure record and retained unequal before/after command bytes. A manifest-last
N01--N04 cell package copies the
complete source tree and verifier implementation, replays the copied evidence before
publication, and repeats that replay during verification. Their focused semantic,
copied-source package, and CLI regressions pass. They remain platform-unqualified
until their White Lion executions pass. The N04 command-substitution slice
retains exact before/after executable bytes plus a canonical bounded failure record
in the unpublished partial and independently replays those unequal digests; its
focused semantic, copied-source package, and CLI regressions pass. Other N04 source
classes need implementation only if they are later claimed.

The source-fixture boundary for those four cells is now implemented separately from
the cell package. It starts from one retained real coordination chain and performs
the real `sacct` query as the declared allocation identity. N01 changes only the
first returned accounting state to nonterminal; N02 changes every bounded attempt
to nonterminal; N03 supplies the declared successful empty final-job response; and
N04 changes only a temporary copied command after collection. The observer seals
the exact fixture generator, original `scontrol` and `sacct` bytes, and canonical
fixture provenance inside the final or retained partial source tree. Replay checks
those bytes against the loaded generator before applying the cell verifier. The
root-only CLI and single-node Ansible launcher pin the runtime and every source
control, require unused destinations, and emit the exact source declarations needed
by the package launcher. Focused tests pass; no White Lion claim is made until that
launcher and subsequent package/preservation steps pass there.

White Lion fixture campaign
`production-negative-slurm-fixture-qualification-20261021-004` and package campaign
`production-negative-slurm-qualification-20261021-001` qualified N01--N04 against
retained clean run `production-seven-channel-qualification-20261020-011`:

| Cell | Required and observed outcome | Package manifest | Preserved archive | Preservation manifest |
|---|---|---|---|---|
| N01 | `published-after-terminal-retry` | `d888920c4dfcf45f5973ad800d0242f21143337c385ff035e908f5559544a96d` | `4274e707ffa1776cbf055d5934f614fa8a6310098bdf59ce5be757809074f75e` | `0d04d405dd098baaee3fac1f25e6c8fd46ab8223397d12bbb5437b09ef1e11c4` |
| N02 | `partial-terminal-accounting-not-observed` | `ab8e36a0398bc92553acbf861370eca781904345e084e3296dc4d78047649519` | `dd189924be0b91c99bb2e151f9fb3cf9a5224ae1067a296e5c5214ea7006f69c` | `fa82898f1e411bafe07d905f5c1e4403118693516517fe56ceb55eef5222991d` |
| N03 | `consistent-with-empty-final-job` | `b4850f5423efbf1cf4e166789fe75da0547901cc2552327c60a689726ee63563` | `05f90835ce7b2877be968f73402151e4c42f96730473af2dd0d1b45d527daca2` | `49d5e88c98fe7c809a0f1a4f1c026346019129442bc380945768fd15b38cd31b` |
| N04 | `creation-rejected-source-changed` | `ac819c76516d57e821285b2520856463907919620216be8354c278f3609a2646` | `cf310a350f49cce16e0cb76358a5e4b5b2080727faf4cd00e46dff2ed5b4069e` | `df92f167be19ca3e275059d8b7e31fabee746cada7f66873cb6a8ed07ef7d618` |

All four passed root replay, evidence-owner replay, byte-complete preservation, and
archive replay. Their claim remains fixture-bounded: N01 does not measure native
accounting delay, N02 does not claim a native accounting outage, N03 does not measure
native controller retention, and N04 changes only its temporary command copy.

The portable N09/N10 mutation boundary is also implemented and its focused library
and CLI regressions pass. It first semantically replays a source-bound N01 package,
copies every byte into separate baseline and faulted trees, and never writes the
source package. N09 removes exactly one required package member and requires replay
to stop at the closed root-member-set boundary with canonical reason
`missing-required-package-member`. N10 changes a nested provenance source,
recomputes the faulted copy's outer checksum manifest, and requires replay to pass
transport consistency but fail nested semantics with canonical reason
`nested-semantic-source-disagreement`. The receipt binds both tree manifests and
all three loaded verifier implementations. This proves only the disposable-copy
mechanism: the N01 package is a portable fixture, not the production target named by
the N09/N10 campaign claim. The corresponding production cells therefore use the
seven-channel bundle/readiness boundary and an independently replayable production
package, as recorded below. N07 has cell-specific native fault injection, semantic
verifier logic, and verified preservation; N01--N04 are qualified and preserved at
their declared fixture boundary.

The N06 implementation now freezes a workload completion mode rather than treating
timeout as an accidental launcher failure. The ordinary qualification workload keeps
its existing exit-after-truth behavior by default; the N06 launcher adds the exact
`--hold-after-truth` argument, allowing the workload deadline to terminate only the
released child after its deterministic truth and network activity have completed.
The source-bound package requires a `TIMED_OUT` execution, matching release and
Slurm-handoff digests, clean zero-loss process/filesystem/network replay, a collected
timed-out Apptainer channel, the exact recoverable-finalizer set, and explicit
`not-evaluated-workload-timeout` task correctness. Its manifest-last package binds
the loaded verifier and rejects source or verifier substitution. The single-node
launcher reuses the exact seven-channel lifecycle through a narrow argv/environment
extension, then replays the result as root and evidence owner. A separate
preservation launcher performs semantic replay before byte-complete archival. These
mechanics passed fresh White Lion qualification
`production-negative-timeout-qualification-20261021-001`, job `14212`, with the
frozen seven-second deadline. Root and evidence-owner replay agreed on native
outcome `timeout-with-recoverable-finalization`, evidence digest `7d07ceb7…`, and
package manifest `44c7b7ea…`. Preservation
`production-negative-timeout-n06-preservation-20261021-001` archived 55 files and
passed semantic, byte-complete, and evidence-owner replay with archive
`57139af3…` and preservation manifest `ad608d5d…`. N06 is individually qualified
and preserved. N07 run
`production-negative-collector-failure-qualification-20261021-001`, job `14213`,
also passed at the native collector-terminal boundary: the exact owned
`socket-lifecycle-transfer` collector received `SIGKILL`, the overall trace remained
unqualified, and filesystem, process, Apptainer, Slurm handoff, and workload
execution remained independently replayable. Root/evidence-owner replay agreed on
evidence digest `c2732b4d…` and package manifest `f4d6e4d3…`. Its 51-file
preservation passed with archive `b2b17075…` and manifest `7afb2802…`. All ten cells
are now individually qualified and preserved; exact-ten-cell aggregation remains
open and no G10 pass is claimed.

The exact-ten assembly boundary is now implemented without a hand-authored results
file. It accepts the ten source packages only in frozen N01--N10 order, semantically
replays each package through its cell-specific loaded verifier, requires the replayed
cell and source class to agree with the frozen plan, and obtains evidence and
verifier bytes only from that verified package. It then invokes the existing atomic
campaign packager, which requires every result exactly once and independently
recomputes the report. The single-node trusted launcher pins every source-package
manifest, the compatibility manifest, production zipapp, Python interpreter,
campaign evaluator, assembler, packager, and all family verifiers. It creates the
canonical plan from the declared compatibility-manifest digest and replays the final
package as root and evidence owner. Focused semantic and launcher regressions are
implemented. This is not a platform qualification claim until a fresh reproducible
runtime, the required final clean lifecycle, White Lion exact-ten execution, and
preservation all pass.

The first White Lion assembly attempts also exercised the heterogeneous receipt
boundary rather than producing a campaign. Attempt `-001` correctly rejected the
older N09/N10 receipts because their preserved sensor-bundle verifier differed from
the current N08 target implementation. N09/N10 were therefore requalified and
preserved against the final clean bundle without altering the old evidence. Attempt
`-002` then exposed a local assembler routing defect: N06 and N07 intentionally seal
their canonical evidence below `source/timeout-evidence.json` and
`source/collector-failure-evidence.json`, while the assembler assumed every family
used root `negative-cell-evidence.json`. The assembler now selects the frozen
family-specific evidence path and retains digest comparison against the replayed
cell result. Focused regression coverage uses the heterogeneous production layout;
a fresh build and White Lion exact-ten attempt remain required.

Corrected campaign `production-negative-acceptance-qualification-20261022-003`
subsequently replayed all ten sources and passed creation, root replay, and
evidence-owner replay with ten passed cells, zero failed cells, and aggregate
manifest SHA-256 `27afa6e361580f82bc7c68247cf289a99ed94ab7dfeef69ec2bc68350d4c1d51`.
This closes the exact-ten qualification step. A dedicated preservation launcher now
pins the same ten source manifests, runtime, evaluator, assembler, packager, and
family verifiers; it semantically replays the aggregate before archiving, verifies
every archived byte, and replays the published envelope as the evidence owner.
Preservation and subsequent G10 binding remain required before claiming G10.

The production-bound portable layer now exercises the actual seven-channel package
schema and its fixed semantic replay. It copies a qualified sensor bundle before
making either change. N09 removes `controls/workload-release.json`, reseals the
copy's outer manifest, and accepts only the production control-set rejection. N10
changes `channels/process-lifecycle/process.jsonl`, reseals the outer manifest, and
accepts only native process-channel semantic replay rejection. Focused package and
CLI regressions pass. This closes the local production-schema implementation gap;
the trusted launcher is now implemented and pins the baseline manifest, runtime,
target verifier, fault verifier, and CLI before creating and independently replaying
both cells. It also replays the sealed receipts as the evidence owner.

White Lion campaign `production-negative-sensor-bundle-qualification-20261021-003`
qualified both cells against retained bundle
`production-seven-channel-qualification-20261020-011`:

| Cell | Required and observed outcome | Receipt manifest | Preserved archive | Preservation manifest |
|---|---|---|---|---|
| N09 | `blocked-missing-evidence` | `bee96a2766699f1592ce990e495453c23d628b7b5c8807d9505b4a2654c19c36` | `6ce8f9d0deafb76c24add06e9ad2d1f2e9e5c499231755502002a84c9cbf25f0` | `b9badc908d84cd25771144e988d387988c755cbfec95a0c6d4335debdd2ae252` |
| N10 | `semantic-replay-rejected-substitution` | `9141d4b177d644015d03806678caa4cac268363ac59130b9e41c5c71f483a883` | `d31f3586c4f2ff2edfb36d2b2a3d363af10b82b87461df5110cdac0f518f0fb2` | `e49c6b0f93fcf6e6a8c3ab34844e841190901530056eb12ded26fb9251474e35` |

The N09 and N10 preservations archived 220 and 221 files respectively and passed
semantic replay, generic archive verification, and evidence-owner replay. This is
cell evidence, not a complete campaign: N07 and exact-ten-cell aggregation
remain required before the G10 adapter may produce a pass.

The N05 implementation exposes pre-release ownership cleanup as a typed transaction.
It records the fixed reverse ownership order `network`, `filesystem`, `process`,
`apptainer` and separates stopped, already-inactive, and failed owners. The canonical
`ambit.production-negative-cancellation-evidence/v0.1` receipt accepts only a complete
zero-failure cleanup, absence of both trusted and barrier workload-release files,
exact digest-bound `scancel <owned-job-id>` execution with exit zero, and normalized
terminal state `CANCELLED`. The cleanup primitive deliberately performs no scheduler
action, so the source transaction must retain cleanup before cancellation. Portable
lifecycle and canonical-codec regressions cover ordered cleanup and fail-closed
receipt validation. The native source transaction now verifies both canonical
workload-ready copies, refuses any existing release before mutation, durably records
cleanup before invoking exact-job cancellation, retains exact command bytes, accepts
only source-bound normalized final accounting, rechecks release absence, and leaves
an immutable `.partial` after any post-cleanup failure. The coordinator must not
issue `scancel` while it remains in the target step cgroup: it records its exact
pre-join process lifetime and cgroup, joins the verified step for activation, stops
all owned lifetimes, returns that same lifetime to the original cgroup, corroborates
the transition through procfs, and only then cancels the job. Independent replay
requires the canonical transition record and rejects a coordinator still inside the
cancelled cgroup. N05 remains unqualified until
its source package, launcher, replay, White Lion execution, and preservation pass.
The terminal-accounting adapter is now implemented: it runs bounded canonical
final-accounting snapshots, normalizes and retains every attempt, retries nonterminal
or rejected observations, accepts only the exact run, cluster, job, source kind, and
state `CANCELLED`, and rejects a changed `sacct` implementation. Portable retry and
exhaustion regressions do not establish a platform claim. Independent source replay
now verifies the copied workload-ready and `scancel` bytes, cleanup and command
records, closed attempt sequence, every raw sidecar/stdout/stderr binding, every
normalization report, and the unique final `CANCELLED` observation. The enclosing
cell package copies the complete source tree, binds the loaded source verifier,
derives the sole native-platform `cancelled-before-release` result, replays the
copied source, and publishes its checksum manifest last. Changed copied evidence,
changed verifier bytes, and reused final or partial destinations fail closed. The
package CLI now creates and independently replays the
source-bound package. A separate authority-bearing in-allocation CLI reuses the
frozen seven-channel activation contract, performs no workload release, stops the
owned lifetimes, cancels only the verified job, observes bounded terminal
accounting, and packages the result. The single-node trusted launcher pins the
runtime, Slurm commands, compatibility inputs, native collectors, verifier, and both
CLIs; it requires the holder-release file to remain absent and replays the package
as root and as its evidence owner. Corrected White Lion attempt
`production-negative-cancellation-qualification-20261021-002`, job `14211`, passed
with one terminal-accounting attempt, native outcome `cancelled-before-release`,
evidence digest `2f46ff44…`, and package manifest `cb588a6f…`. The dedicated
preservation launcher semantically replays that package before archive creation and
then requires generic byte replay plus evidence-owner replay. Preservation
`production-negative-cancellation-n05-preservation-20261021-002` passed with 17
archived files, archive SHA-256 `8c519d49…`, and preservation manifest
`24b5ab14…`. N05 is individually qualified and preserved; this does not substitute
for N06, N07, or exact-ten-cell aggregation.

N08 is qualified independently against the production seven-channel bundle
publication boundary. Campaign
`production-negative-interruption-qualification-20261021-002` used four fresh
attempts and fail-stopped only after each durable milestone: `controls-copied`,
`channels-copied`, `terminal-published`, and `manifest-published`. Read-only replay
classified all four retained partials, required an unused distinct redispatch path
for each, and emitted only `partial-classified-no-resume`. The original trees were
never resumed or rewritten. Root and evidence-owner replay agreed on receipt
manifest `405129feab0412b1a2ffbd5e988901bfd73e88960b0cfc6586a2f8f942b2c6e4`
and evidence digest
`8c50bd3f39ec81e66655b11ef3869b1e8df746364a984f8979315ca9512a601f`.
Preservation archived all 328 files and passed with archive
`44980fd75ceb8e2f3fe5da5bfcecb980fa3bb9e1a291782dc3ae9442788b60b4`
and preservation manifest
`1de8d32c8cad0b28e96dbd5462b824a36d718a07624f1450c5f70567c4307418`.
Failed campaign `-001` remains diagnostic evidence and was not reused.

The only supported bridge into experiment readiness is
`adapt_negative_acceptance_to_readiness`. It requires the campaign report's
compatibility epoch to equal the target readiness epoch. A qualified report produces
the evidence-bound G10 pass; every failed cell instead produces its own canonical
G10 blocker code. Callers must supply the report bytes emitted by an independently
replayed campaign package—constructing a structurally valid report is not evidence of
campaign execution.

## 4. Execution order

Run the campaign in this order to minimize destructive or ambiguous failures:

1. N10 and N09 against disposable local package copies.
2. N01--N04 against a retained clean terminal handoff and fresh destinations.
3. N05 before release on a fresh allocation.
4. N06 and N07 after release with dedicated bounded workloads/collectors.
5. N08 at each declared publication milestone, always using a fresh source attempt.
6. Re-run one clean seven-channel lifecycle after all fixtures are removed.
7. Materialize a campaign report that accounts for every cell exactly once and
   independently replay it before citing any G8--G10 pass.

Every White Lion playbook invocation uses
`deploy/ansible/run_white_lion_ansible.sh` with
`AMBIT_ANSIBLE_LIMIT=white-lion-node3`. Qualification fixture identities and their
scope limitations must appear in the campaign report and the compatibility epoch.

## 5. Acceptance

The campaign passes only when:

- all ten cells have one immutable result and independent replay;
- no injected fault produces a qualified artifact outside its expected boundary;
- every partial or blocked result has one canonical reason and exact source identity;
- cleanup targets only resources owned by that run;
- the final clean rerun has zero unexplained loss and no qualification fixture in
  its runtime path; and
- the experiment-readiness ledger cites both the clean rerun and this complete
  campaign rather than portable tests alone.

Until then, G10 and the complete experiment-ready claim remain blocked.

