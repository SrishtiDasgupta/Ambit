from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.ambit.production_negative_cancellation_accounting import (
    ProductionNegativeCancellationAccountingConfiguration,
    observe_production_negative_cancellation_accounting,
)
from src.ambit.production_negative_cancellation_linux import (
    execute_production_negative_cancellation,
)
from src.ambit.production_negative_cancellation_verifier import (
    ProductionNegativeCancellationVerifierError,
    verify_production_negative_cancellation_source,
)
from src.ambit.slurm_snapshot_collector import SlurmCommandResult

from .test_production_negative_cancellation_linux import (
    _configuration,
    _prepare_ready,
    _transition,
)
from .test_production_seven_channel_lifecycle_linux import inputs


def _wrapped(value: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": value}


def _accounting_payload(live) -> bytes:
    subject = live.ready.subject
    document = {
        "meta": {
            "plugin": {"data_parser": "data_parser/v0.0.43"},
            "command": ["show", "sacct"],
            "slurm": {"release": "25.05.3", "cluster": subject.cluster_name},
        },
        "jobs": [
            {
                "cluster": subject.cluster_name,
                "job_id": subject.job_id,
                "name": "ambit-n05",
                "state": {"current": ["CANCELLED"], "reason": "None"},
                "partition": "batch",
                "nodes": subject.node_name,
                "allocation_nodes": 1,
                "time": {"submission": 1, "start": 2, "end": 3},
                "exit_code": {
                    "status": ["SIGNALED"],
                    "return_code": _wrapped(0),
                    "signal": {
                        "id": _wrapped(15),
                        "name": "Terminated",
                    },
                },
                "steps": [],
            }
        ],
        "errors": [],
        "warnings": [],
    }
    return json.dumps(document, separators=(",", ":")).encode() + b"\n"


def _source(tmp_path: Path):
    live, _, _ = inputs(tmp_path / "live")
    transaction = _configuration(tmp_path, live.apptainer_launch.barrier_root)
    _prepare_ready(transaction, live)
    sacct = tmp_path / "sacct"
    sacct.write_bytes(b"sacct-v1\n")
    sacct.chmod(0o700)
    accounting = ProductionNegativeCancellationAccountingConfiguration(
        run_id=live.ready.run_id,
        cluster_name=live.ready.subject.cluster_name,
        slurm_version="slurm 25.05.3",
        collector_host=live.ready.subject.node_name,
        sacct_path=sacct,
        sacct_sha256=hashlib.sha256(sacct.read_bytes()).hexdigest(),
        retry_interval_seconds=0,
    )

    def runner(argv: tuple[str, ...], timeout: int) -> SlurmCommandResult:
        del timeout
        if argv[0] == str(transaction.scancel_path):
            return SlurmCommandResult(0, b"", b"")
        assert argv == (str(sacct), "--json", "-j", str(live.ready.subject.job_id))
        return SlurmCommandResult(0, _accounting_payload(live), b"")

    return execute_production_negative_cancellation(
        configuration=transaction,
        live=live,
        runner=runner,
        terminal_accounting_observer=lambda staging, job_id: (
            observe_production_negative_cancellation_accounting(
                staging=staging,
                job_id=job_id,
                configuration=accounting,
                runner=runner,
                sleeper=lambda interval: None,
            )
        ),
        controller_transition=lambda: _transition(live),
    )


def test_replays_complete_native_cancellation_source(tmp_path: Path) -> None:
    source = _source(tmp_path)

    verified = verify_production_negative_cancellation_source(source.directory)

    assert verified.evidence == source.evidence
    assert verified.accounting_attempts == 1
    assert len(verified.source_manifest_sha256) == 64


def test_replay_rejects_changed_command_bytes(tmp_path: Path) -> None:
    source = _source(tmp_path)
    stdout = source.directory / "scancel.stdout"
    stdout.write_bytes(b"changed\n")

    with pytest.raises(
        ProductionNegativeCancellationVerifierError,
        match="scancel record disagrees",
    ):
        verify_production_negative_cancellation_source(source.directory)


def test_replay_rejects_controller_still_inside_cancelled_job(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    path = source.directory / "controller-cgroup-transition.json"
    document = json.loads(path.read_bytes())
    document["cancellation_cgroup_path"] = document["joined_cgroup_path"]
    path.write_text(
        json.dumps(document, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        ProductionNegativeCancellationVerifierError,
        match="controller cgroup transition disagrees",
    ):
        verify_production_negative_cancellation_source(source.directory)
