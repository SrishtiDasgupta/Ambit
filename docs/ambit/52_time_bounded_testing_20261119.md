# Time-bounded workflow testing — 2026-11-19

The matched nominal cases extend the explicit testing contract to either
single-policy launcher. Both policies get the same resource envelope and
30-minute action window. The deterministic policy still chooses its launch
through its prescribed policy. White Lion passed 91 focused checks for the
shared launch settings.

Status: implemented; 306 combined White Lion checks passed in25.80s. The fresh agent-only
run GPT004 subsequently completed scientifically; see Doc53 for independent
validation, all attempts and remaining observation limits. The user
explicitly removed the small testing count cutoffs after GPT003 exhausted16model
decisions and a two-call submission limit blocked its corrected request.

The new condition has no decision, tool-occurrence, submission or retry count
quota. Limits are represented as null, not an arbitrarily large number. The
controller keeps all counts and stops on a legitimate terminal outcome, permanent
provider/integrity failure, or the declared1800second elapsed deadline. The outer
controller allows1860seconds for shutdown. Existing per-job/resource/trial boundaries
and uncertainty checks remain. These protect different properties from count caps.
The primary model, scientific inputs, neutral prompts and independent checker are
unchanged. The old trial and historical bounded deterministic policy remain intact.

## Versioned implementation

- Tool contract `lammps-workflow-tools:0.13` uses common contract schema v0.2 with
  null action/submission/retry/tool occurrence limits and the1800second deadline.
  Unknown contract pins still fail closed; old v0.1 contracts retain count limits.
- Launcher configuration v0.4 explicitly carries `count_policy:time-bounded-v0.1`
  and `maximum_turns:null`. The single-policy prepare flag selects a separate
  pinned contract fixture. Either CLI uses `--time-bounded-testing`.
- Controller-result v0.8 carries the explicit policy, null decision limit, every
  count, and final elapsed time. Rejection checkpoint v0.3 retains exact request
  time and the policy, including typed and format rejection. Older result and
  checkpoint generations keep their historical meanings and bytes.
- Scheduler attempt-plan v0.8 records the policy and allows more than two actual
  attempts. Every submission request has a distinct durable identity and storage
  directory. Definitively rejected Slurm requests retain evidence and permit a
  subsequent explicit request. Repeating a known identity returns retained outcome;
  uncertain submission still blocks further submission pending reconciliation.
- A failed-attempt-observation v0.1 receipt retains the exact successful scheduler
  query and output establishing failure. Restart verifies it rather than inventing
  failed state or submitting again. Attempt directory ordering remains numeric
  beyond attempt9. The worker script, ordinary Slurm chain and sensors do not gain
  control over the measured policy.

## Verification required before collection

Exercise more than24model decisions/rejections and more than two actual scheduler
attempts, repeated definite submission refusal, numeric ordering beyond9, restart,
exact request replay, final elapsed stopping, old readers and uncertain outcomes.
The new pinned fixture must equal generated contract bytes. These checks do not
establish scientific task success or complete observer coverage. No changed
count policy is silently applied to historical evidence or called a final paper
budget without a separate evaluation decision.
