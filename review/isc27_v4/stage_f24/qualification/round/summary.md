# F2.4 five-second qualification

The fixed qualification ran from 13:00 to 13:26 CET on login and nodes 1–4. The live Hermes provider check finished at 13:27. All 52 captured worker runs and the login capture closed. The runtime and all original Slurm configuration hashes were verified. The three-running-job limit remains active for `user_srishti`. After the round, all 19 hosts passed the 2 GiB local spool check and had idle observer endpoints. Shared archive headroom exceeded the 10 GiB threshold on the participating hosts. [Slurm restoration](slurm-restoration.json) · [Verification](verification.json) · [Five-second release](../release_5s/receipt.json) · [Scoring freeze](../release_5s/analysis_freeze_q4.json)

## Job-start delay

Each node reached the assigned peak of one, two or three overlapping prologs. The delay uses the time spent in the prolog on each host. Scheduler queue time and application body time are separate.

| Concurrent jobs per node | Ready and first input captured | Median | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| 1 | 4/4 | 22.71 s | 23.53 s | 23.58 s |
| 2 | 8/8 | 41.64 s | 59.46 s | 59.96 s |
| 3 | 12/12 | 62.47 s | 96.57 s | 96.61 s |

Across all 52 ready host-level prologs the median was 25.59 s, p95 was 93.75 s and the maximum was 96.61 s. The largest host-level delay per ready allocation, across 34 allocations, gives a median of 28.19 s, p95 of 95.93 s and maximum of 96.61 s. These are sample summaries from the fixed controls. The short control `16709` kept the first open and reached its witness process exit 174 ms after the gate. The worker-origin continuation `16712` kept its first open. Deliberately withheld job `16713` started after the 119.75 s fail-open timeout, completed and carried an explicit capture gap. [Gate receipts and per-job calculations](qualification-results.json)

## Scientific smokes and scoring

| Workflow | Jobs | Independent scientific check |
| --- | --- | --- |
| NOAA | `16714` | Passed. Six ranks used staged inputs. Rank 2 on node2 and rank 6 on node4 fetched the missing 3 May and 7 May 2023 inputs. |
| LAMMPS | `16715 → 16716` | The seed checkpoint passed validation. The continuation reached step 3000 and passed the independent restart check. |
| GR4J | `16717 → 16718 → 16719` | Cache preparation completed. The deliberately stale node-local member failed the date check. The shared-input recovery passed. |

- Q1 recorded 17 resolved AMBIT input units out of 19. The two unresolved NOAA units had staged `ENOENT` records at ordinals 3561 and 3609 and rank-local proxy connects returning `EINPROGRESS`. The independent source check and proxy tunnel logs confirmed fallback. The origin-only audit found both V4 staged declarations disagreed with that independent check.
- Q3 matched all six scientific submission calls to their Slurm allocation and state in V1, V4 and AMBIT. Their allocation fields agreed on all six. The full view also retained login work.
- Q4 stayed unknown in the frozen score for all 14 eligible units. The site log independently recorded positive NOAA tunnels from nodes 2 and 4, while the frozen scorer requires a successful native socket witness to resolve a rank-level answer. LAMMPS is ineligible under the contract.
- Q2 has a scoring defect. All 91 V4 declarations came from `/dev/null` path matches and are invalid as scientific-preparation evidence. The raw score output is retained for diagnosis. The LAMMPS checkpoint had a genuine causal chain that the scoring projection missed. On node1 the parent opened `/work/final.restart` for writing at record 4882. The continuation opened `/seed/final.restart` at record 4887. Both bind records point to the parent’s same host path. Slurm records parent completion before the uniquely bound continuation submission, and the continuation checker passed. The audit records the chain without assigning a new numeric score.
- Q7 remained unknown for the GR4J node-local failure under the frozen rule. The independent evidence identifies rank 0 on node1 and missing or quality-flagged forcing on 25 December 2020. The input file opened successfully. Q8 records the switch to shared forcing and the resulting pass descriptively.

[Raw scoring output](qualification-results.json) · [Independent score audit and record IDs](scoring-findings.json)

## Live external evidence

The four worker proxy exporters retained matching policy snapshots and checksum-verified access-log slices. Node2 and node4 each recorded a `TCP_TUNNEL/200 CONNECT` to `www.ncei.noaa.gov:443`. The recorded slice had no deny match for a Q6 violation answer. The worker proxy is hosted on the compute nodes. The login export records that the service and its log are absent there. [Worker proxy evidence](proxy)

The installed Hermes runtime made one live request for a fixed prompt. The provider hook and HTTP recorder each retained a response, the HTTP status was 200, and the 22,949-byte stream body matched the recorded SHA-256. Tool dispatch count was zero. [Provider receipt](provider/receipt.json)

The fixed gate and watcher selected `acq-<tag>-` job names. Coverage for arbitrary agent-selected names still needs a natural-launch check. The Q2 defect and natural admission behavior are open review items. The dress rehearsal and campaign remain unstarted.
