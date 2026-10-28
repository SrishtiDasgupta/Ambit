from __future__ import annotations

import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = (
    ROOT / "deploy/ansible/run_production_distributed_smoke_qualification_v01.sh"
)


def test_launcher_requires_profile_pki_variables_and_job_id_together() -> None:
    text = LAUNCHER.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n")
    assert 'if [ "$#" -ne 3 ]; then' in text
    assert "PROFILE" in text
    assert "PKI_VARIABLES" in text
    assert "JOB_ID" in text
    assert "PROFILE must be an absolute readable regular non-symlink file" in text
    assert "PKI_VARIABLES must be an absolute readable regular non-symlink file" in text
    assert "JOB_ID must be a positive decimal Slurm job ID" in text
    assert stat.S_IMODE(LAUNCHER.stat().st_mode) == 0o755


def test_launcher_uses_only_the_approved_wrapper_and_both_frozen_files() -> None:
    text = LAUNCHER.read_text(encoding="utf-8")
    assert "run_white_lion_ansible.sh" in text
    assert "production_distributed_smoke_qualification_v01.yml" in text
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node1,white-lion-node2"' in text
    assert '-e "@$profile"' in text
    assert '-e "@$pki_variables"' in text
    assert 'ambit_distributed_smoke_job_id=$job_id' in text
    assert "ansible-playbook" not in text


def test_launcher_rejects_missing_arguments_before_ansible() -> None:
    completed = subprocess.run(
        [str(LAUNCHER)], check=False, capture_output=True, text=True
    )
    assert completed.returncode == 2
    assert "usage:" in completed.stderr
