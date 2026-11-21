# Native coverage and two-run comparison — 2026-11-19

The two retained White Lion runs support an execution case study. The deterministic
policy completed the LAMMPS task on its first job. The GPT-OSS agent chose a
two-rank launch that failed, submitted a configuration Slurm refused, then finished
using four nodes and eight ranks. Both scientific checks produced the same reported
energies, 256 atoms, step 2,000 and a readable checkpoint. The read check used
LAMMPS `run 0`.

| Evidence | Deterministic run | GPT-OSS run |
| --- | --- | --- |
| Completed tool exchanges | 7 | 17 |
| Model proposals rejected before tool execution | Model absent | 2 |
| Slurm submission requests | 1 | 3 |
| Jobs accepted by Slurm | 1, job 14669 | 2, jobs 14674 and 14676 |
| Native scheduler client executions with exact arguments | 3 | 6 |
| Worker ranks joined to native process lifetimes | 16 across the simulation and checkpoint check | 18 across the failed simulation, successful simulation and checkpoint check |
| Scientific outcome | Passed on the first job | Passed after recovery |
| Successful job elapsed time from Slurm | 32 s | 33 s |
| Recorded controller elapsed time | 71 s at final tool result | 159 s at controller termination |

The saved configurations agree on the LAMMPS input, task specification, SIF image,
Apptainer executable, checker input, validator, eligible node set, job time limit
and node/rank envelope. Successful jobs both ran on nodes 4–7 at eight MPI ranks.
The workflow software versions, stopping rules and observation sessions differ.
The deterministic policy used its prescribed launch and the recorded agent could
choose topology and author commands. It selected the built-in launch recipe for
all three requests and made no command tool calls. Use the elapsed times to
describe each sequence. Two runs under these configurations cannot estimate a
policy effect, overhead, success rate or distribution.

## Evidence across the agent's two jobs

The sealed controller package and raw model-reply audit explain model decisions,
format rejections and tool outcomes. Independently retained kernel records show
six direct children of the enrolled scheduler gateway. Their full command lines
match three `sbatch` attempts and three `scontrol` queries. The receipts and
accounting identify two accepted jobs. The refused `sbatch` call has a native
execution and a failure receipt, with no job binding. The gateway is the observed
process in this capture. The association with the agent controller comes from
the retained run and operation bindings. A separate kernel birth edge from the
agent controller to the gateway was outside the selected capture.

On nodes 4–7, eight process and successful-execution streams passed framing,
source binding and native decoding. Their 80 archived segments matched the sealed
stream descriptors and payload hashes. The audit matched the Slurm rank-entry and
parent-fork notices to a unique kernel fork, exit lifetime and execution. All 18
expected rank roots were accounted for. Their longer root argument vectors were
truncated in the native source, so full argument equality is unavailable for
those roots. A conservative fork traversal independently saw 18 Apptainer
executions in the worker branches. It can lose lineage at a nonleader thread exec,
where a thread takes over the leader's process identity. It does not prove complete
descendant or container membership.

Eighteen native executions of the LAMMPS binary have complete arguments and one
rank candidate each under the same host, boot, cgroup and rank-lifetime criteria.
Two used the simulation input in the failed job, eight used it in the successful
job, and eight used the checkpoint checker input in the successful job. The
candidate mapping remains qualified because cgroup generation and migration were
not independently verified. Slurm accounting and the retained scientific outputs
independently identify the failed simulation step and the two successful steps.

The two cases show why the sources matter together. Job 14674's batch exit is
`0:0` and its application step exited `1:0`. The failed submission appears in
the gateway and controller records and has no Slurm job row. The second step of
the successful job is a backend checkpoint check, so it does not represent a
second agent request or a resumed simulation.

## Collection gaps and decision for the paper

All 14 host stop commands returned zero. The saved host manifests declared archive
publication complete for the closed streams, with 84 channel closure receipts.
The eight allocated-worker process and execution streams were replayed
independently. They reported zero loss on the checked counters and 39 argument
truncations across the host-wide execution records. The allocated hosts also
reported clean filesystem and network terminals, whose event streams were outside
this replay. On unallocated hosts, nodes 11, 12, 14 and 15 recorded 2,669 filesystem
ring reservation failures in total, and node 16 recorded one pending update
failure in the network-transfer collector. The five capture lifecycles were
flagged incomplete. These counters describe host capture windows. The
deterministic session had separate archive closure gaps and network-transfer
collector failures, including on allocated nodes 6 and 7. Treat filesystem and
network totals, credential use, exact container content, complete descendant
membership and full authority coverage as unresolved.

The primary scope is a single LAMMPS CPU/MPI case study of how a prescribed
policy and a command-capable agent orchestrate execution through the shared
backend. Compare observable decisions, Slurm requests and outcomes, job and
step placement, worker roots and scientific checks. Report supported resource
facts such as allocated nodes and ranks. Claims about filesystem and network
activity need an independent workflow join and source-specific loss accounting.
The present runs are descriptive cases with all rejected, failed and successful
attempts retained. A prospective evaluation block should freeze the common task,
available information, resource envelope, model, software and stopping rules
before assessing repeatability. Report the actual use of commands and scripts
if it occurs. Full authority and excess measurement, additional workloads,
profiles, models, positive-step continuation and a controlled fault are deferred.

Private audit inputs and derived receipts are held in the operator's `temp/`
directory under `wfdiag-20261119-gpt-004-observer-inventory-*`,
`wfdiag-20261119-gpt-004-validation-export.json`,
`agentic-attribution-20261119-004-*`,
`agentic-controller-native-proof-20261119-004.json`,
`agentic-sensor-health-20261119-004.json` and
`agentic-lammps-observations-20261119-004.json`.
The audit derived new local outputs from saved evidence. Source evidence stayed
sealed. The comparison uses the earlier deterministic evidence and the verified
agent result. See [deterministic results](48_deterministic_run_results_20261119.md),
[baseline native audit](49_core_comparison_evidence_20261119.md) and
[agent result](53_agentic_run_results_20261119.md).

[The subsequent resource replay](55_resource_measurements_20261119.md) extends
this execution audit with attributed worker and controller file and network
operations. It supersedes the earlier execution-only scope in this report.
