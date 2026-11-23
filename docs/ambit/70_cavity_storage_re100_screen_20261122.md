# PETSc cavity storage proposal and Re=100 screen

## Re=400 storage inventory before cleanup

The capture and notice services for `cavity-screen`, `cavity-screen-002`, and
`cavity-restart-check` were inactive with no main PID on White Lion login and
nodes 4–7. The process scan found no process using their paths or the shared
spool roots on those hosts. The sealed capture manifests, source contexts, and
queue descriptors establish which run owns each inspected stream. Per-host
receipts record exact paths, logical and allocated sizes, ownership, open-file
checks, queue rows, and terminal metadata.

| Host | Session | NFS payloads | Local spool payloads | Local materialized raw |
| --- | --- | ---: | ---: | ---: |
| login | cavity-screen | 22 / 15,626,240 B | 0 | 1 / 15,237,120 B |
| login | cavity-screen-002 | 40 / 28,942,336 B | 0 | 1 / 28,217,344 B |
| login | cavity-restart-check | 2 / 1,908,736 B | 0 | 1 / 1,863,680 B |
| node4 | cavity-screen | 18 / 2,179,072 B | 0 | 1 / 2,097,152 B |
| node4 | cavity-screen-002 | 233 / 3,880,902,656 B | 0 | 0 |
| node4 | cavity-restart-check | 2 / 19,218,432 B | 0 | 1 / 18,788,352 B |
| node5 | cavity-screen | 19 / 2,052,096 B | 0 | 1 / 1,974,272 B |
| node5 | cavity-screen-002 | 599 / 10,031,955,968 B | 0 | 0 |
| node5 | cavity-restart-check | 0 | 3 pending / 34,611,200 B | 0 |
| node6 | cavity-screen | 18 / 2,027,520 B | 0 | 1 / 1,945,600 B |
| node6 | cavity-screen-002 | 367 / 6,140,608,512 B | 0 | 0 |
| node6 | cavity-restart-check | 2 / 30,154,752 B | 0 | 1 / 29,483,008 B |
| node7 | cavity-screen | 18 / 2,068,480 B | 0 | 1 / 1,982,464 B |
| node7 | cavity-screen-002 | 282 / 4,706,508,800 B | 0 | 0 |
| node7 | cavity-restart-check | 2 / 24,031,232 B | 0 | 1 / 23,498,752 B |

Sizes are allocated bytes. The fifteen host-session combinations hold
24,888,184,832 bytes of NFS payloads and 125,087,744 bytes of local materialized
raw files. The three restart files on node 5 still have pending delivery rows.
The inventory found no matching partial payloads. The spool roots are under
`/var/lib/ambit/storage-qualification/obs-fast-20261119-001-<host>/`. Each
per-host receipt identifies its exact queue database and run-specific stream
directory. [Exact paths, sizes and states](../../temp/cavity-storage-audit-v01/inventory-summary-v01.json) ·
[Per-file inventory and preserved queue rows](../../temp/cavity-storage-audit-v01/)

### Dry-run deletion proposal

The proposal lists only reclaimed archive payload files from `cavity-screen-002`
on nodes 4–7. Each has a queue descriptor corroborated by the archive commit,
a matching size, and one filesystem link. All 1,481 long-stream segments now
have reclaimed queue rows. Nodes 4, 6 and 7 have published archive terminals.
Node 5 retains the pinned local terminal, all 599 archive commits, and all
599 reclaimed queue rows. Its published archive terminal remains absent.

| Origin host | Proposed files | Allocated bytes recoverable on NFS |
| --- | ---: | ---: |
| white-lion-node4 | 231 | 3,875,536,896 |
| white-lion-node5 | 593 | 9,948,889,088 |
| white-lion-node6 | 365 | 6,123,683,840 |
| white-lion-node7 | 280 | 4,697,620,480 |
| **Total** | **1,469** | **24,645,730,304** |

The TSV is the approved list. Its SHA-256 is
`2fe5e1f0a43c34c4a5286249a57d7a68212857534e5e68ac821bba7398775dee`.
Each row gives the exact host, path, segment ordinal, bytes, device, inode,
modification time, and pinned payload hash.
[Exact approved deletion list](../../temp/cavity-storage-audit-v01/dry-run-deletion-v01.tsv)

The retained twelve payloads cover the first and last segment on each compute
host and node 5's retried segments 89, 96, 114 and 138. All twelve were
read and verified against the archived hashes. Commit files, source contexts,
terminal metadata, delivery databases, the pending restart spool, small raw
archives, and local materialized replays stay available. The proposal has no
login, other-campaign, spool, or queue database entries.
[Payload witnesses and delivery diagnostics](../../temp/cavity-storage-audit-v01/)

Local verification matched all three Re=400 plans and scientific archives and
verified all 15 observer bundles. It reproduced the retained filesystem,
process, exec and SPANK attributions. Solver and checker versions, job IDs,
fields, verdicts, stop audits, capture health and drop counters, and archive
failure logs remain available. The capture-time backlog and current queue
rows preserve both points in time for delivery diagnosis.
[Verification receipt](../../temp/cavity-storage-audit-v01/verified-local-evidence.json) ·
[Re=400 evidence](69_cavity_refinement_qualification_20261122.md)

### Approved cleanup completed on 2026-11-22

The live check on White Lion login and nodes 4–7 found the cavity services
stopped and no open or memory-mapped use of the approved files. The cleanup
matched all 1,469 paths to their approved file identities, captured stream,
archive commits, and reclaimed delivery rows. Node 5's checks used its
pinned local stream terminal. The unlink removed just the approved payload
files. The post-cleanup check found zero listed paths remaining and verified
all 1,469 archive commits and reclaimed queue rows against the retained
terminal pins.

| Origin host | Payload files removed | Allocated bytes removed |
| --- | ---: | ---: |
| white-lion-node4 | 231 | 3,875,536,896 |
| white-lion-node5 | 593 | 9,948,889,088 |
| white-lion-node6 | 365 | 6,123,683,840 |
| white-lion-node7 | 280 | 4,697,620,480 |
| **Total** | **1,469** | **24,645,730,304** |

Available space on shared `/nfshome` increased from 385,693,515,776 to
410,339,246,080 bytes. The five hosts reported the same figures for the
shared filesystem. Post-cleanup checks reproduced the local evidence
verification and rehashed the twelve network payload witnesses and node 5's
three pending restart payloads. [Cleanup receipt and host checks](../../temp/cavity-storage-audit-v01/cleanup-v01/cleanup-receipt.json)

The four long-screen compute network-transfer streams now have intentionally
disposed payloads. Full record-level reconstruction and new per-process
traffic analysis across those removed segments are unavailable. The scientific
checks and selected filesystem, process, exec, and SPANK replays remain
reproducible. Queue, terminal, and retry diagnosis remains possible using the
preserved metadata and payload witnesses.

## Re=100 numerical screen

The preflight found at least 1,627,287,552 bytes free on each root filesystem
and 385,757,478,912 bytes on `/nfshome`. The numerical screen used that
existing space. The versioned adapter was relinked against the same PETSc
3.24.4 static library, OpenBLAS, MPI and image. The existing four-node,
eight-rank launcher was reused with D's worker settings and ordinary Slurm
evidence. No recorder was activated for this screen. The explicit lid speed
was 100, Grashof zero, and Prandtl one. One options file served all four
jobs, with only the lid-speed option changed from the Re=400 parent.
[Frozen plan and capacity evidence](../../temp/ambit-cavity-re100-v01/plan.json) ·
[Link receipt](../../temp/ambit-cavity-re100-v01/link.json)

The maximum normalized velocity error limit was 0.02. The independent
checker compared `u/100` at the 15 printed interior coordinates and required
a positive PETSc convergence reason and residual 2-norm at most `1e-7`.
The reference CSV was checked against the Re=100 column of Table I on printed
page 398. Its SHA-256 is
`0e0502998d65cb86d38117e9c3445d1b351f8d845085c3be29cc4dcee26fef0e`.
[Reference CSV](../../deploy/ansible/files/cavity_ghia_re100_v01.csv) ·
[Ghia et al., Table I](https://doi.org/10.1016/0021-9991%2882%2990058-4)

| Job | Grid per side | Independent residual | Maximum error | Nonlinear / linear iterations | Solver / Slurm step / whole (s) | Saved field bytes |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| 14830 | 17 | 2.43e-11 | 0.292059 | 9 / 51 | 3.32 / 5 / 7.46 | 9,256 |
| 14831 | 33 | 1.88e-12 | 0.209583 | 9 / 60 | 5.08 / 7 / 8.49 | 34,856 |
| 14832 | 65 | 1.22e-9 | 0.122488 | 7 / 57 | 7.18 / 9 / 10.57 | 135,208 |
| 14833 | 129 | 1.94e-10 | 0.064110 | 6 / 52 | 15.50 / 17 / 19.87 | 532,520 |

All four cold solves returned `CONVERGED_FNORM_ABS` and missed the independent
accuracy limit. The last grid's largest error was 0.064110 at `y=0.4531`.
All four copied zero bytes. The initial screen stopped at 129, with no
qualified coarse artifact or reuse observation. The table records generation
cost and saved size for every candidate. No warm solve, A/D capture or agent
campaign started. The four verdicts reproduced from the verified scientific
archive on the Mac. [Execution receipts](../../temp/ambit-cavity-re100-v01/execution.json) ·
[Scientific archive](../../temp/ambit-cavity-re100-v01/scientific-artifacts.tar.gz)

The White Lion playbooks used the required wrapper with explicit limits.
Inventory and preflight used login plus nodes 4–7. Witness verification used
nodes 4–7. The relink and screen used login, which submitted the eight-rank
Slurm steps on nodes 4–7. [Inventory playbook](../../deploy/ansible/cavity_storage_inventory_v01.yml) ·
[Witness playbook](../../deploy/ansible/cavity_storage_witness_v01.yml) ·
[Numerical screen playbook](../../deploy/ansible/cavity_re100_screen_v01.yml)
