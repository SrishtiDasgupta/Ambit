# The plan

Durations are rough shapes, not commitments. Attach real dates before
promising anything to anyone.

## Track A — instrument (continuous, gates every study)

| Step | ~Effort | What |
|---|---|---|
| **A0** | 1 week | Close the six format questions and define the layer model: what a layer is, what it declares, which compositions are legal. Paper exercise. |
| **A1** | 2 weeks | OTel spans in the harness. Real SDK, custom exporter, span id propagated through the existing `--env` path. Kills `turn: int`; makes Phoenix read our runs the same week. |
| **A2** | 6 weeks | Seam refactor + composition engine. Core reads records only. Apptainer becomes layer adapters. One stack end to end. |
| **A3** | 3 weeks | **Laptop stack + OpenShell adapter.** bubblewrap + seccomp + Landlock composed by hand, then OpenShell imported as a bundle. Two platforms, no cluster, real composition. |
| **A4** | 4 weeks | Agentlens v1 — screens 1 and 2. Built now, not later. |
| **A5** | 4 weeks | Policy importer + derived reference sets. Together these make the tool usable by someone who is not us. |
| **A6** | 6 weeks | Agentlens v2 — screens 3 to 6, against a frozen format. |

### Gate at A3

If composing bubblewrap + seccomp + Landlock and then importing OpenShell is
painful, **the seams are wrong. Stop and fix before building further.** This is
the cheapest possible falsification of the whole architecture, and it is
positioned early on purpose.

## Track B — studies (attach as the instrument allows)

| Study | Starts after | Notes |
|---|---|---|
| **S4** instrument validity | A3 | First, because it is the precondition for trusting everything else. Runs off-cluster. |
| **S2a** GPU procfs widening | A3 | Cheap, early, no special allocation. Gives an independent result even if everything else slips. |
| **S1a** the one-afternoon delegation test | A3 | Start a job from inside an OpenShell sandbox; check whether the child inherits Landlock/seccomp. The whole claim in miniature. |
| **S3** ablation campaign | A5 | The main experimental spend. Needs an allocation number attached *in advance*. |
| **S1b** delegation lattice | A5 | SLURM + K8s across every stack. Combines with S1a into the paper. |
| **S2b** GPU enumeration + NVML | A5 | Needs the multi-GPU / planted-co-tenant setup. |
| *Policy compiler* | stretch | Phase 3 unless something slips in our favour. |

## Cut order

Decided now, while nothing is under pressure. Cut from the top.

1. **Policy compiler.** Already stretch. Most exciting, least necessary — a
   Phase 3 opener, not a Phase 2 obligation.
2. **Agentlens v2 (screens 3–6).** Screens 1 and 2 carry the analysis; papers
   can use static figures.
3. **The cloud arm of S3.** gVisor, Kata and Firecracker cost real money and
   real setup. HPC stacks plus the laptop stack still make a complete ablation
   story.
4. **S1b breadth.** Keep SLURM, drop Kubernetes. The claim survives on one
   orchestrator; generalisation becomes a sentence in future work.
5. **Derived reference sets.** Painful, because it is what makes the tool
   adoptable — but authored sets plus imported policies cover every experiment
   we ourselves need.

**Never cut S4.** Without instrument validation, S1–S3 are numbers nobody
should believe, us included.

**If the schedule collapses to one thing:** S4 plus S2a. Both run off-cluster,
both stand alone, and together they are still a paper.

## Risks to resolve by email, not experiment

### 1. Privileged eBPF on LRZ systems
S4 needs it. The submitted paper already records that kernel-level validation
was unavailable under the unprivileged execution model. If the answer stays no,
that arm runs on cloud VMs or a workstation with root — it does not need the
cluster. **Ask before A3**, because it determines where S4 executes.

### 2. Kernel version on the compute nodes
Landlock needs 5.13+; the useful ruleset features arrive in 6.x. Enterprise HPC
kernels are frequently older. A single `uname -r` on both clusters decides
whether Landlock is a full layer in the HPC stacks or laptop-and-cloud only —
**and since OpenShell depends on Landlock, it also decides whether OpenShell
can run on the cluster at all.** This reshapes the plan more than anything else
on this list. Do it first.

### 3. What GPUs the estate actually holds
Everything in S2 works on an exclusively-allocated V100. A100 or H100 with MIG
would add a clean partitioned-sharing story on top. Worth knowing before
designing S2b.

### 4. Allocation for the S3 campaign
The screening design exists to make this affordable, but it still needs a
number *before* the campaign. Size it during A3, when per-run cost on the new
harness is known.

## Immediate next actions

1. `uname -r` on both clusters — one command, reshapes the plan.
2. Email about privileged eBPF.
3. A0: close the format questions.
4. Decide: does Ambit live in this repo or a new one? (Leaning new, with this
   repo frozen at the Phase 1 tag as the paper artifact.)
