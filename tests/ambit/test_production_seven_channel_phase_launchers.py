from __future__ import annotations

import stat
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
HOLDER = ROOT / "deploy" / "ansible" / "run_production_seven_channel_holder_v01.sh"
QUALIFICATION = ROOT / "deploy" / "ansible" / "run_production_seven_channel_qualification_v01.sh"
DIAGNOSTICS = ROOT / "deploy" / "ansible" / "run_production_seven_channel_diagnostics_v01.sh"
DIAGNOSTIC_PLAYBOOK = ROOT / "deploy" / "ansible" / "production_seven_channel_diagnostics_v01.yml"


def test_seven_channel_holder_launcher_is_explicit_and_non_reusable() -> None:
    payload = HOLDER.read_text(encoding="utf-8")

    assert '[[ "$#" -ne 2 ]]' in payload
    assert "WHITE_LION_EVIDENCE_OWNER" in payload
    assert 'submission="/nfshome/$evidence_owner/ambit-private-evidence/${run_id}-submission"' in payload
    assert "--export=NIL" in payload
    assert "--chdir=\"$repo_root\"" in payload
    assert "submission directory already exists" in payload
    assert "production_seven_channel_holder_v01.sh" in payload
    assert stat.S_IMODE(HOLDER.stat().st_mode) == 0o755


def test_seven_channel_qualification_launcher_requires_regular_profiles() -> None:
    payload = QUALIFICATION.read_text(encoding="utf-8")

    assert '[[ "$#" -lt 1 ]]' in payload
    assert "regular non-symlink file" in payload
    assert "production_seven_channel_qualification_v01.yml" in payload
    assert '"$script_dir/run_white_lion_ansible.sh"' in payload
    assert stat.S_IMODE(QUALIFICATION.stat().st_mode) == 0o755


def test_seven_channel_diagnostics_launcher_requires_one_valid_run_id() -> None:
    payload = DIAGNOSTICS.read_text(encoding="utf-8")
    playbook = DIAGNOSTIC_PLAYBOOK.read_text(encoding="utf-8")

    assert '[[ "$#" -ne 1 ]]' in payload
    assert "production-seven-channel-qualification" in payload
    assert "production_seven_channel_diagnostics_v01.yml" in payload
    assert '"$script_dir/run_white_lion_ansible.sh"' in payload
    assert 'ansible_limit="${AMBIT_ANSIBLE_LIMIT:-white-lion-node3}"' in payload
    assert '[[ "$ansible_limit" != "white-lion-node3" ]]' in payload
    assert 'export AMBIT_ANSIBLE_LIMIT="$ansible_limit"' in payload
    assert stat.S_IMODE(DIAGNOSTICS.stat().st_mode) == 0o755
    assert "terminal.*\\.json" in playbook
    assert "No terminal, failure, or collector-stderr diagnostics" in playbook


def test_seven_channel_launchers_reject_missing_arguments_before_external_work() -> None:
    for launcher in (HOLDER, QUALIFICATION, DIAGNOSTICS):
        completed = subprocess.run(
            [str(launcher)], check=False, capture_output=True, text=True
        )
        assert completed.returncode == 2
        assert "usage:" in completed.stderr
