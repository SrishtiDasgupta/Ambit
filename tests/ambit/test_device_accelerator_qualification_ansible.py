from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).parents[2]
QUALIFICATION = (
    ROOT / "deploy" / "ansible" / "device_accelerator_qualification_v01.yml"
)
PRESERVATION = (
    ROOT / "deploy" / "ansible" / "device_accelerator_preservation_v01.yml"
)
BINDING = (
    ROOT
    / "deploy"
    / "ansible"
    / "device_accelerator_qualification_binding_v01.yml"
)
CPU_BATCH_TEMPLATE = (
    ROOT
    / "deploy"
    / "ansible"
    / "device_accelerator_cpu_capture_v01.sbatch.in"
)
DEVICE_QUALIFICATION_GUIDE = (
    ROOT / "docs" / "ambit" / "25_device_accelerator_qualification.md"
)


def test_cpu_capture_template_has_a_closed_white_lion_submission_boundary() -> None:
    payload = CPU_BATCH_TEMPLATE.read_text(encoding="utf-8")

    assert "#SBATCH --export=NIL" in payload
    assert "#SBATCH --export=NONE" not in payload
    assert "#SBATCH --nodelist=white-lion-node3" in payload
    assert "--get-user-env" not in payload
    assert "@RUN_ID@" in payload
    assert "@RUN_ROOT@" in payload
    assert "@SCONTROL_SHA256@" in payload
    assert "src.ambit.device_accelerator_capture_cli capture" in payload
    assert '--job-id "$SLURM_JOB_ID"' in payload
    assert "--cluster-name white-lion" in payload
    assert "--node-name white-lion-node3" in payload


def test_cpu_capture_operator_command_uses_nil_environment_export() -> None:
    payload = DEVICE_QUALIFICATION_GUIDE.read_text(encoding="utf-8")

    assert "sbatch --parsable --export=NIL" in payload
    assert "sbatch --parsable --export=NONE" not in payload
    assert "user_env_retrieval_failed_requeued_held" in payload


def test_device_qualification_replays_and_seals_one_batch_capture() -> None:
    payload = QUALIFICATION.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.device_accelerator_capture_cli" in payload
    assert "src.ambit.device_accelerator_qualification_cli" in payload
    assert "qualification-result.json" in payload
    assert "disposition == 'pass'" in payload
    assert "force: true" not in payload
    assert ".partial" in payload


def test_device_preservation_replays_and_archives_exact_qualification() -> None:
    payload = PRESERVATION.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "device_accelerator_qualification_cli" in payload
    assert "production_evidence_preservation_cli" in payload
    assert "source_manifest_sha256" in payload
    assert "sha256sum -c SHA256SUMS" in payload
    assert "force: true" not in payload
    assert ".partial" in payload


def test_device_binding_replays_preservation_and_exact_sources() -> None:
    payload = BINDING.read_text(encoding="utf-8")
    document = yaml.safe_load(payload)

    assert isinstance(document, list) and len(document) == 1
    assert "ansible_play_hosts_all | length == 1" in payload
    assert "checksum_algorithm: sha256" in payload
    assert "src.ambit.device_accelerator_qualification_binding_cli" in payload
    assert "src.ambit.device_accelerator_bundle_adapter_cli" in payload
    assert "sha256sum" in payload
    assert "force: true" not in payload


@pytest.mark.parametrize("playbook", [QUALIFICATION, PRESERVATION, BINDING])
def test_ansible_accepts_device_playbook_syntax_when_available(
    playbook: Path,
) -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(playbook)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr
