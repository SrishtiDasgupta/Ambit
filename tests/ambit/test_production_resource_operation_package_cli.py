from __future__ import annotations

import json
from pathlib import Path

from src.ambit.production_resource_operation_package import ProductionResourceChannel
from src.ambit.production_resource_operation_package_cli import main
from tests.ambit.test_production_resource_operation_package import _sources, _sha256
from tests.ambit.test_filesystem_process_binding import projection


ROOT = Path(__file__).resolve().parents[2]


def test_cli_creates_and_verifies_filesystem_package(
    tmp_path: Path, capsys
) -> None:
    source = _sources(tmp_path, ProductionResourceChannel.FILESYSTEM)
    destination = tmp_path / "output"
    common = [
        "--normalizer",
        str(ROOT / "src/ambit/filesystem_operation_normalizer.py"),
        "--binder",
        str(ROOT / "src/ambit/filesystem_process_binding.py"),
    ]
    assert main(
        [
            "create",
            "filesystem",
            projection().run_id,
            str(destination),
            "--channel-stream",
            str(source["channel_stream"]),
            "--channel-manifest",
            str(source["channel_manifest"]),
            "--channel-manifest-sha256",
            _sha256(source["channel_manifest"].read_bytes()),
            "--process-stream",
            str(source["process_stream"]),
            "--process-manifest",
            str(source["process_manifest"]),
            "--process-manifest-sha256",
            _sha256(source["process_manifest"].read_bytes()),
            "--task-projection",
            str(source["projection"]),
            "--runtime-identity-manifest",
            str(source["runtime_manifest"]),
            "--runtime-identity-manifest-sha256",
            _sha256(source["runtime_manifest"].read_bytes()),
            *common,
        ]
    ) == 0
    created = json.loads(capsys.readouterr().out)
    assert created["verification"] == "pass"
    assert created["operation_count"] == 1
    assert created["confirmed_process_count"] == 1

    assert main(["verify", str(destination), *common]) == 0
    verified = json.loads(capsys.readouterr().out)
    assert verified["manifest_sha256"] == created["manifest_sha256"]
