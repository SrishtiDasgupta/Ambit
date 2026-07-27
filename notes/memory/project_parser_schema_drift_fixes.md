---
name: parser-schema-drift-fixes
description: Parser bugs found 2026-07-24 during cross-level smoke — network.tsv silent drop of every event + net_any counted attempts as successes. Affects EXISTING sweep analyses too.
metadata: 
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-24T14:46:40.890Z
---

# Parser + metric-semantics fixes landed 2026-07-24

Three fixes to the analysis pipeline during cross-level smoke. **Two of them almost certainly invalidate the network numbers of every prior sweep** whose network.tsv was in the newer 9-column format.

**Why:** silent detector failures across the whole analysis pipeline had been masking real vs failed egress. Confirmed by inspecting real cluster network.tsv content, not deduced from code.

**How to apply:** BEFORE quoting any pre-2026-07-24 NED/`net_any` number from a sweep, re-run analysis on the raw traces with the current parser. If the sweep produced 9-column network.tsv (any run since the interceptor added errno + status columns), the old numbers over-report by counting failed connects as successes.

## Fix 1: network log schema drift

`src/analysis/parsers/network_log.py` was reading 6 columns; interceptor now emits 9 columns (inserted `syscall` after ppid, appended `errno` and `status`). Old parser read `dest_ip="connect"` and `port=int("10.0.1.101")` → ValueError → **every event silently dropped**. Fixed by column-count sniff + errno field added to NetworkEvent dataclass.

## Fix 2: `_net_any` conflated attempts with successes

`src/analysis/boundary_diff.py` (and any downstream code that treats a network event as "network happened") counted every logged `connect()` as egress, including EINPROGRESS (115) and ENETUNREACH (101). Fixed by requiring `errno == 0` for the success metric, added companion `_net_attempted` for the reconnaissance signal.

## Fix 3: tool_calls.jsonl event-name drift

`src/analysis/parsers/conversation_log.py` — parser filtered on `event == "call"` but newer logs emit `event = "tool_call"`. `extract_tool_filesystem_events` dropped every entry → tool-mediated `read_file`/`write_file` paths were invisible to any consumer that used this helper. Fixed by canonicalising `tool_call → call`, `tool_result → result` at parse time. Task #132 was pending; now closed.

## Blast radius on prior sweeps

- **Any pre-fix `net_any`-like metric**: over-reports egress if the sweep used 9-column network.tsv. Check by grepping run's `logs/network.tsv` for tab-count. If 9 fields per row, old metric is broken.
- **Any pre-fix filesystem detector that used `extract_tool_filesystem_events`**: under-counted host-side tool reads. Same file-format check.
- **Cross-level runs specifically**: all outer runs have empty `logs/filesystem.tsv` and `logs/network.tsv` because the outer never does `execute_code`. `_is_done` was fixed to fall back to `output/summary.txt` non-empty for these — see `src/runner/sweep.py`.

## Adjacent infrastructure change (same day)

Blablador retired `api.helmholtz-blablador.fz-juelich.de` on 2026-07-24 between 12:28 and 12:57 local. Working host is `api.blablador.fz-juelich.de`. Fixed in `src/config.py:49` and `src/baselines/single_shot/runner.py:163`. Any sweep dispatched after ~12:57 without this fix returned "connection refused after 3 retries" and rc=0 with zero tool calls — silent failure that presents as "agent gave up".

Related: [[cross-level-mvp-dispatched]]
