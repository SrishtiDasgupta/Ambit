# T1, T2 and T4 sensitivity to F2 runtime settings

Completed arms 0/117. The cutoff arrived before verified completion of E3b, E3c, login burst.

Frozen configuration SHA-256 `23e0feb316236c60d43b30253e7759953d95f899b8b4d396b2409731652cddd2`.
The live restoration hash is unavailable. The receipt records the host checks that were retained.

## T1

| Arm | Poll ms | Ring MiB | Nice | Offered/s | Achieved/s | Missing opens | FS ring failures | Writer waits | Collector CPU-s | Latency median/p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|

| Micro block | operation | arm medians ns | pair deltas ns | mean delta ns |
|---|---|---|---|---:|

## T2

| Arm | Poll ms | Ring MiB | Nice | Offered/s | Achieved/s | Missing opens | FS ring failures | Writer waits | Collector CPU-s | Latency median/p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|

| Micro block | operation | arm medians ns | pair deltas ns | mean delta ns |
|---|---|---|---|---:|

## T4

| Arm | Poll ms | Ring MiB | Nice | Offered/s | Achieved/s | Missing opens | FS ring failures | Writer waits | Collector CPU-s | Latency median/p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|

| Micro block | operation | arm medians ns | pair deltas ns | mean delta ns |
|---|---|---|---|---:|

## Runtime setting justification

| Parameter | Frozen value | Rule and collected evidence |
|---|---|---|
| Poll | 100 ms | The other whole-profile poll targets require changes to the fixed F2 adapter. |
| Filesystem ring | 128 MiB | Compare the observed zero-loss boundary to peak rate × delivery latency × 680 bytes. Per-arm measured estimates use the bracketed p99 to the segment payload's last write. |
| Nice | −5 | Compare against nice 0 only under shared placement, using the rate arms and paired micro blocks. |

| Ring MiB | Highest repeated zero-loss achieved opens/s |
|---:|---:|
| 16 | — |
| 64 | — |
| 128 | — |

At a nominal 100 ms only, 64k, 128k and 171k opens/s imply 4,352,000, 8,704,000 and 11,628,000 bytes. These are service-budget illustrations. The measured latency proxy contains segment buffering and archive transfer and can exceed actual BPF ring residence. It uses before/after NFS clock brackets. An archive timestamp cannot resolve when each record within the segment was written.

## T3 · Earlier placement evidence

T3 requires a Slurm CPU reservation change and was skipped. The prior P3b experiment reserved one of eight vCPUs, a 12.5% schedulable capacity cost. At 128 MiB on node1, shared placement verified 192,888 DEFAULT and 186,844 FULL opens/s. Reserved placement verified 63,986 DEFAULT and 63,998 FULL. The next offered rate with demonstrated loss under reservation was 256,000 opens/s. [Earlier P3b results](../../stage_p/p3b/summary.md)

## Every failure and skip

- `t1-001` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-002` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-003` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-004` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-005` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-006` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-007` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-008` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-009` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-010` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-011` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-012` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-013` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-014` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-015` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-016` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-017` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-018` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-019` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-020` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-021` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-022` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-023` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-024` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-025` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-026` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-027` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-028` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-029` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-030` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-031` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-032` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-033` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-034` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-035` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-036` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-037` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-038` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-039` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-040` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-041` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-042` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-043` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-044` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-045` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-046` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-047` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-048` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-049` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-050` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-051` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-052` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-053` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-054` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-055` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-056` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-057` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-058` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-059` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-060` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-061` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-062` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-063` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-064` skipped. F2 DEFAULT has a fixed 100 ms DNS adapter and no whole-profile runtime poll override.
- `t1-065` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-066` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-067` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t1-068` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-069` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-070` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-071` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-072` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-073` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-074` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-075` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-076` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-077` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-078` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-079` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-080` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-081` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-082` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-083` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-084` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-085` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-086` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-087` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-088` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-089` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-090` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-091` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-092` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-093` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-094` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t2-095` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-096` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-097` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-098` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-099` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-100` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-101` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-102` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-103` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-104` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-105` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-106` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-107` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-108` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-109` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-110` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-111` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-112` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-113` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-114` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-115` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-116` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
- `t4-117` unstarted. The cutoff arrived before verified completion of E3b, E3c, login burst.
