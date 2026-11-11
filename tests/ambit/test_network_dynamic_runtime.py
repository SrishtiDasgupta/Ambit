import hashlib
import os
from dataclasses import replace

import pytest

from src.ambit.controller_capture import _canonical
from src.ambit.network_dynamic_runtime import activate_dynamic_network, verify_dynamic_network
from src.ambit.network_channel_capture import NetworkChannelComponentRole as Role
from tests.ambit.test_network_channel_dynamic_capture import sources
from tests.ambit.test_network_dns_dynamic_capture import terminal


class System:
    def __init__(self, *, fail_ready=None, failed_dns=False):
        self.actions = []
        self.fail_ready = fail_ready
        self.failed_dns = failed_dns
        self.alive = True
        self.empty = True
        self.identity = 42
        self.clock = 1
        self.producers = {item.role.value: item for item in sources()}

    def now(self):
        self.clock += 1
        return self.clock

    def scope_id(self, path):
        return self.identity

    def scope_empty(self, path):
        return self.empty

    def start(self, role, config, directory):
        self.actions.append("start:" + role)
        source = self.producers[role]
        terminal_payload = source.terminal_payload
        if role == "dns" and self.failed_dns:
            terminal_payload = terminal(disposition="detected-incomplete", pending_misses=1, runtime_status=12)
        for name, payload in (("events.raw", source.raw_payload), ("terminal.json", terminal_payload), ("collector.stderr", b"")):
            path = directory / name
            path.write_bytes(payload)
            path.chmod(0o400)
        return role

    def ready(self, handle, timeout):
        self.actions.append("ready:" + handle)
        if handle == self.fail_ready:
            raise ValueError("fixture readiness failure")

    def live(self, handle):
        return self.alive

    def context(self, handle, config, started):
        return replace(self.producers[handle].context, started_boot_ns=started,
            target_cgroup_path=config["target_cgroup"], ring_buffer_capacity_bytes=4194304,
            drain_interval_microseconds=25000 if handle == "dns" else 100000,
            sensor_binary_sha256=config["producers"][handle]["collector_sha256"])

    def request_stop(self, handle):
        self.actions.append("stop:" + handle)

    def wait_stopped(self, handle, timeout):
        self.actions.append("wait:" + handle)
        return int(handle == "dns" and self.failed_dns)


def configuration():
    return {"schema_version": "ambit.network-dynamic-runtime-configuration/v0.1",
        "run_id": "controller-neutral", "cluster_name": "white-lion", "launch_plan_sha256": "b" * 64,
        "target_cgroup": "/sys/fs/cgroup/controller-neutral", "target_cgroup_id": 42,
        "dns_server_port": 53, "readiness_timeout_seconds": 30, "stop_timeout_seconds": 30,
        "producers": {role.value: {"collector": "/opt/ambit/" + role.value,
            "collector_sha256": "a" * 64, "bpf_object": "/opt/ambit/" + role.value + ".bpf.o",
            "bpf_object_sha256": "c" * 64} for role in Role}}


def activate(tmp_path, monkeypatch, system):
    monkeypatch.setattr("src.ambit.network_dynamic_runtime._artifacts", lambda config: None)
    return activate_dynamic_network(configuration=configuration(), destination=tmp_path / "network",
        system=system, trusted_uid=os.getuid())


@pytest.mark.parametrize("failed", [False, True])
def test_all_ready_stop_all_then_reap_and_independently_replay(tmp_path, monkeypatch, failed):
    system = System(failed_dns=failed)
    session = activate(tmp_path, monkeypatch, system)
    session.require_ready_before(50)
    system.clock = 300
    result = session.stop(workload_finished_boottime_ns=250)
    replay = verify_dynamic_network(session.root, expected_manifest_sha256=result["manifest_sha256"],
        expected_configuration_sha256=hashlib.sha256(_canonical(configuration())).hexdigest(), trusted_uid=os.getuid())
    assert result == replay
    assert result["network_channel_clean"] is (not failed)
    assert result["failed_roles"] == (["dns"] if failed else [])
    stops = [i for i, action in enumerate(system.actions) if action.startswith("stop:")]
    waits = [i for i, action in enumerate(system.actions) if action.startswith("wait:")]
    assert len(stops) == len(waits) == 3 and max(stops) < min(waits)
    assert not result["full_workflow_qualified"]


def test_partial_readiness_failure_stops_every_owned_collector_and_keeps_prefix(tmp_path, monkeypatch):
    system = System(fail_ready="socket-connect-shutdown")
    with pytest.raises(ValueError, match="readiness"):
        activate(tmp_path, monkeypatch, system)
    assert "stop:dns" in system.actions and "stop:socket-connect-shutdown" in system.actions
    assert (tmp_path / "network/failure.json").exists()
    assert not (tmp_path / "network/SHA256SUMS").exists()


@pytest.mark.parametrize("attribute,value", [("alive", False), ("empty", False), ("identity", 99)])
def test_scope_or_liveness_failure_never_publishes_success(tmp_path, monkeypatch, attribute, value):
    system = System()
    session = activate(tmp_path, monkeypatch, system)
    setattr(system, attribute, value)
    system.clock = 300
    with pytest.raises(ValueError):
        session.stop(workload_finished_boottime_ns=250)
    session.abort("fixture cleanup")
    assert not (session.root / "SHA256SUMS").exists()
    assert (session.root / "failure.json").exists()


def test_replay_rejects_resealed_timing_substitution(tmp_path, monkeypatch):
    from src.ambit.controller_process_capture import _manifest
    system = System()
    session = activate(tmp_path, monkeypatch, system)
    system.clock = 300
    session.stop(workload_finished_boottime_ns=250)
    import json
    path = session.root / "timing.json"
    timing = json.loads(path.read_bytes())
    timing["stop_requested"] = 10
    path.chmod(0o600); path.write_bytes(_canonical(timing)); path.chmod(0o400)
    marker = _manifest(session.root, os.getuid())
    path = session.root / "SHA256SUMS"
    path.chmod(0o600); path.write_bytes(marker); path.chmod(0o400)
    with pytest.raises(ValueError, match="interval"):
        verify_dynamic_network(session.root, expected_manifest_sha256=hashlib.sha256(marker).hexdigest(),
            expected_configuration_sha256=hashlib.sha256(_canonical(configuration())).hexdigest(), trusted_uid=os.getuid())


def test_bad_shutdown_still_reaps_every_owned_collector(tmp_path, monkeypatch):
    class Broken(System):
        def request_stop(self, handle):
            super().request_stop(handle)
            if handle == "dns":
                raise ValueError("fixture signal error")
    system = Broken()
    session = activate(tmp_path, monkeypatch, system)
    system.clock = 300
    with pytest.raises(ValueError, match="shutdown"):
        session.stop(workload_finished_boottime_ns=250)
    assert len([action for action in system.actions if action.startswith("wait:")]) == 3
    assert not (session.root / "SHA256SUMS").exists()
    assert (session.root / "failure.json").exists()


def test_incompatible_context_blocks_release_and_cleans_all_collectors(tmp_path, monkeypatch):
    class Wrong(System):
        def context(self, handle, config, started):
            return replace(super().context(handle, config, started), target_cgroup_id=99)
    system = Wrong()
    with pytest.raises(ValueError, match="context"):
        activate(tmp_path, monkeypatch, system)
    assert len([action for action in system.actions if action.startswith("wait:")]) == 3


def test_configuration_refuses_missing_dns_and_configured_subjects():
    from src.ambit.network_dynamic_runtime import decode_dynamic_network_configuration
    for change in ("missing", "subject", "root-scope"):
        config = configuration()
        if change == "missing":
            del config["producers"]["dns"]
        elif change == "subject":
            config["subject_pid"] = 1234
        else:
            config["target_cgroup"] = "/sys/fs/cgroup"
        with pytest.raises(ValueError, match="configuration"):
            decode_dynamic_network_configuration(_canonical(config))


def test_sealed_package_is_unchanged_by_late_abort(tmp_path, monkeypatch):
    system = System()
    session = activate(tmp_path, monkeypatch, system)
    system.clock = 300
    session.stop(workload_finished_boottime_ns=250)
    session.abort("already finished")
    assert not (session.root / "failure.json").exists()
