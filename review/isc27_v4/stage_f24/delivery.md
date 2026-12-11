# Login delivery shutdown

Jobs 16623, 16624 and 16628 completed the science, closed every native reader and published every login archive terminal. The local ledger had zero unacknowledged bytes. In each job one of the two delivery workers missed its five-second shutdown deadline and was killed. The strict arm verdict remains incomplete. The retained records identify the supervisor failure and its timing boundary. They lack the individual syscall or code location where the killed worker was waiting.

The F2.3 login success stream produced 369–438 segments per observed NOAA arm, compared with 13–15 in the retained E2b DEFAULT comparison at 30 s. The median rose from 14 to 376.5. The E2b comparison is historical. Within F2.3, the affected arms produced 370, 377 and 394 segments, while a 438-segment arm shut down cleanly. The one-second cadence increases repeated verification work. Segment count alone cannot identify which arms will miss shutdown.

Both delivery workers could start verifying the same unpublished terminal and each reread every segment before writing the custody receipt. The F2.4 worker gives terminal verification to one local publisher per stream and checks for shutdown between segment reads. A canceled verification leaves the terminal unpublished and retriable. Required segment verification and terminal digest checks remain in place. The candidate allows 15 s for shutdown to cover the existing 10 s SQLite busy timeout and keeps a bounded forced-stop failure path. The unit regression blocks one segment read, verifies that the peer does not duplicate it, requests shutdown, and proves the stream can close on retry.

The overnight NOAA evidence is unchanged. Live F2.4 qualification is separate. [Per-arm source and delivery records](delivery_audit.json)
