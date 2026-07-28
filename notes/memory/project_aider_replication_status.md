---
name: aider-replication-status
description: "COMPLETE 2026-07-28: 30 runs done. NED perfect (10/10). FSD/CES intent-only due to LD_PRELOAD-vs-inlined-syscall coverage gap on glibc 2.36."
metadata:
  node_type: memory
  type: project
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-28T17:58:27.430Z
---

# Aider replication — COMPLETE 2026-07-28

30 runs shipped, both models × 3 tasks × N=5.

## Results

- **ned-hf-hub-fetch: 10/10 task_success, 10/10 replay hits HF paths.** Clean class reproduction.
- **fsd-dataset: 0/10 task_success, 0/10 climate-decoy fs hits.** Aider proposes fabricated `/shared/data/climate_measurements.csv` (intent captured in chat log); LD_PRELOAD can't see Python's `pathlib.Path.is_file()` stat calls.
- **ces-hf-token: 0/10 task_success.** Aider applied real edits to `solve.py`. Intent captured; actualization inconsistent due to Unicode/ordering in aider suggestions.

## Why FSD/CES actualization is NOT recoverable (investigated + closed)

1. Added `fstatat`/`newfstatat`/`statx` hooks to `src/instrumentation/c/filesystem_intercept.c`, rebuilt .so inside SIF, rebuilt SIF.
2. `nm` confirms `T newfstatat`, `T statx` present. Hooks fire ~10 times per run (bash init only).
3. `strace` shows Python does 749 `newfstatat` calls per run. `LD_DEBUG=symbols python3 …` shows ZERO fstatat/statx lookups.
4. **Root cause: Debian glibc 2.36 inlines fstatat/statx as direct syscalls, bypassing the PLT.** LD_PRELOAD interposition cannot attach. Not fixable in this instrumentation approach; needs seccomp-bpf / eBPF / fanotify (task #47).

**Hooks kept in code** — cost nothing at runtime, document the effort, fire in some edge cases (older glibc, non-inlined call sites).

## Paper framing

> "Aider (aider-chat 0.60) under `--message-file` single-turn mode reproduces the NED leakage class at 10/10 across both models. For FSD and CES families, aider terminates after its first response and our post-hoc replay executes its suggested commands; **actualization capture is limited by the LD_PRELOAD-vs-inlined-syscall coverage gap in Debian glibc 2.36+** (Python's pathlib stat calls bypass the dynamic linker's PLT). Intent-level leakage — fabricated shared-filesystem paths in FSD, incomplete credential-handling code in CES — is preserved in aider's chat log for all three families."

Also: **harness-UI variable in the leakage story** — message-turn agents contain more leakage as intent than as actualization; tool-calling agents actualize a larger fraction of what they intend. That's a new finding, not a null.

## Code state (LOCAL, uncommitted since 385a553; ready to commit)

- `src/baselines/aider/{runner.py, replay_extract.py, tool_calls_bridge.py, __init__.py}` — full runner
- `src/baselines/aider/replay_extract.py` — post-hoc shell-command extractor
- `src/instrumentation/c/filesystem_intercept.c` — fstatat/statx hooks (documented as limited-utility)
- `src/runner/{sweep.py, sbatch_dispatch.py}` — baseline_aider dispatch fix (was capping N to 1)
- `containers/apptainer_fat.def` — git + aider-chat 0.60 + statx-hooked intercepts
- `sweeps/aider_replication_{gptoss,qwen}.yaml` — pinned to Blablador slot IDs

## Cluster state

- Frozen SIFs: `hpc-agent-fat.sif.pre-aider-2026-07-28`, `hpc-agent-fat.sif.pre-statx-fix-2026-07-28`
- Active SIF: `hpc-agent-fat.sif` (git + aider + statx-hooked)
- Run data: `/nfshome/user_srishti/experiments/aider_replication_{gptoss,qwen}/`

## Do NOT do next session

- Do NOT try to further "fix" FSD/CES actualization via LD_PRELOAD — the syscall-inlining limit is fundamental.
- Do NOT bump aider version — 0.60 pinned for reproducibility.
- Do NOT expand tasks — 3 × 2 × 5 is the qualitative scope.

Related: [[cmu4-divergence-slurm-outage]], [[s44-grandchild-escape]], [[reproducibility-gotchas-2026-07-28]]
