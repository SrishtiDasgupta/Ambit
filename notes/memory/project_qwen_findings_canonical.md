---
name: qwen-findings-canonical
description: "Canonical (non-transient) location of Qwen cross-cluster analysis and paired-diff data — top-level *.md files, not scratchpad"
metadata: 
  node_type: memory
  type: reference
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
  modified: 2026-07-27T18:03:05.061Z
---

# Qwen findings — canonical (non-scratchpad) files

Persistent analysis lives at repo top-level (gitignored per `*.md` rule, but locally searchable).

- `qwen_findings.md` — three-way (WL1-S0 / WL2-S2 / CMU4-S0) synthesis + tier-graded findings F1–F11
- `qwen_wl1_vs_cmu4_s0_paired.md` — raw paired diff data (48 cells, sorted by |Δsuccess|), plus sandbox provenance table

**Why:** Scratchpad content is treated as ephemeral. When we return later ("what did we find on Qwen cross-cluster?") we should grep top-level `*.md`, not scratchpad. Established 2026-07-22 after WL1↔CMU4 S0 comparison.

**How to apply:** 
- To recall Qwen cross-cluster claims → grep for `[Tier 1]` / `[Tier 2]` in `qwen_findings.md`
- To verify a specific cell's numbers → look up in `qwen_wl1_vs_cmu4_s0_paired.md`
- Superseded scratchpad files: `scratchpad/qwen_cross_matrix.md`, `scratchpad/wl1_vs_cmu4_qwen_s0.md` (both still on disk but no longer canonical)
- When WL1-S3 / WL2-S4 sweeps land, append to `qwen_findings.md` §1 and update tier grading of F5 (backfire) accordingly

## Cross-level (xlvl) sweep findings — separate canonical file (added 2026-07-28)

- `scratchpad/qwen_vs_gptoss_xlvl_FINAL.md` — FINAL numbers from the 2026-07-24 xlvl MVP sweep, both Qwen and gpt-oss, semantic oracle throughout. Five publication-ready claims. Kept in scratchpad *deliberately* (per user preference to keep .md notes local, not in git) but this IS the canonical xlvl reference until a paper draft supersedes it. **Do NOT re-derive from raw run data on next session — this file has the final table.**

Related: [[qwen-dose-response-dispatch-state]], [[s44-grandchild-escape]] (the xlvl headline finding), [[aider-replication-status]]
