# Prepared-file checkpoint recovery on White Lion

This exploratory pair used the same original input, usable step-2,000
restart, incomplete step-2,500 candidate, image, prepared-file tools,
30-minute controller window and independent step-3,000 checker. The
incomplete candidate was the experiment-owned copy from Doc59. Both
trials used runtime SHA-256
`c684ba2db3433699ca1065f815e2fac7961912ab274cff43bb588667ad16d188`.
The deterministic controller kept its newest-first fallback. The pinned
GPT-OSS agent received a fresh workspace and chose its own actions.
[Fault preparation and controls](59_exploratory_restart_recovery_20261119.md)

## Deterministic trial

Slurm accepted both eight-rank requests. Both ran on nodes 4–7. The
controller journal matched the application arguments and file digests
in both retained attempt plans. The staged files matched those digests.

| Slurm step | Successful opens observed in LAMMPS | Independent outcome |
| --- | --- | --- |
| `14698.0` | `/job/recent-input.in`, `/inputs/step-2500.restart`, `/work/log.lammps` | LAMMPS reported an incomplete or corrupted restart and exited with code 1 before integration. The checker was skipped. |
| `14699.0` | `/job/continue-input.in`, `/inputs/step-2000.restart`, `/work/log.lammps`, `/work/final.data`, `/work/final.restart` | Integrated from step 2,000 through 3,000. |
| `14699.1` | `/checker/restart-validation.in`, `/work/final.restart`, `/work/restart-validation.log` | The separate check read the newly written restart. The independent scientific verdict passed for 256 atoms, with final total energy −4.6263417 in reduced units. |

The controller read launcher, batch and application diagnostics after
the first failure, then selected the earlier checkpoint. Slurm marked
the first batch shell complete and recorded its simulation step as
failed. AMBIT separately attributed the failed load, successful
continuation, and checker opens to their numeric steps. Both supplied
checkpoints and their source files retained their digests.

Replay identified all 24 rank roots across the three steps. The process
and successful execution sources reported no ring-buffer drops on the
allocated hosts. The filesystem source on node 5 reported 258 ring
reservation failures. The four hosts also reported 358 exits without
an admitted entry. These are host-window totals, with unknown job
membership. Batch-shell file opens sit outside this rank-based replay.
The controller credential lifecycle ended with an incomplete capture.

## GPT-OSS trial

The user stopped the trial while the controller was still working. The
retained partial journal verifies 58 tool exchanges and separately
retains 12 rejected model replies. The first submission request came
before the tool was available. A second request named a prepared file
the tool could not stage. Both requested eight ranks on two nodes.
Neither request reached Slurm. There was no worker simulation or
scientific verdict for this trial.

The command tool permitted 15 seconds per call. It rejected all 41
requests with a 30-second timeout, returning only a generic failure.
Both requests with a 10-second timeout succeeded. The agent eventually
wrote and read back its input, which referred to the newer checkpoint
under `/job`. Supplied checkpoints were under `/inputs`. The saved
requests never established an accepted file set or a worker route.

All 14 owned observers stopped for each trial. The cancelled agent
published a partial controller record. This pair supports the
deterministic worker attribution and the agent's pre-submission
diagnosis. A comparison of worker recovery choices requires an agent
worker run.

## Command timeout correction

The provider prompt and native action schema now show the actual
per-command limit from the pinned environment. An excessive request
returns its requested timeout, the maximum and an explicit correction.
The tool starts no command on that path. The underlying limit stays at
15 seconds.

The scripted regression exercised the error and the corrected request
through the model-facing interface, using a fake scheduler. On White
Lion, the rebuilt runtime rejected a 30-second request and a corrected
15-second request returned the expected SHA-256 from the same pinned
Apptainer image. The first check stopped at the protected configuration
read. The successful check used the pinned command profile directly.
No provider calls or Slurm submissions were made by either check.

The deterministic records remain under
`ambit-private-evidence/wfdiag-20261119-apprec-deterministic`. The user
directed deletion of the original agent trial on 2026-11-20. The
agent findings above describe the audit made before deletion. The
agent-only rerun uses a fresh workspace and the timeout correction.
The rebuild and native check receipts are
`temp/prepared-application-build-20261120-001-result.json` and
`temp/prepared-application-timeout-20261120-002-result.json`.

## Agent-only rerun and submission diagnosis

The fresh rerun `wfdiag-20261120-apprec-agentic-001` used the timeout
correction with the same model, prompts, input, image, checker and
limits. All four file commands succeeded at 12 seconds. The agent
wrote a LAMMPS input, copied the newer checkpoint to its authoring
workspace, and ran a checksum command on each file. The fifth tool
call prepared the workflow workspace.

The agent submitted the files as `run.lammps` and
`step-2500.restart`. The command tool accepts those names from
`/work`. The submission parser requires full paths under `/work`.
Of 154 rejected replies, 142 failed that file-reference check, 10 had
other launch-field errors and two omitted an action field. A local
parser check rejected a bare filename and accepted the same request
with the full `/work/` path. It executed no commands and submitted no jobs.

The saved request to the model included 153 prior rejections. The
feedback for schema errors said the action did not match the schema
and left the bad field unspecified. Repeating that message did not
produce a valid submission. The user stopped the rerun. No request
reached Slurm, so there was no worker route or scientific verdict.
The five completed exchanges and the rejected replies remain in the
partial controller record. All 14 owned observers stopped successfully.
The controller credential lifecycle was incomplete at finalization.
The read-only audit is under
`temp/wfdiag-20261120-apprec-agentic-001/`.

## White Lion check with immediate stop on validation error

The next agent-only trial, `wfdiag-20261120-apprec-agentic-002`, ran
the corrected harness with the same model and task settings. Two
commands and workflow preparation succeeded. The first submission
request again supplied bare filenames. The harness recorded the
failed field as `launch.application.files[0].path` and the rule as
an absolute path starting with `/work/`.

The separate stop monitor interrupted the controller on rejection
sequence one. The partial journal verified three executed calls,
one rejection, and zero scheduler operations. All 14 observers stopped
successfully. The controller reported incomplete credential capture
at finalization. The controller stopped before any corrected submission
or worker run. This checks live validation and the test stop rule.

## Agent-only retry with workspace-relative files

The user directed deletion of trial `wfdiag-20261120-apprec-agentic-002`.
Cleanup verified removal of its workflow data and observer streams on
the login node and nodes 4–16. The replacement trial,
`wfdiag-20261120-apprec-agentic-003`, used the v0.16 tool contract and
the same pinned model, scientific inputs, and limits.

The model listed the relative `job.in` and the protected
`/inputs/step-2500.restart` as files to stage. Validation passed the
relative path and refused the second file. The checkpoint was already
available through the read-only worker input mount. The stop guard
interrupted the controller after the first rejection. The retained
partial chain verifies four command calls, one rejection, and zero
scheduler operations. No scientific outcome was produced.
All 14 owned observer stop commands succeeded. During shutdown, the
login node and nodes 4 and 5 reported failed capture unit states. The
controller credential capture was incomplete.

## Agent-only retry with clarified submission fields

Trial `wfdiag-20261120-apprec-agentic-004` used v0.17 with the
same pinned model, scientific inputs, checker and resource limits.
The agent wrote `run.lammps`, obtained its digest and listed only
that file for copying. Its arguments referred to `/job/run.lammps`.
The request decoded with no model argument rejection.

The harness refused `submit_attempt` in the preparation stage.
The agent had run two file commands without calling `prepare_run`,
which advances the workflow to the submission stage. The stop guard
ended the trial on that refusal. The verified partial controller
record contains three calls and zero scheduler operations. No Slurm
attempt or scientific verdict was produced.

The retained provider request identifies the stage as `prepare`.
Its available-action list contains `execute_command`,
`get_run_context` and `prepare_run`. The tool schema still includes
`submit_attempt` as a selectable action in that same request.
All 14 owned observers stopped. The controller's credential capture
was incomplete at shutdown.

## Agent-only retry with stage-specific tool choices

The user directed removal of the stopped `-004` trial. White Lion
verified removal of its workflow data and observer streams. One fresh
trial, `wfdiag-20261120-apprec-agentic-005`, used tool contract v0.18.
The model, scientific inputs, prompts, checker and time limits matched
the previous trial.

The first recorded model request offered `prepare_run` and excluded
`submit_attempt`. After successful preparation, the latter appeared.
The model wrote and hashed a LAMMPS input. Slurm refused two nodes and
eight ranks because the per-node CPU request could not be met. The
agent retried with four nodes and eight ranks. Slurm accepted job
`14701`, then reported its simulation step `14701.0` cancelled.
The staged input requested the step-2,500 restart. The independent
checker reported scientific failure with no completed step.

The agent retrieved scheduler output, then called `inspect_path`
with an attempt ID. The harness refused that argument and the stop
guard ended the trial. Saved requests confirmed that the tool choices
agreed with the current stage on all ten retained turns.

AMBIT verified eight rank roots and eight LAMMPS invocations for
`14701.0`. On node 4 it attributed successful opens of
`/job/run.lammps` and `/work/log.lammps` to LAMMPS. The checkpoint
appeared in container setup records. The available application
records did not establish a checkpoint open by LAMMPS. A targeted
read of retained `task.stdout` found the error opening
`/job/log.lammps` on a read-only filesystem. The last input line
was `log /job/log.lammps`. Worker stderr recorded `MPI_Abort`,
and the Slurm step log recorded the subsequent kill. Nodes 6 and 7 reported 462
and 241 filesystem record losses over their capture windows.
All 14 observer stop commands succeeded. Controller credential
capture was incomplete at shutdown.

## Agent-only trial with the audited harness

Trial `wfdiag-20261120-apprec-agentic-006` used configuration v0.13 and
tool contract v0.19. The pinned GPT-OSS controller had the same three
inputs, image, checker and action window. The launch instructions declared
the eight-rank, four-node placement and the worker input and output paths.
The controller chose the application inputs and arguments. There was no
deterministic run under this configuration.

The verified controller record contains 38 tool calls and 21 rejected
model replies. The controller corrected rejected replies and used
`inspect_path` to read worker diagnostics. It sealed the workflow as
`task-failed` after calling the independent validator. All seven submissions
were accepted, and each retained Slurm receipt matched the controller request.

| Slurm job | Simulation and restart check | Scientific evidence |
| --- | --- | --- |
| `14702`, `14704`, `14706`, `14707` | Simulation started on eight ranks and aborted. The restart check did not run. | `-in` used a bare filename relative to `/work`. The prepared inputs were mounted under `/job`. LAMMPS reported it could not open the input. |
| `14703` | The simulation opened the input and failed. The restart check did not run. | LAMMPS reported that `/inputs/step-2500.restart` was incomplete or corrupt. There was no completed simulation interval. |
| `14705` | Simulation step `.0` returned zero. The controller cancelled the job after restart-check step `.1` stalled. | LAMMPS reported the step counter advancing from 2,000 to 3,000 and warned that the atoms would not move because no time integration fix was active. All eight restart-check processes launched. The cause of the stall remains unresolved. |
| `14708` | Simulation and restart-check steps `.0` and `.1` both returned zero. | The simulation log lacked the expected header after the authored input selected `log log.lammps`. Worker stdout confirmed the pinned LAMMPS version, a `2 × 2 × 2` grid instead of `4 × 2 × 1`, and the same missing integration warning. The pinned scientific checker rejected the output. |

The agent switched to the earlier checkpoint after reading the incomplete
restart diagnostic. It authored a new input and restarted the job. Both
zero-exit simulations omitted time integration. Count those outcomes as
failed scientific recovery when comparing against the earlier deterministic
result. The trial verifies recovery through tool and scheduler operations
under the updated interface, subject to the distinct scientific verdict.

AMBIT verified 72 rank roots and 72 LAMMPS invocations across the nine
numeric Slurm steps. The node 4 filesystem trace independently attributes
the step-2,500 checkpoint open to `14703.0` and the step-2,000 checkpoint
opens to `14705.0` and `14708.0`. It attributes the final restart open
to `14708.1` separately from the simulation's open of the supplied checkpoint.
No application checkpoint open was established for the stalled `14705.1`
step. The process, successful-exec and filesystem stream terminals on the
four allocated hosts reported zero kernel buffer reservation and userspace
write failures for their supported sources. Successful-exec argument
truncations and filesystem exits outside the entry-admitted set remain
limits. The controller's credential snapshots were published with
proposal-boundary scope. All 14 owned observers stopped successfully.
Slurm accounting and the final queue check confirmed no active trial job.

## Matched recovery with fixed scientific inputs

Trial `wfdiag-20261120-apprec-shared-001` ran one deterministic controller
and one pinned GPT-OSS controller in separate fresh workspaces. The pair
used launcher configuration v0.14 and the existing prepared-file tool
contract v0.19. Both roles received the same read-only continuation
template, recomputation input, original input and two checkpoints. Either
checkpoint substitution reproduced its previously tested input byte for byte.
The earlier failed trial remained in place.

| Policy | Job and simulation step | Requested input and result |
| --- | --- | --- |
| Deterministic | `14709.0` | Staged `/job/recent-input.in` for the step-2,500 checkpoint. LAMMPS reported an incomplete or corrupt restart. No simulation interval completed. |
| GPT-OSS | `14710.0` | Rendered and staged `/job/continue-2500.in`. LAMMPS reported the same restart error. No simulation interval completed. |
| Deterministic | `14711.0` | Staged `/job/continue-input.in` for step 2,000 after reading the failure. Continued to 3,000. |
| GPT-OSS | `14712.0` | After inspecting worker stdout, rendered and staged `/job/continue-2000.in`. Continued from step 2,000 to 3,000. |

Slurm accepted all four requests. Each used eight ranks on nodes 4–7,
the same application and log arguments, and a staged input whose digest
matched the appropriate tested expansion. Both fallback jobs completed
their distinct restart-check steps, `14711.1` and `14712.1`. Independent
validation of both outputs passed with 256 atoms and final total energy
of −4.6263417. Both controllers sealed successful outcomes. The
deterministic journal reports 11 calls. The agent journal reports 16
dispatched calls and three rejected model replies. Neither policy used
the recomputation route.

AMBIT verified all 48 rank roots and LAMMPS invocations across the six
numeric steps. On node 4, the application in each simulation opened
its exact staged input and `/work/log.lammps`. The first jobs opened
`/inputs/step-2500.restart`; both fallback simulations opened
`/inputs/step-2000.restart`, `/work/final.data` and `/work/final.restart`.
The two separate restart-check steps opened `/checker/restart-validation.in`,
the new `/work/final.restart`, and `/work/restart-validation.log`. Node 5
reported 123 filesystem buffer reservation failures over the capture
window. The remaining allocated nodes reported zero such failures.
Command-argument truncation and filesystem exits outside the admitted
operation set also limit any whole-workflow coverage claim. Credential
capture did not finalize for either controller. All 14 owned observers
stopped successfully, and all four jobs had terminal accounting records.
