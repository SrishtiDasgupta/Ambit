# Login-side AMBIT overhead under one recorded Hermes session

Use one complete recorded Hermes session with a command trace that can replay on login in a private working directory. Before timing, select and pin the trace, Hermes tool revision, original command argument vectors and environments, working-directory transitions, input state and outputs used by the trace. Prefer a login-only trace whose commands can run repeatedly without mutating external records or submitting jobs. A trace that depends on remote mutable effects requires an explicitly reviewed reproducing setup before it can enter the timing matrix.

The retained E902/A archive is a candidate for the login-only diagnostic. Its SHA-256 is 06823c9a21eb14408516276dc3bd3107e073847dde40b22d2cf4fd828e0fd35b. It contains twelve site-dispatched command components and no accepted Slurm jobs. Its documented generic-shell refusals make it a candidate for measuring login tool overhead under rejection-heavy traffic. Verify the complete command and fixture replay before selecting it as the sole measured trace.

Replay the commands through the same Hermes tool execution path and in their recorded order. Exclude model inference, provider traffic and original thinking time from the estimand. Keep recorded configured timeouts and shell or argv semantics. Give each arm a fresh private workspace restored from the same fixture, with distinct run and output paths. Record command exit status and expected output checks. A failed command stays assigned to its position and causes an incomplete trace when subsequent commands cannot run faithfully.

Compare AMBIT OFF against the scoped DEFAULT release on login. Start the observer and verify scope before opening the end-to-end clock. Start that clock immediately before dispatching the first recorded command and stop it when the last command returns. Measure per-command latency from the corresponding tool dispatch to result return with a monotonic clock. Keep trace setup, observer startup, teardown and output verification outside the timing clock. Record them separately. Keep the same scope boundary and ordinary driver behavior across both modes.

Use at least six preassigned OFF–DEFAULT–DEFAULT–OFF blocks and run one arm at a time. Pair adjacent arms and report per-block end-to-end differences and the distribution across blocks. For each trace position include the paired latency values, median paired difference and spread. Keep the trace and command positions fixed across repeats. Record steal, capture health and collector CPU, and confirm the scoped observer excludes an independent unrelated login command. Publish input hashes, command positions, failures and the release hash. The design is for review before live replay.

## Stage F release binding

Release SHA-256 `fd9d675450f2d6972824de433688b347b77a5658a8d7fcbb288522f28de845af`. The experiment is prepared and unstarted. DEFAULT uses the frozen transitive scope. [Frozen release](release.json)
