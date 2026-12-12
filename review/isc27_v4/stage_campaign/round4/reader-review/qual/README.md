# Round 4 reader qualification

Run from the repository root after the correction is ready:

```sh
qual=review/isc27_v4/stage_campaign/round4/reader-review/qual
PYTHONDONTWRITEBYTECODE=1 /opt/homebrew/bin/python3.11 "$qual/run.py" > "$qual/run.log" 2>&1
```

The command runs the accepted offline driver once, using the current reader and the local frozen captures. The driver validates the 25-case witness scores and the ten S3c continuation judgments. The wrapper compares each case with the accepted strict-reader result, records source hashes, and compares each projected Q3 view row with the retained strict-admission projections. It writes the resulting regression.json, q3-rows.json, q3-differences.json, source-pins.json and run.log here. An interrupted or failed run can leave partial files; use the exit status and the number of cases in the log. [Accepted driver](../../../outcome_freeze/regression.py) · [Per-case baseline](../../../round1/tree_reader/historical-regression.json)

## Q3 expectations to review

- The accepted main table has 160 AMBIT judgments across all questions, with 130 correct, zero wrong and 30 unknown. Only S3 and S4 have historical Q3 witness units. Each of five S3 continuations remains unknown under strict admission. Each S4 case separates the call that downloaded the file from the call that submitted the allocation. There are 15 main Q3 units across five views. [Historical projection](../../../scorer_v4/compare.py)
- The ten S3c cases remain separate. The independent witness names the parent call as the continuation creator; strict AMBIT reports unknown in all ten. The adapter also checks the unique submission binding and the retained PID, stdout and restart handoff in 16496→16497. The five primary views and three baseline extensions are compared separately. [S3c projection](../../../scorer_v5_review/s3c.py)
- The older scenario-acceptance test expects five *correct* AMBIT S3 Q3 answers from its historical scenario scorer. It is a different estimand and release from the strict campaign replay. The 135/0/25 result likewise predates the accepted strict rule. [Earlier acceptance test](../../../../../../tests/ambit/test_isc_scope_acceptance.py) · [Strict release](../../../strict_admission/REVIEW.md)
- Positive F2.4 in-job submissions 16712, 16742 and 16746 and the negative adopted-SSH and external-launch controls are separate admission checks. The scenario and S3c adapters project call inventories through their existing allocations field. A change to a public-project-only Q3 path can leave every historical row identical. A passing historical check alone cannot qualify that path. [F2.4 qualification](../../../strict_admission/qualify.py) · [Negative controls](../../../../../../tests/ambit/test_campaign_submission_guard.py)
