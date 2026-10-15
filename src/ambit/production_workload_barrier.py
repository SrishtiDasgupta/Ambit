"""Cross-record validation for the production workload barrier."""

from __future__ import annotations

from .schemas.production_workload_barrier import (
    ProductionWorkloadReady,
    ProductionWorkloadRelease,
)
from .storage.json_production_runtime_subject import (
    production_runtime_subject_sha256,
)


class ProductionWorkloadBarrierChainError(ValueError):
    """Raised when a trusted release is not bound to its readiness record."""


def validate_production_workload_release(
    ready: ProductionWorkloadReady,
    release: ProductionWorkloadRelease,
) -> None:
    """Require release to identify the exact ready process and workload."""

    if not isinstance(ready, ProductionWorkloadReady):
        raise TypeError("ready must be ProductionWorkloadReady")
    if not isinstance(release, ProductionWorkloadRelease):
        raise TypeError("release must be ProductionWorkloadRelease")
    if (
        release.run_id != ready.run_id
        or release.nonce != ready.nonce
        or release.subject_sha256
        != production_runtime_subject_sha256(ready.subject)
        or release.sif_sha256 != ready.sif_sha256
        or release.command_argv_sha256 != ready.command_argv_sha256
    ):
        raise ProductionWorkloadBarrierChainError(
            "workload-release does not match workload-ready"
        )
