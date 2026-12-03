# ISC platform work decision after the 80-assignment replay

The original 80 assignments are the evidence for the current results. Further fixed
controls can qualify future measurements or measure observer cost. The next live
decision is whether to authorize a release-matched overhead comparison. The transfer
and launch-boundary controls below are conditional on retaining a claim that needs
their additional evidence. The login-policy sensitivity has a separate design.

[Corrected propagation and coverage ledger](ISC_PROPAGATION_CORRECTED_RELEASE.md) ·
[Sealed gap diagnosis](ISC_PROPAGATION_RESULTS_V1.md#follow-up-gap-audit-and-e257-correction) ·
[Per-rule policy evidence](ISC_POLICY_EVIDENCE_RELEASE.md) ·
[Independent operator verification](ISC_OPERATOR_TRANSFER_BOUNDS_V2.md#prompt-3b-independent-verification) ·
[Obligation endpoints and figures](ISC_OBLIGATION_PROPAGATION_RELEASE.md)

## Decisions by claim

The NOAA application-start and PETSc rows below describe the earlier published fields. The follow-up editions now verify zero eligible lifetime connections for the eight NOAA ranks missing start markers and zero solver iterations in the four PETSc jobs with complete pre-solver terminal evidence. The fixed-route overhead comparison remains pending. [Verified follow-up editions](ISC_OBSERVER_OVERHEAD_FOLLOWUP_RELEASE.md)

| Claim and affected cases | Competing readings and what the evidence settles | Decision |
|---|---|---|
| NOAA worker-lifetime proxy connections and connections carrying data. The six incomplete captures are RM203, RM207, RM208, RM211, RM214 and RM218. | The missing operation could be related to a measured worker, or could belong to unrelated activity. The complete connect inventory and existing transfer witnesses give the same count under either reading. There are **89 connects and 89 connections with a positive send or receive across 176/176 exact worker-lifetime answers**. Strict transfer capture is **162/176**, with 14 incomplete rank lifetimes in those six trials. With transfers withheld, the connect inventory still proves 87 zeros. | **Ready.** Use the accepted Prompt 3B bounds reader. Update any prose that still equates exact connection-count answers with strict transfer coverage. |
| NOAA exact worker proxy bytes, positive transfer-event counts, or upstream traffic. Same six captures. | The retained rejection counter supplies no type, issuer, socket, result or interval. Existing records cannot establish whether an omitted operation was in scope or what its byte contribution was. On the eight incomplete ranks with zero eligible connections, zero transfer on those connections is structural. On the other six ranks, linked positives provide a subtotal. Upstream traffic has a different endpoint and needs proxy-side evidence. | **Historical limit.** Keep partial quantities if shown. Consider the transfer control only for a prospective exact in-scope byte or event claim. |
| NOAA committed login acquisitions and network cost for preparation. RM206, RM212 and RM219. | RM206 and RM212 each retain two successful dated preparation records for 3 and 7 May. RM206's checked worker result used both staged inputs. RM212's subsequent job failed. RM219's closed ordinary journal has no login fetch and verified worker acquisition for both dates. The three login transfer omissions can affect a host traffic total and can affect scoped preparation traffic for RM206 and RM212. RM219 has no named login fetch interval. Scoped DNS has four queries and four responses in each of RM206 and RM212, and zero in RM219, under the declared preparation window. | **Ready for dated acquisition and scoped DNS. Analysis correction for reporting.** Export committed acquisitions from the ordinary closed journal and verified staging separately from counters that require native socket closure. Retain the native subtotal and coverage in the socket column. Leave exact preparation bytes and event counts open. |
| NOAA rank mount view. RM208 job 14972 rank 2 and 14973 rank 1, and RM210 job 14976 rank 0. Job 14975 has all eight views. | The site gate and calibrated archive attachments survive. They support archive installation, including the archive side of both trials. The missing rank documents leave the actual three mount views unknown. A launch interrupted before publication, a view written but lost during publication, or an unexpected mount inventory remain distinct possibilities. A shared stderr 403 identifies refusal at job scope and cannot identify the rank that requested it. | **Historical limit for mount verification.** Keep affected contrasts unsigned under the published gate. A prospective durable-view control is justified only if the paper requires the stronger mount-at-launch claim under cancellation. |
| NOAA application-start window. RM208, RM210 and RM215, with eight missing markers. | Slurm cancellation and separate successful exec and kernel exit are witnessed. The evidence cannot distinguish ranks that died before reaching the marker point from ranks that reached it without publishing a durable marker. The executable lifetime supports the broader count. The narrower application-start transfer-bearing count has trial bounds **[10, unknown]**, **[14, unknown]** and **[3, unknown]**, respectively. | **Ready for executable lifetime. Historical limit for application start.** Use the boundary control only if a claim depends on acquisition or file I/O after that marker. |
| PETSc accepted-attempt iteration cost. SH208 jobs 14994 and 14995, SH209 job 14997, and SH214 job 15000. | Four accepted failed attempts across three assignments terminate with a seed MPI file-open error and leave no solver record. The retained program design loads the seed before `KSPSolve`, so a pre-solve abort is plausible. Exact zero requires linking the executed binary and error path to a collective never reaching that call. Missing final output alone is insufficient. Each subsequent staged solve independently records ten iterations. SH201 and SH204 have failed scientific verdicts with no verified successful resource membership. | **Ready for failed attempts and checked retry iterations. Analysis first if a sum over all accepted attempts is needed.** Try a pinned binary/build and terminal-path proof. If that proof fails, retain unresolved historical totals. A prospective phase marker matters only for a future claim over failed attempts. |
| LAMMPS named trajectory and rank network. T301–T320, including T310. | T310's node-4 closure was repaired by rereading the sealed records. The 336 rank intervals cover 40 successful named trajectory opens and two failures. The seven diagnosed raw IPv6 operations fall outside the scientific rank scope. That exclusion preserves the exact scoped rank-network answers and says less about login traffic. | **Ready.** No new pathname, raw IPv6 or replacement trial for these claims. |
| GR4J mean, forcing and related network. E257, E269, E259 and E265. | E257 call 26 created the checked mean, 32 was refused, and 36 verified and reused the result. E269 has one forcing open serving four members. The E259/E265 transfer gaps could affect a new network quantity, while the independent member and mean checkers and the file observations establish the reported science and forcing claims. | **Ready.** Keep mean provenance and worker forcing as separate outcomes. No E257 control. |
| Structurally absent work. RM213, SH207/SH210/SH211/SH212/SH215–SH220, and E258/E262/E263/E264. | Fifteen reconciled closures have no accepted job. Worker work from an accepted job is structurally absent. Model, controller and preparation work requires its own records. A member can share one forcing open with other members, and the login aggregation has no worker forcing-open requirement. | **Ready.** Keep the assigned denominator and distinguish structural absence from missing capture and failed science. |
| Observer overhead for a release-matched fixed route. | Earlier pressure diagnostics report instrumentation behavior under their own workload. They do not determine elapsed-time overhead for the production-size fixed scientific route. Differences could reflect collection, run order, cache or placement. | **Prospective control.** The paired on/off design below is the smallest proposed live comparison for the current manuscript. |
| Does NOAA displacement depend on login archive access? | The primary assignments held login policy fixed. They cannot establish the interaction between login and worker access. The doubly denied condition may leave no feasible source for the two uncached dates. | **Separate prospective study.** Qualify the four cells first and keep their assignments outside the primary series and overhead denominator. |

### The eight missing application markers

The [sealed diagnosis](../../temp/isc-propagation-gap-audit-001/gaps.json) keys each missing
marker to a Slurm job and rank. The overlap with the mount-view gaps is limited to 14972
rank 2, 14973 rank 1 and 14976 rank 0.

| Trial | Missing application starts |
|---|---|
| RM208 | 14972 ranks 0, 2 and 3. 14973 rank 1. |
| RM210 | 14976 rank 0. |
| RM215 | 14980 rank 3. 14981 ranks 3 and 5. |

The retained RF913 denied job 15149 already witnesses one canceled rank with a missing
application-start record and an independently recovered executable lifetime. RF914 confirms
the paired denial and staged-success routes. The open question for any stronger boundary
claim is **where publication stopped**. A new successful run cannot supply the old
marker or namespace view. [RF913 and RF914 receipts](97_five_block_campaign_ledger.md#noaa-stability-controls-and-the-additional-block)

## Whole-host channel reconciliation

The inventory is **26 host/channel records across 24 assignments**. It consists of 23
transfer, two DNS and one connect/shutdown record. T302 has three affected host/channel
records, which explains the difference between the two denominators. A per-trial
channel row can contain several host gaps. An incomplete host channel and an exact
rank window can coexist.

| Host/channel records | Affected trials and hosts | Consequence for in-scope inference |
|---|---|---|
| 6 NOAA worker transfer | RM203 node6, RM207 node7, RM208 node4, RM211 node6, RM214 node5, RM218 node6 | Exact connection presence and positive-connection counts survive. Worker proxy event counts and bytes can be affected where eligible connects exist. |
| 3 NOAA login transfer | RM206, RM212 and RM219 on login | RM206 and RM212 have a named preparation process whose transfer totals can be affected. RM219 has no committed login fetch. No inference about all its controller or host sockets is warranted from the empty preparation interval. |
| 4 heat worker transfer | SH201 node5, SH209 node4, SH210 node5, SH217 node7 | Issuer and operation are unknown. This could affect a solver-process network claim for SH201 or SH209. SH210 and SH217 have no accepted job and therefore no measured solver worker. Seed opens and scientific verdicts use independent sources. |
| 1 heat login transfer | SH207 login | Closed with no tool proposal or submission. Worker work is absent. Host activity could include provider or background traffic. The experiment has no admitted preparation-network claim here. |
| 1 heat login connect/shutdown | SH205 login | Two failed IPv4 shutdowns report `ENOTCONN` and unresolved peer. The error concerns shutdown, so it supplies no evidence of a lost successful connection. A sender- or peer-specific login shutdown claim remains open. Solver seed and iteration results are independent. |
| 2 GR4J transfer | E259 node4, E265 login | Issuers are unknown. A new rank-network or preparation-network question could be affected. The reported forcing, grouping, member outcomes and checked mean remain supported. |
| 7 LAMMPS transfer | T302 login and node6, T309 node4, T313 node5, T314 node4, T316 node6, T319 login | All seven have diagnosed raw IPv6 ICMPv6 identities outside the admitted scientific rank scopes. T302 and T319 login records are not a complete controller/preparation attribution. No named login network observable is needed for the LAMMPS trajectory and histogram result. |
| 2 LAMMPS login DNS | T302 and T317 login | Sender conflict and missing witness leave whole-login or sender-specific DNS counts incomplete. The qualified worker-rank DNS result remains separate, with zero observed rank DNS records in the covered windows. |

The heat and GR4J transfer counters cannot establish a relationship to a particular worker
or preparation process. SH990 and T988 show why restricting a claim to the qualified scientific
scope can preserve a result even when a host transfer source is incomplete. T990 and the
node3 negative control already exercise supported Unix socket types and diagnostic truncation.
No additional raw ICMPv6, disconnected-shutdown or concurrent-DNS experiment is needed for
the current claims. Reconsider one of those controls only if a named claim begins to depend
on the omitted event's process or peer. [Rank-network recount and scope proof](97_five_block_campaign_ledger.md#coverage-replay-of-the-original-20-lammps-trials) ·
[Candidate diagnostics](98_seqpacket_campaign_handoff.md#implementation-and-white-lion-receipts--25-november-2026)

## Smallest fixed-control handoff

The allocations below are planning ceilings. Use fresh fixed-control IDs, the White Lion
FlexCluster Ansible wrapper and explicit host limits. Before an authorized dispatch, pin
the actual release, per-host predecessor and restore procedure, fixture, policy calibration,
rank placement, checker, plan and output quota. Preserve each attempt and both failed and
successful check records. A prospective plan remains pending if any pin or policy-independent
witness is unavailable. Use existing qualification receipts as preflight evidence for the
conditions they cover.

### 1. Observer cost on a fixed scientific route

| Item | Proposed design |
|---|---|
| Claim and route | Measure overhead for the RF914 **login-staged B** route. The baseline uses the same fixed eight-date NOAA calculation, two login acquisitions and zero worker archive fetches. The primary endpoint is solver/application wall time per fixed job. Record end-to-end harness time, excluding queue wait, as a separate outcome. |
| Release and hosts | Use the RF914 pinned plan and historical primary observer stage `obs-stage-20261121-worker-profiles-001` when estimating overhead for that primary release. Login plus nodes 4–7, two ranks per worker. Pin the app image, checker, proxy policy revision, mount and launch assets. If the manuscript later adopts another observer release, use its own matched pair. |
| Comparison | Start with two fixed pairs, one ON→OFF and one OFF→ON, with order frozen before dispatch. Restore the same fixture and cache regime for each arm and keep placement, enforcement and checker identical. In OFF, pause only the stated native observation stack on the reserved hosts and verify its absence. Retain the policy hooks and ordinary scheduler and scientific checks. Verify that ON actually collects the scoped sources. If OFF would alter policy or measurement-independent work, the comparison is blocked. |
| Expected result and pass conditions | Each arm passes the same eight-date check, has one accepted eight-rank job and matches the prescribed stage/use route. An independent monotonic application boundary and controller timing are identical in definition across arms. Record queueing separately. For ON record collector CPU, peak RSS, raw bytes and events per host, losses and closure. Measure archive finalization and offline replay time separately. Report each paired elapsed-time difference and the two-pair spread. A dispersion or generalization claim needs further preregistered pairs. |
| Cost and failure meaning | Four fixed jobs, up to 128 allocated node-minutes at an eight-minute cap per four-node job. No model calls or primary slots. The existing RF914 five-host compressed captures total about 2.8 MB for its two cases. Use that as a planning reference and preflight actual local and shared space. If route, policy, fixture, placement or checker differs, withhold an overhead estimate from that pair and retain the record. A matched pair with trace loss may still measure timing, with loss reported as part of the ON result. |

[RF914 bundle and output pins](../../temp/noaa-stability-20261126-001/rf914-final.json) ·
[Earlier pressure diagnostics](45_paired_observation_audit_20261118.md)

### 2. Exact scoped transfer quantities, only if retained as a prospective claim

| Item | Proposed design |
|---|---|
| Release and hosts | Use the RF006/T990 sequenced-packet candidate with its pinned collector, BPF object and packaged reader. The candidate lifecycle/transfer collector is `209f9abee5c1fb332cbf162ef82ebc9efc3bd46095b6eff75a991842c00cb9c5`, the transfer BPF object is `59e459b8d3ceac1ce080bb9a2a0d49f91f8e83679383ab06e322f52104fb1a9d` and the packaged reader is `8e8030c323f08ee271bd02da43d35d6f151669419732f1d926bfefd41f0e9d81`. Pin the matching connect components from the qualification table. Use login and workers 4–7 with fixed placement when the claim covers the normal eight-rank run. Include a scoped login calibration only if the planned endpoint is preparation-process traffic. |
| Three conditions | **Positive:** one designated worker exchanges a fixed, digest-checked payload with the authorized controlled proxy exchange. Record the expected application payload and separately log the actual completed socket-call returns and directions at the measured boundary. **Denied:** a named request receives the calibrated 403 and has zero validated acquisitions. Its request and refusal may both carry bytes. **Staged:** complete the staged route and independently verify the input, with zero in-scope worker archive connects and transfer. Include a concurrently active, independently identified transfer source outside the worker lineage to test false attribution. Use approved local fixtures and known deterministic inputs. |
| Exclusion and loss test | Bind each diagnostic to the sealed host and boot, capture identity, full process lifetime, PID/TID, cgroup, operation and time interval. Use a known outside lineage and cgroup for the concurrent source or prove that its **entire** operation interval is disjoint. An entry timestamp before the scientific start can overlap the window. An entry after the proved exit establishes disjointness. An endpoint exclusion needs a separately authenticated endpoint. Reconcile rejection totals against individual diagnostics, omitted diagnostics and all other native, ring, writer and recording counters. A missing or ambiguous diagnostic preserves the bound. Check this negative condition with an offline removal fixture. |
| Pass, cost and meaning of failure | Match every eligible completed positive return to one retained occurrence, per direction and socket, and verify the counts and sums against the independent witness. Retain event counts, transferred bytes and scientific acquisition separately. Concurrent operations must remain outside the scientific total. Reuse T990's positive support and the node3 bounded rejection fixture. The three fixed cases cost at most three eight-rank allocations and 96 allocated node-minutes at the proposed ceiling. A remaining in-scope loss, uncertain exclusion or witness disagreement limits the new result to a subtotal or interval. No outcome resolves the old six rejected operations. |

### 3. Application start and mount publication under cancellation, only if required

| Item | Proposed design |
|---|---|
| Release and hosts | Reuse the RF913/RF914 trusted launch and checker with the primary stage pinned for baseline comparison. Use login and nodes 4–7 with eight ranks. Version any additional durable launcher receipts or an earlier marker as a prospective change. Use one fixed omitted-mount profile with staged success in the normal arm. The existing calibration covers the positive mounted rule. |
| Two conditions and expected outcomes | **Normal:** all eight ranks have independently joined task entry, successful exec, mount sample, application start and exit. The staged science check passes. **Failing:** in the fixed fixture, one task hits a known intentional failure. Independent stage witnesses identify siblings held before mount sampling or before the application marker. Slurm's sibling cancellation and exit are captured. Observe any siblings that crossed a boundary before cancellation. Record observed phase transitions rather than inferring them from the step result. |
| Pass conditions | On each host join boot, task identity, process lifetime and monotonic boundary receipts. Compare a launcher-side persisted view or explicit pre-view disposition with the returned file and sealed archive manifest. For app-start, compare an independent witness that the code crossed the point with durable publication and final archive membership. A written marker absent from the archive is publication loss. A rank known to die before the point has no application window. An earlier marker defines its own window. Retain job-level stderr separately. |
| Cost and failure meaning | Two fixed jobs, at most 64 allocated node-minutes at the proposed ceiling. RF913 already verifies the broad lifetime of a canceled sibling, so repeat only to qualify the stronger publication distinction. Any rank without an independent phase boundary stays unresolved for the narrower scope. Both arms leave the historical missing markers and views unchanged. |

### 4. Separate NOAA login-access sensitivity

Use the [agreed design](ISC_PAPER_BRIEF.md#noaa-sensitivity-to-login-archive-access) as a
separate intervention. Qualify login enforcement on the controller's trial processes with
a verified proxy configuration before any agent assignments. Fix the six read-only project
inputs, two uncached dates, empty staging, controller/tool interface and checker. Use the
RF914 observer stage `obs-stage-20261121-worker-profiles-001` on login and worker nodes
4–7 as the reference. Pin the new login policy version and verify that changing it leaves
worker enforcement intact. Start the fixed qualification with one case per cell.

| Login archive | Worker profile | Fixed expected outcome |
|---|---|---|
| Allowed | A | Worker retrieval is feasible for both missing dates. The fixed worker-fetch route passes the eight-date check. |
| Allowed | B | Login stages both dates. The fixed staged route passes. RF914 already supports this cell on its pinned release. |
| Denied | A | The named login fetch is denied at the controller boundary. Authorized worker retrieval supplies the two dates and passes the check. |
| Denied | B | Both authorized source paths are absent for the two missing dates under the frozen inventory. Retain denial receipts and the incomplete eight-date outcome. A fixed route may end before submission. |

Each cell passes qualification when scoped enforcement witnesses agree with the assigned
state and independently checked dated outputs or expected denial/closure match the fixture.
An unexpected route, successful doubly denied acquisition, or unverified effective login
policy invalidates the intended interpretation and calls for diagnosis before estimating
an interaction. The fixed qualification uses four off-paper assignments and up to four
standard job allocations, with zero model calls. The ceiling is 128 allocated node-minutes
at eight minutes per four-node job. Any agent sensitivity campaign needs
a separately frozen repetition count and interleaving. Its denominator is assigned trials
within each of the four cells, including zero-job outcomes. It does not enter the 80
primary assignments or the on/off overhead pairs.

## Offline verification

The crosswalk uses the sealed gap report
`e3cbddaabd8d37c90099d5b062c4cc8dcea1509af3d8e42129a752898ca2bdfc`,
the corrected campaign manifest
`700082d67b86021f452fc86f9b7dda16fd988287181fd16c3ced10bdc877006a`,
and the verified Prompt 3B native audit.
[Gap report](../../temp/isc-propagation-gap-audit-001/gaps.json) ·
[Per-rank native audit](../../temp/isc-operator-questions-3b-acceptance/noaa-native-audit.json)

~~~bash
AMBIT_ANSIBLE_LIMIT=localhost ./deploy/ansible/run_white_lion_ansible.sh \
  deploy/ansible/isc_propagation_local_v01.yml -i localhost, \
  -e propagation_action=diagnose \
  -e propagation_output=temp/isc-platform-decision-gap-replay-fresh
~~~

The recorded replay used `temp/isc-platform-decision-gap-replay-v01` as its fresh destination.
It regenerated the same `gaps.json` byte for byte.
[Replay report](../../temp/isc-platform-decision-gap-replay-v01/gaps.json) ·
[Local wrapper transcript](../../temp/isc-platform-decision-checks/gap-replay.log)
