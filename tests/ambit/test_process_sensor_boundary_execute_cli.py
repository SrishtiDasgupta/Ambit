from __future__ import annotations

from pathlib import Path

import pytest

from src.ambit.process_sensor_boundary_execute_cli import (
    BoundaryExecutionCommandError,
    main,
)
from src.ambit.storage.json_process_sensor_boundary import write_boundary_selection
from src.ambit.storage.json_process_sensor_calibration_campaign import (
    write_calibration_campaign_plan,
)
from tests.ambit.test_process_sensor_boundary_run import (
    Clock,
    ScriptedExecutor,
    boundary_design,
)
from src.ambit.schemas.process_sensor_calibration import CalibrationTraceDisposition


def arguments(design: Path, output: Path, binary: Path) -> list[str]:
    return [
        str(design),
        str(output),
        "--collector", str(binary),
        "--bpf-object", str(binary),
        "--workload", str(binary),
        "--launcher", str(binary),
        "--cgroup-probe", str(binary),
        "--bpftool", str(binary),
        "--confirm-boundary-run",
    ]


def test_help_documents_privilege_artifacts_and_confirmation(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--help"])
    assert raised.value.code == 0
    help_text = capsys.readouterr().out
    for token in (
        "design_directory", "output_root", "--collector", "--bpf-object",
        "--workload", "--launcher", "--cgroup-probe", "--bpftool",
        "--confirm-boundary-run",
    ):
        assert token in help_text


def test_non_root_fails_before_reading_design_or_creating_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "output"
    output.mkdir()
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_execute_cli.os.geteuid", lambda: 1000
    )

    with pytest.raises(BoundaryExecutionCommandError, match="root"):
        main(arguments(tmp_path / "missing", output, tmp_path / "missing-bin"))

    assert tuple(output.iterdir()) == ()


def test_command_composes_frozen_design_linux_boundary_and_final_audits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    selection, plan = boundary_design()
    design = tmp_path / "design"
    design.mkdir()
    write_boundary_selection(design / "boundary-selection.json", selection)
    write_calibration_campaign_plan(design / "campaign-plan.json", plan)
    output = tmp_path / "output"
    output.mkdir()
    binary = tmp_path / "artifact"
    binary.write_bytes(b"artifact")

    class Backend:
        def bpf_inventory(self):
            return (("program", "same"),)

    executor = ScriptedExecutor(
        (
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
            CalibrationTraceDisposition.CLEAN,
            CalibrationTraceDisposition.DETECTED_INCOMPLETE,
        )
    )
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_execute_cli.os.geteuid", lambda: 0
    )
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_execute_cli._Clock", Clock
    )
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_execute_cli.SystemLinuxCalibrationBackend",
        lambda configuration: Backend(),
    )
    monkeypatch.setattr(
        "src.ambit.process_sensor_boundary_execute_cli.make_linux_calibration_executor",
        lambda configuration, backend, clock: executor,
    )

    assert main(arguments(design, output, binary)) == 0

    assert (output / plan.campaign_id / "boundary-outcome.json").is_file()
    assert capsys.readouterr().out == (
        "campaign=boundary-campaign-001 runs=4 clean=2 "
        "detected-incomplete=2 unqualified=0\n"
    )
