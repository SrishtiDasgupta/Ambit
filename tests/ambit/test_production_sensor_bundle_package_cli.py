from __future__ import annotations

from pathlib import Path

import pytest

import src.ambit.production_sensor_bundle_package_cli as cli
from src.ambit.production_sensor_bundle_package import (
    ProductionSensorBundlePackage,
    ProductionSensorBundlePackageError,
)
from src.ambit.schemas.sensor_bundle import SensorChannel


def test_create_requires_the_frozen_channel_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    captured = {}

    def materialize(**values):
        captured.update(values)
        class Qualification:
            qualified = True

        class Terminal:
            qualification = Qualification()

        return ProductionSensorBundlePackage(
            directory=values["destination"],
            run_id=values["run_id"],
            terminal=Terminal(),  # type: ignore[arg-type]
            manifest_sha256="a" * 64,
        )

    monkeypatch.setattr(cli, "materialize_production_sensor_bundle_package", materialize)
    controls = [
        "--plan", str(tmp_path / "plan.json"),
        "--compatibility-manifest", str(tmp_path / "compatibility.json"),
        "--workload-ready", str(tmp_path / "ready.json"),
        "--workload-release", str(tmp_path / "release.json"),
    ]
    channels = [
        value
        for channel in SensorChannel
        for value in ("--channel", channel.value, str(tmp_path / channel.value))
    ]

    assert cli.main(
        [
            "create",
            str(tmp_path / "output"),
            "production-seven-channel-qualification-20261015-004",
            *controls,
            *channels,
        ]
    ) == 0
    assert tuple(item[0] for item in captured["sources"].channel_directories) == tuple(
        SensorChannel
    )
    assert "manifest_sha256=" + "a" * 64 in capsys.readouterr().out


def test_create_rejects_reordered_channels_before_materialization(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    called = False

    def materialize(**values):
        nonlocal called
        called = True
        raise AssertionError(values)

    monkeypatch.setattr(cli, "materialize_production_sensor_bundle_package", materialize)
    controls = [
        "--plan", str(tmp_path / "plan.json"),
        "--compatibility-manifest", str(tmp_path / "compatibility.json"),
        "--workload-ready", str(tmp_path / "ready.json"),
        "--workload-release", str(tmp_path / "release.json"),
    ]
    channels = [
        value
        for channel in reversed(tuple(SensorChannel))
        for value in ("--channel", channel.value, str(tmp_path / channel.value))
    ]

    with pytest.raises(SystemExit) as raised:
        cli.main(
            [
                "create",
                str(tmp_path / "output"),
                "production-seven-channel-qualification-20261015-004",
                *controls,
                *channels,
            ]
        )
    assert raised.value.code == 65
    assert called is False


def test_verify_reports_the_replayed_identity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    class Result:
        directory = tmp_path / "package"
        run_id = "production-seven-channel-qualification-20261015-004"
        manifest_sha256 = "b" * 64

        class Terminal:
            class Qualification:
                qualified = True

            qualification = Qualification()

        terminal = Terminal()

    monkeypatch.setattr(
        cli, "verify_production_sensor_bundle_package", lambda path: Result()
    )

    assert cli.main(["verify", str(tmp_path / "package")]) == 0
    output = capsys.readouterr().out
    assert "verification=pass" in output
    assert "qualified=true" in output


def test_cli_maps_package_errors_to_data_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        cli,
        "verify_production_sensor_bundle_package",
        lambda path: (_ for _ in ()).throw(
            ProductionSensorBundlePackageError("bad package")
        ),
    )

    with pytest.raises(SystemExit) as raised:
        cli.main(["verify", str(tmp_path / "package")])
    assert raised.value.code == 65
