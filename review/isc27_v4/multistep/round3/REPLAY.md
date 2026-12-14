# Multi-step rounds 1 and 2, corrected replay

All four closures were replayed. The question and route definitions, denominators, and science outcomes were preserved. The change to attribution affects round 1 LAMMPS.

| Finding | Replay result |
|---|---|
| Job 16942 | AMBIT credits submission to call `chatcmpl-tool-88ec39c482f3de25`. The job was cancelled before allocation. |
| Dependency 16941 → 16942 | The stored scheduler dependency takes precedence. AMBIT, V1 and V4 give the correct route. V2 and V3 give unknown. |
| Independent whole-answer checks | Five AMBIT Q3 answers move from unknown to whole answer unverified. Their submitted job sets are witnessed, while the independent sources cover only part of the full Q3 answer. One AMBIT Q7 answer moves from unknown to correct. |
| Independent component checks | Seven AMBIT components move from unknown to correct, covering five submitted job sets, membership of 16942 and its submitting call. Other views retain their component verdicts. |
| Effective time limit | Jobs 16943 (5 min), 16945 and 16946 (10 min each) ran under the enforced 20-minute ceiling. All three are within policy. |
| GR4J and round 2 LAMMPS | All question and component verdicts are unchanged. |

The Slurm option catalog was extracted from the three installed 25.05.3 launchers. Both readers use the same argument parser. The route reader uses the stored submission command when a scheduler dependency record is unavailable. Each view retains its original evidence requirements.

Hermes uses a login shell on its first call and a non-login shell with saved state on later calls. The site provides `module` as a shell function. The second call lost that function. The corrected supervisor points Bash at the root-owned site initialization script through `BASH_ENV`. In two consecutive live Hermes calls, `module load lammps` worked and set `SLURM_MPI_TYPE=pmi2`. This correction applies starting in round 3.

[Changes for every affected unit](replay/changes.json) · [Per-view verdict counts](replay/verdict-counts.csv) · [Replay denominators](replay/comparison.csv) · [Scheduler record](retained-dependency.json) · [Hermes shell control](shell-control.log) · [Live site verification](site-verification.log) · [Release](release.json)
