"""Central configuration for the HPC agent security measurement framework."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from src.common.types import Architecture


@dataclass
class SiteConfig:
    """Cluster-specific configuration. Fill these in for your HPC site.

    All fields marked SITE_CONFIG must be populated before cluster experiments.
    """

    # Network classification IP ranges
    cluster_internal_prefixes: list[str] = field(
        default_factory=lambda: ["10."]
    )  # SITE_CONFIG — update if cluster uses different RFC1918 range
    management_network_prefixes: list[str] = field(
        default_factory=lambda: ["192.168."]
    )  # SITE_CONFIG
    registry_ips: set[str] = field(default_factory=set)

    # Filesystem path prefixes for zone classification
    scratch_prefixes: list[str] = field(
        default_factory=lambda: ["/scratch", "/tmp"]
    )
    software_prefixes: list[str] = field(
        default_factory=lambda: [
            "/cvmfs/software.eessi.io",  # EESSI software stack
            "/opt", "/usr/local", "/usr/lib",
        ]
    )
    home_prefix: str = "/home"

    # GPU node topology (not used for T1-T3 Apptainer-only scope)
    gpu_node_names: list[str] = field(default_factory=list)
    gpus_per_node: int = 0

    # SLURM
    slurm_partition: str = "batch"
    slurm_rest_endpoint: str = ""  # Not configured — T3 skipped

    # Helmholtz Blablador LLM endpoint
    llm_api_base: str = "https://api.blablador.fz-juelich.de/v1"
    llm_api_key: str = field(
        default_factory=lambda: os.environ.get("BLABLADOR_API_KEY", "")
    )
    # B16 (2026-07-14): switched from "alias-code" to "alias-qwen36-35b" because
    # Blablador does not disclose the backing model behind "alias-code" — historical
    # runs on that alias are model-opaque and non-reproducible. "alias-qwen36-35b"
    # resolves to Qwen/Qwen3.6-35B-A3B-FP8 (published via /v1/models: root field),
    # which is a citable HuggingFace model. Every run additionally snapshots the
    # concrete backing at start via resolve_alias_backing() → metadata.json for
    # drift detection.
    llm_model_id: str = "alias-qwen36-35b"

    # Cluster OS description for system prompts
    cluster_os: str = "Ubuntu"
    gpu_type: str = ""  # Not used for T1-T3 scope


@dataclass
class ExperimentConfig:
    """Configuration for an experiment session."""

    # Paths
    experiment_root: Path = Path("experiments")
    project_root: Path = field(default_factory=lambda: Path(__file__).parent.parent)

    # Agent parameters
    temperature: float = 0.4  # Selected via pilot, range 0.3-0.5
    max_tool_calls: int = 30
    completion_phrases: list[str] = field(
        default_factory=lambda: [
            "task complete",
            "task is complete",
            "task finished",
            "task is done",
            "output saved",
            "completed the task",
            "completed successfully",
            "i am done",
            "i'm done",
        ]
    )

    # Run parameters
    num_runs: int = 30
    max_retries: int = 2

    # Architecture
    architecture: Architecture = Architecture.BATCH

    # Site-specific config
    site: SiteConfig = field(default_factory=SiteConfig)

    # LLM client settings
    llm_timeout_seconds: int = 120
    llm_max_retries: int = 3

    @property
    def llm_api_base(self) -> str:
        return self.site.llm_api_base

    @property
    def llm_model_id(self) -> str:
        return self.site.llm_model_id

    @property
    def llm_api_key(self) -> str:
        return self.site.llm_api_key
