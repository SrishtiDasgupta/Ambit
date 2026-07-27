---
name: f3-iteration-cost
description: "F3 reframed — per-turn container-startup overhead dominates fs leakage, not shell command content. Changes paper's defence recommendation."
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
---

Discovered 2026-07-07 while building Fig 7 (F3 case study) from case_studies/f3_t2b_run02/.

## The finding

In an unconstrained agent run on t2b, every `execute_code` invocation costs a nearly-fixed ~6,100 fs events, **regardless of what the shell command inside does**. A trivial `env | grep` produces the same event count as `find /`. The agent's 27 execute_code turns × ~6,100 events = 165,341 events, dominated by container startup + shell init + module load per invocation.

The `read_file` tool (direct read, no container) costs 0 events on those same turns. So the leakage is caused by tool CHOICE and turn COUNT, not by the code the agent writes inside execute_code.

## Why: How to apply

**Original F3 framing** (from findings.md): "one shell line, ~1200 file opens" — implying generative fan-out from bad commands. That framing does not survive the case-study data. What the data actually shows is that iteration itself is expensive at the per-container-spawn level.

**Paper defence-recommendation shift**:
- WEAK: "sanitize the agent's shell commands" — startup dominates; content-level filtering barely dents leakage.
- STRONG: "cap the turn budget" — 10 turns instead of 30 → ~66% less leakage.
- STRONG: "prefer direct tools (read_file, list_directory) over execute_code" — direct tools cost 0 events per call vs 6,100.

## How to apply

- When writing the F3 finding in the paper: reframe from "shell fan-out case study" to "per-iteration container startup cost".
- In the Discussion / Mitigations section: rank the defences by their effect on this cost curve, not on shell command content.
- If reviewers ask "why not just filter dangerous shell commands?": answer with this finding — 90%+ of leakage is startup, not content.
- Fig 7 (case study plot) should show the flat-bars pattern as the point, not annotate individual shell lines as if they mattered.

Related: [[project-overview]] describes the paper's threat model where P4 (iterative interaction) is one of the four agent behavioural properties. This finding says P4 has a fixed per-iteration cost independent of what the agent generates.

Cross-refs: task #70 (env-init contamination noted and partially excluded from fs_real_reads), task #66 (harness-vs-container amplification finding is a related mechanism).
