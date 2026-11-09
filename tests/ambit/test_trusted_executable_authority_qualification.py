from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from src.ambit.trusted_executable_authority_qualification_linux import (
    SCHEMA,
    TrustedExecutableAuthorityQualificationError,
    _parser,
    _stable_sha256,
)


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = ROOT / "deploy/ansible/trusted_executable_authority_qualification_v01.yml"
LAUNCHER = ROOT / "deploy/ansible/run_trusted_executable_authority_qualification_v01.sh"
PREPARER = ROOT / "scripts/prepare_trusted_executable_authority_qualification_v01.sh"
WORKLOAD = ROOT / "src/ambit/sensors/process_lifecycle/trusted_executable_authority_qualification_workload_v01.c"
DIAGNOSTIC = ROOT / "deploy/ansible/trusted_executable_authority_qualification_diagnostic_v01.yml"
RESUME = ROOT / "deploy/ansible/trusted_executable_authority_qualification_resume_v01.yml"


def test_stable_hash_allows_empty_evidence_but_not_empty_inputs(tmp_path: Path) -> None:
    empty = tmp_path / "clean.stderr"
    empty.write_bytes(b"")

    with pytest.raises(
        TrustedExecutableAuthorityQualificationError,
        match="input is unavailable or unsafe",
    ):
        _stable_sha256(empty)
    assert _stable_sha256(empty, allow_empty=True) == (
        "e3b0c44298fc1c149afbf4c8996fb924"
        "27ae41e4649b934ca495991b7852b855"
    )


def test_qualification_cli_has_closed_live_cell_inputs() -> None:
    parser = _parser()
    source = (ROOT / "src/ambit/trusted_executable_authority_qualification_linux.py").read_text()

    assert parser.prog == "ambit-trusted-executable-authority-qualification-v01"
    assert SCHEMA == "ambit.trusted-executable-authority-qualification/v0.1"
    for value in (
        '"successful_exec": "pass"',
        '"failed_exec": "pass"',
        '"nonleader_exec": "pass"',
        '"loss_accounting": "pass"',
        '"mount_coverage": "pass"',
        '"ambiguity_rejection": "pass"',
        "stress_count + 4",
        'workload.get("mount_exec") != "passed"',
        '"mount_success_executable"',
        '"auxiliary_permission_observations"',
        '"failed_executable_sha256"',
        "_stable_sha256(arguments.failed_executable)",
        "remainder[failed_identity] != 1",
        "old_pid != item.exec_pid",
        "len({item.mount_id for item in handles}) < 2",
        "qualification semantic replay disagrees",
        "qualification manifest coverage disagrees",
    ):
        assert value in source


def test_nonleader_workload_executes_only_from_a_created_thread() -> None:
    source = WORKLOAD.read_text()

    assert "pthread_create" in source
    assert "pthread_join" in source
    assert "execve(request->path" in source
    assert "-pthread" in PREPARER.read_text()
    assert "-Wall -Wextra -Werror -pedantic" in PREPARER.read_text()


def test_playbook_is_node3_only_source_bound_and_fail_closed() -> None:
    source = PLAYBOOK.read_text()
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert play["gather_facts"] is False
    assert "ansible_play_hosts_all == ['white-lion-node3']" in source
    assert "ambit_exec_authority_inputs | length == 6" in source
    assert "item.stat.checksum == item.item.sha256" in source
    assert "/var/lib/ambit/qualification-inputs/" in source
    assert "Create private root-owned qualification staging" in source
    assert "item.stat.pw_name == 'root'" in source
    assert "item.stat.gr_name == 'root'" in source
    assert 'ambit_exec_authority_stage_root }}/qualifier' in source
    assert "/var/lib/ambit/qualification-evidence" in source
    assert "Create trusted node-local qualification evidence parent" in source
    assert "ambit_exec_authority_local_parent_stat.stat.mode == '0700'" in source
    assert "Copy sealed local qualification to shared evidence boundary" in source
    assert "Replay copied shared qualification checksums" in source
    assert "Replay every copied shared qualification cell" in source
    assert "ambit_exec_authority_true.stat.checksum == ambit_exec_authority_true_sha256" in source
    assert "Create immutable watched-mount calibration fixture" in source
    assert "ambit_exec_authority_mount_fixture_stat.stat.pw_name == 'root'" in source
    assert "--mount-success-executable" in source
    assert "--stress-count" in source and "'128'" in source
    assert "Independently replay sealed qualification checksums" in source
    assert "Independently replay every semantic qualification cell" in source
    assert "state: absent" not in source
    assert "failed_when: false" not in source


def test_launcher_uses_only_canonical_white_lion_wrapper() -> None:
    source = LAUNCHER.read_text()

    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-node3"' in source
    assert "export AMBIT_ANSIBLE_LIMIT" in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    assert "--confirm-exact-inputs" in source
    assert "playbook_sha256" in source
    assert "launcher_sha256" in source
    assert '"ambit_exec_authority_inputs":%s' in source
    assert '"ambit_exec_authority_watch_mounts":["/","/nfshome"]' in source
    assert 'ambit_exec_authority_inputs=$inputs' not in source


def test_diagnostic_audits_retained_identity_multiplicity_read_only() -> None:
    source = DIAGNOSTIC.read_text()

    assert "/var/lib/ambit/qualification-evidence/" in source
    assert "Audit exact permission and successful-exec multiplicity" in source
    assert "missing_success_identities" in source
    assert "distinct_mount_ids" in source
    assert "failed_digest_matches" in source
    assert "Inventory retained qualification boundary" in source
    assert "boundary_inventory" in source
    assert "changed_when: false" in source


def test_failure_diagnostic_is_bounded_read_only_and_node3_only() -> None:
    source = DIAGNOSTIC.read_text()
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert "ansible_play_hosts_all == ['white-lion-node3']" in source
    for name in ("handoff.stderr", "successful-exec.stderr", "runtime-failure.json"):
        assert name in source
    assert "diagnostic-read-only" in source
    assert "Consolidate bounded producer diagnostics" in source
    assert "ambit_exec_authority_diagnostic_files.matched" in source
    assert "Inventory retained capture files without reading event content" in source
    assert "capture_inventory" in source
    assert "Read only the final successful-exec partial record" in source
    assert "successful_exec_last_record" in source
    assert "Read only the final handoff record" in source
    assert "handoff_last_record" in source
    assert "state: absent" not in source
    assert "/usr/bin/rm" not in source


def test_resume_preserves_failed_transfer_and_replays_before_publish() -> None:
    source = RESUME.read_text()
    play = yaml.safe_load(source)[0]

    assert play["hosts"] == "white-lion-node3"
    assert "ansible_play_hosts_all == ['white-lion-node3']" in source
    assert ".transfer-001.partial" in source
    assert "preserved_failed_transfer" in source
    assert "/usr/bin/cp" in source
    assert "--archive" in source
    assert "--no-clobber" in source
    assert source.count("--check, --strict, SHA256SUMS") == 2
    assert source.count("verification == 'pass'") == 2
    assert "/usr/bin/rm" not in source
