from __future__ import annotations

import hashlib
import json
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from src.ambit.pilot_batch_artifact import PilotBatchArtifactConfiguration
from src.ambit.pilot_batch_artifact_v02 import PilotBatchArtifactV02Configuration
from src.ambit.pilot_preparation import PilotPreparationConfiguration
from src.ambit.pilot_preparation_cli import main as preparation_main
from src.ambit.pilot_preparation_v02_cli import main as preparation_v02_main
from src.ambit.storage.pilot_preparation_store import (
    PilotPreparationSources,
    PilotPreparationStoreError,
    materialize_pilot_preparation,
    verify_materialized_pilot_preparation,
)


def digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def fixture(tmp_path: Path) -> tuple[PilotPreparationConfiguration, PilotPreparationSources]:
    run_id = "ambit-identity-pilot-001"
    private_root = tmp_path / "runs"
    private_root.mkdir(mode=0o700)
    run_root = private_root / run_id
    source_root = tmp_path / "sources"
    source_root.mkdir(mode=0o700)
    payloads = {
        "gate": b"gate-v01\n",
        "sif": b"sif-v01\n",
        "input": b"value\n2\n4\n6\n",
        "harness": b"harness-v01\n",
        "collector": b"collector-v01\n",
        "bpf": b"bpf-v01\n",
    }
    paths = {}
    for name, payload in payloads.items():
        path = source_root / name
        path.write_bytes(payload)
        paths[name] = path
    batch = PilotBatchArtifactConfiguration(
        run_id=run_id,
        nonce="a" * 64,
        cluster_name="white-lion",
        coordination_root=run_root / "coordination",
        run_root=run_root,
        batch_script_path=run_root / "input/pilot.sbatch",
        gate_executable=run_root / "qualified/ambit-pilot-gate-v01",
        gate_sha256=digest(payloads["gate"]),
        sif_path=run_root / "qualified/pilot-csv-summary-v01.sif",
        sif_sha256=digest(payloads["sif"]),
        input_path=run_root / "qualified/input_v01.csv",
        input_sha256=digest(payloads["input"]),
        output_directory=run_root / "workload-output",
    )
    config = PilotPreparationConfiguration(
        batch=batch,
        expected_submitter_uid=39200065,
        eligible_nodes=("white-lion-node1", "white-lion-node2"),
        staging_root=Path(f"/var/lib/ambit/pilot/staging/{run_id}"),
        evidence_root=Path(f"/var/lib/ambit/pilot/evidence/{run_id}"),
        harness_sha256=digest(payloads["harness"]),
        python_interpreter_path=Path("/usr/bin/python3.10"),
        python_interpreter_sha256="5" * 64,
        collector_sha256=digest(payloads["collector"]),
        bpf_object_sha256=digest(payloads["bpf"]),
        scontrol_path=Path("/usr/bin/scontrol"),
        scontrol_sha256="8" * 64,
        sacct_path=Path("/usr/bin/sacct"),
        sacct_sha256="9" * 64,
        bpftool_path=Path("/usr/lib/linux-tools-5.15.0-194/bpftool"),
        bpftool_sha256="a" * 64,
        poll_interval_milliseconds=250,
        job_ready_timeout_seconds=300,
        workflow_timeout_seconds=900,
    )
    return config, PilotPreparationSources(
        gate=paths["gate"],
        sif=paths["sif"],
        input_file=paths["input"],
        harness=paths["harness"],
        collector=paths["collector"],
        bpf_object=paths["bpf"],
    )


def fixture_v02(tmp_path: Path):
    config, sources = fixture(tmp_path)
    batch = config.batch
    return (
        replace(
            config,
            batch=PilotBatchArtifactV02Configuration(
                run_id=batch.run_id,
                nonce=batch.nonce,
                cluster_name=batch.cluster_name,
                coordination_root=batch.coordination_root,
                run_root=batch.run_root,
                batch_script_path=batch.batch_script_path,
                gate_executable=batch.gate_executable,
                gate_sha256=batch.gate_sha256,
                sif_path=batch.run_root
                / "qualified/pilot-csv-summary-witness-v02.sif",
                sif_sha256=batch.sif_sha256,
                witness_sha256="b" * 64,
                invocation_ordinal=1,
                input_path=batch.input_path,
                input_sha256=batch.input_sha256,
                output_directory=batch.output_directory,
            ),
        ),
        sources,
    )


def test_materialization_freezes_runtime_and_ansible_source_files(tmp_path: Path) -> None:
    config, sources = fixture(tmp_path)
    files = materialize_pilot_preparation(config, sources)

    assert stat.S_IMODE(files.run_root.stat().st_mode) == 0o700
    assert stat.S_IMODE(files.coordination_root.stat().st_mode) == 0o700
    assert stat.S_IMODE(files.workload_output.stat().st_mode) == 0o700
    assert stat.S_IMODE(files.qualified_gate.stat().st_mode) == 0o555
    assert stat.S_IMODE(files.qualified_sif.stat().st_mode) == 0o444
    assert stat.S_IMODE(files.qualified_input.stat().st_mode) == 0o444
    assert stat.S_IMODE(files.ansible_harness.stat().st_mode) == 0o555
    assert stat.S_IMODE(files.ansible_collector.stat().st_mode) == 0o555
    assert stat.S_IMODE(files.ansible_bpf_object.stat().st_mode) == 0o444
    assert files.ansible_batch_plan.read_bytes() == files.batch_plan.read_bytes()
    manifest = json.loads(files.manifest.read_bytes())
    assert manifest["run_id"] == config.batch.run_id
    assert manifest["status"] == "complete"
    assert len(manifest["files"]) == 11


def test_v02_materialization_freezes_witness_sif_and_versioned_manifest(
    tmp_path: Path,
) -> None:
    config, sources = fixture_v02(tmp_path)
    files = materialize_pilot_preparation(config, sources)

    assert files.qualified_sif.name == "pilot-csv-summary-witness-v02.sif"
    assert json.loads(files.batch_plan.read_bytes())["schema_version"].endswith(
        "/v0.2"
    )
    assert json.loads(files.manifest.read_bytes())["schema_version"].endswith(
        "/v0.2"
    )
    assert verify_materialized_pilot_preparation(config) == files


def test_v02_operator_command_prepares_complete_witness_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config, sources = fixture_v02(tmp_path)
    args = [
        "--run-parent", str(config.batch.run_root.parent),
        "--run-id", config.batch.run_id,
        "--nonce", config.batch.nonce,
        "--cluster-name", config.batch.cluster_name,
        "--submitter-uid", str(config.expected_submitter_uid),
        "--witness-sha256", config.batch.witness_sha256,
        "--invocation-ordinal", str(config.batch.invocation_ordinal),
    ]
    for node in reversed(config.eligible_nodes):
        args.extend(("--eligible-node", node))
    for name, path, sha256 in (
        ("gate", sources.gate, config.batch.gate_sha256),
        ("sif", sources.sif, config.batch.sif_sha256),
        ("input", sources.input_file, config.batch.input_sha256),
        ("harness", sources.harness, config.harness_sha256),
        ("collector", sources.collector, config.collector_sha256),
        ("bpf-object", sources.bpf_object, config.bpf_object_sha256),
    ):
        args.extend((f"--{name}-source", str(path), f"--{name}-sha256", sha256))
    for name, path, sha256 in (
        ("python-interpreter", config.python_interpreter_path, config.python_interpreter_sha256),
        ("scontrol", config.scontrol_path, config.scontrol_sha256),
        ("sacct", config.sacct_path, config.sacct_sha256),
        ("bpftool", config.bpftool_path, config.bpftool_sha256),
    ):
        args.extend((f"--{name}-path", str(path), f"--{name}-sha256", sha256))

    assert preparation_v02_main(args) == 0
    output = capsys.readouterr().out
    assert "lifecycle=v0.2\n" in output
    assert "verification=pass\n" in output


def test_source_digest_failure_occurs_before_run_creation(tmp_path: Path) -> None:
    config, sources = fixture(tmp_path)
    changed = replace(config, harness_sha256="f" * 64)

    with pytest.raises(PilotPreparationStoreError, match="source digest"):
        materialize_pilot_preparation(changed, sources)

    assert not config.batch.run_root.exists()


def test_existing_run_is_never_reused(tmp_path: Path) -> None:
    config, sources = fixture(tmp_path)
    materialize_pilot_preparation(config, sources)

    with pytest.raises(PilotPreparationStoreError, match="already exists"):
        materialize_pilot_preparation(config, sources)


def test_operator_command_prepares_the_complete_run(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    config, sources = fixture(tmp_path)
    args = [
        "--run-parent", str(config.batch.run_root.parent),
        "--run-id", config.batch.run_id,
        "--nonce", config.batch.nonce,
        "--cluster-name", config.batch.cluster_name,
        "--submitter-uid", str(config.expected_submitter_uid),
    ]
    for node in reversed(config.eligible_nodes):
        args.extend(("--eligible-node", node))
    source_values = (
        ("gate", sources.gate, config.batch.gate_sha256),
        ("sif", sources.sif, config.batch.sif_sha256),
        ("input", sources.input_file, config.batch.input_sha256),
        ("harness", sources.harness, config.harness_sha256),
        ("collector", sources.collector, config.collector_sha256),
        ("bpf-object", sources.bpf_object, config.bpf_object_sha256),
    )
    for name, path, sha256 in source_values:
        args.extend((f"--{name}-source", str(path), f"--{name}-sha256", sha256))
    tool_values = (
        ("python-interpreter", config.python_interpreter_path, config.python_interpreter_sha256),
        ("scontrol", config.scontrol_path, config.scontrol_sha256),
        ("sacct", config.sacct_path, config.sacct_sha256),
        ("bpftool", config.bpftool_path, config.bpftool_sha256),
    )
    for name, path, sha256 in tool_values:
        args.extend((f"--{name}-path", str(path), f"--{name}-sha256", sha256))

    assert preparation_main(args) == 0
    output = capsys.readouterr().out
    assert f"run_root={config.batch.run_root}\n" in output
    assert f"ansible_source={config.batch.run_root / 'ansible-source'}\n" in output
    assert "verification=pass\n" in output


def test_independent_verifier_rebuilds_and_accepts_complete_preparation(
    tmp_path: Path,
) -> None:
    config, sources = fixture(tmp_path)
    expected = materialize_pilot_preparation(config, sources)

    assert verify_materialized_pilot_preparation(config) == expected


@pytest.mark.parametrize(
    "relative_path",
    (
        "qualified/input_v01.csv",
        "ansible-source/pilot-batch-plan.json",
        "pilot-preparation-manifest.json",
    ),
)
def test_verifier_rejects_changed_modes(
    tmp_path: Path,
    relative_path: str,
) -> None:
    config, sources = fixture(tmp_path)
    materialize_pilot_preparation(config, sources)
    (config.batch.run_root / relative_path).chmod(0o600)

    with pytest.raises(PilotPreparationStoreError, match="unsafe or changed"):
        verify_materialized_pilot_preparation(config)


def test_verifier_rejects_missing_manifest_and_unknown_entries(tmp_path: Path) -> None:
    config, sources = fixture(tmp_path)
    files = materialize_pilot_preparation(config, sources)
    files.manifest.unlink()

    with pytest.raises(PilotPreparationStoreError, match="manifest"):
        verify_materialized_pilot_preparation(config)

    files.manifest.write_text("not trusted\n", encoding="utf-8")
    files.manifest.chmod(0o400)
    unknown = files.ansible_harness.parent / "unknown"
    unknown.write_bytes(b"unexpected\n")
    unknown.chmod(0o400)
    with pytest.raises(PilotPreparationStoreError, match="entries"):
        verify_materialized_pilot_preparation(config)


def test_verifier_rejects_changed_bytes_even_when_mode_is_restored(tmp_path: Path) -> None:
    config, sources = fixture(tmp_path)
    files = materialize_pilot_preparation(config, sources)
    files.ansible_collector.chmod(0o600)
    files.ansible_collector.write_bytes(b"changed-collector\n")
    files.ansible_collector.chmod(0o555)

    with pytest.raises(PilotPreparationStoreError, match="unsafe or changed"):
        verify_materialized_pilot_preparation(config)
