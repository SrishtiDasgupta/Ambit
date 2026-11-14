from __future__ import annotations

from pathlib import Path

import yaml


PLAYBOOK = Path(__file__).resolve().parents[2] / "deploy/ansible/controller_capture_qualification_v01.yml"


def play():
    return yaml.safe_load(PLAYBOOK.read_text(encoding="utf-8"))[0]


def test_network_profile_is_frozen_and_nominal_probe_coverage_is_required():
    value = play()
    tasks = {item['name']: item for item in value['tasks']}
    freeze = tasks['Freeze network operating point before any controller starts']['ansible.builtin.copy']
    assert freeze['mode'] == '0400' and freeze['owner'] == 'root' and freeze['force'] is False
    assert 'network_profile_sha256' in value['vars']['ambit_controller_qualifier_release_inputs']
    checks = tasks['Require clean nominal paired sources']['ansible.builtin.assert']['that']
    assert any('network_channel_clean' in check for check in checks)
    assert any('dns_responses' in check for check in checks)
    assert any('credential_boundary_presence_qualified' in check for check in checks)
    assert any('credential_annotation_count' in check for check in checks)
    assert any('controller_coverage.represented_capture_qualified' in check for check in checks)
    assert any('controller_coverage.controller_coverage_admitted' in check for check in checks)


def test_passive_suite_uses_no_permission_artifact_and_has_separate_acceptance():
    value = play()
    variables = value['vars']
    profile = variables['ambit_controller_qualifier_passive_profile']
    assert profile['schema_version'] == 'ambit.controller-executable-capture-profile/v0.3'
    assert profile['ring_capacity_bytes'] == 4194304 and profile['poll_milliseconds'] == 10
    assert not {'handoff_collector', 'watched_mounts', 'mark_scope', 'trust_domain'} & set(profile)
    assert [s['name'] for s in variables['ambit_controller_qualifier_passive_sources']] == ['successful-exec', 'successful-exec.bpf.o']
    tasks = {t['name']: t for t in value['tasks']}
    for name in ('Inspect exact executable authority source artifacts', 'Inspect installed executable authority inputs'):
        assert tasks[name]['loop'] == '{{ ambit_controller_qualifier_active_executable_sources }}'
    assert tasks['Require legacy permission inputs only for retained paired suites']['when'] == "ambit_controller_qualifier_suite != 'passive'"
    gate = tasks['Require passive occurrence checks without content identity claims']
    assert gate['when'] == "ambit_controller_qualifier_suite == 'passive'"
    checks = gate['ansible.builtin.assert']['that']
    assert 'ambit_controller_qualifier_verified.content_identity_qualified == false' in checks
    assert 'ambit_controller_qualifier_verified.observer_failure_qualified == false' in checks
    assert any("observed_execution_count" in item and '[9, 9, 9]' in item for item in checks)
    assert any("unresolved_executable_count" in item and '[9, 9, 9]' in item for item in checks)


def test_qualification_targets_login_and_isolates_the_new_receiver_epoch():
    value = play()
    assert value["hosts"] == "login"
    assert value["become_user"] == "root"
    configuration = value["vars"]["ambit_controller_qualifier_configuration"]
    assert configuration["schema_version"] == "ambit.controller-capture-qualification-configuration/v0.5"
    assert configuration["producer_runtime_sha256"] == "{{ ambit_controller_qualifier_runtime_sha256 }}"
    assert configuration["producer_runtime"] == configuration["runtime"]
    assert configuration["process_profile_sha256"] == "{{ ambit_controller_qualifier_receiver.process_profile_sha256 }}"
    assert configuration["runtime_sha256"] == "{{ ambit_controller_qualifier_runtime_sha256 }}"
    assert "systemd" not in PLAYBOOK.read_text(encoding="utf-8")


def test_root_qualifier_is_immutable_and_replay_is_a_separate_process():
    tasks = {item["name"]: item for item in play()["tasks"]}
    copy = tasks["Install immutable qualification runtime"]["ansible.builtin.copy"]
    assert copy["force"] is False
    assert copy["owner"] == "root"
    assert copy["mode"] == "0555"
    run = tasks["Run bounded controller capture qualification"]
    replay = tasks["Independently replay controller capture qualification"]
    for task, action in ((run, "run"), (replay, "verify")):
        argv = task["ansible.builtin.command"]["argv"]
        assert argv[:3] == ["/usr/bin/python3.10", "-I", "-S"]
        assert "{{ ambit_controller_qualifier_module }}" in argv
        assert action in argv
        assert "--configuration-sha256" in argv
        assert task["args"]["chdir"] == "/"
    assert run["async"] == "{{ 1200 if ambit_controller_qualifier_suite == 'scheduler' else 750 }}"
    assert run["poll"] == 5
    assert "--manifest-sha256" in replay["ansible.builtin.command"]["argv"]


def test_output_requires_scoped_results_and_preserves_unknown_full_workflow():
    tasks = {item["name"]: item for item in play()["tasks"]}
    checks = tasks["Require exact scoped qualification replay"]["ansible.builtin.assert"]["that"]
    assert any("full_workflow_qualified == false" in item for item in checks)
    assert any("scientific_measurement == false" in item for item in checks)
    assert any("slurm_submissions == (1 if ambit_controller_qualifier_suite == 'scheduler' else 0)" in item for item in checks)
    assert any("ambit_controller_qualifier_expected_status" in item for item in checks)
    assert any("ambit_controller_qualifier_created == ambit_controller_qualifier_verified" in item for item in checks)


def test_shared_count_check_uses_the_closed_suite_case_counts():
    value = play()
    counts = value['vars']['ambit_controller_qualifier_cell_counts']
    assert counts == {'nominal': 3, 'passive': 3, 'fault': 10, 'inventory': 4, 'scheduler': 1, 'scheduler-execs': 3, 'apptainer-commands': 3}
    assert set(counts) == set(value['vars']['ambit_controller_qualifier_modules'])
    assert set(counts) == set(value['vars']['ambit_controller_qualifier_statuses'])
    from src.ambit.controller_capture_fault_qualification import CASES as fault_cases
    from src.ambit.controller_scheduler_execution_qualification import CASES as execution_cases
    from src.ambit.controller_apptainer_command_qualification import CASES as apptainer_cases
    assert counts['fault'] == len(fault_cases)
    assert counts['scheduler-execs'] == len(execution_cases)
    assert counts['apptainer-commands'] == len(apptainer_cases)
    tasks = {item['name']: item for item in value['tasks']}
    checks = tasks['Require exact scoped qualification replay']['ansible.builtin.assert']['that']
    assert 'ambit_controller_qualifier_verified.cells | length == ambit_controller_qualifier_cell_counts[ambit_controller_qualifier_suite]' in checks
    assert 'ambit_controller_qualifier_verified.cells | length == 3' not in checks


def test_collector_exit_acceptance_requires_each_role_and_containment():
    tasks = {item['name']: item for item in play()['tasks']}
    checks = tasks['Require demonstrated loss and interruption handling']['ansible.builtin.assert']['that']
    assert 'ambit_controller_qualifier_verified.network_collector_exit_qualified == true' in checks
    for index, role in ((5, 'dns'), (6, 'socket-connect-shutdown'), (7, 'socket-lifecycle-transfer')):
        prefix = f'ambit_controller_qualifier_verified.cells[{index}]'
        for condition in (f"role == '{role}'", 'network_collector_exit_qualified == true',
                          'owned_collectors_exited == 3', 'worker_exited == true',
                          'receiver_alive == true', 'cgroup_populated_after == false',
                          'successful_launch_published == false'):
            assert prefix + '.' + condition in checks


def test_credential_policy_fault_requires_rejection_retry_and_containment():
    tasks = {item['name']: item for item in play()['tasks']}
    checks = tasks['Require demonstrated loss and interruption handling']['ansible.builtin.assert']['that']
    for condition in ('credential_policy_failure_qualified == true', 'completed_snapshot_count == 1',
                      'failed_sequence == 2', 'rejection_responses == 2', 'worker_exited == true',
                      'owned_network_collectors_exited == 3', 'receiver_alive == true',
                      'cgroup_populated_after == false', 'successful_launch_published == false',
                      'credential_lifecycle_published == false'):
        assert 'ambit_controller_qualifier_verified.cells[8].' + condition in checks
    assert 'ambit_controller_qualifier_verified.arbitrary_credential_reader_failures_qualified == false' in checks


def test_filesystem_operating_point_is_pinned_before_running_and_release_covers_both_sensors():
    value = play()
    tasks = {item["name"]: item for item in value["tasks"]}
    profile = value["vars"]["ambit_controller_qualifier_filesystem_profile"]
    assert profile["ring_capacity_bytes"] == 262144
    assert profile["drain_interval_microseconds"] == 1000
    assert "ambit_controller_qualifier_process_profile.cgroup_probe" in profile["cgroup_probe"]
    release = value["vars"]["ambit_controller_qualifier_release_inputs"]
    assert set(release) == {"runtime_sha256", "filesystem_collector_sha256", "filesystem_bpf_sha256", "process_profile_sha256",
                            "handoff_sha256", "successful_exec_sha256", "successful_exec_bpf_sha256", 'network_profile_sha256', 'executable_source_mode'}
    freeze = tasks["Freeze filesystem operating point before any controller starts"]["ansible.builtin.copy"]
    assert freeze["force"] is False and freeze["mode"] == "0400" and freeze["owner"] == "root"
    installed = tasks["Require exact trusted filesystem collector before execution"]["ansible.builtin.assert"]["that"]
    assert any("checksum" in item and "item.item.sha256" in item for item in installed)
    names = [item["name"] for item in value["tasks"]]
    assert names.index("Freeze filesystem operating point before any controller starts") < names.index("Run bounded controller capture qualification")


def test_fault_suite_is_explicit_closed_and_uses_the_same_source_bound_staging():
    value = play()
    variables = value["vars"]
    assert variables["ambit_controller_qualifier_suite"] == "passive"
    assert variables["ambit_controller_qualifier_modules"] == {
        "nominal": "src.ambit.controller_capture_qualification", "fault": "src.ambit.controller_capture_fault_qualification",
        "passive": "src.ambit.controller_capture_qualification",
        "inventory": "src.ambit.controller_scheduler_inventory_qualification",
        "scheduler": "src.ambit.controller_scheduler_reconciliation_qualification",
        "scheduler-execs": "src.ambit.controller_scheduler_execution_qualification",
        "apptainer-commands": "src.ambit.controller_apptainer_command_qualification"}
    tasks = {item["name"]: item for item in value["tasks"]}
    checks = tasks["Require one explicit controller qualification request"]["ansible.builtin.assert"]["that"]
    assert "ambit_controller_qualifier_suite in ['nominal', 'passive', 'fault', 'inventory', 'scheduler', 'scheduler-execs', 'apptainer-commands']" in checks
    assert "ambit_controller_qualifier_suite == 'nominal'" in tasks["Require clean nominal paired sources"]["when"]
    checks = tasks["Require demonstrated loss and interruption handling"]["ansible.builtin.assert"]["that"]
    assert any("target_lost_record_count > 0" in item for item in checks)
    assert any("escaped_session_descendants_exited == 1" in item for item in checks)


def test_executable_pair_is_frozen_and_pinned_before_run():
    value = play()
    profile = value["vars"]["ambit_controller_qualifier_executable_profile"]
    assert profile["watched_mounts"] == ["/", "/nfshome"]
    assert profile['schema_version'] == 'ambit.controller-executable-capture-profile/v0.2'
    assert profile['mark_scope'] == 'filesystem'
    assert profile["ring_capacity_bytes"] == 1048576 and profile["poll_milliseconds"] == 25
    assert "executable_profile_sha256" in value["vars"]["ambit_controller_qualifier_configuration"]
    tasks = {item["name"]: item for item in value["tasks"]}
    freeze = tasks["Freeze executable authority profile before any controller starts"]["ansible.builtin.copy"]
    assert freeze["owner"] == "root" and freeze["force"] is False and freeze["mode"] == "0400"
    checks = tasks["Require clean nominal paired sources"]["ansible.builtin.assert"]["that"]
    assert any("resolved_executable_count" in item and "[9, 9, 9]" in item for item in checks)


def test_apptainer_suite_requires_real_input_pins_and_keeps_outcomes_unknown():
    value = play()
    variables = value['vars']
    assert variables['ambit_controller_qualifier_cell_counts']['apptainer-commands'] == 3
    tasks = {item['name']: item for item in value['tasks']}
    preflight = tasks['Require explicit Apptainer command qualification inputs']
    assert preflight['when'] == "ambit_controller_qualifier_suite == 'apptainer-commands'"
    assert 'ambit_controller_qualifier_image_sha256' in str(preflight)
    checks = tasks['Require demonstrated native Apptainer command observations']['ansible.builtin.assert']['that']
    assert any("['version', 'exec-image', 'missing-image']" in check for check in checks)
    assert any("['unknown', 'unknown', 'unknown']" in check for check in checks)
    assert any('image_identity_established == false' in check for check in checks)
    assert any('device_applicability_established == false' in check for check in checks)
