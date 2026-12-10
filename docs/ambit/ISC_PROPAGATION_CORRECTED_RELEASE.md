# Corrected ISC propagation release

**Superseded for natural v4 call attribution.** The historical propagation and trajectory products describe their original cohort. Use the campaign’s performer-based analysis for new trials. The call ownership audit identified eight historical job-output reads where a job reference was credited as the performer. [Natural v4 review freeze](../../review/isc27_v4/stage_campaign/summary.md) · [Call ownership audit](../../review/isc27_v4/stage_h/call_owner_audit/README.md)

This edition recounts the 80 original assignments in blocks 01–05 from sealed records. It retains five assignments per profile and 20 per workflow, with the same assignment IDs, order, plan hashes, and scientific outcomes. All 15 pre-submission closures remain in the denominator. The original propagation publication is preserved as the comparison edition.

Use the [canonical corrected manifest](../../temp/isc-propagation-corrected-release/manifest.json) for subsequent analysis. Its SHA-256 is `700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a`. It pins the four input editions, normalized product hashes, reader and test hashes, commands, and skip reasons.

## Historical executions and offline replays

| Population or correction | What happened |
|---|---|
| NOAA blocks 01–05, RM201–RM220 | Original agent assignments. The corrected reader recovered executable-lifetime coverage from sealed evidence. The supplemental block 06, RM221–RM224, used fresh agents and remains outside the 80. RF913 and RF914 were fixed controls. |
| PETSc heat blocks 01–05, SH201–SH220 | Original agent assignments. The file-source and iteration review reread sealed records. |
| Combined-observer LAMMPS blocks 01–05, T301–T320 | These were fresh agent executions when the combined observer series was collected. They form the primary LAMMPS cohort. The earlier T251–T270 series is separate. T310's archive recovery and job-join corrections reread its original evidence. T995 was a fresh profile C repeat and remains outside the denominator. |
| GR4J blocks 01–05, E251–E270 | Original agent assignments. The independent member and forcing checks and the E257 correction reread the same sealed records. |

The outcomes remain 55 scientific passes, ten trials with failed scientific results, and 15 trials with no accepted job. The last group comprises RM213, ten heat assignments, and four GR4J assignments. The original science label for RM213 is `unknown`, alongside its verified zero-job disposition. NOAA RM208 and RM210 retain unresolved effective-policy verification. [Assignment and exclusion reconciliation](../../temp/isc-propagation-corrected-v2-verify/reconciliation.json)

## What changed

The two corrected runs match byte for byte in all 13 normalized output products. Nine of those files also match the original publication byte for byte. Semantic comparison accounts for the four files that changed.

- **Assignments and matched-unit transitions.** E257's checked mean now has call 26 as its verified originating attempt. The two paired mean rows involving E257 carry that identity. In 15 other trials, the existing mean writer is retained and the summary address moves into the explicit publication proof. This evidence-address change also appears in 19 paired mean rows.
- **Attempts and links.** The 337 attempt records retain their original outcomes. Sixteen creation records and one reuse record carry explicit publication fields. E257 adds two links, one for creation and one for reuse. Fifteen existing creation links gain sealed publication proof. Call 32 remains a recorded refusal. The acceptance reader checks that an earlier unresolved write leaves the origin unresolved.
- **Conclusions preserved.** Scientific verdicts, accepted-job counts, worker forcing opens, ranked and other resource counts, policy contrasts, and retry totals retain their published values.

[Semantic comparison and accepted witnesses](../../temp/isc-propagation-corrected-v2-verify/acceptance.json)

## Coverage ledger

The ledger contains 2,195 claim-by-assignment rows. Each row carries the scope, expected and covered units, witnessed subtotal, scientific verdict, first missing evidence, and pinned source addresses. Window-specific gaps retain their rank or host keys. Missing values distinguish absent work, failed science, inapplicability, partial evidence and unresolved ownership. Exact zeros are recorded only for the declared measurement window and population.

GR4J mean publication is a login claim with one row per assignment. It is distinct from successful forcing opens by workers. For host network coverage, the expected inventory comprises 340 captures for each of the three observation channels. Of those host-channel records, 26 have an unresolved source limit, in agreement with the sealed diagnosis.

The PETSc iteration exception spans **three assignments and four accepted failed jobs**. SH208 has jobs 14994 and 14995, SH209 has 14997, and SH214 has 15000. Each direct attempt failed in `MPI_File_open` for `/shared-project/seed.petsc` before publishing `solver.json`. The accepted-job iteration totals are unresolved. Each assignment's later staged solve supplies ten witnessed iterations separately.

[Claim-by-assignment coverage ledger](../../temp/isc-propagation-corrected-v2-verify/coverage-ledger.json) · [Source diagnosis](ISC_PROPAGATION_RESULTS_V1.md#follow-up-gap-audit-and-e257-correction)

## Replay and acceptance

From the repository root, run the local FlexCluster wrapper. All actions in this release read local sealed evidence and submit no Slurm jobs. Fresh output directories are required.

```bash
for side in a b; do
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/isc_propagation_local_v01.yml -i localhost, \
    -e propagation_action=replay -e "propagation_output=temp/isc-propagation-corrected-v2-${side}"
done

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_propagation_local_v01.yml -i localhost, \
  -e propagation_action=verify -e propagation_output=temp/isc-propagation-corrected-v2-verify \
  -e propagation_replay_left=temp/isc-propagation-corrected-v2-a/result \
  -e propagation_replay_right=temp/isc-propagation-corrected-v2-b/result \
  -e propagation_receipt_sha256=755444a817638f4dc0a2fc0a49f32da880138e589cb0d004b337cd35c45a8391 \
  -e propagation_previous=temp/isc-propagation-release-a/result \
  -e propagation_previous_sha256=d72bad444630cbd8fa4c885082ee6b22d7fb4d09cb11319f2679f1e25ae7b1c6 \
  -e propagation_baseline=temp/isc-propagation-baseline-001
```

The `focused` and `suite` actions run the focused and full portable test selections. Each action publishes its Python version, source revision and exact invocation. The `finalize` action publishes the accepted manifest after the replays, verification, and both test actions pass their revision checks.

The focused run passed 43 tests. The full portable run passed 7,148 with 90
skips. The manifest lists each skip reason, and the full log preserves the
original entries. [Focused tests](../../temp/isc-propagation-corrected-v2-focused/tests.log) · [Full portable tests](../../temp/isc-propagation-corrected-v2-suite/tests.log) · [Finalization receipt](../../temp/isc-propagation-corrected-release/execution.json)
