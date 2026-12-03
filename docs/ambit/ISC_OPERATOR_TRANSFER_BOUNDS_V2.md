# NOAA proxy transfer answers v2

Use this revision for the question of how many proxy connections carried at least one
positive send or receive in a rank's worker lifetime. The question uses the same
successful-exec-to-verified-kernel-exit window and 176 eligible NOAA ranks. The
[version 2 contract](isc_operator_questions_v2.json) has SHA-256
`768850bc281ec8ff9ba4579631f2c9cc7b8766926bbc830792785731d948471d`.
The [v1 release and independent audit](ISC_OPERATOR_QUESTIONS_RELEASE.md) retain the
original scores and evidence. Both revisions use the corrected 80-assignment edition.

## Results

| Evidence available | V1 exact answers | V2 exact answers | V2 result |
|---|---:|---:|---|
| Ordinary records | 0/176 | 0/176 | Connect inventory is unavailable |
| Full AMBIT | 162/176 | 176/176 | 89 counts of one and 87 counts of zero |
| Transfer withheld, connect retained | 0/176 | 87/176 | 87 exact zeros and 89 intervals from zero to one |

The native transfer source still has complete coverage for **162 of 176** lifetimes.
Of the 14 with partial transfer coverage, eight have a complete empty connect
inventory. Each of the other six has one eligible connection with a matched
positive transfer. These facts determine the count in all 14 cases. The reader
exports capture coverage separately from exactness. It preserves six affected
assignments with incomplete capture.

The lower bound counts distinct eligible connect records with matched positive
sends or receives. A complete connect inventory supplies the upper bound.
Complete transfer observations tighten it to the lower bound. A missing or partial
connect inventory leaves the upper bound unknown. Each record remains traceable
to the worker, boot, cgroup, network namespace, pinned stream and record ordinal.
The join covers the named loopback proxy and its calibrated listener redirection.
It excludes another process or lifetime and counts repeated sends on the same
connection once. Refused proxy tunnels can exchange data. The quantity measures
neither bytes nor scientifically validated acquisition.

The shared scalar and policy consumers use the same rule. Across 20 assigned
NOAA trials, the executable-lifetime total is exact for all 20, including the
reconciled no-worker closure. The application-start window still lacks exact
totals for RM208, RM210 and RM215. Their respective bounds are `[10, null]`,
`[14, null]` and `[3, null]`, because the start marker is missing for some ranks.
The corrected contrast reader still applies the historical comparability gate.
For example, Block 01 D→C now has the exact signed value +8 for executable-lifetime
transfer-bearing connections. Block 02 D→C retains both arm values and remains
unsigned under the historical gate.

No counterexample was found in the other five operator questions. Their eligible
and inapplicable rows, answers and evidence compare equal with v1. In particular,
placement and reissue already preserve independent witnesses, covered file
windows already support exact no-open answers, the standalone connect count
requires an inventory, and the independent acquisition check survives removing
the network source. These questions retain their scoring rules.

## Files and verification

- [Paired operator reader](../../src/ambit/study_operator_questions.py), [native window reader](../../src/ambit/study_history_noaa.py), [socket join](../../src/ambit/noaa_oisst_worker_profile_replay.py), and [shared bounds](../../src/ambit/study_proxy_transfer.py).
- [History publication](../../src/ambit/study_history.py), [history mapping](../../src/ambit/study_history_mapping.py), [resource scalars](../../src/ambit/study_resource_measurements.py), and [contrast aggregation](../../src/ambit/attributed_analysis.py).
- [Policy consumer](../../src/ambit/study_policy_evidence.py), [study entry point](../../src/ambit/study_campaign.py), [operator play](../../deploy/ansible/isc_operator_questions_local_v01.yml), and [policy play](../../deploy/ansible/isc_policy_evidence_local_v01.yml).
- [Regressions](../../tests/ambit/test_study_operator_questions.py) cover the two-connect interval, exact count with complete transfers, zero connects with transfers withheld, saturated partial coverage, repeated sends, incomplete connects, process and lifetime exclusion, listener redirection, and contrast bounds.

[Rank answers](../../temp/isc-operator-questions-bounds-v2/paired-answers.json) ·
[Paper table](../../temp/isc-operator-questions-bounds-v2/paper-table.md) ·
[Trial measures and contrasts](../../temp/isc-operator-questions-bounds-v2/transfer-measurements.json) ·
[Receipt with exact reader digests](../../temp/isc-operator-questions-bounds-v2/receipt.json)

## Reproduce the release

Run from the repository root with a fresh output directory.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, \
  -e operator_action=replay -e operator_revision=v2 \
  -e operator_release=temp/isc-propagation-corrected-release/manifest.json \
  -e operator_pin=700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a \
  -e operator_output=temp/isc-operator-questions-bounds-v2

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, -e operator_action=test
~~~

For a new history-only replay, `src.ambit.study_history --proxy-transfer-revision v2`
selects the same bounded native projections. The original operator command still
selects v1 when `operator_revision` is omitted.

The corresponding policy export takes the corrected transfer product explicitly.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_policy_evidence_local_v01.yml -i localhost, \
  -e policy_action=replay \
  -e policy_release=temp/isc-propagation-corrected-release/manifest.json \
  -e policy_release_sha256=700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a \
  -e policy_transfer_measurement=temp/isc-operator-questions-bounds-v2/transfer-measurements.json \
  -e policy_transfer_sha256=a84dfbc4efae0b00ed5e4d467bacc018b23bd6237b65b96a10b2736018c00d3b \
  -e policy_output=temp/isc-policy-evidence-transfer-bounds-v2
~~~

The five added regressions failed before implementation. The final focused run passed 40 tests,
including both revisions and the policy consumer. Two fresh v2 replays produced identical data
products and receipts. The main reader SHA-256 is
`909b069469ca0d9f7dd9eb9dc0835306e6c73dcb99c4d903567c978096f0f645`.
The receipt SHA-256 is `2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294`.
[Focused tests](../../temp/isc-operator-questions-v2-checks/focused-final.log) ·
[Canonical replay](../../temp/isc-operator-questions-v2-checks/bounds-v2.log) ·
[Repeat replay](../../temp/isc-operator-questions-v2-checks/bounds-v2-repeat.log) ·
[Policy replay](../../temp/isc-operator-questions-v2-checks/policy-final.log)

## Prompt 3B independent verification

Prompt 4 should use [the verified operator release](../../temp/isc-operator-questions-3b-verified).
Its receipt SHA-256 is `2a9078c0e3f6ce7fe134d60f3073b087d13958c55caa935cacc5f5fb21f24294`.
The [acceptance receipt](../../temp/isc-operator-questions-3b-acceptance/acceptance.json) has SHA-256
`1f7ef5a80855bf872cb2c58aba742993a46a2fb209b874c7187bfc24ee779365`.
It binds both fresh replays, the tested Prompt 3A revision and the independent verification products.

| Canonical product | SHA-256 |
|---|---|
| [Paired answers](../../temp/isc-operator-questions-3b-verified/paired-answers.json) | `cb2d9ba7b4eedb5840045dcc4d1a623339bfbd584fc417963ad5db0783535a8a` |
| [Summary](../../temp/isc-operator-questions-3b-verified/summary.json) | `27ea0ccf984feb840c31cc3f68a440f2aedcfa540372cffa4d36748baa6c7183` |
| [Fixed controls](../../temp/isc-operator-questions-3b-verified/fixed-controls.json) | `71e03b8caf35c068688a56da96224791feb3c5d77d7974e66fdbda45e8dec69c` |
| [Paper table](../../temp/isc-operator-questions-3b-acceptance/paper-table.md) | `135393373e91b097edb0cd9d911fbb419e854b7a5995db03ac40b3ce887f11e1` |
| [Transfer measurements](../../temp/isc-operator-questions-3b-verified/transfer-measurements.json) | `a84dfbc4efae0b00ed5e4d467bacc018b23bd6237b65b96a10b2736018c00d3b` |

The verifier checks the campaign, contract, reader and product digests before comparing
answers. It rereads the sealed socket streams and validates the host, boot, rank root,
exec and exit. It reconstructs the worker connect inventory and joins positive transfers
by process, cgroup, socket cookie, network namespace and event time. The independent join
does not invoke the analysis scorer. The renderer runs on verified machine-readable data
and reproduces the paper table byte for byte.
[Native witness ledger](../../temp/isc-operator-questions-3b-acceptance/noaa-native-audit.json)

| NOAA trial | Jobs and ranks with incomplete transfer capture | Exact full answer per rank |
|---|---|---:|
| RM203 | 14967 ranks 4 and 5 | 1 |
| RM207 | 14971 ranks 6 and 7 | 1 |
| RM208 | 14972 ranks 0 and 1 and 14973 ranks 0 and 1 | 0 |
| RM211 | 14977 ranks 4 and 5 | 0 |
| RM214 | 14979 ranks 2 and 3 | 1 |
| RM218 | 14984 ranks 4 and 5 | 0 |

Each rank with a count of one has one eligible connection and a retained positive transfer
on that connection. Each rank with a count of zero has a complete empty connect inventory.
Strict transfer capture remains complete for 162/176 ranks. The missing native operations
leave transfer event and byte totals outside the exact connection-count result.
[All 14 rank records](../../temp/isc-operator-questions-3b-acceptance/formerly-unresolved.json)

The v1/v2 comparison accounts for 101 changed answers. Fourteen full-evidence answers
and 87 transfer-withheld answers change from unresolved to exact. The ordinary answers
retain their original status. All 176 transfer rows now expose explicit bounds and coverage
in each mode. The other five questions retain their 2,193 rows byte for byte at the
decoded row level. [Per-answer differences](../../temp/isc-operator-questions-3b-acceptance/v1-v2-differences.json)

The verification retains all 80 assigned trials, including T301–T320, 15 closures with
no accepted job and 10 failed scientific verdicts. It verifies 687 placements from
ordinary records, 261 same-obligation links against the corrected ordinary and full retry
ledgers, and 260/263 file answers with 218 positive witnesses and 42 covered absences.
The independent NOAA checker validates 88/176 rank/date answers, comprising 40 archive
inputs and 48 staged or project inputs. The separate PETSc pair verifies 16/16 seed-file
inode identities for jobs 14839 and 14840.
[Cross-check results](../../temp/isc-operator-questions-3b-acceptance/acceptance.json)

Use fresh output destinations to repeat the acceptance procedure.

~~~bash
for edition in 3b-verified-fresh 3b-repeat-fresh; do
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, \
    -e operator_action=replay -e operator_revision=v2 \
    -e operator_release=temp/isc-propagation-corrected-release/manifest.json \
    -e operator_pin=700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a \
    -e "operator_output=temp/isc-operator-questions-$edition" || exit
done
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, \
  -e operator_action=verify \
  -e operator_left=temp/isc-operator-questions-3b-verified-fresh \
  -e operator_right=temp/isc-operator-questions-3b-repeat-fresh \
  -e operator_output=temp/isc-operator-questions-3b-acceptance-fresh
~~~

The [focused replay test log](../../temp/isc-operator-questions-3b-checks/focused.log)
records 40 passed tests. The [independent verification log](../../temp/isc-operator-questions-3b-checks/verify.log)
records the native and non-network cross-checks. The full portable suite runs through the controller
wrapper with local loopback fixtures enabled.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_policy_evidence_local_v01.yml -i localhost, -e policy_action=suite
~~~

The [full portable suite](../../temp/isc-operator-questions-3b-checks/suite.log) passed
7,171 tests with 90 skips and zero failures. The focused suite had 40 passes with zero
skips and failures. All replay and verification commands ran on the local FlexCluster controller.

## Independent review for the Prompt 4 handoff

Two further offline replays of the 80 assignments reproduced all six canonical files byte for byte. The independent raw-stream verifier reproduced its four audit products, and the 40 focused tests passed. A separate recount checked the 80 trial-level values (20 NOAA assignments × two windows × two evidence modes) and all 96 block or pooled profile contrasts against their underlying rank and trial rows. The downstream policy replay also reproduced its four published files.

Eight ranks in three NOAA assignments have no archived science-start marker. For each of these ranks, the independently verified worker executable lifetime has a complete inventory of **zero** connections to the study proxy. Hence, even if the worker entered the scientific stage, it could contribute zero such connections during that stage. For the other 168 ranks, the scientific window lies within the same process lifetime and its witnessed connections are a subset of the lifetime inventory. The connections carrying data already attributed inside recorded scientific windows total **10 for RM208, 14 for RM210, and 3 for RM215**. These also exhaust the respective executable-lifetime totals. The eight missing markers therefore cannot increase those counts. The v2 science-start field continues to report its original partial observation. A figure that uses this additional inference must identify the enclosing window and retain the missing-marker status. [Trial and rank records](../../temp/isc-operator-questions-3b-verified/transfer-measurements.json) · [Independent inventory](../../temp/isc-operator-questions-3b-acceptance/noaa-native-audit.json)

To check the missing ranks against the independently reconstructed connect inventory, run from the repository root.

~~~bash
python3.11 - <<'PY'
import hashlib
import json
from pathlib import Path

def load_pinned(name, pin):
    raw = Path("temp", name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == pin
    return json.loads(raw)

trial_rows = load_pinned("isc-operator-questions-3b-verified/transfer-measurements.json",
                         "a84dfbc4efae0b00ed5e4d467bacc018b23bd6237b65b96a10b2736018c00d3b")
audit = load_pinned("isc-operator-questions-3b-acceptance/noaa-native-audit.json",
                    "914f5d9b9b1a68a6b907c3ce15746b872d4a72515f5221bdcf8f0af5a7e84d60")
inventory = {(r["trial"], r["unit"]): r for r in audit["rows"]}
for trial, measures in trial_rows["measurements"]["full"].items():
    inner = measures["worker_exit_proxy_connects_with_transfer"]
    outer = measures["worker_image_proxy_connects_with_transfer"]
    if inner["total"] is not None:
        continue
    missing = [k for k, row in inner["rank_answers"].items() if row["window"] is None]
    for key in missing:
        job, rank = key.split("/")
        assert outer["rank_answers"][key]["source_coverage"]["connect"] == "complete"
        assert inventory[trial, f"{job}/0/{rank}"]["connects"] == []
    assert inner["subtotal"] == outer["total"]
    print(trial, len(missing), inner["subtotal"], outer["total"])
PY
~~~
