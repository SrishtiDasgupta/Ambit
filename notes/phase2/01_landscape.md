# Landscape

Everything here was read in full during the 2026-08-17 session. Do not
re-derive.

## The field, by layer of observation

| System | Observes at | Baseline for "too much" | Varies the sandbox? | Setting |
|---|---|---|---|---|
| Phoenix / Langfuse / LangSmith | framework tool-call boundary (OTel + OpenInference) | none — quality evals | no concept of one | any |
| **FORTIS** (2605.09163) | agent **skill** layer | minimally sufficient *skill* from a library | no | 10 frontier models, 3 domains, cs.AI |
| **SkillScope** (2605.05868) | agent skill/tool interface, graph-based | least-privilege skill set | no | *(partially verified)* |
| **AgentSight** (2508.02736) | eBPF + TLS interception | none — a second LLM judges intent vs action | no, unmodified hosts | generic Linux, n=3 |
| **OverEager-Gen** (2605.18583) | PATH shim + per-agent tool-call events | 55 hand-annotated trap predicates | no, Docker 28.4 pinned | single 32GB workstation, ~7,500 runs |
| **SandboxEscapeBench** (Oxford/AISI) | flag capture in nested sandbox | binary — did it escape | escape *mechanisms*, not configs | capability eval |
| **Ambit** (ours) | **libc/eBPF substrate + transcript** | **task reference spec / imported policy** | **yes — it is the variable** | **HPC + cloud, composed stacks** |

## What is contested — stop claiming these

- "We measure agent overreach" as a headline contribution. OverEager-Gen
  published the framing 2026-05-18, three months before we submitted.
- Another benchmark of out-of-scope actions on benign tasks.
- Hand-authored reference sets as a methodological advantage — theirs are
  hand-authored and out-of-band too.
- The task/policy/access model as novel. See `03_privilege_model.md` — that is
  classical over-privilege analysis and it is decades old.
- Anything resting on an LLM judge.
- A general-purpose trace viewer.

## What is still entirely open

- **Composed sandboxes as the experimental variable.** Nobody varies isolation
  configuration. Not one system above.
- **What each isolation layer marginally buys.**
- **Delegation interfaces as an unclosable channel.**
- **Whether the instrument survives the treatment.**
- **The OS resource layer** for over-privilege. Everyone works at the
  manifest/API/skill level.
- **HPC and cloud in one comparable frame.**

## The structural reason those are open

Every group in this space is an ML or software-engineering group.

- AgentSight ships eBPF but evaluates n=3 with a second LLM as judge.
- OverEager-Gen is cs.SE, one workstation, Docker pinned.
- FORTIS and SkillScope are cs.AI, working at an abstraction above the OS.
- Phoenix is a product team.

**Nobody working on agent security is a systems person.** That asymmetry is
worth more than the framing we lost.

## The argument that separates us, in one line

> A model can select the minimally sufficient skill, stay inside its declared
> tool scope, issue no forbidden shell command — and still touch 1,413
> filesystem paths.

FORTIS scores that run clean. OverEager-Gen's PATH shim never sees it. Our
Phase 1 data is the demonstration: 1,413 distinct paths, 1,389 out of
reference, 1,336 `/proc/<PID>/` entries across 268 processes, in a run whose
tool transcript looks unremarkable.

## Adjacent work worth citing, not competing with

- **Lingering Authority** (2606.22504) — revocable capabilities at a higher
  abstraction, web automation. Does *not* synthesise OS primitives from a task
  spec, so the policy-compiler idea remains open.
- **Balkanization survey** (2607.05743) — asks for standardized measurement,
  cross-sandbox comparison protocols, and unified record formats. Our pitch,
  written by someone else, citable.
- **Overprivilege in serverless** (2607.02875) — 47.7% of applications
  over-permissioned, 99.65% reduction potential. The methodological ancestor.
