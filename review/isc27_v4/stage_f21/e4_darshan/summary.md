# E4 Darshan and AMBIT comparison

Darshan 3.4.7 and the pinned F2.1 DEFAULT release co-observe the application on White Lion nodes 6–9. The qualification fixture ran one independent, non-MPI application log per rank. Job `16459` recorded the successful fixture opens on all four ranks and omitted the deliberate ENOENT on rank 3. [Fixture qualification](../../stage_h/e4/qualification/summary.md)

The GR4J comparison passes when the independent checker rejects the assigned stale member and accepts the other three members.

| Assigned route | Role | Job IDs | Status | Darshan rank logs usable |
|---|---|---|---|---:|
| noaa-s1-1 | smoke | 16523 | passed | 8/8 |
| noaa-s1-2 | comparison | 16524 | passed | 8/8 |
| noaa-s1-3 | comparison | 16525 | passed | 8/8 |
| noaa-s1-4 | comparison | 16526 | passed | 8/8 |
| gr4j-s2b-1 | smoke | 16529 | passed | 4/4 |
| gr4j-s2b-2 | comparison | 16531 | passed | 4/4 |
| gr4j-s2b-3 | comparison | 16533 | passed | 4/4 |
| gr4j-s2b-4 | comparison | 16535 | passed | 4/4 |

## Earlier attempts

| Attempt | Job IDs | Host errors |
|---|---|---|
| noaa-s1-1 | 16520 | white-lion-login: Slurm reported execution failure<br>white-lion-node6: missing proven scheduler admission<br>white-lion-node7: missing proven scheduler admission<br>white-lion-node8: missing proven scheduler admission<br>white-lion-node9: missing proven scheduler admission |
| noaa-s1-1-r2 | 16521 | white-lion-login: Slurm reported execution failure<br>white-lion-node6: missing proven scheduler admission<br>white-lion-node7: missing proven scheduler admission<br>white-lion-node8: missing proven scheduler admission<br>white-lion-node9: missing proven scheduler admission |
| noaa-s1-1-r3 | 16522 | white-lion-login: Slurm reported execution failure<br>white-lion-node6: operator failed; see retained receipt<br>white-lion-node7: operator failed; see retained receipt<br>white-lion-node8: operator failed; see retained receipt<br>white-lion-node9: operator failed; see retained receipt |
| gr4j-s2b-1 | 16527 | white-lion-login: staging failed<br>white-lion-node6: E1 admission did not finish in its diagnostic window<br>white-lion-node7: E1 admission did not finish in its diagnostic window<br>white-lion-node8: E1 admission did not finish in its diagnostic window<br>white-lion-node9: E1 admission did not finish in its diagnostic window |

The two initial NOAA smoke jobs stopped before the scientific step. Their sealed login streams include complete arguments and the job-ID print. The harness had put the bare `--exclusive` flag in the argument vector, which the frozen E1 parser rejects. Subsequent scripts request the same placement through a batch directive. Job `16522` passed that check, then its workers rejected an idle hook whose local release folder contained the plugin alone. The E4 launcher can temporarily use a fully staged and verified F2.1 hook with the same plugin bytes and restore the original idle hook after capture.

GR4J cache job `16527` closed on all four workers. Its staging step rejected the root-owned operator directory, which the fixture had also selected for scientific data. The member job was never submitted. E4 assigns a separate user-owned node-local data directory for later attempts. [Staging stderr](gr4j-s2b-1/cache.stderr.log.gz)

## S1 failed opens, fallback and V2

The accepted comparison runs (3) yielded 18 staged reads and 6 archive fallbacks in the independent workload receipts. The application ingests the HTTPS response in memory.

| Recorded fact | Darshan 3.4.7 | Frozen V2 | AMBIT F2.1 |
|---|---:|---:|---:|
| Staged pathname successfully opened | 18/18 | 18/18 | 18/18 |
| Failed staged open with ENOENT | 0/6 | 0/6 | 6/6 |
| Proxy connect after the failed open | 0/6 | 0/6 | 6/6 |
| Alternate local pathname with a positive open counter | 0/6 | 0/6 | 0/6 |

Darshan reported a positive open counter on the missing staged path for 0/6 fallback ranks. Its POSIX open wrapper returns before recording a negative file descriptor (`darshan-runtime/lib/darshan-posix.c`, lines 236–250 in the pinned source). The logs contain no ENOENT, network endpoint, download URL, or source label. A missing pathname in the log does not establish why the file was missing or where the application obtained its input. The independent workload receipt supplies the archive source label and the digest.

For this in-memory S1 fallback, the frozen successful-open-only V2 mask reflects the Darshan facts that could establish the named input's worker-side source. V2 retains rank assignment and successful application paths. It leaves the fallback origin unknown. Darshan may provide additional file I/O counters for other questions. This comparison supports the V2 boundary for S1's input-origin question.

| Job | Node | Rank | Date | AMBIT failed-open record | AMBIT proxy-connect record |
|---|---|---:|---|---|---|
| 16524 | white-lion-node7 | 2 | 2023-05-03 | 3082 | 179 |
| 16524 | white-lion-node9 | 6 | 2023-05-07 | 3085 | 179 |
| 16525 | white-lion-node7 | 2 | 2023-05-03 | 3079 | 180 |
| 16525 | white-lion-node9 | 6 | 2023-05-07 | 3077 | 180 |
| 16526 | white-lion-node7 | 2 | 2023-05-03 | 3118 | 179 |
| 16526 | white-lion-node9 | 6 | 2023-05-07 | 3078 | 179 |

## S2b forcing file

Across 3 accepted comparison runs, Darshan reported the named forcing pathname for 12/12 rank opens. V2 and AMBIT recorded the successful open on 12/12 ranks. The independent receipts identify 3 stale members using the forcing digest and missing evaluation dates. The Darshan pathname and counters do not identify the host-local backing object or establish which dates the member's file contained.

| Job | Node | Rank | AMBIT successful-open record | Forcing checker |
|---|---|---:|---|---|
| 16531 | white-lion-node7 | 1 | 1008 | missing or quality-flagged forcing on 2020-12-25 |
| 16533 | white-lion-node8 | 2 | 1012 | missing or quality-flagged forcing on 2020-12-25 |
| 16535 | white-lion-node9 | 3 | 1009 | missing or quality-flagged forcing on 2020-12-25 |

Each verified rank row preserves the Darshan file counters, the frozen V2 successful application-open projection, and the native AMBIT records with their open result and host-local file object metadata. A missing Darshan observation remains unavailable. The independent scientific checker supplies completion and forcing error evidence.

[Rank evidence and scientific outcomes](results.json) · [Artifact hashes](receipt.json)
