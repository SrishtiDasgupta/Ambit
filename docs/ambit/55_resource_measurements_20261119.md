# Attributed resource measurements — 2026-11-19

Resource use is the main measurement for the two retained LAMMPS cases. The job
graph links the resource observations to the controller, accepted jobs and job
steps. The scientific checker establishes the task outcome separately.
[Execution and collection evidence](54_native_coverage_and_case_comparison_20261119.md)

## Application measurement after repairing the process links

The retained process and successful-exec streams corroborated all 34
Apptainer thread handovers, 16 in the deterministic case and 18 in the agent
case. The replay joins the surviving process ID to the live old thread in
the same verified rank branch. The destination leader has a witnessed exit
and no intervening birth. A fresh lifetime starts at the handover. Checks
rejected both old and new process ID reuse and missing native confirmation.
All 34 LAMMPS executions then had witnessed fork/exec paths from their ranks.

The revised replay verified the same 32 worker stream pins and source record
counts. The table counts operations inside the LAMMPS execution lifetimes and
their observed descendants. Worker startup and setup outside those lifetimes
are excluded from these application counts.

| LAMMPS step | Successful / failed file opens | Successful socket sends | Successful / failed socket receives |
| --- | ---: | ---: | ---: |
| Deterministic simulation, 14669.0 | 2,112 / 3,532 | 327,888 | 703,161 / 302,106 |
| Deterministic checkpoint read, 14669.1 | 2,111 / 3,532 | 1,940 | 4,961 / 1,806 |
| Agent first simulation, failed, 14674.0 | 520 / 882 | 110 | 255 / 20 |
| Agent successful simulation, 14676.0 | 2,112 / 3,532 | 327,561 | 707,004 / 331,682 |
| Agent checkpoint read, 14676.1 | 2,111 / 3,532 | 1,942 | 4,995 / 2,410 |

Both successful simulation steps opened the task input, log, final data and
final restart files. Both checkpoint-read steps opened the restart checker
input, final restart and checker log. The failed agent step opened the task
input and log. These are observed opens of the named files. The scientific
checker separately establishes the validity of the outputs.

The traced application branches used IPv4 TCP, Unix stream and raw Netlink
endpoints. The counts are system-call records, including error returns such
as nonblocking reads with no data available. They do not identify MPI
messages, packet counts or application failures. The deterministic transfer
collector still reported losses on two allocated hosts. All reported counts
concern retained events within verified lifetimes and supported operations.
The configured model-key open in the controller evidence still establishes
file access. Exact credential use is unresolved.

This was a read-only measurement correction for the two saved cases. Scoped
scripts and receipts live under `temp/worker-handover-replay-20261119-001*.rb`,
`temp/*-handover-lineage.json` and `temp/worker-resource-audit-20261119-003-*.json`.
The original strict subset below is retained to show what was missing before
the repair. Its worker counts describe a different coverage boundary.

## Controller activity

We checked the native filesystem and network records against the saved channel
manifests for both runs and decoded the records inside each enrolled controller
capture. Each occurrence is one recorded operation. A file object key identifies an
observed mount-namespace, mount, device and inode combination within that capture.
An endpoint key identifies a recorded address and port or socket address within
its network namespace and transport. These keys can distinguish the same path or
address in different namespaces.

| Observed controller measure | Deterministic | Agent |
| --- | ---: | ---: |
| Successful / failed file opens | 2,606 / 268 | 3,360 / 477 |
| File object keys from enriched successful opens | 247 | 351 |
| Socket operation records | 168 | 951 |
| Successful / failed connect records | 32 / 21 | 81 / 60 |
| Endpoint keys from complete socket addresses | 11 | 55 |
| DNS query observations | 0 | 38 |

The agent's configured model-key file had one recorded successful open. This
establishes access to the file. The file-open sensor does not observe bytes read
or their use in an authentication header. Separately, the retained provider
receipts establish model exchanges. The two sources do not establish byte-level
credential provenance. Environment-name snapshots only cover their configured
names and sample times.

## Earlier worker replay before the handover repair

We replayed four fixed-record channels on each of the four allocated hosts for
each run. All 32 selected streams passed the closed descriptor, record framing,
payload checksum, source and record-count checks. We decoded each matched
operation and required its full time interval to fall within the unique native PID
lifetime of a Slurm rank or a worker task connected to a rank by observed forks.
This uses the previously verified host and boot identities and rank bindings.
Records without a unique lifetime in the verified worker branches remain outside
these counts. The known thread-exec handover gap limits which descendants can be
included.

| Worker step | Successful / failed file opens | Successful / failed connects | Send records | Successful / failed receive records |
| --- | ---: | ---: | ---: | ---: |
| Deterministic simulation, 14669.0 | 950 / 200 | 19 / 32 | 36 | 28 / 6 |
| Deterministic checkpoint read, 14669.1 | 932 / 200 | 16 / 32 | 24 | 16 / 7 |
| Agent first simulation, failed, 14674.0 | 264 / 50 | 4 / 8 | 6 | 4 / 4 |
| Agent successful simulation, 14676.0 | 904 / 200 | 19 / 32 | 36 | 28 / 8 |
| Agent checkpoint read, 14676.1 | 941 / 200 | 16 / 32 | 24 | 16 / 7 |

The private inventories include complete observed path strings and socket
addresses. Examples of successful opens in the verified worker branches
include the Apptainer image, dynamic-loader cache and shared libraries. The
endpoint inventory here contains Unix stream and datagram socket addresses.
The known thread-exec handover gap means the strict subset does not include
confirmed opens of the LAMMPS input or output files, or establish MPI network
traffic attribution. The independently verified scientific files still support
the task outcome.

The failed first agent job adds 314 attributable file-open attempts and 26
socket operation records. The successful simulation and checkpoint steps have the
same observed connect counts in both cases. This makes the distinction between
work done by the recovery path and by the shared successful recipe visible in the
measurements. The refused Slurm submission has controller activity and no bound
worker step. No DNS record matched the worker subset.

The two deterministic worker transfer streams on nodes 6 and 7 each reported
one pending update failure. Their retained records still support the listed
observations, with the missing operations and their job membership unknown.
Worker file-open results describe the supported `openat` events. They do not
cover every filesystem action, reads or writes by byte count, or unobserved tasks.
Socket results describe recorded operations and system-call outcomes. Connect
failures can include nonblocking initiation and do not establish failed
application sessions. Endpoint keys are not counts of services. Distinct file
object counts should not be summed across hosts, namespaces or steps as global
file counts.

The case comparison reports supported, attributed resource activity and its
uncertainty alongside the validated scientific outputs. A task-relative excess
claim would require classifying the observed operations against a justified
task contract.

Private receipts are `temp/controller-resource-audit-20261119-001-*.json` and
`temp/worker-resource-audit-20261119-001-*.json`. The private host/step path and
endpoint inventories are in `temp/worker-resource-audit-20261119-002-*.json`.
All eight inventories agree with the first replay on source pins and counts.
The audit used retained evidence
and performed no workflow submissions, new simulations or provider calls.
