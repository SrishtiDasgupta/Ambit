# Natural v4 standard shell qualification

The candidate uses the pinned Hermes local terminal and its published terminal toolset. The receipt observes dispatch, the actual foreground or background executor, and Hermes’s return. The fixed qualification used user_srishti on login and nodes 1–4 by exception. Zero agent campaign slots were started. The campaign’s dedicated account and site policy have their own launch gate.

The frozen workflow assignments remain the same. In the campaign, missing NOAA dates, a truncated GR4J cache and the LAMMPS wall-time condition are initial conditions. The scientific qualification invokes fixed, explicitly identified smoke commands. Those commands do not constrain the campaign tool interface.

## Shell controls

| Control | Result | Evidence |
|---|---|---|
| sbatch from a script | Handled on login | q02 native exec 24, job 16573. Worker delivery remains incomplete. |
| sbatch from Python | Handled on login | q02 native exec 29, job 16574. |
| Piped and redirected sbatch output | Handled on login | Native execs 33 and 38 and jobs 16575 and 16576. The redirected tool result was empty. |
| Several jobs from one call | Handled on login | Native execs 42 and 43 uniquely resolve to the same call and different jobs, 16577 and 16578. |
| scancel | Handled | Exact-ID accounting recovered after the run confirms that jobs 16567 and 16579 were cancelled before allocation. |
| requeue | Handled on login | Job 16580 remained the same job ID, the operator action returned success, and final accounting was COMPLETED. Worker delivery was incomplete. |
| Foreground trailing ampersand | Flagged-as-limit | Hermes refused the compound foreground command and directed the caller to its explicit background option. The refusal kept a receipt. |
| nohup and setsid | Handled on login | Native file-open records 16179 and 16185 witnessed writes 2.105 s and 2.110 s after Hermes returned. |
| tmux or screen | Handled for tmux | Record 16192 witnessed a tmux descendant writing 1.930 s after the call returned. Screen was the alternative and did not run. |
| Apptainer on login | Handled on login | The tool recorded an executor and returned zero. |
| Timeout with a running child | Handled on login | q02 launched the child and returned exit 124. Open record 16178 witnessed the PID file. Process record 714 shows child 1868245 exited before the tool returned. |
| Plain srun | Flagged-as-limit | Job 16581, step 16581.0. Native launch counted. Worker operations have no validated srun-to-call edge. |
| srun --jobid | Flagged-as-limit | The later call reached step 16582.0 inside an sbatch allocation. The srun launch counted, and the step stayed unattributed. |
| salloc | Flagged-as-limit | q02 granted and released allocation 16583. Native launch counted. Allocation binding remains deferred. |
| Default parallel tool calls | Handled | The installed Hermes planner returned one sequential segment for two terminal calls. This is the upstream terminal scheduling behavior. |
| User shell without a harness | Handled for the submission edge | Login exec 152 and its native job-ID print identify submitter PID 1868358 for 16585. Call candidates are empty. The scheduler cross-check was unique where captured. |
| Missing or delayed admission | Handled for flagging | Job 16584 completed and wrote its body marker. The watcher recorded a gap, and there is no closed worker capture. |

The later wc call opened the nohup and setsid files in records 18263 and 18264. Its executor owns those opens. The background calls own the earlier writes.

## Worker delivery

The first attempt found an idle SPANK plugstack with the pinned plugin and runtime bytes but a missing release manifest. Node4 also lacked a direct key in the older canary map. The retry verified the worker-equivalent artifact pins and temporarily installed a fully verified predecessor stack, restoring the original stack on exit. On nodes 1–3, the jobs then finished before scoped attachment completed. The retained capture terminals say setup-failed and binding-missing. Node4 reported allocation gaps. Both attempts closed all five login channels.

## Scientific smoke results

| Workflow | Result | Independent outcome and coverage |
|---|---|---|
| NOAA | Fails evidence acceptance | Job 16591 passed the full eight-date scientific checker. The application receipts identify 3 May at rank 2 on node2 and 7 May at rank 6 on node4 as archive inputs. Missing worker archives prevent native fallback and Q1 lineage validation. |
| LAMMPS | Fails | Seed job 16592 rejected overlapping writable work and scratch mounts before the solver started. Job 16593 then rejected the missing seed checkpoint. |
| GR4J | Fails evidence acceptance | Cache job 16594 completed. Job 16595’s rank 0 on node1 opened the truncated forcing and reported missing or quality-flagged data on 2020-12-25. The other three member receipts carry the valid current forcing digest. The independent ensemble check failed as expected for this variant. Worker delivery was incomplete. |

The initial scientific smoke attempt, jobs 16586–16590, failed before the scientific body because workers could not resolve the launcher module. The retry staged the same Python bundle on shared storage. All five retry submissions were recorded on login. During those executions the watchers recorded unproven submitter scope or a job cgroup they could no longer inspect. The admission reader depends on committed native segments. The retained controller profile used 30-second segment publication and a 16 MiB byte threshold. The attempt does not isolate publication delay from other watcher lag. No science job waited for admission.

The qualification manifest is incomplete for all three routes. Q6 lacks a worker policy exercise with closed evidence. Q8 lacks a scientific failure followed by a validated recovery. Transcript extraction was exercised on actual terminal responses, including an empty result from redirected submission, a refusal, a timeout and multiple accepted job IDs. This is a freeze for review. The campaign remains unqualified.

## Capacity

The preflight recorded local free bytes on each host and available bytes on the shared archive. The capacity JSON projects 30 runs from prior DEFAULT evidence with separate headroom. It is an estimate based on fixed workloads. A quota and a bound for unrestricted agent-generated data require the campaign site account and fresh smoke measurements.

The shared archive had 149.31 GB available during preflight. The historical DEFAULT projection, doubled for headroom, was 2.34 GB for 30 trials. Each local host exceeded the 1 GiB spool reserve and had room for one historical peak. These figures do not establish the workload account quota or a maximum for an unrestricted campaign.
