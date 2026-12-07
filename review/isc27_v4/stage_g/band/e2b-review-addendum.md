# E2b band observations after review

For every E2b arm, run the standard 100,000-iteration pipe-read probe with 1,000 warmups on each observed host immediately before and after the arm's workload window, while the arm's observer condition is in effect. Keep the probes outside job scope and the probes themselves outside the application-phase and total-workload timing intervals. Record probe time, CPU, median latency, placement and the contemporaneous band calibration for that host. Give every arm a per-host pair of band labels, retaining intermediate and unavailable measurements explicitly. A change between probes is an observed transition, and matching endpoint labels describe the endpoints.

Retain the paired ABBA block analysis and the pre-registered equivalence margin. Report the band composition alongside the original results and retain every arm in its assigned cohort.

Review determines the release path. A cause with a capture-preserving fix goes through E1 requalification, offline scenario replay and a new freeze. A cause with a capture-changing fix is reported as a limit and E2b uses F2. An inconclusive diagnosis also uses F2 after review. E2b stays on hold until that decision.
