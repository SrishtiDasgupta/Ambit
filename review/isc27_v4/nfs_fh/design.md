# NFS file handle at the existing AMBIT open hook

## Prototype scope

The experiment uses the existing filesystem `security_file_open` hook with its original scoped `openat` entry and return correlation. The frozen F2 release, evaluation contract and existing E2b records are inputs. The build generates two sources in the experimental directory from the original filesystem sensor and collector. It does not activate a Slurm hook or replace any installed release. Workers 6–9 are the only hosts used for access, prototype development and cost tests. The login test requires a complete E2b receipt. The cost run also waits for it because the trials write the real DEFAULT archive to the same NFS export used by E2b. Local stage and the 1,000-iteration smoke are separate from the cost matrix.

The NFS case is selected by `i_sb->s_magic == 0x6969`. CO-RE resolves the enclosing `nfs_inode.vfs_inode` offset and the fields of the embedded NFS handle. The bounded read copies only the indicated bytes. The kernel-to-collector ring carries those bytes transiently for user-space SHA-256. The normal collector writes a digest-only sidecar with length, availability, process identity, open timestamp and the original `dev, ino, mnt_id, mntns`. The open stream retains the v1 bytes and ordering. The sidecar inherits the host and boot from its capture session. Raw bytes may be written only in a separately compiled debug variant, which is not used in the ordinary runs. An old collector rejects the extended internal ring record by size.

The NFS cases distinguish unavailable BTF fields, a failed kernel read and an invalid length. A failed open that never reaches a VFS object remains visible in the original open stream with its errno. Its handle is unavailable because there is no object. The prototype does not declare the original path to be NFS on that basis. Scope admission and record and archive-loss checks remain in force. Release integration must put the sidecar under the same archive closure and custody rules as the open stream and account for every expected extension. No current source is qualified by this prototype.

A handle joins object identity only within a corroborated server, export or filesystem identity domain. Reopening an object by another path, mount or container view may give the same digest. The digest does not establish that the object contents were unchanged. In-place rewrites need separate content evidence and server-side handle reuse remains possible outside the tested cases.

## Validation and timing

Use the same fixed ordinary file for the worker and login namespace comparisons. Test two distinct files, atomic replacement by a temp file in the same NFS directory, deletion followed by re-creation, and an actor outside the watched cgroup. Read the temp file before rename so the experiment tests both inequality from the old target and equality with the renamed replacement. Retain the application return code, verifier output and every observed handle, including unexpected matches and unavailable results. Record UTC endpoints per case. Add a missing-file control to verify the recorded ENOENT when no object can be enriched.

The worker timing matrix comprises four four-arm blocks per contrast, OFF versus frozen DEFAULT and frozen versus prototype DEFAULT. The mirrored ABBA order and the order of the two contrasts alternate by block. Each arm measures existing_open_close and missing_open in the NFS fixture and under local `/var/tmp`, with 100,000 measured iterations and 1,000 warmups for each operation. Each ON arm also measures pipe_read and tcp_send with the workload outside the instrumented cgroup. Record every arm result. Paired differences average the two adjacent comparisons per block. The published per-condition median and IQR are computed across arm medians. Each arm also retains the loop's quantiles.

Both treatments use the frozen F2 DEFAULT source set, 128 MiB filesystem ring, 100 ms collector cadence, shared CPU placement, nice −5, original record writer and shared archive. Only the two filesystem artifacts differ for prototype arms. The added sidecar is buffered privately for the prototype. Its final integrated archive encoding and delivery costs still need verification. The worker's exact control artifact hashes must match the frozen release before timing.

The existing E2b OFF diagnostics have worker open counters by syscall type without mount or path. The exact NFS rate is therefore unavailable. Report all-filesystem worker success rates as upper proxies and use the largest positive successful-NFS paired delta for the empirical addition envelope. Sum all worker costs conservatively before dividing by the verified scientific-body time. Report a secondary envelope counting all failed opens with the measured missing-NFS delta. These are worker-side proxies and carry no claim about additional login cost, uncached paths or the integrated archive.

## Answers and release work

| Questions or joins | Prospective use |
| --- | --- |
| Q1, Q2 | An AMBIT provenance join could corroborate that preparation and a successful worker open used the same exported object. This can separate stale path matches from object matches in S2 and S2b if both observations are on NFS. A node-local stale copy carries only its host-scoped identity. |
| Q5 | Can deduplicate successful opens of a shared NFS object across hosts or different container mount views while preserving the original operation and process counts. |
| Q7, Q8 | May disambiguate present NFS objects associated with failures, or show whether a later attempt refers to a different object. An ENOENT still relies on path and error evidence. |
| Q3, Q4, Q6 | Job attribution, rank origin and denied operations continue to use their existing admission, process, network and error evidence. |
| J1–J9 | The frozen view joins remain as written. In particular J4 and J5 still translate and join by path text. Any export-scoped handle join belongs to the AMBIT evidence view. |

No current scored answer changes on the strength of the feasibility evidence. Historical records did not capture these handles and the prototype has not replayed the frozen answer table. Integration would add a versioned evidence field with old-reader replay, source identity semantics, digest verification, loss reporting, sealed delivery and compatibility tests. Estimated engineering effort is 1.5–2.5 days, assuming the current reader and storage interfaces can be reused.

| Release gate | Estimated elapsed time |
| --- | --- |
| Requalify E1 login, in-job and contention controls plus the S3 three-job canary | 45–75 minutes |
| Rerun all 25 S1, S2, S2b, S3 and S4 slots with closure, outcome scoring and canonical diffs | 3–5 hours, with retained failures and existing retry rules |
| Repeat filesystem rate, paired open latency and out-of-scope micro-benchmarks with integrated delivery | 1–2 hours |

These are separate from the prototype deadline and depend on access to equivalent, reserved workers.
