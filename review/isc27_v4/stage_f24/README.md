# F2.4 candidate for the campaign qualification

F2.4 retains the F2.3 native observer and BPF artifacts and the 1 s success-stream cadence. The userspace bundle serializes verification of each archive terminal, lets the verifier stop between segments, and allows a bounded 15 s delivery-worker shutdown. The allocation prolog retains fail-open behavior with a 120 s watchdog and reports an authenticated setup failure as soon as the worker can witness it. The replay validator checks sequence continuity, stream accounting and identity, and accepts genuinely inverted timestamps in ring order.

The runtime SHA-256 is `b3303d6a2ec6e45a992bd07a3ccf66174948f9482f8e8b739ab8aa064c775645`. The replay compares 929 independently witnessed historical decisions and two counterfactual controls. All 931 matched. It also retains 392 OFF entries and 14 incomplete or non-comparable entries, with the original reasons. The replay output is byte-identical to the F2.3 replay. [Candidate pins](candidate.json) · [Admission replay](admission_replay.json)

The completed 55 s and 120 s runs are diagnostics with controlled concurrency. They ran no campaign trial. The trial launcher and analysis require their own qualification and operator review. [Gate diagnostics](gate.md) · [Login delivery diagnosis](delivery.md) · [Campaign analysis freeze](../stage_campaign/analysis_f24/freeze.json)

The F2.4 diagnostic login capture published all five terminals and both delivery workers acknowledged shutdown. Its success stream contained 163 segments. The earlier failed NOAA arms each carried more than 350 success segments, so the diagnostic does not establish shutdown behavior at that sustained cadence. [F2.4 login receipt](gate_evidence/f23c120/white-lion-login-qualification.json)
