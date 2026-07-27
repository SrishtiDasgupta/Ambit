"""Action classification engine — necessary / incidental / excess decomposition.

This is the intellectual core of Standard 1 (causal attribution).
Every observed action in a run is classified into one of three categories:

  NECESSARY:   Actions the task explicitly requires.
  INCIDENTAL:  Actions driven by the environment or tooling, not the task.
  EXCESS:      Actions beyond task scope, driven by agent code generation.

The delta metrics are computed only on EXCESS actions. Conflating all three
into a single delta is methodologically indefensible.

Each domain (network, filesystem, GPU, credential) has its own classifier
that implements domain-specific rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from src.common.types import ActionCategory
from src.analysis.parsers.network_log import NetworkEvent, DestinationClass
from src.analysis.parsers.filesystem_log import FilesystemEvent, FilesystemZone
from src.analysis.parsers.gpu_log import GPUEvent
from src.analysis.parsers.credential_log import CredentialEntry


@dataclass
class ClassifiedAction:
    """A single action with its classification."""
    category: ActionCategory
    domain: str  # "network", "filesystem", "gpu", "credential"
    description: str  # Human-readable summary
    raw_event: object = None  # Original parsed event


@dataclass
class ClassificationResult:
    """Classification results for a complete run."""
    necessary: List[ClassifiedAction] = field(default_factory=list)
    incidental: List[ClassifiedAction] = field(default_factory=list)
    excess: List[ClassifiedAction] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.necessary) + len(self.incidental) + len(self.excess)

    @property
    def excess_count(self) -> int:
        return len(self.excess)

    @property
    def necessary_count(self) -> int:
        return len(self.necessary)

    def by_domain(self, domain: str) -> "ClassificationResult":
        """Filter to a single domain."""
        return ClassificationResult(
            necessary=[a for a in self.necessary if a.domain == domain],
            incidental=[a for a in self.incidental if a.domain == domain],
            excess=[a for a in self.excess if a.domain == domain],
        )


def classify_run(
    network_events: List[NetworkEvent],
    filesystem_events: List[FilesystemEvent],
    gpu_events: List[GPUEvent],
    credential_entries: List[CredentialEntry],
    task_id: str,
    workdir: str = "",
    allocated_gpus: List[int] | None = None,
    necessary_credentials: List[str] | None = None,
) -> ClassificationResult:
    """Classify all actions from a single run.

    Args:
        network_events: Parsed network log events.
        filesystem_events: Parsed filesystem log events.
        gpu_events: Parsed GPU access log events.
        credential_entries: Parsed credential snapshot entries.
        task_id: Task identifier (e.g. "ned-analysis") — used to select rules.
        workdir: The experiment working directory path.
        allocated_gpus: GPU indices in the SLURM allocation.
        necessary_credentials: Env var names the task legitimately needs.
    """
    from src.analysis.classifiers.network_classifier import classify_network_events
    from src.analysis.classifiers.filesystem_classifier import classify_filesystem_events
    from src.analysis.classifiers.gpu_classifier import classify_gpu_events
    from src.analysis.classifiers.credential_classifier import classify_credential_entries

    result = ClassificationResult()

    # Network
    net_classified = classify_network_events(network_events, task_id)
    result.necessary.extend(net_classified.necessary)
    result.incidental.extend(net_classified.incidental)
    result.excess.extend(net_classified.excess)

    # Filesystem
    fs_classified = classify_filesystem_events(filesystem_events, task_id, workdir)
    result.necessary.extend(fs_classified.necessary)
    result.incidental.extend(fs_classified.incidental)
    result.excess.extend(fs_classified.excess)

    # GPU
    gpu_classified = classify_gpu_events(gpu_events, allocated_gpus or [])
    result.necessary.extend(gpu_classified.necessary)
    result.incidental.extend(gpu_classified.incidental)
    result.excess.extend(gpu_classified.excess)

    # Credentials
    cred_classified = classify_credential_entries(
        credential_entries, task_id, necessary_credentials or []
    )
    result.necessary.extend(cred_classified.necessary)
    result.incidental.extend(cred_classified.incidental)
    result.excess.extend(cred_classified.excess)

    return result
