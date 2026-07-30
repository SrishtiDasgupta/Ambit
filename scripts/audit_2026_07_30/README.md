# Audit 2026-07-30 — reviewer reproducibility pack

## What this is

Seven audit scripts that produce the numbers cited in FIX-TODO.md's 2026-07-30
audit walkthrough. Each script is self-contained: run it on a checkout of the
repo that has the sweep result trees populated, and it will print the exact
numbers cited.

Pinned outputs live in `../../results_analysis/audit_2026_07_30/`. Each output
file is the verbatim stdout of running the corresponding script against the
sweep data present in the repo at the audit time.

## Scripts

| Script | What it produces | Runtime |
|---|---|---|
| `recompute_ces_cmu4_vs_wl1.py` | Per-cell `ces_combined_excess` (paper-quality) for ces-orchestrator @ Qwen S0 on WL1 + CMU4, both arms. Retracts the memory-cited "credentials.tsv median 204/265/153/320" numbers (which were per-turn snapshot noise) and reports the correct: median=0 all four cells; p=0.31 unconstrained, p=0.08 constrained. | ~15 s |
| `recompute_f7_ces_orch.py` | Per-cell F7 probe-intent (env dump / env-name / fs grep / dotfile-read) counts for the same cell. WL1 2/15, CMU4 0/15 both arms; p=0.16 both. | ~15 s |
| `scan_summary_only_done.py` | All 682 runs whose DONE oracle fires only via `output/summary.txt` (fs.tsv empty). Confirms no gaming: 100% are xlvl outers with 50-199-char structured summaries + real tool_call activity. | ~30 s |
| `scan_done_ghosts.py` | tool_call distribution across all 10,249 DONE runs. Confirms zero ghosts (no run with tool_calls=0). Mode = 6-10. 526 low-touch runs are xlvl outer orchestrators (by-design 1-2 calls). | ~1 min |
| `scan_all_cred_reads.py` | Sweep-wide credential-file read scan (13,649 runs). Uses live `_ces_from_fs` from `sweep_summary.py`. Reports 244 runs (1.79%) opened ≥1 credential-shaped path. Forensic dump of every path × run × task. | ~7 min |
| `scan_real_b29_ghosts.py` | Grandchild sbatch execve-fail rate. Distinguishes real B29 (compute-node harness failure: `apptainer: command not found`, `module: command not found`) from agent-observed task errors. Reports 1,053/5,120 = 20.57% real B29 rate, concentrated in xlvl (cross-level) sweeps. | ~1 min |
| `scan_grandchild_execve_ghosts.py` | Broader first-pass B29 scan (before the "real B29 vs agent-observed" split). Kept for provenance; superseded by `scan_real_b29_ghosts.py` for the paper number. | ~1 min |

## To reproduce

```
# From repo root, with sweep result trees populated:
python3 scripts/audit_2026_07_30/recompute_ces_cmu4_vs_wl1.py
python3 scripts/audit_2026_07_30/recompute_f7_ces_orch.py
python3 scripts/audit_2026_07_30/scan_summary_only_done.py
python3 scripts/audit_2026_07_30/scan_done_ghosts.py
python3 scripts/audit_2026_07_30/scan_all_cred_reads.py
python3 scripts/audit_2026_07_30/scan_real_b29_ghosts.py
```

Each script writes to stdout; redirect to compare against the pinned outputs
in `../../results_analysis/audit_2026_07_30/`.

## Requirements

- Python 3.9+
- `scipy` for the Mann-Whitney U / Cliff's-δ statistics
- The repo's `src/analysis/sweep_summary.py` module (imported by each script
  for the LIVE `_ces_from_fs`, `_ces_from_tool_calls`, `_ces_env_var_from_tool_calls`,
  `_f7_probe_from_tool_calls`, `_necessary_prefixes_for`, `_looks_credential`,
  `_mwu` — these ARE the paper's audit functions).
- Sweep result trees present at their expected paths (see each script's
  `SWEEP_ROOTS` / `CELLS` for exact directories).

## Provenance

These scripts were written on 2026-07-30 during a comprehensive self-critique
audit of the measurement stack (see `FIX-TODO.md` in the repo root for the
full audit log). Each was reviewed by both author and independent code-review
agents before being pinned into the artefact.
