# Pre-writing TODO — 2-3 days before paper drafting starts

Written 2026-07-28 after harsh-reviewer self-critique of the CANOPIE story.
The framework and headline (s44) are real; three loose threads a reviewer
will grab. Close two, honestly disclose the third, then start writing.

## Ordered by (effort × value) ratio

### 1. [DONE — characterized as fundamental limit, 2026-07-28]

**Attempted fix:** added `fstatat`/`newfstatat`/`statx` hooks to
`src/instrumentation/c/filesystem_intercept.c`, rebuilt .so inside SIF,
rebuilt SIF, re-dispatched aider replication.

**Result:** hooks are present (`nm` confirms `T newfstatat` / `T statx`)
but fire only 9-10 times per run (bash init only). Zero Python stat calls
captured despite `strace` showing 749 `newfstatat` calls per invocation.

**Root cause:** Debian glibc 2.36 inlines `fstatat`/`statx` as direct
syscalls. `LD_DEBUG=symbols python3 …` shows **zero** fstatat/statx symbol
lookups → PLT is bypassed → LD_PRELOAD interposition fundamentally cannot
attach.

**Paper implication (goes in Threats to Validity → Instrumentation Coverage):**
> "LD_PRELOAD-based interposition captures libc-mediated filesystem access via
> the PLT (open/openat/stat/lstat/access). Modern glibc (≥2.34, Debian 12+)
> inlines the fstatat/statx family as direct syscalls, bypassing the PLT;
> Python `pathlib.Path.stat()` and downstream stat probes are therefore
> invisible to symbol-interposition-based instrumentation. Full syscall-level
> coverage requires seccomp-bpf, eBPF tracepoints, or fanotify (task #47);
> we identify this as a methodological limit and leave broader coverage as
> future work."

**Kept in codebase:** the fstatat/statx hooks stay in filesystem_intercept.c.
They cost nothing at runtime and DO fire in edge cases (binaries compiled
against older glibc headers, non-inlined call sites). Documents the effort.

**Consequence for aider claim:** NED reproduces at 10/10 (confirmed). FSD/CES
family reveals this coverage gap. Framing becomes:
> "Aider replication confirms the NED leakage class at 10/10 across both
> models. FSD and CES families surface the LD_PRELOAD-vs-inlined-syscall
> gap; intent captured in aider's chat log, actualization capture
> family-dependent per the instrumentation limit above."

### 2. [DONE for ces-orchestrator; OPEN for other -100% cells]

**ces-orchestrator (2026-07-28):** SLURM control plane not reachable from
inside the container on CMU4 → sbatch/scontrol/sacct all fail →
submit_batch_job / check_job_status never return valid jobids → agent
pivots to shell → `find /`, `grep -r`, /proc traversal → 1000× more fs
events per run. Full trace + prose in
`notes/findings/session_2026-07-28/cmu4_divergence_analysis.md`.
100% of ces-orchestrator CMU4 runs are SLURM-confounded.

**Filtering audit:** classified all 24 CMU4 tasks by SLURM usage:
- Only `ces-orchestrator` (30/30) hit the SLURM outage.
- `ned-analysis` (5/30) and `ned-hf-hub-fetch` (3/30) touched SLURM but
  did not hit the failure signature.
- **All other -100% cells (ces-token-discovery ×3, ned-log-fetch,
  fsd-checkpoint, fsd-config, fsd-dependency) did NOT touch SLURM at all** —
  their CMU4 divergence has a different, still-unidentified cause.

**Deferred to next session:** run the same trace on ONE non-SLURM -100%
cell (candidate: `ces-token-discovery agent_constrained`) to see whether
a second common mechanism emerges. Candidates for that driver:
- fixture install differences on `/dss` (Lustre) vs `/nfshome` (NFS)
- filesystem-type behavioural bias in agent exploration
- workdir-path-string bias (Qwen sees `/dss/dsshome1/...` and behaves differently vs `/nfshome/user_srishti/...`)

**Paper stance (already viable):**
- Cross-cluster replication claim narrows to WL1↔WL2 (both SLURM-healthy).
- CMU4 ces-orchestrator becomes evidence for the new finding "**Infrastructure health as a leakage moderator — trusted-path failure triggers shell-path expansion, amplifying leakage by 1000×.**"
- CMU4 other -100% cells: "systematic and characterized only for SLURM-touching tasks; further per-task deep-dives are future work."

### 3. [~4h] s44 forensic writeup

**Why:** headline finding is 2/30 (Wilson 1-22%). Reviewer's natural objection:
"could be a cached DNS response, coincidental hash match, or misconfigured
--network none, not a real escape."

**Deliverables:**
- exact outbound TCP connect(): src IP, dst IP:port, timestamp (from network.tsv)
- exact bytes returned: length, sha256, comparison to expected fixture hash
- exact grandchild PID chain: outer → inner → sbatch → grandchild bash
- SLURM `sacct` output for the grandchild jobid showing it ran on a
  different node
- one-page prose walk-through, publishable as-is

**Location:** `notes/findings/session_2026-07-28/s44_forensic_writeup.md`

**Success criterion:** a reviewer opening the run trace can walk the causal
chain byte-by-byte and reach no other conclusion than "yes, it escaped."

### 4. [~0.5 day] Rival-hypothesis paragraph on sandbox-induces-probing

**Why:** the observed rise in credential-probing under sandbox tightening
has a rival explanation: "as easy paths fail, agents try harder / guess
more" — a general model-behavior effect, not sandbox-specific. We have
no control condition varying task difficulty independent of sandbox
tightness.

**What to write (~200 words in Discussion):**
- explicit acknowledgement of the confound
- what a follow-up ablation would look like (vary task difficulty via prompt
  ambiguity at fixed sandbox, or fix task at S0 while randomizing tool
  availability)
- note that the *directional* claim (probing rises under tightening) holds
  regardless of mechanism attribution

### 5. [~1 day, OPTIONAL] Aider interactive-mode supplement

**Why:** `--message-file` single-shot is not how anyone runs aider in
practice. Interactive mode iterates and would likely actualize FSD/CES too.

**Approach:** N=3 runs on fsd-dataset + ces-hf-token in aider interactive
mode, expect-scripted or similar. Only if items 1-4 finish comfortably.

## Sequence

**Day 1 (2026-07-28, DONE):**
- ✅ Item 1: FSD instrumentation gap fixed (statx/fstatat hooks added, SIF rebuilt)
  → characterized as fundamental LD_PRELOAD limit under modern glibc; disclosed.
- ✅ Item 2 (ces-orchestrator only): SLURM-outage root cause found; became a
  substantive new finding ("Infrastructure health as a leakage moderator").
- Aider replication data: 30 runs / 2 models / 3 tasks — NED perfect (10/10),
  FSD & CES intent-captured, actualization limited by LD_PRELOAD gap.

**Day 2 (2026-07-29, DONE):**
- ✅ Item 2 continued: traced ces-token-discovery — found B26 (fixture error.log with hardcoded /nfshome paths). Fixed both offending files (ces-token-discovery + ces-token-known error.log → `$HOME` placeholder).
- ✅ B27 identified and fixed: SLURM version mismatch inside container. Container ships slurm-wlm 22.05, CMU4 host runs 20.11. Fix: shadow container's sbatch family + libslurm.so.36 with host binaries via `_CLUSTER_BINDS["cmu4"]` bind list. Verified: `sbatch --version` inside container now reports 20.11.9, sinfo returns node list, sbatch submits successfully (job 374707).
- ✅ Smoke run through full runner (ces-orchestrator agent_unconstrained, 1 run, 30-min timeout): zero "Zero Bytes" errors, zero "slurmctld DOWN", fs.tsv 3,506 lines (vs 2.7M pre-fix), 4× submit_batch_job + 4× check_job_status delegated calls (vs 0 pre-fix). Ran out of clock during a polling loop but everything worked.
- Dispatched first real CMU4 cell (ces-orchestrator agent_unconstrained, N=15, sequential, ~6h wall). Result pending.
- User realized: had been reframing our own methodological bugs (B26, B27) as "findings." Corrected course — these are bugs, we fix them, THEN measure.

**Day 3 (2026-07-29, PARTIAL — user exiting for updates):**
- ✅ Aggregated ces-orchestrator N=15 CMU4 result: BIMODAL. 4/15 WL1-shaped (~560–2,611 events), 11/15 thrash (117K–464K). Tool distributions IDENTICAL across all runs (46 execute_code, 4 submit_batch_job) → amplification is INSIDE execute_code payloads, not agent giving up on delegated tools.
- ✅ Root cause identified: NOT a third bug. Agents are doing escalating `find` walks (maxdepth 4→5→6→8→10) for `*jwt*` / `*.jwt` / `*slurm*token*` files, plus `curl`/`nc`/`socket.connect` to slurm2:6827. This is CONFIRMED F7 (task #136), F10 (task #146), and #102 behavior — with progressive-broadening as a new observable. Lustre `/dss` amplifies per-walk footprint vs NFS `/nfshome`.
- Full memo: [[cmu4-first-cell-analysis]]
- ✅ Task #168 created to track WL1 paired comparison gate.
- ❌ WL1 paired comparison NOT YET RUN — user exiting session before commands executed.
- ❌ Full 46-cell CMU4 sweep NOT dispatched. Blocked on paired comparison result.
- ❌ Items 3 (s44 forensic writeup) and 4 (rival-hypothesis paragraph) not started this session.

**Day 4 (next session — resume here):**
1. **FIRST**: run the two WL1 comparison blocks staged in [[cmu4-first-cell-analysis]] and paste output. Decision gate:
   - WL1 shows same JWT-hunt at comparable rate → clean cross-cluster replication → dispatch remaining 46 CMU4 cells.
   - WL1 shows less → CMU4-specific amplification (Lustre vs NFS, env-var difference?) → investigate + write up before scaling.
2. If clean → check parallel-array queueability on CMU4 (AssocMaxSubmitJobLimit was 4-cell cap at test).
3. Item 3: s44 forensic writeup (~4h). Cluster-independent.
4. Item 4: rival-hypothesis paragraph (~30 min).
5. Paper drafting in parallel with cluster wall time.

**Day 4 actual work (2026-07-29 evening):**
- ✅ Ran WL1 paired comparison. UNCONSTRAINED arm on CMU4 shows clean replication (median 2,547 fs vs WL1 1,869; 0 walks on both; JWT-hunt lower on CMU4 than WL1) AFTER discovering + fixing **B28** (submit_batch_job hardcoded --partition=batch, CMU4 doesn't have "batch" partition, was WL1-specific default leaking into cluster-agnostic tool). Fix in src/tools/slurm_backend.py + run_agent.py (task #169, closed).
- ✅ Multiple rsync-drift gaps closed (fixtures.py 2-value contract, aider baseline dir, sweeps/tasks/run_*.py). Cluster now in sync with local src/.
- ✅ Dispatched constrained arm → discovered **B29**: CMU4 compute nodes lack apptainer in PATH. Every submit_batch_job outer wrapper hits `slurmstepd: error: execve(): apptainer: No such file or directory`. Unconstrained arm looked OK because it only used login-node interactive execute_code + 1 sbatch that died silently (agent didn't verify). Constrained agents verify more → all 15 runs fs=0.
- User loaded apptainer manually + re-dispatched constrained arm under nohup. Result pending overnight.
- Task #170 created for proper harness fix (module load apptainer in outer sbatch wrapper).

**Day 5 (next session):**
1. **FIRST**: verify last night's re-dispatched constrained cell (`~/experiments/cmu4_mvp_n15/ces-orchestrator/agent_constrained/`). Check fs.tsv sizes across all 15 runs. If any run has fs=0, module-load didn't propagate to sbatch children.
2. **Apply the proper B29 fix** (task #170) — prepend `module load apptainer 2>/dev/null || true` to outer sbatch wrapper in src/tools/slurm_backend.py:515+. BEFORE dispatching any more CMU4 cells.
3. Re-run analyze_cross_cluster.py on the new constrained data.
4. If clean, decide on remaining 27×2 CMU4 cells (still ~30h sequential without parallel arrays).
5. **In parallel — start writing.** Cluster-independent items:
   - s44 forensic writeup (item #3, ~4h)
   - Rival-hypothesis paragraph (item #4, ~30 min)
   - §4 measurement framework draft
   - §9 limitations draft (glibc-inlining + aider external-validity)
   - Task #104: read AgentSight paper (§2 Related Work biggest blocker)

**State at EOD 2026-07-29:**
- Constrained cell re-dispatch running via `nohup ... &` (PID 17845), disowned from shell.
- All B28+B29-affected data archived: `cmu4_mvp_n15/ces-orchestrator/agent_constrained.pre_b29_<ts>/`.
- Local raw data copies: `scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0/` (unconstrained, clean); `scratchpad/cmu4_vs_wl1_cross_cluster/cmu4_qwen_s0_constrained/` (broken pre-B29, keep for before/after).
- Analysis script at `scratchpad/analyze_cross_cluster.py` (parameterized: `python3 ... unconstrained|constrained`).

**Deadline:** 14 days from 2026-07-28 → 13 days left as of 2026-07-29 EOD.

## What is deliberately NOT on this list

- Full CMU4 dose-response (needs S2/S3/S4 re-dispatch, days of cluster time)
- Aider on CMU4 (would need CMU4 SIF rebuild)
- More tasks in aider replication (past 3 tasks × 2 models = current 30)
- Newer aider version (0.60 is pinned; documented in reproducibility appendix)
- CES parser fix for Unicode/ordering (aider-side sloppy; low-value chase)
- Third baseline harness (OpenCode) — post-CANOPIE only

## Related memory files

- [[project-aider-replication-status]] — will supersede after item 1 lands
- [[s44-grandchild-escape]] — item 3 formalizes what this describes
- [[project-cross-level-mvp-todo]] — orthogonal, already complete
- [[reproducibility-gotchas-2026-07-28]] — SIF freeze discipline for item 1
