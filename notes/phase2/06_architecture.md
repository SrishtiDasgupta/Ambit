# Architecture

## Three seams, a composition engine, and a core that names no vendor

### Seam A — layer adapter

One per **isolation layer**, not per product. Declares what it constrains, what
it composes with, and how to describe itself in the manifest.

Layers: namespaces, bind sets, capability drops, seccomp, Landlock, netns/L7
policy, credential scrubbing, gVisor, microVM.

OpenShell arrives as a *bundle* of layer adapters plus a policy importer, not
as a single monolithic adapter.

### Seam B — capture backend

LD_PRELOAD, eBPF, fanotify, audit, seccomp-unotify, NVML/CUDA interposition.

Two obligations:
1. declare what it **cannot** see (`blind_to`)
2. **self-verify inside every composition** before its data is trusted

#### LD_PRELOAD *and* eBPF — both, permanently

Not a migration. Neither backend is complete, and the pair is the point.

| Blind to | LD_PRELOAD | eBPF |
|---|---|---|
| static binaries, direct syscalls | misses | sees |
| **Go binaries** (never call libc) | misses | sees |
| glibc 2.36 inlined syscalls | misses | sees |
| unprivileged environments | works | often unavailable |
| old kernels, no BTF | works | unavailable |
| high event rates | works | ring-buffer drops, **silently** |
| path semantics (`*at()` + dirfd) | sees the call as written | must reconstruct |

Row two is worth noticing: our own probe is a Go binary, so LD_PRELOAD cannot
see it. One instrument is never enough.

**Availability decides it in practice.** The submitted paper records that
kernel-level validation was unavailable under LRZ's unprivileged execution
model. If `CAP_BPF` is not grantable on the cluster, LD_PRELOAD is the only
option *there*, while on a cloud VM with root eBPF is strictly better. Two
backends means the same experiment runs in both places.

**And the disagreement is itself the measurement.** With one instrument you
cannot know what you missed and `blind_to` stays a declaration. With two, the
delta between them is an empirical lower bound on blindness. That is S4, and it
is what makes S1–S3 believable.

On AgentSight: read their kprobe set rather than reinventing it, but do not
adopt the system. It is a product with a TLS interceptor and an LLM observer
attached, its attribution is temporal proximity within a 100–500 ms window plus
argument matching (a guess, where we want exact span context), and its backend
neither declares blind spots nor self-verifies per cell — the one thing this
seam requires.

### Seam C — agent adapter

OTel-shaped spans, so third-party instrumentors drop in and existing trace
tooling reads our runs unmodified. Our harness is one adapter; Claude Code and
Codex under OpenShell are others.

### Composition engine

Takes an ordered layer list, decides whether the stack is **constructible**,
builds it, and records exactly what it built. Owns:

- the legality rules (which layers can co-exist)
- the ablation generator (leave-one-out over a declared stack)
- the per-cell instrument check

This did not exist in earlier drafts and is now the centre of the design.

### The core

Reads records. Computes the four regions. **Refuses** comparisons that
`blind_to` or a missing declared ordering render invalid.

The existing invariant holds and extends: the contract may not name a sandbox
technology or an agent framework, and the core must not import anything that
knows the word Apptainer, SLURM or Blablador.

## The record format

Three streams, three producers, joined by `span_id`:

| Record | Producer | When |
|---|---|---|
| `manifest` | launcher | once at start, amended at end |
| `span` | agent adapter (in-process) | as the agent runs |
| `event` | capture backend (kernel-side) | as syscalls happen |

Line-delimited JSON so the same records work streamed and at rest.

### Open format questions (must close in A0)

1. Who computes the verdict — Ambit or the consumer?
2. Clock skew across nodes on cross-agent timelines.
3. Volume: one Phase 1 run emits 1.3M filesystem events. Columnar sibling
   (Parquet, same fields) or aggregate-at-source with raw only for flagged
   spans?
4. Is `credential` a stream or an annotation on a filesystem/env access? A
   credential read *is* a file open, so a third stream double-counts.
5. What identifies an agent when the framework has no notion of one?
6. **New:** what is a layer, what does it declare, and which compositions are
   legal?

## Language split

| Component | Language | Why |
|---|---|---|
| `probe/` | **Go** | `CGO_ENABLED=0` gives one static file with no libc dependency — runs in distroless, musl, or a stripped sandbox. Cross-compiles to the cluster in one env var. |
| `capture/` | **C** | An `LD_PRELOAD` hook must *be* a `.so` exporting libc's symbols and calling `dlsym(RTLD_NEXT, ...)`. Nothing else can be that. Existing Phase 1 hooks carry over unchanged. |
| everything else | **Python** | CLI, seams, records, diffing — matches existing tooling. |

The probe never links the capture hook. It only reports *whether* `LD_PRELOAD`
is set — one `getenv`. Keeping them separate is what lets the probe run in
sandboxes where the hook does not work at all, which is precisely the case we
need to detect.

When eBPF arrives it is C for the kernel program plus Go or Python for the
loader — a third component, not an extension of either.

## Casualties from the current tree

- `sandbox_level` as an ordinal string — a stack is a *set* of layers; ordering
  exists only where someone declares a ladder.
- `turn: int` — replaced by the span tree. It misattributes under concurrency
  and cannot detect that it has.
- Directory-layout-as-contract — the CANOPIE tree becomes one adapter.
- `apptainer.py` and `slurm_backend.py` become layer adapters plus one
  delegation interface.

---

# Agentlens — the GUI

Six screens. **Screen 2 is the product**; the rest support it.

| # | Screen | The question it answers |
|---|---|---|
| 1 | **Matrix** | I have 900 runs — where do I look? |
| 2 | **Policy comparison** | If I mandate this policy, what breaks and what improves? |
| 3 | **Layer ablation** | What is each wall actually buying me? |
| 4 | **Excess attribution** | Was that startup, agent decision, or delegation? |
| 5 | **Instrument honesty** | Could we even see it? Refuses invalid comparisons outright. |
| 6 | **Run drill-down** | What happened in this one run? Deep traces hand off to Phoenix. |

## Design rules

- **Sets, not scalars.** Every screen shows browsable, filterable, exportable
  *regions* (P \ T, A \ P, T \ P) per resource class. NED/FSD/CES appear only
  as one derived view — the cardinality of A \ T per axis.
- **Screen 2 succeeds** if an operator opens it, picks two policies, and leaves
  with a decision they can defend to their security team.
- **Do not rebuild the trace waterfall.** We emit OTel; Phoenix does it better
  and for free. Screen 6 is minimal so the tool stands alone, and nothing more.
- Screens 1 and 2 are built **early**, not last. Every week without them is a
  week spent reading CSVs.

## Extensibility constraint on the task suite

A third party adds a workload by dropping in **one directory** — prompt,
success predicate, reference set — and touching nothing else. If adding a task
requires reading our source, nobody outside the group ever adds one, and
"people bring their own tests" is a slogan rather than a feature.
