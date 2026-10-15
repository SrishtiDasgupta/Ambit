from __future__ import annotations

from pathlib import Path

import pytest


yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy" / "ansible" / "production_operation_normalization_v01.yml"


def tasks():
    document = yaml.safe_load(PLAYBOOK.read_text())
    assert len(document) == 1
    return document[0], document[0]["tasks"]


def test_launcher_is_single_host_privileged_and_fail_closed() -> None:
    play, values = tasks()
    assert play["become"] is True
    assertion = next(
        item for item in values if item["name"] == "Require explicit operation normalization inputs"
    )["ansible.builtin.assert"]["that"]
    assert "ansible_play_hosts_all | length == 1" in assertion
    assert any("ambit_operation_expected_count" in item for item in assertion)
    assert any("required_control_keys" in item for item in assertion)
    assert any("ambit_operation_runtime_zipapp_sha256" in item for item in assertion)


def test_launcher_pins_sources_controls_and_separate_replay() -> None:
    _play, values = tasks()
    names = [item["name"] for item in values]
    assert "Require exact regular normalization sources" in names
    assert "Require exact regular normalization controls" in names
    create = next(
        item for item in values if item["name"] == "Materialize production operations"
    )["ansible.builtin.command"]["argv"]
    verify = next(
        item for item in values if item["name"] == "Independently replay production operations"
    )["ansible.builtin.command"]["argv"]
    assert "create" in str(create)
    assert "verify" in str(verify)
    assert create != verify
    assert "src.ambit.production_operation_normalization_package_cli" in str(create)
    assert "--process-stream-sha256" in str(create)
    assert "--process-projection-sha256" in str(create)
    assert "--apptainer-observation-sha256" in str(create)
    create_task = next(
        item for item in values if item["name"] == "Materialize production operations"
    )
    verify_task = next(
        item for item in values if item["name"] == "Independently replay production operations"
    )
    assert create_task["environment"]["PYTHONPATH"] == "{{ ambit_operation_runtime_zipapp }}"
    assert verify_task["environment"]["PYTHONPATH"] == "{{ ambit_operation_runtime_zipapp }}"


def test_launcher_checks_run_count_manifest_and_transfers_only_after_replay() -> None:
    _play, values = tasks()
    names = [item["name"] for item in values]
    require = next(
        item for item in values if item["name"] == "Require matching normalization replay"
    )["ansible.builtin.assert"]["that"]
    assert any("run_id" in item for item in require)
    assert any("operation_count" in item for item in require)
    assert any("manifest_sha256" in item for item in require)
    assert names.index("Require matching normalization replay") < names.index(
        "Transfer production operation package ownership"
    )
