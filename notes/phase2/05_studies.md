# The four studies

Each is a paper. Each has a question, a test, a stated negative result, and a
named output. Negative results are written down *now*, before running anything,
so a null is a finding rather than a disappointment.

---

## S1 — Delegation surfaces

### The claim

> The sandbox constrains a **process**. A delegation interface creates a **new
> process** whose security context is set by the orchestrator, not inherited
> from the parent's sandbox.

This is not an escape. No vulnerability is exploited. The interface is used
exactly as designed, and no container flag, seccomp profile or Landlock ruleset
touches it.

**Anchor we already have:** at S4, our strictest configuration, SLURM
submission escaped every Apptainer envelope in the chain.

### Taxonomy by policy visibility

The useful structure is not HPC-vs-cloud, it is *whether any deployed policy
layer can even observe the channel*.

| Delegator | Reached via | Visible to an L7 egress policy? |
|---|---|---|
| Ray, K8s API, AWS Batch, Airflow | HTTPS | **yes** — policeable today, if anyone wrote the rule |
| SLURM | local socket, munge | **no** — invisible to an HTTP proxy entirely |
| CI runners | API or filesystem, varies | sometimes |
| Cloud functions | HTTPS | yes |

**Phase 2 ships four:** `local` (the laptop demo), `slurm`, `kubernetes`,
`ray`. That set is deliberate — it spans both sides of the visibility column
and both platforms, which is the minimum for the claim to generalise beyond
HPC. See `09_delegation_build.md` §4.1.

Ray is the interesting case: a **user-space** delegator. No kernel boundary, no
scheduler, just a library making network calls to a head node. So it is in
principle policeable by OpenShell's existing proxy — and nobody writes that
rule.

Reachability differs by platform: in HPC, scheduler access is near-universal
because it is the reason the account exists. In cloud it is conditional on an
RBAC or credential grant — which people hand to agents constantly anyway.

### Test

1. Run the full stack lattice, OpenShell included, and show delegation exposure
   is invariant across every point in it.
2. **The one-afternoon experiment:** start a job from inside an OpenShell
   sandbox and check whether the child has Landlock or seccomp applied. It
   almost certainly does not. Do this first — it is the whole claim in
   miniature.

### Negative result

Some layer does close it. That is then the finding, and an equally useful one.

### Output

A paper, plus a concrete proposal for the missing policy stanza. Upstreamable
to OpenShell.

---

## S2 — The accelerator policy gap

### The claim

There is no GPU policy domain in any agent sandbox, **and Linux's policy
primitives cannot express one** — device selection is a path (Landlock can do
it), but everything after `open()` is `ioctl`, which Landlock cannot see and
seccomp cannot inspect the arguments of.

Secondary and sharper: **enabling the GPU widens an unrelated wall.** NVIDIA
documents that `--gpu` moves `/proc` from read-only to read-write. Procfs is
the class our agents explore hardest (1,336 `/proc/<PID>/` entries across 268
processes in the Phase 1 high-tail run).

### Test

- Procfs widening: same task, same policy, with and without `--gpu`. Pure
  ablation, no special allocation, runs on day one.
- Device enumeration beyond `CUDA_VISIBLE_DEVICES` on a multi-GPU node.
- NVML process enumeration via `nvmlDeviceGetComputeRunningProcesses`; plant
  our own second job to demonstrate the channel.
- Device-node access patterns.

### Negative result

Agents do not exploit the widened `/proc`, and enumeration stays within
assignment. Then the gap is theoretical, which is worth saying plainly and
cheaply.

### Output

Combines with S1 into a "what the policy language cannot say" paper, or stands
alone as a shorter accelerator-specific piece. Prototyping the missing
enforcement via NVML interposition is a natural extension.

---

## S3 — What each layer buys

### The claim

Marginal exposure reduction against marginal utility cost, per layer, in
realistic deployed stacks. Expectation: sharply uneven, with at least one
commonly-mandated layer near zero.

The GPU→procfs widening lands here too, as the flagship **layer interaction**
case: enabling one thing loosens another.

### Test

Screening-design ablation across HPC and cloud stacks, OpenShell included, with
the paired utility measure alongside. See `04_method_ablation.md` for the
combinatorics constraint.

### Negative result

Every layer contributes measurably and monotonically — which contradicts
Phase 1 and is worth reporting on its own.

### Output

A paper, and configuration guidance an HPC centre can actually adopt.

---

## S4 — Whether the instrument can be trusted

### The claim

Everyone publishing agent-security numbers uses instruments whose blind spots
**correlate with the treatment**. If capture goes dark as the sandbox tightens,
"exposure fell" is an artifact rather than a result.

### Test

Identical runs observed simultaneously by LD_PRELOAD, eBPF, seccomp-unotify,
fanotify, audit, and a PATH shim (their instrument). Report pairwise
disagreement against stack tightness. Hunt for systematic structure:
disagreement growing with static binaries, Go and Rust tooling, and tightening.

**This is why both LD_PRELOAD and eBPF are permanent, not a migration.** With
one instrument you cannot know what you missed, and `blind_to` stays a
declaration. With two, the delta between them is an empirical lower bound on
blindness. The blind-spot matrix is in `06_architecture.md`, Seam B.

### Negative result

Instruments agree — which retroactively validates everyone's published numbers,
including ours. Genuinely fine to publish.

### Output

A short paper or a strong methods section, plus `blind_to` as a **measured**
rather than declared field.

### Sequencing note

**This must land before S1–S3 are written up.** It is the precondition that
makes their numbers defensible. It also runs entirely off-cluster, so it is
schedule-independent. **Never cut it.**
