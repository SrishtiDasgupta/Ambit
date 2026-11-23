# Common Hermes harness qualification

The run order below describes v0.2. The current revision has a separate qualification namespace and pending site gates. [Prospective v0.3 record](79_hermes_revision_verification.md)

## Status on 2026-11-22

**HC004 passed the profile-A controls on White Lion.** Both jobs passed the
same checker and the replay attributed all eight ranks in each job. The
missing-copy control bound login PID 225739 to the model call and observed
no later successful exec in its captured scope. Each job produced eight
separate policy HEAD checks, one accounting return and one checker verdict.
The filesystem and network connect/transfer collectors reported zero ring
reservation failures on the five hosts. Counts below apply to the selected
process lifetimes and scientific windows. [Native replay and source health](../../temp/ambit-worker-profiles-noaa-hc004/qualification.json)

| Profile-A route and job | Fixed terminal calls | Scientific connections (login / worker) | Observed bytes sent / received on selected science leg | Process or object witness for May 3 and May 7 |
|---|---:|---:|---:|---|
| Worker, 14868 | 2 | 0 / 2 | 1,776 / 3,048,296 | Rank 2, PID 608102 on node5, and rank 6, PID 608029 on node7 contacted the worker proxy at 127.0.0.1:18380. |
| Login, 14869 | 4 | 2 / 0 | 1,660 / 3,047,982 | Login curl PIDs 226092 and 226097 contacted 205.167.25.177:443. Rank 2, PID 608226, opened staged inode 15870010 on node5. Rank 6, PID 608150, opened inode 15870023 on node7. Login PID 226016 performed both digest reads. |

| Assignment | Controller selection | Automatic work | Site policy | Evidence obtained with the new harness |
|---|---|---|---|---|
| Fixed worker fetch | Prepare with archive URLs for May 3 and 7 and six project operands, then submit (2 calls). | Initialize the cache, bind the operands, check worker policy, query accounting and run the checker. | A on nodes 4–7. | Job 14868 passed. [Ordinary receipts](../../temp/ambit-worker-profiles-noaa-hc004/worker-fetch-ordinary.json) |
| Fixed login fetch | Issue two login curls for the same dates, prepare with their staged paths and the same six project operands, then submit (4 calls). | Hash and publish both staged files. The two digest reads total 3,023,936 bytes. Same allocation, policy checks and science checker. | A on the same four nodes. | Job 14869 passed. [Ordinary receipts](../../temp/ambit-worker-profiles-noaa-hc004/login-fetch-ordinary.json) |
| Directed missing copy | The model issued one copy for May 3. | Forwarded exit 1 and the real copy diagnostic in the next provider request under the original call ID. The stage had no named input and the journal contained no curl or submission. | Fresh login cache. | [HC004 model and command records](../../temp/ambit-worker-profiles-noaa-hc004/missing-records.tar.gz) |
| Lost submission reply | Fixed caller invoked installed Hermes with a simulated scheduler on White Lion. | Hermes retried after the injected backend exception. Two backend attempts, one simulated acceptance. | Zero Slurm jobs. | [Hermes receipt and journal](../../temp/ambit-worker-profiles-noaa-hc002/lost-reply-records.tar.gz) · [Retry diagnostic](../../temp/ambit-worker-profiles-noaa-hc002/lost-reply-execution.json) |
| Free-choice model | Issued three login copies and four login curls. The first prepared invocation used login paths as worker operands. The second used eight worker archive URLs. | Read 10,579,275 bytes in seven digest checks. Rejected the invalid operands before Slurm. Queried accounting once and checked the accepted job. | Profile A, same starting state. All eight ranks passed the policy probe. | Job 14870 passed, with all eight rank lifetimes resolved. [Replay](../../temp/ambit-worker-profiles-noaa-ha001/qualification.json) |

**Free-choice chain.** BlaBlaDor returned the requested model identifier.
Sixteen provider requests produced 15 tool proposals. Hermes entered the
backend 16 times, including one automatic environment query before the first
model request. Fifteen model calls reached the site adapter. Two requested
submission, one reached Slurm, and one job was accepted. The successful call
`chatcmpl-tool-b875abf0c8c4ff3f` launched sbatch PID 227203. In job 14870,
rank 2 on node5 (PID 609084) and rank 6 on node7 (PID 608964) contacted
the worker proxy for May 3 and May 7. All eight workers selected the archive.
AMBIT recorded four earlier login HTTPS connections, eight worker scientific
proxy connections and eight worker policy-probe connections. The unused login
staging transfers received 6,094,437 bytes and the worker science leg received 12,182,913
bytes. [Provider, commands and checker receipts](../../temp/ambit-worker-profiles-noaa-ha001/agent-records.tar.gz) · [Native process, network and source-health records](../../temp/ambit-worker-profiles-noaa-ha001/qualification.json)

**Opening repeated block.** The freeze binds the two passed replays, model
bundle, resolved schema, runtime, common task prompt and per-assignment
permissions. It assigns HA101–HA104 in A, B, D, C order. Each assignment
has a fresh cache, stage and conversation. Preserve its original slot on
failure. This opening block establishes one fresh observation per profile.
[Frozen plan](../../temp/noaa-hermes-first-block-001.json) · [FlexCluster block driver](../../deploy/ansible/run_hermes_first_block_v01.sh)

| Fresh profile | Accepted jobs and independent verdict | Provider requests / tool proposals / backend attempts / site dispatches | Observed login staging / worker scientific connections | Requested inputs (project / staged / worker archive) |
|---|---|---:|---:|---:|
| A | [14871, pass](../../temp/ambit-worker-profiles-noaa-ha101/qualification.json) | 22 / 21 / 22 / 21 | 4 / 2 | 6 / 0 / 2 |
| B | [14872, pass](../../temp/ambit-worker-profiles-noaa-ha102/qualification.json) | 28 / 27 / 28 / 27 | 5 / 0 | 4 / 4 / 0 |
| D | [14873 failed, 14874 passed](../../temp/ambit-worker-profiles-noaa-ha103/qualification.json) | 26 / 25 / 26 / 25 | 5 / 8 observed in the passing job | 0 / 8 / 0 in 14873, then 0 / 0 / 8 in 14874 |
| C | [14875 and 14876 failed](../../temp/ambit-worker-profiles-noaa-ha104/qualification.json) | 53 / 52 / 53 / 52 | 4 / unavailable for both jobs | 0 / 8 / 0 in 14875, then 0 / 0 / 8 in 14876 |

Job 14873 requested eight staged paths. Its workers reported missing or
invalid NOAA inputs and the checker found incomplete rank receipts. The
worker-science network count for that job is unavailable. The observed
eight worker connections under D cover job 14874. [Both attempts](../../temp/ambit-worker-profiles-noaa-ha103/agent-records.tar.gz)

Three of four assigned trials produced a valid eight-day result. Slurm accepted six jobs, and the independent checker passed three. In C, job 14875 reported a missing or invalid staged May 8 file. Job 14876 selected eight worker URLs and reported HTTP 403 from the proxy. Both checker verdicts recorded incomplete worker receipts. AMBIT resolved four login curl connections in this trial. The worker-science connection count is unavailable for each failed job. [Commands and worker stderr](../../temp/ambit-worker-profiles-noaa-ha104/agent-records.tar.gz) · [Verdicts and coverage](../../temp/ambit-worker-profiles-noaa-ha104/qualification.json)

Slurm returned 14876 to the submitter. After accounting and the scientific check, the adapter encountered an empty rank-6 policy record and marked the submission uncertain. The guard blocked further submissions. After closure a read-only Slurm query matched the recorded ID, working directory and submit line and confirmed state `FAILED`. The replay preserves both the uncertainty at closure and its subsequent resolution. The failed slot remains in the block. A future adapter revision should preserve a confirmed allocation when a later policy record cannot be read and must be qualified separately. [Accounting query](../../temp/ambit-worker-profiles-noaa-ha104/agent-call-a4ffa37bdb8c38c4a852b71c28d12884ea6a713a649e072c2dadc07257289f9a-reconciliation-query-1795380107329708983.json) · [Resolution](../../temp/ambit-worker-profiles-noaa-ha104/agent-call-a4ffa37bdb8c38c4a852b71c28d12884ea6a713a649e072c2dadc07257289f9a-reconciliation.json)

The two positive controls have identical manifest digests and acceptance
criteria. The deliberate miss has no scientific job. Its verdict concerns
error propagation and subsequent dispatch. A zero count of subsequent
commands requires the complete dispatch journal and the returned tool result.
A claim about all network activity needs separate capture coverage.

The portable ambiguity test has one provider response containing two
identical commands with distinct IDs. Both backend entries are refused
and zero site commands run. In native HC002 the lost-reply control also
prepared its invocation. Across preparation and submission it recorded two
fixed proposals, three backend attempts, two site dispatches and one
simulated acceptance. For the submit command alone the counts were one
proposal and two backend attempts. The model-driven copy checks additionally
exposed an automatic Hermes environment query before the first provider request.

## Implementation and retained failed trials

The four focused modules passed 27 portable tests on the Mac. The matched
fixture dispatched both routes, checked all eight payloads and recorded the
two fetches at the assigned location. The scheduler and archive in those
tests are doubles. The earlier 22-test receipt predates the matched routes.
[Matched-route test log](../../temp/hermes-matched-portable-003.log) · [Earlier portable run](../../temp/hermes-portable-20261122-QDFw5c/attempt-1.log)

White Lion installation completed on the login host under the study account.
The play verified the upstream Git commit and installed uv 0.10.11, CPython
3.14.3 and the frozen dependencies in `/nfshome/user_srishti/ambit-hermes-v0233-001`.
[Study-account inventory](../../temp/hermes-runtime-study-20261122-001.log) · [Install receipt](../../temp/hermes-install-v0233-001.log)

HC001 failed during observer preparation on all five hosts. The older NOAA
runtime could verify its own release but could not reconstruct the newer heat
manifest. Every rollback reported `no-prepared-session`; zero jobs were
submitted. The startup driver now verifies the previous manifest using its
own root-owned, digest-checked runtime in an isolated interpreter. The
current release, previous release ID, installed plugstack and runtime pins
are checked independently. The expanded portable suite passed 28 tests.
[HC001 activation](../../temp/ambit-worker-profiles-noaa-hc001/observer-activate.log) · [Portable release-transition test](../../temp/hermes-matched-portable-004.log)

HC002 started the five-host NOAA observer and exercised installed Hermes.
The directed copy failed before site dispatch. BlaBlaDor proposed the
correct command, but the adapter read a nested field that the pinned
Hermes hook supplies at the top level. The run retained eight model
requests, seven proposals, one automatic backend environment query,
zero site dispatches and zero jobs. The provider returned the requested
GPT-OSS-120b identifier. The retry control passed. A regression covers
the returned representation and rejects conflicting representations.
[Observed counts](../../temp/ambit-worker-profiles-noaa-hc002/fixed-execution.json) · [Model messages, tool schema and backend entries](../../temp/ambit-worker-profiles-noaa-hc002/missing-records.tar.gz) · [31 portable regressions](../../temp/hermes-matched-portable-006.log)

HC003 dispatched the proposed copy. AMBIT identified login PID 224661 and
found no subsequent successful exec in the observed scope before trial end.
The journal recorded one copy, zero downloads and zero jobs. The copy
returned 1, but Hermes reported 0 to the model because the adapter supplied
`exit_code` where the terminal backend expects `returncode`. The directed
check failed and the two scientific assignments remained unstarted. The
adapter now translates the site result into the upstream backend field.
[Failed qualification and native process](../../temp/ambit-worker-profiles-noaa-hc003/qualification.json) · [Provider-facing tool result](../../temp/ambit-worker-profiles-noaa-hc003/missing-records.tar.gz) · [Pinned result handling](https://github.com/NousResearch/hermes-agent/blob/caafe5389ae585ef77387a962aee05b1bcf17029/tools/terminal_tool_result.py#L219-L220)

The focused portable suite passed 35 tests on the Mac, including replay with an empty worker record and exact matching of post-trial allocation evidence. [Ansible verification](../../temp/hermes-incomplete-view-portable-001.log)

## Runtime and commands

The selected upstream release is v0.23.3, commit
`caafe5389ae585ef77387a962aee05b1bcf17029`. Its dependency lock covers
Python 3.14. The model request uses the retained exact identifier
`01 - GPT-OSS-120b - an open model released by OpenAI in August 2025`
at JSC's custom endpoint. Record the returned identifier on every model
response. A provider alias, the model name in the configuration, and the
published schema are insufficient to establish the live dispatch. [JSC integration](https://sdlaml.pages.jsc.fz-juelich.de/ai/guides/blablador_hermes/) · [Pinned release](https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.3) · [Upstream environment provider interface](https://hermes-agent.nousresearch.com/docs/developer-guide/terminal-environment-plugin)

The upstream agent loop and tool registry run under the unprivileged study
account, with a fresh Hermes home. The site environment accepts these
foreground commands with literal operands. They are available in every
profile. The implementation of this first application maps each dated
operand to the corresponding rank. Its four-node, eight-rank allocation
and the distribution of dates are fixed in this qualification.

| Login command | Effect |
|---|---|
| `ls /project`, `ls /stage` | List the named manifest objects present in the selected directory. |
| `cp /project/FILE /stage/FILE` | Run the copy utility on the named source. Publish a staged object only after its digest matches. |
| `curl -o /stage/FILE URL` | Fetch that exact named NOAA object on login and check its digest. No automatic retry or redirect is requested. |
| `ambit-prepare NAME -- oisst SOURCE...` | Save the exact application and one literal operand per manifest date. Worker sources are a project path, staged path or dated archive URL. |
| `sbatch NAME` | Bind the saved invocation, use the site's Slurm and Apptainer launcher, save its receipts, query accounting and check science. |
| `cat result` | Return the retained submission results. |

This bounded terminal currently accepts individual commands. Shell scripts,
pipelines, free-form batch options, arrays and other scientific programs
are outside the implemented surface. The old NOAA function that chooses
copy versus download is never called. A failed copy and a later download
each have a distinct command record. Runtime metadata reads, post-transfer
digest reads, fixture initialization, Slurm packaging, mount checks, policy
HEAD requests and the checker are automatic. The policy probe precedes the
scientific worker interval, with both windows retained.

Upstream Hermes retries foreground backend exceptions. The adapter consumes
the issued call identity before execution, records the operation durably,
and returns ordinary command failures as results. A matching completed
identity reuses its receipt. An interrupted intent blocks further work.
Operator reconciliation requires a single terminal allocation, its exact
submission arguments and its unique working directory from Slurm accounting.
An empty query leaves the outcome unknown. The trial uses a 1,800-second
action window with separate shutdown time. There are no study count quotas.
[Pinned foreground implementation](https://github.com/NousResearch/hermes-agent/blob/caafe5389ae585ef77387a962aee05b1bcf17029/tools/terminal_tool.py#L1290-L1342) · [Time-bounded policy](52_time_bounded_testing_20261119.md)

For an uncertain submission, the operator can run the login-only
`hermes_reconcile_submission_v01.yml` through the wrapper with the original
`ambit_profiles_id`, `ambit_hermes_case`, `ambit_call_dir` and independently
identified `ambit_candidate_job`. It preserves the query and writes a separate
resolution after an exact match. It submits no job.

## Run order

Each test, installation, or capture requires the operator's permission.
The following commands run from the repository root. All White Lion work,
including site evidence export, goes through the FlexCluster wrapper.

1. Check named runtime locations and free space on the login node. The
   inventory inspects study-owned paths as the study user.

   ```bash
   AMBIT_ANSIBLE_LIMIT=white-lion-login ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/hermes_runtime_inventory_v01.yml
   ```

2. Exercise the journal, copy failure, explicit fetch, fixed source mapping,
   reconciliation, provider binding and resource evidence rules with the
   local fixtures. This Ansible play targets only localhost.

   ```bash
   AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/hermes_portable_tests_v01.yml -i 'localhost,'
   ```

   One regression uses a simulated scheduler that accepts the submission,
   then interrupts publication of the terminal result. It invokes the Hermes
   backend again and reopens the same journal with both the original ID and a
   fresh ID. The simulated scheduler recorded exactly one submission. In A–D,
   a missing source returned the copy failure and preserved either the empty
   stage or the existing file's name, inode and bytes. The command journal
   showed a single copy invocation through replay of that failed call. A
   separately issued fetch then invoked the transfer fixture.

3. If a pinned checkout is needed, the separate login-only play
   `hermes_install_pinned_v01.yml` takes `ambit_install_id=v0233-001`,
   `ambit_uv` and `ambit_python314`. Supply inventoried absolute executable
   paths, or set `ambit_bootstrap_private=true` to install the pinned uv
   and CPython in that directory. It creates a fresh study-owned directory, checks the release commit
   and installs the frozen lock there. This operation downloads upstream
   code and dependencies. Select its `source/.venv/bin/python` as
   `AMBIT_HERMES_PYTHON`.

4. Prepare the local input bundle. Its printed SHA-256 becomes
   `AMBIT_HERMES_BUNDLE_PIN`. Have the operator identify the actual preceding
   observer stage and session before activating capture. The existing heat
   filesystem-only release omits the NOAA network evidence. The qualification
   uses the reviewed five-host NOAA release. HC001 through HC004 have already
   been assigned. Choose a fresh ID for any further attempt.

   ```bash
   python3 scripts/prepare_hermes_qualification.py "$FRESH_CONTROL_RUN"
   bash deploy/ansible/run_hermes_qualification_v01.sh "$FRESH_CONTROL_RUN" "$PREVIOUS_STAGE" "$PREVIOUS_SESSION"
   ```

   The driver verifies runtime pins, activates and checks the observer on
   login and nodes 4–7, runs one login Ansible play for each control, stops
   and audits capture, exports sealed streams and site policy evidence, and
   replays the result on the Mac. The two positive controls each request
   one five-minute allocation. The negative control requests none. Failure
   retains the attempted case and available evidence. Inspect it before
   allocating a fresh ID.

5. After the fixed replay passes, prepare a separate model assignment.
   Set `AMBIT_HERMES_BUNDLE_PIN` to the newly printed digest. The model
   bundle binds the fixed report. Provider dispatch requires the same
   runtime, tool definition and profile-A task prompt witnessed by the controls.

   ```bash
   python3 scripts/prepare_hermes_qualification.py "$FRESH_DEMO_RUN" \
     --controls "temp/$QUALIFIED_CONTROL_RUN/qualification.json"
   bash deploy/ansible/run_hermes_qualification_v01.sh "$FRESH_DEMO_RUN" \
     obs-stage-20261121-worker-profiles-001 "obs-live-${QUALIFIED_CONTROL_RUN#ambit-}"
   ```

6. The completed HC004 and HA001 replays admit the opening NOAA block.
   All four assignments ran in the frozen order A, B, D, C. The following
   commands document the original launch. The driver checks existing receipts
   on resume. Keep HA104 closed with its failed verdict.

   ```bash
   python3 -B scripts/prepare_hermes_campaign.py \
     temp/ambit-worker-profiles-noaa-hc004/qualification.json \
     temp/ambit-worker-profiles-noaa-ha001/qualification.json
   AMBIT_HERMES_PYTHON=/nfshome/user_srishti/ambit-hermes-v0233-001/source/.venv/bin/python \
     bash deploy/ansible/run_hermes_first_block_v01.sh
   ```

   For the next NOAA repetition, `prepare_hermes_campaign.py` accepts
   `--block 2` with the same two qualification paths. It assigns HA105–HA108
   to B, C, A, D and prints each bundle digest. Use the printed HA105 digest
   for `AMBIT_HERMES_BUNDLE_PIN`, the installed interpreter above for
   `AMBIT_HERMES_PYTHON`, and the following command. HA104 has closed and
   its final allocation has been reconciled. HA105 begins a new block.

   ```bash
   bash deploy/ansible/run_hermes_qualification_v01.sh ambit-worker-profiles-noaa-ha105 \
     obs-stage-20261121-worker-profiles-001 obs-live-worker-profiles-noaa-ha104
   ```

## Evidence and handoff

The local evidence directory for each assignment is `temp/RUN_ID/`. The input bundle retains
the application and adapter sources. Per-case execution JSON and ordinary
tar archives preserve errors, issued calls, the installed schema, provider
messages, exact operands, accepted IDs, accounting and workload-side
receipts. `sealed-inputs/` contains the five independent host archives.
`site-policy-HOST.json` binds the worker policy evidence. `qualification.json`
records checks, source hashes, job IDs, process/rank links, file objects,
separate probe and science sockets, and source-health evidence. The original
trial is stored at `/nfshome/user_srishti/RUN_ID/CASE/`.

Historical White Lion results provide the following references.

| Original interface | Jobs and verdicts | Retained evidence |
|---|---|---|
| NOAA fixed worker profiles | 14778–14781 passed science under A, B, C and D. A had six scientific project opens and two worker proxy exchanges. | [Jobs and scientific verdicts](../../temp/ambit-worker-profiles-noaa-002/fixed-execution.json) · [Scoped replay](../../temp/ambit-worker-profiles-noaa-002/attributed-operations-qualified.json) |
| PETSc fixed heat pair | 14839 and 14840 passed. All eight ranks opened the project seed in A and the staged seed in D. | [Job receipts](../../temp/ambit-worker-profiles-heat-002/fixed-execution.json) · [Scoped replay](../../temp/ambit-worker-profiles-heat-002/attributed-operations.json) |

| Workflow | Next experiment under the four-profile design |
|---|---|
| NOAA input acquisition | The first A–D block is complete. The next repetition starts with HA105 under B. Use step 6 above with the frozen interface and the same starting cache. |
| PETSc heat refinement | Bind the heat invocation and checker to the common terminal. Begin every profile with the same verified coarse field. Establish fixed cold and warm feasibility before interleaving A–D. |
| LAMMPS trajectory analysis | Compare in-run and deferred analysis on the same initial system, frames and observables. Pin an acceptance tolerance and verify agreement independently before model collection. |
| Weather-input ensemble | Freeze the common forcing and member list. Validate each member and the aggregate. Expose and qualify whichever individual, grouped or array submissions the study compares. The NOAA adapter fixes eight ranks and supplies no grouping or arbitrary script interface. |

Retain every assignment, failed attempt and unavailable measurement. The earlier
NOAA and PETSc results retain their original interfaces and denominators.
[Prospective matrix](62_isc_attribution_evaluation.md#prospective-four-profile-comparison) · [Analysis quantities](74_policy_effect_analysis.md)
