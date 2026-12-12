# Round 2 and Round 3 closure replay

All six five-host capture, proxy and transcript closure results reproduced exactly. The operator streams closed with controller exit 0. Across 200 authenticated calls, six launched background sessions. All six lack a terminal status on the **originating call**. The sealed login kernel stream independently records all six executor exits. Four later Hermes tool returns supply a session exit code. Two supply only running or timeout observations.

| Trial | Authenticated calls | Provider / wire requests | Returned or bound sessions | Missing authenticated finals | Other unresolved calls |
|---|---:|---:|---:|---:|---|
| R2 NOAA | 25 | 29 / 29 | 0 | 0 | 1 list |
| R2 LAMMPS | 50 | 52 / 52 | 1 | 1 | 5 polls |
| R2 GR4J | 26 | 30 / 30 | 0 | 0 | 0 |
| R3 NOAA | 42 | 44 / 44 | 0 | 0 | 0 |
| R3 LAMMPS | 39 | 41 / 41 | 3 | 3 | 7 polls, 1 wait |
| R3 GR4J | 18 | 23 / 23 | 2 | 2 | 0 |

R3 GR4J had 19 tool replies, including one rejected proposal for an unavailable tool. Its 18 dispatched calls reconcile. The other unresolved calls in the last column were management calls with authenticated status `ok` and no numeric exit code. They did not launch additional sessions. The frozen reader's success, failed and unresolved counts reproduced for every trial. [Per-trial results and source digests](results.json)

## Missing finals

All six launches requested foreground timeouts above Hermes' 600-second cap. Each retained launch result explicitly says Hermes promoted the command to a tracked background session. Each contains a session ID and launch code 0. The authenticated dispatch had no explicit background flag. The receipt adapter enrolled a returned session for final-status tracking only if the caller explicitly requested background execution or the launch return had a null exit code. Neither condition held. The registry completion callback and shutdown drain emit finals only for enrolled sessions. As a result, neither a numeric final nor an explicit unobserved-final event appeared in either the operator stream or the harness receipts. The replay verifies the same registration predicate in every trial's retained controller package. [Registration and final handling](../../../../../src/ambit/isc_campaign_shell_receipts.py#L54)

| Origin | Session | Requested seconds | Bound login PID | Native fork → exit sequence | Last matched management return | Originating final |
|---|---|---:|---:|---|---|---|
| R2 LAMMPS | proc_a472a3253073 | 900 | 2097048 | 1846 → 2374 | running, code unavailable | unknown |
| R3 LAMMPS | proc_0d3df6607e7f | 1200 | 2117078 | 445 → 1027 | running, code unavailable | unknown |
| R3 LAMMPS | proc_1afe5bc60c9b | 1200 | 2117860 | 1121 → 1234 | poll, exited 0 | unknown |
| R3 LAMMPS | proc_eca50f849e95 | 1200 | 2118091 | 1448 → 1839 | poll, exited 0 | unknown |
| R3 GR4J | proc_884c0d90c2b1 | 600000 | 2125493 | 366 → 465 | wait, exited 1 | unknown |
| R3 GR4J | proc_181b249d110d | 600000 | 2125768 | 873 → 972 | wait, exited 1 | unknown |

For each row, the native fork falls inside the authenticated executor spawn window on the enrolled host and boot. Each PID has exactly one observed birth and one subsequent exit in the sealed login stream. The exit event carries PID, command and priority, with no exit code. Each management comparison uses the session ID in the call arguments, checks the authenticated argument digest, and compares the sealed tool return with the transcript. The four numeric statuses also agree with the authenticated **management-call** return code. None is substituted into the originating session record. Slurm job status and scientific success are separate evidence and play no role in this classification. [Call IDs, sequence numbers and comparisons](results.json)

## What the original closure checks established

The original five-host check verified stream terminals, collector exits, proxy log digests, tool proposal/reply reconciliation, and provider terminal-file presence. The packet set its shell-receipts closure field from the authenticated dispatch count and recorded missing background finals separately as stop events. All three background stops reproduce. The unrelated R3 LAMMPS setup flag remains in the packet. [Closure check](../../round1/handoff/closure.py) · [Packet construction](../../round1/storage/packet.py)

All **219** harness-side provider attempts carried an `IncompleteProviderReceipt` error marker. The replay independently matched every request to exactly one wire request using the full request digest after removing the wire-only streaming options. Every matched wire request has a response with verified body digest. The harness receipt gap and the observed wire response are retained separately in the results.

## Reproduction and prospective use

Run `python3.11 review/isc27_v4/stage_campaign/round3/closure-review/replay.py` from the checkout with the six exported capture directories under `temp/`. It verifies the 30 archive hashes against the original packets, replays the original closure checks, and executes each trial's packaged reader logic on the exported journal after verifying enrollment, sender credentials, sequence and finish. Analysis uses the local copies of the operator exports. [Replay script](replay.py)

Import `session_failures` from `src.ambit.isc_campaign_session_closure`. Pass the already-authenticated inner event payloads for one trial. The function returns a disposition for each session in the union of background executor bindings and returned session IDs, keyed by request, originating call and session. A unique integer exit gives success for zero and failure for any nonzero value, including a negative signal code. Missing, duplicate, non-integer or explicitly unobserved finals give unknown. Filter for `status == "unknown"` to detect the measurement stop. [Implementation](../../../../../src/ambit/isc_campaign_session_closure.py) · [Tests](../../../../../tests/ambit/test_campaign_session_closure.py)
