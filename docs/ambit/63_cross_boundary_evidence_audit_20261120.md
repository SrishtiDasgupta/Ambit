# AMBIT evidence audit and experiment priorities

The ISC study asks which observed resource operations followed a particular workflow request through Slurm, what the ordinary records already explain, and which extra evidence changes an operator's diagnosis. The two matched LAMMPS cases establish the request, job, step, process and selected file-operation links. The same capture sessions also have archived network records that the study has yet to attribute. An older engineering run qualified the seven-channel bundle under its own profile. The [evaluation protocol](62_isc_attribution_evaluation.md) governs scientific claims.

## Component names and boundaries

- **Controller and tool harness.** The model or reference policy chooses an action. The harness checks the tool contract, dispatches the permitted call, and records the result. A model reply, a dispatch, and an accepted job are distinct events. The agent and reference use the same submission interface within a matched pair. [Model dispatch](../../src/ambit/lammps_agent_controller.py#L719) · [Tool harness](../../src/ambit/lammps_workflow_harness.py#L421)
- **Submission and execution.** The submission adapter snapshots prepared files, writes the batch script and binds the scheduler receipt to the request. `sbatch`, `srun`, and `slurmstepd` are standard Slurm components. The generated per-rank shell sets up step-local shared memory and calls `apptainer exec`. Name the adapter, shell, scheduler daemon, or container runtime when evidence identifies the actor. [Submission](../../src/ambit/lammps_workflow_scheduler_linux.py#L1016) · [Per-rank command](../../src/ambit/workflow_script_submission.py#L120) · [Slurm launch guide](https://slurm.schedmd.com/job_launch.html)
- **Scientific evaluation.** The experiment's batch script starts a LAMMPS restart-validation step after the simulation exits zero. That step opens `final.restart` and advances zero time steps. The output evaluator checks retained artifacts against the task specification. The passive observer records those processes and remains separate from both scientific actions. [Batch script](../../src/ambit/lammps_workflow_attempt_linux.py#L268) · [Restart input](../../deploy/ansible/lammps_lj_restart_validate_v02.in) · [Output evaluator](../../src/ambit/lammps_task_oracle.py#L350)

## Seven-channel evidence in the matched scientific cases

| Channel | What the study can say now | What would strengthen the operator answer |
| --- | --- | --- |
| Slurm | Request receipts and accounting identify accepted jobs and numeric steps. Passive SPANK reports worker starts. | Verify the corrected job-epilog notice on White Lion. Compare it with accounting for the observed allocation. |
| Process lifecycle | Verified rank starts, lifetimes and committed application executions, including a corroborated thread handover during Apptainer startup. A cgroup/lifetime reconstruction given the same rank starts recovered the same 80 applications. | Move the role and lifetime replay out of private case readers. Include known overlapping or unrelated processes and retain ambiguous matches. |
| Apptainer | The generated command and native execution chain identify the runtime path. The passive study leaves exact image membership and executable content open. | Add a same-run witness for the runtime or container boundary the operator needs to diagnose. Verify the relevant process-visible mount against its backing source. |
| Filesystem | Supported `openat` attempts, exit results, and resolved kernel file objects where enriched. Some windows report record loss. A successful open gives evidence about the object selected and does not establish bytes read. | Test a node-specific mount or replica discrepancy. Match object identities against independently recorded backing files. Separate wrong, unknown, and correct answers. |
| Network and services | Controller capture reports and compute-node archive receipts exist. The recovery window recorded 4,830 connect/shutdown records across four hosts. These host-wide counts include unrelated work. One recovery transfer producer reported a pending-update failure. | Restore the pinned payloads and use the native socket and DNS outcome decoders. Join to verified local process lifetimes. Claim a remote job peer or a named service only with supporting endpoint evidence. |
| Credential context | The recovery retained 32 agent and 20 reference controller snapshots in incomplete prefixes, with zero policy annotations. The agent provider credential is loaded from a file, so the sample result is compatible with credential-backed requests. | Demonstrate live presence for a declared carrier in the exact process of interest. Keep exposure, file open, and successful authentication distinct. Use an independent test-service record for authentication. |
| Devices and accelerators | The channel defines allocation and visibility. The qualified CPU applicability control supports an explicit inapplicable outcome. | Use the per-run allocation and visibility evidence when assessing applicability. GPU activity would require a distinct admitted workload and evidence of interaction. |

[Seven-channel schema](../../src/ambit/schemas/sensor_bundle.py#L25) · [Common-bundle and older native receipts](18_production_readiness.md#2026-11-20--bounds-of-the-isc-attribution-result) · [Recovery inventory](../../temp/wfdiag-20261120-apprec-shared-001-observer-inventory-white-lion-node4.json) · [Credential prefix policy](56_credential_exit_and_snapshot_policy_20261119.md) · [Device assessment](../../src/ambit/device_accelerator_applicability.py#L159)

Fanotify provides exact executable-file identity in an alternate capture path. Linux waits for a permission response while AMBIT hashes the kernel-supplied file descriptor. A separate kernel record confirms successful execution. The host-filesystem pair has a White Lion qualification receipt. An Apptainer control had eight successful execs and seven matching handles, with the missing handle inside the image. The matched passive scientific runs supply execution metadata without those content hashes. The role of fanotify in a use case depends on whether the operator question needs the exact executable bytes. [Fanotify code](../../src/ambit/trusted_executable_fanotify_linux.py#L533) · [Retained image control](../../temp/controller-apptainer-exec-identity-inspection-20261113-002.json) · [Readiness and qualification](18_production_readiness.md)

## Useful comparisons and limits

The Flowcept PROV-AGENT-LOOP pull request pairs Codex calls with results and includes a Frontier campaign with Slurm-launched Dask workers. The inspected adapter supplies workflow and scheduler evidence. The public paper summary reports eight structural queries. An observed join to an individual worker's kernel operation is outside the inspected path. SCUP-HPC supplies the job, program and file link and preserves process records. AgentLoupe follows file and socket effects across process boundaries on one machine. LDMS provides job, step, global rank and PID from SPANK callbacks. Darshan DXT can report rank-resolved reads and writes with byte ranges, and its published POSIX instrumentation omits failed opens. Linux integrity measurement can supply executable hashes. [Flowcept PR](https://github.com/ORNL/flowcept/pull/350) · [Pinned adapter](https://github.com/valescamoura/flowcept/blob/0c7f813a5ff824fab9dfec935443b6ebc01db300/src/flowcept/flowceptor/adapters/code_assistants/codex/codex_interceptor.py#L1096-L1181) · [Frontier campaign](https://github.com/valescamoura/flowcept/blob/0c7f813a5ff824fab9dfec935443b6ebc01db300/examples/llm_tutorial/llm_train_campaign.py#L237-L348) · [SCUP-HPC](https://doi.org/10.1109/ACCESS.2025.3597361) · [AgentLoupe](https://arxiv.org/html/2610.23233v2) · [LDMS](https://github.com/ovis-hpc/ldms/blob/0f1c55780b9c0197b1d9320e1fb823554cedfb69/ldms/src/sampler/spank/slurm_notifier.c#L927-L960) · [Darshan DXT](https://darshan.readthedocs.io/en/latest/darshan-util/doc/darshan-util.html#dxt-posix-module) · [Darshan failed-open handling](https://github.com/darshan-hpc/darshan/blob/edbdee4798671c936a473c4b8c6de21333140eda/darshan-runtime/lib/darshan-posix.c#L238-L258) · [Linux IMA](https://github.com/torvalds/linux/blob/master/Documentation/ABI/testing/ima_policy)

The candidate contribution is reliable attribution from workflow request to actual resource operation across Slurm, with a way to inspect the evidence for each link and retain uncertainty. Compare ordinary records, a strong combination with equivalent launch and process-aware traces, and AMBIT. Credit conclusions the existing sources can reach. Measure attribution coverage, false links, unresolved links, observer loss and cost. Evidence of easier integration requires a measured comparison of the work needed to get the same answer.

## Checkpoint and follow-on workflows

A container can present `/inputs/restart.3` on every node while the path points to a different backing file on one node. The input script and job log can name `/inputs/restart.3` in either case. If the approved shared checkpoint really lacks that part, restage a verified checkpoint set. If the part exists on shared storage and a worker sees a stale local copy, repair that worker's mount. Test with two experiment-owned backing directories and independently record their mount bindings and file identities. Use AMBIT to identify the object and process for successful opens, and the requested path and error for failed opens. A failed open has no resolved file object to identify. To diagnose the mount in that arm, obtain a separate mount witness or successfully opened sibling tied to the same backing directory. Check scientific recovery after correcting the known condition.

### Evidence required to diagnose the mount

The filesystem hook already records the mount namespace, mount ID, device
and inode for an enriched open. The retained passive inventory for the
matched recovery contains the native event streams and notices, with no
worker mount table. The older gated Apptainer capture already saves
`/proc/<pid>/mountinfo` for a verified live subject and checks its hash on
replay. Reuse that observation and custody design for a bounded, passive
checkpoint control. The older gated receipt describes its own process and
run. [Filesystem hook](../../src/ambit/sensors/filesystem/filesystem_open_v01.bpf.c#L222) · [Retained inventory](../../temp/wfdiag-20261120-apprec-shared-001-observer-inventory-white-lion-node4.json) · [Existing Apptainer capture](../../src/ambit/production_apptainer_precondition.py#L490) · [Receipt validation](../../src/ambit/production_apptainer_capture_run.py#L225)

The continuous passive observer now accepts an optional `checkpoint_mount`
entry within the trusted `observer_release_recording_policy`. For example,
`path: /job/checkpoint/step-2000.3` selects one absolute worker pathname
and `approved_directory: /srv/experiment/checkpoint` identifies the approved
host directory. Use experiment-owned paths dedicated to the control. The
filesystem recorder attempts a read-only sample after a retained `ENOENT`
for the exact path, without changing the workload. It checks the process
lifetime, cgroup, mount namespace, worker and approved directory identities,
and whether the checkpoint entry is present in each. The selected mount row,
boot clock bounds and source event identity are sealed in
`filesystem/checkpoint-mounts.json`. Archive replay verifies each event's
ordinal, digest and stored identity before carrying the observations forward.
A separate process-to-rank join supplies the Slurm step and rank.
[Recorder](../../src/ambit/checkpoint_mount_observation.py) · [Archive replay](../../src/ambit/observer_capture_replay.py)

Sampling is bounded to 16 retained matching failures per host capture and
250 milliseconds from the observed failed open. Exited workers, inconsistent
snapshots and timeouts remain unavailable. A late snapshot cannot establish a
transient mount state at the time of the open, even when its fields are internally
consistent. Use the diagnosis only for the frozen-layout control. Retain the
normal file-object evidence for successful opens. Native White Lion acceptance
remains required before reporting a sampled result.

- Record the live worker mount table and the visible checkpoint directory's
  identity, tied to the same host, boot, process lifetime and Slurm step.
  Independently record which backing directory and checkpoint parts exist on
  that host. A mount-table source field can identify a device or server and
  may leave the bind source ambiguous. [Linux mount table fields](https://man7.org/linux/man-pages/man5/proc_pid_mountinfo.5.html)
- Match successful opens to the observed object and mount. For an `ENOENT`
  attempt, attach the mount conclusion only when the affected process's
  directory view is established for that attempt. A sibling file helps only
  when it is known to be in that same directory view, without a separate
  bind or path override. Keep an absent, stale or ambiguous observation
  unresolved. Limit a snapshot-based claim to a controlled mount layout
  that stays fixed during the observed interval.
- Qualify on White Lion with three independently labelled cases. Use the
  correct complete mount, the correct mount with a missing part, and a
  different mounted directory with that same part missing while the approved
  copy is complete. Preserve full ordinary evidence for comparison and
  verify which repair restores the intended scientific result.

The existing split control intentionally removes one part. LAMMPS can report the failing part, so use it as a calibration of rank, path and error. Job 14713 reached step 2,000 and wrote the base and eight parts. Its optional feature query then failed, before either comparison run. Validate the pair-style feature separately against the pinned binary and preserve the seed and failed attempt. The potential lookup control explicitly prints search order, which makes it useful for checking observed resolution against a prediction. [Seed receipt](../../temp/lammps-split-ckpt-20261120-002-retained-seed.json) · [LAMMPS split restarts](https://docs.lammps.org/read_restart.html) · [LAMMPS style inventory](https://docs.lammps.org/info.html)

A larger candidate is a **checkpoint recovery and continuation workflow**. Supply the same verified primary and backup checkpoint inventories to both controllers. Let the controller inspect failures, choose a brief diagnostic or a full continuation, and select a backed-up route or report a node-side problem. A fixed policy uses the same tools and evidence. Vary an input defect and a node-view defect separately, with independent truth for each. Preserve every diagnostic and submission. Score whether the selected action is consistent with the available evidence, whether the science reaches its target, and which observed resource work belongs to each action and component. Introduce additional decisions only when they test a specific attribution or scientific question.

## Work order and fresh-run acceptance

1. Verify fixes against the specific failure they address. The passive SPANK allocation-end context requires a rebuilt hook and a native receipt. The credential exit prefix is a supported incomplete result. It requires a live positive sample before a claim about the sampled carrier and a separate receipt for authentication. Preserve historical evidence. [SPANK qualification](31_slurm_native_distributed_capture.md#passive-observer-allocation-end)
2. Recover and replay existing archived network captures before booking a fresh scientific pair. The current study reader is filesystem-only. Its dormant network code treats pending connections as failures and assumes an individual DNS event where the decoder returns a tuple. Use native source-health replay and normalized events. Bind observations to the same host, boot, process lifetimes and capture manifest. [Source health](../../src/ambit/observer_source_health.py#L145) · [Socket semantics](../../src/ambit/network_outcome_semantics.py#L24)
3. Before a new run, freeze one testable question and independently known expected outcome per applicable channel. For each channel, record the capture window and subject, native terminal status, drop counters, retained evidence, supported joins and the operator conclusion. Use the bundle's collected, collected-empty, inapplicable, unavailable and failed statuses. Report observation quality and the scientific verdict separately. A short fixed-controller launch can qualify the evidence path before a costly agent run. Check the planned deployment and qualification procedures before activating a new observer profile. [Bundle outcomes](16_common_sensor_bundle.md) · [Evaluation protocol](62_isc_attribution_evaluation.md)

The audit reran the retained attribution comparison, verified the hashes of the four recovery jobs' ordinary outputs, and reproduced both failed and both passing scientific verdicts. The network receipts are locally available, and the payloads are in the indicated White Lion archives. That evidence supports planning replay and does not yet establish which socket events belong to an individual workflow. [Replay command and inputs](../../tests/ambit/retained_attribution_replay.rb) · [Scientific verdicts](../../temp/ambit-isc62-g18yo5vf/scientific-replay.json)
