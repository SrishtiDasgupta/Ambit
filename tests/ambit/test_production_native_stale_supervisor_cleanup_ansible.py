from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT / "deploy/ansible/production_native_stale_supervisor_cleanup_v01.yml"
)


def test_cleanup_is_explicit_terminal_only_and_preserves_a_record() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "ambit_native_stale_cleanup_approved | default(false) | bool" in text
    assert "ambit-distributed-job-[1-9][0-9]*-step-(0|[1-9][0-9]*)" in text
    assert "/usr/bin/sacct" in text
    assert "--allocations" in text
    assert text.count("--full") == 2
    assert text.count("--plain") == 2
    assert "loop: \"{{ ambit_native_stale_unit_discovery.stdout_lines }}\"" in text
    assert "item is match(" in text
    assert "Initialize parsed supervisor identities" in text
    assert "Append one validated supervisor identity" in text
    assert "item.split()[0].split('-')[3]" in text
    assert "Require complete unique parsed supervisor identities" in text
    assert "reject('equalto', '') | list | length" in text
    assert "ambit_native_terminal_states" in text
    assert "Refuse cleanup without exact terminal Slurm accounting" in text
    assert "state: stopped" in text
    assert "state: absent" not in text
    assert "pre-cleanup.json" in text
    assert "post-cleanup.json" in text
    assert "verification=pass" in text


def test_cleanup_defaults_to_a_read_only_preflight() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "Report read-only stale-supervisor preflight" in text
    assert "mutation=disabled" in text
    assert "ansible.builtin.meta: end_play" in text
    assert "ambit_native_stale_cleanup_approved | default(false) | bool" in text
    assert "ambit_native_cleanup_sacct.stat.checksum" in text
    assert "hostvars[ansible_play_hosts_all | first]" not in text


def test_cleanup_targets_the_complete_compute_inventory() -> None:
    text = PLAYBOOK.read_text(encoding="utf-8")

    assert "hosts: compute" in text
    assert "any_errors_fatal: true" in text
    assert "groups['compute'] | sort" in text
    assert "ansible_play_hosts_all | sort" in text
    assert "delegate_to: white-lion-login" in text
