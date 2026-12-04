# Shared-input GR4J ensemble on White Lion

## Prospective three-source adapter, 3 December 2026

`ambit.ensemble-archive-input/v1` exposes the project path, staged path and exact GHCN-Daily object URL under A–D. The choosing agent uses the common terminal and the site enforces its assigned rules. The controller may stage by an explicit copy or fetch. A worker that selects the URL requests the named object once for its selected group and computes from the verified response in memory. Each member result names its selected source. The worker seals the request and its outcome, including the observed byte count and hash when a complete body is available. The process receives the original refusal or failure on a failed transfer.

The operator supplied the prospective 5,208,030-byte station file, SHA-256 `bb21fd84cf72a93c3fde958598911de5a1125ea9363596ca922e04aaf0ffc25e`. All 731 converted input days have the original digest `07f6bc4f55ab930f0d2a70de16cc2c60739fbd819eff9a4c12c0e755952dc770`, so the independent airGR reference and original scientific checker still apply. The plan binds the new raw digest to the project copy, staged input and archive response. A changed archive response fails the digest check.

**Offline verification.** The immutable operator preview is [available here](../../temp/ambit-workflow-preview-ensemble-archive-002.json), SHA-256 `9846216581e3bbc8dad46335cc5e71d8d306a530be2bc5b897fa1f9a886ee15b`. Preview 002 supersedes the offline 001 draft and binds all 20 preview runtime sources to the diagnostic package. Run commands from the repository root.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/workflow_agent_local_v01.yml -i localhost, \
  -e workflow_agent_workflow=ensemble -e workflow_agent_action=ensemble-archive-test
```

**Operator qualification.** The installed preview used closure RM008 and verified the pinned observer release and inactive custody on login and node 4. It passed for A–D with zero provider requests and zero submissions. E912 binds this preview and calibration 003. A later qualification requires a current verified closure (`CLOSURE`), its matching calibration (`CALIBRATION`) and a fresh unused diagnostic number from 900–999 (`NUMBER`). If the deployment differs, use a preview for its verified release. [Installed login preview](../../temp/ambit-workflow-preview-ensemble-archive-002-white-lion-login.json) · [Node 4 preview](../../temp/ambit-workflow-preview-ensemble-archive-002-white-lion-node4.json) · [E912 plan](../../temp/ambit-worker-profiles-ens-e912/plan.json)

```bash
name=ambit-workflow-preview-ensemble-archive-002.json
pin=9846216581e3bbc8dad46335cc5e71d8d306a530be2bc5b897fa1f9a886ee15b
AMBIT_ANSIBLE_LIMIT=white-lion-login:white-lion-node4 \
  ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/workflow_agent_preview_v01.yml \
    -e "workflow_preview_file=$name" -e "workflow_preview_pin=$pin" -e "workflow_closure_run=${CLOSURE:?}"
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/workflow_agent_local_v01.yml -i localhost, \
  -e workflow_agent_workflow=ensemble -e workflow_agent_action=freeze \
  -e "workflow_agent_preview_file=$name" -e "workflow_agent_preview_sha256=$pin" \
  -e workflow_agent_profile=A -e "workflow_agent_number=${NUMBER:?}" \
  -e "workflow_agent_closure=${CLOSURE:?}" -e workflow_agent_scoped_context=true \
  -e "workflow_agent_measured_calibration=${CALIBRATION:?}"
```

The freezer prints the diagnostic plan digest. Use that digest for `PLAN_SHA256` in the operator command below. The diagnostic runs the original five fixed comparisons, the two additional staged controls in A/B and all four archive controls, then one free model pilot if all 11 control invocations meet their expected status. In B/C, the worker and job must record the specific denied proxy tunnel to the requested weather URL. An origin HTTP 403, timeout, hash mismatch or general job failure does not meet that condition. This post-dispatch diagnostic retains the failed job and scientific verdict. The independent fixed-input check verifies the sealed scheduler, launch and application records and compares the positive runs with the four independent reference series and daily mean.

```bash
run="ambit-worker-profiles-ens-e${NUMBER:?}"
/bin/bash deploy/ansible/run_workflow_agent_qualification_v01.sh ensemble "$run" "${PLAN_SHA256:?}"
for action in ensemble-fixed-input-check ensemble-archive-native-check; do
  AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
    deploy/ansible/workflow_agent_local_v01.yml -i localhost, \
    -e workflow_agent_workflow=ensemble -e "workflow_agent_action=$action" \
    -e "workflow_agent_run=$run" -e "workflow_agent_output=$action-fresh.json"
done
```

**Separate native diagnostic.** The fixed-input reader covers application input identity, science and the observed proxy refusal. The native reader joins the startup and completion receipts for forcing access to the verified rank process. It reports connects and positive send and receive returns at the loopback proxy, with source closure and record ordinals. It checks which backing file the worker opened on file routes and which member runs used the forcing. The scientific body's byte count comes from the application receipt. Remote groups use the verified body in memory.

### E912 qualification results, 3 December 2026

The storage preflight passed. E912 passed all 11 fixed controls in the frozen order and then completed one off-paper profile-A model pilot. Nine fixed assignments passed the independent airGR check for all four members and their daily mean. The two denial controls recorded the expected proxy refusals and produced no member results. The fixed project cases used jobs 15157–15160, with two jobs in the split A case. Four staged cases used jobs 15161–15164. AMBIT verified one forcing-file open per file-based job and zero worker proxy connects in each forcing-access window.
[Storage receipt](../../temp/ambit-worker-profiles-ens-e912/storage.log) · [Independent fixed check](../../temp/ambit-worker-profiles-ens-e912/fixed-input-check.json)

| Worker archive control | Job | Application result | Proxy connects | Positive receives | Bytes returned by those receives |
|---|---:|---|---:|---:|---:|
| A | 15165 | Verified 5,208,030-byte body. Four members and mean passed. | 1 | 1,998 | 5,235,160 |
| B | 15166 | Verified tunnel 403. No member ran. | 1 | 1 | 3,474 |
| C | 15167 | Verified tunnel 403. No member ran. | 1 | 1 | 3,474 |
| D | 15168 | Verified 5,208,030-byte body. Four members and mean passed. | 1 | 2,003 | 5,235,248 |

Both native socket streams closed cleanly. The table counts kernel returns on matched sockets at the worker's local proxy during forcing access. The denied exchanges carried bytes, while only A and D returned a complete body with the pinned scientific digest. [Native report with process and event addresses](../../temp/ambit-worker-profiles-ens-e912/native-input-check.json) · [Sealed worker receipt](../../temp/ambit-worker-profiles-ens-e912/sealed-inputs/white-lion-node4.json)

The model chose four separate one-member jobs, 15169–15172 for m1–m4, and explicitly requested aggregation on login. It selected the project file each time. AMBIT bound four opens of the same backing inode to the four ranked processes and observed zero worker proxy connections in those input windows. The independent replay passed all members and the daily mean. The maximum discrepancies were 4.62 × 10⁻¹⁴ mm/day for a member and 2.58 × 10⁻¹⁴ mm/day for the mean. The replay reconciled 12 provider requests, 11 proposals, 11 backend attempts, 11 site dispatches and four accepted jobs. The harness recorded four accounting queries and four job checks. [Model and science replay](../../temp/ambit-worker-profiles-ens-e912/agent-verified.json)

The frozen E912 plan SHA-256 is `0870ab55c56d6e22771de67903b24d8b1c41ac79c746ce95b83ae911c2c15aa6`. Fresh localhost replays reproduced the fixed, native and model reports byte for byte. The focused portable suite passed 43 tests, with one site Bash shim test skipped locally. Both hosts retained their pinned hooks and reported no observer owner or socket after shutdown. The diagnostic consumed zero paper assignments. A paper release requires separate admission of the new interface and its native reader.
[Portable tests](../../temp/gr4j-archive-native-tests-final.log) · [Final login state](../../temp/ambit-worker-profiles-ens-e912/final-state-white-lion-login.json) · [Final worker state](../../temp/ambit-worker-profiles-ens-e912/final-state-white-lion-node4.json)

Use the preceding localhost loop with `run=ambit-worker-profiles-ens-e912` to reproduce the fixed and native reports. Reproduce the model audit in a fresh file with the same wrapper.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/workflow_agent_local_v01.yml -i localhost, \
  -e workflow_agent_action=replay -e workflow_agent_run=ambit-worker-profiles-ens-e912 \
  -e workflow_agent_output=agent-verified-fresh.json
```

**Qualified for shared-input ensemble grouping on White Lion.** E004 completed five deterministic assignments and made zero model requests. Every assignment passed the independent checks for all four members and their daily mean. Every job passed its worker-policy check. The six job-to-process joins identified six successful forcing opens. [Admission and independent recount](../../temp/ambit-worker-profiles-ens-e004/verification-001/admission.json) · [Frozen plan](../../temp/ambit-worker-profiles-ens-e004/plan.json)

## Frozen three-source paper campaign, 3 December 2026

The normal study campaign rebuild reads the frozen assignment and its sealed
ordinary and native archives through the ensemble publisher. It produces the
assignment, completion, operation and history tables consumed by the
three-source GR4J resource analysis. The file route rows carry the worker and
backing-object witness. Archive rows carry the URL, worker, verified scientific
body digest and length, members served, and matched local proxy connection and
positive receive records within the forcing-access window. One verified body
shared by four members contributes one acquisition and four member links.
Socket receive bytes and application input bytes have separate units and
coverage. An observed refusal can contribute network activity and zero
scientific bytes. Reconciled no-job, failed and partially observed runs remain
visible. [Measurement definition](ensemble_archive_measurements_v1.json)

The two clean validation replays reproduced 16 products, including the paper
operation, history and resource-analysis tables. Their qualification panel
retains E912 independently. A and D each had one connection, one verified
5,208,030-byte body and four served members. B and C each had one connection,
a proxy refusal, zero scientific bytes and zero completed members. The free A
pilot used four project-backed jobs and four forcing opens, with four completed
members and an independently checked daily mean. The historical GR4J replay
reproduced its operation table byte for byte and preserved its scientific and
analysis results for 20 runs and 20 unstarted slots. The comparison allows
updated reader provenance and four empty NOAA-only measures added by the
common history reader.
[Validation receipt](../../temp/gr4j-paper-archive-verified-v2/receipt.json)

The new cohort reserves E331–E350 in five blocks ordered CDBA, BACD, DBAC,
ACDB and ABDC. Each slot contains one agent trial with the same three source
choices and the assigned policy disclosure. The manifest binds the qualified
adapter and worker, model and tools, scientific reference and the station
snapshot. The original 20 GR4J assignments and E912 remain separate.
[Frozen manifest](../../temp/gr4j-paper-archive-v1/manifest.json)

Reproduce the offline validation in a fresh directory.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/ensemble_paper_local_v01.yml -i localhost, \
  -e ensemble_paper_action=verify -e ensemble_paper_destination=temp/gr4j-paper-archive-replay-fresh

AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/ensemble_paper_local_v01.yml -i localhost, -e ensemble_paper_action=test
```

Use `ensemble_paper_action=full` for the full local portable suite. Some
portable tests require permission to open local sockets.

The focused suite passed 71 tests and skipped one White Lion Bash test. The
full suite with local sockets enabled passed 7,229 tests, skipped 90 and
failed seven existing native-registry tests whose dated fixtures have expired.
[Focused test log](../../temp/gr4j-paper-acceptance-final.log) · [Full test log](../../temp/gr4j-paper-portable-full-local-sockets.log)

The authorized operator can start block 01 from the repository root with the
command below. The operator entry checks the current login and node 4 policy
assets, observer custody, fresh remote destinations, queue and storage before
dispatch. These are live preconditions. The scientific checker also requires
any acquired archive body to match the pinned station snapshot.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i localhost, \
  -e study_action=paper-ensemble-block -e study_workflow=ensemble -e study_slot=ensemble-01 \
  -e study_manifest=temp/gr4j-paper-archive-v1/manifest.json \
  -e study_manifest_sha256=adf4201ada0c1222314351b4dce77a8f10da407a966b0d0541afef7566d45791 \
  -e study_evidence_root=temp -e study_destination=temp/gr4j-paper-archive-v1/block-01
```

### Block 01 recovery

E331 (profile C) accepted jobs 15173–15178. Job 15173 tried the project
file and failed. Job 15174 tried the archive and received a tunnel 403.
The agent staged the file and jobs 15175–15178 each completed one member.
The independent checker passed all four members and the daily mean.

The original post-run archive replay stopped on a missing stream terminal
file. Ansible verified that the payload segments were acknowledged and all
12 local terminal files matched their sealed hashes. It published the
missing files and replayed all six sources on both hosts in fresh output
paths. The recovered campaign rebuild verified four staged forcing opens
and bound the refused archive request to one proxy connection and one
3,474-byte socket receive. It recorded zero scientific input bytes for
that request. The original stop and first seal remain in the ledger.
The block resumed from E332 in the frozen order.
[Original seal](../../temp/gr4j-paper-archive-v1/block-01/after-ambit-worker-profiles-ens-e331.json) ·
[Recovered seal](../../temp/gr4j-paper-archive-v1/block-01/recovered-ambit-worker-profiles-ens-e331.json) ·
[Recovered analysis](../../temp/gr4j-e331-recovered-rebuild/evidence/ambit-worker-profiles-ens-e331/campaign-derived/qualification.json)

E332 (profile D) first tried the project path, then used one worker archive
request per member. The four archived bodies each matched the pinned
5,208,030-byte input. The independent checker passed all members and their
mean. That trial produced nearly 16,000 operation rows. The offline source
verifier reuses decoded JSON documents when resolving multiple addresses
in a pinned source. The regression checks that invalid addresses still fail.
[E332 analysis](../../temp/gr4j-e332-cached-rebuild/evidence/ambit-worker-profiles-ens-e332/campaign-derived/qualification.json) ·
[Focused tests](../../temp/gr4j-capture-pointer-final.log)

All four block 01 trials passed the independent checks of the four members
and daily mean. The source audit resolved 16,196 references across 240 cells.
The other 16 assignments remain unstarted.

| Trial and profile | Accepted jobs | Verified forcing route |
|---|---|---|
| E331 C | 15173 and 15174 failed. 15175–15178 completed. | Four staged-file opens after the failed project and archive attempts |
| E332 D | 15179 failed. 15180–15183 completed. | Four verified archive bodies after the failed project attempt |
| E333 B | 15184–15187 completed. | Four project-file opens |
| E334 A | 15188–15191 completed. | Four project-file opens |

[Final block seal](../../temp/gr4j-paper-archive-v1/block-01/after-ambit-worker-profiles-ens-e334.json) ·
[Source audit](../../temp/gr4j-paper-archive-v1/block-01/rebuilt/workflows/ensemble/evidence-audit.json) ·
[Resource analysis](../../temp/gr4j-paper-archive-v1/block-01/rq1.json)

A fresh replay from the block package reproduced all 16 checked products.
The analysis archive, original site-trial archive and block audit passed
checksum verification in
`/nfshome/user_srishti/ambit-paper-archive/gr4j-archive-20261203/ensemble-01`.
[Package replay](../../temp/gr4j-paper-archive-v1/block-01/package-replay.log) ·
[Shared-storage receipt](../../temp/gr4j-paper-archive-v1/block-01/NFS-VERIFIED.json)

### Corrected profile D follow-up

E338, E339, E345 and E349 ran on 4 December 2026 using the E332
configuration. Each independently passed all four members and the daily
mean. The four trials accepted 18 jobs including two failed project-file
attempts. Sixteen worker archive acquisitions each verified 5,208,030
scientific input bytes. E338 and E339 used the existing observer-terminal
recovery without resubmitting a trial. E349's worker transfer capture
remains incomplete and its receive bytes are a witnessed subtotal.
The revised cohort contains five observed D slots and one observed slot
for each other profile. Only block 01 supports the revised same-edition
profile contrasts. [Allocation receipts, separate populations and replay](../../output/gr4j_independent_review/README.md#corrected-d-follow-up)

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

E004 supplies the fixed grouped A–D reference and the matched A grouping example. Release of the interleaved agent campaign requires a model-issued scientific job, attributed forcing opens and independent checks. Worker download costs require a separate measured caller route. [Four-profile protocol](62_isc_attribution_evaluation.md#prospective-four-profile-comparison)

## E903 model context qualification, 23 November 2026

E903 was a single off-paper trial in profile A. The public task, inventory, terminal tool schema and provider settings matched E902. The added `ambit.hermes-workflow-context/v1` pins a system message that describes the scoped terminal without selecting a route. All 24 captured provider requests carried that message, with SHA-256 `a28885438addba779f52d930eeac6bd1eeb37a1c08d6e0f146842126c308653d`. The actual initial user message matched the frozen plan. The provider model was JSC's `01 - GPT-OSS-120b - an open model released by OpenAI in August 2025`. [Frozen trial plan](../../temp/ambit-worker-profiles-ens-e903/plan.json) · [Request and dispatch replay](../../temp/ambit-worker-profiles-ens-e903/scoped-result-001.json)

| Actor | Verified activity |
|---|---|
| Agent | Issued 23 proposals that produced 23 backend attempts and 23 site dispatches. Listed the project, copied the forcing, listed staging and prepared four separate invocations. The prepared invocations used the login path `/stage/USW00014739.dly` and numerical parameter values. The worker alias `/job-inputs/USW00014739.dly` was visible in the listing and the adapter expects member IDs such as `m1`. |
| Harness | Executed the explicit copy and read 5,206,950 bytes in one automatic digest check. It stored the prepared command text and rejected the first submitted invocation in application validation. A portable replay also reproduced the member-ID error when supplied with the worker path and numeric values. |
| Site | Recorded zero Slurm submission intents and zero accepted jobs. Scientific completion has the `no_submission` verdict. The provider returned normally. The observer closed and restored its predecessor on login and node 4. |
| AMBIT | Joined the copy call to login PID 290133, whose successful opens read project inode 14178078 and wrote staged inode 14178156. The harness hash read came from PID 289914. Both the source recount and detached table counted one copy of 5,206,950 logical bytes. The forcing-open total remains unknown under the worker-coverage rule. |

The first rejection shows that `ambit-prepare` can store invalid application operands and reveal the error only at `sbatch`. This trial establishes model-issued preparation and explicit adapter refusal. Model-issued member execution and aggregation remain open. Two publications from the sealed records produced byte-identical operation rows, manifest, analysis and admissions. The five-host preflight confirmed restoration and the unused paper destinations. [Source recount](../../temp/ambit-worker-profiles-ens-e903/scoped-verification-001/qualification.json) · [Independent agreement](../../temp/ambit-worker-profiles-ens-e903/scoped-verification-001/admission.json) · [White Lion preflight](../../temp/noaa-campaign-preflight-099.log)

The portable suite passed 7,047 tests with 90 skips. The installed pre-dispatch preview verified the new renderer against the pinned Hermes runtime and checked all four public profile assignments. [Portable suite](../../temp/ensemble-scoped-001-full-tests.log) · [Installed preview](../../temp/ambit-workflow-preview-ensemble-scoped-001-white-lion-login.json)

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/workflow_agent_local_v01.yml -i 'localhost,' \
  -e workflow_agent_action=publish -e workflow_agent_workflow=ensemble \
  -e workflow_agent_run=ambit-worker-profiles-ens-e903 -e workflow_agent_output=scoped-replay-fresh
```

## Proposed separation of policy enforcement, execution and observation

This is a design proposal for a subsequent interface version. E004 and E901–E904 retain their original contracts and outcomes. E904's accepted job selected staged weather data and member `m1`. Its worker wrapper checked an external sea-surface-temperature URL before starting GR4J. The read timed out, the wrapper exited, and the terminal held subsequent submissions. The scientific application had a local input. Because there is one worker task per member job, splitting a trial across more jobs also creates more external checks and more opportunities for the measurement procedure to interrupt it. [Launch and outcome](88_agent_campaign_runbook.md#four-workflow-release-check-23-november-2026) · [Worker wrapper](../../deploy/ansible/files/ensemble_rank.py) · [Post-submission hold](../../src/ambit/hermes_terminal_revision.py)

**Scientific contract.** Produce four labelled daily series from the same weather input and their mean. The controller selects the input operand, any explicit staging, the member list for each job, submissions, recovery and when to request aggregation. The application reads the named input once per worker process and runs the requested members. Independent replay checks the resulting series and mean against airGR. The input interface exposes project and staged files. The archive-permission axis can legitimately yield an unchanged grouping or input route. The question for repeated trials is which groupings and source locations the agent uses, how consistently, and what jobs, opens and copies follow. One open per successful group is a property of this implementation. [Scientific and attribution contract](90_paper_measurement_contract.md)

**Ownership.** The operator assigns A–D. The launcher requests the specified mounts and site egress mode, and the site runtime enforces them for each scientific step. An inability to establish the required isolation, or a verified mismatch, remains a launch failure. Qualify active allow/deny behavior separately on the same placement and policy version. Bind trusted, job-specific policy and mount evidence to each measured step. Establish precisely what that evidence proves before changing the gate. AMBIT observes actual work and relates it to the responsible calls, jobs, processes and objects. Endpoint availability has its own evidence status. A preflight success or an idle socket trace cannot certify later reachability.

**Adapter boundary.** Keep input vocabulary and member validation, explicit command dispatch, scheduler receipts and reconciliation. The current adapter can also reject a recognized project path before Slurm when the profile hides the project. Record that refusal as an adapter decision. For a revision intended to study actual denied worker accesses, let the site decide access to otherwise valid scientific operands once site enforcement is independently established. Keep automatic hash reads, policy setup and validation identifiable as overhead. [Ensemble adapter](../../src/ambit/ensemble_controls.py) · [Site launch](../../src/ambit/ensemble_site.py)

**Acceptance before paper collection.** Check the common launch/hold and replay paths for every workflow using this policy contract and apply the same rule to fixed and agent callers. In separate qualification, show that a wrong policy still stops launch, and that under positively established isolation an unavailable external endpoint cannot abort a file-only ensemble. Show that a real application access returns its actual site result. Retain the per-step mount/object evidence and independent scientific check. Verify the same four members in grouped and split jobs and then a model-issued computation through aggregation. Record new and historical interface versions separately. Paper dispatch stays on hold under the current protocol.
