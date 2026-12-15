# Final-campaign implementation: engineering reference for §4

Prepared 16 December 2026. Engineering notes, not manuscript prose. Repository-relative paths below resolve under `/Users/di54nuv/CodeBase/Container_Vulner`. No earlier capture outcomes are included.

**Version boundary.** Final LAMMPS dispatch records select reader base **`65c8bdfe5bbd1767d2f6a538f9a57040edcc763c`**, policy `observed-uid-v5`, plus separately pinned reader revisions. Consult `review/isc27_v4/final_lammps/dispatch-release.json`, `report-freeze.json`, and each result's `result-provenance.json`; there is no single commit representing every deployed binary and subsequent analysis overlay. Capture selects `review/isc27_v4/reconciliation/capture-overlay.json`: runtime SHA-256 `15f86de6…`, filesystem BPF `7c9f6529…`, filesystem collector `37bfcd6b…`. Integration commit: **`41ab3a60`**. Unlike earlier profiles, this final selection enables **`nfs-open-handles-v1`** on login and nodes 1–4. The retained configuration and hashes, rather than today's HEAD, govern this summary.

## Components and source size

`L` = login, `W` = participating workers. Native collectors, capture supervisors, storage workers and trusted receivers run as root. The following LOC are **physical lines in primary source units at the reader-base source revision**, including blanks/comments; they are not complete per-component dependency sizes. NFS rows count generated replacement units. Sources are beneath `src/ambit/` unless explicitly prefixed `review/`.

| Component | Primary source file(s) | Location / privilege | Primary LOC |
|---|---|---|---:|
| Process BPF + collector | `sensors/process_lifecycle/process_lifecycle_v01.bpf.c`; `collector_main_v01.c` in the same directory | L/W kernel; root loader/collector | 245 BPF + 469 C |
| Successful exec/E1 BPF + collector | `sensors/process_lifecycle/successful_exec_identity_v01.bpf.c`; `successful_exec_collector_v01.c` | L/W kernel; root collector | 408 BPF + 1,214 C |
| Open/NFS BPF + collector | `sensors/filesystem/filesystem_open_v01.bpf.c`; `filesystem_collector_v01.c`, transformed by `review/isc27_v4/nfs_fh/prototype/generate.py` with `read_handle.bpf.h`, `handle.h`, `write_handle.h` | L/W kernel; root collector | 372 BPF + 716 C, excluding headers/support |
| Connect/shutdown BPF + collector | `sensors/network/network_socket_shutdown_v03.bpf.c`; `network_socket_shutdown_collector_v03.c` | L/W kernel; root collector | 140 BPF + 2 C wrappers; substantial shared implementation |
| DNS BPF + collector | `sensors/network/network_dns_dynamic_v02.bpf.c`; `network_dns_dynamic_collector_v02.c` | L/W kernel; root collector | 566 BPF + 329 C |
| Remote SPANK observation | `slurm_spank/observer_v01.c`, `observer_notice_v01.c` | Worker slurmstepd callbacks; privileged task hook runs as root; callback credentials otherwise apply | 324 C |
| Local SPANK receipt; salloc CLI filter | `slurm_spank/launcher_receipt.c`, compiled twice, once with `AMBIT_ALLOC_FILTER` | L/W, inside srun/salloc under submitting UID | 72 C, counted once |
| Prolog gate | `isc_f23_prolog.py` | W, root Slurm prolog | 144 Python |
| Hermes receipt adapter and boundary receiver | `isc_campaign_shell_receipts.py`, `isc_campaign_pinned_plugin.py`, `isc_campaign_call_witness.py` | Adapter inside Hermes as campaign UID on L; boundary receiver in root supervisor on L | 507 Python |
| Slurm notice/launcher receivers | `slurm_observer_service.py`, `isc_launcher_receiver.py` | L/W, root | 451 Python |
| Capture, archive and replay transport | `slurm_observer_capture.py`, `isc_scope_e1_live.py`, `isc_scope_s1_live.py`, `isc_campaign_capture_release.py`, `observer_segment_storage.py`, `observer_delivery_worker.py`, `observer_capture_storage.py`, `observer_capture_replay.py` | L/W, root; replay after closure | 3,450 Python |
| Composer | `isc_campaign_v4_normalize.py`, `isc_campaign_worker_tree.py`, `isc_campaign_process_groups.py`, `isc_launcher_replay.py`, `isc_launcher_binding.py`, `isc_launcher_guard.py`, `isc_e1_native.py`, `isc_campaign_job_identity.py`, `nfs_open_identity.py` | Offline operator reader on L; root in evaluated deployment to read private evidence | 2,722 Python |

**Size boundary:** the selected native source closure totals **3,409 BPF-source lines, 8,444 user-space C lines and 2,254 other header lines**, including shared implementations once. Conditional source branches count even when compiled out. The listed Python units total **7,274 lines**, excluding scoring and campaign scheduling, but omit transitive schema/decoder/runtime dependencies. **A complete deployed Python LOC total and exact source-to-binary reconstruction for every native artifact remain unverified; do not present these selected-unit totals as total system size.** Per-file counts, hashes, inclusion rules and generated-file labels are in `source-size.json`. Third-party Hermes, Slurm, libbpf, OpenSSL and Squid are excluded.

## Active observations and identifiers

Of the seven architectural channels, **process, network, filesystem and Slurm** supply the final attribution inputs. There is **no separate active credential-access or device-activity sensor**. UID/GID and device numbers are context fields. Apptainer is observed through executable ancestry, launch arguments, host processes and mount/PID-namespace context; **a separate Apptainer kernel channel is not selected**.

| Stream | Attach points / captured events | Emitted identifiers |
|---|---|---|
| Process | `sched_process_fork`, `sched_process_exec`, `sched_process_exit` tracepoints | Host/boot and producer context, sequence, boot-clock time, PID/TGID and parent, cgroup, exec handover information |
| Successful exec/E1 | Raw `sched_process_exec`, process-exit cleanup; syscall entry/return for sbatch's first fd-1 write, bounded to 64 bytes | Native executable device/inode, argv status, UID/GID, host-visible SID and namespace, boot-clock time/realtime calibration; stdout record linked by TGID + exec boot time |
| Filesystem | `sys_enter_openat`, `fentry/do_filp_open`, `fentry/security_file_open`, `sys_exit_openat` | Attempt/result, requested/resolved path, PID/TGID/cgroup, device/inode, mount ID/namespace; NFS handle length/digest plus endpoint/FSID domain metadata |
| Connect/shutdown | Syscall entry/exit for connect/shutdown; `security_socket_connect`, `security_unix_stream_connect`, `security_socket_shutdown` fentry hooks | Result/pending disposition, endpoints, process/cgroup, socket cookie, network-namespace inode |
| DNS | fentry/fexit `sock_sendmsg`, `inet_sendmsg`, `inet6_sendmsg`; cgroup skb ingress/egress | DNS question/response, transport endpoints, caller witness, cookie/netns and process/cgroup |
| Slurm | SPANK step-open, rank-fork, privileged rank-entry, step-close, allocation-end; local-user-init and CLI post-submit receipts | Job/step/rank/task PID and scope; local launcher receipt job/step IDs corroborated by authenticated sender and live scheduler record |

Network-transfer is not in DEFAULT. Open coverage is **openat success/failure**, not direct open/openat2/creat or io_uring coverage. NFS bytes are read from the inode at the existing open hook; userspace hashes those captured bytes. No local inode-generation/reuse guard is established. The pinned source uses `sys_exit_write`; **the exit-hook variant in every retained E1 binary has not been independently reconstructed from its ELF sections in this audit**. Use artifact/build provenance before making a stronger binary-level claim.

## Seven substantial engineering problems

Effort was not logged quantitatively; this is a documented problem list, not a measured ranking.

| Problem / inadequate approach | Final mechanism; rejected or deferred alternative; reference |
|---|---|
| Short jobs can finish before attachment | Root per-worker prolog waits for generation-specific observer readiness, **120 s ceiling in final capture configuration**, then fails open and records the gap. SPANK identifies task launch independently. Record-first storage and warm standby were considered/deferred, not demonstrated failures. `stage_f23/attach_latency/`; `stage_f24/`; `isc_f23_prolog.py`; final `deployment/capture.json`. |
| Container and cross-worker file identities | Host process/cgroup and namespace context; NFS endpoint + FSID + captured handle identity across hosts. Path equality and container PID equality do not establish object/process identity. NFS extension replaces path-only cross-host proof where available. `reconciliation/REPORT.md`; **`41ab3a60`**. |
| A job ID in a transcript does not identify its submitting process | Native first-fd-1-write record binds printed ID to exact sbatch exec; scheduler/argument checks reject contradictions. Srun/salloc require authenticated local receipts and unique native candidates. Session/time/name heuristics cannot choose a creator. `isc_e1_native.py`; `isc_launcher_binding.py`; **`2b1f94ff`**. |
| Persistent shells/background work outlive call windows | Adapter reports exact executor spawn windows; composer follows witnessed fork/thread/exec ancestry. Session initialization is excluded; background completion remains attached to original launch. Call-window proximity alone is insufficient. `isc_campaign_shell_receipts.py`; `isc_campaign_process_groups.py`; **`00c5f87b`**. Composite request/tool-call key migration is **not verified deployed**. |
| Unsafe inherited ownership through numbered steps | Verified batch ancestry inherits; numbered-step ancestry needs its identified srun launcher. Cross-clock candidate elimination was removed. `stage_h/scoped_inheritance/`; **`31de170d`**. |
| Event pressure and archive shutdown | Bounded batching, queue backpressure, kernel-ring absorption, explicit loss counters and durable archive acknowledgments. Immediate writes and close-on-queue-overflow were superseded; transfer remains excluded from DEFAULT. `sensors/collector_record_output_v01.h`; `observer_segment_storage.py`; **`715bf1c3`**. |
| Instrument/validator disagreement | Independent native controls; verify counts/identity/closure without requiring ring order to equal timestamp order. Chronological joins sort/use timestamps where needed. `stage_h/validator_order/README.md`; `storage/json_trusted_successful_exec.py`. |

## Loss, qualification and data path

All native collectors expose kernel admission/reservation/map failures and userspace decoding/output failures in terminal health. Process/exec streams reconcile sequence and event counts; E1 separately accounts stdout loss. Filesystem additionally checks entry/exit/object enrichment and writer failures; NFS sidecar failure is explicit. Network collectors reconcile operation/query/response/pending-state counters. A zero ring-loss counter alone is insufficient for clean delivery.

Supervisors detect readiness failures, abnormal collector exit and missing shutdown terminals. Binding coverage records late attachment/unbound windows. SPANK sends bounded best-effort notices and reports local drops/uncertainty; receiver/terminal reconciliation is required. Segment manifests, hashes, acknowledgments and stream terminals detect missing publication. Composer withholds dependent edges or reports unresolved/ambiguous/incomplete evidence; it does not invent missing operations. Scientific completion and trace completeness remain separate.

| Qualification target | Independent control and pass criterion; procedure reference |
|---|---|
| Process and exec | Known fork/exec/exit trees and userspace executable/UID/SID witnesses; exact identities/counts and no unexplained loss. `deploy/ansible/isc_e1_native_qualification_v01.yml`; process-channel calibration scripts. |
| Filesystem/NFS | Known successful/ENOENT opens, object/path witnesses, shared aliases versus distinct/replaced files, scope-negative controls; correct result/object joins and closed streams. `reconciliation/qualification.py`; `nfs_fh/prototype/build.sh`. |
| Connect/DNS | Controlled sockets and DNS exchanges/refusals with independent endpoint/packet/application witnesses; correct caller/result/cookie/namespace, reconciled counters. `docs/ambit/24_network_service_sensor_semantics.md`; network qualification scripts/tests. |
| Slurm/adapter/gate | Sender credentials/native birth against live scheduler IDs; collisions/negative controls; task-first-operation and timeout controls; receipt versus native executor matching. Unique justified edges, negatives withheld, timeout job still executes with gap flagged. `stage_campaign/launcher_binding/`; `stage_f24/qualification/`. |

These are qualification procedures, not claims that arbitrary kernels, loads or topologies are covered. Portable tests alone do not qualify the platform.

During execution: BPF → per-channel ring → root C collector → protected local spool and segmented delivery → shared NFS archive. Local spool is `/var/lib/ambit/isc-campaign-shell-<tag>`; archive is `/nfshome/isc-campaign-shell-<tag>-<host>`. Storage includes binary filesystem/network records, process/exec JSONL, JSON metadata and a SQLite delivery journal. NFS digest sidecars are sealed alongside the open stream. Slurm plug-ins send Unix datagrams to trusted receivers, which retain sender credentials and live scheduler snapshots. After closure, the login operator reader verifies/reconstructs archives, normalizes operations and composes identifier edges; research scoring is a separate layer. `observer_segment_storage.py`; final `deployment/reader.py`; per-result provenance.

## Harness adapter and site requirements

The adapter patches hooks **inside Hermes**, not a replacement command interpreter: tool dispatch/return, `LocalEnvironment._run_bash`, background spawn/adopt and process completion. A separate root supervisor receives boundaries over a pre-created Unix socketpair with kernel credentials/pidfd checks. Reports collectively contain request/tool-call IDs, tool/argument digest, host/boot, dispatch thread and boot time; executor PID/argv, spawn window, available start ticks/cgroup/session; return status and background exit disposition. PID reporting follows spawn return; earlier captured operations can bind retrospectively through the native birth. Non-terminal tools are not granted an executor mapping. `isc_campaign_shell_receipts.py`; `isc_campaign_call_witness.py`.

Administrator prerequisites: qualified Linux x86-64 kernel/BTF with tracepoints, BPF trampolines, cgroup skb/ring-buffer support and matching libbpf/compiler tooling; NFS module BTF/layout for the selected extension. Install root-owned collectors/artifacts, receivers and protected spool/archive paths. Configure Slurm cgroup tracking/task isolation and early extern/job cgroups (`Contain`), register remote/local SPANK and the salloc CLI filter on submission hosts, and install the bounded prolog. Retain live scheduler records and accounting (`job_env`, `job_script` where selected). The controller requires Slurm configuration/registration/accounting changes, **not an AMBIT kernel sensor**. Evaluated policy additionally uses user_srishti placement/time limits, Squid/UID firewall witnesses, provider logging and root-supervised user execution; these policy/experiment services are not counted as sensor code. Exact minimum kernel version and a portable minimum-capability privilege deployment are **unverified**; the deployment uses root, not a claimed minimal capability set.
