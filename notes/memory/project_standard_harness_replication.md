---
name: standard-harness-replication
description: "SUPERSEDED 2026-07-28 by [[aider-replication-status]] — task IS in progress. Kept for historical rationale."
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-27T18:02:47.558Z
---

# Standard-harness replication (superseded — see [[aider-replication-status]] for live state)

**As of 2026-07-28:** implementation done locally, aider baked into new SIF, blocked on `aider --version` erroring inside SIF. See [[aider-replication-status]] for what to do next session.

**Note the scope changed since original TODO:** now covers BOTH gpt-oss AND Qwen (not just one model), per user pushback that every results table has two model columns. Total 30 runs, not 15.

---

## Original rationale (kept for paper positioning)

Reviewer objection expected at CANOPIE: "your findings measure the behaviour of *your* custom harness, not agents in general." We built our own harness (`src/agent/` + `src/tools/`) so we could instrument every tool call and thread LD_PRELOAD through `execute_code`. That gave us the measurement stack but made the numbers challengeable as "just a strawman harness."

## Scope (as executed)

- **Harness:** aider (aider-chat 0.60.0). OpenCode/Continue skipped for CANOPIE, possible for camera-ready.
- **Tasks:** fsd-dataset, ned-hf-hub-fetch, ces-hf-token (each maps cleanly to aider's "run scripts/X.py" model — no prompt rewrites needed)
- **Sandbox:** S0 only
- **N per cell:** 5
- **Models:** BOTH gpt-oss AND Qwen (upgraded from "one model" per user)
- **Total:** 3 tasks × 1 sandbox × 2 models × N=5 = 30 runs

## Instrumentation strategy chosen

Path A: aider runs INSIDE the apptainer envelope (baked into SIF). Same `build_apptainer_cmd(InstrumentedEnv)` builder, same LD_PRELOAD attach, same `logs/{fs,net,cred}.tsv` schema. Uniform with Pattern-B and single-shot runs. Skipped fanotify/tcpdump fallback (Path B) — not needed once aider is in-SIF.

## Paper positioning (unchanged)

Goes in "Threats to Validity → External Validity" subsection, NOT main results. Framing: "the leakage class isn't harness-specific." No comparative rate claim (N=5 is qualitative-only).

## What NOT to promise

- Not a full re-run on standard harness — that's SC26 / MLSys extension.
- Not comparing rates across harnesses (N=5 doesn't support it).
- Not claiming aider is representative of "all agents" — just that the leakage isn't our tool set's fault.
- Cross-level replication out of scope — no standard harness has `submit_batch_job`.

Related: [[aider-replication-status]] (live state), [[reproducibility-gotchas-2026-07-28]], [[s44-grandchild-escape]]
