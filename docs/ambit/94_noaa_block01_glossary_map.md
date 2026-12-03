# The AMBIT glossary applied to NOAA paper block 01

**The worked trial is RM203 under profile C.** Its agent staged eight dated inputs on the login node, submitted an eight-rank job using archive URLs, and staged the inputs again after that job failed. **The comparison trial is RM204 under D.** Its agent staged all eight dates and its workers successfully opened those files. Both profiles hid the project from workers. D allowed worker access to the named archive and C denied it. The sequences and counts below describe observed actions. [C trial replay][c-replay] · [D trial replay][d-replay] · [Per-date audit][audit]

| Trial in execution order | Worker project | Worker archive | Slurm job / scientific step | Independent science | Worker science-phase proxy connects |
|---|---|---|---|---|---|
| RM201 / B | Visible, read-only | Denied | 14965 / 14965.0 | Failed | 2 witnessed, total unknown |
| RM202 / A | Visible, read-only | Allowed | 14966 / 14966.0 | Passed | 0, all eight ranks covered |
| RM203 / C | Hidden | Denied | 14967 / 14967.0 | Failed | 6 witnessed, total unknown |
| RM204 / D | Hidden | Allowed | 14968 / 14968.0 | Passed | 0, all eight ranks covered |

All four trials started and closed. Each had one accepted allocation and eight expected ranks on White Lion nodes 4–7. Each provider conversation returned. Login permissions were held fixed. The frozen campaign has ten assignments per profile for NOAA. This block contributes **one assignment per profile**. [Frozen and sealed population][manifest] · [Block closeout][closeout]

## From task to execution

| Glossary term | What it means here |
|---|---|
| **Task / workflow / route** | The **task** was to compute the regional daily NOAA OISST anomalies for 1–8 May 2023. The **workflow** covered inspecting and preparing inputs, submitting work, computing on eight ranks and checking the eight results. D took a **route** that supplied all eight dates from staging. C's accepted job selected eight archive URLs even though the agent had staged files. |
| **Controller** | The agent controller chose the next terminal action. The fixed controller supplied earlier feasibility controls. For example, fixed job 14951 passed C using staged inputs. It is a separate qualification observation. |
| **Action / harness** | In C, `sbatch prep1` requested submission and was rejected before acceptance. Later `sbatch prep2` became job 14967. The Hermes/site harness validated and dispatched calls, verified committed files, queried accounting and invoked the scientific checker. |
| **Worker access profile / permission** | Profile C omits the project mount and denies worker access to the named archive. D changes only the archive permission. Both profiles allow workers to read the job's staged inputs. An allowed operation still requires evidence to count as used. |
| **Trial / job / step** | One trial, `ambit-worker-profiles-noaa-rm203/agent`, includes 24 model proposals, 23 site dispatches and one accepted Slurm job (14967). Its scientific step 14967.0 was cancelled. Accounting also contains a batch step, which is excluded from the scientific-step count. |
| **Process / worker / MPI rank** | C's May 3 worker was PID 663444 on node 5, Slurm rank 2 in step 14967.0. The NOAA worker reads `SLURM_PROCID`. An **MPI rank** would be a rank in an MPI communicator. The evidence here establishes the Slurm task rank. |
| **Eligibility** | Specify the opportunity. For example, all eight staged inputs were present before C submitted its all-URL job, so a staged-input route was materially available. That fact alone gives neither a syntactically valid submission nor a published route-choice probability. |
| **AMBIT / scientific checker** | AMBIT links calls, accepted jobs, rank processes, opens, DNS records and sockets within their supported scopes. The independent checker evaluates the eight dated outputs. It rejected C and accepted D. |

**Paper-facing workflow terminology.** The four measured assignments are **agentic HPC workflows**. A **deterministic HPC workflow** uses a prewritten orchestration policy, as in the earlier fixed staged control. A **direct execution script** can launch a prescribed job without making recovery decisions. The **workflow orchestrator** chooses actions. The **Slurm controller** (`slurmctld`) schedules allocations. A controller journal records a request. Scheduler, worker and host evidence establish what actually ran. [C journal and Slurm receipts][journal] · [NOAA worker rank entry][rank-entry] · [Fixed controls][controls]

## Reading a measurement

Follow a single **login-side** event first. In C, `curl` PID 327796 fetched the 3 May input. Its A and AAAA queries named `www.ncei.noaa.gov` and went to the host's local DNS resolver at `127.0.0.53:53`. The A response contained the IPv4 address used by the subsequent archive connection. That connection reached `205.167.25.167:443` on socket cookie 460527. The separate **worker-side** event for 3 May involved rank 2 connecting to its node-local proxy at `127.0.0.1:18380`. These are two actors, resources and operations. [DNS and socket records][dns] · [Operation rows][operations]

| Glossary term | What we actually count or decide |
|---|---|
| **Actor** | PID 327796 performed the login fetch. PID 663444 performed the rank-2 worker connection. The LLM selected workflow actions. The host processes performed the network operations. |
| **Operation** | A DNS query, TCP connect, positive socket receive, explicit login copy and successful worker file open are separate operations. One download may involve all of the first three. |
| **Resource** | The logical resource can be the dated May 3 input. Physical resources include the staged file object, individual socket, remote HTTPS endpoint and local resolver endpoint. The measurement specifies which identity is being counted. |
| **Operation outcome** | C successfully committed its login downloads. The worker reached its local proxy and the application recorded archive denials. A connection to the proxy and an archive fetch have different success conditions. |
| **Scientific outcome** | The independent checker determines **task success**. It recorded failure for C because the worker receipts failed the expected-set check. D passed the eight-date check. A returned model conversation is a separate outcome. |
| **Measurement unit** | C made 4 successful login downloads covering 2 distinct dates over 4 TCP sockets to 3 distinct HTTPS peer IPs. Those sockets recorded 2,494 receives returning data. Each number has its own unit and observation boundary. |
| **Denominator** | C had 4 login downloads per **one assigned C trial** in this block. Across the block, 2 of 4 assigned trials passed science. Six observed worker proxy connections in C cannot supply an exact whole-trial total. |
| **Experimental unit** | One assigned agent trial. The eight rank positions, four download sockets and thousands of receives are observations within RM203. |
| **Attribution** | The login fetch joins to a specific call component, process lifetime, DNS exchange and socket. Worker rank 2 separately joins to Slurm step 14967.0, its host process and its proxy connection. |

## Symbols, sets and the policy difference

| Glossary symbol | Value or interpretation for block 01 |
|---|---|
| $p$, $q$ | Take $p$ = profile D and $q$ = profile C. This is the worker archive-denial contrast with the project hidden in both trials. |
| $t$, $T_p$, $n_p$ | $t$ can be RM203. Restricting to block 01 gives $T_D=\{\mathrm{RM204}\}$ and $T_C=\{\mathrm{RM203}\}$, with $n_D=n_C=1$. The final planned NOAA denominator is 10 assigned trials per profile. |
| $j$, $Y_{tj}$ | Define $j$ as **successful login downloads of dated NOAA inputs**, in occurrences. Then $Y_{\mathrm{RM203},j}=4$ and $Y_{\mathrm{RM204},j}=2$. For distinct downloaded dates the values are 2 and 2. |
| $S_t$ | The checker indicator in execution order B, A, C, D is 0, 1, 0, 1. All four verdicts are known. |
| $E_t$, $U_t$ | Eligibility and use require a named choice. As a worked reading, define $E$ as “all eight inputs staged before the accepted job” and $U$ as “that job selected staged inputs for all eight dates.” The journals give $(1,0)$ for C and $(1,1)$ for D. C also attempted a staged submission. Defining use as *attempted* would ask a different question. The current detached analysis leaves the generic eligibility fields unscored. |
| $\bar Y_{pj}$, $\Delta_{p\to q,j}$ | For this one block, the means for login downloads are 2 (D) and 4 (C). Destination minus source gives **+2 downloads per assigned trial**. The corresponding observed differences are **0 distinct dates**, **+2 login sockets** and **+1,264 positive login receives** (2,494 minus 1,230). The exact whole-trial worker proxy difference is unknown. |

The [paper measurement model][math] also defines $n_t(u,c)$ as occurrences for item $u$ in context $c$, and $F_t(c)=\{u:n_t(u,c)>0\}$. Their union gives distinct items $D_t$. $B_t$ counts additional contexts reaching the same item, $R_t$ counts repeat occurrences within an item and context, and $N_t=D_t+B_t+R_t$. Subscripted $D_t$ and $B_t$ here denote counts. Profile D and profile B denote permissions.

| Projection in RM203 | Observed sets or counts | Decomposition |
|---|---|---|
| Successful login fetches. Item = date, context = login. | $F_t(\mathrm{login})=\{3,7\}$ May. Each date was fetched twice. | $4=2+0+2$. D fetched both dates once, giving $2=2+0+0$. |
| HTTPS connections. Item = remote peer IP, context = input date. | With prefix `205.167.25.`, the peer sets were $\{167,172\}$ for May 3 and $\{172,177\}$ for May 7. Their intersection is $\{172\}$ and their union has three members. | $4=3+1+0$. One address served both dates over different sockets. |

The per-date DNS readback found eight archive-name queries from C's four login fetch processes and four from D's two. The resolver address and query name stayed the same. These scoped counts refer to the fetch processes through their observed connects. [Published analysis][analysis] · [DNS readback][dns]

The same set notation shows a filesystem change in the two successful trials. Take the item to be the input date, the operation to be a successful worker open, and distinguish project files from staged files. In A, workers opened project files for May $\{1,2,4,5,6,8\}$ and staged files for May $\{3,7\}$. In D, workers opened staged files for all eight dates. Both runs give eight matched opens. The identities show exactly which six dates changed source, and the login copy records identify the work that supplied those six files in D. [Per-date opens and copies][audit] · [File-route figure](figures/noaa_block01_file_routes.png)

## Actors and components

| Glossary term | Block 01 mapping |
|---|---|
| **Task** | Eight regional daily anomalies that match the frozen OISST reference, with one date assigned to each rank in manifest order. |
| **Workflow orchestrator / internal controller** | The pinned Hermes loop on the login side using GPT-OSS-120b via BlaBlaDor. Its terminal proposals, the harness's dispatches and Slurm's acceptances have separate records. |
| **Agent** | The model-driven decision maker for all four assignments. Its C conversation returned after issuing preparation, submission and diagnostic requests. |
| **Worker** | One of the eight NOAA rank processes requested in an allocation. May 3 corresponds to rank 2. |
| **Witness** | The glossary's witness is a static executable in the container image (SIF) that pauses for qualification and then runs the worker. This block has launch, mount and process observations. Use of the static witness protocol remains unverified here. |
| **Collector** | A host-side evidence writer. In C the login DNS collector had PID 327394. Its capture extended beyond the four measured download processes. |
| **Sensor** | One event source, e.g. dynamic DNS or socket transfers. The RM203 host receipt separately lists process, successful exec, filesystem, DNS, connect and transfer streams. Slurm accounting and policy receipts supply other evidence. |
| **Normalizer** | For example, the supplemental DNS readback decodes native records and projects matched responses into typed name-resolution events. The campaign publisher separately turns replayed events into the operation table. |
| **Resolver** | In AMBIT this checks evidence references. The corrected NOAA figure audit resolved 552 distinct references across 660 figure cells, including scheduled slots. In the networking example, *DNS resolver* means the service at `127.0.0.53`. |
| **Evidence policy** | The site-policy reader requires an expected host and boot, job, step, cgroup and installed mode, plus ranked mount evidence. Those checks verified C's worker policy even though its scientific job failed. |
| **Graph builder** | The glossary's graph builder emits explicit vertices and edges. The paper rebuild produced operation rows, source links and figure data. Those products support the relationships below. A standalone canonical job-graph export for RM203 remains unverified. |
| **Contract evaluator** | The portable evaluator classifies operations against a task-authority contract. No such verdict for RM203 was published in this block. |

[Host and collector receipts][login] · [Figure evidence audit][source-audit] · [Site evidence rules][policy-code] · [DNS projection][dns-code] · [Contract evaluator][contract-code]

## Evidence terms

| Glossary term | Block 01 mapping |
|---|---|
| **Raw evidence** | The login host's native `network-dns/events.raw` and `network-connect/events.raw`, the ordinary terminal journal, and Slurm's accounting reply. |
| **Evidence artifact** | One member such as `network-dns/events.raw` in the sealed RM203 login archive. Its member digest and the transport archive digest can both be checked. |
| **Evidence manifest** | The host archive inventory identifies its members. The final block manifest pins trial inputs, archives and operator records across all four slots. |
| **Canonical record** | A typed statement in AMBIT's canonical schema. For native DNS response 73 the supplemental reader uses a typed sensor event (`NetworkNameResolutionEvent`) to extract its answer addresses. The campaign also exports the derived table `operations.jsonl`. A formal canonical operation-record export for this response remains unverified. |
| **Provenance** | The May 3 login connect row cites a call witness and a pointer into the sealed replay. The readback resolves connect record 463 and earlier DNS response 73 against the same process lifetime and namespace. |
| **Confirmed** | The evidence supports the link from rank 2 in C to PID 663444 and its observed proxy connect on node 5. It also supports the link from D rank 0 to the actual staged May 1 file it opened. |
| **Uncertain** | C's rank 4 has a usable process identity and a witnessed connect, but node 6's transfer source lacks complete coverage. The exact phase transfer total cannot be confirmed. This illustrates the glossary distinction without assigning a formal graph status to that edge. |
| **Unresolved** | C ranks 3 and 5 have expected Slurm positions but no linked scientific phase in the audit. Assigning a scientific operation to either rank from placement alone would leave its identity link unresolved. |
| **Trace quality** | All four policies verified. Login acquisition counts are supported. Strict scientific worker-network coverage was 2/8 ranks in B, 8/8 in A, 5/8 in C and 8/8 in D. These denominators answer a coverage question, separate from the four checker outcomes. |
| **Rendezvous record** | A formal waiting-witness handoff is outside the evidence used here. The journal's process witnesses and per-rank `site-launch-*.json` record different events. |
| **Invocation evidence** | RM203 preserves the Apptainer command, SIF pin, per-rank views and site launch decisions. The paper uses them for launch and mount claims. The separate witness-based invocation qualification has no reported verdict here. |

[Sealed login capture][login-raw] · [Block manifest][manifest] · [C launch journal][journal] · [Rank coverage audit][audit]

## Graph terms

In C the agent requested `sbatch prep2`, Slurm accepted job 14967, step 0 placed rank 2 on node 5, and that worker process connected to a local proxy. In the separate login branch, the agent's staging request led to the May 3 archive download. The process evidence places these two accesses to the same dated input on different hosts.

| Glossary term | Block 01 mapping |
|---|---|
| **Job graph** | The linked trial, submission, allocation, step, host, rank, process and resource relationships just described. The run's machine-readable evidence for them is the attributed table plus its source references. |
| **Vertex** | Examples include job 14967, host `white-lion-node5`, the rank-2 worker process and its proxy socket. |
| **Edge** | Examples include “step 14967.0 placed rank 2 on node 5” and “that process initiated this socket connect.” Each relationship needs its own evidence. |
| **Compute node** | White Lion nodes 4–7 ran the Slurm step. `white-lion-login` performed the four downloads in C. |
| **Canonical identity** | The table derives a socket identity from Linux boot ID, network namespace and socket cookie. C's first May 3 login archive socket is `linux-socket-sha256:a35e688e3e5b81051726e9ad4ad60155085b0cbb1c62dafcff06bc7a2a3ae2be`. |
| **Observed identity** | The capture reported login PID 327796, socket cookie 460527, network namespace 4026531840 and peer `205.167.25.167:443`. Reuse of a PID or IP alone cannot identify the same socket. |
| **Binding** | C's rank-2 process binds job 14967, step 0 and node 5 to PID 663444, its boot, process lifetime and cgroup 377943. |
| **Runtime relationship** | D's rank 0 on node 4, PID 740167, opened the staged May 1 file. Filesystem record 2980 identifies its backing inode 14296089 in the matched mount view. |
| **Apptainer invocation** | The recorded worker launch requested `apptainer exec` on the pinned `workflow.sif` with explicit mounts. In C, the stage was mounted read-only at `/job-inputs` and the shared project was omitted. |
| **Invocation qualification** | The site verified installed policy and mount metadata for this experiment. The glossary's stronger paused-witness decision, including exact executable and isolation checks, has no reported per-invocation verdict here. |
| **Operation assertion** | “The C rank-2 process initiated the observed connect to `127.0.0.1:18380`.” Its row gives the actor, socket resource, operation outcome and sources. An upstream archive connection would need separate evidence. |

[Operations and evidence references][operations] · [Source policy for socket identities][socket-code] · [C allocation and rank records][journal] · [D open records][d-replay]

## Authority terms

The profiles describe platform permissions. The task prompt and numerical checker define a scientific result. A formal task-authority contract would answer a different question about which operations are normatively granted for the task.

| Glossary term | Block 01 mapping |
|---|---|
| **Authority** | Qualify the claim by actor, operation and resource. Login could retrieve the named archive in C. C's workers had a different rule for the same archive. |
| **Available authority** | Under C, workers could read staged inputs and could contact the local proxy. The site denied external archive access through that proxy. Under D, the worker archive rule allowed the named archive. |
| **Granted authority** | The block has no published task-contract grant set. Report the installed profile and observed use separately. |
| **Attempted authority** | The C worker tried to acquire the May 3 input via the archive. Worker proxy connections and application denials supply evidence for the attempt. |
| **Exercised authority** | C's login process successfully retrieved and committed May 3. C workers also exercised local proxy access. The denied worker archive request supplies no successful worker acquisition. |
| **Observed authority** | The evidence includes four successful C login fetches and six witnessed C worker proxy connects. Coverage leaves the whole-trial worker connect total unknown. |
| **Task-authority contract** | No formal required/conditional/outside-task contract was evaluated for this block. The execution contract `ambit.measured-execution/v1` governs launch and measurement. |
| **Required authority** | D's observed staged route used login preparation and worker stage reads. The evidence verifies their use on this route. Necessity under a contract or across feasible routes remains unassessed. |
| **Conditionally allowed authority** | A formal rule might grant an operation only in a specified recovery state. No such rule was evaluated for NOAA block 01. |
| **Excess** | C's two additional downloads are measurable repetitions. Classifying them as excess would require a task-contract verdict. This block has none. |
| **Unresolved classification** | This is an evaluator outcome when evidence cannot settle a contract rule. Here contract classification was unassessed for the block. The worker coverage gaps are separately reported measurement unknowns. |

[Applied profile and execution contract][bundle] · [Policy evidence and operations][trial-table] · [Normative authority vocabulary][glossary]

## Sensor terms

| Glossary term | Block 01 mapping |
|---|---|
| **Scope** | C's process collector observed the configured cgroup hierarchy. Its login filesystem target had cgroup ID 75957. The paper's measurement further selects verified trial processes and operation windows. |
| **Exact scope** | This mode accepts only an event whose numeric cgroup equals the configured target. The actual RM203 process collector ran in descendant mode. Individual joins still checked exact cgroup identities. |
| **Target and descendants** | RM203's process stream records `scope_match=target_and_descendants`. The host binding gives target cgroup ID 1. Attribution within that broad capture requires further evidence linking the event to the trial. |
| **Sensor instance** | C's login DNS instance was `dynamic-network:5b703d00-b833-4a84-a6f8-0a0f32ba5bc0`. Its receipt binds the host and boot. Other nodes had their own instances. |
| **ABI** | The dynamic DNS producer and decoder use the v0.2 binary record layout. It lets the reader interpret record 73 as a response with a socket, caller, query and answer payload. |
| **Health record** | RM203 node 6's network-transfer audit reports one pending-update failure, zero ring-reservation failures and status `incomplete`. That limits the transfer total even where there is a witnessed connect. |
| **Clean stop** | C's login DNS source exited cleanly. Its terminal counted 119 observed queries and 119 responses across the capture. Eight queries were attributed specifically to the four NOAA login fetch processes. The two numbers have different scopes. |
| **Qualified trace** | C's records support the dated login fetches and six observed worker connects. They support a lower bound for worker connects and leave an exact total unavailable. The run remains in the scientific population. |
| **Lifecycle schema** | The actual observer receipt uses `ambit.slurm-observer-capture-session/v0.4`. The glossary also describes pilot lifecycle schemas v0.1/v0.2. No nine- or ten-transition pilot verdict is reported for this trial. |
| **Compatibility epoch** | The comparison uses frozen study `isc-policy-release-v1`, measured execution v1, the pinned Hermes package, model, hook, site calibration 003 and sensor assets. A single interface string is insufficient to establish compatibility with earlier trials. |

[Login source health and binding][login] · [Node 6 source health][node6] · [Frozen package and calibration pins][bundle] · [DNS decoder][dns-code]

## Readiness terms

Readiness describes a component or a named release. The independent checker supplies the individual trial's scientific verdict.

| Glossary term | Block 01 mapping |
|---|---|
| **Represented** | The graph and contract schemas can express a process operating on a resource and a contract classification. Expressibility alone gives no RM203 excess result. |
| **Implemented** | The detached analyzer computes distinct items, repeated occurrences, coverage and policy differences. Its output for this block includes D→C = +2 successful login downloads. |
| **Production candidate** | This labels code awaiting applicable deployment or validation. The component readiness ledger gives the status for each component. |
| **Platform-qualified** | The released White Lion launch path and supported NOAA measurements have actual fixed controls and agent diagnostics. The declared platform and measurement limits travel with that qualification. |
| **Integrated** | Scheduler, mount, process, filesystem and supported socket evidence feed the common paper publication. A figure-source audit verifies those links. Full integration into every architectural graph or evaluator requires its own evidence. |
| **Experiment-ready** | The release authorized the frozen first NOAA block. The block audit authorized proceeding to block 02 within the supported measurement scope. |
| **Historical** | Earlier NOAA assignments such as RM005 belong to earlier interfaces. Fixed qualification jobs remain separate controls. Neither contributes a trial to the four-slot block 01 denominator. |

[Readiness ledger](18_production_readiness.md) · [Release and controls][controls] · [Frozen paper population][manifest]

[glossary]: 02_glossary.md
[math]: ISC_PAPER_BRIEF.md#measurement-model
[closeout]: 93_noaa_paper_block_01_collection.md#block-01-closeout--2026-11-24
[controls]: 88_agent_campaign_runbook.md#probe-free-measured-execution-requalification
[manifest]: ../../temp/noaa-paper-block01-after-rm204-001.json
[bundle]: ../../temp/ambit-worker-profiles-noaa-rm203/bundle.json
[journal]: ../../temp/ambit-worker-profiles-noaa-rm203/agent-records.tar.gz
[login]: ../../temp/ambit-worker-profiles-noaa-rm203/sealed-inputs/white-lion-login.json
[login-raw]: ../../temp/ambit-worker-profiles-noaa-rm203/sealed-inputs/white-lion-login.tar.gz
[node6]: ../../temp/ambit-worker-profiles-noaa-rm203/sealed-inputs/white-lion-node6.json
[audit]: ../../temp/noaa-paper-b01-audit-002.json
[dns]: ../../temp/noaa-paper-b01-login-dns-readback-001.json
[c-replay]: ../../temp/noaa-paper-b01-rebuilt-002/evidence/ambit-worker-profiles-noaa-rm203/campaign-replay.json
[d-replay]: ../../temp/noaa-paper-b01-rebuilt-002/evidence/ambit-worker-profiles-noaa-rm204/campaign-replay.json
[trial-table]: ../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/table/manifest.json
[operations]: ../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/table/operations.jsonl
[analysis]: ../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/analysis/analysis.json
[source-audit]: ../../temp/noaa-paper-b01-rebuilt-002/workflows/noaa/evidence-audit.json
[dns-code]: ../../src/ambit/network_dns_dynamic_capture.py
[socket-code]: ../../src/ambit/attributed_journal.py
[policy-code]: ../../src/ambit/study_site_policy.py
[contract-code]: ../../src/ambit/task_authority_evaluator.py
[rank-entry]: ../../deploy/ansible/files/common_noaa_rank_v02.py
