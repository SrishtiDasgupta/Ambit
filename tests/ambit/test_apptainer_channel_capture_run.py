from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.apptainer_channel_capture_run import (
    APPTAINER_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01,
    ApptainerChannelCaptureRunError,
    materialize_apptainer_channel_capture,
    verify_apptainer_channel_capture,
)
from src.ambit.apptainer_channel_capture_cli import main
from src.ambit.schemas.apptainer_invocation import (
    ApptainerProcessIdentityStrength,
    ApptainerWorkerBindingKind,
)
from src.ambit.schemas.sensor_bundle import (
    SensorChannel,
    SensorTerminalDisposition,
)
from src.ambit.storage.json_apptainer_invocation import (
    read_apptainer_invocation_observation,
)
from src.ambit.storage.json_sensor_bundle import decode_sensor_channel_outcome
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from tests.ambit.test_pilot_apptainer_invocation_projection import canonical, inputs


def _sources(root: Path) -> tuple[Path, Path]:
    values = inputs()
    invocation = root / "invocation"
    invocation.mkdir()
    payloads = {
        "invocation-plan.json": canonical(values["plan"]),
        "candidate.json": canonical(values["candidate"]),
        "qualification.json": canonical(values["qualification"]),
    }
    for name, payload in payloads.items():
        (invocation / name).write_bytes(payload)
    (invocation / "manifest.json").write_bytes(canonical(values["manifest"]))
    process_projection = root / "task-process-projection.json"
    process_projection.write_bytes(
        encode_pilot_task_process_projection(values["process_projection"])
    )
    return invocation, process_projection


def test_qualified_sources_materialize_pilot_independent_channel(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"

    capture = materialize_apptainer_channel_capture(
        invocation_directory=invocation,
        process_projection_path=process_projection,
        destination=destination,
    )

    observation = read_apptainer_invocation_observation(
        destination / "apptainer-invocation.json"
    )
    outcome = decode_sensor_channel_outcome(
        (destination / "channel-outcome.json").read_bytes()
    )
    assert capture.observation == observation
    assert capture.outcome == outcome
    assert observation.process_identity_strength is (
        ApptainerProcessIdentityStrength.VERIFIED_START
    )
    assert observation.worker_binding is (
        ApptainerWorkerBindingKind.WITNESS_WORKER_EXEC_CONFIRMED
    )
    assert outcome.channel is SensorChannel.APPTAINER
    assert outcome.disposition is SensorTerminalDisposition.COLLECTED
    assert outcome.observed_records == 1
    assert outcome.lost_records == 0
    assert outcome.evidence_artifact_ids == (
        APPTAINER_CHANNEL_EVIDENCE_ARTIFACT_IDS_V01
    )
    assert set(path.name for path in destination.iterdir()) == {
        "SHA256SUMS",
        "apptainer-invocation.json",
        "channel-outcome.json",
        "provenance.json",
        "source",
    }
    verified = verify_apptainer_channel_capture(destination)
    assert verified.observation == observation
    assert verified.outcome == outcome
    assert verified.manifest_sha256 == capture.manifest_sha256


def test_capture_manifest_covers_every_derived_artifact(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"
    materialize_apptainer_channel_capture(
        invocation_directory=invocation,
        process_projection_path=process_projection,
        destination=destination,
    )

    declared = {}
    for line in (destination / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        declared[name] = digest
    actual = {
        path.relative_to(destination).as_posix()
        for path in destination.rglob("*")
        if path.is_file() and path.name != "SHA256SUMS"
    }
    assert set(declared) == actual
    assert {
        "apptainer-invocation.json",
        "channel-outcome.json",
        "provenance.json",
        "source/invocation/manifest.json",
        "source/task-process-projection.json",
    }.issubset(declared)


def test_source_tampering_is_rejected_without_partial_publication(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    candidate = json.loads((invocation / "candidate.json").read_bytes())
    candidate["node_name"] = "different-node"
    (invocation / "candidate.json").write_bytes(canonical(candidate))
    destination = tmp_path / "apptainer-channel"

    with pytest.raises(ApptainerChannelCaptureRunError, match="manifest"):
        materialize_apptainer_channel_capture(
            invocation_directory=invocation,
            process_projection_path=process_projection,
            destination=destination,
        )

    assert not destination.exists()
    assert not destination.with_name(destination.name + ".partial").exists()


def test_unindexed_or_symlinked_source_is_rejected(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    (invocation / "extra").write_bytes(b"unindexed")
    with pytest.raises(ApptainerChannelCaptureRunError, match="complete directory"):
        materialize_apptainer_channel_capture(
            invocation_directory=invocation,
            process_projection_path=process_projection,
            destination=tmp_path / "extra-output",
        )

    (invocation / "extra").unlink()
    real = invocation / "candidate.json"
    outside = tmp_path / "outside.json"
    real.rename(outside)
    real.symlink_to(outside)
    with pytest.raises(ApptainerChannelCaptureRunError, match="non-symlink"):
        materialize_apptainer_channel_capture(
            invocation_directory=invocation,
            process_projection_path=process_projection,
            destination=tmp_path / "symlink-output",
        )


def test_process_projection_substitution_is_rejected(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    payload = json.loads(process_projection.read_bytes())
    payload["run_id"] = "different-run"
    process_projection.write_bytes(canonical(payload))

    with pytest.raises(ApptainerChannelCaptureRunError, match="cannot be replayed"):
        materialize_apptainer_channel_capture(
            invocation_directory=invocation,
            process_projection_path=process_projection,
            destination=tmp_path / "output",
        )


def test_existing_destination_is_never_replaced(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"
    destination.mkdir()

    with pytest.raises(FileExistsError):
        materialize_apptainer_channel_capture(
            invocation_directory=invocation,
            process_projection_path=process_projection,
            destination=destination,
        )


def test_verifier_replays_sources_and_rejects_derived_tampering(tmp_path: Path) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"
    materialize_apptainer_channel_capture(
        invocation_directory=invocation,
        process_projection_path=process_projection,
        destination=destination,
    )
    observation = destination / "apptainer-invocation.json"
    value = json.loads(observation.read_bytes())
    value["node_name"] = "different-node"
    observation.write_bytes(canonical(value))

    with pytest.raises(ApptainerChannelCaptureRunError, match="checksum manifest"):
        verify_apptainer_channel_capture(destination)


def test_verifier_rejects_manifest_consistent_semantic_substitution(
    tmp_path: Path,
) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"
    materialize_apptainer_channel_capture(
        invocation_directory=invocation,
        process_projection_path=process_projection,
        destination=destination,
    )
    observation = destination / "apptainer-invocation.json"
    value = json.loads(observation.read_bytes())
    value["node_name"] = "different-node"
    observation.write_bytes(canonical(value))
    entries = {}
    for path in destination.rglob("*"):
        if path.is_file() and path.name != "SHA256SUMS":
            relative = path.relative_to(destination).as_posix()
            entries[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    (destination / "SHA256SUMS").write_text(
        "".join(f"{entries[name]}  {name}\n" for name in sorted(entries))
    )

    with pytest.raises(ApptainerChannelCaptureRunError, match="replayed"):
        verify_apptainer_channel_capture(destination)


def test_cli_materializes_and_replays_the_same_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    invocation, process_projection = _sources(tmp_path)
    destination = tmp_path / "apptainer-channel"

    assert main(
        (
            "materialize",
            str(invocation),
            str(process_projection),
            str(destination),
        )
    ) == 0
    assert "verification=pass" in capsys.readouterr().out
    assert main(("verify", str(destination))) == 0
    output = capsys.readouterr().out
    assert "worker_binding=witness-worker-exec-confirmed" in output
