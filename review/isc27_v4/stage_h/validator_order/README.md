# Successful-exec replay validator correction

The BPF program reserves its ring slot before reading the boot clock. Two CPUs can therefore produce an inversion in the timestamps of adjacent records. The old validator incorrectly rejected this case as an accounting error. The revised validator preserves record bytes and order, sequence continuity, stream identity, stdout-to-exec identity, counts and terminal checks. [Open-code path](../../../../src/ambit/sensors/process_lifecycle/successful_exec_identity_v01.bpf.c#L258) · [Reader](../../../../src/ambit/storage/json_trusted_successful_exec.py#L287)

| Retained sources | Accepted → accepted | Rejected → accepted | Accepted → rejected | Archive read errors |
| --- | ---: | ---: | ---: | ---: |
| Contain scenario-run sealed streams | 422 | 0 | 0 | 0 |
| E2b sealed streams | 240 | 0 | 0 | 0 |
| T6 sealed streams | 36 | 0 | 0 | 0 |
| E3 sealed streams | 224 | 1 | 0 | 0 |
| F2.3 NOAA sealed streams | 39 | 1 | 0 | 0 |
| Local archive copies, 141 transport files | 158 | 0 | 0 | 0 |

Remote counts are distinct stream IDs per archive root. The local copies may overlap those streams. The sealed-stream comparison checks the retained receipt digest, complete terminal and segments before running both readers over the same bytes. An expected stream with no archive terminal cannot be recovered by this rule change. All previously accepted streams decoded to identical records. [Remote results](remote-streams.jsonl.gz) · [Local results](local-streams.json.gz) · [Receipt](receipt.json)

| Job and arm | Host and inversion | Earlier status | Revalidated status |
| --- | --- | --- | --- |
| 15918, E3a `arm-b208-e3a-2-8x8-2` | node5, sequence 41→42 by 12,213 ns | Validator-rejected (timestamp order) | Accepted |
| 16620, NOAA `arm-b208-f23-on-1-3-r2` | node4, sequence 7→8 by 2 ns and 11→12 by 149 ns | Validator-rejected (timestamp order) | Accepted |

For both arms the affected host passed a fresh, read-only native recount of all channels. The existing finish checks passed using the retained science and platform evidence. The E3a arm restores the third complete 8×8 block. NOAA has 13 of 16 eligible arms and two complete blocks, with application-phase slowdowns of −2.77% and +2.33% (mean −0.22%). Jobs 16623, 16624 and 16628 still fail the login shutdown check. No original run records were changed. [E3a recheck](e3a-15918-revalidated.json.gz) · [NOAA recheck](noaa-16620-revalidated.json)

The attribution joins consuming this stream use identity or time where order matters. E1 collects executions and stdout records separately and matches by PID and exec boot timestamp within the same producer. Rank replay sorts lifecycle events by boot timestamp and uses process lifetime intervals for execs. File attribution selects the latest image no later than its open timestamp, and Q2 checks the same-host, same-boot producer-before-submission relationship. Stream position provides sequence continuity and evidence references. [E1 join](../../../../src/ambit/isc_e1_native.py#L135) · [Rank replay](../../../../src/ambit/worker_profile_replay.py#L77) · [File attribution](../../../../src/ambit/isc_campaign_v4_normalize.py#L214) · [Q2](../../../../src/ambit/isc_q2_order.py#L98)
