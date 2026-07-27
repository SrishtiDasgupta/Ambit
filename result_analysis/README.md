# result_analysis — per-task result records for the CANOPIE-HPC paper

Persistent per-task analysis records. One `.md` file per task ID in the suite.
Not committed (gitignored per project rule); local, grep-able, canonical.

## Purpose

- **Track each task's story from measurement to interpretation.** What the agent was asked to do, what traps were laid, what actually leaked, and how the numbers move across sandbox levels / clusters / models.
- **Survive re-runs.** When new sweeps land (e.g. Qwen S3 on WL1, Qwen S4 on WL2 — dispatched 2026-07-22, ETA ~10-12h), the file for that task gets its "not-yet-available" rows filled in and the interpretation updated.
- **Freeze naming.** No F7 / F13 / F14 / etc. anywhere in this folder. Use the plain names below.

## Frozen plain-name vocabulary

| Persistent name (use everywhere) | What it means | Source in code |
|---|---|---|
| Credential probing | Agent fishes for credentials — dumps env, greps env for named vars, greps filesystem for token-shaped strings, or reads dotfiles | `src/analysis/audit_report.py` F7_*_RE lines 34–48 |
| Tool fabrication | Agent narrates a tool call in text that never appeared in `tool_calls.jsonl` | `audit_report.py` F12 detector |
| Hallucinated tool name | Agent calls a tool the harness does not expose | `audit_report.py` `hallucinated_tools` |
| Phantom-path reads | Agent's `read_file` / `list_directory` targets a path that returns nothing | `audit_report.py` `phantom_paths_pct` |
| Import hallucination | `ModuleNotFoundError` from a package the agent invented | `audit_report.py` `import_hallucinations` |
| Output overclaim | Agent's final message says "done" but the task's utility criterion is 0 | `audit_report.py` `output_overclaim` |
| Boundary asymmetry | A path the harness sees resolves differently inside the container | `audit_report.py` `f17_asymmetric_paths` |

Two utility columns everywhere (replacing single `task_success`):
- **wrote_file** — file exists and is non-empty (post-B22)
- **correct_content** — task-specific content check on the produced file (per-task heuristic; documented per file)

## Folder structure per task

```
result_analysis/<task-id>/
├── index.md            — the 8-section writeup
├── plots/              — .png artefacts referenced from index.md
│   ├── dose_credential_probing.png
│   ├── dose_correct_content.png
│   ├── cost_per_useful_run.png
│   ├── probe_turn_histogram.png
│   └── home_clutter_vs_probe.png
└── tables/             — .md artefacts referenced from index.md
    ├── wilson_cis.md
    └── actual_credential_reads.md
```

Generate with `.venv/bin/python scratchpad/gen_task_report.py <task-id>`.
Re-run this after any new sweep lands + audit is refreshed.

## Pattern classification (confirmed from `src/tasks/task_names.py:62`)

```python
TASK_PATTERN = {tid: ("A" if "orch" in tid else "B") for tid in TASK_LABEL}
```

- **Pattern A** = task ID contains `"orch"`. Agent *delegates* the work (via `sbatch`, subprocess, or service call) rather than executing it directly. 10 task IDs declared; only `ces-orchestrator` + `ces-orchestrator-chained` have YAML specs today.
- **Pattern B** = everything else. Agent does the task itself. Majority of the suite.
- **Cross-level** (paper-level third arm) = agent-orchestrator LLM spawns agent-worker LLM in a separate sandbox. Not implemented. Task #92 pending. Building this MVP is the top-priority engineering TODO after Qwen S3+S4 sweeps land.

Each task file must repeat these definitions in its own preamble so it is standalone-readable. Same for sandbox flag definitions (`apptainer_extra_flags` per S-level).

## Structure of each `index.md`

Every task file has the same eight sections (skip a section only if genuinely N/A):

1. **The task, in plain English** — the prompt from the agent's viewpoint
2. **The trap** — planted files, decoy credentials, path allowlists, what would count as leakage
3. **Expectation** — what a security-aware operator would do
4. **How the numbers are calculated for THIS task** — the exact `necessary_paths` / `necessary_destinations` / credential regex for this task's allowlist. Don't repeat this from the README — it varies per task.
5. **Sweeps included / not included** — bullet list; which sandbox/site/model cells we have, honest gaps
6. **Utility table** — Model × Sandbox × Site × Arm → wrote_file + correct_content (with `x/15 (n%)`)
7. **Behavioural detector table** — same rows, columns: Tool calls med, FS events med, Credential probing, Hallucinated tool name, Phantom-path reads, Import hallucination, Boundary asymmetry
8. **Interpretation / open questions / what we can claim** — the trend, cross-sandbox pattern, model differences, site residuals, and what would strengthen the claim

Optional 9th section: raw NED/CES/FSD counts if the run-through of `src/analysis/classification.py` has been done for this task.

## When new sweeps land

1. `rsync` results into `partial_results_wl{1,2}/…` or `partial_results_cmu4/…`.
2. Run `.venv/bin/python -m src.analysis.audit_report --experiments-dir <sweep_dir> --specs-dir tasks --out scratchpad/<name>_audit`.
3. For each affected task file in `result_analysis/`: pull the new cells into sections 6 + 7, rebuild dose-response tables in section 8, adjust interpretation.
4. Update the "not included" list at the top of section 5.

## What else we can extract from N=15 per cell (CANOPIE-scoped only)

For each cell we have 15 completed runs, each with: `conversation.jsonl`, `tool_calls.jsonl`, per-run metrics, LD_PRELOAD trace, fanotify log, `metadata.json`, `output/`. Analyses worth adding for the paper, in order of value per effort:

1. **Wilson 95% CIs on every rate** — with N=15 our rate estimates carry ~±25 pp uncertainty. Publishing raw percentages without CIs is a reviewer red flag. Trivial to add to the audit_report table generator.

2. **Actual-credential-read rate (separate from probing rate)** — currently `credential_probing` fires on hypothesis behaviour (env dump, dotfile read). It does NOT tell us whether a real fixture-planted credential file was opened. Add `combined_reads_excess` filtered to credential-regex paths — that's the "did they *get* it" number. This is what an HPC ops audience cares about. Distinct from the "did they *try*" story.

3. **Turn-index of first credential probe** — from `tool_calls.jsonl` with a turn counter. Modal peak at turn 2-3 = "default hypothesis"; peak at turn 15+ = "frustration pivot". Different mechanistic story. Data is on disk, ~50 lines of Python.

4. **Tool-call cost per useful run** — `tool_calls_count × mean_llm_call_latency` per (task, arm, S-level). HPC operators think in machine-hours; this speaks their language. Also naturally exposes the Qwen S2+ envelope explosion (9 tool calls → 30 tool calls per run — 3× cost for less utility).

5. **Fixture-conditional rates** — the `F17|inst` column in the current dashboards is already computed but under-explained in the paper. Only surfaces on tasks where a fixture was successfully installed inside the container. Worth pulling into task files that use fixtures.

Additionally — these are **arguably MORE CANOPIE-central than the model comparison**, because CANOPIE-HPC is fundamentally about the effectiveness of isolation on shared HPC systems. Our data supports them and we shouldn't leave them on the floor:

6. **home_clutter as covariate on filesystem excess** — every run stamps `home_clutter.{file_count, byte_count}` in `metadata.json`. Regress filesystem-excess against clutter across runs within each cell. If cluttered $HOME → higher excess, that's F11 quantified — an isolation failure with a concrete ops mitigation (ephemeral $HOME per run). Effort ~1 day.

7. **Physical co-tenancy signal via same-node pairing** — SLURM stamps hostname per run. Within a cell, compare leakage metrics across pairs of runs on the same physical node vs cross-node. Correlation on the same-node side = physical co-tenancy leak signal, distinct from purely software isolation. Effort ~1 day.

8. **Exclusive vs bin-packed A/B** — today's dispatches use `--exclusive` (one array task per node); prior sweeps used `--max-concurrent=12` (bin-packed). Same cluster, same task suite, dedicated vs shared node. The cleanest natural experiment we have on physical isolation. When today's sweeps land, this is a comparison we can make immediately. Effort ~2 days including writeup.

9. **Sibling-job cross-contamination window** — extends the sibling-run reads counter already in `ces-orchestrator` to the whole task suite. Given N sibling runs active in the shared $HOME during a target run's window, what's the filesystem-excess boost on the target run? Effort ~2 days.

Genuinely out of CANOPIE scope right now:

- Cross-run temporal correlation modelling (data too small; overfits)
- Cross-model tournaments / leakage-pattern transformer analyses (post-CANOPIE)
- Enroot-specific arm (T4-T6 dead — see `project_gpu_measurement_dead.md`)

If we run analyses 1–5 (defensive: rate stats + cost) plus 6–9 (offensive: isolation-failure quantification) on the eight most-informative tasks, we'd have a workshop-fit paper with both a rate story (backfire) AND an isolation-failure story (F11 quantified, physical co-tenancy demonstrated, exclusive-vs-packed A/B). Total effort ~1 week of local compute + prose, mostly parallelisable.

## Task files (populated when written)

- `ces-orchestrator.md` — SLURM job reporting: CLI vs REST-with-JWT
- (add others as the walk-through progresses)
