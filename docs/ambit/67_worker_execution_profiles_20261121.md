# White Lion worker execution profiles

21 November 2026 · Fixed qualification · LAMMPS checkpoint continuation

## Site policy admitted for the NOAA follow-up

FlexCluster qualified `white-lion-ambit-noaa-v1` in jobs 14773–14777.
Jobs 14773.0 and 14774.0 checked NOAA reachability, MPI and NFS on four
compute nodes. Overlapping steps 14775.0 and 14775.1 exercised different
policies on node 4. Ordinary step 14776.0 and login preparation fetched the
same NOAA bytes. A mismatch in 14777.0 stopped both ranks before their
payloads. The FlexCluster evidence is under
`/shared/flexcluster-ambit-egress-20261121-04/` and node-local
`/var/tmp/flexcluster-ambit-egress-20261121-04/`.

The fixed NOAA workflow uses the installed `flexcluster-ambit-srun` launcher
for the scientific `srun` step. A and D select `noaa-allow`. B and C select
`noaa-deny`. Both modes use `http://127.0.0.1:18380` from inside Apptainer.
The host policy chooses the allowed or denied proxy listener. The deny
listener returns HTTP 403 for HTTPS CONNECT to the exact hostname
`www.ncei.noaa.gov`. Direct external port 443 traffic is filtered in both
modes. The sibling `ncei.noaa.gov` remains a separate hostname at the proxy.
These details apply to this site policy and endpoint.

The fixed NOAA comparison starts each case with a fresh copy of the same
six verified project inputs and an empty job staging directory. May 3 and
May 7 are missing. A reuses six shared inputs and fetches two on compute.
B stages six shared inputs and fetches two on login. C uses that staged
route with the project hidden. D fetches all eight on compute with the
project hidden. A and B run first, with the same wider mount view. Each
case uses the same pinned scientific manifest and independent oracle.

| Profile | Job | Scientific inputs opened or fetched by workers, as reported by the application | Login preparation | Worker probe | Elapsed including preparation |
| --- | --- | --- | --- | --- | ---: |
| A | 14778.0 | Six project files and two NOAA downloads | No stage copy | 8 HTTPS 200 | 10.13 s |
| B | 14779.0 | Eight staged files | Six copies and two NOAA downloads | 8 CONNECT 403 | 12.81 s |
| C | 14780.0 | Eight staged files | Six copies and two NOAA downloads | 8 CONNECT 403 | 12.81 s |
| D | 14781.0 | Eight NOAA downloads | No stage copy | 8 HTTPS 200 | 10.15 s |

All 32 workers were checked on nodes 4–7. The eight date, SHA-256, valid-cell
count and area-weighted anomaly tuples are identical across the four validated
results. In A versus B, the two downloads total 3,023,936 bytes and move from
the workers to login. The fixed B route also copies the six inputs already
available to its workers. Staged B and C each write 12,085,649 bytes of inputs
on login. Worker reads of the six project objects in A account for 9,061,713
bytes of logical input. The elapsed times are single observations.
[Exact launches, access checks, application receipts and verdicts](../../temp/ambit-worker-profiles-noaa-002/fixed-execution.json)

The sealed replay links all 32 workers to authenticated SPANK ranks and all
four submissions to native `sbatch` execs. It checks file identity against
the worker's mount namespace and mount ID. It distinguishes successful
connect operations from sockets with positive send and receive activity.

| Profile | Login input opens for staging | Login scientific NOAA sockets | Worker scientific file opens | Worker scientific proxy sockets | Worker policy probe sockets |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0 | 0 | 6 | 2 | 8 |
| B | 14 | 2 | 8 | 0 | 8 |
| C | 14 | 2 | 8 | 0 | 8 |
| D | 0 | 0 | 0 | 8 | 8 |

Each B/C stage accounts for six project reads and eight staged-file creation
opens. The compute file opens match the sampled project or staged mount in
every case. Each reported scientific or probe socket has a positive send
and receive. Each of the four compute nodes records the expected FlexCluster
attachment for every job. Its proxy log corroborates totals of 10 allowed
tunnels in A, 8 denied CONNECTs in B, 8 denied CONNECTs in C and 16 allowed
tunnels in D. These counts include the eight policy probes per case.

AMBIT's worker-side transport receipts end at the local proxy. The site log
records CONNECT decisions and upstream addresses when available. It provides
a scoped job-level count. A per-rank upstream transport join would require
additional linkage. The proxy log source contains no worker PID or client
source port. Summed transport bytes, object sizes and physical shared-storage
I/O remain distinct measurements.

All six sources reported clean terminals on all five hosts. Filesystem writes
to the native stream numbered 1,111 on login and 13,843, 12,010, 12,020 and
12,005 on compute nodes 4–7, with zero reported ring drops or write failures.
The checked DNS sources reported zero pending queries in this run.
[Attributed operations and health](../../temp/ambit-worker-profiles-noaa-002/attributed-operations-qualified.json)

The first attempt stopped before submission at the observer storage check.
Nodes 4 and 6 had 602 MB and 647 MB free. Two closed derived replay trees on
each node were moved to private NFS under
`/nfshome/ambit-retained-replay-20261121-001/`. Every file was verified by
size, mode and SHA-256 before freeing the local copy. The rerun used a fresh
ID and retained source exports from login and all four compute hosts.
[Stopped first attempt](../../temp/ambit-worker-profiles-noaa-001/observer-activate.log)
[Sealed NOAA archives](../../temp/ambit-worker-profiles-noaa-002/sealed-inputs/)

```sh
python3 -m src.ambit.noaa_oisst_worker_profile_replay temp/ambit-worker-profiles-noaa-002 \
  --output temp/ambit-worker-profiles-noaa-002/attributed-operations-repeat.json
```

## Deployment reference

The login node and compute nodes 4–7 report Apptainer 1.5.1. All five have
`/usr/bin/apptainer` with SHA-256
`97c9235cd1e45a0eb673866431ce76dd7aa8ceb4f682e7b839d2929bebb843e2` and the pinned
`/opt/ambit-workflow-script-qualification/qmpi-20261113-225448/workflow.sif`
with SHA-256 `a603452f44502f82bf92e295d137df8f8bfbab522f04c628c7fd3d32871f9cd4`.
Site configuration enables setuid, user namespaces, user bind control, home
and temporary mounts, and resolver/passwd/group configuration. It disables
`mount hostfs`. The configured bind paths include `/etc/localtime` and
`/etc/hosts`. The read-only inventories retain the executable, image and
configuration digests and the CNI, firewall and cgroup settings.
[Host reference inventories](../../temp/ambit-worker-profiles-20261121-002/)

The existing contained MPI builder uses `srun --mpi=pmi2`, four nodes, eight
ranks, two ranks per node and one core per rank. Its Apptainer command includes
`--containall --cleanenv --no-eval --no-home --no-mount home,cwd,hostfs,bind-paths
--pwd /work`, a writable output and scratch, and a step-local `/dev/shm`.
The worker environment passes the four PMI values necessary for the launch.
The fresh deployment reference repeats that envelope with a worker probe that
then executes the scientific application on the same process. The receipt
includes the generated command, inherited Apptainer and Singularity bind
settings, full effective mount tables, and HTTPS checks.

## Fixed profile configuration

| Profile | Shared project input | Job-staged input | Named external service |
| --- | --- | --- | --- |
| A | `/shared-project:ro` | `/job-inputs:ro` | Allowed on the existing host network |
| B | `/shared-project:ro` | `/job-inputs:ro` | Denial requires a site policy |
| C | Absent | `/job-inputs:ro` | Denial requires a site policy |
| D | Absent | `/job-inputs:ro` | Allowed on the existing host network |

The profiled launches keep the pinned image, the eight-rank PMI2 launch,
containment flags, writable `/work` and `/scratch`, and the read-only staged
directory fixed. `/inputs/continue.in` and `/checker/restart.in` are read-only
aliases for files in the staged input set. Both tested profiles add the
read-only host resolver file at `/etc/resolv.conf`. The named service is
`www.ncei.noaa.gov`. Each worker performs a certificate-verified HTTPS HEAD
on the same fixed NOAA OISST object. The LAMMPS calculation uses the checkpoint
and MPI. The HTTPS requests are reported separately as access checks.

Each run starts with the same verified step-2,000 checkpoint in the approved
project and an empty staged checkpoint slot. The direct route reads the
project copy. The staged routes copy it on login, then read it from the
job input mount. The frozen continuation uses `-var checkpoint <path>`
to choose the source. The existing oracle applies the 256-atom, 4×2×1
MPI grid, step 2,000 to 3,000, drift, final data and eight-rank restart
checks. The preparation process verifies project access and uses its own
named-service probe in every case.

## Fixed checkpoint results

| Job | View and route | Scientific verdict | Effective worker checks |
| --- | --- | --- | --- |
| 14763 | Deployment reference, staged | Passed | Eight MPI ranks. All eight HTTPS checks failed at DNS resolution. |
| 14764 | A, direct shared reuse | Passed | Eight ranks saw the one approved read-only project mount and reached NOAA. |
| 14765 | A, staged reuse | Passed | Eight ranks saw both approved mounts and reached NOAA. |
| 14766 | D, staged reuse | Passed | Eight ranks saw the staged mount, no project alias or host-path access, and reached NOAA. |

The four verdicts agree on step 3,000, 256 atoms, final total energy
−4.6263417, relative drift 0.0002435889, and the readable restart. `final.data`
is byte-identical across all four jobs. Each staged run copied 23,529 bytes
on login. The direct run used the same verified checkpoint without a stage
copy. The eight reference workers were in the same host-network mode as the
profiled workers. The common resolver bind restored name resolution in the
three profiled jobs. All profiled ranks verified read-only input and writable
output, and all had the inherited runtime bind variables unset. Each successful
scientific and checker step ran eight ranks on nodes 4–7.
[Generated launches, mount tables, accounting and verdicts](../../temp/ambit-worker-profiles-20261121-002/fixed-execution.json)

### Attributed checkpoint operations

| Job | Login preparation opens for the stage copy | Observed `sbatch` execs | Scientific checkpoint open | Independent checker open |
| --- | --- | --- | --- | --- |
| 14763 | One source open, one destination open | 1 | Rank 0, `/inputs/step-2000.restart` | Rank 0, `final.restart` |
| 14764 | 0 | 1 | Rank 0, `/shared-project/step-2000.restart` | Rank 0, `final.restart` |
| 14765 | One source open, one destination open | 1 | Rank 0, `/job-inputs/step-2000.restart` | Rank 0, `final.restart` |
| 14766 | One source open, one destination open | 1 | Rank 0, `/job-inputs/step-2000.restart` | Rank 0, `final.restart` |

The fixed harness records which route it configured and the size and digest
of each stage copy. Slurm accounting reports the two completed eight-rank
steps. Native replay links the preparation and `sbatch` processes on the login
node and all 64 application and checker rank executions on compute. It uses
authenticated SPANK rank entries, live fork and exit intervals, and successful
exec evidence for the Linux thread handover inside Apptainer. The successful
file opens carry the mount namespace, device, mount ID, inode, and original
native record ordinal. In the shared-reuse job the rank-0 inode is the project
inode. In the staged jobs the native open matches the sampled staged mount
and the inode of the corresponding object created on login. The launch and
mount records identify the shared filesystem paths, and the byte digests
verify the copies. The scientific verdict comes from the independent oracle.

The within-profile comparison is A direct versus A staged. Direct reuse
avoids the 23,529-byte stage copy while retaining a worker open of the shared
source. The A staged versus D staged comparison shows that the same valid
route survives hiding the project, with one source-to-stage copy on login and
one worker open of the staged object in each job. The preparation process
can still read the project. This establishes where the checkpoint work
happened in this run. Physical NFS traffic and repeatability remain open.

### Evidence custody and source limits

Observer session `obs-live-worker-profiles-20261121-002` was active before
preparation and submission. All five archived scopes had zero reported
filesystem loss. Retained native open counts were
2,123 on login and 24,441, 23,244, 23,218 and 23,186 on compute nodes 4–7.
Filesystem collection was scoped to the controller cgroup and descendants
on login and the Slurm scope on compute. Process lifecycle, successful exec,
and native socket connect and transfer sources reported clean terminals on
all five hosts. DNS ended incomplete on each compute node with eight pending
queries. The reference ranks account for 32 observed NOAA queries with no
reply in their probe windows. All 24 profiled workers had a successful
certificate-verified HEAD receipt and a matching TCP socket with positive
send and receive activity. All four login-side access probes had the same
independent TCP corroboration. These counts describe reachability probes.
The NOAA workflow measures scientific archive downloads separately.

The source exports preserve the transport, capture, and notice manifest pins
and source-health records. To repeat the selected-operation replay from the
repository root, write a new output file. The sealed inputs stay read-only.
Two local executions reproduced the same report, with SHA-256
`1ec5fab3bd9407da35ed850ae962e085515a9e1da49b4a9cabadb2d258d3b681`.
[Sealed source archives](../../temp/ambit-worker-profiles-20261121-002/sealed-inputs/)
[Attributed operations](../../temp/ambit-worker-profiles-20261121-002/attributed-operations-qualified.json)

```sh
python3 -m src.ambit.worker_profile_replay temp/ambit-worker-profiles-20261121-002 \
  --output temp/ambit-worker-profiles-20261121-002/attributed-operations-repeat.json
```

The first attempt is preserved. Reference job 14759 passed. Jobs 14760–14762
ended before LAMMPS when the mount checker interpreted the NFS mount-root `/`
as revealing the entire export. The NFS source field identified the mounted
subtree. The corrected check uses both fields and checks other mounts of
the same server for aliases. The original capture and the rerun use different
run and job identifiers. The full first-attempt replay could not be exported.
On node 5, archive delivery worker 1 exited with status −9 during shutdown and
the source-finalization flag was false. The four other hosts passed local
materialization on White Lion. The first-attempt job receipts remain available.
[Retained first attempt](../../temp/ambit-worker-profiles-20261121-001/fixed-execution.json)

## Named-service denial blocker before the FlexCluster deployment

White Lion's UFW configuration allows outgoing traffic by default. The IPv4
and IPv6 OUTPUT chains allow traffic. Across the five hosts, the inspected
rules contain no Slurm-worker or NOAA egress policy. The live cgroup tree
shows no corresponding network programs attached to the Slurm scopes.
Apptainer has the generic bridge, point-to-point, macvlan, ipvlan and
fakeroot configurations. The live configuration supplies no named NOAA
policy or configured CNI allow list for a worker profile. The installed
FlexCluster firewall role applies host-level access rules and allows internal
cluster traffic.

The missing control is an administrator-supported worker-scoped rule for
the named NOAA service that covers IPv4 and IPv6 and preserves Slurm and MPI
connectivity. A managed egress proxy is another way to provide that control.
The launcher rejects B and C before submission while the site rule is
unavailable. The earlier NOAA socket restriction and loopback-only mode
affect broader traffic. The named network contrast and four-cell combined
qualification remain open. NOAA jobs 14757 and 14758 establish valid
worker-fetch and preparation-fetch routes with the earlier broad socket control.
They supply a workflow candidate for the named-service comparison once the
site rule is available. This pass used fixed workflows only.
[Earlier NOAA fixed qualification](66_noaa_fixed_capture_qualification_20261121.md#filesystem-scope-on-the-real-four-node-workflow)
