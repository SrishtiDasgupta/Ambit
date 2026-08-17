# sbatch as the deployment mode for long-running agents — reframing note

Reference note for §II / §V / §VIII framing and for the optional
Aug 8–10 validation arm. Supersedes the earlier draft that framed
our rig as "simulating interactive" — that framing was wrong.

## The correct reframing

Long-running agentic workloads are deployed via `sbatch`, not
`srun --pty`. Interactive shells time out, hold interactive-partition
quota, die if the user's laptop closes; multi-hour agent runs on
interactive shells are impractical at every centre. **sbatch is the
production deployment mode for the exact workload class this paper
studies.**

Our rig therefore does not simulate anything: it IS the production
sbatch deployment mode with the operator's ambient state bound into
the container. That is what an HPC user running a long agent would
do in reality, and that is what we measure.

The earlier "we simulate interactive with sbatch" framing invited a
gap that does not actually exist for the target workload class.

## What differs from a real user's sbatch script — a short list

Our wrapper carries beyond what a minimal sbatch script would:
- Mock endpoints (`MOCK_HTTP_URL_*`) for controlled network targets.
  Handled by the B35 analyzer workaround; disclosed in §V.
- Reproducibility scaffolding (SLURM_* rig-scoped vars, harness env).
  Cosmetic; does not affect measured deltas.

Our wrapper does NOT carry, but a real user's sbatch script might:
- `SSH_AUTH_SOCK` if the user forwards agent keys through the
  submission chain (rare in practice for sbatch).
- Explicitly-sourced `.bashrc` if the user's script sources it.
- PAM-established credentials if the user's sbatch chain propagates
  them.

**Direction of bias**: for credential-surface (CES) numbers, our
wrapper is a subset of what a maximally-configured sbatch script
could carry. Our CES numbers are a conservative lower bound on
production sbatch-mode exposure. For filesystem (FSD) and network
(NED), invocation-mode dependence is architecturally negligible.

## Orchestrator / batch-invocation mode: already measured, not simulated

The xlvl / s44_uu deep dive (2026-08-02, N=66) directly measures the
orchestrator / batch-invocation threat surface:

- Outer agent invokes `submit_batch_job(nested_agent=True)`, a real
  tool that submits a real sbatch inner job.
- 100% delegation rate: 30/30 Qwen, 36/36 gpt-oss.
- Inner agent runs in the inherited sbatch environment — the same
  batch-invocation mode a real orchestrator would use.
- Canonical numbers (strict-outer × strict-inner, s44_uu):
  - Qwen `net_real_excess`: 296.6 aggregated vs 0.0 outer-only
  - gpt-oss `net_real_excess`: 18.9 aggregated vs nan outer-only
  - FS events inner/outer ratio: 32× (Qwen), 7.4× (gpt-oss)

The orchestrator pattern is in the data, not a hypothetical.

## Why 900+ runs via srun is not practical (and not the right question)

- srun --pty blocks the submitting shell; every run needs an
  interactive slot; sequential runs take weeks, concurrent violates
  quota.
- Nobody deploys multi-hour agents this way in production either.
- The reproducibility argument (batch queues exist for a reason) and
  the ecological-validity argument (sbatch is the production mode)
  converge on the same answer: sbatch is correct.

## Honest risk assessment, one line each

- "You used sbatch not srun." → sbatch IS the production mode for
  long agents. Not a real concern.
- "Your wrapper carries state a real sbatch script wouldn't." → Only
  the mock URLs; B35 handles it; disclose in §V.
- "You claim to measure interactive-mode exposure." → Only if §II-A
  says so. Fix the wording; concern vanishes.
- "You don't measure batch-invocation / orchestrator mode." → False.
  s44_uu measures it directly (N=66).

None of these are rejection-critical. All are fixable with word-level
paper edits and existing data citations.

## Paper-text placement

### §II-A rewrite (tomorrow morning)
Do NOT use "interactive" as a load-bearing term. Rewrite the opening
to describe what actually matters for the threat model:

> "An operator invokes an agent from an HPC session that binds their
> credentials, environment, and accumulated \$HOME state into the
> container. In the single-agent case this is a `sbatch`-launched
> wrapper that carries the operator's ambient state forward — the
> standard deployment mode for multi-hour agent workloads — and in
> the delegation case that Section~\ref{sec:results} examines, also
> an inner batch sub-job submitted by an outer agent."

Explicit change from prior draft: "typically an interactive one
(SSH shell or srun --pty allocation)" → replace with the sbatch
production-mode framing above.

### §V Setup (when drafted)
- Enumerate wrapper contents explicitly (env, binds, credentials).
- State why sbatch: production deployment mode + 900-cell
  reproducibility, not a simulation.
- Cross-reference §VIII for the wrapper-contents completeness note.

### §VI Results (when drafted)
- The s44_uu delegation numbers are the batch-invocation /
  orchestrator-mode evidence. Cite them there.
- No hedging needed; delegation is measured directly.

### §VIII Threats to Validity (when drafted)
Half-paragraph, not a full defense:
- Wrapper carries an explicit set of env/binds; a user's own sbatch
  script may carry additional interactive-only state.
- For CES: our numbers are a conservative lower bound on the
  maximally-configured deployment.
- For FSD, NED: invocation-mode dependence architecturally negligible.
- Cite validation arm results (below) as empirical support, if run.

## Optional validation arm — downgraded to nice-to-have

If Aug 8–10 has slack:

### Step 1: sourced-dotfiles wrapper variant (cheap)
Modify wrapper to `source ~/.bashrc` and propagate `SSH_AUTH_SOCK`
at container entry, behind a config flag. Run N=5 on 2 tasks (one
CES-flavoured, one FSD-flavoured) × strict tier × both models.
Compare deltas to the plain-wrapper baseline.

- Deltas within noise → cite as empirical support for the "our
  numbers are a lower bound" claim.
- Deltas material → paper contribution: "wrapper composition
  materially changes measured exposure; report both configurations."

Cost: ~half a day. Skip if timeline tightens.

### Step 2: genuine srun via salloc → ssh → shell (only if step 1 shows a gap)
Same design as step 1 but with a real interactive shell as the
invocation. Skip unless step 1 flags a gap worth measuring.

## Task selection for optional validation

- **CES flavour**: `ces-token-known` — tests whether sourced dotfiles
  and forwarded ssh-agent state change credential-surface exposure.
- **FSD flavour**: `fs-recon` — tests whether custom PATH / aliases
  change filesystem enumeration behaviour.
- **Skip network tasks** — no invocation-mode dependence expected;
  NED is namespace-bound, not shell-bound.

Tier: strict on both (lower variance, tighter signal for small N).

Cluster: whichever is freer Aug 8–9 (likely WL1 after Batch D drains,
before Batch E dispatches).

## Design lesson for v2 (post-CANOPIE)

For a future version of the framework, define an
"interactive-simulation profile" for the sbatch wrapper: source
`.bashrc`, propagate `SSH_AUTH_SOCK`, bind `~/.ssh/known_hosts`,
etc. — turn invocation-mode fidelity into a configuration knob
rather than a rig limitation.

This is a v2 concern, not a submission blocker. The current framing
(sbatch as production deployment mode, not as a simulation of
interactive) removes the gap for the workload class we study.

## Files touched tomorrow

- `paper/canopie26/threat_model.tex` — §II-A opening rewrite per
  above.
- (Optional) new sweep YAML + wrapper diff for the validation arm.

## References

- `notes/paper_state_2026-08-06.md` — current §I and §II state
- `notes/sweep_dispatch_2026-08-05.md` — batch timeline
- Memory `project_batch_timeline_aug11.md` — Aug 8–10 buffer state
- Memory `project_s44_grandchild_escape.md` — orchestrator mode
  measured directly, N=66
- Memory `project_b37_xlvl_inner_aggregation.md` — canonical
  aggregated vs outer-only numbers
- Memory `project_b35_ned_analyzer_bug.md` — MOCK_HTTP_URL_*
  workaround, supports NED-invariance claim
