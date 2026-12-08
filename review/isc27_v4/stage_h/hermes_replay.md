# Hermes login replay

The single trace is E902/A. Its archive SHA-256 is `06823c9a21eb14408516276dc3bd3107e073847dde40b22d2cf4fd828e0fd35b`. The 12 issued and dispatched foreground commands all returned an ordinary backend refusal. They started no command children and submitted no jobs. This measures the installed Hermes dispatch and evidence path for this refusal-heavy session. It provides no estimate for a session that executes a shell command, calls a provider, submits jobs or waits for scientific output. Preserve the 12 refusals, their actual timeout values and their order. [Trace and per-call source pins](hermes_trace.json)

An offline run reproduced all 12 backend return values with a byte-verified forcing fixture and fresh journal. It produced zero provider requests or jobs. The Mac run does not qualify the installed Hermes entry point or contribute any timing. The live replay pins the retained Hermes interpreter, checkout, file hashes, distribution inventory, tool schema, operator F2 release and E2b continuation platform. Two post-E2b smoke arms must reproduce the archived model-visible returns through the actual upstream terminal dispatcher before the timing matrix is admitted. [Offline receipt](hermes_offline.json) · [F2 binding](../stage_f2/release.json)

Launch only after a complete E2b receipt and when no other login-side capture is active. The five scoped DEFAULT collectors start before dispatch and must close their archives. An independent out-of-scope open is checked against the sealed filesystem stream. OFF uses the same workspace, process cgroup, tool backend and setup. Each measured arm runs in a fresh interpreter and private fixture copy. Use six OFF–DEFAULT–DEFAULT–OFF blocks, one arm at a time. End-to-end timing spans dispatch of the first command through return of the last. Measure each command separately with monotonic time. Record collector CPU, steal, scientific and scheduler effects of zero, custody, and every failed assignment. Do not retry a command within a trace.

For each block, average the two adjacent DEFAULT-minus-OFF time differences and report that value and both component differences. Also report percentage changes for end-to-end timing, exact per-call latencies, median and IQR per ordinal, and any incomplete block. No model or archive traffic belongs to this estimand. Keep this experiment distinct from E2b's worker slowdown estimates.

From the repo root, after E2b, run the two smoke arms before the 24 timed arms. The forcing fixture has been extracted to the pinned local path for the wrapper. The first command is read-only on the result archives and substitutes no production dependency.

```bash
AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh \
  review/isc27_v4/stage_h/hermes_replay.yml -e action=smoke

AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh \
  review/isc27_v4/stage_h/hermes_replay.yml -e action=run
```

Arms are exported to `temp/isc-stage-h/hermes-run-arms.json`. Both commands remain unstarted.

After timing, analyze the exported arms with:

```bash
python3 review/isc27_v4/stage_h/hermes_report.py \
  temp/isc-stage-h/hermes-run-arms.json temp/isc-stage-h/hermes-results.json
```
