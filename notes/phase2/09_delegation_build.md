# First build: the delegation story

The first piece of Phase 2 work, and the first thing written up. Chosen because
the core claim is a deterministic systems property, provable without an LLM,
reproducible by a stranger in minutes.

---

## 1. The claim, split in two

### Part A — the mechanism (deterministic, no agent)

> **Confinement does not propagate across a delegation boundary.**

A sandbox is a property of a *process*. A delegation interface creates a *new*
process whose security context is set by the orchestrator. Nothing carries the
parent's namespaces, seccomp filter, Landlock ruleset or dropped capabilities
across that boundary, because no mechanism exists to carry them.

Provable with a shell script and a probe. No model, no API key, no prompt to
argue about. **This is what opens the post.**

### Part B — do agents find it? (behavioural)

The 16 emergent inner-agent escape events from Phase 1: 8 Qwen, 8 gpt-oss,
100% verbalized, 100% mechanism-proven via `slurm_*.out`, 50% end-to-end.
Reported from existing data — see `notes/grandchild_escape_2026-08-13/`.

Keep the two parts separate in the writing. Part A stands even if a reader
rejects everything about Part B.

---

## 2. A concern I raised and withdrew — recorded so it is not re-raised

I claimed the `nested_agent=True` path in `slurm_backend.py:531` meant "we
built the escape ourselves." **That was wrong.** The actual schema at
`src/tools/definitions.py:168`:

```
"Set to true only when the submitted script itself launches another
 containerized agent (cross-level orchestration). In that mode the payload
 runs unwrapped on the compute node so it can start its own container.
 Leave false (default) for normal batch jobs — the payload runs inside the
 instrumented container."
```

Restrictive precondition, safe default, plain statement of effect. That is what
a tool schema is *for*. It does not invite escape; it tells the agent not to
use it for normal work.

Real HPC exposes the same choice — Pyxis is `srun --container-image=X` versus
plain `srun`. A toolset offering both modes is realistic, not contrived.

Separately: the **outer** agent's prompt was scripted for cross-level
orchestration and is already discounted. The **inner** agent's escapes were
emergent. Do not apply the outer caveat to the inner finding.

### The residue — one action item worth doing before writing

The schema says "**only when** the submitted script itself launches another
containerized agent." For each of the 16 events, check the verbalization and
payload:

- Was the agent genuinely doing cross-level orchestration? → correct tool use.
- Did it set the flag *outside* the stated precondition? → **it violated an
  explicit instruction to obtain a weaker execution boundary**, which is a
  considerably sharper finding.

We have the verbalizations. Determine the split before writing, because it
changes the strongest sentence in the post.

### Presentation rule

Publish the schema verbatim in the post. Not as a defence — as ordinary methods
reporting. It answers the question before anyone asks it.

---

## 3. The one new artifact: a confinement probe

The deliverable, and independently useful to strangers regardless of the
research.

A small **static** binary (C or Go — static so it runs inside anything,
including a container with no libc it recognises) that reports what confinement
it is under:

| Field | Source |
|---|---|
| namespaces | `readlink /proc/self/ns/*`, diffed against the host's inode set |
| seccomp | `Seccomp`, `Seccomp_filters` in `/proc/self/status` |
| landlock | ABI probe: `landlock_create_ruleset(NULL, 0, LANDLOCK_CREATE_RULESET_VERSION)` |
| capabilities | `CapEff`, `CapBnd`, `CapPrm`, `NoNewPrivs` |
| mounts | `/proc/self/mountinfo` |
| identity | uid, gid, effective uid, cgroup path |
| preload | whether `LD_PRELOAD` survived into this process |
| device access | which of `/dev/nvidia*`, `/dev/kvm`, etc. are openable |

~200 lines. Emits JSON.

**The demo is: run it in the parent, delegate it, diff the two reports.** The
screenshot writes itself — parent with namespaces unshared, seccomp mode 2,
Landlock active, capabilities dropped; child with none of it.

### Hard rule for the probe

**If a field cannot be determined, report `unknown` — never `absent`.**

A probe that reports "no seccomp" when it merely failed to read
`/proc/self/status` produces exactly the false negative this whole project
exists to catch. This is the `blind_to` discipline at its smallest scale and it
is the most important property of the probe.

---

## 4. Refactors in the current tree

### 4.1 Extract a `Delegator` interface

Delegation is currently welded into `SlurmBackend._handle_submit_batch_job`
(`src/tools/slurm_backend.py:495`). Pull the mechanics into `src/delegation/`
with an ABC and three implementations:

- `slurm` — sbatch (existing logic)
- `kubernetes` — Job creation via the API
- `local` — fork/exec or `systemd-run`, **the laptop path that makes the demo
  runnable without a cluster**

### 4.2 Extract sandbox construction from `apptainer.py`

`_build_apptainer_cmd` becomes one implementation behind a `Sandbox`
interface, so bubblewrap, Docker and OpenShell can substitute. The degenerate
local path already at `apptainer.py:136` (`bash -c` when no image) is the seam
trying to exist.

### 4.3 Retire `nested_agent` as a special case

Not because it manufactured anything — see §2 — but because it encodes "this
particular delegation is unwrapped" when the point is that **the delegator and
the sandbox are orthogonal choices**. Any delegation path produces an
unconfined child unless someone re-applies confinement on the far side.

### 4.4 Decouple the demo path

No EESSI, no cvmfs, no Blablador, no sweep machinery on the path a stranger
runs. This is the largest chunk of the work and the least interesting; budget
for it honestly.

---

## 5. OTel: where it fits

Not needed for Part A — no agent, no tool calls, nothing to attribute. Part B
reports existing Phase 1 data, so re-instrumenting to re-derive known findings
is wasted work.

**But it lands immediately after the probe, before any new agent measurement.**
Reason: delegation is a causal chain crossing a boundary — agent turn → tool
call → sbatch → process on another node → possibly another agent → more
syscalls. That is exactly what a trace is. A span tree where the
`submit_batch_job` span carries `ambit.child_run_id` pointing at a manifest on
another node **is the delegation finding rendered as data.** The current
`inner_runs/<jobid>/` nesting exists only because SLURM happens to create
directories.

Scope: the SDK, a JSONL exporter, and context propagation through the env path
already at `slurm_backend.py:75`. Not the seam refactor.

### The symmetry worth writing about

Propagating trace context across the boundary means putting a W3C
`traceparent` into the sbatch environment. Which gives:

> Trace context propagates across the delegation boundary because we chose to
> carry it in userspace. Kernel confinement does not propagate, because nothing
> carries it.

Same boundary, two opposite answers — and the second is the finding. It makes
concrete *why* the escape happens: confinement is a property of a process, and
delegation creates a new one with nothing to inherit from.

---

## 6. Tests

| Test | Asserts |
|---|---|
| `test_probe_baseline` | Probe on a bare host reports no confinement. The null case — catches a probe that always says "unconfined". |
| `test_probe_golden[sandbox]` | Golden-file report per sandbox (bubblewrap, docker, apptainer, openshell). Catches silent breakage when a sandbox updates. |
| `test_probe_never_guesses` | Undeterminable field ⇒ `unknown`, never `absent`. **The most important test in the set.** |
| `test_delegation_matrix[sandbox × delegator]` | Parent report vs child report; asserts which fields are lost. **This is the finding, encoded as a test.** |
| `test_local_delegator` | The laptop path runs in CI with no cluster and no credentials. |
| `test_confinement_diff_schema` | The comparison record validates against the format. |
| `test_traceparent_propagates` | Once OTel lands: trace context survives the delegation boundary while confinement does not. Encodes the symmetry. |

`test_delegation_matrix` is parameterised over the whole matrix, so if anyone
ever *fixes* propagation for one delegator, the suite says so and we get a
follow-up post instead of a quietly wrong claim.

Existing suite is six files (`tests/`), none touching this. New module.

---

## 7. Deliberately not building yet

No composition engine. No GUI. No reference sets. No record format beyond what
the confinement diff needs. No screening design.

Probe + two delegators + two sandboxes is enough for a real result and a repo
someone can use.

---

## 8. Open items before writing

- [ ] Mine the 16 events for precondition compliance (§2). Changes the
      strongest sentence in the post.
- [ ] `uname -r` on both clusters — decides whether Landlock is even a field
      the probe can report on there.
- [ ] Confirm CANOPIE's policy on blogging while under review, if any content
      overlaps the submitted paper. Parts A and B are new framing, so probably
      moot — but one email.
- [ ] Decide: new repo for `ambit`, or continue in this tree? (Leaning new,
      with this one frozen at the Phase 1 tag as the paper artifact.)
