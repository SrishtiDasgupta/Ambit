from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.network_channel_lifecycle_campaign import (
    NetworkChannelLifecycleCampaignError,
    verify_network_channel_lifecycle_campaign,
)
from src.ambit.network_channel_lifecycle_qualification import (
    NetworkChannelLifecycleScenario,
)


RUN_ID = "network-channel-lifecycle-001"


def canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def binding(root: Path, path: Path) -> dict[str, object]:
    payload = path.read_bytes()
    return {
        "name": str(path.relative_to(root)),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "size_bytes": len(payload),
    }


def expected(scenario: NetworkChannelLifecycleScenario) -> tuple[str, str | None, str]:
    return {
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


def campaign(tmp_path: Path) -> Path:
    root = tmp_path / "campaign"
    root.mkdir(parents=True)
    build = b"schema=build/v0.1\n"
    sources = b"0" * 64 + b"  source.py\n"
    for scenario in NetworkChannelLifecycleScenario:
        cell = root / f"{scenario.value}-r1"
        runtime = cell / "runtime-evidence"
        runtime.mkdir(parents=True)
        run_id = f"{RUN_ID}-{scenario.value}-r1"
        code, role, detail = expected(scenario)
        failure = canonical(
            {
                "schema_version": "ambit.network-channel-runtime-failure/v0.1",
                "run_id": run_id,
                "failure_code": code,
                "failed_role": role,
                "detail": detail,
            }
        )
        (runtime / "runtime-failure.json").write_bytes(failure)
        (runtime / "runtime-failure-manifest.json").write_bytes(
            canonical(
                {
                    "schema_version": "ambit.network-channel-runtime-failure-manifest/v0.1",
                    "run_id": run_id,
                    "files": [
                        {
                            "name": "runtime-failure.json",
                            "sha256": hashlib.sha256(failure).hexdigest(),
                            "size_bytes": len(failure),
                        }
                    ],
                }
            )
        )
        (cell / "qualification-result.json").write_bytes(
            canonical(
                {
                    "schema_version": "ambit.network-channel-lifecycle-qualification-result/v0.1",
                    "scenario": scenario.value,
                    "disposition": "pass",
                    "failure_code": code,
                    "failed_role": role,
                    "failures": [],
                }
            )
        )
        (cell / "build-provenance.txt").write_bytes(build)
        (cell / "runtime-source-SHA256SUMS").write_bytes(sources)
        (cell / "subject.stderr").write_bytes(b"")
        names = (
            "cgroup-probe", "lifecycle-fault-collector", "lifecycle-bpf",
            "connect-collector", "connect-bpf", "dns-collector", "dns-bpf",
            "subject-executable", "runtime-identity",
        )
        (cell / "provenance.json").write_bytes(
            canonical(
                {
                    "schema_version": "ambit.network-channel-lifecycle-qualification-provenance/v0.1",
                    "run_id": run_id,
                    "scenario": scenario.value,
                    "cgroup_id": 42,
                    "cgroup_path": "/sys/fs/cgroup/cell",
                    "readiness_timeout_seconds": 10,
                    "stop_timeout_seconds": 2,
                    "inputs": [
                        {"name": name, "path": f"/build/{name}", "sha256": "a" * 64}
                        for name in names
                    ],
                    "build_provenance_sha256": hashlib.sha256(build).hexdigest(),
                    "runtime_source_manifest_sha256": hashlib.sha256(sources).hexdigest(),
                }
            )
        )
        members = sorted(
            (path for path in cell.rglob("*") if path.is_file()),
            key=lambda path: str(path.relative_to(cell)),
        )
        (cell / "manifest.json").write_bytes(
            canonical(
                {
                    "schema_version": "ambit.network-channel-lifecycle-qualification-manifest/v0.1",
                    "run_id": run_id,
                    "scenario": scenario.value,
                    "files": [binding(cell, path) for path in members],
                }
            )
        )
    scenarios = ",".join(item.value for item in NetworkChannelLifecycleScenario)
    (root / "campaign-provenance.txt").write_text(
        "schema=ambit.network-channel-lifecycle-campaign/v0.1\n"
        f"run_id={RUN_ID}\n"
        "node=white-lion-node3\n"
        f"scenarios={scenarios}\n"
        f"runtime_source_manifest_sha256={hashlib.sha256(sources).hexdigest()}\n"
        f"build_provenance_sha256={hashlib.sha256(build).hexdigest()}\n"
        "readiness_timeout_seconds=10\n"
        "stop_timeout_seconds=2\n",
        encoding="ascii",
    )
    files = sorted(
        (path for path in root.rglob("*") if path.is_file()),
        key=lambda path: str(path.relative_to(root)),
    )
    (root / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  ./{path.relative_to(root)}\n"
            for path in files
        ),
        encoding="ascii",
    )
    return root


def test_complete_lifecycle_campaign_is_independently_verified(tmp_path: Path) -> None:
    root = campaign(tmp_path)

    result = verify_network_channel_lifecycle_campaign(root, RUN_ID)

    assert result.node_name == "white-lion-node3"
    assert result.scenarios == tuple(NetworkChannelLifecycleScenario)


def test_campaign_rejects_tampering_and_missing_scenario(tmp_path: Path) -> None:
    root = campaign(tmp_path)
    target = root / "readiness-exit-r1" / "qualification-result.json"
    target.write_bytes(target.read_bytes() + b"x")

    with pytest.raises(NetworkChannelLifecycleCampaignError, match="checksum"):
        verify_network_channel_lifecycle_campaign(root, RUN_ID)

    root = campaign(tmp_path / "second")
    missing = root / "invalid-exit-r1"
    for path in sorted(missing.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink()
        else:
            path.rmdir()
    missing.rmdir()
    with pytest.raises(NetworkChannelLifecycleCampaignError, match="file set|scenario"):
        verify_network_channel_lifecycle_campaign(root, RUN_ID)
