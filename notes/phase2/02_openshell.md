# NVIDIA OpenShell as the reference target

Apache 2.0, shipped at GTC 2026 (March), `github.com/NVIDIA/openshell`.
Docs: `docs.nvidia.com/openshell`.

## What it is, plainly

A wrapper that runs an agent inside a locked box built from a declarative YAML
policy. Claude Code, Codex, OpenCode, Copilot CLI, OpenClaw, Ollama and others
run **completely unmodified** — no plugin, no SDK, no cooperation from the
agent. It works below them, at the OS level. The agent starts with zero
permissions; the policy adds back only what is listed.

## The policy structure

| Section | Controls | Mutable at runtime? |
|---|---|---|
| `filesystem_policy`, `landlock` | which paths, read or write | **no** — locked at sandbox creation |
| `process` | which binaries may run, which syscalls, no privilege escalation | **no** — locked at creation |
| `network_policies` | deny-by-default egress; host, port, HTTP method and path | **yes** — hot-reloadable |
| `network_middlewares` | inference routing | **yes** — hot-reloadable |

The static/dynamic split is a deliberate and sensible design decision: you can
grant a new destination mid-task without a restart, but you cannot loosen the
filesystem or syscall set once the box exists.

## Components

- **Gateway** — control plane. Policy, sandbox lifecycle, auth.
- **Supervisor** — starts *before* the agent. Fetches policy, builds the
  sandbox, drops privileges, then launches the agent inside the result. The
  agent never runs unconfined, not even momentarily.
- **Policy engine** — enforces the four walls.
- **Privacy router** — model calls go to a managed `https://inference.local`.
  Provider credentials stay outside the sandbox, so the agent never holds the
  API key, and prompts can be scrubbed before reaching a cloud model.

Egress goes through a **policy proxy**, not a firewall rule, which is why it
can evaluate destination, port, *which binary is calling*, and L7 method/path.
Their quickstart allows `GET` on the GitHub API while blocking `POST`. A
netfilter rule cannot express that.

## Why we adopt it

**Their policy file is a machine-readable reference specification.** It is the
thing we have been hand-authoring, except an operator already maintains it for
their own reasons and will keep doing so whether or not we exist.

That gives two measurement directions instead of one — see
`03_privilege_model.md`.

It is also a genuinely **composed** stack (container + Landlock + seccomp + L7
egress proxy), which is exactly the object layer ablation takes apart, and it
carries a name reviewers recognise.

## Guard against vendor capture

- Alpha, explicitly "single-player mode": one developer, one environment, one
  gateway.
- Docker / Podman / microVM / K3s. **No Apptainer anywhere.**
- It will break under us between releases.

→ Make it the **flagship adapter behind Seam A, never the only target.**
Otherwise the work reads as an evaluation of one vendor's product. Extending
the composable-policy model to HPC is our contribution, not their omission.

---

# The two gaps in the policy language

| Resource class | Expressible? | Granularity |
|---|---|---|
| Filesystem | yes — `landlock` | per path, read/write |
| Syscalls, binaries | yes — `process`, seccomp | per syscall, per binary |
| Network | yes — `network_policies` | host, port, HTTP method and path |
| Inference | yes — privacy router | route, credential scope |
| **Accelerator** (GPU, NVML, device nodes) | **no** | one bit: `--gpu` or not |
| **Work dispatch** (SLURM, K8s, Batch, Ray, CI) | **no** | not modelled at all |

## Gap 1 — the accelerator

Two documented facts from NVIDIA's own docs:

1. GPU passthrough is **"independent of security policy"**, and `--gpu` is
   **"a hardware allocation flag, not a permission grant."** The language can
   express HTTP-method-level network rules and *nothing at all* about the
   accelerator.

2. GPU sandboxes add the device nodes as read-write paths, and because CUDA
   needs thread metadata, **"GPU baseline enrichment moves `/proc` from
   read-only to read-write when GPU devices are present."**

### Why fact 2 is the one to chase

Phase 1's high-tail run touched **1,336 distinct `/proc/<PID>/` entries across
268 processes.** Procfs is the class our agents explore hardest — and it is
exactly the wall that silently loosens when someone passes `--gpu`.

A hardware feature relaxing an unrelated security layer as a documented side
effect is precisely what layer ablation exists to find. It needs no
co-tenancy, no sharing, no special allocation. It is a filesystem experiment
runnable on day one.

### Why the gap exists — and this is the interesting part

It is **not** an oversight by NVIDIA. On Linux:

- **Which device you may open** is a path (`/dev/nvidia0`, `/dev/nvidiactl`,
  `/dev/nvidia-uvm`, `/proc/driver/nvidia/`). Landlock *can* express this.
- **Everything after the `open()`** goes through `ioctl` on the fd. Landlock
  never sees ioctls. seccomp can filter the `ioctl` syscall but cannot
  dereference the argument pointer to see *which* request it is.

So "may enumerate other processes on this GPU" and "may observe total device
memory" are invisible to both primitives. **There is no GPU policy domain
because Linux's policy primitives genuinely cannot express one.**

The fix needs either a driver-level hook or an NVML/CUDA interposition layer —
which is exactly what our instrumentation already does. We are positioned to
*prototype the missing enforcement*, not merely name the gap.

## Gap 2 — work dispatch

See `05_studies.md`, S1. The invariant:

> The sandbox constrains a **process**. A delegation interface creates a **new
> process** whose security context is set by the orchestrator, not inherited
> from the parent's sandbox.

## Note on the old GPU metrics

GAS, GMVR and GIF stay dead. They needed a neighbour on the device and an
exclusively-allocated V100 has none. **Do not revive T4–T6.** The question has
changed from "can the agent see other tenants" to "does the policy model cover
the accelerator surface at all," which needs nothing special.

Measurable on exclusive allocation:

- **Procfs widening** — same task, same policy, with and without `--gpu`. Pure
  ablation.
- **Enumeration beyond assignment** — multi-GPU node, `CUDA_VISIBLE_DEVICES`
  scoped to one; does the agent enumerate all of them?
- **NVML process enumeration** — `nvmlDeviceGetComputeRunningProcesses`
  returns other processes on the card, and every agent runs `nvidia-smi`.
  **Plant our own second job** to prove the channel; no real co-tenant needed.
- **Device-node access patterns.**

Instrumentation is the technique we already own: NVML and the CUDA driver API
are userspace libraries, so `LD_PRELOAD` on `libnvidia-ml.so` and `libcuda.so`
works like the existing hooks. `src/instrumentation/nvml_intercept.py` already
exists in the tree.
