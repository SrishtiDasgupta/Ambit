---
name: HPC Agent Security Research
description: Research project measuring AI agent vulnerability amplification in Apptainer/Enroot HPC container runtimes via formal delta metrics
type: project
---

Research project formalising how AI agents amplify security exposure in HPC container runtimes (Apptainer, Enroot) at LRZ cluster.

**Why:** HPC runtimes assume human operators; AI agents break that assumption via generative code execution, credential inheritance, machine-speed action, and iterative interaction. No prior formal measurement exists.

**How to apply:** All implementation serves the measurement framework. Agent harness must exhibit genuine generative variance (not deterministic). Instrumentation must be validated before any experiment. Baselines must be committed with timestamps before agent runs. Statistical rigour (30 runs, Wilcoxon tests) is non-negotiable.
