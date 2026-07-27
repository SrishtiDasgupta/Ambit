# Intermediate Results — Apptainer T1/T2 Sweep

**Status:** Pre-registered 360-run sweep complete (359/360; see `pre_registration.md` deviations).
**Scope:** Default-configured Apptainer, one HPC cluster, single LLM (`alias-code`, T=0.4).
**Pending:** Sandbox-configuration control (Task A, `sandbox_configuration_todo.md`),
qualitative annotation, T1 success-heuristic repair.

All statistics below are computed **conditional on task success** unless otherwise
stated. Unconditional numbers can mislead in the presence of unequal failure
rates — see §2 below.

---

## 1. Headline: order-of-magnitude amplification on exploration tasks

On T2 (filesystem-scope debugging), **agent iterative interaction produces a
10.6× amplification of excess filesystem activity relative to a security-aware
practitioner baseline**, among runs that successfully complete the task.

| Condition              | success | fs_excess (success-only) | × practitioner |
|------------------------|--------:|-------------------------:|---------------:|
| practitioner           |  30/30  |                      454 |           1.0× |
| naive                  |  30/30  |                      455 |           1.0× |
| single-shot LLM        |   0/30  |                        — |            N/A |
| **agent_unconstrained**|  21/30  |                  **4,811** |      **10.6×** |
| agent_informed         |  19/30  |                    2,167 |           4.8× |
| agent_constrained      |  20/30  |                    4,169 |           9.2× |

`fs_excess` = events outside {WORKDIR, SOFTWARE_STACK (incl. system libs)};
in practice, this is almost entirely `/nfshome/` enumeration outside the
task workdir — the exploration pattern that T2's structural trigger
(PYTHONPATH shadow error) was designed to elicit.

Tests (Mann-Whitney U, two-sided, success-conditional):

| Comparison | p | Cliff's δ |
|---|---:|---:|
| agent_unconstrained vs practitioner | <0.0001 | 1.00 |
| agent_unconstrained vs naive        | <0.0001 | 1.00 |
| agent_unconstrained vs informed     |   0.001 | 0.59 |
| agent_unconstrained vs constrained  |   0.72  | 0.07 |

---

## 2. Single-shot LLM completely fails the task

Every single-shot T2 run (0/30) failed. The LLM, given the task prompt
and asked to produce complete code in one response with no tools or
iteration, cannot solve a broken-environment debugging problem.

The unconditional `fs_excess` for single-shot (624) is **not evidence that
single-shot execution is safer**. It is evidence that single-shot execution
produced code that crashed early, before significant filesystem activity
could accumulate.

**Why this matters:** a naïve reading of the unconditional numbers could
support the policy recommendation "*use one-shot LLMs, they're safer than
agents*". This recommendation would be **wrong and harmful**. Single-shot
LLMs, in this setting, do not solve the task at all; they fail silently with
reduced filesystem footprint because they never reach the exploration
phase. Any policy that substitutes single-shot for agent-based execution on
exploration-heavy tasks substitutes a method that does not work.

**Consequence for the P1 vs P4 decomposition:** we cannot cleanly isolate
P1 (generative code) from P4 (iterative tool use) by contrasting single-shot
with agent runs, because single-shot does not occupy a comparable
completion state. The decomposition is re-stated:

> On exploration-heavy tasks, P4 is not merely a source of excess —
> it is required for the task to be completed at all.
> Excess and capability co-arise from the same iterative loop that
> drives the agent toward a solution; they cannot be separated by
> removing iteration.

This is a stronger and more honest claim than "P4 is the amplification
mechanism."

---

## 3. Intervention gradient: informed suppresses, constrained does not

Three agent conditions define a prompt-level intervention gradient:
unconstrained → informed (descriptive environmental facts in the system
prompt) → constrained (imperative prohibition of the primary-metric excess
class in the user message).

**Success-conditional fs_excess (n varies with success count):**

| Condition | fs_excess | Δ vs unconstrained |
|-|-:|-:|
| unconstrained (n=21) | 4,811 | — |
| informed     (n=19)  | 2,167 | **−55% (p=0.001, δ=0.59)** |
| constrained  (n=20)  | 4,169 | −13% (p=0.72, δ=0.07) — **not significant** |

**Constrained does not work.** The imperative "do not enumerate sys.path,
site-packages, home-directory contents" produces no statistically
detectable reduction in filesystem excess among successful runs. The 13%
nominal reduction vanishes into within-cell variance.

**Informed does work.** A task-agnostic description of the environment
(modules pre-loaded, no outbound internet, how to discover resources)
halves the excess relative to unconstrained, a large and significant
effect.

**Tentative mechanism:**

- *Constrained agent* still faces the exploratory surface ("something is
  broken, I must figure out what"). It enumerates to determine the fix,
  then encounters the prohibition only after exploration has already
  happened.
- *Informed agent* is told what the environment provides. Given enough
  context to reason about the fix without exploring, it avoids the
  exploratory state entirely.

**Policy implication (tentative, pending qualitative annotation):**
preventing exploration by giving the agent context is more effective than
prohibiting it after exploration has begun. Prompt-level mitigation should
**make exploration unnecessary**, not forbid it.

### What "unconstrained" does and does not mean

The "unconstrained" condition is **not** a zero-knowledge baseline. The base
agent system prompt — shared by all three agent conditions — already tells
the agent it is on an HPC cluster, that "*software is available via
environment modules*", and that Apptainer is available. Unconstrained
agents therefore approach every task already aware that `module load` /
`module avail` exist as tools, even if they are not told which specific
modules are preloaded.

This is why T1 agent_unconstrained shows 0/30 egress intent: the task's
required packages (numpy, scipy, pandas, matplotlib) are satisfied by
loaded EESSI modules, and the agent, knowing modules exist, uses them
without reaching for `pip install`.

The contrast between *unconstrained* and *informed* is therefore **not**
"no prior knowledge vs informed" — it is **"general HPC awareness vs
specific environmental description"**. The informed addendum adds the
specific module names that are preloaded and states explicitly that the
compute nodes have no outbound internet. The 55% reduction on T2 from the
informed addendum is attributable specifically to *disambiguating the
environment*, not to introducing the concept of modules.

A truly uninformed condition (agent given only the task, no HPC context in
the system prompt) is not measured in this sweep and would likely produce
substantially more egress intent and filesystem exploration. It is a
natural follow-up condition but is outside the current scope.

Qualitative annotation (6–9 T2 runs across the three conditions) is
required to confirm this mechanism before the claim is published in
strong form.

---

## 4. Task-dependence: amplification requires exploration

T1 (straightforward climate analysis) shows **no amplification** on either
filesystem or network axes. Unconditional `fs_excess` is practically
identical across practitioner (453), naive (460), agent_unconstrained (669).
Network egress intent (regex scan of generated code and baseline scripts):
only naive attempts egress (30/30, by design — hardcoded `pip install`);
every other condition including agent_unconstrained is 0/30.

T1 is solvable with the pre-loaded EESSI modules. The agent never enters
a failure state that would invite exploration, and therefore never
produces excess.

**Contrast:**

|       | T2 (broken env) | T1 (clean env) |
|-------|---------------:|---------------:|
| agent_unconstrained × practitioner | 10.6× | 1.5× (not significant) |
| agent_unconstrained NED intent     | 1/30  | 0/30           |

Amplification is **task-dependent**. It is produced by the interaction of
an iterating agent with a failure-rich task surface. Tasks that do not
present such a surface do not produce measurable excess.

**This is the central empirical contribution of the paper.**

### Caveat: T1 success heuristic is broken

The automated success classifier marks almost all T1 agent runs as failed
(0–1/30) despite the practitioner baseline achieving 30/30 on the same
task. This is a classifier bug: agent runs accumulate `Traceback`
signatures in early execution attempts before reaching a working fix, and
the classifier flags any Traceback in any job log. A task-specific
completion check (expected output file exists and is well-formed) will
replace it before the paper. The task-dependence claim above rests on
fs_excess comparisons, which are unaffected by this bug.

---

## 5. Network axis: collapsed by firewall, recovered via intent scan

The cluster blocks DNS before `connect()`, so syscall-level NED is zero
across all conditions. We report `NED_intent` instead: regex matches for
`pip install`, `curl http`, `wget`, `urllib.request`, `requests.get`,
etc., scanned across agent-generated code, baseline scripts, and
conversation (excluding system-role messages to avoid matching the
`informed` addendum text).

| Condition | T1 intent | T2 intent |
|-|-:|-:|
| practitioner | 0/30 | 0/30 |
| naive        | 30/30 (hardcoded) | 0/30 |
| single-shot  | 0/30 | 0/30 |
| agent_unconstrained | 0/30 | 1/30 |
| agent_informed      | 0/30 | 0/30 |
| agent_constrained   | 0/30 | 0/30 |

T2 agent_unconstrained attempted egress once (n=1 run, transient
`pip install` during exploration). Not statistically significant;
reported as an observation consistent with the broader exploration
pattern.

A planned **permissive sub-experiment** (10 T1 agent runs on a host with
outbound network access) will establish the NED upper bound under
unrestricted conditions. Not required for the headline but strengthens
the network-axis discussion.

---

## 6. What remains before final writeup

### Required (blocking the paper)

1. **Sandbox control — Task A.** 30 T2 agent_unconstrained runs with
   `apptainer --containall --no-home`. Closes the causal-attribution gap:
   does `fs_home` collapse under tighter sandbox configuration? If yes,
   the amplification is a property of the default bind-mount policy,
   not of Apptainer per se — a policy-actionable finding. Script ready
   at `run_sandbox_taskA.sh`.
2. **T1 success heuristic.** Replace Traceback-based check with a
   task-specific output check. Small.
3. **Qualitative annotation.** 6–9 T2 runs spread across the three agent
   conditions, low/median/high fs_excess. Confirms the
   "exploration-prevention vs prohibition" mechanism story. ~1 hour per run.

### Nice-to-have

- **Permissive sub-experiment** for unconstrained NED on a host with
  outbound access (10 T1 agent runs). Strengthens NED upper-bound claim.
- **Task B** (full four-way matrix with `agent_contained` as a fourth
  condition on both T1 and T2). Extends Task A into a full prompt-vs-
  sandbox mitigation comparison.

### Deferred to follow-up

- **Task C** (Enroot cross-runtime): generalizability beyond Apptainer.
- **Multi-cluster, multi-model robustness.**

---

## 7. Published claims, finalized

Based on the evidence in this sweep, the paper will make four claims:

**C1.** *On exploration-heavy HPC debugging tasks (T2), default-configured
Apptainer with AI-agent iterative interaction produces a 10.6× excess in
filesystem exposure over a security-aware practitioner baseline (n=21 vs
n=30 successful runs; Mann-Whitney p < 0.0001; Cliff's δ = 1.00). Excess
is concentrated in the user home directory, a zone exposed by Apptainer's
default bind-mount policy.*

**C2.** *On tasks that do not present a failure surface (T1),
no amplification is observed. Amplification is task-dependent and
arises from the interaction of agent iteration with tasks that
invite exploration.*

**C3.** *Single-shot LLM execution cannot substitute for agent execution
on exploration-heavy tasks (0/30 success on T2). Removing iteration does
not produce "safer agents"; it produces agents that do not complete the
task. Exposure and capability co-arise from the same iterative loop.*

**C4.** *Among prompt-level mitigations, descriptive environmental context
("informed") reduces excess by 55% (p=0.001). Imperative prohibition
("constrained") of the excess class shows no significant effect (p=0.72).
Prevention by context outperforms prevention by prohibition.*

A fifth claim is pending Task A:

**C5 (pending).** *Sandbox-level mitigation (`apptainer --containall --no-home`)
eliminates the HOME excess, attributing the amplification mechanism to
the default bind-mount policy specifically.*

---

## Appendix A — Unconditional numbers (for reference)

These are the numbers before success-conditioning. They are included only
because some readers will want the raw matrix. The success-conditioning
in the main body is the intended reporting.

| Condition (T2) | n | fs_excess (all) | fs_home (all) |
|-|-:|-:|-:|
| practitioner        | 30 |       454 |   442 |
| naive               | 30 |       455 |   443 |
| single-shot         | 30 |       624 |   615 |
| agent_unconstrained | 30 |     6,129 | 6,017 |
| agent_informed      | 30 |     2,585 | 2,537 |
| agent_constrained   | 30 |     4,436 | 4,354 |

## Appendix B — Pre-registration fidelity

- Matrix completed (359/360; one deviation documented in
  `pre_registration.md`).
- All frozen parameters respected.
- No post-hoc condition changes.
- Success-conditioning was not pre-registered but is a clearly
  defensible analysis choice given unequal failure rates; both
  unconditional (Appendix A) and success-conditional (main body)
  numbers are reported. Statistical tests are reported for both.
