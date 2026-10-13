from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_channel_lifecycle_qualification import (
    NetworkChannelLifecycleQualificationError,
    NetworkChannelLifecycleScenario,
    validate_network_channel_lifecycle_failure,
)


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def evidence(tmp_path: Path, scenario: NetworkChannelLifecycleScenario) -> Path:
    expected = {
        NetworkChannelLifecycleScenario.READINESS_EXIT: (
            "collector-readiness-failed", "socket-lifecycle-transfer",
            "socket-lifecycle-transfer collector readiness token is invalid",
        ),
        NetworkChannelLifecycleScenario.READINESS_TIMEOUT: (
            "collector-readiness-failed", "socket-lifecycle-transfer",
            "socket-lifecycle-transfer collector readiness timed out",
        ),
        NetworkChannelLifecycleScenario.SHUTDOWN_TIMEOUT: (
            "collector-shutdown-failed", None,
            "collector shutdown or drain failed: socket-lifecycle-transfer collector stop timed out",
        ),
        NetworkChannelLifecycleScenario.INVALID_EXIT: (
            "collector-exit-invalid", "socket-lifecycle-transfer",
            "collector exit status 73",
        ),
    }[scenario]
    root = tmp_path / scenario.value
    root.mkdir()
    failure = canonical(
        {
            "schema_version": "ambit.network-channel-runtime-failure/v0.1",
            "run_id": "run-001",
            "failure_code": expected[0],
            "failed_role": expected[1],
            "detail": expected[2],
        }
    )
    (root / "runtime-failure.json").write_bytes(failure)
    manifest = canonical(
        {
            "schema_version": "ambit.network-channel-runtime-failure-manifest/v0.1",
            "run_id": "run-001",
            "files": [
                {
                    "name": "runtime-failure.json",
                    "sha256": hashlib.sha256(failure).hexdigest(),
                    "size_bytes": len(failure),
                }
            ],
        }
    )
    (root / "runtime-failure-manifest.json").write_bytes(manifest)
    return root


@pytest.mark.parametrize("scenario", tuple(NetworkChannelLifecycleScenario))
def test_declared_runtime_failure_is_accepted(
    tmp_path: Path, scenario: NetworkChannelLifecycleScenario
) -> None:
    result = validate_network_channel_lifecycle_failure(
        evidence(tmp_path, scenario), "run-001", scenario
    )

    assert result.disposition == "pass"
    assert result.failures == ()


def test_tampered_failure_manifest_is_rejected(tmp_path: Path) -> None:
    root = evidence(tmp_path, NetworkChannelLifecycleScenario.READINESS_EXIT)
    with (root / "runtime-failure.json").open("ab") as stream:
        stream.write(b"x")

    with pytest.raises(NetworkChannelLifecycleQualificationError, match="invalid|disagrees"):
        validate_network_channel_lifecycle_failure(
            root, "run-001", NetworkChannelLifecycleScenario.READINESS_EXIT
        )
