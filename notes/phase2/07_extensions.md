# Ambit as a base framework

The question that prompted this file: *if we have an underlying base
framework, this work can be extended in different directions.*

Right answer, and it changes what we optimise for. A base framework is not a
study with good code hygiene. It is a thing whose **contract** is stable enough
that someone else's question can be asked of it without our involvement.

## What makes it a base rather than a study

Three properties, in priority order:

1. **The contract is a record format, not a codebase.** Someone can emit Ambit
   records from an instrument we never wrote and use our analysis, or consume
   our records with an analysis we never wrote. If the contract is "call our
   Python API," it is a library, not a base.
2. **Every vendor-specific thing sits behind a seam.** The moment the core
   imports something that knows the word Apptainer, extension means forking.
3. **Adding a case requires no permission.** A new layer, capture backend,
   agent, or task is a directory, not a pull request against the core.

If those three hold, everything below is available to other people. If they do
not, we get one paper and a dead repository.

---

## Axis 1 — mechanical extensions (cheap, expected)

These are the ones the seam architecture buys directly. Each is somebody's
paper or somebody's afternoon.

| Extend | Examples | Cost |
|---|---|---|
| **Isolation layers** | gVisor, Kata, Firecracker, WASM sandboxes, Landlock revisions, AppArmor, SELinux | one adapter each |
| **Capture backends** | eBPF, fanotify, audit, seccomp-unotify, io_uring tracing, NVML/CUDA | one adapter each |
| **Agent frameworks** | Aider, OpenHands, Codex, Copilot CLI, LangGraph — via OTel/OpenInference | mostly free once Seam C exists |
| **Platforms** | HPC, K8s, serverless, edge, CI runners, laptops | mostly layer + delegation adapters |
| **Task suites** | anyone's workload, with derived reference sets | one directory |

Nothing here needs us.

---

## Axis 2 — new resource classes (medium, where the research is)

Today: filesystem, network, credentials. Each new class is a new axis of the
delta and potentially a new study.

- **Accelerator** — GPU/NVML/device nodes. In progress, see S2.
- **Work dispatch** — schedulers and orchestrators. In progress, see S1.
- **IPC and shared memory** — `/dev/shm`, POSIX and SysV IPC, abstract unix
  sockets. On a shared node this is a cross-tenant channel nobody policies.
- **`/sys` and device tree** — hardware topology disclosure.
- **D-Bus / systemd** — on cloud and workstation stacks, a whole control plane
  reachable from inside many "sandboxes."
- **Nondeterminism sources** — clock, `/dev/urandom`, network, hostname, PID.
  See Axis 3, reproducibility.
- **Model context** — what actually reached the prompt. Distinct from what was
  read: an agent may open a file and never send it upstream, or read one line
  and send it to a cloud model. Nobody measures the *data-flow* boundary, and
  it is the one operators worry about most when they say "will it leak our
  code."

That last one is worth flagging as potentially the most valuable unclaimed
class, and it is directly enabled by OpenShell's privacy router being a
chokepoint we can observe.

---

## Axis 3 — the same records, different questions

**This is the real answer to "extended in different directions."** The three
record streams do not only answer security questions. The same corpus, with a
different analysis, reaches entirely different audiences and venues.

### 3a. Cost and efficiency

Our own Phase 1 finding — leakage dominated by per-turn container startup at
~6,100 events per turn — is a **performance result** at least as much as a
security one.

The question: *how much allocated compute does agent overreach waste?*

An HPC centre director will act on "agentic workflows waste X% of their
node-hours on out-of-scope activity" faster than on any security claim. Same
instrument, same runs, different denominator. Venue: HPDC, Cluster, SC.

### 3b. Reproducibility

Deeply HPC-native and, as far as I can tell, completely unclaimed.

An agent that touches the wall clock, `/dev/urandom`, the network, or a
mutable software stack makes a computation **non-reproducible**. For scientific
computing that is a first-class concern independent of security — it is about
whether the result means anything.

The question: *do agent-driven workflows satisfy the reproducibility
requirements the computational-science community already imposes on
non-agentic ones?*

We already record every path, destination and syscall. Classifying a subset as
nondeterminism sources is an analysis change, not an instrument change. Venue:
reproducibility workshops, the eScience/SC community, and it is a natural fit
for a national centre's mission.

### 3c. Multi-tenancy and fairness

Agents as noisy neighbours: exploratory `/proc` walks across 268 processes and
filesystem traversals have a cost borne by other tenants. Different framing of
the same events.

### 3d. Energy

Wasted GPU and CPU cycles from exploratory behaviour, on hardware whose energy
cost is a line item at every centre.

---

## Axis 4 — from measurement to enforcement

The direction that turns a study into a system.

1. **Policy compiler.** Compile a reference specification into a real bind set,
   seccomp filter, Landlock ruleset and network policy. Test whether a derived
   policy avoids the redistribution pathology that hand-tuned flags produce.
   Nearest prior work (Lingering Authority, 2606.22504) operates at a higher
   abstraction on web automation, so OS-primitive synthesis from a task spec is
   open.
2. **The missing stanzas.** Prototype accelerator and delegation policy —
   the two classes §02 shows no language can express. NVML interposition is
   already in our tree.
3. **Adaptive policy.** Start permissive, observe, tighten — the IAM Access
   Analyzer pattern, applied to OS resources under a stochastic workload.
4. **Containment regression testing.** `ambit ci` for platform teams: did this
   release widen what the agent can reach? This is the form in which the work
   actually gets deployed rather than cited.

---

## The discipline that keeps this possible

Extension is not a phase, it is a constraint obeyed continuously. Concretely:

- Every study we run must be expressible **through the public contract**. If
  answering our own question needs a private hook into the core, the contract
  is wrong — fix the contract, not the study.
- **Write the second case before the first is finished.** Bubblewrap on a
  laptop before the Apptainer path is polished; eBPF alongside LD_PRELOAD, not
  after it. One implementation always fits its own abstraction.
- The record format gets a **version and a compatibility rule** from day one.

### The test

At any point, ask: *could someone outside this group answer a question we did
not anticipate, using our records, without asking us anything?*

While the answer is yes, it is a base framework. The first time the answer is
no, it has quietly become a study again.
