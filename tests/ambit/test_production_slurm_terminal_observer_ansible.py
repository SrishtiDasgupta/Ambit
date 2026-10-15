from __future__ import annotations

from pathlib import Path

import pytest


yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy" / "ansible" / "production_slurm_terminal_observer_v01.yml"
)


def tasks():
    document = yaml.safe_load(PLAYBOOK.read_text())
    assert len(document) == 1
    return document[0], document[0]["tasks"]


def test_launcher_is_single_host_and_requires_fresh_explicit_request() -> None:
    play, values = tasks()
    assert play["become"] is True
    assertion = next(
        item
        for item in values
        if item["name"] == "Require one explicit production Slurm terminal request"
    )["ansible.builtin.assert"]["that"]
    assert "ansible_play_hosts_all | length == 1" in assertion
    assert any("run_id" in item for item in assertion)
    assert any("job_id" in item for item in assertion)
    assert any("maximum_accounting_attempts" in item for item in assertion)
    assert any("expected_disposition" in item for item in assertion)
    assert any("control_keys" in item for item in assertion)


def test_launcher_pins_runtime_controls_and_runs_as_evidence_owner() -> None:
    _play, values = tasks()
    names = [item["name"] for item in values]
    assert "Require exact regular executable identities" in names
    assert "Require exact regular terminal observer controls" in names
    execute = next(
        item
        for item in values
        if item["name"]
        == "Observe and reconcile terminal Slurm evidence as the evidence owner"
    )
    argv = execute["ansible.builtin.command"]["argv"]
    assert execute["become_user"] == "{{ ambit_slurm_terminal_owner }}"
    assert "create" in argv
    assert "--scontrol-sha256" in argv
    assert "--sacct-sha256" in argv
    assert "--maximum-accounting-attempts" in argv
    assert "src.ambit.production_slurm_terminal_observer_cli" in str(argv)


def test_launcher_replays_before_ownership_enforcement() -> None:
    _play, values = tasks()
    names = [item["name"] for item in values]
    replay = next(
        item
        for item in values
        if item["name"] == "Independently replay terminal Slurm package"
    )["ansible.builtin.command"]["argv"]
    require = next(
        item
        for item in values
        if item["name"] == "Require exact independently replayed terminal result"
    )["ansible.builtin.assert"]["that"]
    assert "verify" in replay
    assert any("manifest_sha256" in item for item in require)
    assert any("reconciliation_disposition" in item for item in require)
    assert names.index("Independently replay terminal Slurm package") < names.index(
        "Enforce private terminal package ownership"
    )
