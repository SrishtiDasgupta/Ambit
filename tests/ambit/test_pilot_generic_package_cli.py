from __future__ import annotations

from pathlib import Path

from src.ambit.pilot_generic_package_cli import main
from src.ambit.storage.json_compatibility_manifest import write_compatibility_manifest
from tests.ambit.test_compatibility_manifest import manifest as compatibility
from tests.ambit.pilot_complete_source_fixture import complete_sealed_tree
from tests.ambit.test_pilot_process_scope_loader import RUN_ID


def test_cli_assembles_package_and_prints_short_identity(
    tmp_path: Path, capsys
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    compatibility_path = tmp_path / "compatibility.json"
    write_compatibility_manifest(compatibility_path, compatibility(RUN_ID))
    destination_parent = tmp_path / "generic"
    destination_parent.mkdir()
    destination = destination_parent / RUN_ID

    assert main([str(source), str(compatibility_path), str(destination)]) == 0

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"package={destination}"
    assert lines[1] == f"run_id={RUN_ID}"
    assert lines[2].startswith("source_files=")
    assert lines[3] == "invocation_validation=not-applicable-legacy-outcome"
    assert lines[4].startswith("evidence_manifest_sha256=")


def test_cli_rejects_relative_paths_without_publishing(
    tmp_path: Path, capsys
) -> None:
    assert main(["relative-source", "relative-compatibility", "relative-output"]) == 64
    assert "must be absolute" in capsys.readouterr().err


def test_cli_reports_content_rejection_without_traceback(
    tmp_path: Path, capsys
) -> None:
    source = complete_sealed_tree(tmp_path / "source")
    compatibility_path = tmp_path / "compatibility.json"
    write_compatibility_manifest(
        compatibility_path, compatibility("a-different-run")
    )
    destination_parent = tmp_path / "generic"
    destination_parent.mkdir()

    assert main(
        [str(source), str(compatibility_path), str(destination_parent / RUN_ID)]
    ) == 2
    assert "run_id" in capsys.readouterr().err
