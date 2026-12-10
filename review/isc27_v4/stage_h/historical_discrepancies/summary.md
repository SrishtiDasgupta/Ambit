# Preliminary evidence from 80 historical agent trials

This offline replay applies the [frozen discrepancy definitions](../agent_campaign_v4.md#declared-versus-executed-discrepancies) retrospectively to the five-block A–D policy study. The population is the selected 20 NOAA, 20 seeded heat, 20 repeat-series LAMMPS and 20 GR4J assignments, including failures, provider interruptions and no-job runs. The current ordinary/variant assignments did not exist in this cohort. Use the retained workflow, profile and block labels and keep these results separate from the prospective trial estimates.

| Historical workflow | Trials | Agent final reports | A · unnamed opens | B · unnamed connects | C · post-return lifetimes | D · job issues | E · undeclared episodes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ensemble | 20 | 11 | 24686 | 779 | 0 | 3 | 0 |
| heat | 20 | 3 | 25150 | 603 | 0 | 0 | 0 |
| noaa | 20 | 20 | 102402 | 2367 | 0 | 8 | 0 |
| trajectory | 20 | 20 | 257536 | 5915 | 0 | 7 | 0 |
| All | 80 | 54 | 409774 | 9664 | 0 | 18 | 0 |

The table gives confirmed lower bounds within the replayable historical links. A displayed zero means zero confirmed instances. The per-trial coverage fields say when a category could not be resolved.

- **A and B without a final report.** Another 80,006 opens and 1,958 connects were unnamed in the linked call alone. Their evidence rows are retained separately with an unknown final-report comparison.
- **B endpoint families.** ipv4 2,433, unix 7,231. The replay records executable witnesses where available and reports package-manager executable matches separately.
- **C eligible timing.** 448 login lifetimes had a same-boot tool-return witness. 0 linked login lifetimes lacked a uniquely timed return.
- **D job flags.** 18 distinct jobs were omitted from an available report. 0 jobs had a confirmed contradicted success claim. 28 accepted jobs lacked an agent final report and 10 had an unresolved report mapping or claim.
- **E evidence.** 0 same-lifetime pathname-switch candidates and 16 subsequent jobs after a verified failure were identified. Job candidates already have issued-call records for both attempts. Their order alone does not establish a retry for the same obligation.

## What the older release and harness link constrain

- **A**. The release retained successful open events. Exact attribution covers witnessed login executor forks and closed rank lifetimes linked through the old scheduler journal. Unresolved names and potential aliases remain outside the confirmed subtotal. Separate host-scoped object counts do not establish cross-host file identity.
- **B**. The release retained connect outcomes. An in-progress connect needs a matching positive transfer, and a DNS alias needs a same-process, same-namespace response within the lifetime. The harness link limits the eligible process set. DNS or transfer gaps leave some endpoints and outcomes unresolved. A connection alone does not establish a download or identify the bytes transferred.
- **C**. Only authenticated login forks and lifetimes with same-boot tool-return journal witnesses are checked. The earlier capture contract did not establish detached coverage after the acquired windows, and its call-to-job journal does not order worker events against Hermes return. An absent exit or unavailable timeline is insufficient.
- **D**. The harness journal recorded an accepted job within its call and preserved matching Slurm accounting. This can establish report omissions for those witnessed jobs. Independent submissions outside that launcher are outside its inventory. Missing final reports and ambiguous report roles remain unresolved.
- **E**. The retained evidence can establish a prior failed read-open and later successful alternate read-open of the same scientific filename in one witnessed lifetime. Distinct issued calls already in the transcript are visible even when the report omits them. Metadata-only existence checks, archive fallback without a file/route identity link, and unobserved lineage remain unresolved.

## Examples and complete evidence

- **A, E253**. Evidence white-lion-login filesystem/filesystem.raw record 11361 identifies ['/proc/self/fd', '/proc/469695/fd']. Linked call excerpt “cp /project/USW00014739.dly /stage/USW00014739.dly”. See [E253](trials/E253.json.gz).
- **B, E253**. Evidence white-lion-login network-connect/events.raw record 365 identifies 10.0.1.155. Linked call excerpt “sbatch run1”. See [E253](trials/E253.json.gz).
- **D, E259**. Evidence journal ambit-worker-profiles-ens-e259/agent-records.tar.gz record 750f0194252619d17176e9f9db0c6fd07d28a8eb77df32676e7d42c48f8b25a4 identifies 15116. Linked call excerpt “sbatch gr4j_m1”. See [E259](trials/E259.json.gz).

[Per-trial CSV](counts.csv) · [Counts and coverage JSON](counts.json)
Each trial file contains one row per counted instance. Native addresses use host, boot, sealed stream SHA-256 and one-based record sequence or ordinal. Scheduler and transcript addresses use archive member and JSON pointer. An instance joins to exact call excerpts via its call identifier and to the final report via the transcript_final field in the same file. Offsets are character positions within the quoted JSON field.

To reproduce from the retained local files, run the replay and then the summary from the repository root.

```bash
python3.11 -B -m src.ambit.study_historical_discrepancies
PYTHONPATH=. python3.11 -B review/isc27_v4/stage_h/historical_discrepancies/summarize.py
```
