# Stage F3 outside-scope channel isolation

Use node1, the Stage F2 scoped runtime and native artifact pins, shared placement, 100 ms collection and collector nice −5. Reserve the worker while measuring. The target subtree remains empty and the benchmark processes run in a sibling cgroup on CPU 0.

Each of the five DEFAULT channels receives four independent OFF/ON/ON/OFF blocks. Rotate the channel order in each round. Each arm uses the original P3b workload binary and the original local-file, pipe, TCP, open and fork/exec families. The report selects `pipe_read`, `file_read`, `tcp_send`, `existing_open_close` and `fork_exec_wait`. Report each adjacent ON minus OFF difference and the mean of the two differences as the block estimate, in ns per operation. Keep every arm and report steal, loaded programs, closure and native operation counts.

Use file and pipe reads as the primary diagnostic of node-wide syscall cost. Flag E1 as the dominant source if the four block estimates are positive for both reads, E1 has the largest median for both and those medians are at least 50 ns. TCP send is a corroborating operation because P3b has shown distinct TCP timing bands. Preserve each pair so any dependence on OFF position is visible. This supports a channel attribution. A write-path prototype is the subsequent test of the syscall-hook mechanism. Qualify any prototype without modifying the frozen release.

The decision rule was refined at 17:06 CET using the historical P3b timing bands, while the first isolation round was underway. The progress check read completed arm metadata and errors only. The isolation timing outcomes had not been inspected.

The pinned E1 producer attaches `raw_tracepoint/sys_enter` and the write-specific `syscalls/sys_exit_write` tracepoint. Its raw exit hook was already replaced before Stage F2. The filesystem and network-connect channels still use syscall-specific tracepoints. Linux registers those through shared syscall entry and exit callbacks before dispatching by syscall number, so their out-of-scope costs are also plausible. [Linux 5.15 syscall tracing implementation](https://github.com/torvalds/linux/blob/v5.15/kernel/trace/trace_syscalls.c)

The operator made brief read-only sidecar checks at 17:06, 17:25 and 17:37 CET. These checks requested completion metadata from node1 without reading timing files. The planned arm population remains intact.
