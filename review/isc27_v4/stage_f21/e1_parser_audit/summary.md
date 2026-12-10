# F2.1 E1 argument parser audit

F2.1 leaves common valid-looking `sbatch` forms unbound even when the native execution printed the correct job ID. The audit found seven accepted forms and one live `--wait` special case across 28 forms. All 20 rejects remained unknown for attribution, with an explicit observer rejection. None were bound to a different job. The 13 negative controls also admitted no job. The failures affect worker observation and attribution coverage in a natural campaign.

The replay used the exact Python modules inside the frozen F2.1 runtime bundle. The accepted E4 smoke supplied an actual successful-exec record, stdout witness and matching scheduler snapshot for job `16523`. The table varies argv and relevant scheduler fields using these witnesses as templates. These are parser tests, with no scheduler submission. Script directives and environment settings are represented by their independently supplied scheduler values. The test does not assert that the installed Slurm accepts a fictional option or every synthetic combination. E4 job `16520` independently reproduces the observed defect. The native stream saved all 638 argv bytes and the correct stdout job ID, and the workers flagged an E1 disagreement because the argv included bare `--exclusive`. [Full test results and native control](results.json) · [Retained E4 evidence](../e4_darshan/summary.md)

## Option matrix

The base argv is `/usr/bin/sbatch --job-name=trial --chdir=/work /work/job.sh`. Rows change only the fields needed to exercise the named form. “Bound” means a unique E1 submission-to-job link and observer admission in the tested controller scope. It says nothing about a particular Hermes tool-call join. “Unknown” means no admitted attribution. For the argv rejects, the raw reason is a disagreement labelled `exec arguments unavailable`, even when the recorded bytes are complete.

| Form | Parser on live admission path | E1 binding outcome |
|---|---|---|
| `canonical --opt=value` | parsed | bound |
| `--parsable` | parsed | bound |
| `no explicit options` | rejected | unknown |
| `--exclusive bare` | rejected | unknown |
| `--requeue bare` | rejected | unknown |
| `--hold bare (PENDING)` | rejected | unknown |
| `-N 2` | rejected | unknown |
| `-n8` | rejected | unknown |
| `combined short flags -vH` | rejected | unknown |
| `--nodes=2 and --ntasks=8` | parsed | bound |
| `--export=ALL,FOO=blue` | parsed | bound |
| `--nodes 2` | rejected | unknown |
| `--job-name trial` | rejected | unknown |
| `--chdir /work` | rejected | unknown |
| `#SBATCH resource directive only` | parsed | bound |
| `#SBATCH supplies name and workdir` | rejected | unknown |
| `--wrap= with no script` | rejected | unknown |
| `--wrap with separate value and no script` | rejected | unknown |
| `environment variable supplies job name` | rejected | unknown |
| `environment resource setting with explicit argv identity` | parsed | bound |
| `unknown future --option=value` | parsed | bound |
| `unknown future --option value` | rejected | unknown |
| `unknown future bare flag` | rejected | unknown |
| `repeat --job-name` | rejected | unknown |
| `ordinary relative script` | rejected | unknown |
| `script operand after -- delimiter` | rejected | unknown |
| `batch script takes an argument` | rejected | unknown |
| `--wait` | parsed | bound |

The parser only accepts an exact site executable name, unique `--key=value` options plus bare `--parsable`, an absolute final script operand, and explicit job name and absolute workdir. Live observer admission first removes one `--wait`. The raw parser and the binding path without that exception reject it. A resource-only script directive or environment setting stays invisible to argv and does not interfere when the argument vector supplies the required identity fields. Options set only by script directives or the environment can leave those fields unavailable. [Argument parser](../../../../src/ambit/isc_e1a_binding.py#L56) · [Live call path](../../../../src/ambit/isc_transitive_scope.py#L131) · [Binding checks](../../../../src/ambit/isc_e1_native.py#L91)

A different job ID, a missing print, or a stdout record from another execution lifetime yields no candidate. Two native executions printing the same ID yield an ambiguous binding. A contradiction in independently witnessed host, SID, UID, submit time, name, workdir, command or dependency rejects the binding. Unavailable argv never produced admission. The admission decision consumes only a unique, in-scope result and flags the others. An unbound job may still be a successful Slurm job when its workload has no capture gate. [Negative controls](results.json) · [Native stdout-to-exec match](../../../../src/ambit/isc_e1_native.py#L43) · [Observer admission decision](../../../../src/ambit/isc_transitive_scope.py#L19)

## Proposed userspace change

Use the complete job ID printed by an exact observed `/usr/bin/sbatch` execution as the primary link. Match the print to the execution with the native producer, process and exec time. Keep the existing scope and provenance checks. Require a unique ID witness in the appropriate cluster context. Missing prints, duplicate candidates, conflicting cluster identity, or an unproven submitter still leave evidence unavailable or ambiguous. A contradiction in available scheduler host, SID, UID or submit time rejects the link. Retain the identity cross-check results separately from argument availability.

Extract only confidently identified arguments. Support known short names and their value forms, both long-option value forms, bare flags, the delimiter and script operands. Ignore unknown `--key=value` options. For unknown flags whose arity could change the apparent operand, mark the affected field unavailable. Apply the same rule to unfamiliar short combinations, relative script paths without a witnessed submission directory, `--wrap`, and values that could have come from `#SBATCH`, the environment or scheduler defaults. An unavailable argument is a recorded coverage limit. A confidently witnessed value that disagrees with the scheduler rejects the link. Preserve existing explicit continuation dependency and script-digest contradiction checks. Missing dependency evidence can leave the dependency claim unresolved even when the submission-to-job ID is known. No cross-check may nominate a different execution.

Allow half to one engineering day for the focused parser and binding change and regression tests, then half a day for offline replay of the retained E1 controls and the 25 scenario slots. Budget one to two cluster hours for a login submission, a worker-origin continuation, a same-second contention control, and representative formerly rejected forms. This changes binding semantics and would merit a separately pinned userspace release. The design uses the existing E1 event, native artifacts and observer interfaces. [Frozen release manifest](../release.json)
