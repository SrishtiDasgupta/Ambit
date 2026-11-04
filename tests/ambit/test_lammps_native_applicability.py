from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.ambit import lammps_native_applicability as applicability
from src.ambit.schemas.device_accelerator import DeviceAcceleratorApplicability


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(tmp_path: Path):
    native = tmp_path / "native"
    ranks = tmp_path / "ranks"
    native.mkdir()
    ranks.mkdir()
    (native / "SHA256SUMS").write_text("native\n")
    (ranks / "SHA256SUMS").write_text("ranks\n")
    nodes = []
    rank_nodes = []
    for node_index, node_name in enumerate(("node1", "node2")):
        snapshot = native / "nodes" / node_name / "snapshots"
        credential = snapshot / "credential-context"
        device = snapshot / "device-accelerator"
        credential.mkdir(parents=True)
        device.mkdir()
        (credential / "SHA256SUMS").write_text("credential\n")
        (device / "SHA256SUMS").write_text("device\n")
        pids = [1000 + node_index * 2, 1001 + node_index * 2]
        (device / "capture-provenance.json").write_text(
            json.dumps({"subject_tgid": pids[0]}, separators=(",", ":")) + "\n"
        )
        nodes.append({
            "node_name": node_name,
            "task_identities": [
                {"process_lifetime_identity": f"lifetime-{pid}"} for pid in pids
            ],
            "invocation_observations": [
                {
                    "global_task_id": node_index * 2 + local_id,
                    "local_task_id": local_id,
                    "task_pid": pid,
                }
                for local_id, pid in enumerate(pids)
            ],
        })
        rank_nodes.append({
            "node_name": node_name,
            "boot_id": f"boot-{node_index}",
            "rank_bindings": [
                {"local_task_id": local_id, "pid": pid}
                for local_id, pid in enumerate(pids)
            ],
        })
    imported = {
        "schema_version": "ambit.lammps-native-evidence-import/v0.5",
        "status": "native-evidence-imported-live-applicability-not-measured",
        "run_id": "run-1",
        "job_id": 42,
        "step_number": 0,
        "node_count": 2,
        "task_identity_count": 4,
        "nodes": nodes,
    }
    bound = {
        "status": "native-rank-processes-bound-applicability-pending",
        "run_id": "run-1",
        "job_id": 42,
        "step_number": 0,
        "node_count": 2,
        "nodes": rank_nodes,
    }
    return native, ranks, imported, bound


@pytest.mark.parametrize(
    "import_schema",
    (
        "ambit.lammps-native-evidence-import/v0.5",
        "ambit.lammps-native-evidence-import/v0.6",
    ),
)
def test_qualifies_exact_live_resource_and_invocation_applicability(
    monkeypatch, tmp_path: Path, import_schema: str
) -> None:
    native, ranks, imported, bound = _sources(tmp_path)
    imported["schema_version"] = import_schema
    monkeypatch.setattr(
        applicability, "verify_lammps_native_evidence_import", lambda _path: imported
    )
    monkeypatch.setattr(
        applicability, "verify_lammps_native_rank_process_binding", lambda _path: bound
    )

    def credential(path):
        node_index = int(path.parts[-3].removeprefix("node")) - 1
        pid = 1000 + node_index * 2
        return SimpleNamespace(
            subject=SimpleNamespace(
                tgid=pid, process_lifetime_identity=f"lifetime-{pid}"
            ),
            snapshot=SimpleNamespace(
                run_id="run-1",
                node_name=f"node{node_index + 1}",
                coverage_complete=True,
                annotations=(),
            ),
        )

    def device(path):
        node_index = int(path.parts[-3].removeprefix("node")) - 1
        return SimpleNamespace(snapshot=SimpleNamespace(
            run_id="run-1",
            job_id=42,
            node_name=f"node{node_index + 1}",
            boot_id=f"boot-{node_index}",
            applicability=DeviceAcceleratorApplicability.NOT_APPLICABLE,
        ))

    monkeypatch.setattr(applicability, "verify_credential_context_capture", credential)
    monkeypatch.setattr(applicability, "verify_device_accelerator_capture", device)
    destination = tmp_path / "applicability"

    created = applicability.create_lammps_native_applicability(
        native_import=native,
        rank_process_binding=ranks,
        destination=destination,
        native_import_manifest_sha256=_sha(native / "SHA256SUMS"),
        rank_process_binding_manifest_sha256=_sha(ranks / "SHA256SUMS"),
        runtime_zipapp_sha256="a" * 64,
    )

    assert applicability.verify_lammps_native_applicability(destination) == created
    assert created["status"] == (
        "native-resource-and-invocation-applicability-qualified"
    )
    assert created["rank_count"] == 4
    assert created["invocation_applicability"] == "required-and-observed"


def test_rejects_rank_invocation_pid_disagreement(monkeypatch, tmp_path: Path) -> None:
    native, ranks, imported, bound = _sources(tmp_path)
    imported["nodes"][0]["invocation_observations"][0]["task_pid"] = 9999
    monkeypatch.setattr(
        applicability, "verify_lammps_native_evidence_import", lambda _path: imported
    )
    monkeypatch.setattr(
        applicability, "verify_lammps_native_rank_process_binding", lambda _path: bound
    )

    with pytest.raises(
        applicability.LammpsNativeApplicabilityError,
        match="rank invocation applicability disagrees",
    ):
        applicability._derive(native, ranks)
