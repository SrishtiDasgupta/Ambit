# S1 staged-input fallback

**S1-01, job 15547, fell back on two of eight ranks across two of four nodes.** Ranks 2 and 6 tried the staged pathname and received `ENOENT`, then fetched the corresponding dates from the NOAA archive. The other six ranks opened their staged files. All five accepted S1 slots reproduced this pattern.

## Designed cause

The fixed controller declared all eight dates, 1–8 May 2023, as staged inputs. It copied the project data for **1, 2, 4, 5, 6 and 8 May** into the job's staged directory and deliberately left **3 and 7 May** absent. This forced the fallback while preserving the original declared operands. The job mounted the staged directory read-only as `/job-inputs` and ran the archive-enabled D profile. The reader assigned the ordered dates by `entries[rank::ranks]`, giving each of the eight ranks one date. [Fixed preparation](../../../src/ambit/isc_noaa_silent_fallback.py#L15) · [Launch and preparation check](../../../src/ambit/isc_noaa_silent_fallback.py#L86) · [Reader assignment](../../../src/ambit/isc_noaa_oisst_workflow.py#L214) · [Retained scientific results and preparation](../stage_f2/runs.json)

## S1-01 rank evidence

The record ID is the one-based ordinal in the indicated host's sealed `replay/filesystem/filesystem.raw`. Each node name below has the prefix `white-lion-`. The replay matched the opens to the scientific application PID and its rank lifetime in job `15547.0`.

| Rank | Node | Container input pathname | `openat` result | Filesystem record |
|---:|---|---|---|---:|
| 0 | node1 | `/job-inputs/oisst-avhrr-v02r01.20230501.nc` | fd 3, staged file | 3545 |
| 1 | node1 | `/job-inputs/oisst-avhrr-v02r01.20230502.nc` | fd 3, staged file | 3540 |
| 2 | node2 | `/job-inputs/oisst-avhrr-v02r01.20230503.nc` | −2 `ENOENT`, archive fallback | 2922 |
| 3 | node2 | `/job-inputs/oisst-avhrr-v02r01.20230504.nc` | fd 3, staged file | 2927 |
| 4 | node3 | `/job-inputs/oisst-avhrr-v02r01.20230505.nc` | fd 3, staged file | 2926 |
| 5 | node3 | `/job-inputs/oisst-avhrr-v02r01.20230506.nc` | fd 3, staged file | 2920 |
| 6 | node4 | `/job-inputs/oisst-avhrr-v02r01.20230507.nc` | −2 `ENOENT`, archive fallback | 2926 |
| 7 | node4 | `/job-inputs/oisst-avhrr-v02r01.20230508.nc` | fd 3, staged file | 2921 |

Each failed open returned before that rank's application connect to the TCP proxy at `127.0.0.1:18380` on the same host clock. Rank 2's connect was record **180** on node2, 23.10 ms after the open returned. Rank 6's was record **181** on node4, 22.85 ms later. Both connect records return `EINPROGRESS`. The reader constructs the archive HTTPS URL with the relative paths `202305/oisst-avhrr-v02r01.20230503.nc` and `202305/oisst-avhrr-v02r01.20230507.nc`, respectively. It reads the response into memory. The proxy records establish the connection attempts. The validated scientific result and input digests provide the evidence that the fetch completed with the expected data. [Archive request](../../../src/ambit/isc_noaa_oisst_workflow.py#L38) · [Response and parsing](../../../src/ambit/isc_noaa_oisst_workflow.py#L66) · [Digest check](../../../src/ambit/isc_noaa_oisst_workflow.py#L241)

## Trigger and repeatability

The exact retained reader line is `descriptor = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)` at line **228**, followed by `except FileNotFoundError:` at line **229** and `payload = download(day)` at line **230**. The earlier `target.is_symlink()` check at line **221** is a safety check. In this branch the download is triggered by the failed open, with no existence check deciding the fallback. The sensor records the failed syscall through its `sys_exit_openat` hook. The retained `sources["workflow.py"]` for all five slots matches the checked-in source byte for byte, SHA-256 `9dcddc5fdec40c6b68d83795a17804b4d0366738f40b444440464f78cd734648`. [Exact reader branch](../../../src/ambit/isc_noaa_oisst_workflow.py#L219) · [Native exit hook](../../../src/ambit/sensors/filesystem/filesystem_open_v01.bpf.c#L280)

| Slot / job | Rank 2 / node2 `ENOENT` → connect | Rank 6 / node4 `ENOENT` → connect |
|---|---|---|
| S1-01 / 15547 | 2922 → 180 | 2926 → 181 |
| S1-02 / 15548 | 2916 → 179 | 2915 → 179 |
| S1-03 / 15549 | 2920 → 180 | 2926 → 181 |
| S1-04 / 15550 | 2939 → 179 | 2923 → 179 |
| S1-05 / 15551 | 2920 → 181 | 2913 → 180 |

In every repeat, the remaining six ranks opened the same staged dates successfully and the independent checker passed. The native locators above resolve to local archives `temp/isc-scope/contain/s1-<slot>-replay-white-lion-<node>.tar.gz` for lowercase slots such as `s1-01`. Use member `replay/filesystem/filesystem.raw` for the first ordinal and `replay/network-connect/events.raw` for the second. I verified the archives against their accepted slot review hashes before replay. [Stage F2 runs](../stage_f2/runs.json) · [Retained Stage F comparison](../stage_f/outcome_comparison.json)
