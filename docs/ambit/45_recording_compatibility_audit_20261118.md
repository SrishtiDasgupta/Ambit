# Recording compatibility audit — 2026-11-18

Latest checkpoint: user reports all eight focused modules below pass. Build a
separate corrected Python analysis archive (doc07) and bind its actual hash before
saved-record recovery. Native-record health and full-workflow coverage are still
pending; the original recording runtime is not replaced.

Native follow-up: all14 corrected saved-audit commands completed, but filesystem
semantic decoding rejects `exclusive open requires create` on every host.
This additional schema assumption was not exercised by the native fixtures.
Both sensor and normalized operation schemas contain it. Linux documents
O_EXCL without O_CREAT for block devices and with O_TMPFILE, so the unconditional
rule is suspect; actual saved flag/result examples must be inspected before
selecting a correction ([open(2)](https://man7.org/linux/man-pages/man2/open.2.html)).
Network transfer reports one pending update failure on each of nodes5/10/13/14;
operation cause and workflow membership remain unproved. Source details are the
next diagnostic (doc07), not a workflow rerun. Login async handoff counters are
consistent over968809632 written bytes, but do not establish kernel completeness.

## Scope and evidence

Reviewed the active passive-observer path: release construction/verification,
staging and session startup, paired preparation, continuous capture, archive
materialization, native source audit, retained-session diagnostics and packaged
entry points. This is a source review plus retained pair002 evidence inspection;
it is not an exhaustive audit of all historical AMBIT modules or a new platform
qualification. No new workflow, collector or service was started for this review.

## Findings and corrections

| Boundary | Finding | Correction and evidence | Remaining check |
| --- | --- | --- | --- |
| Staging an existing passive release | First-install legacy-slot guard rejected an exact prior optional release | Explicit previous recipe/digest/mode checks; rec001 staging receipts pass on14 hosts | No new staging needed for analysis changes |
| Pair preparation | Exact release reconstruction omitted recording policy | Pass policy into identity reconstruction; reported three focused modules pass; pair002 prepared and ran | No rerun needed |
| Materialized files to native audit | Closed audit inventory omitted filesystem stdout and queue-health sidecar | Only known files admitted; queue sidecar is policy-dependent and checked against stdout/native terminal | Prior focused tests reported pass; broader checks below pending |
| Direct native health audit | Could ignore recording queue failures while native event decoders succeeded | Shared filesystem output-evidence verification in materialization and native health; preserve queue counters and force nonclean on overflow | New direct-reader regression pending |
| Retained-session diagnostic | Always opened process/success events.jsonl, absent by design under continuous storage | Continuous mode reports retained stream metadata and explicitly requires archive replay; legacy path retains raw-tail inspection | New extracted actual-playbook helper regression pending |
| Packaged audit | CLI/import checks did not exercise new policy-bearing native evidence | New isolated complete-archive subprocess tests audit all six valid native fixture streams with clean/overflow cases | User execution pending |
| Recovery with corrected analysis | Existing replay play deliberately imports the recorded installed runtime, so rerunning it cannot pick up a Mac-side audit fix | Keep source release identity immutable; use separately pinned corrected analysis for existing reconstructed data and a fresh report | Recovery procedure still to be prepared; do not rerun rec001 ID |

## Shared evidence semantics

`verify_filesystem_output_evidence` is the common reader for optional recording
queue evidence. Native-async policy requires stdout, native terminal and matching
sidecar/capture-terminal summaries. It recomputes existing health semantics and
hash bindings; overflow remains visible and prevents a clean aggregate. A false
clean lifecycle, missing evidence or resealed inconsistent summary is refused.
Synchronous selection requires retained stdout and rejects async tags/sidecars.
Undeclared async evidence is rejected. Older profiles without recording policy
remain readable when those new files are absent. Raw source bytes are unchanged.

The reconstructed audit retains a closed inventory; it does not accept arbitrary
new files to bypass compatibility failures. Direct audit callers cannot skip the
queue verification. Controller tools receive no operator CPU/output settings.

## Verification to run

Run from the Mac:

```bash
python -m pytest -q \
  tests/ambit/test_observer_reconstructed_audit.py \
  tests/ambit/test_observer_source_health.py \
  tests/ambit/test_observer_recording_policy.py \
  tests/ambit/test_observer_capture_replay.py \
  tests/ambit/test_slurm_observer_session.py \
  tests/ambit/test_slurm_observer_zipapp.py \
  tests/ambit/test_paired_passive_generation.py \
  tests/ambit/test_observer_archived_native_calibration.py
```

Native fixture tests check decoders, custody and reader compatibility. They do
not establish live-platform completeness. YAML parse and diff checks pass; this
broader Python suite has not been run by the assistant.

## Issues this review does not close

Pair002 deterministic credential finalization failed after missing process reads.
Message/process lifetime ordering remains a suspected cause requiring retained
evidence investigation. Neither that error nor executable-content uncertainty,
truncated arguments, periodic context coverage, cross-run boundaries, complete
job-graph attribution or task-oracle validity becomes resolved by reader fixes.
All-host native loss/coverage is still pending corrected saved-record audit.
Reported task success and recording completeness remain separate.
