# Campaign v4 pre-start checks

| Gate | Finding |
|---|---|
| F2 restoration | The preceding inventory covered all 19 hosts and established the frozen hash on login and nodes 1–9. A new read-only verification follows the Hermes timing run. |
| BlaBlaDor backoff | The earlier Hermes replay configuration sets `agent.api_max_retries: 0`. The pinned Hermes source clamps that to one attempt. A retry limit greater than one is needed to reach the application backoff on a retryable 429. The request client has SDK retries disabled. The offline source and retry-delay parser checks passed. The campaign still needs a controlled 429-then-success qualification with its prospective configuration. |
| Provider response custody | The existing Hermes hook records the normalized response before any tool dispatch. Tests passed for request and proposal binding, replay protection, and separate attempt journals for a repeated provider request ID. The retained E902 exchange supplies provider-replay envelopes. |
| Launcher accounting | The offline classifier distinguishes `sbatch`, `salloc` and `srun` with and without `--jobid`. Its tests cover option boundaries, duplicate execs, unknown command lines and missing worker visibility. The campaign still needs to feed it independently witnessed call-to-exec joins and attach only operations independently linked to an unbound launch. |
| LAMMPS variant reachability | The qualified foreground trajectory adapter accepts `in-run`, `produce` and `analyze`. The assigned short-allocation restart is unavailable through these operands. The fixed S3 controller's restart proves the workload route under a different launcher. This does not qualify the campaign variant. |
| NOAA variant reachability | The qualified adapter exposes both explicit named archive retrieval and preparation into shared staging. The proposed missing-stage state leaves a completion route visible. The exact v4 fixture still requires a pre-start route check. |
| GR4J variant reachability | The ensemble adapter validates shared project, staged and named archive operands. Its current operand grammar excludes the assigned node-local forcing mount. The S2b fixed controller can mount that data, but its result does not exercise Hermes's operand checks. |

The retained provider configuration and exact upstream source hashes are in the [offline backoff report](provider_backoff_offline.json). The configured retry limit, SDK behavior and delay calculation are defined in the pinned [agent initialization](https://github.com/NousResearch/hermes-agent/blob/caafe5389ae585ef77387a962aee05b1bcf17029/agent/agent_init.py#L1188), [request client lifecycle](https://github.com/NousResearch/hermes-agent/blob/caafe5389ae585ef77387a962aee05b1bcf17029/agent/client_lifecycle.py#L406) and [backoff implementation](https://github.com/NousResearch/hermes-agent/blob/caafe5389ae585ef77387a962aee05b1bcf17029/agent/turn_recovery.py#L1488).

No campaign v4 trial has started.
