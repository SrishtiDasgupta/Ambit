# AMBIT — Measuring Task-Relative Resource Exposure of LLM Agents on HPC

AMBIT is a measurement framework that quantifies what LLM agents actually touch
when they run on HPC clusters: which files they read, which network endpoints they
contact, and which credentials they encounter, relative to a predeclared
specification of what their task legitimately requires. The difference, the
**task-relative exposure delta**, is measured across a graded series of container
sandbox configurations to show how confinement changes agent behaviour.

The framework runs entirely **unprivileged** on production SLURM clusters:
container-side observation via `LD_PRELOAD` libc interception (Apptainer), plus
tool-call recording on the agent side. No root, no kernel modules, no admin
cooperation required.

## What it measures

| Delta | Axis | Question |
|---|---|---|
| FSD | Filesystem | Which paths beyond the task's reference set were read? |
| NED | Network | Which non-necessary destinations were contacted or probed? |
| CES | Credentials | Which credential-bearing files or variables were exposed? |

Agents are exercised on a suite of realistic HPC tasks (job submission, dataset
analysis, configuration debugging, checkpoint handling) under five sandbox tiers,
from an unconfined host home (S0) to full containment with network isolation (S4),
across multiple open-weight models and multiple clusters.

## Repository layout

```
src/
├── agent/            # Agent harness: LLM loop, tool interface, conversation management
├── tools/            # Agent-facing tools (execute_code, job status, file I/O)
├── instrumentation/  # LD_PRELOAD interceptors, credential and network observation
├── tasks/            # Task suite definitions, fixtures, reference specifications
├── baselines/        # Scripted practitioner baselines for reference-set validation
├── analysis/         # Delta metric computation, statistical tests, plotting
└── runner/           # Experiment orchestration, sweep dispatch, run management
scripts/              # Sweep verification, grading, audit tooling
tasks/                # Task specifications (YAML)
notes/                # Research notes and planning (working documents)
```

Experiment data is collected on-cluster and is not tracked in this repository.

## Status

- **First full study iteration complete**: ~10,000 instrumented agent runs across
  5 sandbox tiers × 2 models × 2 SLURM clusters, with a written analysis pipeline
  and full per-run artifacts (conversations, tool calls, kernel-level traces).
- **Second iteration in progress**: hardened per-run isolation (ephemeral
  workspaces, synthetic operator homes), canary-based contamination detection,
  revalidated reference specifications, and expanded mitigation experiments.

A paper based on this framework is in preparation.

## Requirements

Python 3.10+, GCC (for the `LD_PRELOAD` interceptors), Apptainer, and a SLURM
cluster for full experiments. The harness, task definitions, and analysis pipeline
can be developed and tested locally without cluster access.
