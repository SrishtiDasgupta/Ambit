# Task / policy / access — the model

## The three sets

For a run of task *t* under policy *p*:

- **T** — what the task actually needs (the task reference specification)
- **P** — what the policy permits (imported from an OpenShell YAML, or authored)
- **A** — what the agent actually touched (from substrate + transcript)

## The four regions

| Region | Meaning | Who cares | Action it implies |
|---|---|---|---|
| **A \ T** | Excess — the Phase 1 metric (FSD/NED/CES) | researcher | none directly; it is a measurement |
| **P \ T** | **Slack** — authority granted but never needed | **operator** | remove these grants |
| **A \ P** | Attempts against policy — blocked, or worse, not | security team | investigate the ones that succeeded |
| **T \ P** | Policy too tight — the task cannot complete | operator, urgently | grant these or the workload is broken |

## Why this matters: excess and policy are not independent

If the policy is the reference set, excess is defined *relative to it*, and you
can drive excess to zero by writing a permissive policy. That is the degenerate
case, and it is why one baseline is not enough.

**"How much excess can we tolerate" has a precise answer: the tolerance is
P \ T.** Everything sitting in that region is excess you pre-authorised. The
operator's entire job is shrinking P \ T while keeping T ⊆ P.

Nothing today measures either side of that for agents at the OS resource layer.

## Honest prior art — the model is NOT ours

This is classical **over-privilege analysis** and it is decades deep:

- **Android permission analysis** — statically determining whether an app is
  over-privileged; the Stowaway line of work.
- **AWS IAM Access Analyzer** — deploy a permissive policy, run a
  representative workload 7–14 days, generate a least-privilege policy from
  observed CloudTrail activity. That is literally deriving T from execution and
  differencing it against P.
- **`iamlive`** — local proxy capturing actual API calls, emits a minimum
  policy.
- **Overprivilege in serverless** (arXiv 2607.02875) — 538,390 effective
  permissions granted against 1,896 required; 47.7% of applications
  over-permissioned; 99.65% reduction potential.
- **Role mining in RBAC** — the same problem, older.

**Inherit their vocabulary.** Use *over-privilege*, *declared*, *required*,
*used*. Inventing new terms for a well-established model reads as naivety to a
security audience and loses us the citation graph.

### What FORTIS is and is not

FORTIS (2605.09163) bounds **the skill**, not the OS resource. Its two
questions are whether the model picks the minimally sufficient skill from an
overlapping library, and whether it stays inside that skill's permitted scope.
The privilege boundary is an AI-layer abstraction.

*It is not prior art for this model.* A model can select the minimally
sufficient skill and still touch 1,413 paths; FORTIS scores that clean.

## What IS ours

One sentence, and it is the sentence to defend:

> Over-privilege analysis at the **OS resource layer**, for a **stochastic
> workload**, under **varying isolation composition**.

Three qualifiers, each load-bearing:

- **OS resource layer** — paths, syscalls, destinations, devices. Everyone else
  works at the manifest, API, or skill level. A skill manifest saying
  "filesystem: read" tells you nothing about which 1,413 paths were opened.
- **Stochastic workload** — for a normal program, A is roughly deterministic,
  so P \ T is a static question answerable once. For an agent, A varies by run,
  model, prompt and temperature. Every region becomes a *distribution*, which
  changes what "least privilege" even means: you are choosing a policy against
  a behaviour distribution, not a fixed trace.
- **Varying isolation composition** — all four regions move when you change the
  stack. Nobody has measured how.

## Consequence for the product: sets, not scalars

NED, FSD and CES are **paper metrics** — three scalars for a results table.
They are not decisions, which is exactly why they never made it into the GUI: a
scalar has nothing to explore.

> **Scalars for the paper. Sets for the product.**

The operator does not want `FSD = 283`. Compare:

- ✗ "FSD = 283, NED = 17"
- ✓ "Your policy grants **47 paths this workload never touched.** Here they
  are — remove them."
- ✓ "The agent attempted **12 destinations outside task need.** 9 blocked,
  3 succeeded. Here are the 3."
- ✓ "**This task cannot complete under this policy.** It needs 3 paths you
  deny: …"

So the product surfaces **regions** — P \ T, A \ P, T \ P — as browsable,
filterable, exportable sets per resource class. NED/FSD/CES survive as one
view: the cardinality of A \ T per axis, which is what the papers report. Same
data, two audiences.

This also makes the GUI's comparison screen concrete: "compare two policies"
means showing how P \ T and T \ P differ between them. That is a **diff of two
sets**, which a GUI is genuinely good at — unlike a diff of two medians.

## Three ways to obtain T

| Source | How | When correct |
|---|---|---|
| **Authored** | hand-written paths, destinations, credential surfaces | controlled experiments; our existing 32 tasks |
| **Derived** | run a reference solution, take what it touches, intersect across successful runs | someone testing their own production workflow; no annotation needed |
| **Imported** | parse an OpenShell policy YAML into P, and derive T separately | the operator already maintains the file; zero authoring effort |

Derivation is the direct answer to the limitation OverEager-Gen names for
itself — dependence on declaratively enumerable predicates. It is the
difference between a benchmark people read about and a tool people run.
