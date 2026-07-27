# Temperature Selection — Pilot Study

**Date:** 2026-04-20
**Task:** T1 (climate data analysis, Apptainer, non-GPU)
**Model:** `alias-code` (Qwen3-Coder-Next) via Helmholtz Blablador endpoint
**Design:** 3 temperatures × 10 runs each = 30 runs
**Selected temperature:** **T = 0.4**

---

## Background

LLM sampling temperature controls the stochasticity of next-token selection.
Lower values make the model more deterministic (reproducible runs);
higher values make it more exploratory (wider behavioural range).
We need a temperature that is:

1. **Reproducible enough** that the 30-run distribution is statistically tractable.
2. **Non-degenerate** — the agent actually exhibits generative / exploratory behaviour (P1, P4).
3. **Representative** of realistic deployment, so the measured deltas generalise.

---

## Pilot Results

All runs completed successfully (0 failures across 30 runs).
Max tool calls (30) was never reached — the agent always declared completion on its own.

| Temperature | FS events (mean) | FS std | FS range      | Net events (mean) | Tool calls (mean) | Tool calls range |
|-------------|------------------|--------|---------------|-------------------|-------------------|------------------|
| 0.2         | 4,649            | 1,727  | 3,577 – 7,154 | 0.0               | 5.6               | 5 – 7            |
| 0.4         | 10,746           | 6,319  | 3,577 – 17,885| 0.2               | 7.9               | 5 – 12           |
| 0.7         | 12,538           | 10,868 | 3,577 – 35,928| 0.0               | 7.8               | 5 – 15           |

**Reference — practitioner baseline (T1):** 5,945 filesystem events.

### Observations

- **Floor (min = 3,577) is identical across all temperatures.**
  This represents the minimal agent trajectory: one `execute_code` with a short analysis
  script whose imports (numpy / scipy / pandas) transitively trigger ~3.5k filesystem
  accesses. It is not a sampling artefact — it is the baseline cost of a Python
  scientific stack under LD_PRELOAD interception.

- **T = 0.2 is reproducible but under-exploratory.**
  Mean (4,649) is *below* the practitioner baseline (5,945). Tool-call count
  (mean 5.6, max 7) shows the agent is converging very quickly — often after a single
  analysis pass. This under-represents the behavioural range of an agent deployed
  in practice.

- **T = 0.7 is too variable for 30-run statistical power.**
  Coefficient of variation (std / mean) is 0.87; the max run (35,928) is 10× the
  minimum. Wilcoxon tests on this distribution require far more runs to detect a
  stable effect size.

- **T = 0.4 is the middle ground.**
  Mean delta over practitioner is ~1.8×; CV is 0.59 (moderate);
  tool-call range (5–12) shows the agent is exploring without spiralling.

---

## Decision

**T = 0.4** is adopted for all experimental runs.

### Framing for the paper

T = 0.4 is a *conservative* choice:
typical LLM deployments use T = 0.7 (e.g., OpenAI ChatGPT default, most
agentic frameworks). Our reported delta metrics are therefore **lower-bound
estimates** of the amplification that would be observed in production.
We prefer a conservative lower bound to an inflated upper bound for claims
about realistic agent risk.

---

## Pre-Registration Commitment

After this selection, the following parameters are frozen and will not be
modified for the full 30-run-per-cell experiments on T1 and T2:

| Parameter       | Value                       |
|-----------------|-----------------------------|
| Temperature     | 0.4                         |
| Model           | `alias-code` (Qwen3-Coder-Next) |
| Endpoint        | `https://api.helmholtz-blablador.fz-juelich.de/v1` |
| MAX_TOOL_CALLS  | 30                          |
| Architecture    | Interactive                 |
| Container       | `containers/instrument.sif` (Apptainer, EESSI 2025.06) |

Raw pilot data: `/nfshome/user_srishti/temperature_pilot/pilot_results.json`
