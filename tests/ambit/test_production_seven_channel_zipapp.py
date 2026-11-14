from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from src.ambit.production_seven_channel_zipapp import (
    ProductionSevenChannelZipappBuildError,
    build_production_seven_channel_zipapp_v01,
    build_ambit_python_zipapp_v01,
)


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("source", [
    "from .schemas.workflow_observation_request import WorkflowObservationRequest\n",
    "from src.ambit.schemas.workflow_observation_request import WorkflowObservationRequest\n",
    "def delayed():\n    import src.ambit.schemas.workflow_observation_request\n",
])
def test_complete_builder_refuses_missing_internal_module_before_publishing(tmp_path, source):
    root = tmp_path / "repo"
    package = root / "src/ambit"
    (package / "schemas").mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "schemas/__init__.py").write_text("")
    (package / "entry.py").write_text(source)
    output = tmp_path / "runtime.pyz"
    main = b"from src.ambit.entry import main\n"
    with pytest.raises(ProductionSevenChannelZipappBuildError,
                       match=r"entry\.py.*src\.ambit\.schemas\.workflow_observation_request"):
        build_ambit_python_zipapp_v01(root, output, main_source=main)
    assert not output.exists()
    (package / "schemas/workflow_observation_request.py").write_text(
        "class WorkflowObservationRequest:\n    pass\n")
    build_ambit_python_zipapp_v01(root, output, main_source=main)
    assert output.is_file()


def test_controller_qualification_modules_load_from_isolated_archive(tmp_path):
    artifact = tmp_path / "runtime.pyz"
    build_production_seven_channel_zipapp_v01(ROOT, artifact)
    bootstrap = "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module(sys.argv.pop(1),run_name='__main__')"
    for module in (
        "controller_capture_qualification", "controller_capture_fault_qualification",
        "controller_scheduler_inventory_qualification",
        "controller_scheduler_reconciliation_qualification",
        "controller_scheduler_execution_qualification",
        "lammps_paired_diagnostic",
    ):
        completed = subprocess.run(
            [sys.executable, "-I", "-S", "-c", bootstrap, str(artifact),
             "src.ambit." + module, "run", "--help"],
            cwd=tmp_path, capture_output=True, text=True, check=False, timeout=30,
        )
        assert completed.returncode == 0, (module, completed.stderr)
        assert "--configuration" in completed.stdout


def test_prepare_script_removes_read_only_comparison_artifact_noninteractively() -> None:
    payload = (
        ROOT / "scripts/prepare_production_seven_channel_v01.sh"
    ).read_text(encoding="utf-8")
    assert 'rm -f "$second"' in payload


def test_seven_channel_zipapp_is_reproducible_and_complete(tmp_path: Path) -> None:
    first = tmp_path / "first.pyz"
    second = tmp_path / "second.pyz"

    first_digest = build_production_seven_channel_zipapp_v01(ROOT, first)
    second_digest = build_production_seven_channel_zipapp_v01(ROOT, second)

    assert first.read_bytes() == second.read_bytes()
    assert first_digest == second_digest == hashlib.sha256(first.read_bytes()).hexdigest()
    assert first.stat().st_mode & 0o777 == 0o555
    expected = {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "src" / "ambit").rglob("*.py")
    }
    with zipfile.ZipFile(first) as archive:
        names = set(archive.namelist())
    assert expected <= names
    assert {"__main__.py", "src/__init__.py"} <= names
    completed = subprocess.run(
        (sys.executable, str(first), "--help"),
        check=False,
        capture_output=True,
    )
    assert completed.returncode == 0, completed.stderr.decode()


def test_seven_channel_zipapp_refuses_to_replace_output(tmp_path: Path) -> None:
    output = tmp_path / "coordinator.pyz"
    output.write_bytes(b"existing\n")

    with pytest.raises(ProductionSevenChannelZipappBuildError, match="already exists"):
        build_production_seven_channel_zipapp_v01(ROOT, output)


def test_zipapp_exposes_the_sensor_bundle_package_clis_as_pinned_modules(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "production-runtime.pyz"
    build_production_seven_channel_zipapp_v01(ROOT, artifact)
    environment = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": "C",
        "PYTHONPATH": str(artifact),
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    expected = {
        "src.ambit.production_sensor_bundle_package_cli": (
            b"seal or independently replay one seven-channel package"
        ),
        "src.ambit.production_negative_sensor_bundle_interruption_cli": (
            b"qualification-only fail-stop at one durable sensor-bundle milestone"
        ),
        "src.ambit.production_negative_interruption_package_cli": (
            b"ambit-verify-production-negative-interruption-v01"
        ),
        "src.ambit.production_negative_timeout_package_cli": (
            b"ambit-package-production-negative-timeout-v01"
        ),
        "src.ambit.production_negative_timeout_qualification_linux_cli": (
            b"ambit-qualify-production-negative-timeout-v01"
        ),
        "src.ambit.production_negative_collector_failure_package_cli": (
            b"ambit-package-production-negative-collector-failure-v01"
        ),
        "src.ambit.production_negative_collector_failure_qualification_linux_cli": (
            b"ambit-qualify-production-negative-collector-failure-v01"
        ),
        "src.ambit.production_evidence_preservation_cli": (
            b"ambit-verify-production-preservation-v01"
        ),
        "src.ambit.workflow_state_package_cli": (
            b"ambit-package-workflow-state-v01"
        ),
        "src.ambit.production_workflow_state_source_cli": (
            b"ambit-verify-production-workflow-state-source-v01"
        ),
        "src.ambit.production_runtime_identity_package_cli": (
            b"ambit-derive-production-runtime-identity-v01"
        ),
        "src.ambit.production_operation_normalization_package_cli": (
            b"ambit-normalize-production-operations-v01"
        ),
        "src.ambit.authority_operation_binding_package_cli": (
            b"ambit-bind-authority-operations-v01"
        ),
        "src.ambit.production_resource_operation_package_cli": (
            b"ambit-production-resource-operation-v01"
        ),
        "src.ambit.controller_scheduler_operation_binding_package_cli": (
            b"ambit-bind-controller-scheduler-operation-v01"
        ),
        "src.ambit.task_authority_package_cli": (
            b"ambit-package-task-authority-v01"
        ),
        "src.ambit.authority_observation_projection_package_cli": (
            b"ambit-package-authority-observations-v01"
        ),
        "src.ambit.authority_observation_assembly_package_cli": (
            b"ambit-assemble-authority-observations-v01"
        ),
        "src.ambit.authority_observation_federation_package_cli": (
            b"ambit-authority-observation-federation-v01"
        ),
        "src.ambit.lammps_native_resource_authority_cli": (
            b"ambit-lammps-native-resource-authority-v01"
        ),
        "src.ambit.lammps_native_execution_authority_cli": (
            b"ambit-lammps-native-execution-authority-v01"
        ),
        "src.ambit.experiment_readiness_package_cli": (
            b"ambit-package-experiment-readiness-v01"
        ),
        "src.ambit.lammps_experiment_epoch_admission_cli": (
            b"ambit-admit-lammps-experiment-epoch-v01"
        ),
        "src.ambit.lammps_controller_evidence_binding_cli": (
            b"ambit-lammps-controller-evidence-binding-v01"
        ),
        "src.ambit.dynamic_authority_binding_package_cli": (
            b"ambit-dynamic-authority-binding-v02"
        ),
        "src.ambit.production_native_authority_binding_input_package_cli": (
            b"ambit-production-native-authority-binding-input-v01"
        ),
        "src.ambit.dynamic_authority_binding_profile_cli": (
            b"ambit-dynamic-authority-binding-profile-v01"
        ),
    }
    for module, marker in expected.items():
        completed = subprocess.run(
            (sys.executable, "-m", module, "--help"),
            cwd=tmp_path,
            env=environment,
            check=False,
            capture_output=True,
        )

        assert completed.returncode == 0, completed.stderr.decode()
        assert marker in completed.stdout

    identity_check = subprocess.run(
        (
            sys.executable,
            "-c",
            (
                "from pathlib import Path; "
                "from src.ambit.runtime_implementation_identity import "
                "require_loaded_module_source; "
                "payload=Path(__import__('sys').argv[1]).read_bytes(); "
                "require_loaded_module_source("
                "module_name='src.ambit.workflow_state_reconstruction', "
                "declared_payload=payload); "
                "print('loaded-source-match=PASS')"
            ),
            str(ROOT / "src/ambit/workflow_state_reconstruction.py"),
        ),
        cwd=tmp_path,
        env=environment,
        check=False,
        capture_output=True,
    )
    assert identity_check.returncode == 0, identity_check.stderr.decode()
    assert identity_check.stdout == b"loaded-source-match=PASS\n"

    workflow_source_identity_check = subprocess.run(
        (
            sys.executable,
            "-c",
            (
                "from pathlib import Path; "
                "from src.ambit.runtime_implementation_identity import "
                "require_loaded_module_source; "
                "payload=Path(__import__('sys').argv[1]).read_bytes(); "
                "require_loaded_module_source("
                "module_name='src.ambit.production_workflow_state_source', "
                "declared_payload=payload); "
                "print('loaded-workflow-source-match=PASS')"
            ),
            str(ROOT / "src/ambit/production_workflow_state_source.py"),
        ),
        cwd=tmp_path,
        env=environment,
        check=False,
        capture_output=True,
    )
    assert (
        workflow_source_identity_check.returncode == 0
    ), workflow_source_identity_check.stderr.decode()
    assert workflow_source_identity_check.stdout == (
        b"loaded-workflow-source-match=PASS\n"
    )
