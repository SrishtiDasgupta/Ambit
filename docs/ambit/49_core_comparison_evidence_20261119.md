# Core comparison: evidence against the three requirements

Decision date:2026-11-19. This records two parallel audits and the integrating
controller-side native check under the results-first scope. It does not change
runtime behavior, historical evidence or qualification flags. Reports cited below
are private analyst artifacts, not new production schemas or a full graph release.

## 1. Same scientific task, fair opportunity, independent outcomes

The current pair is `wfdiag-20261119-002`. Eight explicit configuration comparisons
pass: actual tool-contract bytes match, retained runtime facts and execution
environments match after role/run path substitution, scientific input/checker/image/
runtime/backend source pins agree, and the agent's retained context contains the
declared facts/environment. Preparation verified installed sources. The live audit
did not rehash the entire588MB image while execution was in progress.

The common envelope is2–4nodes/up to8ranks,1CPU/rank,1024MiB/node and300s/job;
24tool actions,18000s tool wall limit, at most2 submissions/1retry and18600s outer
launch limit. The deterministic initial4node/8rank selection is its policy, not
an answer imposed on the agent. Equal capabilities do not require equal actions.
The shared optional backend recipe and automatic checkpoint-read check are disclosed.

The agent additionally has16model decisions and the declared30-attempt development
BBD recovery policy. The baseline has no provider dependency. Configured parity
therefore does not prove equal realized service availability, whole-trial isolation
or comparable successful outcomes. Keep infrastructure failures and incomplete
trials, and do not use them as evidence of model incompetence.

At the audited snapshot2026-11-19T07:51:54Z, the agent was running/unsealed with four
completed actions: prepare, read task specification, read scientific input, execute
command. No submission appears in that prefix. Last completed exchange elapsed56s
is not current elapsed time, a provider timeout duration or proof of the delay's
cause. The command output/provider request bodies were outside this bounded audit;
interface success is not independent native or scientific success.

Pair002's deterministic job14670 completed both eight-rank steps according to
accounting; its raw scientific-output audit remains separate. For the earlier
deterministic pair001/job14669, sealed replay and two independently performed raw
scientific consistency reviews pass:256atoms/2000steps, execution/checker return0,
readable checkpoint and0.122534% relative energy drift within the declared1%.
This is not a new physical-model validation and does not establish the unfinished
agent's outcome. Earlier interface versions and the pair001 storage-interrupted
agent must not be pooled as equivalent successful evaluation trials.

**Status:** configured fairness supported; independent completed-task outcomes for
both policies, actual whole-trial isolation and repeated comparison remain open.

## 2. Attributing supported operations across controller and job

For pair001/job14669, native kernel fork/exec/exit and successful-exec evidence
corroborates three scheduler-client children of enrolled controllerPID23753:

| Operation | Child PID | Kernel fork/exec/exit sequence | Complete native argv |
| --- | ---: | --- | --- |
| Submit | 23792 | 2/3/4 | Exact match to retained sbatch request |
| First query | 23998 | 5/6/7 | scontrol show job14669 --json |
| Second query | 24069 | 8/9/10 | scontrol show job14669 --json |

The source boot, explicit parentage, bounded native lifetimes and cgroup agree.
Intervals disambiguate repeated identical queries; identity is not inferred merely
from UID/path/proximity. Retained request/observation/stdout/stderr hashes agree;
responses identify submission14669 and RUNNING then COMPLETED. Linux exit records
here carry no return code: adapter-reported0 is kept separate from native exec
success. No wire-level scheduler RPC attribution or immutable code identity is
claimed. The legacy `gateway_pid` field denotes the observed controller here,
not evidence of an enforced scheduler gateway. The private proof's per-observation
`native_record_sha256` is an analyst-serialized decoded-payload digest; raw source
stream digests and source sequences are retained separately.

On nodes4–7, all eight old process/successful-exec streams were read using existing
source/segment/archive/framing/native validators:260 archived payloads. Immutable
local closure pins allow this even though the old aggregate delivery-complete flag
was false. No ledger mutation, archive publication, recovery or large filesystem
reconstruction was needed. Relevant native process/exec loss/error counters are0;
argument truncation remains explicitly recorded.

All16 rank roots are corroborated by authenticated parent/child callbacks, native
fork/exit lifetimes, post-callback execution and a unique successful-exec match:
eight ranks in each of the simulation/checker steps. A conservative witnessed-fork
subset contains286 kernel-task lifetimes and165 unique exec occurrences including
16Apptainer executions. Kernel tasks include threads; these are neither distinct
process totals nor a complete footprint.

Sixteen LAMMPS exec observations have complete arguments: eight select the scientific
input and eight the run0 checker. Each has one same-host/boot native-cgroup/lifetime
rank candidate. Final attribution stays qualified because independent cgroup
generation/migration validation and complete handover-aware lineage are absent.
The conservative first-exit walk misses a directly observed nonleader-exec handover:
an intermediate leader exits, a different thread executes into its identity, and
later descendants continue. This is not evidence of absent LAMMPS execution.

**Status:** controller-client operations and native rank roots supported. Some
worker exec activity is supported; full descendants, exact container/image content,
filesystem/network resource totals, credentials and trial isolation remain open.
Do not add worker counts to controller counts or sum kernel tasks as processes.

## 3. Added explanation beyond any single source

The joined evidence provides concrete single-run mechanism results:

- Accounting lists completed `bash` steps and allocations. It does not identify
  actual rank lifetimes, Apptainer/helper fan-out or distinguish simulation from
  the LAMMPS run0 checker; native evidence supplies those facts with stated limits.
- The controller journal records intended submission/monitoring. Native children
  with exact captured arguments independently corroborate actual command execution.
  Neither source alone supplies the complete relationship.
- The observed second scientific invocation is automatic backend checking, not
  another policy decision, repair, repeated simulation or checkpoint continuation.
- Slurm COMPLETED cannot alone establish scientific success: the retained batch
  script saves application/checker return codes and ends with `exit 0`. The script
  hash agrees with the submitted attempt plan. Scientific files, those return codes
  and independent checker predicates provide the separate outcome evidence.
- The32s job sits within a71s recorded policy timeline with two requested30s waits.
  These are different, overlapping timing bases, not additive costs or a precise
  overhead estimate. The combination explains monitoring behavior hidden by job
  runtime alone; no agent efficiency comparison follows yet.
- A running controller with no submission can already have completed inspection
  actions. The live agent prefix distinguishes no final result from no activity;
  its native command behavior and present delay still require further evidence.

The observation limits are themselves bounded: all recorder types were present,
but14old archive closures were incomplete at stop and eight host network-transfer
collectors reported pending-update failures, including allocatednodes6/7. Workflow
membership of affected network operations is unknown. Clean controller/process
streams cannot clear this separate gate. These are not complete-network or excess
findings, and they do not negate the independent scientific outcome.

**Status:** complementary explanatory value demonstrated for the deterministic
case. A comparative behavioral effect and its distribution remain unestablished.

## Artifacts and immediate work

- `temp/agentic-fairness-20261119-002-audit-001.{md,json}` and source snapshot
  SHA256`68d9b74b781ac65146ecd17bacebf11b1502f9390a1bf1324027a2ff833716d3`.
- `temp/controller-scheduler-native-proof-20261119-001.{md,json}` and its read-only
  Ruby analyst script: three native client executions, original source pins.
- `temp/deterministic-attribution-20261119-001-audit.{md,json}`, four bounded
  process/exec exports and separate independent-science/LAMMPS-observation reports.
- `temp/wfdiag-20261119-001-deterministic-results-002/`: initial scientific,
  controller, graph, timeline and14-host coverage results. This newer native audit
  advances the worker links that were pending in that initial snapshot; it does
  not rewrite it. Doc48 preserves its original scope/version.

Next: retain/audit the current agent outcome and its actual commands, address only
claim-critical attribution/coverage defects, verify trial boundaries, freeze the
prospective evaluation configuration and collect repeated balanced trials. No
complete global graph, additional sensor family, complete G or positive excess
is required. Provider and storage availability remain operational threats to the
schedule; they are not hidden or relabelled as agent decisions.

## Operator stop, storage retirement and alias check — 2026-11-19

The user requested cancellation of `wfdiag-20261119-002`. An identity-checked
SIGINT to the exact paired orchestrator resulted in `explicit-cancellation`;
the agent controller exit was -9 through the existing owned-scope cleanup. This
is an operator-cancelled trial, not evidence of scientific task failure. The
companion deterministic controller returned zero; its scientific outcome remains
subject to the separate checker audit. The paired orchestration reported no
orchestration errors. Final normal stop receipts reported all14 owned observer
sessions stopped. A supplementary concurrent stop on node7 briefly refused an
already-stopping service; the normal final node7 stop receipt subsequently passed.
The scheduler was empty before storage retirement.

Authorized retirement removed16 historical Nov3–4 derived/import copies and56
synthetic ingestion-pressure archives, after checking exact directory identities
and absence of open references. Recent workflow packages, native source archives,
current software and local pending spools were excluded. NFS available space rose
from3,378,511,872 to17,651,728,384bytes during this retirement. Historical retired
copies are no longer claimed locally replayable. Exact manifest and deletion
receipts are retained privately in `temp/deterministic-attribution-20261119-001-retirement-manifest.json`
and `temp/old-derived-pressure-retirement-20261119-001.json`.

A separate API-only `alias-fast` check made three calls without retries or workflow
actions: a short control completed in0.26s; two retained representative requests
completed in6.16s and3.62s, both passing the existing typed action decoder.
Responses reported `01 - GPT-OSS-120b - an open model released by OpenAI in August 2025`.
The production transport's strict requested-model/response-model equality check
would reject this legitimate alias resolution. No transport validator, collection
model or runtime configuration was changed. The documented canonical endpoint and
model both differ from the earlier Qwen calls; the check does not isolate which
caused the latency difference or establish complete workflow reliability.

### User-authorized diagnostic retirement supersedes retention above

The user subsequently directed deletion of the cancelled development run and old,
obsolete diagnostic evidence, without backups. The earlier statement that its
raw evidence is preserved is therefore historical and no longer true. Its Mac
copies, user workflow package and trusted controller capture were selected for
removal, together with archive streams explicitly identifying observer session
`obs-live-20261119-recovery-002`. Old Nov18 continuous/recording diagnostic windows
were also selected for retirement. These discarded development runs are not an
evaluation sample and their retired raw inputs must not be described as available
for reproduction. The separate `wfdiag-20261119-001` deterministic result and its
Nov19 recovery-session001 source streams were excluded from retirement.

Stopped historical storage configurations that reference retired streams must not
be reused for new collection. A future run needs fresh storage destinations;
retirement does not authorize reconstructing missing historical evidence or
changing raw ledgers to claim complete delivery. All14 hosts were checked before
cleanup: no capture or archive-delivery worker remained active. Inactive/failed
systemd status is not a claim that the prior capture was healthy.

Retirement completed through the Ansible wrapper:28 obsolete NFS diagnostic
window directories,168 cancelled-session stream directories across archive and
local spool,126 obsolete/cancelled local observer-session directories,28 old local
spools,15 obsolete/cancelled controller-capture directories and20 user diagnostic
packages were removed without backups. Exact-path absence checks found no selected
old diagnostic archive roots remaining. NFS available space increased from
17,651,728,384 to94,476,697,600bytes (76,824,969,216bytes recovered during this
additional cleanup). No user Slurm jobs remained. All14 hosts reported no cleanup
process still running at the final check. These are operational cleanup facts,
not instrument qualification or scientific results.
