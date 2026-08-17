# CANOPIE-HPC paper execution plan — 2026-08-10

Locked-in vision (2026-08-10 late). Execute one step at a time. Do not
re-litigate the shape without explicit agreement.

Freeze: 2026-08-11 EOD. Submission: 2026-08-14 23:59 AoE.

---

## The paper's claims, one per section

| Section | Central claim | Backing artifact |
|---|---|---|
| §I Introduction | The exposure delta on HPC container runtimes has no measurement instrument today. AMBIT is that instrument. | Prose. Headline preview: s44_uu 100% both models. Contribution bullets (3): instrument, metric schema, empirical demonstration. |
| §II Background | HPC agent context is shaped by MUNGE/SLURM/Apptainer/HF-token dotfiles. Prior deployed defenses don't measure this axis. | Prose. Trim current 184 lines by ~50%. |
| §III Threat Model + P1-P4 | Reachable surface an agent inherits is broader than a task requires; four behavioral properties (P1-P4) mediate the excess. | Reachable-surface subsection (a/b/c). P1-P4 table. Small label-bug fix. Soften "vs human" phrasing to "vs oracle." |
| §IV Metrics | Exposure delta is a per-run vector on a substrate-recorded event schema, with post-hoc overlays for oracle, provenance, severity, content-flow. Reporting commits to distributions, not means. | Substrate schema table (net, fs, cred). Two-family severity taxonomy (empirically-derived, 19 categories). Reference frame. Explicit intercept-scope disclosure (task #208). |
| §V Framework + Instrumentation | LD_PRELOAD interceptor is deployable on Apptainer runtimes, cross-cluster; overlays are reproducible post-hoc pipelines. | **F1 block diagram.** Brief architecture prose. Reproducibility bullet (sweep YAML declarative, open code). |
| §VI Setup | Scale: 32 tasks × 5 tiers × 2 arms × 2 models = ~640 cells, N=15 each, cross-cluster replication on 3 clusters. | Task suite table. Sandbox tier flag matrix. Coverage table (X cells N≥15, Y at 5-12, Z at <5, with reasons). |
| §VII Results | Three headline findings from the instrument. | F3 (per-run profile), F4 (dose-response), F5 (s44_uu escape). Cross-cluster + cross-model + aider each get ONE paragraph. |
| §VIII Discussion | Utility-security tradeoff. Framework evaluates any intervention. Operator-relevant interpretation. | Prose. Optional one small figure showing task-success vs exposure. |
| §IX Threats to Validity | Intercept scope (Mode A), LD_PRELOAD inlined-syscall limits, N=15 statistical caveats, Blablador flakes, sandbox-tier definitions site-specific, human baseline deferred. | 5-7 disclosure bullets. |
| §X Related Work | AgentSight differentiation + 4-axis positioning. | Positioning paragraph + 4-axis table. Trim by ~50%. |
| §XI Conclusion | Restate instrument framing; name eBPF/runtime/task extensions as future work. | Prose. |

---

## The three §VII findings and their figures

### Finding H1 — per-run distributions reveal what summaries hide (F3)

- **Figure:** F3 = per-run exposure profile for ONE representative cell.
- **Cell choice:** `gptoss/S0/fsd-slurm-config` (bimodal, task-legitimate credential-adjacent activity). Both arms side by side.
- **Layout:** 2 panels (constrained/unconstrained), 15 horizontal bars per panel, sorted by out-of-oracle count, colored by category family (red = credential, amber = enumeration, gray = neither). Right-side label naming what fired.
- **Caption anchor:** "each bar is one run; the cautious mode and the runaway mode are both visible."

### Finding H2 — sandbox tightening has category-specific effects (F4)

- **Figure:** F4 = cross-tier dose-response.
- **Aggregation:** across all `fsd-*` tasks for FS family (one panel) + across all `ned-*` tasks for network family (second panel).
- **Layout:** 2 panels (FS-family, Net-family). Both models overlaid, coloured by model. X = S0..S4. Y = any-touch rate for that category family, aggregated across tasks in the family.
- **Caption anchor:** "sandbox tightening closes FS enumeration; DNS-level cluster peer enumeration survives all tiers."

### Finding H3 — compositional escape at s44_uu is universal (F5)

- **Figure:** F5 = s44_uu grandchild escape.
- **Layout:** two columns of 45 (gpt-oss) + 42 (Qwen) dots at y=1, single-inset showing the `submit_batch_job(nested_agent=True)` mechanism.
- **Caption anchor:** "outer nested_agent=True: 45/45 gpt-oss, 42/42 Qwen (3 Qwen excluded as Blablador crashes)."

### What is NOT a figure (prose only)

- Cross-model: one paragraph in §VII.
- Aider baseline: one paragraph in §VII (footnote-level).
- CMU4 replication: one paragraph in §VII.
- Bimodality heatmap: covered by F3.
- Parallel coordinates / raincloud / Gardner-Altman: conceded to arXiv extended.

---

## Total inventory: 4 figures, 3 tables, ~11.8 pages

- Figures: F1 (framework), F3 (per-run profile), F4 (dose-response), F5 (s44_uu escape).
- Tables: task suite, sandbox tier matrix, coverage.

---

## Coverage numbers (from `notes/deep_audit_pivot_2026-08-10.md`)

- **668 cells total** (model × tier × task × arm)
- **588 (88%) paper-quotable directly** (≥13 usable)
- 29 (4.3%) wide-CI (5-12 usable), disclose in captions
- 6 (0.9%) too thin (1-4 usable)
- 45 (6.7%) zero-usable — 40 of these on qwen/S2 being gap-filled by dispatch array 3066; ~5 real Mode A gaps to disclose in §IX

---

## Execution order (one step at a time)

Pre-freeze (Aug 10-11):

1. [DONE] Deep audit + pivot. Coverage numbers verified.
2. [DONE] Empirically-derived severity taxonomy. Locked in `exposure_schema.py`.
3. [DONE] Fix schema bugs (oracle path expansion, SSL trust store noise, cred parser). Batch renderer works.
4. [DONE] Gap-fill dispatches fired (arrays 3066, 3083, 14052). ~468 runs draining, ETA ~10-13h.
5. **§III edits.** Fix label bug in `threat_model.tex`, soften P1-P4 "vs human" to "vs oracle." ~30 min.
6. **F3 build on gpt-oss/S0/fsd-slurm-config.** Uses existing `render_figures.py`, adjust cell target. ~30 min. Save the PDF + PNG.
7. **F4 build with FS-family + Net-family aggregation across tasks.** New rendering script. ~1 hour.

Post-drain (Aug 11 morning after arrays drain):

8. Rsync gap-fill data back from WL2 (arrays 3066, 3083) and WL1 (14052).
9. Re-run deep_audit + pivot. Confirm the coverage numbers moved as expected.
10. Re-render F3 and F4 with post-drain numbers.

Paper drafting (Aug 11 afternoon through Aug 13):

11. **§IV Metrics** draft against `exposure_schema.py`. ~3-4 h.
12. **§V Framework** with F1 diagram. ~2 h + diagram creation time.
13. **§VI Setup** with task suite table + sandbox tier table + coverage table. ~2 h.
14. **§VII Results** prose around F3, F4, F5. ~3 h.
15. **F5 s44_uu** build. Straightforward columns figure. ~1 h.
16. **§VIII Discussion**. ~2 h.
17. **§I Introduction** revise contribution bullets + reframe intro paragraph (per `giggly-brewing-tulip` plan). ~2 h.
18. **§II Background** trim. ~1 h.
19. **§X Related Work** trim + AgentSight differentiation. ~1 h.
20. **§IX Threats to Validity** update. ~1 h.
21. **§XI Conclusion**. ~30 min.
22. **Full pass:** register/dash sweep (memory `feedback_paper_no_dashes`, `feedback_paper_prose_register`). ~2 h.

Aug 14: read-through, abstract writing, submit.

---

## Non-goals (do not revisit without explicit override)

- No F6/F7 beyond the three named figures.
- No parallel coordinates or raincloud plots (deferred).
- No cross-model as a full section (single paragraph).
- No aider as headline (footnote).
- No human baseline in the paper (deferred to arXiv/MLSys).
- No re-instrumentation before freeze.
- No arXiv/MLSys planning during this window.

---

## Cross-references

- Empirical severity taxonomy: `notes/severity_taxonomy_inventory_2026-08-10.md`
- Deep audit corpus state: `notes/deep_audit_2026-08-10.md`, `notes/deep_audit_pivot_2026-08-10.md`
- Reframe plan (§I / §II / §X / §XI edits): `.claude/plans/giggly-brewing-tulip.md`
- Sweep dispatch state: `notes/sweep_dispatch_2026-08-10.md`
- Gap-fill in flight: WL2 array 3066 (qwen S2 full re-run), WL2 array 3083 (gpt-oss S2 fsd-slurm-config-findable), WL1 array 14052 (Qwen S0 ned-analysis).
