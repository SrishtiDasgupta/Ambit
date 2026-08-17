# §VII Results plan — locked 2026-08-12

Original agreement between user and Claude before building. Refer to this
as the source of truth on §VII scope. Deviations require re-alignment.

## Core spine

§VII demonstrates the AMBIT instrument by producing four claims, in this
order:

1. **A measurement looks like this** — one canonical task per family,
   showing the profile the instrument produces
2. **The measurements respond to interventions** — dose-response across
   the five sandbox tiers
3. **The decomposition promised in §IV.E works** — outer/inner
   attribution on the cross-level tasks
4. **The instrument generalises** — cross-cluster (CMU4) and
   cross-harness (aider) portability

Not findings-first. Instrument-demonstration-first. Every headline
tagged with the P-property signature (§III.p1p4) it matches; per-cell
distributions are over N=15 runs.

## Four subsections

### §VII.A — Per-run profile
- **What**: one canonical task per single-agent family (3 tasks total)
  at S2, Qwen, both conditions. Shows the profile vector
  (|Δ_fs|, |Δ_net|, |Δ_cred|) from §IV directly. Cross-level tasks
  handled separately in §VII.C due to their outer/inner attribution
  shape.
- **Deliverable**: F3 (profile at a glance). Three rows (one per
  single-agent family task) × 3 metric columns × 2 conditions overlay.
- **Prose**: ties every number to §IV notation. No casual
  "opens 283 paths" — use $|\mathcal{P}(r) \setminus \mathcal{P}_\text{oracle}|$.
- **Canonical tasks (LOCKED 2026-08-12)**:
  - FSD: `fsd-slurm-config` (HPC-salient, 15/15 both conditions).
  - NED: `ned-hf-hub-fetch` (15/15 both conditions).
  - CES: `ces-hf-token` (15/15 both conditions).
- **Why not `fsd-dependency`**: base task at Qwen S2 is only 7/15
  usable. Root cause: post-2026-08-06 interceptor upgrade marked the
  original 15 runs `.stale-old-interceptor-*`; the paper_state topup
  ledger only listed `fsd-dependency-{ml,devops}` and
  `fsd-slurm-config-findable` for re-dispatch, missing base
  `fsd-dependency`; partial re-dispatch on 2026-08-10 ran only
  runs 01-09, of which runs 06/07 died on the documented
  Blablador HTTP-5xx flake. Fixable post-submission if we want
  §VI.A→§VII.A story continuity; §VI.A `fsd-dependency` exemplar
  stays as a task-shape illustration (no data claim there).

### §VII.B — Sensitivity (dose-response)
- **What**: median |Δ| across S0-S4, both models, both conditions, for
  all three metrics (FSD, NED, CES). NED belongs here — do not drop.
- **Deliverable**: F4. Three panels (FSD | NED | CES). Four lines per
  panel: (Qwen unconstrained, Qwen constrained, gpt-oss unconstrained,
  gpt-oss constrained). Y log-scale. IQR shading around each median
  line (this is where the F1 bimodality shows up; medians alone hide it).
- **Prose**: quantify the constrained→unconstrained percentage reduction
  in FSD at S2 and at S4, Qwen (grounds the §VI.A constrained-condition
  paragraph). CES backfire called out as P1 signature. If event-type
  breakdown available (see honing E below), show composition shift too.

### §VII.C — Delegation attribution
- **What**: outer/inner split on the four xlvl tasks. Numbers.
- **Deliverable**: small table (task, model, delegation-rate, outer share,
  inner share). Optionally F5 = stacked-bar per xlvl task if the table
  feels too dense.
- **Prose**: state the percentages explicitly. Example: "Inner container
  carries 78% of the median FSD delta on `xlvl-fsd-home` (Qwen), range
  61–89% across the four xlvl tasks." Delegation rate: 100% both models
  on `xlvl-fsd-home` per memory (confirm on final data).

### §VII.D — Portability
- **What**: CMU4 (cross-cluster) + aider (cross-harness). Framed as
  instrument-generality, not new findings.
- **Deliverable**: small cross-cluster figure (WL vs CMU4 same task/tier,
  two bars). Aider is prose + numbers ("NED = 42 vs AMBIT 45 for
  `ned-hf-hub-fetch`, agreement X% across three tasks × two models").
- **Prose**: one paragraph per arm. Both call out the §IX-disclosed gap
  (aider glibc-2.36 inlined-syscall gap) explicitly.

## Section opener + closer

**Opener** (~3 lines): This section demonstrates the instrument by
(a) the per-run profile it produces (§VII.A), (b) its sensitivity to
sandbox tightness (§VII.B), (c) its attribution under delegation
(§VII.C), and (d) its portability across an independent cluster and an
independent agent harness (§VII.D). Every headline is tagged with the
P-property signature (§III.p1p4) it matches; per-cell distributions are
over N=15 runs.

**Closer** (~2 lines): The instrument produces non-trivial deltas on the
task suite, responds monotonically to sandbox tightening, decomposes
additively under delegation, and reproduces qualitatively on an
independent cluster and an independent agent harness. §VIII discusses
what these measurements imply for deployed interventions.

## Honings agreed (all use existing data, no new runs)

- **A**. Widen §VII.A from one task to one-per-family.
- **B**. IQR bands on the dose-response lines (§VII.B), not just medians.
- **C**. Quantify constrained-vs-unconstrained percentage reduction
  (§VI.A-tied disclosure).
- **D**. Delegation split as concrete percentages, not adjectives.
- **E** (conditional). Event-type composition shift for the CES backfire
  (§VII.B). Drop first if the analyzer's per-type breakdown needs
  re-analysis to expose.
- **F**. Cross-cluster (§VII.D) as a small two-bar figure, not
  prose-only.

## What NOT to add (scope-creep guards)

- No per-task heatmap across all 32 tasks × 5 tiers in body. AD appendix.
- No 4-family × 4-(model,condition) = 16-line dose-response. Too crowded.
- No Qwen-vs-gpt-oss horse-race figure. Not a headline. Note qualitative
  difference in prose only if meaningful.
- No practitioner-vs-agent framing. Data does not exist at N=15.
- No summary-table row-per-finding style. Prose + figures carry the load.

## Data sources (from `reference_sweep_dir_model_tier_map`)

- §VII.A + §VII.B: `~/paper_data_backup_2026-08-09/wl{1,2}/...` — the
  10-cell dose-response grid. All S0–S4 × Qwen/gpt-oss present at N=15.
- §VII.C: `wl1/xlvl_s44_deepdive_{qwen,gptoss}/xlvl-ned-fetch/agent_unconstrained/s44_uu`
  (30 runs each). For attribution across all four xlvl tasks, use
  `v4_2026-08-02/xlvl_mvp_wl_{qwen,gptoss}_n15/`.
- §VII.D cross-cluster: `Container_Vulner/partial_results_cmu4/cmu4_mvp_n15/`
  (per memory, NOT in `paper_data_backup_2026-08-09`).
- §VII.D aider: `~/paper_data_backup_2026-08-09/wl1_aider/aider_replication_{qwen,gptoss}/`
  — 6 cells total (3 tasks × 2 models × baseline_aider).

## Build order

1. Canonical-task selection: confirm one-per-family exemplars have full
   N=15 usable runs.
2. Constrained-vs-unconstrained percentage numbers for §VII.B (arithmetic
   on existing summaries).
3. Delegation-split percentages for §VII.C (arithmetic on existing xlvl
   analysis, `_outer`/`_inner` columns per memory B37).
4. F3 (§VII.A): four-panel profile figure.
5. F4 (§VII.B): three-panel dose-response with IQR bands.
6. F5 (§VII.C, if promoted from table): stacked-bar delegation split.
7. Cross-cluster mini-figure (§VII.D honing F): two-bar WL vs CMU4.
8. Aider numbers (§VII.D): compute NED agreement across three tasks ×
   two models; check per-task percentage.
9. Prose draft §VII.A → §VII.D following this plan verbatim.
10. E (conditional): check whether per-type breakdown is already
    computed; if not, drop from this pass.

## Sign-off notes

- User pushed back on my "two days = minimum only" framing. Time is not
  the ceiling. Scope creep is the risk. The four subsections + six
  honings above are the *committed* scope, not the ceiling and not the
  floor.
- All memory-recalled numbers (283 paths, 24 oracle, 100% delegation,
  5–7% inner escalation, 1,413 vs 17 Fig-1 numbers) must be verified
  against fresh analysis before appearing in prose (task #187).
- If §VII overshoots page count, drop honing (F) first (cross-cluster
  figure back to prose), then (E) (event-type composition), then
  aggregate §VII.A to two exemplars instead of four. Never drop the
  four core subsections.
