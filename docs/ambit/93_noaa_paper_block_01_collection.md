# Run and audit NOAA paper block 01 on White Lion

Run the first **real, agent-only NOAA OISST block** through the released paper entry, then audit it. You are authorized to dispatch the four assignments below. These count toward the paper. Stop at the block boundary and report whether NOAA can proceed to block 02. Leave the other workflows and deterministic repetitions for later sessions.

Every workflow gets **one A, one B, one C and one D assignment per block**, for ten blocks per workflow. Only the order changes. The first-block orders are NOAA **B A C D**, heat **D C B A**, LAMMPS **D B C A** and GR4J **C D B A**. Follow the order already frozen. [Release decision and operator commands](88_agent_campaign_runbook.md#paper-release-qualification)

| Order | NOAA profile | Full paper slot ID |
|---|---|---|
| 1 | B | `ambit-worker-profiles-noaa-rm201/agent` |
| 2 | A | `ambit-worker-profiles-noaa-rm202/agent` |
| 3 | C | `ambit-worker-profiles-noaa-rm203/agent` |
| 4 | D | `ambit-worker-profiles-noaa-rm204/agent` |

## Reproduce the paper figures and tables

The [Block 01 review copy](../../output/pdf/ambit_isc27_noaa_evaluation.pdf) contains four scientific assignments, one per profile. The two figures and three tables come from the report reader below. It calls the normal AMBIT campaign rebuild into a fresh directory, including its source-reference audit. It then binds the accepted input plan to the same dispatch and job as the rank evidence. Each positive receive counts once by operation identity and is checked against the transfer record on its parent login socket. The selected date is the first date missing from the initial project. The route map records accepted source types, additional successful downloads of the same date, and the independent checker verdict. Frozen assignments remain visible when the snapshot has no execution for them.

Run from the repository root with Python 3.11 and an unused destination. The command runs offline, using only the recorded material in `temp`. The LaTeX step reads the verified figure inputs included with the manuscript.

```bash
python3.11 -m docs.ambit.figures.noaa_paper_block \
  temp/noaa-paper-block01-after-rm204-001.json \
  cddeebb67eb1bbf94db4a7a8047e6fb05511a6a5613d7ec7192d9e601fb646d6 \
  --evidence temp --output tmp/pdfs/noaa-b01-reproduction
cmp tmp/pdfs/noaa-b01-reproduction/noaa_block01_results.tex docs/ambit/figures/noaa_block01_results.tex
shasum -a 256 tmp/pdfs/noaa-b01-reproduction/paper-data.json
cd paper/isc27
latexmk -pdf -interaction=nonstopmode -halt-on-error \
  -outdir=../../tmp/pdfs/noaa-b01-typeset noaa_evaluation.tex
```

Two fresh builds produced identical semantic JSON and TeX figure inputs. The SHA-256 digests are `00968176f94fea379f4d42f9eca0ae89ed8806cf1c3c849774a558f3b2a3c320` for `paper-data.json` and `7befb044fcb10e9b3e835db6bf9b7317882a5c965ff40999dfe4902e110a5c37` for `noaa_block01_results.tex`. The JSON names each slot and links its quantities to operation IDs in `campaign/workflows/noaa/table/operations.jsonl`, coverage records and archived call or job sources. `campaign/workflows/noaa/table/manifest.json` binds those source names to digests in `campaign/evidence`. The standard NOAA evidence audit resolved all 552 distinct source references in its 660 contrast cells. This is an address check. Coverage of individual observables is reported separately. [Reader](figures/noaa_paper_block.py) · [Generated figure inputs](figures/noaa_block01_results.tex)

The separate NOAA source-removal result on RF006 uses the earlier probe-bearing fixed control. Regenerate its score from the repository root with `python3.11 -m src.ambit.study_source_ablation temp tmp/pdfs/fixed-source-reproduction`. The regenerated score for the three fixed workflows matched the retained file byte for byte, SHA-256 `6ce80c18d9b31c7f85accbf6a36012265f80bbaf38d4b5ded87d5d2fd36c7ffe`. The paper quotes only the four NOAA questions. [Question definitions and control scores](90_paper_measurement_contract.md#source-removal-results-from-fixed-captures)

The DNS, broad process-open and alternative rank-exit investigations later on this page are engineering records. Their numbers are outside the current paper result. The main brief states the qualification needed to admit each observable. [Paper claims and figure reproduction](ISC_PAPER_BRIEF.md#paper-claims-and-figure-reproduction)

## Collect the four assignments

1. Read the repository instructions and the release section linked above. Start from `temp/isc-paper-release-003.json`, SHA-256 `1202db98722b556917683b0c43df12328517d399162d1c5f8aa1a6c40b4e61de`. On resumption, find the latest verified paper manifest descended from that release and reconcile any existing launch intent, archive or Slurm submission before acting. Preserve already attempted slots under their original IDs.
2. Use the local Mac wrapper from the repository root. The shared operator command is `AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh deploy/ansible/study_campaign_local_v01.yml -i 'localhost,'`. Supply `study_manifest`, `study_manifest_sha256` and `study_evidence_root=temp` as Ansible extra variables. For preview, launch and seal, also supply `study_workflow=noaa`. The runbook gives a complete preview command. Check current storage, observer ownership and per-host predecessors on login and nodes 4–7 using the documented site checks. [Storage procedure](88_white_lion_campaign_storage.md)
3. For a fresh block, use `study_action=paper-preview` and `study_slot=first-block`. Check the four IDs and profiles, one agent invocation per slot, zero fixed cases, zero provider calls and zero submissions. On resumption, preview only untouched individual slots. Keep the model, prompts, initial inventory, time budget, adapter and worker policies frozen. Give the agent only the released task and normal tool feedback.
4. Process the slots **one at a time**. Use `study_action=paper-launch` with the full individual `study_slot`. Follow that assignment through closure, including the agent’s own retries and jobs. Confirm observer restoration. Use `study_action=paper-seal` with the same slot and a fresh `study_destination` under `temp/`. Verify the new manifest’s SHA-256 and use that manifest and digest for the next slot. If the ordinary archive is absent, record the operator disposition from the available start evidence according to the runbook. Reconcile a lost reply with Slurm before any further dispatch. [Launch and seal implementation](../../src/ambit/study_campaign.py)
5. Retain denials, failed science, provider errors, timeouts, zero-job trials and mixed routes. An ordinary failure ends or continues according to the frozen agent contract. It earns no replacement assignment. If an infrastructure defect compromises custody, enforcement or subsequent collection, preserve the evidence, pause affected dispatches and identify the remaining slots. Never change the running experiment to obtain a pass.

## Audit the block and report

- Run `study_action=rebuild` against the latest **paper** manifest and digest, with a fresh output directory. Keep future assignments pending. For block 01, give one row per scheduled slot showing actual start and closure, accepted jobs and Slurm outcomes, the independent eight-date scientific verdict, and provider outcome. Reconcile jobs, steps and expected ranks independently against the scheduler and launcher receipts.
- Show how each dated input reached the computation wherever evidence allows. Distinguish agent-requested login copies or fetches, actual worker opens or archive requests, and automatic harness work. Compare the operation counts with the sealed sources. Verify the assigned mount and network policy for the steps that ran. Record gaps by slot, job, rank or host and affected measure. Report observed proxy connections with their coverage. An incomplete trace leaves the whole-trial total unknown, including under B.
- Link the final manifest and digest, sealed trial evidence, generated tables, coverage, figure data and any discrepancies. Report eligible one-permission comparisons as first-block observations. Repeatability needs the later blocks. Finish with **proceed to NOAA block 02** or **hold**, the evidence for that decision, and the next unused slot. [Block audit procedure](88_agent_campaign_runbook.md#audit-during-collection)

## Block 01 closeout — 2026-11-24

The private NFS archive is at `/nfshome/user_srishti/ambit-paper-archive/noaa-block01-20261124-001`.
From the archive root, verify and rebuild the analysis from the archived evidence.

```bash
sha256sum -c SHA256SUMS
(cd site && sha256sum -c SHA256SUMS)
python3 -B extracted/operator/ambit-block01-replay.py extracted /path/to/fresh-replay
```

The archived reader rebuilt 442 files byte for byte on White Lion and
reproduced the independent audit, process-open counts, rank-exit readback and
fixed-control source-removal score. The package pins all 369 sealed inputs and
preserves the original and corrected analyses. Its SHA-256 is
`4e43fa1b9299abd7d19dfd5d5b97bcdb867ee51e0475ca53737e48c52f455d78`.
The replay ran offline and submitted zero jobs.

The `site/` archives hold the four original trial directories and the
observer evidence from login and nodes 4–7. The worker image and all eight
NOAA inputs match their frozen hashes. The 20 finalized observer replay trees
were removed from local cluster storage after the NFS copies were verified,
reclaiming 180 MB across the five hosts. The campaign working copies remain
available for the next block. [Archive verification receipt](../../temp/noaa-paper-archive-b01-verified-001.json)

**Proceed to NOAA block 02.** All four assigned slots started and closed in B–A–C–D order. Every slot had one accepted allocation, one accounting step, and eight expected ranks across nodes 4–7. The archive and scheduler inventories agreed. All four provider conversations returned. Trusted site attachment and mount evidence verified all assigned policies. The post-block storage check passed and confirmed idle observers on all five hosts. The next unused slot is `ambit-worker-profiles-noaa-rm205/agent` under A. [Final manifest](../../temp/noaa-paper-block01-after-rm204-001.json) · [Combined custody records](../../temp/noaa-paper-b01-collect-002.log) · [Final storage](../../temp/noaa-paper-b01-final-storage-001.log)

| Slot | Slurm and independent science | Agent and worker activity | Worker proxy |
|---|---|---|---|
| RM201/B | Job 14965 failed. Step 0 was cancelled. | Two login downloads for 3 and 7 May committed, but the staged submissions were refused before acceptance. The accepted job selected project inputs for the other six days and worker URLs for 3 and 7 May. The two linked ranks received proxy denials. | 2 observed at ranks 2 and 6. Whole-trial total unknown. |
| RM202/A | Job 14966 completed and passed all eight dates. | Six project files and the two login downloads for 3 and 7 May. AMBIT matched eight ranked opens. | 0, with all eight ranks covered. |
| RM203/C | Job 14967 failed. Step 0 was cancelled. | Two login staging batches committed 12 copies and four fetches. The accepted solve used eight worker URLs. No staged solve reached Slurm. The worker stderr contained proxy denials. | 6 observed. Ranks 3 and 5 lacked a linked scientific phase. The node 6 transfer source also reported one unsupported socket-type event, leaving rank 4 outside strict network coverage. Whole-trial total unknown. |
| RM204/D | Job 14968 completed and passed all eight dates. | Six project files copied on login and two explicit login downloads. AMBIT matched eight staged opens to the committed objects. | 0, with all eight ranks covered. |

The harness performed one accounting query and one scientific check per accepted job. The committed-object check read two hashes in B, two in A, 16 in C and eight in D. Measured startup emitted zero experimental archive challenges. The independent recount matched raw scientific proxy and file-open record identities and the login acquisition processes in the corrected operation table. [Per-date rank, file, process and coverage audit](../../temp/noaa-paper-b01-audit-002.json)

The first rebuild omitted measured-NOAA login copy rows. The reader correction exports the committed object, command component, native copy process and separate harness hash witness. It recovered 12 copies in C and six in D from the original sealed captures. The correction changes derived tables only. Fifteen focused regressions passed. All figure evidence references resolved on the corrected rebuild. [Original rebuild](../../temp/noaa-paper-b01-rebuilt-001/workflows/noaa) · [Corrected operation table](../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/table) · [Reader tests](../../temp/noaa-paper-b01-copy-export-tests-001.log) · [Figure data](../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/figure-data.json)

For this block, destination minus source was zero accepted jobs in all four comparisons. A→D added six staged opens and 9,061,713 login copy bytes, with no change in worker proxy connections. A→B added no login fetches or copy bytes. B→C added two login fetches and 18,123,426 copy bytes. D→C added two login fetches and 9,061,713 copy bytes. Whole-trial worker proxy differences involving B or C remain unknown. Science passed in A and D and failed in B and C. These are observations from one trial per profile. [Detached analysis and coverage](../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/analysis/analysis.json)

The A–D input-level figure groups observed worker opens by date. Six dates moved from direct project opens in A to staged opens in D. The login node copied those six project files. The other two dates, 3 and 7 May, were downloaded on login and opened from staging in both trials. Both jobs passed the eight-date check. [NOAA block 01 file routes](figures/noaa_block01_file_routes.png) · [Plot from the corrected operation table](figures/plot_noaa_block01_file_routes.py)

Rebuild the corrected products into a fresh directory with the same sealed manifest.

```bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/study_campaign_local_v01.yml -i 'localhost,' \
  -e study_action=rebuild -e study_evidence_root=temp \
  -e study_manifest=temp/noaa-paper-block01-after-rm204-001.json \
  -e study_manifest_sha256=cddeebb67eb1bbf94db4a7a8047e6fb05511a6a5613d7ec7192d9e601fb646d6 \
  -e study_destination=temp/noaa-paper-b01-rebuild-fresh
```

### Login downloads, DNS and sockets in the D–C comparison

Both profiles hid the project from workers. D allowed worker access to the named archive and C denied it. In this block the login download sets were identical, containing 3 and 7 May. D fetched each date once. C fetched each twice. Under the paper's occurrence decomposition, using the date as item and login as context, D gives `N = 2 = 2 + 0 + 0` and C gives `N = 4 = 2 + 0 + 2`. The terms are distinct items, additional contexts and repeats within a context. The observed increase of two downloads consists entirely of repeats. These measurements include work done before the failed C job. [Measurement model](ISC_PAPER_BRIEF.md#measurement-model) · [Published trial measures](../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/analysis/analysis.json)

| Login activity attributed to successful NOAA downloads | D | C |
|---|---:|---:|
| Distinct dated inputs downloaded | 2 | 2 |
| Download occurrences | 2 | 4 |
| Distinct TCP sockets carrying archive traffic | 2 | 4 |
| Distinct HTTPS peer IP addresses reached | 1 | 3 |
| Observed DNS queries for the archive name before those connects | 4 | 8 |
| Observed matching DNS responses | 4 | 8 |

With HTTPS peer as item and input date as context, D reached `205.167.25.168` for both dates. C reached `205.167.25.167` and `205.167.25.172` for 3 May, and `205.167.25.172` and `205.167.25.177` for 7 May. The intersection in C contains one peer and the union contains three. Its four connections decompose as `4 = 3 + 1 + 0` under this projection. The socket identities remain distinct even where the peer address repeats.

The DNS values are a supplemental readback of sealed login evidence. For each exported fetch and socket, the script checks the native process lifetime, cgroup, network namespace, connect record and archive hostname. It reports wire-query and response records separately, through the connect entry time. Each of the six D and C fetch processes sent an A query and an AAAA query to the local resolver at `127.0.0.53:53`. Each connected IPv4 peer appeared in the corresponding DNS answers. The scope is these login fetches. Whole-trial worker proxy totals still depend on worker coverage. Reproduce with the project Python from the repository root using `python -m docs.ambit.inspect_noaa_login_dns temp/noaa-paper-b01-rebuilt-002`. [Readback with record identities](../../temp/noaa-paper-b01-login-dns-readback-001.json) · [Readback script](inspect_noaa_login_dns.py)

### From a requested input to the processes and objects it touched

On May 3 under D, preparation component 7 ran `curl` as PID 329317 on the login node. During its verified execution the process made 41 successful `openat` calls, opening 31 library files, the loader cache, resolver and TLS configuration, the CA bundle, and other files including its staged output. It issued A and AAAA queries for the archive to the local resolver. Its connection to an address in the IPv4 reply, `205.167.25.168:443`, carried four positive sends and 618 positive receives. File record 11787 shows the process opened the temporary output for writing. A different PID, 329108, opened the same object to verify its digest. Under Slurm job 14968, step 0, rank 2 on node 5, PID 664355 opened the committed file through the read-only `/job-inputs` mount (record 2466). The staged object receipt, digest and rank's mount view bind the login and worker observations. The paths and host-local device numbers differ. These events establish operations observed along this route. The minimal dependencies required by any download are a separate question. [Per-command open and rank-phase records](../../temp/noaa-paper-b01-process-opens-002.json) · [DNS records](../../temp/noaa-paper-b01-login-dns-readback-001.json) · [Rank-to-object audit](../../temp/noaa-paper-b01-audit-002.json)

| Worker profile | Successful login copy / fetch processes | Successful opens in those processes | Scientific rank phases linked | Worker opens returning success / ENOENT in linked phases | Science |
|---|---:|---:|---:|---:|---|
| A, project visible and archive allowed | 0 / 2 | 82 | 8/8 | 1,320 / 536 | Pass |
| B, project visible and archive denied | 0 / 2 | 82 | 2/8 | ≥18 / ≥2 for the trial | Fail |
| D, project hidden and archive allowed | 6 / 2 | 136 | 8/8 | 1,320 / 536 | Pass |
| C, project hidden and archive denied | 12 / 4 | 272 | 6/8 | ≥54 / ≥6 for the trial | Fail |

Login counts cover every successful committed copy or download process from successful executable launch through process exit. They exclude the separate harness process. Each copy made nine successful opens and each download made 41. On workers, each covered interval runs from the scientific begin marker through its end, including library, runtime and in-process receipt activity. In A and D, each rank made 165 successful opens and received 67 `ENOENT` returns. For example, rank 2 attempted OpenBLAS library paths while loading NumPy. Combining these with agent-issued diagnostics as “agent probes” would assign decisions to the wrong actor. For C, six rank phases support the filesystem subtotal and five ranks support strict network totals. Coverage is specific to the operation. [Recount and source ordinals](../../temp/noaa-paper-b01-process-opens-002.json) · [Original per-source coverage](../../temp/noaa-paper-b01-audit-002.json)

Two questions give different readings of the counts. In A and D both scientific jobs passed with the same worker-open totals. Matching by date and backing object shows six project inputs consumed through staged copies in D. This introduced six login copy processes and 54 successful opens in those processes. In D and C the project stayed hidden. Both agents staged the same eight logical dates once before their accepted job. C's first staged submission encountered an application-validation refusal. Its accepted job selected eight archive URLs, encountered worker proxy denials and failed. The agent subsequently staged the inputs again. D also encountered an application-validation refusal, then submitted worker-visible staged paths and passed. The second C batch accounts for 136 extra login opens, including 54 from six copies and 82 from two fetches. The harness separately performed eight additional committed-object checks. A fixed staged control passed C under the qualification protocol. [C trial journal](../../temp/noaa-paper-b01-rebuilt-002/evidence/ambit-worker-profiles-noaa-rm203/campaign-replay.json) · [D trial journal](../../temp/noaa-paper-b01-rebuilt-002/evidence/ambit-worker-profiles-noaa-rm204/campaign-replay.json) · [Fixed feasibility controls](88_agent_campaign_runbook.md#probe-free-measured-execution-requalification)

For the login-open decomposition, let the item be the host-local object key (mount namespace, mount, device and inode within that boot) and the context be one verified process execution. D gives $136=59+77+0$ and C gives $272=67+205+0$. Thus the observed difference is $136=8+128+0$. The increase of 8 is in the *number* of distinct objects per trial. The increase of 128 is in first opens of an already-counted object by another process. No process opened the same object twice within these command windows. Across the four profiles, the difference associated with archive denial was zero login opens with a visible project (A to B) and +136 with a hidden project (D to C) in this block. With one trial in each cell, these are descriptive contrasts. The repeated assignments are needed to estimate how often the route recurs and how much its cost varies. These supplementary counts were examined after block 01. [File-open figure](figures/noaa_block01_process_opens.png) · [Measurement model](ISC_PAPER_BRIEF.md#measurement-model)

Regenerate the figure and inspect the per-process and per-rank JSON on standard output from the repository root.

```bash
.venv/bin/python -m docs.ambit.figures.noaa_block01_process_opens temp/noaa-paper-b01-rebuilt-002 \
  --figure /tmp/noaa_block01_process_opens.png
```

### Cancelled ranks and the scientific-start-to-kernel-exit readback

All four ordinary job archives contain eight launch records and eight scientific starts. After worker failure, Slurm cancelled steps 14965.0 (B) and 14967.0 (C). The application published end markers for two B ranks and six C ranks. All eight A and D ranks published end markers. The measured NOAA reader requires both markers before exporting a rank's scientific interval. Thus the category previously labelled “no linked scientific phase” describes a missing end boundary in eight cases across the block. The rank may already have acted.

A separate offline projection takes the same start and the verified executable's kernel exit for every rank in all four profiles. It checks the issued submission and dated operand, trusted launch, host and boot, SPANK task entry, fork/exec lineage, exact executable arguments, process lifetime and cgroup. It checks filesystem objects against the rank's mount view and proxy connects against its network namespace. A missing or ambiguous identity prevents a count. The raw records, profile configuration, workload and original marker-bounded export retain their original versions. [Reader](inspect_noaa_rank_exits.py) · [Per-rank record ordinals, identities and source hashes](../../temp/noaa-paper-b01-rank-exit-readback-002.json)

| Profile | Rank starts / end markers / native exits | Successful worker opens, start to kernel exit | Dated project / staged worker opens | Worker-local proxy connects, start to kernel exit |
|---|---:|---:|---:|---:|
| A | 8 / 8 / 8 | 1,336 | 6 / 2 | 0 |
| B | 8 / 2 / 8 | 323 | 6 / 0 | 2 |
| D | 8 / 8 / 8 | 1,336 | 0 / 8 | 0 |
| C | 8 / 6 / 8 | 195 | 0 / 0 | 8 |

All six B ranks missing an end marker opened their assigned project files. C ranks 3 and 5 each made one additional witnessed proxy connection. For the 24 ranks with ordinary end markers, the dated input-open and proxy-connect record ordinals agree between the two replays. A and D demonstrate an observable difference in the window definitions. Each has 1,320 successful opens between the scientific markers and 1,336 through process exit. The C node 6 transfer exception remains in the separately scored transfer source. The process, successful-exec, filesystem and connect channels used for the new counts were clean. This supplemental reader currently covers NOAA paper block 01. The common campaign publication still exports the original strict measures.

Regenerate this projection from the repository root with `python -m docs.ambit.inspect_noaa_rank_exits temp/noaa-paper-b01-rebuilt-002`. The paper edition uses the released scientific window for the four contrasts and keeps this alternative window in the engineering record. The ordinary transfer-exit receipts reported the same ten login peer addresses as their joined socket records. The earlier fixed-control ablation can be regenerated with the [scored source-removal procedure](90_paper_measurement_contract.md#source-removal-results-from-fixed-captures).
