# Exit 70 in the F2 S3c jobs

Both batch scripts ran under Slurm. Their experiment harness waited for a capture-ready marker containing the current job ID on each of four workers. After 240 half-second waits, line 13 returned 70 before the first science step. The relevant lines in both submitted scripts are

```bash
marker="$ready_root/$SLURM_JOB_ID/$host"
if [[ ! -r "$marker" ]] || [[ $(<"$marker") != "$SLURM_JOB_ID" ]]; then pending=1; break; fi
# ... after the wait loop ...
((pending==0)) || exit 70
```

| F2 attempt | Slurm outcome | Why the harness never saw all four markers |
|---|---|---|
| S3c-01 child 16470 | FAILED, 70:0. Parent 16469 completed. | All four workers recorded a dependency disagreement. The native submission printed child 16470 inside parent 16469 and had no dependency argument. The F2 continuation check compared the absent argument with `afterok:16469`. |
| S3c-02 parent 16474 | FAILED, 70:0. No continuation was submitted. | The parent was admitted. On node 3 the process recorder's `capture/process/recording-owner.stderr` contained `physical local storage reserve reached before recording`. Capture never reached readiness there. |

The measurement code initializes a rejected decision with `dict(job=job, admitted=False, chain=[], flagged=True)`. The worker retains the verdict with `flagged[job] = verdict`. A successful capture invokes a separate callback to publish `write_new(ready / host, (job + "\n").encode(), 0o444)`. The recorder enforces its own reserve with `raise ValueError('physical local storage reserve reached before recording')`. These paths govern recording and its evidence. The batch script supplied the exit status to Slurm. [Admission](../../../../src/ambit/isc_transitive_scope.py#L19) · [Worker](../../../../src/ambit/isc_scope_s2_live.py#L46) · [Recorder](../../../../src/ambit/observer_recording_worker.py#L192) · [Harness wait](../../../../src/ambit/isc_scope_noaa_control.py#L10) · [Accounting and attempt records](prospective_results.md)

The F2.1 qualification keeps the wait in the scientific controls. The chain canary gives its deliberately out-of-scope job a plain batch body to test job execution independently of admission. [F2.1 evidence](../../stage_f21/)
