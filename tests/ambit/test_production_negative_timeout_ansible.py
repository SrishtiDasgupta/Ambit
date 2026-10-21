from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_negative_timeout_v01.yml"


def _documents() -> list[dict[str, object]]:
    loaded = yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))
    assert isinstance(loaded, list)
    return loaded


def test_n06_launcher_reuses_exact_seven_channel_lifecycle() -> None:
    documents = _documents()
    source = PLAYBOOK.read_text(encoding="utf-8")
    preflight, imported, replay = documents

    assert preflight["become"] is True
    assert replay["become"] is True
    assert "white-lion-node3" in preflight["hosts"]
    assert imported["import_playbook"] == (
        "production_seven_channel_qualification_v01.yml"
    )
    variables = imported["vars"]
    assert variables["ambit_p7_execution_prefix"] == [
        "{{ ambit_p7_python }}",
        "-m",
        "src.ambit.production_negative_timeout_qualification_linux_cli",
    ]
    assert "--workload-timeout-seconds" in variables[
        "ambit_p7_extension_cli_argv"
    ]
    assert variables["ambit_p7_execution_environment"]["PYTHONPATH"] == (
        "{{ ambit_p7_coordinator }}"
    )
    assert "ambit_n06_verifier_sha256" in source
    assert "ambit_n06_package_cli_sha256" in source
    assert "ambit_n06_qualification_cli_sha256" in source


def test_n06_launcher_is_atomic_replayed_and_has_no_cleanup() -> None:
    preflight, _, replay = _documents()
    source = PLAYBOOK.read_text(encoding="utf-8")
    preflight_tasks = {task["name"]: task for task in preflight["tasks"]}
    replay_tasks = {task["name"]: task for task in replay["tasks"]}

    assert "Require unused N06 package boundaries" in preflight_tasks
    assert "Replay N06 package as root" in replay_tasks
    assert "Replay N06 package as evidence owner" in replay_tasks
    assert "Require matching root and evidence-owner N06 replay" in replay_tasks
    assert replay_tasks["Replay N06 package as evidence owner"]["become_user"] == (
        "{{ ambit_n06_owner }}"
    )
    assert "n06-workload-timeout" in source
    assert "timeout-with-recoverable-finalization" in source
    assert "state: absent" not in source
    assert "force: true" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "\n          - rm\n" not in source
