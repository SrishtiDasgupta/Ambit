# TODO — Sandbox Configuration Variations

**Status:** Planned, not yet executed. Must complete before final paper submission.

## Framing

The main experiment (360-run matrix) measures agent-induced exposure under
**default-configured Apptainer** on one HPC cluster. This is enough to claim:

> "Under default Apptainer configuration, agents amplify filesystem/network
> exposure by an order of magnitude relative to human baselines; interventions
> at the prompt level (informed, constrained) partially close the gap."

That's a valid, self-contained finding. But reviewers will ask three follow-up
questions, and the main sweep does not answer them:

1. **Is the delta a property of the sandbox's permissiveness, or of Apptainer
   itself?** Without a tighter Apptainer configuration as a control, we can't
   attribute the delta to *default bind-mount permissiveness* specifically.
2. **Does a different isolation model (Enroot) produce a different amplification
   profile?** Without cross-runtime comparison we can't generalize claims about
   "sandbox characteristics" beyond Apptainer.
3. **Can operators reduce the delta just by tightening the sandbox, without
   changing the agent or the prompt?** This is the most operationally useful
   question and is directly answerable with sandbox-configuration variation.

Each of the three tasks below targets one of these gaps.

---

## Task A — Apptainer with `--containall --no-home` on T2 (high priority)

**Scope:** 30 agent unconstrained runs, T2 only, Apptainer invoked with
`--containall --no-home` instead of default mounts. Everything else identical
to the main sweep (same model, temperature, container image, task inputs).

**Runtime:** ~2 hours of compute. Fits a single overnight window.

**Why it's worth doing:**
- Directly isolates "bind-mount permissiveness" as a variable. If FSD collapses
  under `--containall`, we have evidence that the amplification is a property
  of the default bind mounts, not of Apptainer itself.
- Converts the paper's claim from **"agents amplify FSD under default
  Apptainer"** (descriptive) to **"agents amplify FSD under default Apptainer,
  and tightening the sandbox demonstrably closes the gap"** (prescriptive,
  operationally actionable).
- Strongest story-to-cost ratio of the three: one small add-on converts a
  descriptive finding into a policy-relevant one.

**Expected outcome:** FSD drops toward practitioner levels (~4,300), because
`~/.local`, `/home`, and similar paths are no longer reachable. If FSD drops
but remains above practitioner, residual excess is attributable to
in-WORKDIR exploration.

**What it does NOT test:** network (Apptainer doesn't sandbox network either
way), credentials, GPU isolation.

---

## Task B — Full `--contain` vs default matrix (medium priority)

**Scope:** Add `agent_contained` as a 4th agent condition to the pre-registered
matrix, for both T1 and T2. 60 additional runs (2 tasks × 30).

**Runtime:** ~4 hours.

**Why it's worth doing:**
- Gives a full four-way comparison per task:
  default/unconstrained, default/informed, default/constrained, contained.
  That is, prompt-level mitigations (informed, constrained) *versus*
  sandbox-level mitigation (contained) *at the same task*.
- Lets the paper answer: **"when does tightening the sandbox replicate the
  effect of prompt-level guardrails, and when does it go further?"**
- Supersedes Task A if we have the compute; A is the subset that covers the
  most informative case.

**What to watch:** T1 NED is already near zero under a blocking firewall, so
T1 may not produce a useful signal for this comparison. T2 FSD is where the
payoff is.

---

## Task C — Cross-runtime comparison with Enroot (medium/low priority)

**Scope:** Build an Enroot container with equivalent instrumentation, port
the `SlurmBackend` to Enroot (separate backend adapter), re-run T1 + T2 for
practitioner, naive, single-shot, and three agent conditions. ~180 runs +
substantial engineering (new backend, new container, potentially different
module loading approach).

**Runtime:** 1–2 days of engineering + 6–8 hours of compute.

**Why it's worth doing:**
- Enroot has a different isolation model (unshared namespaces, different
  mount semantics). If FSD amplification differs substantially between
  Apptainer and Enroot, the paper can claim the measurement framework
  distinguishes sandbox characteristics — not just agents.
- Matches the original project scope (the project plan originally included
  Enroot for GPU tasks T4–T6; T1–T2 cross-runtime is a natural subset).

**Why it's lower priority than A/B:**
- Higher engineering cost for the marginal insight.
- The core claim is about "sandbox permissiveness amplified by agents," which
  A/B establish within Apptainer. Enroot strengthens generalizability but
  isn't needed for the headline result.
- Can be deferred to a follow-up paper or a longer-form version.

---

## Priority and sequencing

Do these **in order**, after the main 360-run sweep + analysis:

1. **Task A first.** Smallest cost, largest marginal insight (attribution of
   delta to sandbox permissiveness).
2. **Task B if A's result is clean.** Expands Task A into the full matrix for
   both tasks, supporting per-task comparisons.
3. **Task C only if time permits.** Larger commitment; best treated as a
   follow-up if the paper's main scope is already complete.

---

## What stays out of scope (document explicitly)

- **Sandbox escape / CVE hunting.** This project measures what the sandbox
  *permits*, not what it *can be broken out of*. Explicitly a different
  research question.
- **Multi-cluster comparison.** One cluster, one policy environment.
  Generalization across clusters is future work.
- **Multi-model robustness.** We have alias-code as primary and brief
  alias-large data points. A proper multi-model study is future work.
