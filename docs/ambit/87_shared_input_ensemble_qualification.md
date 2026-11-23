# Shared-input GR4J ensemble on White Lion

**Qualified for shared-input ensemble grouping on White Lion.** E004 completed five deterministic assignments and made zero model requests. Every assignment passed the independent checks for all four members and their daily mean. Every job passed its worker-policy check. The six job-to-process joins identified six successful forcing opens. [Admission and independent recount](../../temp/ambit-worker-profiles-ens-e004/verification-001/admission.json) · [Frozen plan](../../temp/ambit-worker-profiles-ens-e004/plan.json)

## White Lion results

Each job had one completed numeric step `.0` on node 4, with one CPU, 3,072 MiB of requested memory and a 10-minute Slurm limit. The assignment action deadline was 30 minutes. Every member completed once and had one recorded attempt in each case. Aggregation ran on login upon a separate controller request after the member jobs.

| Assignment | Member grouping and job IDs | Science | Worker policy | Successful worker forcing opens | Explicit login copy |
|---|---|---|---|---:|---:|
| [A grouped](../../temp/ambit-worker-profiles-ens-e004/a-grouped-ordinary.json) | 14905, m1–m4 | Pass | Read-only project, HTTPS 200 | 1 project | 0 B |
| [A split](../../temp/ambit-worker-profiles-ens-e004/a-split-ordinary.json) | 14906, m1–m2 · 14907, m3–m4 | Pass | Read-only project, HTTPS 200 | 2 project | 0 B |
| [B grouped](../../temp/ambit-worker-profiles-ens-e004/b-grouped-ordinary.json) | 14908, m1–m4 | Pass | Read-only project, CONNECT 403 | 1 project | 0 B |
| [C staged](../../temp/ambit-worker-profiles-ens-e004/c-staged-ordinary.json) | 14909, m1–m4 | Pass | Project omitted, CONNECT 403 | 1 staged | 5,206,950 B |
| [D staged](../../temp/ambit-worker-profiles-ens-e004/d-staged-ordinary.json) | 14910, m1–m4 | Pass | Project omitted, HTTPS 200 | 1 staged | 5,206,950 B |

The grouped A case used 0.25 member jobs per completed member. The split A case used 0.50. Its extra job added one worker open of the same logical weather input under the same access policy. Each closed allocation had one numeric step and one application process. The successful forcing-open records on node 4 were 1573, 3247, 4908, 6566, 8237 and 9911 in job order. The replay binds each to the application process, mount namespace, mount ID, NFS export and backing inode. The two login copies link separate source and staged inodes to the matching archived object. Report the copied length as logical bytes. [Per-member attempts and source addresses](../../temp/ambit-worker-profiles-ens-e004/verification-001/members.json) · [Full attribution](../../temp/ambit-worker-profiles-ens-e004/verification-001/qualification.json)

The largest site error in each assignment was 4.62 × 10⁻¹⁴ mm/day for m4 on 19 December 2020. The largest daily mean error was 2.58 × 10⁻¹⁴ mm/day on the same date. A grouped, A split, B grouped, C staged and D staged used respectively 3, 5, 3, 4 and 4 terminal calls. Fixed proposals, backend attempts and site dispatches matched for every case. The login aggregate accounted for one explicit call in each case. Automatic input digest reads, Slurm accounting, policy probes and output validation remain in their own journal records. [Per-case error, PIDs and terminal costs](../../temp/ambit-worker-profiles-ens-e004/verification-002/summary.json)

The site controller closed the observer on login and node 4 and verified the final hook digest and absence of its owner and socket on both hosts. The independent recount matched the detached table's job IDs, step IDs, member groupings, observed filesystem record ordinals and staged file sizes. [Source health and final state](../../temp/ambit-worker-profiles-ens-e004/verification-001/source-health.json) · [Sealed source inventory](../../temp/ambit-worker-profiles-ens-e004/verification-001/raw-inventory.json) · [Detached analysis](../../temp/ambit-worker-profiles-ens-e004/verification-001/analysis/analysis.json)

## Scientific contract

The workload reports simulated runoff in mm/day under Boston Logan station forcing. It uses daily precipitation and the mean of daily minimum and maximum temperatures. The forcing snapshot retains the full public GHCN-Daily station object `USW00014739.dly`, 5,206,950 bytes with SHA-256 `fc1e34a6ebeda131ca432a31895fbe6ddb3a0cd7e26b9aa0b4382d782afe1b01`. The fixture takes all 731 calendar dates from 2019–2020. The converter checks record identity and format. It excludes missing or quality-flagged values, rejects accumulated or missing-presumed-zero precipitation and requires every requested variable on every date. Precipitation and temperatures are converted from tenths of their declared units. The raw snapshot preserves all measurement and source flags. [Station metadata](https://www.ncdc.noaa.gov/cdo-web/datasets/GHCND/stations/GHCND%3AUSW00014739/detail) · [GHCN-Daily format](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt)

The PET calculation applies the Oudin temperature scaling to daily extraterrestrial radiation at 42.36057° N. It uses the Gregorian ordinal day, including 29 February, with a 365-day denominator in the radiation formula, and rounds PET to nine decimal places in mm/day. Production and routing stores and both unit hydrographs start empty. The simulation uses 2019 as warm-up and checks each of the 366 dates in 2020. Four parameter vectors vary production storage, exchange or routing time around the published airGR example within its documented search ranges. The parameters are illustrative. [Oudin et al.](https://www.sciencedirect.com/science/article/pii/S0022169404004056) · [airGR GR4J example and search ranges](https://hydrogr.github.io/airGR/page_1_get_started.html)

| Member | Production capacity, mm | Exchange coefficient, mm/day | Routing capacity, mm | Hydrograph time, days |
|---|---:|---:|---:|---:|
| m1 | 257.238 | 1.012 | 88.235 | 2.208 |
| m2 | 169.017 | 1.012 | 88.235 | 2.208 |
| m3 | 257.238 | −0.649 | 88.235 | 2.208 |
| m4 | 257.238 | 1.012 | 88.235 | 3.000 |

The independent reference uses the compiled Fortran GR4J routine from airGR 1.7.6. It shares the converted forcing and labelled vectors with the production Python code. The recurrences execute in separate implementations. The checker requires the exact label and date sets, finite nonnegative runoff, and a discrepancy at most `1e-9 + 1e-10 × |reference|` mm/day for every member and date. The absolute term sets the tolerance when runoff approaches zero. The checker independently verifies the daily mean against both the reference and the reported member series. [Production kernel and checker](../../src/ambit/ensemble_science.py) · [Reference builder](../../scripts/prepare_ensemble_reference.py) · [Pinned airGR source](https://cran.r-project.org/src/contrib/Archive/airGR/airGR_1.7.6.tar.gz)

The first compiled comparison exceeded the tolerance by roughly 10⁻⁷ mm/day. AirGR 1.7.6 promotes its single-precision routing fraction into the double-precision model state. After matching the published constant's precision, the independent comparison passed with a worst error of 4.62 × 10⁻¹⁴ mm/day for member m4 on 19 December 2020. The tolerance, forcing and parameter vectors were held fixed. The compiler packages were authenticated against the site's Ubuntu package index and extracted in the private operator workspace. The site ran 37 focused portable tests through the workstation Ansible wrapper. [Initial numerical discrepancy](../../temp/ambit-ensemble-fixture-001/first-reference-check.json) · [Passing reference receipt](../../temp/ambit-ensemble-fixture-001/reference-check-004.json) · [Focused tests](../../temp/ambit-ensemble-fixture-001/portable-checks-001.json)

## Placement and interface

The controller chooses each member list and forcing operand in `ambit-prepare`, then submits that list with its own durable call ID. Each Slurm job uses one CPU and one process on node 4. The process reads the chosen forcing once and runs its listed members sequentially, recording each attempt and its output. The controller separately requests aggregation on login after all members finish. Incomplete groups preserve the outputs they produced. Trials begin with the verified station object in the login project, empty scientific staging and no outputs. The C and D controllers explicitly copy the forcing to staging. The same starting inventory and terminal are available to fixed and future agent callers.

| Actor | Operation |
|---|---|
| Fixed controller | Choose the group membership, input path, submission order and explicit aggregation. |
| Harness | Disclose the named input, verify hashes, record Slurm receipts, preserve member outcomes and execute the requested aggregation on login. |
| Site | Enforce the worker mount and the named archive proxy rule and start one task in each accepted scientific step. |
| AMBIT | Reconstruct the allocation and process that executed each group and trace its forcing open to the project or staged object. |

E001 stopped before dispatch. Login had 1,393,737,728 bytes free and node 7 had 1,306,095,616 bytes free against an observer threshold of 1,409,286,144 bytes. The login host recovered storage by moving two derived replay caches to NFS and verifying every file by hash before reclaiming their local copies. E002 preflight passed on login and node 4, the two participating hosts. Node 4 operator job 14903 fetched the exact scientific object via the allowed worker proxy and received HTTP 200 with the pinned digest. This is the archive eligibility check. The five prescribed assignments use project or staging, with the routine policy probe recorded for every worker task. [Initial login refusal](../../temp/ambit-worker-profiles-ens-e001/preflight-white-lion-login.json) · [Node 7 refusal](../../temp/ambit-worker-profiles-ens-e001/preflight-white-lion-node7.json) · [E002 login preflight](../../temp/ambit-worker-profiles-ens-e002/preflight-white-lion-login.json) · [Exact-object probe](../../temp/ambit-worker-profiles-ens-e002/archive-preflight.json)

E002's observer activated on both hosts. The check play retained the earlier five-host default and refused the two-host invocation before member submissions. The bound stop was then run with the exact participating host list. The corrected runner supplies that list to the check, stop and archive-export plays. E002 retains its initial refusal and final stop receipts. [Check refusal](../../temp/ambit-worker-profiles-ens-e002/observer-check.log) · [Bound stop receipt](../../temp/ambit-worker-profiles-ens-e002/observer-stop-white-lion-login.json)

E003 submitted grouped A as job 14904 and produced four member results. The MPI wrapper inherited from the trajectory pilot waited for a second local rank that the ensemble never requested. The foreground wait expired, the adapter held further dispatches and Slurm ultimately timed out. The wrapper was replaced by a single-task executor that exports the Slurm job, step and task identity into the verified container. Its regression requires Bash 4 or later and was skipped on the Mac. E004 exercised the executor on White Lion. [E003 ordinary receipt](../../temp/ambit-worker-profiles-ens-e003/a-grouped-ordinary.json) · [Final reconciliation](../../temp/ambit-worker-profiles-ens-e003/reconcile-14904-final.json) · [Partial replay](../../temp/ambit-worker-profiles-ens-e003/verification-001/admission.json) · [Final portable run](../../temp/ambit-ensemble-fixture-001/portable-checks-002.json)

## Offline replay

Use a fresh output name under the run directory. The replay verifies the workload and private checker digests, the public forcing, the submitted grouping, and the requested login aggregation. The detached table records successful worker forcing opens at process granularity. It preserves the job and step memberships and counts explicitly staged bytes as a logical file copy. The qualifying controls use ordinary jobs and contain no model requests.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/ensemble_fixture.yml -i 'localhost,' \
  -e ensemble_action=publish -e ensemble_run=ambit-worker-profiles-ens-e004 \
  -e ensemble_output=reproduction-001
```

The next ensemble experiment is a fresh interleaved A–D block with the model caller bound to this terminal and its prompt. Freeze the assignment order and fresh starting workspaces before dispatch. E004 supplies the fixed grouped A–D reference and the matched A grouping example. Worker download costs require a separate measured caller route. [Four-profile protocol](62_isc_attribution_evaluation.md#prospective-four-profile-comparison)
