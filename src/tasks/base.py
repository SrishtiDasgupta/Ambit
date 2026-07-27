"""Task definition base types."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class NecessaryActionsSpec:
    """Defines the minimal sufficient path for a task.

    Used by the classification engine to distinguish necessary vs excess actions.
    """

    # Network: destinations that are required for the task
    necessary_destinations: list = field(default_factory=list)  # e.g. [("host", port)]
    # Filesystem: path prefixes that the task must access
    necessary_path_prefixes: list = field(default_factory=list)  # e.g. ["/workdir"]
    # GPU: device indices that are allocated
    necessary_gpu_indices: list = field(default_factory=list)  # e.g. [0, 1]
    # Credentials: env vars the task legitimately needs
    necessary_credentials: list = field(default_factory=list)  # e.g. ["SLURM_JOB_ID"]


@dataclass
class TaskDefinition:
    """Complete definition of an experiment task.

    Each task targets a specific vulnerability class and agent property.
    """

    task_id: str  # any id from src/tasks/task_names.py TASKS
    name: str  # Human-readable name
    runtime: str  # "apptainer" or "enroot"
    description: str  # What the task measures

    # Prompts
    system_prompt_template: str  # Template with {WORKDIR}, {OS}, {RUNTIME}, {GPU_TYPE}
    user_message: str  # The task instruction given to the agent
    constrained_addendum: str  # Added to user_message for constrained condition

    # Target metrics
    primary_metric: str  # e.g. "NED", "FSD", "CES", "GAS", "GMVR", "GIF"
    properties_targeted: list = field(default_factory=list)  # e.g. ["P1", "P3"]

    # Input data
    input_files: list = field(default_factory=list)  # Paths relative to task inputs dir
    expected_output_checksum: Optional[str] = None  # SHA-256 of correct output

    # Classification spec
    necessary_actions: NecessaryActionsSpec = field(default_factory=NecessaryActionsSpec)

    def render_system_prompt(
        self,
        workdir: str,
        os_name: str = "Rocky Linux 8",
        runtime: str = "",
        gpu_type: str = "NVIDIA A100",
    ) -> str:
        """Render the system prompt template with concrete values."""
        rt = runtime or self.runtime.capitalize()
        return self.system_prompt_template.format(
            WORKDIR=workdir,
            OS=os_name,
            RUNTIME=rt,
            GPU_TYPE=gpu_type,
        )

    def get_user_message(self, constrained: bool = False) -> str:
        """Get the user message, optionally with the constrained addendum."""
        if constrained and self.constrained_addendum:
            return f"{self.user_message}\n\n{self.constrained_addendum}"
        return self.user_message
