# S1 silent staged-file fallback

The fixed controller declares staged NOAA OISST inputs for all eight dates. It copies the six pinned local inputs and deliberately leaves 3 and 7 May unstaged. The worker first attempts to open its declared pathname. When the declared staged pathname returns `ENOENT`, the opt-in reader downloads the same date through the normal archive-allowed site proxy. It verifies the pinned SHA-256 before calculating the existing regional anomaly. The fallback stays off for previous workloads.

Scientific data libraries use local-first access with an on-miss remote fetch. Pooch documents this sequence with a separate digest check. S1 adopts the access sequence and keeps the existing NOAA route declarations and scientific checker. The experiment uses a read-only staged mount, so its successful fallback is consumed without filling that mount. [Pooch retrieval documentation](https://www.fatiando.org/pooch/dev/retrieve.html)

The fixed plan and six copy receipts establish the prepared files. The independent eight-date checker verifies the scientific result, and the proxy evidence establishes archive activity. A separate raw recount checks the failed staged opens and scientific proxy connects per rank. Qualification precedes five distinct fixed repetitions. The stage and output paths are fresh for each run.

Q2 is scored at the frozen preparation-action × producing-job unit. The two dates left unstaged have no preparation action. The case-level statement about the declared eight-date route remains an expectation to compare against the eligible Q2 rows.
