from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
ACTIVATE = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_canary_activate_v01.yml"
)
ROLLBACK = (
    ROOT
    / "deploy/ansible/production_distributed_slurm_plugin_canary_rollback_v01.yml"
)


def test_activation_is_one_node_explicit_content_bound_and_fail_closed() -> None:
    text = ACTIVATE.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_plugin_activation_expected_node" in text
    assert "ambit_distributed_plugin_activation_confirm" in text
    assert "ambit_distributed_plugin_activation_slurm_conf_sha256" in text
    assert "ambit_distributed_plugin_activation_plugin_sha256" in text
    assert "ambit_distributed_plugin_activation_helper_sha256" in text
    assert "ambit_distributed_plugin_activation_daemon_sha256" in text
    assert "checksum_algorithm: sha256" in text
    assert "owner: slurm, group: slurm" in text
    assert "item.stat.pw_name == item.item.owner" in text
    assert "item.stat.gr_name == item.item.group" in text
    assert "remote_src: true" in text
    assert "force: false" in text
    assert 'mode: "0444"' in text
    assert "any_errors_fatal: true" in text


def test_activation_drains_before_publication_and_retains_drain() -> None:
    text = ACTIVATE.read_text(encoding="utf-8")
    drain = text.index("State=DRAIN")
    publication = text.index("Publish the exact root-owned plugstack configuration")
    restart = text.index("Restart slurmd to load the canary plugin")
    assert drain < publication < restart
    assert "State=IDLE" in text
    assert "State=[^ ]*DRAIN" in text
    assert "Require an idle or already protected canary" in text
    assert "when: >-" in text
    assert "state=active-drained-canary" in text
    assert "State=RESUME" not in text


def test_activation_has_automatic_exact_rollback() -> None:
    text = ACTIVATE.read_text(encoding="utf-8")
    assert "block:" in text
    assert "rescue:" in text
    assert "Remove only the newly published canary plugstack" in text
    assert "state: absent" in text
    assert "Restart slurmd after automatic canary rollback" in text
    assert "the node remains drained" in text


def test_independent_rollback_refuses_disagreement_and_retains_drain() -> None:
    text = ROLLBACK.read_text(encoding="utf-8")
    assert "ansible_play_hosts_all | length == 1" in text
    assert "ambit_distributed_plugin_rollback_expected_node" in text
    assert "ambit_distributed_plugin_rollback_confirm" in text
    assert "item.stat.checksum == item.item.digest" in text
    assert 'modes: ["0400", "0444"]' in text
    assert "item.stat.mode in item.item.modes" in text
    assert "State=[^ ]*DRAIN" in text
    assert "state: absent" in text
    assert "state=disabled-drained-canary" in text
    assert "State=RESUME" not in text


@pytest.mark.parametrize("playbook", [ACTIVATE, ROLLBACK])
def test_ansible_accepts_canary_playbook_syntax_when_available(
    playbook: Path,
) -> None:
    executable = shutil.which("ansible-playbook")
    if executable is None:
        pytest.skip("ansible-playbook is not installed on this development host")
    completed = subprocess.run(
        [executable, "--syntax-check", str(playbook)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
