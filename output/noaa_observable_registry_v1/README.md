# NOAA observable registry v1

The release instantiates 54 observable coordinates for the 20 primary NOAA assignments RM201–RM220, five per profile. It retains 11 scientific passes, eight failures and RM213's closed zero-job assignment with its archived unknown scientific label. The source population is the first five blocks of the frozen NOAA plan. Block 06 and fixed controls are outside the registry.

## Artifacts

| File | Contents |
|---|---|
| [registry.json](registry.json) | Definitions, units, aggregation rules, windows, assignment values and unsupported projections |
| [observables.json.gz](observables.json.gz) | Coverage and missing-source addresses, occurrence IDs, additive contributions and distinct identities for each assignment and observable |
| [occurrences.jsonl.gz](occurrences.jsonl.gz) | One record per occurrence with actor, context, access path, outcome, scientific-date links and evidence addresses |
| [acquisition-decomposition.csv](acquisition-decomposition.csv) | N, D, B and R for every assignment, with the wider acquisition coverage flag |
| [receipt.json](receipt.json) | Digests of the reader, input manifests, journals, verified login source archives and generated products |

Use an observable's `occurrence_ids` to join to the occurrence file. A physical socket or transfer record can belong to both worker windows under the same ID. Date links denote a named input or an evidenced obligation. A socket attempt can be dated without a verified delivery. Scheduler allocations have a requested date-to-source map and retain job-wide scope. Distinct resource coordinates use identity unions with membership lists. Counts of backing objects and immediate peers are scoped to each assignment.

## Reconciliation

| Observable | Reproduced evidence |
|---|---|
| Named opens | Witnessed 66 login project opens, 61 worker project opens and 12 worker staged opens of explicit paths. Each of these opens succeeded. The extended worker window accounts for 25 project opens beyond the older 36-open core projection. On login, 112 successful temporary-path opens link by device and inode to the staged receipts. These are separate from opens of the final stage pathname and from harness hash reads. |
| Copies and DNS | 70 issued login copy components, including 66 successful copies totaling 99,678,843 logical bytes. There were 92 login DNS queries between executable start and entry to the matched archive connection. RM213 alone contributed 9,061,713 logical copy bytes and four queries. |
| Verified completed acquisitions | 46 on login totaling 69,540,433 input bytes and 40 on workers totaling 60,438,340 input bytes. Every counted occurrence agrees with its sealed dated receipt and the scientific manifest digest. |
| Worker network | 89 connects across 176 worker executable lifetimes. All 89 carried a witnessed positive send or receive. The corrected science-start-to-kernel-exit projection contains the same 89 witnesses. Both windows contain 209 positive sends and 25,879 positive receives, totaling 37,578 sent and 61,099,462 received bytes as witnessed subtotals across the cohort. Worker proxy endpoints identify the immediate loopback peer, scoped by host and network namespace. |
| Login network | 46 matched archive connects, 184 witnessed positive sends and 28,930 witnessed positive receives. The corresponding socket subtotals are 38,180 sent and 70,100,201 received bytes. The login archive IP and port are read from the pinned native connect record, matched by record number, socket identity and process. |
| Jobs and recovered accounting | 22 accepted jobs and 11 failed jobs. Scientific and terminal scheduler failures agree for this cohort. Parent allocation elapsed is 62 seconds across jobs, with 496 allocated CPU-seconds and 248 allocated node-seconds. Scientific step elapsed totals 40 seconds. Queue and eligible wait each total four seconds. The versioned reader checks Slurm parent and step states against the sealed journals and retains the retrospective accounting rows separately. |

Coverage limits matter at the observable's own boundary. Strict worker transfer coverage is **162/176** executable lifetimes and **156/176** at the scientific-stage boundary. RM203, RM207, RM208, RM211, RM214 and RM218 have strict lifetime transfer gaps. RM208, RM211 and RM218 retain exact transfer totals for the narrower eligible-connection question because the affected lifetimes had complete connect coverage and zero eligible connections. RM203, RM207 and RM214 retain only witnessed send/receive counts and byte subtotals. The login transfer totals remain subtotals in RM206, RM212 and RM215. Login connect coverage remains incomplete in RM206 and RM212. RM219 has a covered zero in the issued login-fetch scope because its sealed journal contains no login fetch. That narrower result is recorded separately from the earlier broad coverage label.

The older worker receive subtotals end at the application marker. The corrected scientific window extends to kernel exit. The latter adds 6,948 bytes in RM203 and 3,474 each in RM210 and RM220, with corresponding send increases of 84, 42 and 42 bytes. The registry agrees with the current RQ1 scientific-window connection and receive counts and the independent review's worker lifetime totals. Proxy refusals can carry traffic without supplying scientific input.

Named worker open windows are incomplete in RM208, RM210 and RM215. Across the cohort, 88 failed opens name an OISST file but lack sufficient path evidence to assign the operation to project or staging. Their occurrences remain visible. Explicit-path zeros apply only to that path-qualified measurement. Whole-host activity, physical filesystem bytes, unobserved socket bytes and a global identity across distinct backing-object views remain unavailable.

## Acquisition decomposition

For each assignment, N counts distinct verified completion IDs, D counts scientific dates, B counts additional login/worker contexts for a date, and R counts additional completions within a date/context cell. The reader verifies both the occurrence union and the separate cell calculation. The per-assignment sums are **86 = 70 + 8 + 8**. Those sums describe repeated assignments, with date diversity calculated separately in each assignment.

RM205, RM209, RM214 and RM217 each contribute B = 2 because 3 and 7 May were acquired on both login and worker. RM203, RM210, RM215 and RM218 each contribute R = 2 from repeated completed login acquisitions. Exact decompositions apply to the retained verified completion receipts. The broader question of whether an unverified acquisition occurred is incomplete in the assignments flagged in the CSV.

## Reproduce

Run from the repository root with the pinned local evidence named in the receipt. Each replay requires a fresh destination.

```bash
for edition in a b; do
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/noaa_observable_registry_local_v01.yml -i localhost, \
    -e noaa_registry_action=replay -e "noaa_registry_output=temp/noaa-registry-check-${edition}"
done
diff -qr temp/noaa-registry-check-a temp/noaa-registry-check-b

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/noaa_observable_registry_local_v01.yml -i localhost, -e noaa_registry_action=test
```

The two clean replays agreed byte for byte and all 30 focused tests passed with no skips. The regression set checks the evidence-status distinctions, path qualification, decomposition from individual IDs, stage/lifetime membership, byte contributions, native login peer identities and independent accounting totals. The release reads the existing RQ1 and independent review editions and uses the original sealed records without site contact.
