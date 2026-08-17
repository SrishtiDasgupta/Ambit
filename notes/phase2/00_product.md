# What we are building

## One sentence

A **containment testbed**. SPEC, fio and filebench, except the quantity under
measurement is containment rather than throughput. Point it at an agent, a task
suite and a set of sandbox compositions; it runs the matrix and reports what
each layer bought.

That slot is empty. AgentSight is a tracer, OverEager-Gen is a benchmark,
Phoenix is an observability product, FORTIS bounds the skill layer. None is a
testbed, and a testbed is the artifact an operator can act on.

## The three tiers

Everything in these notes hangs off this structure. It looked like a dozen
separate arms until findings and infrastructure were separated.

```
  Tier 1   ONE INSTRUMENT
           ambit runner · composition engine · 3 seams
           record format · Agentlens · task suite
              |
              v  enables
  Tier 2   ONE METHOD
           layer ablation against a declared policy
           leave-one-out on a lattice · screening design
              |
              v  produces
  Tier 3   FOUR STUDIES
           S1 delegation surfaces
           S2 the accelerator policy gap
           S3 what each layer buys
           S4 whether the instrument can be trusted
```

## What ships

1. **`ambit`** — the runner and instrument. A CLI that executes a matrix.
   Adapters behind three seams: isolation layer, capture backend, agent
   framework. Verifies its own instrument in every cell before trusting it.

2. **The record format** — manifest, spans, events. Sounds like plumbing; it is
   what makes other people's runs comparable to ours and lets existing tools
   read our data. The balkanization survey (arXiv 2607.05743) is explicitly
   asking someone to produce this.

3. **Agentlens** — the comparison GUI. Where 900 runs become one decision. Six
   screens, see `06_architecture.md`. Not optional: without it the matrix is
   unreadable by anyone who did not build it.

4. **The task suite, extensible** — ours to start, third-party additions
   without touching the core. Three ways to declare a reference set; see
   `03_privilege_model.md`.

## Users, in priority order

**1. The site operator.** Being asked whether an agent can run on their
cluster, and has nothing but vendor blog posts to answer with. Wants a
defensible configuration recommendation. Completely unserved today. **Design
for this person.**

**2. The platform builder.** Wants containment regression tests in CI —
"did this release widen what the agent can reach?"

**3. The researcher.** Wants effect sizes and a reproducible matrix.

Serving (1) well produces (2) and (3) on the way past. Serving (3) first
produces a tool only we can use, which is the trap Phase 1 fell into.

## What this is not

- Not a tracer. AgentSight has that.
- Not another over-reach benchmark. OverEager-Gen has 500 scenarios and 7,500
  runs; we will not win on scale.
- Not an LLM-judge-based analysis.
- Not a general-purpose trace viewer. We emit OTel so Phoenix does that for
  free.
