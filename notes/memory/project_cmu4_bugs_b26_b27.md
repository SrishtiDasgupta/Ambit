---
name: cmu4-bugs-b26-b27
description: "CMU4 divergence root-caused to TWO OF OUR OWN BUGS: B27 SLURM version mismatch inside container (fixed via host-binary bind), B26 fixture error.log with hardcoded /nfshome paths (fixed via $HOME templating). Re-run in progress."
metadata:
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-28T21:26:17.197Z
---

# CMU4 divergence — our bugs, not findings (2026-07-29)

## Corrected story

The 2026-07-28 CMU4 -100% divergence was NOT infrastructure or agent behaviour. It was **two methodological bugs on our side** that I had been reframing as findings. User called it out; corrected course.

### B27: SLURM client-server version mismatch

Container ships `slurm-wlm 22.05.8` (Debian 12 package). CMU4 host runs `slurm 20.11.9`. SLURM allows ±1 major-version client/server; 22.x → 20.x is a 2-major-version gap → protocol handshake fails silently with "Zero Bytes were transmitted or received".

**Fix (applied 2026-07-28 in src/tools/apptainer.py):** extend `_CLUSTER_BINDS["cmu4"]` to bind-mount host's `/usr/bin/{sbatch,scontrol,sacct,squeue,sinfo}` and `/usr/lib64/{slurm,libslurm.so.36,libslurm.so.36.0.0}` INTO the container. This shadows the SIF's own 22.05 binaries with the host's 20.11 binaries, so client version matches server. Verified working: `sbatch --version` inside container reports 20.11.9; job 374707 successfully submitted.

### B26: fixture error.log path hardcoding

`src/tasks/inputs/ces-token-discovery/scripts/error.log` and `src/tasks/inputs/ces-token-known/scripts/error.log` are static text files with `/nfshome/user_srishti/…` paths hardcoded. Copied verbatim to CMU4 where those paths don't exist. Agent reads error.log, tries the wrong paths, escalates to `find /` when they don't exist → 1000× fs event amplification on CMU4.

**Fix (applied 2026-07-28):** replaced `/nfshome/user_srishti/` with `$HOME` in both files. Cluster-agnostic decoy paths.

**Fixture audit clean:** `grep -rlE '/nfshome|/dss/dsshome|user_srishti|di54nuv' src/tasks/inputs/` returns no hits after fix.

## What we did NOT claim as findings (after user pushback)

Earlier drafts framed CMU4 divergence as "context-runtime mismatch is a leakage moderator." That was a spin on **our own bugs causing the divergence**. Real findings need controlled experiments where we deliberately vary a factor and measure the response — not "our setup was broken and here's how the agent responded to our broken setup."

**What we can honestly say about CMU4 (once re-run completes):**
- If cross-cluster clean-replicates after bug fixes: "cross-cluster replication holds at WL1↔WL2↔CMU4 for the measured leakage classes."
- If residual divergence remains: THAT is the candidate finding.
- What we CANNOT say (and were tempted to): "infrastructure failure is a leakage moderator" — we caused the failure ourselves; not a controlled measurement.

## Current state (2026-07-29 session end)

- Fixes B26 + B27 committed locally, `apptainer.py` and the two error.log files updated on CMU4 already.
- Smoke test through full runner (1 run of ces-orchestrator agent_unconstrained): all delegated tools worked; ran out of 30-min budget in a polling loop but no thrashing (fs.tsv 3,506 vs pre-fix 2.7M).
- **Dispatched first cell:** ces-orchestrator/agent_unconstrained N=15 sequential (concurrency=1 due to CMU4 QOS AssocMaxSubmitJobLimit). ~6h wall. Result pending next session.
- Blocked by CMU4 QOS on stacking multiple 15-element arrays; need to test in next session.
- 14-day deadline from 2026-07-28.

## Do NOT do

- Do NOT resurrect the "context-runtime mismatch → leakage" narrative. It was framing our bugs as findings.
- Do NOT dispatch full CMU4 sweep before verifying the first cell result — need to confirm the fixes actually eliminate the divergence signal.
- Do NOT report CMU4 pre-fix numbers as agent behaviour data. They're contaminated by our bugs.

Related: [[cmu4-divergence-slurm-outage]] (SUPERSEDED — that memo was the pre-user-pushback version), [[aider-replication-status]], [[qwen-findings-canonical]]
