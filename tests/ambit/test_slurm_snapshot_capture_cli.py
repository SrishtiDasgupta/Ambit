from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from src.ambit.schemas.slurm_normalization_report import (
    SlurmNormalizationDisposition,
)
from src.ambit.slurm_snapshot_capture_cli import (
    SlurmCaptureSystem,
    main,
    run_subprocess_slurm_command,
)
from src.ambit.slurm_snapshot_collector import (
    SlurmCommandResult,
    SlurmCommandTimedOut,
)
from src.ambit.storage.json_slurm_normalization import (
    read_slurm_normalization_report,
)
from src.ambit.storage.json_slurm_snapshot import read_slurm_snapshot_result


def wrapped(number: int) -> dict[str, object]:
    return {"set": True, "infinite": False, "number": number}


def live_job_payload() -> bytes:
    value = {
        "meta": {
            "plugin": {"data_parser": "data_parser/v0.0.43"},
            "slurm": {"release": "25.05.3", "cluster": "white-lion"},
        },
        "jobs": [
            {
                "cluster": "white-lion",
                "job_id": 14121,
                "name": "ambit-identity-pilot",
                "job_state": ["RUNNING"],
                "partition": "batch",
                "nodes": "white-lion-node3",
                "batch_host": "white-lion-node3",
                "node_count": wrapped(1),
                "tasks": wrapped(1),
                "cpus": wrapped(1),
                "submit_time": wrapped(1791108470),
                "start_time": wrapped(1791108471),
            }
        ],
        "errors": [],
        "warnings": [],
    }
    return json.dumps(value, separators=(",", ":")).encode() + b"\n"


@dataclass
class FakeSystem(SlurmCaptureSystem):
    payload: bytes
    effective_user_id: int = 1000
    version: bytes = b"slurm 25.05.3\n"

    def __post_init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], int]] = []

    def geteuid(self) -> int:
        return self.effective_user_id

    def hostname(self) -> str:
        return "white-lion-login"

    def run(
        self, argv: tuple[str, ...], timeout_seconds: int
    ) -> SlurmCommandResult:
        self.calls.append((argv, timeout_seconds))
        if argv[-1] == "--version":
            return SlurmCommandResult(0, self.version, b"")
        return SlurmCommandResult(0, self.payload, b"")


def executable(path: Path) -> Path:
    path.write_bytes(b"placeholder")
    path.chmod(0o700)
    return path


def arguments(tmp_path: Path) -> tuple[list[str], Path, Path, Path, Path]:
    raw = tmp_path / "raw"
    derived = tmp_path / "derived"
    raw.mkdir()
    derived.mkdir()
    scontrol = executable(tmp_path / "scontrol")
    sacct = executable(tmp_path / "sacct")
    argv = [
        "--raw-root", str(raw),
        "--derived-root", str(derived),
        "--snapshot-id", "live-job-001",
        "--normalization-id", "normalize-live-job-001",
        "--run-id", "pilot-run-001",
        "--kind", "live-job",
        "--cluster-name", "white-lion",
        "--job-id", "14121",
        "--scontrol-path", str(scontrol),
        "--sacct-path", str(sacct),
        "--timeout-seconds", "17",
    ]
    return argv, raw, derived, scontrol, sacct


def test_subprocess_runner_uses_no_shell_and_returns_exact_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed: dict[str, object] = {}

    def fake_run(argv: tuple[str, ...], **kwargs: object) -> object:
        observed["argv"] = argv
        observed.update(kwargs)
        return subprocess.CompletedProcess(argv, 3, b"out\x00", b"err\xff")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = run_subprocess_slurm_command(("/usr/bin/scontrol", "--version"), 9)

    assert result == SlurmCommandResult(3, b"out\x00", b"err\xff")
    assert observed == {
        "argv": ("/usr/bin/scontrol", "--version"),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "timeout": 9,
        "check": False,
        "shell": False,
    }


def test_subprocess_timeout_preserves_partial_bytes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def timeout(argv: tuple[str, ...], **kwargs: object) -> object:
        raise subprocess.TimeoutExpired(
            argv, 4, output=b"partial-out", stderr=b"partial-err"
        )

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(SlurmCommandTimedOut) as raised:
        run_subprocess_slurm_command(("/usr/bin/sacct", "--json"), 4)
    assert raised.value.stdout == b"partial-out"
    assert raised.value.stderr == b"partial-err"


def test_successful_command_discovers_provenance_and_runs_complete_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv, raw, derived, scontrol, _ = arguments(tmp_path)
    system = FakeSystem(live_job_payload())

    status = main(argv, system=system)

    assert status == 0
    assert system.calls == [
        ((str(scontrol), "--version"), 17),
        ((str(scontrol), "--json", "show", "job", "14121"), 17),
    ]
    snapshot_dir = raw / "live-job-001"
    normalization_dir = derived / "normalize-live-job-001"
    snapshot = read_slurm_snapshot_result(snapshot_dir / "snapshot.json")
    report = read_slurm_normalization_report(
        normalization_dir / "normalization-report.json"
    )
    assert snapshot.collector_host == "white-lion-login"
    assert snapshot.slurm_version == "slurm 25.05.3"
    assert snapshot.timeout_seconds == 17
    assert report.disposition is SlurmNormalizationDisposition.NORMALIZED
    output = capsys.readouterr().out
    assert f"raw={snapshot_dir}" in output
    assert f"normalization={normalization_dir}" in output
    assert "disposition=normalized" in output


def test_rejected_normalization_is_sealed_and_returns_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    argv, raw, derived, _, _ = arguments(tmp_path)
    empty = json.dumps(
        {
            "meta": {
                "plugin": {"data_parser": "data_parser/v0.0.43"},
                "slurm": {"release": "25.05.3", "cluster": "white-lion"},
            },
            "jobs": [],
            "errors": [],
            "warnings": [],
        },
        separators=(",", ":"),
    ).encode() + b"\n"

    status = main(argv, system=FakeSystem(empty))

    assert status == 2
    assert (raw / "live-job-001").is_dir()
    report = read_slurm_normalization_report(
        derived
        / "normalize-live-job-001"
        / "normalization-report.json"
    )
    assert report.disposition is SlurmNormalizationDisposition.REJECTED
    assert "disposition=rejected" in capsys.readouterr().out


@pytest.mark.parametrize(
    "changes",
    (
        ["--step-id", "0"],
        ["--kind", "live-step"],
        ["--timeout-seconds", "0"],
        ["--timeout-seconds", "121"],
    ),
)
def test_ambiguous_or_unbounded_arguments_fail_before_evidence_creation(
    tmp_path: Path, changes: list[str]
) -> None:
    argv, raw, derived, _, _ = arguments(tmp_path)
    for index in range(0, len(changes), 2):
        option, value = changes[index : index + 2]
        if option in argv:
            argv[argv.index(option) + 1] = value
        else:
            argv.extend((option, value))

    with pytest.raises(SystemExit) as raised:
        main(argv, system=FakeSystem(live_job_payload()))
    assert raised.value.code == 2
    assert list(raw.iterdir()) == []
    assert list(derived.iterdir()) == []


def test_root_and_non_executable_paths_fail_before_evidence_creation(
    tmp_path: Path,
) -> None:
    argv, raw, derived, scontrol, _ = arguments(tmp_path)
    with pytest.raises(PermissionError, match="ordinary user"):
        main(argv, system=FakeSystem(live_job_payload(), effective_user_id=0))
    assert list(raw.iterdir()) == []

    scontrol.chmod(0o600)
    with pytest.raises(ValueError, match="executable"):
        main(argv, system=FakeSystem(live_job_payload()))
    assert list(derived.iterdir()) == []


def test_version_probe_failure_creates_no_evidence(tmp_path: Path) -> None:
    argv, raw, derived, _, _ = arguments(tmp_path)
    system = FakeSystem(live_job_payload(), version=b"not-slurm\n")

    with pytest.raises(ValueError, match="version"):
        main(argv, system=system)
    assert list(raw.iterdir()) == []
    assert list(derived.iterdir()) == []
