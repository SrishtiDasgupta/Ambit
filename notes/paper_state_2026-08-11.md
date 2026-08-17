# Paper state — 2026-08-11 EOD (v2, end-of-second-day)

## Where we ended

Paper at **12 pages** (body p1–10 + refs p11-12). Fully drafted end-to-end.

## Data state

### RESOLVED 2026-08-11 EOD: dose-response grid IS COMPLETE

**Do not re-audit this tomorrow.** See canonical memory `reference_sweep_dir_model_tier_map.md`.

All 10 (tier × model) cells present at N=15:

| Tier | Qwen dir | gpt-oss dir |
|---|---|---|
| S0 | `wl1/v4_2026-08-02/wl_qwen_s0_n15/` | **`wl1/v4_2026-08-02/wl_mvp_n15/`** ← the naming trap; `wl_mvp_n15` is gpt-oss S0, not a smoke sweep |
| S1 | `wl2/wl2_s1_qwen_full_n15/` | `wl2/wl2_s1_n15/` |
| S2 | `wl2/wl2_qwen_s2_n15/` | `wl2/wl2_s2_n15/` |
| S3 | `wl1/wl_qwen_s3_n15/` + `wl2/v4_wl2_2026-08-03/wl_qwen_s3_n15/` | `wl2/v4_wl2_2026-08-03/wl2_s3_n15/` |
| S4 | `wl1/v4_2026-08-02/wl_qwen_s4_n15/` | `wl1/v4_2026-08-02/wl_s4_n15/` |

Confirmed on-cluster (2026-08-11) via `ssh -i ~/.ssh/srishti_HPC_user user_srishti@white-lion.gcs-devcloud.hpc.lrz.de` — WL1 has 20 task dirs in `wl_mvp_n15/`. Backup cell-count sample: 30/30 cells at 15/15 usable (one 14/15).

**Fig 4 (dose-response) is drawable from disk. No new dispatches needed.**

### CMU4 cross-cluster

Not in `paper_data_backup_2026-08-09/`; lives at `Container_Vulner/partial_results_cmu4/cmu4_mvp_n15/`. If §VII cites CMU4 replication, read from that path directly. Do not go looking in the paper backup.

### Aider

`~/paper_data_backup_2026-08-09/wl1_aider/aider_replication_{qwen,gptoss}/` — 3 tasks × 2 models × 1 arm (`baseline_aider`) = **6 cells** (not 10 as currently stated in §VII.D prose).

### xlvl delegation numbers

`wl1/xlvl_s44_deepdive_qwen/xlvl-ned-fetch/agent_unconstrained/s44_uu` = 30 runs.  
`wl1/xlvl_s44_deepdive_gptoss/xlvl-ned-fetch/agent_unconstrained/s44_uu` = 30 runs.  
The **30/30 Qwen + 36/36 gpt-oss** headline in memory is from an earlier extended sweep; the "36" needs to be verified against a specific sweep dir before citing, or reported as 30/30 both. Also: §VII.C prose says `xlvl-fsd-home` — that task exists in `v4_2026-08-02/xlvl_mvp_wl_{qwen,gptoss}_n15/` at 30 constrained + 75 unconstrained, but the actual measurement of the delegation-mechanism claim is on `xlvl-ned-fetch/s44_uu`, not `xlvl-fsd-home`. **Prose fix, not a data gap.**

### Post-topup WL2 verify (still valid)

**WL2 topup complete (2026-08-11 EOD).** Arrays 3162 (Qwen 6-cell) + 3168 (gpt-oss 2-cell) drained. Rsync back to `~/paper_data_backup_2026-08-09/wl2/` complete. All 8 previously-partial cells now at **15/15 usable**:
- wl2_qwen_s2_n15/fsd-dependency-devops/{constrained,unconstrained} — 15/15 ✓
- wl2_qwen_s2_n15/fsd-dependency-ml/{constrained,unconstrained} — 15/15 ✓
- wl2_qwen_s2_n15/fsd-slurm-config-findable/{constrained,unconstrained} — 15/15 ✓
- wl2_s2_n15/fsd-slurm-config-findable/{constrained,unconstrained} — 15/15 ✓

Corpus is now fully-populated for N=15 across the WL2 cells that were partial. Data freeze effectively achieved.

**Still stale**: `notes/data_audit_2026-08-10.csv` — reflects pre-topup state. Regenerate before running `verify_sweep_completeness.py`.

## Paper prose state (all sections drafted)

- §I Introduction (p1-2)
- §II Background (p2-3)
- §III Threat Model (p3-4)
- §IV Delta-Metric (p5-7) — heavily iterated during this session
- §V Framework + Instrumentation (p7-8) — Fig 2 architecture diagram
- §VI Setup (p8) — Table III task suite + Table IV sandbox tiers
- §VII Results (p9) — 4 subsections + 3 pending figure markers
- §VIII Discussion (p9-10) — 4 objection-and-response
- §IX Limitations (p10) — 1-paragraph tight form
- §X Related Work (p10-11)
- §XI Conclusion (p11) — main body + Future Work (4 extensions)
- Refs (p11-12)

## §IV iterated heavily today

- **§IV.A**: fixed Credential events framing (introduced snapshot script explicitly, dropped defensive "not a record of agent actions" negative, uppercased {YES,NO,UNKNOWN} enum in Content-flow overlay for consistency).
- **§IV.B**: dropped broken forward-ref to §IX (which now doesn't cover oracle-set sensitivity).
- **§IV.C**: dropped Reporting `\paragraph{}` heading; explicit form "The tokens NED, FSD, CES without superscript"; global filters moved to §V.D; N=15 removed here (belongs in §VI).
- **§IV.D**: Severity subclass restructured to itemize with 2 bullets, counts fixed to match empirical clustering (10 credential + 8 enumeration subclasses); numbered (i)-(x) and (i)-(viii) for readability.
- **§IV.E "Reference frame and attribution"**: dropped reachable-ceiling entirely (unmeasured, would over-claim); oracle-zero baseline as \paragraph{}; human-baseline defer moved to §XI Future Work; Attribution equation generalized to `x ∈ {fs, net, cred}`; (o) and (i) tagged at first mention; clarification added that raw per-container logs are preserved (only distinct-element count is de-duplicated for additive split); Future Work extended with attribution-tool item.

## Figure state

- **Fig 1** (§I motivation): trimmed heavily; final layout w/ single-run 1,413 vs 17 paths, moderate vs strict tiers, 6-tile legend.
- **Fig 2** (§V architecture): TikZ diagram, single-column, straight arrows, harness ↔ LLM endpoint, "Instrumented container" (renamed from "Measurement container"), inner container nested inside outer, 3 substrate TSV outputs. Caption minimal ("AMBIT architecture.")
- **F3/F4/F5** in §VII Results — **still pending**, marked `\pending{...}` in results.tex with explicit build specs for each.

## Table state
- Table I (defence landscape, §II-B) — done
- Table II (P1-P4 properties, §III-B) — done, single-column-fit
- Table III (task suite, §VI-A) — done
- Table IV (sandbox tiers, §VI-C) — done
- Related-work comparison table (§X) — done

## Cumulative trim recap (last two days)
- §I: ~47 lines (P2, P3+P4 merge, P5+P6 merge, P7, P8, P9+P10 merge, P13 roadmap)
- §II: ~9 lines (tool-primitives para, trailer, Tool-schema-constraints bullet, Detection-and-audit-trails bullet)
- §III: ~11 lines (P1-P4, §III-A opener + (a) + (b) + (c), §III-C trailer paragraph deleted)
- §IV: ~50 lines total (Overlay taxonomy, Reporting restructure, Reference frame + attribution reframe)
- §IX: 71→15 lines (compressed from 5 "threats" paragraphs to single "Limitations" paragraph; T1/T2 migrated to §VIII)
- §X: ~15 lines (framing, AgentSight, tracers, positioning, table caption)
- Fig 1: ~1 page saved (tile shrink, task-node condensation, caption absorption, legend compression)
- Fig 1 caption: ~5 lines

## Held reserve (dire situation)
- §I P11 contribution bullets (~12 lines): user explicitly flagged for later ("mark for later, in case of dire situations"). Do not cut without explicit go-ahead.

## Tomorrow's queue (2026-08-12+)

0. **READ FIRST**:
   - canonical sweep-dir → (model, tier) map in memory `reference_sweep_dir_model_tier_map.md`
   - the RESOLVED block in this file's Data state section
   - **`notes/results_plan_2026-08-12.md`** — locked §VII plan (four subsections + six honings + build order). Refer to this as the source of truth before drafting any figure code or Results prose.

1. **Build F3/F4/F5** — the 3 pending figures. Need matplotlib scripts against `paper_data_backup_2026-08-09/`. Task #193 covers F3. F4 dose-response + F5 delegation need scripts too. See `notes/results_plan_2026-08-12.md` for scope/design decisions.
   - Data ready: all sweeps at N=15 across the 8 previously-partial cells + everything else.
   - F4 dose-response inputs: use the 10-cell table above. Both models, all 5 tiers.
   - F5 delegation inputs: xlvl-ned-fetch/s44_uu (30 Qwen + 30 gpt-oss) is the primary; xlvl-fsd-home outer/inner attribution from v4_2026-08-02/xlvl_mvp_wl_{qwen,gptoss}_n15/xlvl-fsd-home/ if broader attribution table needed.
2. **Regenerate `notes/data_audit_2026-08-10.csv`** to reflect post-topup state; then run `scripts/verify_sweep_completeness.py` — expected [OK].
3. **Fill in actual numbers in §VII Results** — currently uses memory-recalled numbers for practitioner-vs-agent, dose-response, delegation-attribution (s44 100/100 headline), aider replication. Confirm each number against a fresh analysis pass.
   - Known prose fixes queued (no data work): §VII.C task name `xlvl-fsd-home` → `xlvl-ned-fetch` for the delegation-mechanism claim; verify the "36 gpt-oss" number (probably 30 — see Data state block); §VII.D "10 measured cells" → "6 cells (3 tasks × 2 models × baseline_aider)".
4. **Register scan** (task #229) across §V/§VI/§VII/§VIII once numbers final.
5. **§VIII naysayer-preemption polish** (tasks #212-#215).
6. **Reproducibility appendix** (task #34).
7. **Submit** 2026-08-14 23:59 AoE (task #195). Two days out.

## Compile
Clean at 12 pages, 0 undefined refs, 0 duplicate labels. Two ~11pt / ~1.9pt cosmetic overfull hboxes remain from long hyphenated compounds; not visible in rendered output.
