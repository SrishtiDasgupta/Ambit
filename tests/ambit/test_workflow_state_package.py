from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.storage.json_workflow_state import decode_workflow_state_timeline
from src.ambit.storage.jsonl_canonical_records import write_canonical_record_stream
from src.ambit.workflow_state_package import (
    WorkflowStatePackageError,
    materialize_workflow_state_package,
    verify_workflow_state_package,
)
from tests.ambit.test_workflow_state_reconstruction import (
    CLOCK,
    RUN_ID,
    _observed,
    _proposal,
)
from src.ambit.schemas.state_change_records import SlurmJobState, WorkflowStageV02


def _source(root: Path) -> tuple[Path, Path]:
    running = _observed(1, SlurmJobState.RUNNING, 90)
    records = (
        running,
        _proposal(2, WorkflowStageV02.PREPARE, None, 10),
        _proposal(
            3,
            WorkflowStageV02.SUBMIT_OR_LAUNCH,
            WorkflowStageV02.PREPARE,
            20,
            causes=(running.envelope.record_id,),
        ),
        _proposal(
            4,
            WorkflowStageV02.MONITOR,
            WorkflowStageV02.SUBMIT_OR_LAUNCH,
            30,
            causes=(running.envelope.record_id,),
        ),
        _proposal(
            5,
            WorkflowStageV02.EXECUTE,
            WorkflowStageV02.MONITOR,
            100,
            causes=(running.envelope.record_id,),
        ),
    )
    source = root / "state-records.jsonl"
    write_canonical_record_stream(source, records, expected_run_id=RUN_ID)
    implementation = root / "workflow-state-reconstructor.py"
    implementation.write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/workflow_state_reconstruction.py"
        ).read_bytes()
    )
    return source, implementation


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def test_materializes_and_independently_replays_source_bound_package(
    tmp_path: Path,
) -> None:
    source, implementation = _source(tmp_path)
    destination = tmp_path / "workflow-state"

    created = materialize_workflow_state_package(
        source_stream=source,
        expected_source_sha256=_digest(source.read_bytes()),
        destination=destination,
        run_id=RUN_ID,
        clock_domain_id=CLOCK,
        reconstructor_path=implementation,
    )
    replayed = verify_workflow_state_package(
        directory=destination,
        reconstructor_path=implementation,
    )

    assert created == replayed
    assert decode_workflow_state_timeline(
        (destination / "workflow-state-timeline.json").read_bytes()
    ) == created.timeline
    provenance = json.loads(
        (destination / "workflow-state-provenance.json").read_bytes()
    )
    assert provenance["source_stream_sha256"] == _digest(source.read_bytes())
    assert provenance["reconstructor_sha256"] == _digest(
        implementation.read_bytes()
    )
    assert set(destination.iterdir()) == {
        destination / "SHA256SUMS",
        destination / "state-records.jsonl",
        destination / "workflow-state-provenance.json",
        destination / "workflow-state-timeline.json",
    }


def test_refuses_existing_final_or_partial_destination(tmp_path: Path) -> None:
    source, implementation = _source(tmp_path)
    destination = tmp_path / "workflow-state"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        materialize_workflow_state_package(
            source_stream=source,
            expected_source_sha256=_digest(source.read_bytes()),
            destination=destination,
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )

    destination.rmdir()
    destination.with_name(f"{destination.name}.partial").mkdir()
    with pytest.raises(FileExistsError):
        materialize_workflow_state_package(
            source_stream=source,
            expected_source_sha256=_digest(source.read_bytes()),
            destination=destination,
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )


def test_replay_rejects_manifest_consistent_timeline_substitution(
    tmp_path: Path,
) -> None:
    source, implementation = _source(tmp_path)
    destination = tmp_path / "workflow-state"
    materialize_workflow_state_package(
        source_stream=source,
        expected_source_sha256=_digest(source.read_bytes()),
        destination=destination,
        run_id=RUN_ID,
        clock_domain_id=CLOCK,
        reconstructor_path=implementation,
    )
    timeline = destination / "workflow-state-timeline.json"
    timeline.write_bytes(timeline.read_bytes().replace(b'"execute"', b'"monitor"'))
    payloads = {
        path.name: path.read_bytes()
        for path in destination.iterdir()
        if path.name != "SHA256SUMS"
    }
    (destination / "SHA256SUMS").write_text(
        "".join(
            f"{_digest(payloads[name])}  {name}\n" for name in sorted(payloads)
        ),
        encoding="ascii",
    )

    with pytest.raises(WorkflowStatePackageError):
        verify_workflow_state_package(
            directory=destination,
            reconstructor_path=implementation,
        )


def test_replay_rejects_changed_reconstructor_identity(tmp_path: Path) -> None:
    source, implementation = _source(tmp_path)
    destination = tmp_path / "workflow-state"
    materialize_workflow_state_package(
        source_stream=source,
        expected_source_sha256=_digest(source.read_bytes()),
        destination=destination,
        run_id=RUN_ID,
        clock_domain_id=CLOCK,
        reconstructor_path=implementation,
    )
    implementation.write_bytes(b"changed\n")

    with pytest.raises(WorkflowStatePackageError):
        verify_workflow_state_package(
            directory=destination,
            reconstructor_path=implementation,
        )


def test_materializer_rejects_claimed_source_that_is_not_loaded_implementation(
    tmp_path: Path,
) -> None:
    source, implementation = _source(tmp_path)
    implementation.write_bytes(b"not-the-loaded-reconstructor\n")

    with pytest.raises(WorkflowStatePackageError, match="loaded implementation"):
        materialize_workflow_state_package(
            source_stream=source,
            expected_source_sha256=_digest(source.read_bytes()),
            destination=tmp_path / "workflow-state",
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )


def test_materializer_rejects_noncanonical_or_symlink_source(tmp_path: Path) -> None:
    source, implementation = _source(tmp_path)
    noncanonical = tmp_path / "noncanonical.jsonl"
    noncanonical.write_bytes(source.read_bytes().replace(b'{"envelope"', b'{ "envelope"'))
    with pytest.raises(WorkflowStatePackageError):
        materialize_workflow_state_package(
            source_stream=noncanonical,
            expected_source_sha256=_digest(noncanonical.read_bytes()),
            destination=tmp_path / "bad-package",
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )

    link = tmp_path / "source-link.jsonl"
    link.symlink_to(source)
    with pytest.raises(WorkflowStatePackageError):
        materialize_workflow_state_package(
            source_stream=link,
            expected_source_sha256=_digest(source.read_bytes()),
            destination=tmp_path / "linked-package",
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )


def test_materializer_reports_semantically_incomplete_state_source(
    tmp_path: Path,
) -> None:
    implementation = tmp_path / "workflow-state-reconstructor.py"
    implementation.write_bytes(
        (
            Path(__file__).resolve().parents[2]
            / "src/ambit/workflow_state_reconstruction.py"
        ).read_bytes()
    )
    source = tmp_path / "observations-only.jsonl"
    write_canonical_record_stream(
        source,
        (_observed(1, SlurmJobState.RUNNING, 90),),
        expected_run_id=RUN_ID,
    )

    with pytest.raises(
        WorkflowStatePackageError, match="workflow-state reconstruction failed"
    ):
        materialize_workflow_state_package(
            source_stream=source,
            expected_source_sha256=_digest(source.read_bytes()),
            destination=tmp_path / "workflow-state",
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )


def test_materializer_rejects_a_declared_source_digest_mismatch(
    tmp_path: Path,
) -> None:
    source, implementation = _source(tmp_path)

    with pytest.raises(WorkflowStatePackageError, match="source digest disagrees"):
        materialize_workflow_state_package(
            source_stream=source,
            expected_source_sha256="f" * 64,
            destination=tmp_path / "workflow-state",
            run_id=RUN_ID,
            clock_domain_id=CLOCK,
            reconstructor_path=implementation,
        )
