# First measured login burst attempt

The run started on login at 14:09 CET and was interrupted at 14:28 CET after repeated storage failures. The operator closed and restored the frozen F2 configuration. Eight of 24 assignments have retained arm receipts. Five finished 1,000 calls each, including one DEFAULT arm with closed archives. The first two blocks contain a failed DEFAULT arm, so there is no complete block and no supported CI or upper bound from this attempt.

- Block 1, position 3. The application driver had started. All five recording readers subsequently exited 65 and left no finalized recording report. The storage backlog receipt recorded 1,073,459,200 free bytes, below the 1 GiB local spool reserve.
- Block 2, positions 2 and 3. The process recording reader exited 65 before readiness, with no recording-source receipt. The command workload did not start in either arm.
- A separate disk check found 986,546,176 bytes available on the login root partition shared by `/var/lib/ambit` and `/var/tmp`. The NFS archive had 152,304,615,424 free bytes. The recording worker checks the local reserve at startup and during recording.

The local journalling workload uses the same partition as the F2 spool. The follow-up gates and Darshan application comparisons were paused after the capacity diagnosis. The completed Darshan capability fixture and the E3c diagnosis are independent of this attempt. [Retained measurement and restoration receipt](attempt-02-partial.json.gz) · [Local reserve checks](../../../../src/ambit/observer_recording_worker.py#L192)

Recovery verified the archived bytes before reclaiming old local regular files. Available login disk increased from 935,915,520 to 3,968,450,560 bytes. A new complete six-block cohort started at 14:33 CET with fresh arm directories and the same benchmark and F2 configuration. [Disk recovery receipt](login_disk_recovery.json)
