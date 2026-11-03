from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import src.ambit.lammps_native_stream_canonicalization as canonicalization


RUN_ID = "lammps-deterministic-controller-qualification-20261103-004-nominal"


def _canonical(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _source(tmp_path: Path) -> Path:
    root = tmp_path / "native-import"
    for node in ("white-lion-node1", "white-lion-node2"):
        for channel in ("process-lifecycle", "filesystem", "network-service"):
            stream = root / "nodes" / node / "streams" / channel
            stream.mkdir(parents=True)
            (stream / "manifest.json").write_bytes(_canonical({"node": node}))
    (root / "native-evidence-index.json").write_bytes(
        _canonical(
            {
                "schema_version": "ambit.lammps-native-evidence-import/v0.3",
                "status": "native-evidence-imported-rank-bound-not-measured",
                "run_id": RUN_ID,
                "job_id": 14450,
                "step_number": 0,
                "task_identity_count": 4,
                "nodes": [
                    {"node_name": "white-lion-node1", "local_task_ids": [0, 1]},
                    {"node_name": "white-lion-node2", "local_task_ids": [0, 1]},
                ],
                "verification": "pass",
            }
        )
    )
    (root / "SHA256SUMS").write_bytes(b"native import manifest\n")
    return root


def _patch_channels(monkeypatch: pytest.MonkeyPatch, *, lost: int = 0) -> None:
    def materialize(source: Path, destination: Path):
        if not destination.parent.is_dir():
            raise RuntimeError("output parent is unavailable")
        destination.mkdir()
        payload = _canonical({"source": str(source)})
        (destination / "manifest.json").write_bytes(payload)
        return SimpleNamespace(
            output_directory=destination,
            run_id=RUN_ID,
            event_count=3,
            lost_record_count=lost,
            disposition=SimpleNamespace(value="collected"),
            manifest_sha256=_sha(payload),
        )

    def verify(destination: Path):
        payload = (destination / "manifest.json").read_bytes()
        return SimpleNamespace(
            output_directory=destination,
            run_id=RUN_ID,
            event_count=3,
            lost_record_count=lost,
            disposition=SimpleNamespace(value="collected"),
            manifest_sha256=_sha(payload),
        )

    monkeypatch.setattr(
        canonicalization, "materialize_process_channel_capture", materialize
    )
    monkeypatch.setattr(
        canonicalization, "materialize_filesystem_channel_capture", materialize
    )
    monkeypatch.setattr(
        canonicalization, "materialize_network_channel_capture", materialize
    )
    monkeypatch.setattr(canonicalization, "verify_process_channel_capture", verify)
    monkeypatch.setattr(canonicalization, "verify_filesystem_channel_capture", verify)
    monkeypatch.setattr(canonicalization, "verify_network_channel_capture", verify)


def test_canonicalizes_and_replays_every_native_node_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    index = json.loads((source / "native-evidence-index.json").read_bytes())
    monkeypatch.setattr(
        canonicalization, "verify_lammps_native_evidence_import", lambda _: index
    )
    _patch_channels(monkeypatch)
    destination = tmp_path / "canonicalized"

    created = canonicalization.create_lammps_native_stream_canonicalization(
        native_import=source,
        expected_native_import_manifest_sha256=_sha(
            (source / "SHA256SUMS").read_bytes()
        ),
        runtime_zipapp_sha256="a" * 64,
        destination=destination,
    )
    replayed = canonicalization.verify_lammps_native_stream_canonicalization(
        destination
    )

    assert created == replayed
    assert created["status"] == "native-streams-canonicalized-binding-pending"
    assert created["authority_coverage"] == "process-binding-and-applicability-pending"
    assert created["node_count"] == 2
    assert created["channel_count"] == 6
    assert created["task_identity_count"] == 4
    assert all(item["lost_record_count"] == 0 for item in created["channels"])


def test_rejects_loss_in_a_canonicalized_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source(tmp_path)
    index = json.loads((source / "native-evidence-index.json").read_bytes())
    monkeypatch.setattr(
        canonicalization, "verify_lammps_native_evidence_import", lambda _: index
    )
    _patch_channels(monkeypatch, lost=1)

    with pytest.raises(
        canonicalization.LammpsNativeStreamCanonicalizationError,
        match="loss-free",
    ):
        canonicalization.create_lammps_native_stream_canonicalization(
            native_import=source,
            expected_native_import_manifest_sha256=_sha(
                (source / "SHA256SUMS").read_bytes()
            ),
            runtime_zipapp_sha256="a" * 64,
            destination=tmp_path / "rejected",
        )
