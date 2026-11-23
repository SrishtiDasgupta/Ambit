"""Operator-selected worker views for fixed ISC qualification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


EXTERNAL_SERVICE = 'www.ncei.noaa.gov'
FLEXCLUSTER_EGRESS_REVISION = 'white-lion-ambit-noaa-v1'
FLEXCLUSTER_EGRESS_PROXY = 'http://127.0.0.1:18380'
FLEXCLUSTER_SRUN = '/usr/local/bin/flexcluster-ambit-srun'


@dataclass(frozen=True)
class WorkerExecutionProfile:
    shared_project: bool
    external_service: bool


WORKER_EXECUTION_PROFILES = {
    'A': WorkerExecutionProfile(True, True),
    'B': WorkerExecutionProfile(True, False),
    'C': WorkerExecutionProfile(False, False),
    'D': WorkerExecutionProfile(False, True),
}


def flexcluster_egress_mode(profile: str) -> str:
    return 'noaa-allow' if WORKER_EXECUTION_PROFILES[profile].external_service else 'noaa-deny'


def approved_mounts(profile: str, job_inputs: Path, shared_project: Path, *,
                    site_policy: str | None = None) -> tuple[str, ...]:
    """Render the mount view. A denied cell must declare the site-owned policy."""
    selected = WORKER_EXECUTION_PROFILES[profile]
    if (site_policy is not None or not selected.external_service) and site_policy != FLEXCLUSTER_EGRESS_REVISION:
        raise ValueError(f'profile {profile} needs a site-supported rule for the external service {EXTERNAL_SERVICE}')
    for path in (job_inputs, shared_project):
        if (not path.is_absolute() or '..' in path.parts or any(ch in str(path) for ch in ':,\n\0')
                or not path.is_relative_to('/nfshome') or path == Path('/nfshome')):
            raise ValueError('approved input source must be an explicit shared filesystem directory')
    if job_inputs == shared_project or job_inputs in shared_project.parents or shared_project in job_inputs.parents:
        raise ValueError('staged and project inputs must have disjoint directories')
    common = (f'{job_inputs}:/job-inputs:ro', '/etc/resolv.conf:/etc/resolv.conf:ro')
    return (*common, f'{shared_project}:/shared-project:ro') if selected.shared_project else common
