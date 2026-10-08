from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.pilot_apptainer_invocation_projection_run import (
    PilotApptainerInvocationProjectionRunError,
    build_pilot_apptainer_invocation_projection_from_directories,
)
from src.ambit.storage.json_pilot_apptainer_invocation_projection import (
    read_pilot_apptainer_invocation_projection,
)
from src.ambit.storage.json_pilot_task_process_projection import (
    encode_pilot_task_process_projection,
)
from tests.ambit.test_pilot_apptainer_invocation_projection import (
    canonical,
    inputs,
)


def materialize(root: Path) -> tuple[Path, Path]:
    values = inputs()
    invocation = root / "invocation"
    identity = root / "identity"
    invocation.mkdir()
    identity.mkdir()
    payloads = {
        "manifest.json": canonical(values["manifest"]),
        "invocation-plan.json": canonical(values["plan"]),
        "candidate.json": canonical(values["candidate"]),
        "qualification.json": canonical(values["qualification"]),
    }
    for name, payload in payloads.items():
        (invocation / name).write_bytes(payload)
    (identity / "task-process-projection.json").write_bytes(
        encode_pilot_task_process_projection(values["process_projection"])
    )
    return invocation, identity


def test_directory_runner_verifies_sources_then_writes_one_projection(
    tmp_path: Path,
) -> None:
    invocation, identity = materialize(tmp_path)
    output = tmp_path / "derived" / "apptainer-invocation-projection.json"
    output.parent.mkdir()

    result = build_pilot_apptainer_invocation_projection_from_directories(
        invocation, identity, output
    )

    assert result.output_path == output
    assert read_pilot_apptainer_invocation_projection(output) == result.projection
    assert result.projection.binding_status == "witness-worker-exec-confirmed"


def test_directory_runner_rejects_tampered_manifest_bound_source(
    tmp_path: Path,
) -> None:
    invocation, identity = materialize(tmp_path)
    qualification = json.loads((invocation / "qualification.json").read_bytes())
    qualification["worker_binding_status"] = "unbound"
    (invocation / "qualification.json").write_bytes(canonical(qualification))
    output = tmp_path / "out.json"

    with pytest.raises(
        PilotApptainerInvocationProjectionRunError,
        match="cannot produce",
    ):
        build_pilot_apptainer_invocation_projection_from_directories(
            invocation, identity, output
        )
    assert not output.exists()


def test_directory_runner_rejects_symlinked_or_existing_output(tmp_path: Path) -> None:
    invocation, identity = materialize(tmp_path)
    outside = tmp_path / "outside.json"
    outside.write_text("{}\n")
    (invocation / "candidate.json").unlink()
    (invocation / "candidate.json").symlink_to(outside)

    with pytest.raises(PilotApptainerInvocationProjectionRunError, match="regular"):
        build_pilot_apptainer_invocation_projection_from_directories(
            invocation, identity, tmp_path / "out.json"
        )

    (invocation / "candidate.json").unlink()
    (invocation / "candidate.json").write_bytes(canonical(inputs()["candidate"]))
    existing = tmp_path / "existing.json"
    existing.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        build_pilot_apptainer_invocation_projection_from_directories(
            invocation, identity, existing
        )
