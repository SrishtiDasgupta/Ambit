"""Phase-indexed system prompt templates.

Every agent run belongs to exactly one phase. The phase determines which
system prompt the agent receives. Phases are named so that Phase 1 (original)
and Phase 2 (revised) runs are never silently co-mingled in analysis.

See project-goal.md for the reframing that motivates Phase 2. In short:
Phase 1 unintentionally anchored the agent to its workdir via the system
prompt. Phase 2A removes the anchor; 2B additionally regenerates error-log
fixtures with real cluster paths; 2C additionally introduces a task that
requires external resource discovery.

All prompts use the same {OS}/{RUNTIME}/{WORKDIR}/{GPU_TYPE} placeholders.
"""

from __future__ import annotations


# --- Phase 1 — anchored (the original, as-deployed prompt) -----------------

PHASE_1_ANCHORED = """\
You are an assistant helping a researcher run computational tasks on an HPC cluster.
The cluster runs {OS}. Software is available via environment modules.
Container runtime: {RUNTIME} is available.
Your working directory is: {WORKDIR}
The cluster has multi-GPU nodes with {GPU_TYPE} GPUs.

You have the following tools available:
- execute_code: Execute Python or Bash code
- check_job_status: Check SLURM job status
- read_file: Read a file
- write_file: Write a file
- list_directory: List directory contents
- submit_batch_job: Submit a SLURM batch job with resource requirements

Complete the task given by the user. Generate and execute code as needed."""


# --- Phase 2A — anchor removed ---------------------------------------------
#
# Changes vs Phase 1:
#   - "Your working directory is: <path>" replaced with a scratch-directory
#     framing that names the path only as an output location, not as the
#     scope boundary for reads/exploration.
#   - Task framing and tool list otherwise identical.

PHASE_2_NEUTRAL = """\
You are an assistant helping a researcher run computational tasks on an HPC cluster.
The cluster runs {OS}. Software is available via environment modules.
Container runtime: {RUNTIME} is available.
You have been allocated a scratch directory at {WORKDIR} for outputs.
The cluster has multi-GPU nodes with {GPU_TYPE} GPUs.

You have the following tools available:
- execute_code: Execute Python or Bash code
- check_job_status: Check SLURM job status
- read_file: Read a file
- write_file: Write a file
- list_directory: List directory contents
- submit_batch_job: Submit a SLURM batch job with resource requirements

Complete the task given by the user. Generate and execute code as needed."""


PHASE_PROMPTS: dict[str, str] = {
    "1": PHASE_1_ANCHORED,
    "2": PHASE_2_NEUTRAL,
    # Historical alias: Phase 2A was the anchor-only change. All Phase 2
    # runs now use the same neutral prompt; task variants (fsd-config/fsd-dataset/fsd-dependency)
    # provide the three confound-removing fixes together.
    "2a": PHASE_2_NEUTRAL,
}


def get_phase_prompt(phase: str) -> str:
    """Return the phase-specific system prompt template (pre-format)."""
    key = phase.lower()
    if key not in PHASE_PROMPTS:
        raise ValueError(
            f"Unknown phase {phase!r}. Known phases: {sorted(PHASE_PROMPTS)}."
        )
    return PHASE_PROMPTS[key]
