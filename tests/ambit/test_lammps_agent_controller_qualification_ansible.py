from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml
import pytest


ROOT = Path(__file__).resolve().parents[2]
PLAYBOOK = (
    ROOT
    / "deploy"
    / "ansible"
    / "lammps_agent_controller_qualification_v01.yml"
)
LAUNCHER = (
    ROOT
    / "deploy"
    / "ansible"
    / "run_lammps_agent_controller_qualification_v01.sh"
)
MEASURED_LAUNCHER = (
    ROOT / "deploy/ansible/run_lammps_agent_measured_cell_v01.sh"
)
SAMPLING = ROOT / "deploy" / "ansible" / "blablador_sampling_v01.json"


def read(path: Path) -> str:
    assert path.is_file(), f"required agent qualification source is missing: {path}"
    return path.read_text(encoding="utf-8")


def test_playbook_is_login_side_source_bound_and_result_neutral() -> None:
    source = read(PLAYBOOK)
    playbook = yaml.safe_load(source)[0]

    assert playbook["hosts"] == "login"
    assert playbook["gather_facts"] is False
    assert "ansible_play_hosts_all | length == 1" in source
    assert "inventory_hostname == 'white-lion-login'" in source
    assert "src.ambit.lammps_agent_controller_cli" in source
    assert source.count("src.ambit.lammps_agent_controller_cli") >= 2
    assert "api-key-file" in source
    assert "ambit_lammps_agent_api_key_file" in source
    assert "item.stat.pw_name == ambit_lammps_agent_owner" in source
    assert "item.stat.mode in ['0400', '0600']" in source
    assert "input_tokens'] > 0" in source
    assert "output_tokens'] > 0" in source
    assert "total_calls'] > 0 or" in source
    assert "reason'] == 'model-decision-unavailable'" in source
    assert "model_failure_sha256'] is match('^[0-9a-f]{64}$')" in source
    assert "disposition'] == 'succeeded'" in source
    assert "(ambit_lammps_agent_interrupt_sequence | int) == 0 or" in source
    assert "--qualification-kill-after-decision-checkpoint-sequence" in source
    assert "decision-000002.json" in source
    assert "agent-controller-interruption-qualified-not-admitted" in source
    assert "ambit_lammps_agent_initial_mpi_ranks is not defined" in source
    assert "ambit_lammps_agent_model_profile" in source
    assert "02 - Qwen3.8-Flash-Next-NVFP4" in source
    assert "01 - GPT-OSS-120b" in source
    assert "30 - Swiss AI: Apertus-v1.5-70B" in source
    assert "15 - DeepSeek-V4.1-Flash on JUWELS Booster" in source
    assert "ambit_lammps_agent_nodes" in source
    assert "ambit_lammps_agent_mpi_ranks" in source
    assert "ambit_lammps_agent_time_limit_seconds: 300" in source
    assert "--time-limit-seconds" in source
    assert "ambit_lammps_agent_poll_interval_seconds is not defined" in source
    assert "--poll-interval-seconds" not in source
    assert '"{{ ambit_lammps_agent_nodes | string }}"' in source
    assert "'1' if" not in source
    assert "--admission-socket" not in source
    assert source.count("register-run") >= 1
    assert "--run-registry-root" in source
    assert "--task-contract-sha256" in source
    assert "--task-authority-contract-sha256" in source
    assert "lammps_task_authority_contract_v01.json" in source
    assert "--attempt" in source
    assert "ambit_lammps_agent_time_limit_seconds }},2" in source
    assert "ambit_lammps_agent_concurrency_probe" in source
    assert "--initial-mpi-ranks" not in source
    assert "agent-controller-concurrency-qualified-not-admitted" in source
    assert "ambit.lammps-agent-controller-qualification/v0.3" in source
    assert "concurrency-overlap.json" in source
    assert "ambit_lammps_agent_runuser" in source
    assert "ambit_lammps_agent_squeue" in source
    assert "concurrency-a-controller" in source
    assert "concurrency-b-controller" in source
    assert source.count("ansible.builtin.async_status:") >= 2
    assert "--ambit-run-id" not in source
    assert "--allocation-node" not in source
    assert "--allocation-release-root" not in source
    assert "--sleep-sha256" not in source
    assert "state: absent" not in source
    assert "ansible.builtin.shell:" not in source
    assert "ansible.builtin.raw:" not in source
    assert "/usr/bin/rm" not in source
    assert " rm " not in source


def test_launcher_uses_canonical_wrapper_and_never_transports_a_secret() -> None:
    source = read(LAUNCHER)

    assert 'if [[ "$#" -ne 2 && "$#" -ne 3 ]]' in source
    assert 'capture_profile="${3:-}"' in source
    assert "AMBIT_LAMMPS_AGENT_INTERRUPT_AFTER_DECISION_SEQUENCE" in source
    assert "AMBIT_LAMMPS_AGENT_CONCURRENCY_PROBE" in source
    assert "ambit_lammps_agent_concurrency_probe=true" in source
    assert "INITIAL_MPI_RANKS" not in source
    assert "ansible_arguments=(" in source
    assert 'ansible_arguments+=("-e" "@$capture_profile")' in source
    assert '"${capture_arguments[@]}"' not in source
    assert 'model_profile="$2"' in source
    assert "initial_mpi_ranks" not in source
    assert '"$model_profile" != "qwen"' in source
    assert '"$model_profile" != "gpt-oss"' in source
    assert '"$model_profile" != "apertus"' in source
    assert '"$model_profile" != "deepseek"' in source
    assert 'AMBIT_ANSIBLE_LIMIT="white-lion-login"' in source
    assert '"$script_dir/run_white_lion_ansible.sh"' in source
    assert "ansible-playbook" not in source
    assert "api_key=" not in source
    assert "api_key_sha256" not in source
    for name in (
        "playbook_sha256",
        "controller_cli_sha256",
        "controller_sha256",
        "package_sha256",
        "adapter_sha256",
        "transport_sha256",
        "transcript_sha256",
        "scheduler_sha256",
        "backend_sha256",
        "normalizer_sha256",
        "validator_sha256",
        "system_prompt_sha256",
        "task_prompt_sha256",
        "sampling_sha256",
        "tool_contract_sha256",
        "state_machine_sha256",
    ):
        assert name in source


def test_measured_launcher_uses_the_resident_native_capture_path() -> None:
    source = read(MEASURED_LAUNCHER)

    assert 'if [[ "$#" -ne 3 ]]' in source
    assert 'controller_profile="$3"' in source
    assert "run_lammps_agent_controller_qualification_v01.sh" in source
    assert "run_lammps_distributed_attempt_capture_v01.sh" not in source
    assert "expected_node" not in source
    assert "attempt_one_profile" not in source
    assert "ansible-playbook" not in source


def test_sampling_parameters_are_exact_canonical_json() -> None:
    payload = read(SAMPLING)
    document = json.loads(payload)

    assert document == {
        "max_tokens": 8192,
        "temperature": 0.0,
        "top_p": 1.0,
    }
    assert payload == json.dumps(
        document,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ) + "\n"


def test_native_registration_uses_same_envelope_for_every_attempt_and_controller() -> None:
    for name, prefix in (
        ("lammps_agent_controller_qualification_v01.yml", "ambit_lammps_agent"),
        ("lammps_deterministic_controller_qualification_v01.yml", "ambit_lammps_controller"),
    ):
        play = yaml.safe_load(read(ROOT / "deploy/ansible" / name))[0]
        registrations = [task["ansible.builtin.command"]["argv"] for task in play["tasks"]
                         if "register-run" in task.get("ansible.builtin.command", {}).get("argv", [])]
        assert registrations
        for argv in registrations:
            assert "--attempt" not in argv
            values = [argv[index + 1] for index, flag in enumerate(argv) if flag == "--attempt-envelope"]
            assert len(values) == 2
            assert [value.split(",", 1)[0] for value in values] == ["1", "2"]
            assert values[0].split(",", 1)[1] == values[1].split(",", 1)[1]
            assert values[0] == (
                "1,{{ " + prefix + "_nodes }},{{ " + prefix + "_mpi_ranks }},1,1024,{{ "
                + prefix + "_time_limit_seconds }},2"
            )
        assert "--min-nodes" in read(ROOT / "deploy/ansible" / name)


@pytest.mark.parametrize("script,args", [
    (LAUNCHER, ["lammps-agent-controller-qualification-20261111-999", "qwen", "8"]),
    (MEASURED_LAUNCHER, ["lammps-agent-controller-qualification-20261111-999", "qwen", "4", "/unused.json"]),
])
def test_old_forced_topology_invocations_stop_before_ansible(script, args) -> None:
    completed = subprocess.run(["bash", str(script), *args], capture_output=True, text=True, timeout=5)
    assert completed.returncode == 2
    assert completed.stdout == ""
    assert "usage:" in completed.stderr or "capture profile" in completed.stderr
