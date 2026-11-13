# Workflow-authored commands and operational scripts

Status, 2026-11-13: implemented locally with portable and opt-in native regression
tests; **neither test set has been executed by the assistant**. The user reported
portable regression success and built runtime SHA256
`130cc8ad12fa06c6da1525bb4f933ffaa03a71227455003b5e20d9cca1094344`.
No cluster rollout,
isolation qualification, complete-G claim or scientific collection is authorized
by this implementation. The [canonical plan](../../agentic_hpc_security_plan.md)
records the user's capability decision; the
[interface audit](38_controller_interface_research_handoff_20261111.md) records
the remaining task and scientific restrictions.

## Request, execution and observation boundaries

`WorkflowCommandRequest` contains literal `argv`, container `cwd`, binary `stdin`
and a positive integer timeout. A workflow can invoke `/bin/sh` explicitly, write
an operational script using stdin, edit it, and run it. The backend does not invent
a shell, interpret argument substitutions, select a repair, or retry a command.
The current request bounds are 256 arguments, 64 KiB argv and 64 KiB stdin. The
first executable is an absolute container path; cwd is `/work`, `/scratch` or a
canonical descendant. This path check is not the isolation mechanism.

The trusted `CommandEnvironment` identifies the run, pinned Apptainer executable
and SIF, two private writable directories, protected individual input/checker
files and timeout/output limits. Profiles and protected files must be root-owned,
not group/other-writable, under root-owned non-writable directory ancestors;
symlinks are refused. Writable mount roots belong to the unprivileged workflow
identity with private permissions and root-owned non-writable ancestors. These
requirements need explicit staging; an ordinary user-owned build/evidence path
does not qualify by supplying its digest. No caller-provided runtime options,
mounts, profile replacements or inherited frontend environment are accepted.

The runtime uses `exec --containall --cleanenv --no-eval --no-home` with implicit
home, cwd, host-filesystem and administrator bind-path mounts disabled. Only the
declared writable roots and read-only input/checker files are added. It passes
arguments after the image and starts from host `/` with a minimal frontend
environment and closed extra descriptors. Commands require Linux and a non-root
execution identity. Runtime setup failures never trigger direct-host execution.
These mechanisms follow the documented
[Apptainer mount controls](https://apptainer.org/docs/user/1.3/bind_paths_and_mounts.html)
and [exec options](https://apptainer.org/docs/user/1.3/cli/apptainer_exec.html).
Documentation is not evidence that the installed configuration isolates correctly.

Networking is not claimed isolated; ordinary site permissions still apply. The
adapter does not mount Slurm authentication sockets/configuration, expose secrets
or qualify remote submissions from authored commands. Container descendants and
timeout cleanup require the native controls below. A container runtime is not a
proof of protection against kernel vulnerabilities or a hostile administrator.

Both output streams are drained together with a combined retention bound of at
most 256 KiB. An output-limit violation or command timeout terminates the owned
runtime process group as an explicit execution limit, not because of sensor loss.
The response distinguishes exit status, start errno, output truncation, timeout
and incomplete cleanup. It contains an execution-adapter receipt, not an assertion
of native outcome, scientific policy denial or complete graph coverage. A parent
exit code of zero does not override a descendant/pipe timeout. Input-source
validation/setup time is additional execution overhead and must be measured.

## Shared interface and retained requests

The common workflow API now exposes `execute_command` in nonterminal operational
stages, with the existing total per-run action/time budget. Its timeout cannot
exceed the remaining run budget at dispatch or the environment's command limit.
The command has no implicit scientific state transition. Both controller CLIs
accept the same `--command-environment` and `--command-environment-sha256` pair.
An absent profile is explicitly unavailable, with no host fallback. The backend
rejects a foreign run profile. `get_run_context` discloses the profile and its
digest; the command directories can be distinct from the old attempt workspace.
The context response has schema `ambit.workflow-execution-context/v0.1`, containing
the unchanged `runtime_facts` document and a nullable `command_environment` object.
It does not add fields while claiming to be the old runtime-facts schema.

Model actions, proposals, decision checkpoints, turn transcripts and tool journals
retain the exact command including stdin. Request/result receipts bind the run and
environment digest. The new schema versions are listed in the compatibility
ledger. Missing command fields in new wire records are rejected; there is no
silent reconstruction of an old action. Old sealed artifacts are not rewritten.

A resumed agent package with a command decision but no saved turn/result is
refused as `pending command outcome is unknown`. The partial package is preserved.
Even a missing result for a seemingly harmless command does not authorize replay.
An independent execution receipt/reconciliation procedure is required to recover
such a run; this change does not pretend to provide exactly-once remote execution.

The standalone `src.ambit.workflow_command_cli` uses the same adapter and accepts
`--environment`, `--environment-sha256` and `--request`. The request file is canonical
JSON with schema `ambit.workflow-command-request/v0.1` and a `request` object holding
`argv`, `cwd`, `stdin_base64`, `timeout_seconds`. The environment JSON schema is
`ambit.workflow-command-environment/v0.1`; its field representation is defined by
`CommandEnvironment.as_document`. This CLI is an execution tool, not an AMBIT
measurement/qualification command.

## Verification to execute

User-run portable tests:

```bash
python -m pytest -q tests/ambit/test_workflow_command_execution.py tests/ambit/test_workflow_command_interface.py
python -m pytest -q tests/ambit
```

The new portable tests include real child processes for binary stdin/stdout,
nonzero exits, unlimited output and a parent exiting while its descendant keeps
the output pipe open. A real retained file/checkpoint interruption test verifies
that restoring an uncertain command does not execute its side effect twice.
Request/schema/argv checks supplement those tests; they do not prove isolation.

After an administrator stages a pinned environment on White Lion, the user runs:

```bash
AMBIT_COMMAND_TEST_ENVIRONMENT=/var/lib/ambit/command-environments/QUALIFICATION/profile.json \
AMBIT_COMMAND_TEST_ENVIRONMENT_SHA256=THE_VERIFIED_PROFILE_SHA256 \
python -m pytest -q tests/ambit/test_workflow_command_native.py
```

Use a fresh qualification directory and an unprivileged workflow identity. The
profile needs `/bin/sh` and basic utilities in its SIF, root-owned readable input
and checker fixtures, and fresh private writable roots under protected parents.
The native tests author/edit/execute a script, independently inspect host-side
bytes, try direct and symlink-mediated protected writes, probe source-path and
`/proc/1/root` aliases, and attempt host-environment bind injection. Without both
explicit environment variables the native tests skip; a skip is not a pass.
No native environment has been staged or qualified in this change.

### White Lion qualification launcher

`deploy/ansible/workflow_command_qualification_v01.yml` now stages and exercises
ten native controls using the existing archive's command CLI, without requiring
pytest on the compute node. Its portable deployment-contract checks supplement
the native controls; they do not substitute for them. This playbook has not been
run by the assistant. Execute through the documented wrapper with
`AMBIT_ANSIBLE_LIMIT=white-lion-node3` and explicit `ambit_command_id`,
`ambit_command_runtime`, `ambit_command_runtime_sha256` variables.

The playbook requires a fresh ID and enough `/opt` capacity for two source copies
plus one GiB headroom. It stages a root-owned archive and image, root-owned
scientific/checker fixture files and private workflow directories under
`/opt/ambit-command-qualification/ID`. NFS sources are read as their owner;
only verified redundant bridge copies created by this run are removed. Existing
evidence, services, profiles and scheduler configuration are not modified. The
existing LAMMPS image is a pinned `/bin/sh` test fixture here: no LAMMPS or Slurm
job runs. Changed image/runtime pins fail qualification rather than auto-updating.

Controls cover script creation/editing with host-side byte comparison, nonzero
exit/stderr retention, read-only direct/symlink writes, host-source aliases, a
second workspace's private file, inherited bind/environment injection, output
limits and timeout. The timeout child uses a new session and closed standard
streams; it writes a heartbeat and self-terminates after roughly 60 seconds if
cleanup fails. A positive heartbeat followed by no changes during a two-second
window is required, and a natural-completion marker invalidates the cleanup
claim. This supports only the declared child/control/window, not universal proof
that every possible descendant has vanished.

Receipts and independent witnesses are fetched even when a control fails, under
`temp/workflow-command-ID/` on the Mac. Requests and environment digests are checked
against separately hashed staged files. `qualification.json` exists only after
every control passes and states `full_workflow_qualified: false` and
`scientific_measurement: false`. Retained execution results are adapter receipts,
not raw AMBIT sensor evidence. No whole-graph or observer-independence claim follows.
On a failed cell, inspect `command-results.json` and `witnesses.json` before using
a new ID; do not overwrite the retained directory. A failure before execution
appears in the Ansible log and may have no command receipts.

The first native attempt `q20261113-001` failed in Ansible's async temporary-file
permission setup: all ten records lacked an execution return code and stdout,
and no qualification report was produced. It establishes no command/isolation
outcome. The launcher now keeps Ansible's async module root-owned and invokes
`runuser -u user_srishti --` before Python/workflow code. It resolves the account
through NSS, checks the effective UID is that nonzero UID before importing the
executor, and records protected runuser/interpreter digests. The injected host
environment is checked after the user switch so a stripped injection cannot
silently count as a passed environment control. No world-readable temporary-file
setting or root execution fallback is enabled. The corrected launcher needs a
fresh native run; the existing archive is unchanged.

Before live admission qualify these descendant and cross-run controls,
verify actual mounts/credentials independently, and record overhead/loss under
the intended execution/observation profile. Existing observer-driven termination
and synchronous proposal delivery remain C2 blockers. They are not fixed by
making this execution tool available.

## Remaining boundary; do not claim the whole interface is finished

The existing deterministic policy can access the common tool but has not acquired
new diagnosis/recovery logic. The existing `submit_attempt` still builds the fixed
LAMMPS procedure, including its restart-read check. This command adapter does not
silently change the eight-rank scientific fixture, rewrite R, or turn arbitrary
commands into admitted distributed jobs. Authored distributed launch/repair
integration, a competent shared-task baseline, the common fault, scientific
contract/checker decisions and feasible budgets remain explicit work before the
interface can be frozen for experiments. The adapter provides a concrete shared
command capability; it is not evidence that those remaining acceptance criteria
have passed.
