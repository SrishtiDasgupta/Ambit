from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/production_native_slurm_admission_service_v01.yml"


def source() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def test_service_is_installed_once_on_login_not_in_measured_job() -> None:
    text = source()
    assert "hosts: login" in text
    assert "inventory_hostname == (groups['login'] | first)" in text
    assert "ambit-native-slurm-admission.service" in text
    assert "ambit-native-slurm-admission-service-v01.pyz" in text
    assert "else 'started'" in text
    assert "ambit_native_admission_unit_install.changed" in text
    assert "'restarted'" in text
    assert "RuntimeDirectoryMode=0711" in text
    assert "Inspect settled admission service" in text
    assert "ambit_native_admission_socket.stat.mode == '0660'" in text
    assert "retries: 20" in text
    assert "delay: 1" in text
    assert "ambit_native_admission_socket.stat.issock | default(false)" in text
    assert "enabled: true" in text
    assert "daemon_reload: true" in text
    assert "--eligible-node" in text
    assert "groups['compute'] | sort" in text
    assert "ambit_native_admission_eligible_nodes | sort" in text
    assert "--scontrol-sha256" in text
    assert "--address-resolver /usr/bin/getent" in text
    assert "--address-resolver-sha256" in text
    assert "{% endfor %}\n\n          Restart=on-failure" in text
    assert "--nodelist" not in text
    assert "allocation-release" not in text


def test_service_release_and_configuration_are_exact_and_root_owned() -> None:
    text = source()
    assert "/opt/ambit/native-admission/" in text
    assert "checksum_algorithm: sha256" in text
    assert "item.stat.pw_name == 'root'" in text
    assert "mode: \"0555\"" in text
    assert "mode: \"0644\"" in text
    assert not re.search(r"white-lion-node[0-9]+", text)


def test_ansible_accepts_native_admission_service_syntax_when_available() -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed")
    result = subprocess.run(
        [executable, "--syntax-check", str(PLAYBOOK)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
