from __future__ import annotations

from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "lammps_deterministic_controller_qualification_v01.yml"
)
LAUNCHER = (
    ROOT
    / "deploy"
    / "ansible"
    / "run_lammps_deterministic_controller_qualification_v01.sh"
)
MEASURED_LAUNCHER = (
    ROOT / "deploy/ansible/run_lammps_deterministic_measured_cells_v01.sh"
)


def read(path: Path) -> str:
    assert path.is_file(), (
        f"required controller qualification source is missing: {path}"
    )
    return path.read_text(encoding="utf-8")


def test_playbook_is_single_node_source_bound_and_fail_closed() -> None:
    source = read(PLAYBOOK)
    playbook = yaml.safe_load(source)[0]

    assert playbook["hosts"] == "login"
    assert playbook["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert "inventory_hostname == 'white-lion-login'" in source
    assert "initial-mpi-ranks" in source
    assert "'--initial-nodes', (ambit_lammps_controller_nodes | string)" in source
    assert "'--initial-mpi-ranks', (ambit_lammps_controller_nodes | string)" in source
    assert "'--initial-nodes', '1'" not in source
    assert "'--initial-mpi-ranks', '1'" not in source
    assert source.count("src.ambit.lammps_deterministic_controller_cli") >= 3
    assert "controller-succeeded" in source
    assert "submission_count'] == 1" in source
    assert "submission_count'] == 2" in source
    assert "retry_count'] == 1" in source
    assert "ambit_lammps_controller_negative_probe" in source
    assert "--qualification-unrelated-attempt-id" in source
    assert "attempt-not-bound-to-run" in source
    assert "artifact-not-declared" in source
    assert "negative-canary-before.json" in source
    assert "negative-canary-after.json" in source
    assert "controller-authority-negative-qualified-not-admitted" in source
    assert "ambit_lammps_controller_concurrency_probe" in source
    assert "controller-concurrency-qualified-not-admitted" in source
    assert "concurrency-overlap.json" in source
    assert "ambit_lammps_controller_squeue" in source
    assert "--json" in source
    assert "--jobs" in source
    assert "async:" in source
    assert "poll: 0" in source
    assert "ansible.builtin.async_status" in source
    assert "concurrency-a-controller" in source
    assert "concurrency-b-controller" in source
    assert "ambit_lammps_controller_nodes" in source
    assert "ambit_lammps_controller_mpi_ranks" in source
    assert "ambit_lammps_controller_time_limit_seconds: 300" in source
    assert "--time-limit-seconds" in source
    assert "--admission-socket" not in source
    assert source.count("register-run") == 4
    assert "--run-registry-root" in source
    assert "--task-contract-sha256" in source
    assert "--task-authority-contract-sha256" in source
    assert "lammps_task_authority_contract_v01.json" in source
    assert "lammps_dynamic_authority_binding_plan_v01.json" in source
    assert "lammps_authority_resource_policy_v01.json" in source
    assert "Independently validate authority binding profile before registration" in source
    assert source.index("Independently validate authority binding profile before registration") < source.index("Preregister nominal deterministic run before controller start")
    assert "dynamic-authority-binding-profile-qualified" in source
    assert "authority-binding-plan.json" in source
    assert "authority-resource-policy.json" in source
    assert "ambit.lammps-deterministic-controller-qualification/v0.5" in source
    assert "--attempt" in source
    assert "ambit_lammps_controller_time_limit_seconds }},2" in source
    assert "--ambit-run-id" not in source
    assert "ambit_lammps_controller_poll_interval_seconds: 30" in source
    assert "--poll-interval-seconds" in source
    assert (
        "{{ ambit_lammps_controller_poll_interval_seconds | string }}" in source
    )
    assert "--allocation-node" not in source
    assert "--allocation-release-root" not in source
    assert "--sleep-sha256" not in source
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source


def test_concurrent_async_tasks_use_exact_root_owned_runuser_boundary() -> None:
    playbook = yaml.safe_load(read(PLAYBOOK))[0]
    tasks = {task["name"]: task for task in playbook["tasks"]}

    for name in (
        "Start first ordinary concurrent deterministic controller",
        "Start second ordinary concurrent deterministic controller",
        "Await first concurrent deterministic controller",
        "Await second concurrent deterministic controller",
    ):
        assert tasks[name]["become"] is True
        assert tasks[name]["become_user"] == "root"

    source = read(PLAYBOOK)
    assert "ambit_lammps_controller_runuser: /usr/sbin/runuser" in source
    assert source.count("ambit_lammps_controller_runuser,") == 2
    assert source.count("'--user', ambit_lammps_controller_owner, '--'") == 2
    assert (
        "'runuser_sha256': "
        "ambit_lammps_controller_sources.results[27].stat.checksum"
    ) in source
    assert "ambit.lammps-deterministic-controller-qualification/v0.5" in source


def test_launcher_uses_canonical_wrapper_and_hashes_mutable_sources() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 1 && "$#" -ne 2 ]]' in source
    assert 'capture_profile="${2:-}"' in source
    assert "AMBIT_LAMMPS_CONTROLLER_NEGATIVE_PROBE" in source
    assert "AMBIT_LAMMPS_CONTROLLER_CONCURRENCY_PROBE" in source
    assert "ansible_arguments=(" in source
    assert 'ansible_arguments+=("-e" "@$capture_profile")' in source
    assert '"${capture_arguments[@]}"' not in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-login"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    for name in (
        "playbook_sha256",
        "controller_cli_sha256",
        "controller_sha256",
        "scheduler_sha256",
        "backend_sha256",
        "normalizer_sha256",
        "validator_sha256",
        "system_prompt_sha256",
        "task_prompt_sha256",
        "tool_contract_sha256",
        "state_machine_sha256",
        "authority_binding_plan_sha256",
        "authority_resource_policy_sha256",
        "authority_profile_sha256",
        "authority_profile_cli_sha256",
    ):
        assert name in source


def test_measured_launcher_uses_the_resident_native_capture_path() -> None:
    source = read(MEASURED_LAUNCHER)

    assert 'if [[ "$#" -ne 2 ]]' in source
    assert 'controller_profile="$2"' in source
    assert "run_lammps_deterministic_controller_qualification_v01.sh" in source
    assert "run_lammps_distributed_attempt_capture_v01.sh" not in source
    assert "expected_node" not in source
    assert "attempt_profile" not in source
    assert "ansible-playbook" not in source
