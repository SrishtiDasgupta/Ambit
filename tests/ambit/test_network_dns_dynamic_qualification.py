from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from src.ambit import network_dns_dynamic_qualification as module
from src.ambit.controller_capture import _canonical
from src.ambit.storage.jsonl_network_sensor_records import encode_network_sensor_record
from tests.ambit.test_controller_capture import subject
from tests.ambit.test_network_dns_dynamic_capture import terminal, raw_record
from tests.ambit.test_network_sensor_records import context


def configuration():
    return {"schema_version": "ambit.network-dns-dynamic-qualification-configuration/v0.2",
        "qualification_id": "network-dns-dynamic-qualification-fixture", "runtime": "/opt/ambit/dns/runtime.pyz",
        "runtime_sha256": "a" * 64, "collector": "/opt/ambit/dns/collector", "collector_sha256": "a" * 64,
        "bpf_object": "/opt/ambit/dns/dns.bpf.o", "bpf_object_sha256": "b" * 64, "python_sha256": "c" * 64,
        "execution_uid": subject().uid, "execution_gid": subject().uid, "cluster_name": "white-lion"}


def fixture(tmp_path, monkeypatch):
    frozen = configuration()
    observed = subject()
    collector = subject(pid=123)
    collector = replace(collector, proc_status=collector.proc_status.replace(b"39200065", b"0"),
        proc_stat=collector.proc_stat.replace(b") S 0 ", b") S 999 ", 1))
    source_context = replace(context(), node_name=observed.source_host, boot_id=observed.boot_id,
        started_boot_ns=1, ring_buffer_capacity_bytes=4194304, drain_interval_microseconds=25000)
    (tmp_path / "context.jsonl").write_bytes(encode_network_sensor_record(source_context))
    (tmp_path / "dns.raw").write_bytes(raw_record(kind=3, pid=observed.pid,
        uid=observed.uid, gid=observed.uid, start=observed.process_start_ticks * 10_000_000, qtime=50_000_000_000, query_payload=module._query(0)))
    (tmp_path / "terminal.json").write_bytes(terminal(count=0, sender_calls_observed=1, sender_witnesses_created=1,
        queries_observed=1, pending_queries=1, ring_events_submitted=1, userspace_events_received=1,
        events_written=1, disposition="detected-incomplete", runtime_status=12))
    control = {"case": "pending-query", "subjects": [{"pid": observed.pid, "worker_index": 0, "process_start_ticks": observed.process_start_ticks,
        "cgroup_id": observed.cgroup_id, "source_host": observed.source_host, "boot_id": observed.boot_id,
        "observation": observed.document(), "network_namespace_inode": 4026531840}],
        "port": 53, "exits": [{"pid": observed.pid, "status": 0}], "clock_ticks_per_second": 100,
        "started_boottime_ns": 1, "ready_boottime_ns": 2, "released_boottime_ns": 3, "finished_boottime_ns": 60_000_000_000,
        "stopped_boottime_ns": 60_000_000_010, "collector_exit_code": 1, "reader_paused": False, "cgroup_populated_after": False,
        "collector_subject": collector.document(), "receiver_pid": 999}
    (tmp_path / "control.json").write_bytes(_canonical(control))
    monkeypatch.setattr(module, "trusted_file", lambda path, mode: path.read_bytes())
    return frozen, control


def test_replay_requires_actual_pending_counter_despite_successful_child_exit(tmp_path, monkeypatch):
    frozen, _control = fixture(tmp_path, monkeypatch)
    result = module._verify_case(frozen, tmp_path, "pending-query")
    assert result["source_clean"] is False and result["task_returncodes"] == [0]
    assert result["native_counters"]["pending_queries"] == 1
    assert result["full_workflow_qualified"] is False
    path = tmp_path / "terminal.json"
    value = json.loads(path.read_bytes())
    value["pending_queries"] = 0
    path.write_bytes(_canonical(value))
    with pytest.raises(ValueError, match="unanswered"):
        module._verify_case(frozen, tmp_path, "pending-query")


@pytest.mark.parametrize("field,value", [("released_boottime_ns", 70_000_000_000), ("cgroup_populated_after", True), ("collector_exit_code", 0)])
def test_replay_rejects_resealed_boundary_and_result_substitution(tmp_path, monkeypatch, field, value):
    frozen, control = fixture(tmp_path, monkeypatch)
    control[field] = value
    (tmp_path / "control.json").write_bytes(_canonical(control))
    with pytest.raises(ValueError):
        module._verify_case(frozen, tmp_path, "pending-query")


def test_replay_refuses_changed_independent_procfs_lifetime(tmp_path, monkeypatch):
    frozen, control = fixture(tmp_path, monkeypatch)
    control["subjects"][0]["process_start_ticks"] += 1
    (tmp_path / "control.json").write_bytes(_canonical(control))
    with pytest.raises(ValueError, match="procfs"):
        module._verify_case(frozen, tmp_path, "pending-query")


@pytest.mark.parametrize("change", [{"execution_uid": 0}, {"execution_gid": True}, {"runtime": "/opt/../tmp/a"},
    {"collector_sha256": "bad"}, {"qualification_id": "../used"}, {"subject_pid": 100}])
def test_frozen_configuration_rejects_unsafe_inputs_and_a_configured_subject(change):
    with pytest.raises(ValueError):
        module._configuration({**configuration(), **change})


def test_platform_playbook_is_source_bound_closed_and_replays_all_cells():
    root = Path(__file__).resolve().parents[2]
    play = yaml.safe_load((root / "deploy/ansible/network_dns_dynamic_qualification_v02.yml").read_text())[0]
    assert play["hosts"] == "login" and play["become_user"] == "root"
    assert set(play["vars"]["ambit_dns_dynamic_configuration"]) == module._FIELDS
    tasks = {task["name"]: task for task in play["tasks"]}
    assertions = tasks["Require independently reconstructed and narrowly scoped results"]["ansible.builtin.assert"]["that"]
    assert any("ambit_dns_dynamic_replay.stdout" in item for item in assertions)
    assert any("[true, false, false, false, false]" in item for item in assertions)
    assert any("ring_reservation_failures > 0" in item for item in assertions)
    assert tasks["Run real dynamic caller and packet qualification cells"]["async"] == 750
    assert tasks["Freeze exact inputs before any native capture starts"]["ansible.builtin.copy"]["force"] is False
