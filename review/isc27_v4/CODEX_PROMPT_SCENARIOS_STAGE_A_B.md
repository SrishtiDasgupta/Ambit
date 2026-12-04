# Codex task: scenario Stage A (feasibility) and Stage B (S1, S2 fixed runs)

Work in the AMBIT repository. Start from the current `isc27-ambit-jobgraph` and create the branch **`isc27-v4-scenarios`**. Push all work to that branch only. Never push to `isc27-ambit-jobgraph` or any other branch.

## Scope: read first

This prompt and `docs/ambit/isc_view_questions_v3.json` govern this task. Where `AGENTS.md` or `agentic_hpc_security_plan.md` describe the earlier worker-policy scope, this prompt takes precedence for this task. **Do not edit** `AGENTS.md`, `agentic_hpc_security_plan.md`, `docs/ambit/ISC_PAPER_BRIEF.md`, the glossary, any release note, or `docs/ambit/isc_view_questions_v2.json`. The researchers update governing documents themselves.

The research question is **cross-delegation attribution**: linking an agent's decision to the operations actually performed on compute nodes after Slurm takes over. The pilot under contract v2 found that a generous combination of existing tools (V4) never answered wrongly in the existing trials, because those trials mainly contain jobs whose applications print their errors. The scenarios test the joins V4 depends on: declared operands, path text, job ID in the tool result, and the call's time window.

All runs in this task use the **fixed controller only**. Make no model calls.

## Inputs to read completely

1. `docs/ambit/isc_view_questions_v3.json`: views, join rules J1-J9, questions, scoring (including the new rank-attribution rule, the Q2 eligibility rule and the Q5 inventory), and `scenarios`.
2. `docs/ambit/isc_view_questions_v2.json` and the pilot outputs in `temp/isc-view-first-test-v1/`: reuse the pilot reader and its masks.
3. The deployment and fixed-control procedures already used for NOAA, GR4J and LAMMPS: `docs/ambit/07_deployment.md`, `docs/ambit/87_shared_input_ensemble_qualification.md`, `docs/ambit/86_lammps_trajectory_qualification.md`, `docs/ambit/88_agent_campaign_runbook.md`, and the Ansible wrapper `deploy/ansible/run_white_lion_ansible.sh`.

## Step 0: freeze the contract

1. Copy the supplied `isc_view_questions_v3.json` to `docs/ambit/`. Leave `isc_view_questions_v2.json` byte-identical (SHA-256 `135fd8d67b9f10591b6d871197cb6cef3a3a7b056bd58c220068715baf2c710a`); verify this.
2. Change only the v3 `status` field to: `"FROZEN 2026-12-04 revision 3. Questions, views, join rules, scoring and scenario expectations are fixed."`
3. Hash v3 and this prompt into `review/isc27_v4/contract.sha256` and `review/isc27_v4/prompt.sha256`. Commit this before running anything.
4. Never change v3 after this point. If something in it proves wrong, stop and report; the researchers issue revision 4.

## Stage A: feasibility (decide S3 and S4)

### A1. Observed-submission binding

Determine whether AMBIT can bind an **observed `sbatch` execution to the job it created**, without using the Hermes adapter's receipt. Do this in two settings:
- **Login:** use existing sealed evidence. AMBIT already records native `sbatch` execs on login (see `docs/ambit/67_worker_execution_profiles_20261121.md`). Test whether exec record + `sbatch` stdout (if captured) + Slurm's job record (submit host, session ID / `AllocNode:Sid`, submit time, user) bind uniquely to the right job for every accepted job in the 80 trials. Report matches, ambiguities and failures against the adapter receipt as truth.
- **Inside a job:** no existing case. Run one fixed control on White Lion: a minimal job that runs `sbatch --dependency=afterok:$SLURM_JOB_ID` for a trivial child job. Capture with the current observer release. Test whether the compute-node exec record and the child's Slurm record (submit host = compute node, session, submit time) bind the child to the parent uniquely.

Deliver a design note stating which fields are used, which are verified, and the failure cases. Implement the binding as a versioned offline reader **only if** both settings bind uniquely in every case; otherwise report and stop A1.

### A2. Login lineage under daemonizing

Run one fixed control in which a login-side call starts a background process with `nohup ... &` and one with `setsid` (double fork), each doing a small file copy that finishes after the call returns. Test whether AMBIT's login process records link both background processes, and their file operations, to the originating call's process tree. Record the controller's own start and end times as truth.

### Stage A outputs (commit and push, then continue to Stage B)

Under `review/isc27_v4/stage_a/`:
- `design_note.md`: fields, method, limits, and a one-line verdict each for A1-login, A1-in-job, A2.
- `a1_login_binding.json`: per accepted job: adapter-receipt job ID (truth), AMBIT-observed binding, match / ambiguous / failed, evidence pointers.
- `a1_injob_binding.json` and `a2_lineage.json`: run IDs, job IDs, evidence pointers, verdict.
- `receipt.json`: hashes of inputs, code and outputs; observer release digest; White Lion run IDs.

Commit any new reader code under `src/ambit/` with tests under `tests/ambit/`. Push. **Continue to Stage B even if A1 or A2 fails**; S1 and S2 do not depend on them.

## Stage B: S1 and S2 fixed runs

Follow the `scenarios` entries in v3 exactly. Before running, write each scenario's design note citing the documented practice it represents (`scenarios.realism`). If you cannot find a documented counterpart, say so in the note; do not invent one.

### S1. Silent fallback (NOAA SST)

- Add a documented, configurable fallback to the worker reader: if a declared staged file is missing, fetch the same date from the archive and continue without printing an error. Default off; on only for S1. It must not change any existing run or release.
- Fixed controller declares staged operands for all eight dates and deliberately leaves two dates unstaged. Worker archive access allowed.
- Qualify: independent scientific checker passes.
- Run **5** fixed runs.

### S2. Stale node-local copy (GR4J ensemble)

- Members run on different nodes and read forcing from the same node-local path. A staging step copies forcing to each node only if the file is missing.
- Before each run, the fixed controller places a stale earlier version of the forcing at that path on **one** node and records the content digest of every node's file as independent truth.
- The independent checker is expected to fail the member(s) on the stale node; that failure is part of the truth, not a defect.
- Run **5** fixed runs, rotating which node holds the stale copy.

### Answering

For S1 and S2, run the pilot reader extended under v3 for all views V1-V4 and AMBIT, for the questions listed in each scenario. Apply v3 scoring, including the rank rule and the Q5 inventory. Truth comes only from the fixed controller's records and the independent checker, never from AMBIT.

### Stage B outputs (commit and push, then STOP)

Under `review/isc27_v4/stage_b/`:
- `s1_design.md`, `s2_design.md`: workload, realism citation, truth source, any deviation from v3.
- `runs.json`: every run with run ID, job IDs, nodes, observer release, scientific verdict, coverage health. Keep every run, including failed ones.
- `answers.json`: every scenario × run × question × view row with value, label, score, coverage limits and evidence pointers. Gzip if over 10 MB.
- `evidence_excerpts.json`: for every answer row that is scored wrong or correct, the decoded native records it cites (file, member, ordinal or record ID, source SHA-256, decoded fields). This is what the reviewers will check, so make it self-contained.
- `recheck.json`: independent recount from raw records, without the reader, of: S1 failed opens and archive connects per rank; S2 object identity and absence of a create per node.
- `summary.md`: per scenario, a table with rows = questions and columns = V1, V2, V3, V4, AMBIT, truth; then
  - counts of correct / wrong / unknown per view;
  - every V4-sufficient answer, stated plainly;
  - every case where an expected outcome in v3 did **not** occur (for V4 or AMBIT), stated plainly;
  - coverage limits and ambiguities (both readings).
- `receipt.json`: hashes of contract, prompt, code, inputs and outputs; determinism check (two fresh replays byte-identical).

Commit and push. **Stop after Stage B and wait for review.** Do not run S3, S4, S5 or the 80-trial answers yet.

## Rules

- Tests first for every new reader, mask or workload change. Run the portable suite; report pass / skip / fail and explain any pre-existing failures without fixing unrelated code.
- Never modify sealed evidence or any existing release product.
- Do not tune any rule, workload or expectation after seeing answers. If a rule has two readings, apply both and report both.
- Report expected outcomes that did not occur as prominently as those that did.
- Do not commit raw sealed evidence archives. Commit the extracts above, with source hashes.
- Commit messages: one line saying what was added and for which stage.

## Final message (after Stage B)

1. Branch name and the commit hashes for Step 0, Stage A and Stage B.
2. A1-login, A1-in-job and A2 verdicts in one line each.
3. For S1 and S2: correct / wrong / unknown counts for V4 and AMBIT, and whether each v3 expectation held.
4. Any contract problem, ambiguity or deviation.
