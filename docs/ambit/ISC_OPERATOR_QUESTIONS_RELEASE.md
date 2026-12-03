# ISC paired operator answers v1

The [v2 transfer-bounds correction](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md) supersedes this page's
NOAA positive-transfer scores. The other five questions retain their v1 results.

This offline release evaluates six questions across the original 80 assignments.
The [question contract](isc_operator_questions_v1.json) fixes eligibility, observation windows,
evidence masks and scoring. Its SHA-256 is
`d8eae725f8814bfd8da446252f652cf39bc2e4bf2a98ccba1493d91b5ebb776a`.
The input is the [corrected 80-assignment release](ISC_PROPAGATION_CORRECTED_RELEASE.md).
The reader keeps 1,739 eligible and 691 inapplicable rows across the question-specific populations.

- [Paired answers and per-unit evidence](../../temp/isc-operator-questions-canonical-v01/paired-answers.json)
- [Paper table with units, denominators and distinct assignments](../../temp/isc-operator-questions-canonical-v01/paper-table.md)
- [Machine-readable summary](../../temp/isc-operator-questions-canonical-v01/summary.json)
- [Separate fixed controls](../../temp/isc-operator-questions-canonical-v01/fixed-controls.json)
- [Receipt and product digests](../../temp/isc-operator-questions-canonical-v01/receipt.json)

## Results and evidence limits

**Independent verification, 30 November 2026.** A fresh offline replay reproduced all five release files byte for byte, and all 32 focused tests passed. The NOAA positive-transfer row needs a scoring correction before use in the paper. The stored records already determine the answer for more ranks than v1 reports. [Verification and reproduction](#independent-check-of-the-noaa-transfer-answer)

| Question | NOAA | PETSc heat | LAMMPS | GR4J |
|---|---|---|---|---|
| Rank placement | 176/176 agree | 120/120 agree | 336/336 agree | 55/55 agree |
| Same-obligation reissue supported by ordinary and full | 208 submission and 24 job obligation links | 4 job/solve links | 2 job/obligation links | 12 job/member and 11 aggregation/mean links |
| Named rank/file operation newly resolved by full evidence | 75/78 in 11 trials | 88/88 in 7 trials | 42/42 in 20 trials | 55/55 in 16 trials |

The rank placement result reads ordinary site-launch and accounting records and
compares their hosts with the authenticated SPANK entries. All 687 rank placements remain
resolved when SPANK is withheld. This tests placement only. The retained
cgroup-and-lifetime comparison matched 48/48 recovery and 80/80 total LAMMPS
application launches when given equivalent verified rank roots. That comparison
did not evaluate these resource questions. [Comparator scope](65_retained_noaa_lammps_operator_audit_20261121.md#what-the-local-replay-established)

The reissue reader reruns matching from the ordinary journal and the full
scientific-job basis, checking the ordinary result against the corrected
source-removal product. All 261 matched obligation links agree. They become
unresolved when prior result visibility is withheld. The unit counts multiple
dates or members separately within a reissue. For example, NOAA's 208 submission
links are 26 later attempts over eight dated obligations each. LAMMPS T315
retains the reissued histogram obligation across the intervening producer.

The file question matches a declared operand and access mode to rank-owned
occurrences and gives the process and mount/device/inode. The three non-NOAA
scopes use the admitted workload process interval. For NOAA, the independent
scientific-start-to-kernel-exit readback adds **25** positive answers missed by the
successful-science occurrence projection. For example, failed job 14965 still
has an attributable rank-0 project open for 1 May. An input open leaves science
success as a separate question. Covered scopes also establish **42** negative
answers for the named successful-open question: 32 PETSc ranks, six GR4J
forcing reads, two LAMMPS histogram reads and two NOAA ranks. GR4J E269 job
15143 has one staged forcing open for the job serving four members. The reader
counts the occurrence once. The three unresolved NOAA cases are RM215's 14980
rank 3 and 14981 ranks 3 and 5. Their archived application-start markers are
absent. The successful-exec network window still applies to those ranks.
Withholding worker file occurrences and their coverage removes all 260
resolved backing-open answers.

NOAA has **176/176** exact rank-lifetime connect answers, with **89** connects.
Version 1 scored the transfer question as resolved in **162/176** lifetimes with
full evidence and **0/176** with the transfer stream withheld. The first figure
counts lifetimes with complete transfer capture. The independent check below
shows where both scores undercount the answers the retained evidence supports. The ordinary
checker independently validates 88 rank/date results with reported source,
including **40** archive acquisitions and **48** staged or project inputs.
These 88 answers survive network removal. The other 88 rank/date cases remain
eligible and unresolved under the independent acquisition check. Payload on a proxy
socket can belong to a denial. The acquisition answer binds a reported input
source to a checked date and digest.

The fixed PETSc control separately scores ordinary jobs 14839 and 14840
correct in both modes. Ordinary evidence leaves all 16 rank-to-seed inode
answers unresolved. Full evidence matches all 16 against the independent
fixed object receipts. Withholding file observations loses those 16 answers
while both job answers survive. The independent oracle identifies inodes
for its fixed inputs. It does not score full process or mount identities.
The separate fixed NOAA RF006 and LAMMPS T001 panels include staged worker
science-connect and in-run intermediate-open negatives. GR4J E004 checks
fixed grouping and forcing counts. Historical comparisons score changes in
support, with no accuracy rate inferred from full AMBIT.

## Independent check of the NOAA transfer answer

The operator asks how many of a rank's proxy connections carried **any** positive send or receive during the worker process's lifetime. The complete connect record supplies an upper bound. The distinct connections with a witnessed positive transfer supply a lower bound. When the bounds coincide, the answer is exact even if further send or receive events could be missing.

In eight of the fourteen lifetimes v1 labels unresolved, there were zero proxy connections. In each of the remaining six there was exactly one connection, and that same socket had a recorded positive transfer. Across the full population the bounds meet for **176/176** lifetimes, with **89** connections carrying a positive transfer. When transfer records are withheld, the retained connect source alone still establishes **87** zero answers. The remaining 89 lifetimes each have one connection and need additional evidence of a transfer. The six assignments still have incomplete transfer streams. The bound establishes neither total bytes nor the number of send and receive operations, and a proxy refusal can exchange data.

The independent audit checked the identities and time windows of all 89 connect records and their matched positive send/receive witnesses against the sealed binary streams. It also checked all 687 ordinary rank placements against the archived launcher and scheduler records, all 88 resolved NOAA source/date reports, the 25 additional NOAA file witnesses and all 16 fixed PETSc seed inodes. Across the four workflows, the 260 supported file answers comprise 218 positive cases and 42 covered cases with no successful open of the named file. Each positive answer identifies at least one witnessed open.

To reproduce the bound from the versioned per-rank answers, run from the repository root.

~~~bash
python3.11 - <<'PY'
import hashlib
import json
from collections import Counter
from pathlib import Path

path = Path("temp/isc-operator-questions-canonical-v01/paired-answers.json")
raw = path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "518537c00a41368f8f11fb2703a68fdf0d6317d5ca455d5b5237cd972544953f"
rows = {(r["trial"], r["unit"], r["question"]): r["answers"]
        for r in json.loads(raw)["rows"] if r["eligible"] and r["question"].startswith("proxy_")}
counts = Counter()
for (trial, unit, question), answers in rows.items():
    if question != "proxy_positive_transfer":
        continue
    connects = rows[trial, unit, "proxy_connect"]["full"]
    transfers = answers["full"]
    key = lambda op: (op["network_namespace_inode"], op["socket_cookie"], op["connection_record"])
    upper = {key(op) for op in connects["operations"]}
    lower = {key(op) for op in transfers["operations"] if any(t["bytes"] > 0 for t in op["transfer_records"])}
    assert connects["coverage"] == "complete"
    assert connects["value"] == answers["withheld"]["retained_connect_count"] == len(upper)
    assert lower <= upper
    counts["full_exact"] += lower == upper
    counts["withheld_exact_from_zero_connects"] += len(upper) == 0
    counts["positive_connections"] += len(lower)
print(dict(counts))
PY
~~~

## Reproduce every row and table cell

From the repository root, use a fresh destination.

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, \
  -e operator_action=replay \
  -e operator_release=temp/isc-propagation-corrected-release/manifest.json \
  -e operator_pin=700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a \
  -e operator_output=temp/isc-operator-questions-fresh

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_operator_questions_local_v01.yml -i localhost, -e operator_action=test
~~~

The focused FlexCluster run passed 32 tests, including the sealed 80-assignment replay,
the shared-open case, wrong-object scoring and source removal. Two fresh offline replays
produced identical tables and receipts. The receipt SHA-256 is
`92317bd2d0433e62ed424aedb1173e35c5dba2a7280d5b39d33c510a15d5d8ab`.
[Focused test log](../../temp/isc-operator-question-checks/tests-release.log) ·
[Replay log](../../temp/isc-operator-question-checks/replay-canonical.log) ·
[Repeat replay log](../../temp/isc-operator-question-checks/replay-repeat.log)
