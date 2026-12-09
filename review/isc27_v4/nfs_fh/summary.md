# NFS file handle prototype results

Access and existing-hook attachment passed on nodes 6–9, all running `5.15.0-208-generic`.
The NFS module BTF was available and resolved `vfs_inode` at byte 440, `fh` and `fh.size` at byte 8, and `fh.data` at byte 10, relative to `nfs_inode`.
The worker fixture returned a 36-byte handle and the normal build recorded its SHA-256.

Login access ran at 2026-12-09T12:06:56.762588+00:00 on `5.15.0-203-generic` with collector exit 0.

| Validation | Result |
| --- | --- |
| a same file four views | pass |
| a same file worker views | pass |
| b distinct files | pass |
| b atomic replacement | pass |
| c recreate | pass |
| d out of scope | pass |
| negative enoent no object | pass |

Each case's start and end UTC timestamps, complete handles, host identity and collector terminal are in [results.json](results.json).

The full cost matrix was deferred by the 8 December Future Work decision.
The smoke timings remain excluded. There is no measured integration-cost estimate.

The E2b OFF counters recorded syscall totals without file paths or mount identities. Exact NFS opens per node are unavailable.
The worker rows in [results.json](results.json) give an upper proxy by treating every successful worker open as NFS.
The cost envelope multiplies this count by the highest positive paired-block delta and sums over workers before dividing by scientific-body time.
It is an empirical scenario bound for integrating the prototype into DEFAULT, rather than a statistical upper confidence bound. Login NFS opens remain unmeasured.

| Route | Total successful worker opens | Body seconds | Successful-open envelope | With failed opens also counted |
| --- | ---: | ---: | ---: | ---: |
| GR4J | 1,288 | 233.08 | Unavailable | Unavailable |
| LAMMPS | 11,357 | 213.54 | Unavailable | Unavailable |
| NOAA | 8,325 | 243.75 | Unavailable | Unavailable |

See [design.md](design.md) for feasibility limits, evidence consumers and the estimated requalification effort.
