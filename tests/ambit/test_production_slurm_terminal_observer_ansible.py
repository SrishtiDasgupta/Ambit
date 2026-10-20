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
    assert play["vars"]["ambit_slurm_terminal_handoff_relative"] == (
        "terminal/slurm-handoff"
    )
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
    assert any("execution_uid" in item for item in assertion)
    assert any("execution_gid" in item for item in assertion)

    boundary = next(
        item
        for item in values
        if item["name"] == "Require real terminal sources and unused destinations"
    )["ansible.builtin.assert"]["that"]
    assert any("stat.uid" in item and "== 0" in item for item in boundary)
    assert any("stat.gid" in item and "== 0" in item for item in boundary)
    assert any("stat.mode" in item and "0700" in item for item in boundary)


def test_launcher_pins_runtime_controls_and_splits_trusted_and_query_privileges() -> None:
    _play, values = tasks()
    names = [item["name"] for item in values]
    assert "Require exact regular executable identities" in names
    assert "Require exact regular terminal observer controls" in names
    execute = next(
        item
        for item in values
        if item["name"]
        == "Observe trusted terminal evidence with ordinary-user Slurm queries"
    )
    argv = execute["ansible.builtin.command"]["argv"]
    assert "become_user" not in execute
    assert "create" in argv
    assert "--command-uid" in argv
    assert "--command-gid" in argv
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
        "Transfer verified terminal package ownership"
    )
    transfer = next(
        item
        for item in values
        if item["name"] == "Transfer verified terminal package ownership"
    )["ansible.builtin.file"]
    assert transfer["recurse"] is True
    assert "mode" not in transfer
    root_mode = next(
        item
        for item in values
        if item["name"] == "Enforce private terminal package root mode"
    )["ansible.builtin.file"]
    assert root_mode["mode"] == "0700"
    assert "recurse" not in root_mode
