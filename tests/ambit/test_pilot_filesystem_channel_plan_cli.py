from __future__ import annotations

from pathlib import Path
import hashlib

import pytest

from src.ambit import pilot_filesystem_channel_plan_cli
from src.ambit.pilot_filesystem_channel_plan import PilotFilesystemChannelPlanError
from src.ambit.storage.json_pilot_harness_deployment_plan import (
    encode_pilot_harness_deployment_plan,
)
from tests.ambit.test_pilot_harness_deployment_plan import plan as deployment_plan


def test_cli_loads_builds_and_writes_one_source_bound_plan(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    deployment = object()
    plan = object()
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        pilot_filesystem_channel_plan_cli,
        "_load_prepared_deployment_plan",
        lambda path, digest: calls.append(("load", path, digest)) or deployment,
    )
    monkeypatch.setattr(
        pilot_filesystem_channel_plan_cli,
        "build_pilot_filesystem_channel_plan",
        lambda loaded, **values: calls.append(("build", loaded, values)) or plan,
    )
    monkeypatch.setattr(
        pilot_filesystem_channel_plan_cli,
        "write_pilot_filesystem_channel_plan",
        lambda path, value: calls.append(("write", path, value)),
    )
    monkeypatch.setattr(
        pilot_filesystem_channel_plan_cli,
        "pilot_filesystem_channel_plan_sha256",
        lambda value: "f" * 64,
    )

    status = pilot_filesystem_channel_plan_cli.main(
        (
            "--deployment-plan", "/run/deployment.json",
            "--deployment-plan-sha256", "a" * 64,
            "--qualification-binding", "/qualified/filesystem",
            "--harness-source", "/build/harness.pyz",
            "--collector-source", "/build/collector",
            "--bpf-object-source", "/build/filesystem.bpf.o",
            "--output", "/run/filesystem-plan.json",
        )
    )

    assert status == 0
    assert calls == [
        ("load", Path("/run/deployment.json"), "a" * 64),
        (
            "build",
            deployment,
            {
                "binding_root": Path("/qualified/filesystem"),
                "harness_source": Path("/build/harness.pyz"),
                "collector_source": Path("/build/collector"),
                "bpf_object_source": Path("/build/filesystem.bpf.o"),
            },
        ),
        ("write", Path("/run/filesystem-plan.json"), plan),
    ]
    assert capsys.readouterr().out == (
        "filesystem_plan=/run/filesystem-plan.json\n"
        f"filesystem_plan_sha256={'f' * 64}\n"
        "verification=pass\n"
    )


def test_cli_reports_plan_rejection_without_traceback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        pilot_filesystem_channel_plan_cli,
        "_load_prepared_deployment_plan",
        lambda path, digest: (_ for _ in ()).throw(
            PilotFilesystemChannelPlanError("wrong run")
        ),
    )

    status = pilot_filesystem_channel_plan_cli.main(
        (
            "--deployment-plan", "/run/deployment.json",
            "--deployment-plan-sha256", "a" * 64,
            "--qualification-binding", "/qualified/filesystem",
            "--harness-source", "/build/harness.pyz",
            "--collector-source", "/build/collector",
            "--bpf-object-source", "/build/filesystem.bpf.o",
            "--output", "/run/filesystem-plan.json",
        )
    )

    assert status == 1
    assert capsys.readouterr().err == "ambit-plan-pilot-filesystem-v01: wrong run\n"


def test_prepared_plan_loader_accepts_current_user_sealed_file(tmp_path: Path) -> None:
    expected = deployment_plan()
    payload = encode_pilot_harness_deployment_plan(expected)
    source = tmp_path / "pilot-harness-deployment-plan.json"
    source.write_bytes(payload)
    source.chmod(0o400)

    assert pilot_filesystem_channel_plan_cli._load_prepared_deployment_plan(
        source,
        hashlib.sha256(payload).hexdigest(),
    ) == expected


def test_prepared_plan_loader_rejects_unsealed_file(tmp_path: Path) -> None:
    expected = deployment_plan()
    payload = encode_pilot_harness_deployment_plan(expected)
    source = tmp_path / "pilot-harness-deployment-plan.json"
    source.write_bytes(payload)
    source.chmod(0o600)

    with pytest.raises(PilotFilesystemChannelPlanError, match="file is unsafe"):
        pilot_filesystem_channel_plan_cli._load_prepared_deployment_plan(
            source,
            hashlib.sha256(payload).hexdigest(),
        )
