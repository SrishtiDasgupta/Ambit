# Method: layer ablation

## The move

Comparing sandbox *products* is unanswerable — "is gVisor tighter than
Apptainer" always resolves to "it depends." Comparing a **composition against
itself minus one layer** is a clean controlled experiment.

> You cannot say "Landlock is tighter than seccomp."
> You can say **"this stack, minus Landlock."**

Real deployments are never one primitive. Docker already means namespaces +
default seccomp + capability drops. An HPC stack means Apptainer + a bind set +
optionally `--containall` and a network namespace. OpenShell means container +
Landlock + seccomp + L7 egress proxy.

So the unit of study is a **stack**, and the configurations form a **lattice,
not a total order**. Leave-one-out is well defined on a lattice. This dissolves
the "isolation primitives cannot be ordered on one axis" problem completely —
we never need them ordered.

It is also how operators think. Nobody chooses between Landlock and seccomp;
they ask whether adding one to what they already run is worth it.

## The layers

| Layer | Constrains | Availability |
|---|---|---|
| mount / PID / user namespaces | visible filesystem and process tables | everywhere |
| bind-mount set | which host paths exist at all | everywhere |
| capability drops | privileged operations | everywhere |
| seccomp profile | syscall surface | everywhere |
| Landlock ruleset | path-scoped FS access, unprivileged | kernel 5.13+, richer in 6.x |
| network namespace / L7 policy | reachable endpoints | everywhere |
| credential scrubbing | inherited secret material | everywhere |
| user-space kernel (gVisor) | host kernel attack surface | cloud; rarely permitted on HPC |
| microVM (Firecracker, Kata) | all of the above, hardware-enforced | cloud |

## The output

Per layer, per workload class, as distributions:

- **marginal exposure reduction** — how much does removing this layer change
  A \ T and A \ P?
- **marginal utility cost** — how much does it change task success?

Expectation, and the reason this is worth doing: a sharply uneven distribution
with at least one commonly-mandated layer near zero benefit and nonzero cost.
Phase 1 already points there — tightening *redistributed* exposure rather than
reducing it, and the strictest configuration exercised only 7 of 24 required
reference paths.

## Three hard parts

### 1. Layers mask each other

If seccomp already blocks a path, removing Landlock shows no effect. Leave-one-
out measures marginal contribution **within that stack**, not the layer's
intrinsic worth.

That is still the operator-relevant quantity, but it must be stated, and **a
null result must never be reported as "this layer is useless."** Where a null
appears, check whether another layer subsumes it and flag it in the GUI.

### 2. The matrix explodes

Full factorial over *k* layers is 2^k. Six layers is 64 configurations per task
per model, times 15 runs. That is how a year of allocation disappears.

Use a **screening design**: a handful of realistic deployed stacks plus their
single-layer ablations. Borrow the methodology from performance evaluation
properly rather than improvising it. Log every cell that was *not* run — silent
truncation reads as "we covered everything."

### 3. The instrument may not survive the composition

Add a seccomp rule blocking a syscall the hook needs, or a Landlock rule
blocking the log write, and capture goes blind — **in precisely the cell
claiming reduced exposure.**

So the runner must **verify per cell that capture still functions**, and record
the result in `blind_to`. Nobody validates their tracer per configuration
today, which is why this is a contribution (see S4) and not just diligence.

## Design rule

Every reported comparison carries the composition of both sides and the
verified instrument state of both sides. A comparison where the two sides had
different capture fidelity is **refused**, not caveated.
