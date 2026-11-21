# First scoped deterministic results — 2026-11-19

This is P0/P1 evidence analysis under the Nov19 results-first plan. It is a
single-run operational/scientific review, not a full-workflow authority measurement,
distribution, complete graph, or agent comparison. No workflow was repeated to
perform these checks. Existing qualification flags and raw evidence are unchanged.

## Sources and verified outcome

Run: `wfdiag-20261119-001-deterministic`; Slurm job14669. The protected source
runtime was verified against its original pin before semantic controller replay.
The selected export contains56 workflow files and260 capture diagnostic files.
Their byte counts/digests were checked, as were available manifest members. The
sealed controller package replay succeeded with one submission, zero retries and
seven tool exchanges. Capture export omissions include binary filesystem/network
records and are explicitly retained in the private results JSON.

Independent Slurm accounting reports job completion/0:0 on nodes4–7 in32 seconds:
step0 simulation29 seconds, step1 checkpoint-read check2 seconds, eight tasks each.
The recorded policy requested four nodes/eight ranks; the run-bound submission
receipt agrees with the independent job/step accounting. Full native submission
causality is not yet established. Do not infer extra process relationships from
matching paths, names, UIDs or nearby timestamps.

Twelve raw-output consistency predicates pass: pinned application banner/input
binding,4×2×1 processor grid,256 atoms,2000 steps, eight MPI ranks, execution/checker
return codes0, final checkpoint bytes and read log, absence of checked fatal markers,
and energy drift agreeing with the retained oracle. Relative drift is
0.0012253436189527634 (0.122534%), below the declared1% tolerance. This verifies the
declared output predicates, not all physical validity of the simulation model.
The checkpoint checker uses `run 0`; no interrupted-simulation continuation is proved.

The policy called context, prepare, submit, observe, observe, validate and complete.
The two observations requested30-second waits; cumulative tool-result elapsed
offsets were0,1,3,35,67,71,71 seconds. These are cumulative controller measurements,
not individual CPU costs. The backend supplied the fixed simulation recipe and
automatic checkpoint-read check. No authored command, repair or retry occurred.

## Supported observations and graph limits

| Controller source | Occurrences | Basis |
| --- | ---: | --- |
| Process events | 11 | Counted from exported native process records |
| Successful exec | 4 | Retained clean source summary; content identity unresolved |
| Filesystem openat | 2,874 | Retained clean summary; binary replay not part of this export |
| Supported network | 168 | Retained clean summary; binary replay not part of this export |

These are occurrences, not distinct resources, worker totals, bytes read/written,
remote application success or excess. They cannot be summed into a complete
workflow footprint. The controller-scoped event channels report clean independently
of problems in the separate host-wide worker recording.

The supported graph connects the policy through its submission receipt to the
independently accounted job, two steps and four allocated nodes. Sixteen retained
rank-entry reports cover all eight ranks in each step across those hosts. Their
raw bytes/hashes, root peer/emitter consistency and source host/boot context agree.
They are authenticated callback reports, not substitutes for native process
lifetimes, executed content or container membership. Worker operation totals stay
null until process membership and resource joins are checked.

## What is missing, and what is not

All six event recorder types were present on14 hosts. The current limitation is
not absence of those recorder families. The metadata-only export establishes:

- Archive publication was incomplete on14/14 hosts at the original stop. Host
  ledgers reported4,553,075,910 unacknowledged bytes combined. This is historical
  whole-ledger state, not a fresh pending-byte reading or proof of irreversible loss.
- Native recording reports total17,696,555,246 input bytes over all hosts and the
  recording window. This includes unrelated host activity and is not workflow I/O.
- Network-transfer collectors exited1 with a pending-update failure each on
  nodes6,7,9,10,12,13,14,16. The affected operations are not yet attributed to this
  workflow; neither a workflow-specific loss rate nor complete network coverage
  follows. All other reported collector exits were0.
- Worker process/successful-exec archive records have not been replayed in this
  metadata export. Native rank lifetimes, descendants and resource joins remain.
- Credential finalization failed. Boundary snapshots are not continuous credential
  coverage. Container/image membership and continuous mount/device-use claims also
  remain unsupported. Configured image identity is not observed process membership.

Next work is saved-source delivery/replay, native process membership and supported
operation joins, preserving those gaps. No new sensor family, G implementation or
additional workflow is required before presenting the supported findings above.

## Private reproducible analysis

The Mac retains `temp/analyse_deterministic_20261119_001.rb`, selected source export,
14 observer inventories and the fresh output directory
`temp/wfdiag-20261119-001-deterministic-results-002/`, containing `results.md`,
`results.json`, `timeline.csv` and `observer-coverage.csv`. These are analyst
artifacts, not a production graph/schema adapter. Source export SHA256:
`8aa73082aa7295a324e47c5350dd8b2db28e45b650c057af7ee28b32852e676c`.

Revision002 supersedes the initial derived report001, whose prose incorrectly
stated all collectors exited0. The per-host inputs already exposed the nonzero
network exits; the corrected report explicitly retains them. No original source
was rewritten. Reproduce/review the private evidence before reusing these values
in a final evaluation table; historical recording and development settings are
not retroactively a frozen repeated-trial condition.
